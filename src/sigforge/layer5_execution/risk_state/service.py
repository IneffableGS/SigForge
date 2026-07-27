"""RiskStateService — refresh, persist, load (Phase 3B)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.layer5_execution.risk_state.equity import EquityEngine
from sigforge.layer5_execution.risk_state.snapshot import RiskSnapshot
from sigforge.layer5_execution.risk.risk_rules import (
    RiskDecision,
    RiskRuleConfig,
    RiskVerdict,
    evaluate_risk,
)

if TYPE_CHECKING:
    from sigforge.layer5_execution.exchange.base import ExchangeClient
    from sigforge.persistence.repository import Repository
    from sigforge.layer5_execution.risk.actions import (
        RiskActionResult,
        _FlattenLike,
        _KillLike,
    )


class RiskStateUntrustedError(RuntimeError):
    """RiskState cannot be treated as trusted (Truth/venue fail-closed)."""


class RiskStateService:
    """Authoritative Risk Plane snapshot service for Phase 3B.

    Does not run rules, Kill, or Flatten.
    """

    def __init__(
        self,
        repository: Repository,
        exchange: ExchangeClient,
        *,
        symbols: tuple[str, ...] | list[str] = (),
    ) -> None:
        self._repository = repository
        self._exchange = exchange
        self._symbols = tuple(symbols)
        self._equity = EquityEngine(repository, exchange, symbols=self._symbols)

    def refresh(
        self,
        *,
        mode: str = "testnet",
        require_trusted: bool = True,
    ) -> RiskSnapshot:
        truth_ok, truth_reason = self._truth_status()
        computed = self._equity.compute()

        degraded = (not truth_ok) or (not computed.ok)
        trusted = truth_ok and computed.ok
        error = None
        if not truth_ok:
            error = truth_reason
        elif computed.errors:
            error = "; ".join(computed.errors)

        prev = self.load()
        day_start = self._day_start_equity(
            prev, computed.equity_usdt, trusted=trusted
        )
        daily_pnl = computed.realized_pnl_day_usdt + computed.unrealized_pnl_usdt
        if day_start > 0:
            daily_pct = daily_pnl / day_start
        else:
            daily_pct = Decimal("0")

        peak_equity = self._peak_equity(
            prev, computed.equity_usdt, trusted=trusted
        )
        if trusted and peak_equity > 0:
            drawdown_pct = (peak_equity - computed.equity_usdt) / peak_equity
            if drawdown_pct < 0:
                drawdown_pct = Decimal("0")
        else:
            drawdown_pct = Decimal("0")

        sources = dict(computed.sources)
        sources["truth"] = "verified" if truth_ok else "unverified"

        snap = RiskSnapshot(
            timestamp=datetime.now(timezone.utc).isoformat(),
            equity_usdt=computed.equity_usdt if trusted else Decimal("0"),
            balance_usdt=computed.balance_usdt if computed.balance_usdt else Decimal("0"),
            realized_pnl_usdt=computed.realized_pnl_usdt,
            unrealized_pnl_usdt=computed.unrealized_pnl_usdt if trusted else Decimal("0"),
            realized_pnl_day_usdt=computed.realized_pnl_day_usdt,
            margin_used_usdt=None,
            margin_available_usdt=None,
            exposure={k: str(v) for k, v in computed.exposure.items()} if trusted else {},
            notional_exposure_usdt=(
                computed.notional_exposure_usdt if trusted else Decimal("0")
            ),
            daily_pnl_usdt=daily_pnl if trusted else Decimal("0"),
            daily_pnl_pct=daily_pct if trusted else Decimal("0"),
            day_start_equity_usdt=day_start,
            peak_equity_usdt=peak_equity if trusted else Decimal("0"),
            drawdown_pct=drawdown_pct,
            trusted=trusted,
            degraded=degraded,
            mode=mode,
            sources=sources,
            position_summary=computed.position_summary if trusted else [],
            error=error,
        )

        # Persist even untrusted (with trusted=False) for audit — but raise if required
        self._repository.save_risk_state(snap.to_dict())

        if require_trusted and not trusted:
            raise RiskStateUntrustedError(error or "risk_state_untrusted")
        return snap

    def evaluate_and_enact(
        self,
        snapshot: RiskSnapshot,
        config: RiskRuleConfig,
        *,
        kill_switch: "_KillLike",
        emergency_flatten: "_FlattenLike | None" = None,
    ) -> "tuple[RiskDecision, RiskActionResult]":
        """Run the Rule Engine over a snapshot, persist the verdict, and enact Safety.

        The persisted ``last_verdict`` / ``opens_blocked_by_risk`` fields are the
        source RiskGuard reads via ``decision_provider``. Safety side-effects are
        delegated to ``risk.actions.apply_risk_action`` (the only Kill/Flatten
        caller) so this service never writes ``TradingContext.kill_switch`` or
        mutates Truth. Idempotent: re-enacting an already-HALTED account is a
        no-op at the Safety layer.
        """
        from sigforge.layer5_execution.risk.actions import apply_risk_action

        decision = evaluate_risk(snapshot, config)
        self._persist_decision(snapshot, decision)
        result = apply_risk_action(
            decision,
            kill_switch=kill_switch,
            emergency_flatten=emergency_flatten,
        )
        return decision, result

    def latest_decision(self) -> "RiskDecision | None":
        """Read back the last persisted RiskDecision (RiskGuard provider hook)."""
        raw = self._repository.load_risk_state()
        if not raw:
            return None
        blob = raw.get("last_decision")
        if not blob:
            return None
        try:
            verdict = RiskVerdict(str(blob.get("verdict")))
        except ValueError:
            return None
        return RiskDecision(
            verdict=verdict,
            rule_id=str(blob.get("rule_id", "")),
            reason=str(blob.get("reason", "")),
            trigger_value=blob.get("trigger_value"),
            limit_value=blob.get("limit_value"),
            deny_open=bool(blob.get("deny_open", False)),
        )

    def _persist_decision(
        self, snapshot: RiskSnapshot, decision: RiskDecision
    ) -> None:
        """Persist verdict alongside the snapshot blob (append-only enrichment)."""
        body = snapshot.to_dict()
        decision_dict = decision.to_dict()
        body["last_verdict"] = decision.verdict.value
        body["opens_blocked_by_risk"] = decision.opens_blocked
        body["last_decision"] = decision_dict
        self._repository.save_risk_state(body)

    def load(self) -> RiskSnapshot | None:
        raw = self._repository.load_risk_state()
        if raw is None:
            return None
        return RiskSnapshot.from_dict(raw)

    def _truth_status(self) -> tuple[bool, str]:
        state = self._repository.load_execution_truth_state()
        if state is None:
            return False, "execution_truth_state_missing"
        if state.get("truth_verified") is not True:
            return False, "truth_verified=false"
        return True, "ok"

    def _day_start_equity(
        self,
        prev: RiskSnapshot | None,
        current_equity: Decimal,
        *,
        trusted: bool,
    ) -> Decimal:
        today = datetime.now(timezone.utc).date().isoformat()
        if prev is not None and prev.timestamp:
            try:
                prev_day = datetime.fromisoformat(prev.timestamp).date().isoformat()
            except ValueError:
                prev_day = ""
            if prev_day == today and prev.day_start_equity_usdt > 0:
                return prev.day_start_equity_usdt
        if trusted and current_equity > 0:
            return current_equity
        if prev is not None and prev.day_start_equity_usdt > 0:
            return prev.day_start_equity_usdt
        return current_equity if current_equity > 0 else Decimal("0")

    def _peak_equity(
        self,
        prev: RiskSnapshot | None,
        current_equity: Decimal,
        *,
        trusted: bool,
    ) -> Decimal:
        """Daily high-water mark; retained within a UTC day, resets across days.

        Only trusted equity advances the peak; untrusted refresh keeps prior peak.
        """
        today = datetime.now(timezone.utc).date().isoformat()
        prev_peak = Decimal("0")
        if prev is not None and prev.timestamp:
            try:
                prev_day = datetime.fromisoformat(prev.timestamp).date().isoformat()
            except ValueError:
                prev_day = ""
            if prev_day == today:
                prev_peak = prev.peak_equity_usdt
        if not trusted:
            return prev_peak
        if current_equity > prev_peak:
            return current_equity
        return prev_peak
