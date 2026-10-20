# src/sigforge/layer7_evolution/alpha/hypothesis_registry.py
"""Alpha Hypothesis Registry.

Formal registry for Alpha hypotheses with five required elements:
source, expected direction, effective regime, falsifiable IC range, invalidation condition.
Each hypothesis gets a stable hypothesis_id (e.g. H01, H02) used across
Scorecard, Governance Gate, and Pruning pipeline.

Architecture (ADR-EP1 #6 / AD-5): the Registry is a RUNTIME PROJECTION.
The Lifecycle Ledger is the source of truth; status changes are appended as
HypothesisTransitionEvents and the in-memory dict is a cache rebuilt from the
ledger on startup.
"""
from __future__ import annotations

import json

from dataclasses import dataclass
from typing import Literal

from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)


RegimeLabel = Literal["trending", "ranging", "high_volatility", "all"]
HypothesisStatus = Literal["backlog", "validating", "passed", "shadow", "small_capital", "production", "killed"]


@dataclass(frozen=True)
class AlphaHypothesis:
    """A falsifiable Alpha hypothesis with five required elements.

    Per docs/glossary.md / ubiquitous language:
    - source: where the alpha comes from (factor, signal, model)
    - expected_direction: long/short/neutral/both expected bias. ``both`` means
      the signal carries its own long/short direction per observation, so the
      raw directional IC is already canonical (identity normalization).
    - effective_regime: which regime(s) this hypothesis is valid in
    - falsifiable_ic_range: (lower, upper) IC range that would falsify
    - invalidation_condition: when this hypothesis is considered dead
    """
    hypothesis_id: str
    name: str
    source: str
    expected_direction: Literal["long", "short", "neutral", "both"]
    effective_regime: RegimeLabel
    falsifiable_ic_range: tuple[float, float]
    invalidation_condition: str
    source_type: Literal["", "factor", "signal", "model"] = ""
    symbol: str = ""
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
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC positive (wrong direction) under event/sentiment domain for 100+ samples",
        description=(
            "Event-domain hypothesis (migrated from regime=event_risk): extreme "
            "news sentiment events trigger short-term price reversal."
        ),
    ),
]


class HypothesisRegistry:
    """Runtime projection over the Hypothesis Lifecycle Ledger.

    Provides lookup by hypothesis_id and iteration over all registered hypotheses.
    Used by Scorecard, Governance Gate, and Pruning pipeline. Status writes go
    through the ledger; the in-memory dict is a cache.
    """

    def __init__(
        self,
        hypotheses: list[AlphaHypothesis] | None = None,
        *,
        ledger: LifecycleLedger | None = None,
    ) -> None:
        self._hypotheses: dict[str, AlphaHypothesis] = {}
        self._ledger = ledger or LifecycleLedger()
        for h in (hypotheses or _BUILTIN_HYPOTHESES):
            self.register(h)

    @property
    def ledger(self) -> LifecycleLedger:
        """The Lifecycle Ledger backing this registry (source of truth)."""
        return self._ledger

    def register(
        self, hypothesis: AlphaHypothesis, *, creation_evidence: str = "initial registration",
    ) -> None:
        if hypothesis.hypothesis_id in self._hypotheses:
            raise ValueError(f"Hypothesis {hypothesis.hypothesis_id} already registered")
        latest = self._ledger.latest_status(hypothesis.hypothesis_id)
        if latest is None:
            # First registration: record a creation event so replay is complete.
            # creation_evidence lets the M4 Draft Pipeline carry author-of-record
            # + provenance into the Ledger at approval time.
            self._ledger.append(
                HypothesisTransitionEvent(
                    hypothesis_id=hypothesis.hypothesis_id,
                    from_status="",
                    to_status=hypothesis.status,
                    reason=TransitionReason(primary="", evidence=creation_evidence),
                )
            )
        else:
            # Ledger already holds lifecycle facts (e.g. restart): restore state.
            hypothesis = self._with_status(hypothesis, latest)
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

    def update_status(
        self,
        hypothesis_id: str,
        status: HypothesisStatus,
        *,
        reason_primary: str,
        evidence: str = "",
    ) -> AlphaHypothesis | None:
        """Transition a hypothesis status via the Lifecycle Ledger.

        Every transition requires a standardized reason.primary (controlled
        vocabulary in lifecycle.REASON_PRIMARY_CODES). Returns updated hypothesis,
        or None if the hypothesis is not registered.
        """
        old = self._hypotheses.get(hypothesis_id)
        if old is None:
            return None
        updated = self._with_status(old, status)
        if old.status != status:
            self._ledger.append(
                HypothesisTransitionEvent(
                    hypothesis_id=hypothesis_id,
                    from_status=old.status,
                    to_status=status,
                    reason=TransitionReason(primary=reason_primary, evidence=evidence),
                )
            )
        self._hypotheses[hypothesis_id] = updated
        return updated

    @staticmethod
    def _with_status(hypothesis: AlphaHypothesis, status: HypothesisStatus) -> AlphaHypothesis:
        return AlphaHypothesis(
            hypothesis_id=hypothesis.hypothesis_id,
            name=hypothesis.name,
            source=hypothesis.source,
            expected_direction=hypothesis.expected_direction,
            effective_regime=hypothesis.effective_regime,
            falsifiable_ic_range=hypothesis.falsifiable_ic_range,
            invalidation_condition=hypothesis.invalidation_condition,
            source_type=hypothesis.source_type,
            symbol=hypothesis.symbol,
            status=status,
            description=hypothesis.description,
        )


# strategy_source tag for TradeIntent / Outcome attribution
@dataclass(frozen=True)
class StrategySourceTag:
    """Strategy attribution tag for TradeIntent and Outcome.

    Per docs/glossary.md: used for Strategy Bandit weight re-injection.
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


def restore_from_ledger(
    ledger: LifecycleLedger,
    *,
    hypotheses: list[AlphaHypothesis] | None = None,
) -> "HypothesisRegistry":
    """Reconstruct the registry projection from the Lifecycle Ledger.

    Builtin hypotheses are restored by id (status replayed from the ledger).
    Hypotheses registered after startup (e.g. M4 draft approvals) are revived
    from their creation-event evidence when it carries the full V1 contract
    (written by the draft pipeline at approval time). Ledger ids without
    contract evidence cannot be revived and are skipped.

    This keeps the Ledger the source of truth across process restarts: the
    registry is rebuilt, never migrated.
    """
    base = list(hypotheses) if hypotheses is not None else list(_BUILTIN_HYPOTHESES)
    known = {h.hypothesis_id for h in base}
    revived: list[AlphaHypothesis] = []
    for hypothesis_id in sorted(ledger.replay().keys()):
        if hypothesis_id in known:
            continue
        contract = _hypothesis_from_creation_evidence(ledger, hypothesis_id)
        if contract is not None:
            revived.append(contract)
    return HypothesisRegistry(base + revived, ledger=ledger)


def _revived_source_type(source_type: str, source: str) -> str:
    """Infer source_type when reviving pre-0508 contracts (D4=A, read-time only).

    Contracts written before ADR-0508 carry no source_type; a legacy
    'signal:' prefix is inferred as signal so resolution never sees a false
    factor/signal conflict. Never rewrites persisted data.
    """
    if source_type in ("factor", "signal", "model"):
        return source_type
    if source.startswith("signal:"):
        return "signal"
    return "factor"


def _hypothesis_from_creation_evidence(
    ledger: LifecycleLedger,
    hypothesis_id: str,
) -> AlphaHypothesis | None:
    """Rebuild one draft-approved hypothesis from its creation-event evidence."""
    events = ledger.events(hypothesis_id)
    if not events or events[0].from_status != "":
        return None
    try:
        payload = json.loads(events[0].reason.evidence)
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    contract = payload.get("contract")
    if not isinstance(contract, dict):
        return None
    rng = contract.get("falsifiable_ic_range")
    source = str(contract.get("source", ""))
    try:
        return AlphaHypothesis(
            hypothesis_id=hypothesis_id,
            name=str(contract.get("name") or contract.get("description") or hypothesis_id),
            source=source,
            source_type=_revived_source_type(str(contract.get("source_type", "")), source),
            symbol=str(contract.get("symbol", "")),
            expected_direction=str(contract.get("expected_direction", "")),
            effective_regime=str(contract.get("effective_regime", "")),
            falsifiable_ic_range=tuple(rng) if isinstance(rng, list) and len(rng) == 2 else (0.0, 0.0),
            invalidation_condition=str(contract.get("invalidation_condition", "")),
            status="backlog",
            description=str(contract.get("description", "")),
        )
    except (TypeError, ValueError):
        return None
