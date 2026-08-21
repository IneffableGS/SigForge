"""PHASE 11 paper/shadow harness (candidate-independent, NO real orders).

decision -> intent -> simulated fill -> shadow truth -> PositionManager
-> exit arbitration -> simulated close -> TCA/attribution -> equity curve.
Fill parameters are explicit simulation assumptions; UNKNOWN spread stays
None (never 0, never high-low proxy). Nothing in this module can reach a real
venue or the production OMS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4
import hashlib

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import ExitReason
from sigforge.contracts.intent import TradeIntent
from sigforge.layer7_evolution.alpha.tca_record import build_tca_record


@dataclass(frozen=True)
class SimulatedFill:
    order_id: str
    symbol: str
    side: str
    quantity: Decimal
    fill_price: Decimal
    fee_usdt: Decimal
    slippage_bps: Decimal | None
    spread_bps: Decimal | None
    timestamp: datetime


@dataclass(frozen=True)
class ShadowProvenance:
    run_id: str
    candidate_id: str | None
    evidence_id: str | None
    dataset_fingerprint: str | None
    snapshot_manifest_id: str | None
    simulator_version: str = "v1"
    cost_model_version: str = "canonical-v1"
    code_fingerprint: str = ""


def _code_fingerprint() -> str:
    return hashlib.sha256(
        Path(__file__).read_text(encoding="utf-8").encode("utf-8")
    ).hexdigest()[:16]


@dataclass(frozen=True)
class SimulatedFillConfig:
    fee_bps: Decimal = Decimal("5")
    slippage_bps: Decimal = Decimal("2")
    spread_bps: Decimal | None = None  # UNKNOWN until real L1 data


class SimulatedFillAdapter:
    """Deterministic simulated execution (explicit assumptions only)."""

    def __init__(self, config: SimulatedFillConfig | None = None) -> None:
        self._config = config or SimulatedFillConfig()

    def fill(
        self,
        *,
        intent: TradeIntent,
        market_price: Decimal,
        quantity: Decimal,
    ) -> SimulatedFill:
        if market_price <= 0 or quantity <= 0:
            raise ValueError("non-positive market price or quantity")
        entry = intent.entry
        risk_pct = entry.risk_budget_pct if entry is not None else None
        stop = intent.exit.stop_loss_pct
        notional = (
            (market_price * quantity)
            if risk_pct is None
            else (market_price * quantity)
        )
        fee = notional * self._config.fee_bps / Decimal("10000")
        side = "long" if str(intent.intent_type.value) == "open_long" else "short"
        return SimulatedFill(
            order_id=f"sim-{uuid4().hex[:12]}",
            symbol=intent.symbol,
            side=side,
            quantity=quantity,
            fill_price=market_price,
            fee_usdt=fee,
            slippage_bps=self._config.slippage_bps,
            spread_bps=self._config.spread_bps,
            timestamp=datetime.now(timezone.utc),
        )


@dataclass(frozen=True)
class EquityCurveEntry:
    ts: datetime
    equity_usdt: Decimal
    net_pnl_usdt: Decimal


class EquityCurve:
    """Equity curve with drawdown and compounding math (no position logic)."""

    def __init__(self) -> None:
        self._entries: list[EquityCurveEntry] = []

    def append(self, *, equity_usdt: Decimal, net_pnl_usdt: Decimal) -> None:
        self._entries.append(
            EquityCurveEntry(
                ts=datetime.now(timezone.utc),
                equity_usdt=equity_usdt,
                net_pnl_usdt=net_pnl_usdt,
            )
        )

    def entries(self) -> list[EquityCurveEntry]:
        return list(self._entries)

    def max_drawdown_pct(self) -> float | None:
        if not self._entries:
            return None
        peak = self._entries[0].equity_usdt
        max_dd = Decimal("0")
        for e in self._entries:
            if e.equity_usdt > peak:
                peak = e.equity_usdt
            if peak > 0:
                dd = (peak - e.equity_usdt) / peak
                if dd > max_dd:
                    max_dd = dd
        return float(max_dd * 100)

    def compounding_viable(self, *, min_growth_per_period_pct: Decimal = Decimal("0")) -> bool:
        if len(self._entries) < 2:
            return False
        first = self._entries[0].equity_usdt
        last = self._entries[-1].equity_usdt
        if first <= 0:
            return False
        total_growth = (last - first) / first * 100
        return total_growth >= float(min_growth_per_period_pct)


@dataclass(frozen=True)
class PromotionEvidence:
    stage: str
    present: dict[str, bool]
    missing: tuple[str, ...] = ()

    def complete(self) -> bool:
        return not self.missing


def evaluate_promotion_evidence(stage: str, present: dict[str, bool]) -> PromotionEvidence:
    from sigforge.layer7_evolution.promotion.stages import required_evidence

    required = required_evidence(stage)
    missing = tuple(k for k in required if not bool(present.get(k, False)))
    return PromotionEvidence(stage=stage, present=dict(present), missing=missing)


class PaperShadowRunner:
    """End-to-end shadow loop: decision -> fill -> lifecycle -> exit -> TCA."""

    def __init__(
        self,
        *,
        adapter: SimulatedFillAdapter | None = None,
        controller: ExitController | None = None,
        curve: EquityCurve | None = None,
    ) -> None:
        self._adapter = adapter or SimulatedFillAdapter()
        self._controller = controller or ExitController(oms=_SimulatedOms())
        self._curve = curve or EquityCurve()

    @property
    def controller(self) -> ExitController:
        return self._controller

    def run_trade(
        self,
        *,
        intent: TradeIntent,
        market_price: Decimal,
        entry_equity: Decimal,
        exit_price: Decimal,
        quantity: Decimal,
        provenance: ShadowProvenance | None = None,
    ) -> dict[str, Any]:
        """Simulate one round trip; never touches a real venue."""
        fill = self._adapter.fill(intent=intent, market_price=market_price, quantity=quantity)
        position_id = f"shadow-{intent.intent_id}"
        ok, msg = self._controller.register_open_from_fill(
            position_id=position_id,
            symbol=intent.symbol,
            side=fill.side,
            intent=intent,
            order_result=fill,
        )
        if not ok:
            return {"registered": False, "message": msg}
        out = self._controller.handle_exit_trigger(
            position_id=position_id,
            trigger=ExitReason.TAKE_PROFIT,
        )
        gross_pnl = (exit_price - fill.fill_price) * quantity if fill.side == "long" else (fill.fill_price - exit_price) * quantity
        net_pnl = gross_pnl - fill.fee_usdt
        self._curve.append(equity_usdt=entry_equity + net_pnl, net_pnl_usdt=net_pnl)
        return {
            "position_id": position_id,
            "fill": fill,
            "exit": out,
            "gross_pnl_usdt": gross_pnl,
            "net_pnl_usdt": net_pnl,
            "provenance": provenance or ShadowProvenance(
                run_id=f"shadow-{uuid4().hex[:12]}",
                candidate_id=None,
                evidence_id=None,
                dataset_fingerprint=None,
                snapshot_manifest_id=None,
                code_fingerprint=_code_fingerprint(),
            ),
        }


class _SimulatedOms:
    """In-memory reduce-only closer for the shadow harness (never a venue)."""

    def __init__(self) -> None:
        self.closes: list[dict] = []

    def execute_reduce_only_close(self, **kwargs):
        self.closes.append(kwargs)
        from sigforge.contracts.execution import OrderResult

        return OrderResult(
            success=True,
            order_id=f"sim-close-{len(self.closes)}",
            amount=kwargs.get("amount"),
            message="simulated reduce-only close",
            close_execution_verified=True,
        )
