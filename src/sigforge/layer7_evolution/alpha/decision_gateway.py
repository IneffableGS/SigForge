"""Alpha Decision Gateway (Phase AL-3.1).

Pure deterministic validator: consumes alpha recommendations (AlphaScoreSet,
StrategySelection, AllocationRecommendation, regime context) and produces an
``AlphaDecision`` in ``validated`` or ``rejected`` state.

Boundary contract: the gateway NEVER evaluates kill switch / truth / safety,
never calls OMS / exchange, never auto-approves and never auto-executes. Those
authorities remain exclusively in RiskEngine / TradingSafetyGate /
OMS.execute_command, and the decision still requires the Decision Approval
Layer before any TradeIntent can be built.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sigforge.contracts.alpha_decision import (
    AlphaDecision,
    AlphaDecisionStatus,
)


@dataclass(frozen=True)
class AlphaDecisionGatewayConfig:
    min_samples: int = 10
    min_alpha_score: float | None = None
    min_confidence: float = 0.0
    min_alloc_weight: float = 0.05
    require_evidence: bool = False
    approval_timeout_sec: int = 1800


class AlphaDecisionGateway:
    """Deterministic, read-free builder of AlphaDecision objects."""

    def __init__(self, config: AlphaDecisionGatewayConfig | None = None) -> None:
        self._config = config or AlphaDecisionGatewayConfig()

    def build(
        self,
        *,
        alpha_scores: Any,
        strategy_selection: Any,
        allocation: Any,
        strategy_id: str,
        symbol: str,
        direction: str = "long",
        regime_context: Any = "",
        decision_id: str | None = None,
        now: datetime | None = None,
    ) -> AlphaDecision:
        """Build a validated (or rejected) AlphaDecision from recommendations."""

        now = now or datetime.now(timezone.utc)
        scores = self._family_scores(alpha_scores)
        selection = self._selection_map(strategy_selection)
        alloc = self._allocation_map(allocation)
        regime_label, regime_weights = self._regime_context(regime_context)

        evidence: dict[str, Any] = {}
        reason_codes: list[str] = []

        score_obj = scores.get(strategy_id)
        samples = int(getattr(score_obj, "samples", 0) or 0)
        alpha_score = self._opt_float(getattr(score_obj, "score", None))
        ic = self._opt_float(getattr(score_obj, "ic", None))
        stability = self._opt_float(getattr(score_obj, "stability", None))
        drawdown = self._opt_float(getattr(score_obj, "drawdown", None))
        evidence.update(
            {
                "samples": samples,
                "ic": ic,
                "stability": stability,
                "drawdown": drawdown,
                "selection_weight": selection.get(strategy_id),
                "regime": regime_label,
                "regime_weights": regime_weights,
            }
        )

        if samples < self._config.min_samples:
            reason_codes.append("INSUFFICIENT_EVIDENCE")
        if self._config.require_evidence and alpha_score is None:
            reason_codes.append("EVIDENCE_MISSING")
        if (
            self._config.min_alpha_score is not None
            and alpha_score is not None
            and alpha_score < self._config.min_alpha_score
        ):
            reason_codes.append("SCORE_BELOW_FLOOR")

        confidence = self._opt_float(
            getattr(score_obj, "confidence", None)
        ) or 0.0
        if confidence < self._config.min_confidence:
            reason_codes.append("CONFIDENCE_BELOW_FLOOR")

        normalized_alloc, alloc_reasons = self._normalize_allocation(alloc)
        reason_codes.extend(alloc_reasons)

        if reason_codes:
            return AlphaDecision(
                decision_id=decision_id or f"alpha-{strategy_id}-{now:%Y%m%d%H%M%S}",
                strategy_id=strategy_id,
                symbol=symbol,
                direction=direction,
                alpha_score=alpha_score,
                regime_context={
                    "regime": regime_label,
                    "family_weights": regime_weights,
                },
                confidence=confidence,
                recommended_allocation=normalized_alloc,
                reason_codes=sorted(set(reason_codes)),
                evidence=evidence,
                approval_required=True,
                status=AlphaDecisionStatus.REJECTED,
                timestamp=now,
                valid_until=now + timedelta(seconds=self._config.approval_timeout_sec),
            )

        reason_codes.append("GATE_PASSED")
        return AlphaDecision(
            decision_id=decision_id or f"alpha-{strategy_id}-{now:%Y%m%d%H%M%S}",
            strategy_id=strategy_id,
            symbol=symbol,
            direction=direction,
            alpha_score=alpha_score,
            regime_context={
                "regime": regime_label,
                "family_weights": regime_weights,
            },
            confidence=confidence,
            recommended_allocation=normalized_alloc,
            reason_codes=sorted(set(reason_codes)),
            evidence=evidence,
            approval_required=True,
            status=AlphaDecisionStatus.VALIDATED,
            timestamp=now,
            valid_until=now + timedelta(seconds=self._config.approval_timeout_sec),
        )

    def _normalize_allocation(
        self,
        allocation: dict[str, float],
    ) -> tuple[dict[str, float], list[str]]:
        """Floor + normalize family weights; returns (weights, reason codes)."""

        reasons: list[str] = []
        if not allocation:
            return {}, ["ALLOCATION_MISSING"]
        values: dict[str, float] = {}
        for family, weight in allocation.items():
            w = self._opt_float(weight)
            if w is None or w < 0:
                reasons.append("ALLOCATION_INVALID")
                return {}, reasons
            values[str(family)] = w
        total = sum(values.values())
        if total <= 0:
            return {}, ["ALLOCATION_INVALID"]
        floor = self._config.min_alloc_weight
        floored = {k: max(floor, v / total) for k, v in values.items()}
        total = sum(floored.values())
        normalized = {k: round(v / total, 6) for k, v in floored.items()}
        return normalized, reasons

    @staticmethod
    def _family_scores(alpha_scores: Any) -> dict[str, Any]:
        if alpha_scores is None:
            return {}
        if hasattr(alpha_scores, "scores"):
            alpha_scores = alpha_scores.scores
        return {str(k): v for k, v in dict(alpha_scores).items()}

    @staticmethod
    def _selection_map(strategy_selection: Any) -> dict[str, float]:
        if strategy_selection is None:
            return {}
        weights = getattr(strategy_selection, "weights", None)
        if weights is None and isinstance(strategy_selection, dict):
            weights = strategy_selection
        return {str(k): float(v) for k, v in dict(weights or {}).items()}

    @staticmethod
    def _allocation_map(allocation: Any) -> dict[str, float]:
        if allocation is None:
            return {}
        if hasattr(allocation, "family_weights"):
            return {
                str(k): float(v)
                for k, v in dict(allocation.family_weights or {}).items()
            }
        if isinstance(allocation, dict):
            return {str(k): float(v) for k, v in allocation.items()}
        return {}

    @staticmethod
    def _regime_context(regime: Any) -> tuple[str, dict[str, float]]:
        if regime is None:
            return "", {}
        if isinstance(regime, str):
            return regime, {}
        label = str(getattr(regime, "regime", "") or "")
        weights = dict(getattr(regime, "family_weights", {}) or {})
        return label, {str(k): float(v) for k, v in weights.items()}

    @staticmethod
    def _opt_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
