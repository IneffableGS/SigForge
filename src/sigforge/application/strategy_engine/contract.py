from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_timestamp,
    fingerprint,
)


@dataclass(frozen=True)
class ExitPlan:
    """Explicit exit/risk contract for an OPEN decision (no silent defaults)."""

    risk_budget_pct: Decimal
    stop_distance_pct: Decimal
    take_profit_pct: Decimal

    def validate(self) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if self.risk_budget_pct is None or self.risk_budget_pct <= 0:
            reasons.append("INVALID_RISK_BUDGET_PCT")
        if self.stop_distance_pct is None or self.stop_distance_pct <= 0:
            reasons.append("INVALID_STOP_DISTANCE_PCT")
        if self.take_profit_pct is None or self.take_profit_pct <= 0:
            reasons.append("INVALID_TAKE_PROFIT_PCT")
        return (not reasons, reasons)


class StrategyAction(StrEnum):
    OPEN_LONG = "open_long"
    OPEN_SHORT = "open_short"
    HOLD = "hold"
    REJECT = "reject"


class StrategyRejectionReason(StrEnum):
    NO_ALPHA = "NO_ALPHA"
    NEGATIVE_NET_EDGE = "NEGATIVE_NET_EDGE"
    EDGE_BELOW_COST_BUFFER = "EDGE_BELOW_COST_BUFFER"
    INSUFFICIENT_CONFIDENCE = "INSUFFICIENT_CONFIDENCE"
    INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
    CERTIFICATION_REQUIRED = "CERTIFICATION_REQUIRED"
    CERTIFICATION_FAILED = "CERTIFICATION_FAILED"
    COST_UNAVAILABLE = "COST_UNAVAILABLE"
    MARKET_DATA_UNAVAILABLE = "MARKET_DATA_UNAVAILABLE"
    HORIZON_MISMATCH = "HORIZON_MISMATCH"
    LIQUIDITY_INSUFFICIENT = "LIQUIDITY_INSUFFICIENT"
    RISK_BUDGET_EXCEEDED = "RISK_BUDGET_EXCEEDED"
    LEVERAGE_UNSAFE = "LEVERAGE_UNSAFE"
    PORTFOLIO_EXPOSURE_EXCEEDED = "PORTFOLIO_EXPOSURE_EXCEEDED"
    POSITION_ALREADY_OPEN = "POSITION_ALREADY_OPEN"
    SIGNAL_EXPIRED = "SIGNAL_EXPIRED"
    REGIME_UNSUPPORTED = "REGIME_UNSUPPORTED"
    DIRECTION_NOT_PROVEN = "DIRECTION_NOT_PROVEN"
    EVIDENCE_INVALID = "EVIDENCE_INVALID"


@dataclass(frozen=True)
class MarketContext:
    """Market/venue state at decision time; microstructure is Optional."""

    symbol: str
    timestamp: datetime
    regime: str | None = None
    liquidity_usdt: Decimal | None = None
    spread_bps: Decimal | None = None
    volatility: Decimal | None = None
    funding_rate: Decimal | None = None
    orderbook_microstructure: Any | None = None


@dataclass(frozen=True)
class ResearchAlphaContext:
    """Research/alpha signal with cost + evidence provenance."""

    probability: Decimal | None = None
    expected_return: Decimal | None = None
    expected_gross_edge_bps: Decimal | None = None
    expected_cost_bps: Decimal | None = None
    expected_net_edge_bps: Decimal | None = None
    confidence: Decimal | None = None
    horizon: int | None = None
    model_version: str | None = None
    feature_version: str | None = None
    calibration_metadata: dict[str, Any] | None = None
    evidence_ref: str | None = None
    evidence_timestamp: datetime | None = None
    long_evidence: Any | None = None
    short_evidence: Any | None = None


@dataclass(frozen=True)
class EconomicOpportunityContext:
    """A tradable economic hypothesis with certification scope + CI."""

    candidate_id: str | None = None
    certification_status: str | None = None
    ci_low_bps: Decimal | None = None
    ci_high_bps: Decimal | None = None
    net_edge_bps: Decimal | None = None
    sample_count: int | None = None
    scope_symbol: str | None = None
    scope_horizon: int | None = None
    scope_regime: str | None = None
    scope_direction: str | None = None
    evidence_id: str | None = None
    risk_budget_pct: Decimal | None = None
    stop_distance_pct: Decimal | None = None
    take_profit_pct: Decimal | None = None


@dataclass(frozen=True)
class RiskContext:
    """Account/portfolio risk state available to the strategy layer."""

    equity_usdt: Decimal
    available_balance_usdt: Decimal | None = None
    existing_exposure_usdt: Decimal = Decimal("0")
    portfolio_exposure_usdt: Decimal = Decimal("0")
    max_position_usdt: Decimal | None = None
    max_loss_usdt: Decimal | None = None
    max_daily_loss_usdt: Decimal | None = None
    drawdown_pct: Decimal | None = None
    correlation: Decimal | None = None
    allowed_leverage: int = 1
    max_leverage: int = 3
    margin_mode: str | None = None
    liquidation_constraints: dict[str, Any] | None = None


@dataclass(frozen=True)
class StrategyContext:
    market: MarketContext
    research: ResearchAlphaContext
    opportunity: EconomicOpportunityContext
    risk: RiskContext
    strategy_id: str | None = None


@dataclass(frozen=True)
class StrategyDecision:
    """Auditable, fail-closed strategy decision (the future single authority)."""

    action: StrategyAction
    direction: Literal["long", "short"] | None = None
    entry_price_basis: Decimal | None = None
    expected_gross_edge_bps: Decimal | None = None
    expected_cost_bps: Decimal | None = None
    expected_net_edge_bps: Decimal | None = None
    net_edge_ci_low_bps: Decimal | None = None
    net_edge_ci_high_bps: Decimal | None = None
    confidence: Decimal | None = None
    horizon: int | None = None
    stop_distance_bps: Decimal | None = None
    stop_distance_pct: Decimal | None = None
    take_profit_bps: Decimal | None = None
    take_profit_pct: Decimal | None = None
    risk_budget_pct: Decimal | None = None
    max_holding_seconds: int | None = None
    exit_policy_ref: str | None = None
    risk_budget_usdt: Decimal | None = None
    position_size: Decimal | None = None
    notional_usdt: Decimal | None = None
    leverage: int = 1
    margin_required_usdt: Decimal | None = None
    liquidation_info: dict[str, Any] | None = None
    strategy_id: str | None = None
    candidate_id: str | None = None
    certification_id: str | None = None
    evidence_id: str | None = None
    model_version: str | None = None
    feature_version: str | None = None
    regime: str | None = None
    decision_timestamp: datetime | None = None
    expiry: datetime | None = None
    decision_reason: str | None = None
    entry_reason: str | None = None
    rejection_reason: StrategyRejectionReason | None = None
    authority_id: str | None = None
    certification_decision_ref: str | None = None
    certification_decision_fingerprint: str | None = None
    strategy_identity: str | None = None
    strategy_version: str | None = None
    evidence_identity_ref: str | None = None
    strategy_decision_id: str = ""
    strategy_decision_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.strategy_decision_id:
            object.__setattr__(
                self, "strategy_decision_id", fingerprint(self.canonical_payload())
            )
        if not self.strategy_decision_fingerprint:
            object.__setattr__(
                self, "strategy_decision_fingerprint", self.strategy_decision_id
            )

    @staticmethod
    def _canonical_value(value: Any, field_name: str = "") -> Any:
        if isinstance(value, Decimal):
            return canonical_decimal(value, field=field_name)
        if isinstance(value, datetime):
            return canonical_timestamp(value.isoformat(), field=field_name)
        if isinstance(value, StrEnum):
            return value.value
        if isinstance(value, dict):
            return {
                str(key): StrategyDecision._canonical_value(item, f"{field_name}.{key}")
                for key, item in sorted(value.items())
            }
        if isinstance(value, (list, tuple)):
            return [StrategyDecision._canonical_value(item, field_name) for item in value]
        return value

    def canonical_payload(self) -> dict[str, Any]:
        """Canonical identity payload; historical timestamps are excluded."""
        excluded = {
            "decision_timestamp",
            "created_at",
            "recorded_at",
            "observed_at",
            # Legacy/non-canonical identity carriers remain metadata only.
            "strategy_id",
            "model_version",
            "feature_version",
            "evidence_id",
            "evidence_identity_ref",
            "certification_id",
            "strategy_decision_id",
            "strategy_decision_fingerprint",
        }
        payload: dict[str, Any] = {}
        for item in fields(self):
            if item.name in excluded:
                continue
            payload[item.name] = self._canonical_value(
                getattr(self, item.name), item.name
            )
        payload["fingerprint_target"] = "strategy_decision_v1"
        return payload

    def to_dict(self) -> dict[str, Any]:
        def encode(value: Any) -> Any:
            if isinstance(value, Decimal):
                return str(value)
            if isinstance(value, datetime):
                return value.isoformat()
            if isinstance(value, StrEnum):
                return value.value
            if isinstance(value, dict):
                return {key: encode(item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return [encode(item) for item in value]
            return value

        return encode(asdict(self))

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "StrategyDecision":
        values = dict(payload)
        decimal_fields = {
            "entry_price_basis",
            "expected_gross_edge_bps",
            "expected_cost_bps",
            "expected_net_edge_bps",
            "net_edge_ci_low_bps",
            "net_edge_ci_high_bps",
            "confidence",
            "stop_distance_bps",
            "stop_distance_pct",
            "take_profit_bps",
            "take_profit_pct",
            "risk_budget_pct",
            "risk_budget_usdt",
            "position_size",
            "notional_usdt",
            "margin_required_usdt",
        }
        for name in decimal_fields:
            if values.get(name) is not None:
                values[name] = Decimal(str(values[name]))
        for name in ("decision_timestamp", "expiry"):
            if values.get(name):
                values[name] = datetime.fromisoformat(str(values[name]))
        if values.get("action") is not None:
            values["action"] = StrategyAction(values["action"])
        if values.get("rejection_reason") is not None:
            values["rejection_reason"] = StrategyRejectionReason(
                values["rejection_reason"]
            )
        return cls(**values)

    def is_explainable(self) -> bool:
        if self.action in (StrategyAction.REJECT, StrategyAction.HOLD):
            return self.rejection_reason is not None or self.decision_reason is not None
        required = (
            self.direction,
            self.expected_gross_edge_bps,
            self.expected_cost_bps,
            self.expected_net_edge_bps,
            self.net_edge_ci_low_bps,
            self.confidence,
            self.horizon,
            self.stop_distance_bps,
            self.take_profit_bps,
            self.max_holding_seconds,
            self.exit_policy_ref,
            self.risk_budget_usdt,
            self.position_size,
            self.notional_usdt,
            self.leverage,
            self.candidate_id,
            self.evidence_id,
            self.model_version,
            self.feature_version,
            self.regime,
            self.decision_reason,
        )
        return all(v is not None for v in required)

    def to_intent_metadata(self) -> "StrategyIntentMetadata":
        return StrategyIntentMetadata(
            strategy_decision_id=self.strategy_decision_id,
            candidate_id=self.candidate_id,
            certification_id=self.certification_id,
            evidence_id=self.evidence_id,
            model_version=self.model_version,
            feature_version=self.feature_version,
            regime=self.regime,
            horizon=self.horizon,
            expected_return=self.expected_gross_edge_bps,
            expected_gross_edge_bps=self.expected_gross_edge_bps,
            expected_cost_bps=self.expected_cost_bps,
            expected_net_edge_bps=self.expected_net_edge_bps,
            net_edge_ci_low_bps=self.net_edge_ci_low_bps,
            net_edge_ci_high_bps=self.net_edge_ci_high_bps,
            confidence=self.confidence,
            risk_budget_usdt=self.risk_budget_usdt,
            stop_distance_bps=self.stop_distance_bps,
            stop_distance_pct=self.stop_distance_pct,
            take_profit_bps=self.take_profit_bps,
            take_profit_pct=self.take_profit_pct,
            risk_budget_pct=self.risk_budget_pct,
            max_holding_seconds=self.max_holding_seconds,
            position_size=self.position_size,
            notional_usdt=self.notional_usdt,
            leverage=self.leverage,
            margin_required_usdt=self.margin_required_usdt,
            decision_reason=self.decision_reason,
            entry_reason=self.entry_reason,
            expiry=self.expiry,
        )


@dataclass(frozen=True)
class StrategyIntentMetadata:
    """Future TradeIntent metadata contract (merged into TradeIntent later)."""

    strategy_decision_id: str | None = None
    candidate_id: str | None = None
    certification_id: str | None = None
    evidence_id: str | None = None
    model_version: str | None = None
    feature_version: str | None = None
    regime: str | None = None
    horizon: int | None = None
    expected_return: Decimal | None = None
    expected_gross_edge_bps: Decimal | None = None
    expected_cost_bps: Decimal | None = None
    expected_net_edge_bps: Decimal | None = None
    net_edge_ci_low_bps: Decimal | None = None
    net_edge_ci_high_bps: Decimal | None = None
    confidence: Decimal | None = None
    risk_budget_usdt: Decimal | None = None
    stop_distance_bps: Decimal | None = None
    stop_distance_pct: Decimal | None = None
    take_profit_bps: Decimal | None = None
    take_profit_pct: Decimal | None = None
    risk_budget_pct: Decimal | None = None
    max_holding_seconds: int | None = None
    position_size: Decimal | None = None
    notional_usdt: Decimal | None = None
    leverage: int = 1
    margin_required_usdt: Decimal | None = None
    decision_reason: str | None = None
    entry_reason: str | None = None
    expiry: datetime | None = None
