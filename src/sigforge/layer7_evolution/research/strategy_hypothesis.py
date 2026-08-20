from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence


@dataclass(frozen=True)
class StrategyHypothesis:
    """A falsifiable economic hypothesis. No hypothesis -> no candidate."""

    hypothesis_id: str
    market: str
    symbol_scope: tuple[str, ...]
    direction_scope: Literal["long", "short", "both"]
    feature_set: str
    label_definition: str
    prediction_horizon: int
    intended_holding_period: int
    entry_rule: str
    exit_rule: str
    expected_edge_definition: str
    cost_model_version: str
    regime_scope: tuple[str, ...]
    evidence_version: str
    model_version: str
    feature_version: str
    research_window: str
    validation_protocol: str
    economic_rationale: str

    def validate(self) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if not self.hypothesis_id:
            reasons.append("MISSING_HYPOTHESIS_ID")
        if self.direction_scope not in {"long", "short", "both"}:
            reasons.append("INVALID_DIRECTION_SCOPE")
        if not self.symbol_scope:
            reasons.append("MISSING_SYMBOL_SCOPE")
        if not self.market:
            reasons.append("MISSING_MARKET")
        if not self.feature_set:
            reasons.append("MISSING_FEATURE_SET")
        if self.prediction_horizon <= 0:
            reasons.append("INVALID_PREDICTION_HORIZON")
        if self.intended_holding_period <= 0:
            reasons.append("INVALID_HOLDING_PERIOD")
        if self.prediction_horizon != self.intended_holding_period:
            reasons.append("HORIZON_MISMATCH")
        if not self.label_definition:
            reasons.append("MISSING_LABEL_DEFINITION")
        if not self.entry_rule:
            reasons.append("MISSING_ENTRY_RULE")
        if not self.exit_rule:
            reasons.append("MISSING_EXIT_RULE")
        if not self.expected_edge_definition:
            reasons.append("MISSING_EXPECTED_EDGE_DEFINITION")
        if not self.cost_model_version:
            reasons.append("MISSING_COST_MODEL_VERSION")
        if not self.economic_rationale:
            reasons.append("MISSING_ECONOMIC_RATIONALE")
        if not self.validation_protocol:
            reasons.append("MISSING_VALIDATION_PROTOCOL")
        if self.model_version and not self.feature_version:
            reasons.append("MODEL_WITHOUT_FEATURE_VERSION")
        return (not reasons, reasons)

    def scope_matches(
        self,
        *,
        symbol: str,
        horizon: int,
        regime: str,
        direction: str,
    ) -> bool:
        """A hypothesis only applies inside its declared symbol/horizon/regime/direction scope."""
        if symbol not in self.symbol_scope:
            return False
        if horizon != self.prediction_horizon:
            return False
        if self.regime_scope and self.regime_scope != ("all",) and regime not in self.regime_scope:
            return False
        if self.direction_scope != "both" and direction != self.direction_scope:
            return False
        return True


def hypothesis_scope_symbols(h: StrategyHypothesis) -> Sequence[str]:
    return h.symbol_scope


class StrategyHypothesisRegistry:
    """Append-only registry. Every candidate signal must resolve to one hypothesis."""

    def __init__(self) -> None:
        self._by_id: dict[str, StrategyHypothesis] = {}

    def register(self, hypothesis: StrategyHypothesis) -> StrategyHypothesis:
        valid, reasons = hypothesis.validate()
        if not valid:
            raise ValueError(f"invalid hypothesis: {reasons}")
        if hypothesis.hypothesis_id in self._by_id:
            raise ValueError(f"duplicate hypothesis id: {hypothesis.hypothesis_id}")
        self._by_id[hypothesis.hypothesis_id] = hypothesis
        return hypothesis

    def get(self, hypothesis_id: str) -> StrategyHypothesis | None:
        return self._by_id.get(hypothesis_id)

    def all(self) -> list[StrategyHypothesis]:
        return list(self._by_id.values())
