from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.bridge.schema import FillEngine
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.schema import TradeOutcome

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.persistence.repository import Repository

_EXIT_INTENTS = frozenset({"close", "reduce", "force_reduce", "reverse"})


class FillIngestService:
    """Bridge fill → EvaluationLedger projection (not OMS position truth).

    ADR-0206 / M3 S5: this service must **not** write authoritative Position /
    Fill books. Repository is optional and used only for entry-price lookup
    when computing PnL. OMS / ``pipeline._record_fill`` → ``OMS.record_fill``
    remains the sole truth write path for Repository fills/positions.
    """

    def __init__(
        self,
        bridge: SignalBridge,
        ledger: EvaluationLedger,
        bus: EventBus | None = None,
        repository: Repository | None = None,
    ) -> None:
        self._bridge = bridge
        self._ledger = ledger
        self._bus = bus
        # Read-only for PnL entry lookup — never save_position / record_fill here.
        self._repository = repository

    def ingest_pending(self) -> list[dict]:
        results: list[dict] = []
        outcomes: list[tuple[str, TradeOutcome]] = []

        for fill in self._bridge.list_fills(uningested=True):
            result, outcome = self._ingest_fill(fill)
            results.append(result)
            if outcome is not None:
                outcomes.append((fill["trace_id"], outcome))

        if self._bus and outcomes:
            asyncio.run(self._publish_outcomes(outcomes))

        return results

    async def ingest_pending_async(self) -> list[dict]:
        results: list[dict] = []
        outcomes: list[tuple[str, TradeOutcome]] = []

        for fill in self._bridge.list_fills(uningested=True):
            result, outcome = self._ingest_fill(fill)
            results.append(result)
            if outcome is not None:
                outcomes.append((fill["trace_id"], outcome))

        if self._bus and outcomes:
            await self._publish_outcomes(outcomes)

        return results

    def _ingest_fill(self, fill: dict) -> tuple[dict, TradeOutcome | None]:
        intent = self._bridge.get_intent(int(fill["signal_intent_id"]))
        if intent is None:
            self._bridge.mark_fill_ingested(int(fill["id"]))
            return (
                {
                    "fill_id": fill["id"],
                    "trace_id": fill["trace_id"],
                    "status": "skipped",
                    "reason": "intent_not_found",
                },
                None,
            )

        pnl_usdt, pnl_pct = self._compute_pnl(fill, intent)
        alpha_bps = self._alpha_bps(fill, intent, pnl_pct)
        meta = intent.get("metadata") or {}
        regime_probability = meta.get("regime_probability")
        if not isinstance(regime_probability, dict):
            regime_probability = None
        live_payload = {
            "alpha_bps": alpha_bps,
            "benchmark_bps": self._benchmark_bps_at_fill(meta, fill),
            "fill_id": fill["id"],
            "fill_price": fill["fill_price"],
            "amount": fill["amount"],
            "fee_usdt": fill["fee_usdt"],
            "slippage_bps": fill["slippage_bps"],
            "engine": fill["engine"],
            "success": fill["success"],
            "expected_edge_bps": intent.get("expected_edge_bps"),
            "side": intent.get("side"),
            "agent_votes": meta.get("agent_votes") or {},
            "regime_probability": regime_probability,
        }
        if pnl_usdt is not None:
            live_payload["pnl_usdt"] = float(pnl_usdt)
            live_payload["pnl_pct"] = pnl_pct
        bench = live_payload.get("benchmark_bps")
        if bench is not None:
            live_payload["excess_alpha_bps"] = alpha_bps - float(bench)

        kind = self._ledger_kind_for_fill(fill["engine"])
        self._ledger.append(
            trace_id=fill["trace_id"],
            symbol=intent["symbol"],
            kind=kind,
            regime=intent.get("regime", ""),
            payload=live_payload,
        )

        gap_bps = self._execution_gap_bps(fill, intent)
        if gap_bps is not None:
            self._ledger.append(
                trace_id=fill["trace_id"],
                symbol=intent["symbol"],
                kind="execution_gap",
                regime=intent.get("regime", ""),
                payload={
                    "gap_bps": gap_bps,
                    "alpha_bps": abs(gap_bps),
                    "fill_id": fill["id"],
                    "fill_price": fill["fill_price"],
                    "expected_price": self._expected_price(fill, intent),
                    "engine": fill["engine"],
                },
            )

        self._bridge.mark_fill_ingested(int(fill["id"]))

        outcome = TradeOutcome(
            trace_id=fill["trace_id"],
            symbol=intent["symbol"],
            success=bool(fill["success"]),
            side=str(intent.get("side") or "long"),
            pnl_usdt=pnl_usdt,
            pnl_pct=pnl_pct,
            agent_votes=meta.get("agent_votes") or {},
            regime=str(intent.get("regime") or ""),
            regime_probability=regime_probability,
            message=f"fill ingested engine={fill['engine']}",
        )
        return (
            {
                "fill_id": fill["id"],
                "trace_id": fill["trace_id"],
                "status": "ingested",
                "alpha_bps": alpha_bps,
                "execution_gap_bps": gap_bps,
            },
            outcome,
        )

    @staticmethod
    def _ledger_kind_for_fill(engine: str) -> str:
        if engine == FillEngine.PAPER:
            return "paper_alpha"
        if engine == FillEngine.FREQTRADE:
            return "ft_shadow_alpha"
        return "live_alpha"

    def _compute_pnl(self, fill: dict, intent: dict) -> tuple[Decimal | None, float]:
        if intent.get("intent_type") not in _EXIT_INTENTS:
            return None, 0.0

        fill_price = Decimal(str(fill["fill_price"]))
        amount = Decimal(str(fill["amount"]))
        if amount <= 0:
            return None, 0.0

        entry_price = self._entry_price(intent)
        if entry_price is None and self._repository is not None:
            position = self._repository.get_open_position_for_symbol(intent["symbol"])
            if position is not None:
                entry_price = position.entry_price
                if amount > position.size:
                    amount = position.size

        if entry_price is None or entry_price <= 0:
            return None, 0.0

        side = str(intent.get("side") or "long")
        if side == "short":
            pnl_usdt = (entry_price - fill_price) * amount
        else:
            pnl_usdt = (fill_price - entry_price) * amount

        pnl_usdt -= Decimal(str(fill.get("fee_usdt") or 0))
        notional = entry_price * amount
        pnl_pct = float(pnl_usdt / notional) if notional > 0 else 0.0
        return pnl_usdt, pnl_pct

    @staticmethod
    def _entry_price(intent: dict) -> Decimal | None:
        meta = intent.get("metadata") or {}
        raw = meta.get("entry_price")
        if raw is None:
            return None
        return Decimal(str(raw))

    @staticmethod
    def _benchmark_bps_at_fill(meta: dict, fill: dict) -> float | None:
        prices = meta.get("benchmark_prices_at_signal") or {}
        btc_start = prices.get("BTC/USDT")
        raw = fill.get("raw") or {}
        btc_end = raw.get("btc_price_at_fill") or raw.get("benchmark_price_at_fill")
        if btc_start and btc_end and float(btc_start) > 0:
            return (float(btc_end) / float(btc_start) - 1.0) * 10_000.0
        return None

    @staticmethod
    def _expected_price(fill: dict, intent: dict) -> float | None:
        meta = intent.get("metadata") or {}
        raw = fill.get("raw") or {}
        value = meta.get("expected_price")
        if value is None:
            value = raw.get("expected_price")
        if value is None:
            return None
        return float(value)

    def _execution_gap_bps(self, fill: dict, intent: dict) -> float | None:
        expected = self._expected_price(fill, intent)
        if expected is None or expected <= 0:
            return None

        fill_price = float(fill["fill_price"])
        side = str(intent.get("side") or "long")
        if side == "short":
            return (expected - fill_price) / expected * 10_000.0
        return (fill_price - expected) / expected * 10_000.0

    @staticmethod
    def _alpha_bps(fill: dict, intent: dict, pnl_pct: float) -> float:
        if pnl_pct != 0.0:
            return pnl_pct * 10_000.0

        notional = float(fill["fill_price"]) * float(fill["amount"])
        fee_bps = (float(fill.get("fee_usdt") or 0) / notional * 10_000.0) if notional > 0 else 0.0
        cost_bps = float(fill.get("slippage_bps") or 0) + fee_bps
        expected_edge = float(intent.get("expected_edge_bps") or 0)
        if intent.get("intent_type") in _EXIT_INTENTS:
            return -cost_bps
        return expected_edge - cost_bps

    async def _publish_outcomes(self, outcomes: list[tuple[str, TradeOutcome]]) -> None:
        if self._bus is None:
            return
        for trace_id, outcome in outcomes:
            await self._bus.publish(
                Event(
                    event_type=EventType.OUTCOME,
                    trace_id=trace_id,
                    source="layer5_execution.bridge.fill_ingest",
                    payload=outcome.model_dump(mode="json"),
                )
            )
