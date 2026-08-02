# src/sigforge/layer7_evolution/alpha/hypothesis_registry.py
"""Alpha Hypothesis Registry.

Formal registry for Alpha hypotheses with five required elements:
source, expected direction, effective regime, falsifiable IC range, invalidation condition.
Each hypothesis gets a stable hypothesis_id (e.g. H01, H02) used across
Scorecard, Governance Gate, and Pruning pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


RegimeLabel = Literal["trending", "ranging", "high_volatility", "event_risk", "all"]
HypothesisStatus = Literal["backlog", "validating", "passed", "shadow", "small_capital", "production", "killed"]


@dataclass(frozen=True)
class AlphaHypothesis:
    """A falsifiable Alpha hypothesis with five required elements.

    Per CONTEXT.md / ubiquitous language:
    - source: where the alpha comes from (factor, signal, model)
    - expected_direction: long/short/neutral expected bias
    - effective_regime: which regime(s) this hypothesis is valid in
    - falsifiable_ic_range: (lower, upper) IC range that would falsify
    - invalidation_condition: when this hypothesis is considered dead
    """
    hypothesis_id: str
    name: str
    source: str
    expected_direction: Literal["long", "short", "neutral"]
    effective_regime: RegimeLabel
    falsifiable_ic_range: tuple[float, float]
    invalidation_condition: str
    status: HypothesisStatus = "backlog"
    description: str = ""


# Built-in hypotheses (formal registry)
_BUILTIN_HYPOTHESES: list[AlphaHypothesis] = [
    AlphaHypothesis(
        hypothesis_id="H01",
        name="Funding Extreme Mean Reversion",
        source="funding_zscore",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description="When funding rate z-score reaches extreme, price reverts. Single-leg (no delta-neutral).",
    ),
    AlphaHypothesis(
        hypothesis_id="H02",
        name="Orderbook Imbalance Momentum",
        source="ob_imbalance",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.01, 0.01),
        invalidation_condition="IC below 0.01 for 200+ samples or kill ratio > 0.6 in pruning window",
        description="Orderbook bid/ask imbalance predicts short-term price direction.",
    ),
    AlphaHypothesis(
        hypothesis_id="H03",
        name="Trend Following MA Crossover",
        source="ma_crossover",
        expected_direction="long",
        effective_regime="trending",
        falsifiable_ic_range=(-0.015, 0.015),
        invalidation_condition="IC negative in trending regime for 200+ samples",
        description="MA20/MA50 crossover captures trend continuation in trending regime.",
    ),
    AlphaHypothesis(
        hypothesis_id="H04",
        name="Volatility Breakout",
        source="volatility_breakout",
        expected_direction="long",
        effective_regime="high_volatility",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC negative in high_volatility regime for 200+ samples",
        description="Volatility expansion precedes directional breakout in high_vol regime.",
    ),
    AlphaHypothesis(
        hypothesis_id="H05",
        name="Event Risk Sentiment Reversal",
        source="news_sentiment",
        expected_direction="short",
        effective_regime="event_risk",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC positive (wrong direction) in event_risk for 100+ samples",
        description="Extreme news sentiment events trigger short-term price reversal.",
    ),
]


class HypothesisRegistry:
    """Registry for Alpha hypotheses.

    Provides lookup by hypothesis_id and iteration over all registered hypotheses.
    Used by Scorecard, Governance Gate, and Pruning pipeline.
    """

    def __init__(self, hypotheses: list[AlphaHypothesis] | None = None) -> None:
        self._hypotheses: dict[str, AlphaHypothesis] = {}
        for h in (hypotheses or _BUILTIN_HYPOTHESES):
            self.register(h)

    def register(self, hypothesis: AlphaHypothesis) -> None:
        if hypothesis.hypothesis_id in self._hypotheses:
            raise ValueError(f"Hypothesis {hypothesis.hypothesis_id} already registered")
        self._hypotheses[hypothesis.hypothesis_id] = hypothesis

    def get(self, hypothesis_id: str) -> AlphaHypothesis | None:
        return self._hypotheses.get(hypothesis_id)

    def all(self) -> list[AlphaHypothesis]:
        return list(self._hypotheses.values())

    def by_status(self, status: HypothesisStatus) -> list[AlphaHypothesis]:
        return [h for h in self._hypotheses.values() if h.status == status]

    def by_regime(self, regime: str) -> list[AlphaHypothesis]:
        return [
            h for h in self._hypotheses.values()
            if h.effective_regime == regime or h.effective_regime == "all"
        ]

    def update_status(self, hypothesis_id: str, status: HypothesisStatus) -> AlphaHypothesis | None:
        """Update a hypothesis status (e.g. from GateVerdict). Returns updated hypothesis."""
        old = self._hypotheses.get(hypothesis_id)
        if old is None:
            return None
        updated = AlphaHypothesis(
            hypothesis_id=old.hypothesis_id,
            name=old.name,
            source=old.source,
            expected_direction=old.expected_direction,
            effective_regime=old.effective_regime,
            falsifiable_ic_range=old.falsifiable_ic_range,
            invalidation_condition=old.invalidation_condition,
            status=status,
            description=old.description,
        )
        self._hypotheses[hypothesis_id] = updated
        return updated


# strategy_source tag for TradeIntent / Outcome attribution
@dataclass(frozen=True)
class StrategySourceTag:
    """Strategy attribution tag for TradeIntent and Outcome.

    Per CONTEXT.md: used for Strategy Bandit weight re-injection.
    Maps a TradeIntent to its originating Alpha hypothesis.
    """
    hypothesis_id: str
    agent_id: str = ""
    regime: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "agent_id": self.agent_id,
            "regime": self.regime,
        }
