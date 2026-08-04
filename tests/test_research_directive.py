"""B1-I1 tests: ResearchDirective contract (Q5 freeze)."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.lineage import LineageBasis
from sigforge.layer7_evolution.alpha.research_directive import ALL_LINEAGE_BASES, ResearchDirective


class TestResearchDirective:
    def test_frozen_and_defaults(self):
        d = ResearchDirective(symbols=["BTC/USDT"])
        assert d.sources == []
        assert d.contexts == []
        assert d.budget == 20
        assert d.allowed_lineage == ALL_LINEAGE_BASES
        assert d.reference_cycle is None

    def test_immutable(self):
        d = ResearchDirective(symbols=["BTC/USDT"])
        with pytest.raises(Exception):
            d.budget = 50  # type: ignore[misc]

    def test_budget_must_be_positive(self):
        with pytest.raises(ValueError):
            ResearchDirective(symbols=["BTC/USDT"], budget=0)

    def test_hash_stable_across_construction(self):
        a = ResearchDirective(symbols=["BTC/USDT"], sources=["funding_zscore"], budget=10)
        b = ResearchDirective(symbols=["BTC/USDT"], sources=["funding_zscore"], budget=10)
        assert a.directive_hash() == b.directive_hash()

    def test_hash_order_insensitive(self):
        a = ResearchDirective(symbols=["BTC/USDT", "ETH/USDT"])
        b = ResearchDirective(symbols=["ETH/USDT", "BTC/USDT"])
        assert a.directive_hash() == b.directive_hash()

    def test_hash_changes_with_budget(self):
        a = ResearchDirective(symbols=["BTC/USDT"], budget=5)
        b = ResearchDirective(symbols=["BTC/USDT"], budget=10)
        assert a.directive_hash() != b.directive_hash()

    def test_roundtrip(self):
        d = ResearchDirective(
            symbols=["BTC/USDT"],
            sources=["funding_zscore", "ob_imbalance"],
            contexts=["regime"],
            budget=7,
            allowed_lineage=(LineageBasis.NEW_SOURCE, LineageBasis.CONDITIONING),
            reference_cycle="C1",
        )
        r = ResearchDirective.from_dict(d.to_dict())
        assert r == d
        assert r.directive_hash() == d.directive_hash()

    def test_school_default_none_hash_stable(self):
        a = ResearchDirective(symbols=["BTC/USDT"], sources=["funding_zscore"], budget=10)
        b = ResearchDirective(
            symbols=["BTC/USDT"], sources=["funding_zscore"], budget=10, school=None
        )
        assert a.school is None
        assert "school" not in a.canonical()
        assert a.directive_hash() == b.directive_hash()

    def test_school_roundtrip_and_hash_changes(self):
        plain = ResearchDirective(symbols=["BTC/USDT"], budget=10)
        tagged = ResearchDirective(symbols=["BTC/USDT"], budget=10, school="school_macro")
        assert tagged.school == "school_macro"
        assert tagged.directive_hash() != plain.directive_hash()
        r = ResearchDirective.from_dict(tagged.to_dict())
        assert r == tagged
        assert r.school == "school_macro"
        assert r.directive_hash() == tagged.directive_hash()

    def test_from_dict_rejects_unknown_lineage_code(self):
        with pytest.raises(ValueError):
            ResearchDirective.from_dict(
                {"symbols": ["BTC/USDT"], "allowed_lineage": ["NOT_A_CODE"]}
            )