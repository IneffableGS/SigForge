from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyContext,
    StrategyDecision,
    StrategyRejectionReason,
)
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_EDGE_BUFFER_BPS


class StrategyEngine:
    """Fail-closed strategy decision authority.

    Owns direction, entry, expected-edge acceptance, position size, leverage,
    stop/take/max-holding policy and strategy-level exit decision. It never
    owns Safety / HITL / exchange execution / OMS truth / emergency flatten,
    and it never falls back to the legacy portfolio decision layer.
    """

    def __init__(
        self,
        *,
        min_net_edge_buffer_bps: Decimal = Decimal(str(PRODUCTION_EDGE_BUFFER_BPS)),
        min_confidence: Decimal = Decimal("0.5"),
        min_samples: int = 50,
        max_evidence_age_seconds: int = 3600,
        supported_regimes: frozenset[str] = frozenset({"trending", "ranging"}),
    ) -> None:
        self.min_net_edge_buffer_bps = min_net_edge_buffer_bps
        self.min_confidence = min_confidence
        self.min_samples = min_samples
        self.max_evidence_age_seconds = max_evidence_age_seconds
        self.supported_regimes = supported_regimes

    def decide(self, context: StrategyContext) -> StrategyDecision:
        now = context.market.timestamp

        if not context.market.symbol or now is None:
            return self._reject(context, StrategyRejectionReason.MARKET_DATA_UNAVAILABLE, "market data unavailable")

        cert = context.opportunity.certification_status
        if cert != "certified":
            reason = (
                StrategyRejectionReason.CERTIFICATION_REQUIRED
                if cert is None
                else StrategyRejectionReason.CERTIFICATION_FAILED
            )
            return self._reject(context, reason, f"certification={cert}")

        if context.research.evidence_ref is None or context.opportunity.evidence_id is None:
            return self._reject(context, StrategyRejectionReason.EVIDENCE_INVALID, "missing evidence reference")

        if context.research.horizon is None or context.opportunity.scope_horizon != context.research.horizon:
            return self._reject(context, StrategyRejectionReason.HORIZON_MISMATCH, "prediction horizon != opportunity scope")

        if context.market.regime is None or context.market.regime not in self.supported_regimes:
            return self._reject(context, StrategyRejectionReason.REGIME_UNSUPPORTED, f"regime={context.market.regime}")

        if not self._evidence_scope_matches(context):
            return self._reject(context, StrategyRejectionReason.EVIDENCE_INVALID, "evidence scope mismatch")

        if context.research.evidence_timestamp is not None:
            age = (now - context.research.evidence_timestamp).total_seconds()
            if age > self.max_evidence_age_seconds:
                return self._reject(context, StrategyRejectionReason.SIGNAL_EXPIRED, f"evidence age {age:.0f}s")

        if context.research.expected_cost_bps is None or context.research.expected_net_edge_bps is None:
            return self._reject(context, StrategyRejectionReason.COST_UNAVAILABLE, "expected cost/net edge unavailable")

        if context.research.expected_net_edge_bps <= 0:
            return self._reject(context, StrategyRejectionReason.NEGATIVE_NET_EDGE, f"net_edge={context.research.expected_net_edge_bps}")

        # Per-trade edge gate (layered certification standard, CHG-2026-11-012): 22 = 17 cost + 5
        # buffer is a per-trade gross requirement, so the expected net edge after this trade's
        # cost must clear the buffer. The statistical verdict (formerly a re-check of the research
        # CI low against 22 here) belongs to certification, already required above.
        if context.research.expected_net_edge_bps < self.min_net_edge_buffer_bps:
            return self._reject(
                context, StrategyRejectionReason.EDGE_BELOW_COST_BUFFER,
                f"net_edge={context.research.expected_net_edge_bps} < buffer={self.min_net_edge_buffer_bps}")

        if context.opportunity.sample_count is None or context.opportunity.sample_count < self.min_samples:
            return self._reject(context, StrategyRejectionReason.INSUFFICIENT_SAMPLE, f"samples={context.opportunity.sample_count}")

        if context.research.confidence is None or context.research.confidence < self.min_confidence:
            return self._reject(context, StrategyRejectionReason.INSUFFICIENT_CONFIDENCE, f"confidence={context.research.confidence}")

        if context.market.liquidity_usdt is not None and context.market.liquidity_usdt <= 0:
            return self._reject(context, StrategyRejectionReason.LIQUIDITY_INSUFFICIENT, "liquidity unavailable")

        if context.risk.existing_exposure_usdt != 0:
            return self._reject(context, StrategyRejectionReason.POSITION_ALREADY_OPEN, f"exposure={context.risk.existing_exposure_usdt}")

        if context.risk.equity_usdt <= 0 or (context.risk.available_balance_usdt is not None and context.risk.available_balance_usdt <= 0):
            return self._reject(context, StrategyRejectionReason.RISK_BUDGET_EXCEEDED, "insufficient equity/balance")

        allowed = context.risk.allowed_leverage
        max_lev = context.risk.max_leverage
        if allowed is None or max_lev is None or allowed <= 0 or max_lev <= 0:
            return self._reject(context, StrategyRejectionReason.LEVERAGE_UNSAFE, "no valid leverage limits")
        leverage = min(int(allowed), int(max_lev))

        direction = self._direction(context)
        if direction is None:
            return self._reject(context, StrategyRejectionReason.DIRECTION_NOT_PROVEN, "direction not proven")

        notional = self._notional(context)
        if notional is None:
            return self._reject(context, StrategyRejectionReason.RISK_BUDGET_EXCEEDED, "position size unavailable")
        if context.risk.max_position_usdt is not None and notional > context.risk.max_position_usdt:
            return self._reject(context, StrategyRejectionReason.RISK_BUDGET_EXCEEDED, f"notional={notional} > max={context.risk.max_position_usdt}")
        if (
            context.opportunity.take_profit_pct is None
            or context.opportunity.take_profit_pct <= 0
        ):
            return self._reject(context, StrategyRejectionReason.RISK_BUDGET_EXCEEDED, "missing take profit")

        return self._build_open(context, direction, leverage, notional)

    def _evidence_scope_matches(self, context: StrategyContext) -> bool:
        return context.opportunity.scope_symbol == context.market.symbol

    def _direction(self, context: StrategyContext) -> str | None:
        scope = context.opportunity.scope_direction
        prob = context.research.probability
        if scope in {"long", "short"}:
            return scope
        if prob is not None:
            return "long" if prob > Decimal("0.5") else "short"
        return None

    def _notional(self, context: StrategyContext) -> Decimal | None:
        # Risk-budget sizing contract: notional = equity * risk_pct / stop_pct.
        # Missing/invalid risk inputs fail closed (never a silent default).
        risk_pct = context.opportunity.risk_budget_pct
        stop_pct = context.opportunity.stop_distance_pct
        if (
            risk_pct is None
            or stop_pct is None
            or risk_pct <= 0
            or stop_pct <= 0
        ):
            return None
        notional = context.risk.equity_usdt * risk_pct / stop_pct
        if context.risk.max_position_usdt is not None and notional > context.risk.max_position_usdt:
            notional = context.risk.max_position_usdt
        if notional <= 0:
            return None
        return notional

    def _build_open(self, context: StrategyContext, direction: str, leverage: int, notional: Decimal) -> StrategyDecision:
        expiry = context.market.timestamp + timedelta(seconds=300)
        stop_pct = context.opportunity.stop_distance_pct
        take_pct = context.opportunity.take_profit_pct
        risk_pct = context.opportunity.risk_budget_pct
        return StrategyDecision(
            action=StrategyAction.OPEN_LONG if direction == "long" else StrategyAction.OPEN_SHORT,
            direction=direction,
            expected_gross_edge_bps=context.research.expected_gross_edge_bps,
            expected_cost_bps=context.research.expected_cost_bps,
            expected_net_edge_bps=context.research.expected_net_edge_bps,
            net_edge_ci_low_bps=context.opportunity.ci_low_bps,
            net_edge_ci_high_bps=context.opportunity.ci_high_bps,
            confidence=context.research.confidence,
            horizon=context.research.horizon,
            stop_distance_bps=stop_pct * Decimal("10000") if stop_pct is not None else None,
            stop_distance_pct=stop_pct,
            take_profit_bps=take_pct * Decimal("10000") if take_pct is not None else None,
            take_profit_pct=take_pct,
            risk_budget_pct=risk_pct,
            max_holding_seconds=context.research.horizon * 3600,
            exit_policy_ref="stop_take_time_reversal",
            risk_budget_usdt=notional,
            position_size=notional / context.risk.equity_usdt,
            notional_usdt=notional,
            leverage=leverage,
            candidate_id=context.opportunity.candidate_id,
            certification_id=context.opportunity.certification_status,
            evidence_id=context.opportunity.evidence_id,
            model_version=context.research.model_version,
            feature_version=context.research.feature_version,
            regime=context.market.regime,
            decision_timestamp=context.market.timestamp,
            expiry=expiry,
            decision_reason=f"certified positive net edge ci_low={context.opportunity.ci_low_bps}",
            entry_reason=f"direction={direction} net_edge={context.research.expected_net_edge_bps}",
        )

    def _reject(self, context: StrategyContext, reason: StrategyRejectionReason, detail: str) -> StrategyDecision:
        return StrategyDecision(
            action=StrategyAction.REJECT,
            candidate_id=context.opportunity.candidate_id,
            evidence_id=context.opportunity.evidence_id,
            model_version=context.research.model_version,
            feature_version=context.research.feature_version,
            regime=context.market.regime,
            decision_timestamp=context.market.timestamp,
            decision_reason=detail,
            rejection_reason=reason,
        )
