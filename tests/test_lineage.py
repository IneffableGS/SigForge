"""B1-I3 tests: ResearchLineage v0.1 + lineage validator (Q3/Q4 freeze)."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.lineage import (
    LineageBasis,
    ResearchLineage,
    lineage_required,
    validate_lineage,
)

KNOWN_SOURCES = {"funding_zscore", "ob_imbalance"}
KNOWN_CONTEXTS = {"all", "trending", "ranging", "high_volatility", "event_risk"}


def check(lineage, *, source="funding_zscore", context=""):
    return validate_lineage(
        lineage,
        source=source,
        context=context,
        known_sources=KNOWN_SOURCES,
        known_contexts=KNOWN_CONTEXTS,
    )


class TestResearchLineage:
    def test_all_six_codes(self):
        assert {b.value for b in LineageBasis} == {
            "NEW_SOURCE", "NEW_CONTEXT", "EXTENDS_PRIOR",
            "COUNTER_HYPOTHESIS", "CONDITIONING", "OVERRIDE_PRIOR",
        }

    def test_roundtrip(self):
        lg = ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02")
        assert ResearchLineage.from_dict(lg.to_dict()) == lg

    def test_unknown_basis_rejected_at_construction(self):
        with pytest.raises(ValueError):
            ResearchLineage.from_dict({"basis": "NOT_A_CODE"})


class TestLineageRequired:
    def test_none_rejected(self):
        v = lineage_required(None)
        assert not v.ok
        assert "LINEAGE_MISSING" in v.failed

    def test_declared_accepted(self):
        assert lineage_required(ResearchLineage(basis=LineageBasis.NEW_SOURCE)).ok


class TestValidateLineage:
    def test_none_fails(self):
        assert not check(None).ok

    def test_extends_prior_requires_ref(self):
        v = check(ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR))
        assert "EXTENDS_PRIOR_REQUIRES_REF" in v.failed
        assert check(
            ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02")
        ).ok

    def test_counter_requires_ref(self):
        v = check(ResearchLineage(basis=LineageBasis.COUNTER_HYPOTHESIS))
        assert "COUNTER_HYPOTHESIS_REQUIRES_REF" in v.failed
        assert check(
            ResearchLineage(basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H02")
        ).ok

    def test_override_requires_evidence(self):
        v = check(ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR))
        assert "OVERRIDE_PRIOR_REQUIRES_EVIDENCE" in v.failed
        assert check(
            ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, evidence="approval-ref")
        ).ok

    def test_new_source_unknown_only(self):
        v = check(ResearchLineage(basis=LineageBasis.NEW_SOURCE))
        assert "SOURCE_ALREADY_KNOWN" in v.failed
        assert check(ResearchLineage(basis=LineageBasis.NEW_SOURCE), source="fresh_source").ok

    def test_new_context_requires_new_dimension(self):
        v = check(ResearchLineage(basis=LineageBasis.NEW_CONTEXT), context="all")
        assert "CONTEXT_NOT_NEW" in v.failed
        assert check(ResearchLineage(basis=LineageBasis.NEW_CONTEXT), context="liquidity").ok

    def test_conditioning_requires_condition(self):
        v = check(ResearchLineage(basis=LineageBasis.CONDITIONING))
        assert "CONDITION_REQUIRED" in v.failed
        assert check(
            ResearchLineage(basis=LineageBasis.CONDITIONING), context="volatility=high"
        ).ok