"""RiskStateService — refresh, persist, load (Phase 3B)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.layer5_execution.risk_state.equity import EquityEngine
from sigforge.layer5_execution.risk_state.snapshot import RiskSnapshot

if TYPE_CHECKING:
    from sigforge.layer5_execution.exchange.base import ExchangeClient
    from sigforge.persistence.repository import Repository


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
