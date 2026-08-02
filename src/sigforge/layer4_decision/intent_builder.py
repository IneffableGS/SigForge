from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.ai_output import AiOutputLevel, GovernanceLevel
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import TradeDecision


_ACTION_TO_INTENT = {
    "open_long": IntentType.OPEN_LONG,
    "open_short": IntentType.OPEN_SHORT,
    "add": IntentType.ADD,
    "close": IntentType.CLOSE,
    "reduce": IntentType.FORCE_REDUCE,
    "reverse": IntentType.REVERSE,
    "hold": None,
}


class TradeIntentBuilder:
    def __init__(self, *, governance_enabled: bool = False) -> None:
        self._governance_enabled = governance_enabled

    def build(
        self,
        source: IntentSource,
        decision_or_payload: TradeDecision,
        *,
        snapshot: MarketSnapshot | None = None,
        agent_votes: dict | None = None,
        dissent: list[str] | None = None,
        prediction_ref: str | None = None,
        signal_ref: str | None = None,
        correlation_id: str | None = None,
        ai_output_level: AiOutputLevel | None = None,
        governance_level: GovernanceLevel | None = None,
        approval_timeout_sec: int = 300,
    ) -> TradeIntent | None:
        """Build an intent from a decision.

        When ``governance_enabled`` (M5 flag): only Target ``governance_level`` L3
        may produce a TradeIntent for AI sources. Legacy ``ai_output_level`` is
        ignored as authority (C-M5-6) — callers must translate via Adapter first.
        When flag off: M1 ignore-level behavior (compat / rollback).
        """
        del ai_output_level  # never authoritative (C-M5-6)
        if self._governance_enabled and source is IntentSource.AI:
            if governance_level is not GovernanceLevel.L3:
                return None

        decision = decision_or_payload
        intent_type = _ACTION_TO_INTENT.get(decision.action)
        if intent_type is None:
            return None

        price = 0.0
        if snapshot is not None:
            price = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv)).get("price", 0.0)
        now = datetime.now(timezone.utc)

        strategy_source = None
        if isinstance(agent_votes, dict):
            for agent_id, vote in agent_votes.items():
                if isinstance(vote, dict) and "hypothesis_id" in vote:
                    strategy_source = {
                        "hypothesis_id": vote["hypothesis_id"],
                        "agent_id": agent_id,
                    }
                    break

        return TradeIntent(
            intent_id=f"sig-{uuid.uuid4().hex[:12]}",
            symbol=decision.symbol,
            intent_type=intent_type,
            intent_source=source,
            correlation_id=correlation_id,
            prediction_ref=prediction_ref,
            signal_ref=signal_ref,
            confidence=round(decision.confidence, 3),
            entry=EntrySpec(
                type="limit",
                price=Decimal(str(round(price, 8))) if price else None,
                size_pct_equity=Decimal(str(round(decision.position_size, 4))),
            ),
            exit=ExitSpec(
                stop_loss_pct=Decimal(str(round(decision.stop_loss_pct, 4))),
                take_profit_pct=Decimal(str(round(decision.take_profit_pct, 4))),
            ),
            valid_until=now + timedelta(seconds=approval_timeout_sec),
            agent_votes=agent_votes or {},
            dissent=dissent or [],
            thesis_summary=decision.rationale,
            leverage=decision.leverage,
            strategy_source=strategy_source,
        )
