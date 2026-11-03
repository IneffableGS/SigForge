"""G5 batch-internal dedup (data layer claim key + forecast layer lineage collision)."""
from __future__ import annotations

import inspect

from sigforge.layer7_evolution.alpha import dedup
from sigforge.layer7_evolution.alpha.dedup import (
    REASON_DEDUP_LINEAGE,
    REASON_DEDUP_STRUCTURAL,
    claim_key,
    dedup_eliminations,
    lineage_collision_key,
)
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage

TS = "2026-08-03T00:00:00+00:00"


def _draft(source: str, direction: str, regime: str, **overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-D-0001",
        "source": source,
        "expected_direction": direction,
        "effective_regime": regime,
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC outside range for 200+ samples in OOS",
        "lineage": ResearchLineage(basis=LineageBasis.NEW_SOURCE),
    }
    values.update(overrides)
    return DraftHypothesis(**values)


class TestL1ClaimKey:
    def test_envelope_excluded(self):
        base = _draft("funding_zscore", "long", "all")
        wider = _draft("funding_zscore", "long", "all",
                       falsifiable_ic_range=(-0.05, 0.05),
                       invalidation_condition="IC above 0.05 for 300 samples")
        assert claim_key(base) == claim_key(wider)

    def test_context_overrides_regime(self):
        a = _draft("funding_zscore", "long", "trending")
        b = _draft("funding_zscore", "long", "all", context="trending")
        assert claim_key(a) == claim_key(b)

    def test_direction_part_of_key(self):
        assert claim_key(_draft("funding_zscore", "long", "all")) != claim_key(
            _draft("funding_zscore", "short", "all")
        )

    def test_source_part_of_key(self):
        assert claim_key(_draft("funding_zscore", "long", "all")) != claim_key(
            _draft("return_7d", "long", "all")
        )


class TestL2LineageCollision:
    def test_same_parent_same_modification(self):
        a = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H02"),
                   context="vol_cond")
        b = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H02"),
                   context="vol_cond")
        assert lineage_collision_key(a) == lineage_collision_key(b)
        assert lineage_collision_key(a) is not None

    def test_different_parent_no_collision(self):
        a = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H02"))
        b = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H05"))
        assert lineage_collision_key(a) != lineage_collision_key(b)

    def test_different_modification_no_collision(self):
        a = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H02"),
                   context="vol_cond")
        b = _draft("ob_imbalance", "long", "all",
                   lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                           ref_hypothesis_id="H02"),
                   context="liq_cond")
        assert lineage_collision_key(a) != lineage_collision_key(b)

    def test_non_parent_lineages_have_no_l2_key(self):
        draft = _draft("funding_zscore", "long", "all",
                       lineage=ResearchLineage(basis=LineageBasis.NEW_SOURCE))
        assert lineage_collision_key(draft) is None


class TestDedupEliminations:
    def test_l1_keeps_first_eliminates_second(self):
        first = _draft("funding_zscore", "long", "all", draft_id="d1")
        second = _draft("funding_zscore", "long", "all", draft_id="d2",
                        falsifiable_ic_range=(-0.05, 0.05))
        eliminations = dedup_eliminations([first, second], created_at=TS)
        assert set(eliminations) == {"d2"}
        assert eliminations["d2"].reason_code == REASON_DEDUP_STRUCTURAL
        assert eliminations["d2"].gate_version == "dedup_gate_v1"

    def test_l2_lineage_duplicate(self):
        # Same parent + same modification, different direction: data layer differs,
        # Forecast layer collides -> DEDUP_LINEAGE (not DEDUP_STRUCTURAL).
        first = _draft("ob_imbalance", "long", "all", draft_id="d1",
                       lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                               ref_hypothesis_id="H02"),
                       context="vol_cond")
        second = _draft("ob_imbalance", "short", "all", draft_id="d2",
                        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                                ref_hypothesis_id="H02"),
                        context="vol_cond")
        assert claim_key(first) != claim_key(second)
        eliminations = dedup_eliminations([first, second], created_at=TS)
        assert set(eliminations) == {"d2"}
        assert eliminations["d2"].reason_code == REASON_DEDUP_LINEAGE

    def test_l1_takes_precedence(self):
        first = _draft("ob_imbalance", "long", "all", draft_id="d1",
                       lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                               ref_hypothesis_id="H02"))
        second = _draft("ob_imbalance", "long", "all", draft_id="d2",
                        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                                ref_hypothesis_id="H02"))
        eliminations = dedup_eliminations([first, second], created_at=TS)
        assert eliminations["d2"].reason_code == REASON_DEDUP_STRUCTURAL

    def test_no_embedding_dependency(self):
        source = inspect.getsource(dedup)
        for banned in ("sentence_transformers", "numpy", "sklearn", "torch"):
            assert banned not in source
