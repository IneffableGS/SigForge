"""Tests for M4 Draft Pipeline (A2 v0.1 路 blueprint M4 + W2 author-of-record)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from sigforge.layer3_research.hypothesis import FactorHypothesis, generate_factor_hypothesis
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    ReviewState,
    approve_draft,
    check_draft_against_memory,
    draft_from_legacy,
    legacy_alignment_report,
    mark_reviewed,
    reject_draft,
    validate_draft_contract,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view


def _valid_draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-TEST-000001",
        "source": "funding_zscore",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC consistently negative for 200+ samples in OOS",
        "description": "Extreme funding rate mean-reverts",
        "name": "Funding Extreme Mean Reversion v2",
        "rationale": "regime-conditioned reversion",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
    }
    values.update(overrides)
    return DraftHypothesis(**values)


def _killed_memory_seed(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger]:
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    # H02 (ob_imbalance, all) killed by gate falsification
    registry.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE",
                           evidence="gate verdict=killed")
    # H05 (news_sentiment, event_risk) killed by regime mismatch
    registry.update_status("H05", "killed", reason_primary="REGIME_MISMATCH",
                           evidence="wrong direction in event_risk")
    return registry, lifecycle


class TestContractValidation:
    def test_valid_draft_passes(self):
        verdict = validate_draft_contract(_valid_draft())
        assert verdict.ok
        assert verdict.failed == ()

    def test_missing_each_element_fails(self):
        cases = {
            "source": {"source": ""},
            "expected_direction": {"expected_direction": ""},
            "effective_regime": {"effective_regime": ""},
            "falsifiable_ic_range": {"falsifiable_ic_range": None},
            "invalidation_condition": {"invalidation_condition": "   "},
        }
        for field, override in cases.items():
            verdict = validate_draft_contract(_valid_draft(**override))
            assert not verdict.ok
            assert field in verdict.failed

    def test_invalid_direction_and_regime_fail(self):
        verdict = validate_draft_contract(_valid_draft(expected_direction="sideways"))
        assert "expected_direction" in verdict.failed
        verdict = validate_draft_contract(_valid_draft(effective_regime="moon"))
        assert "effective_regime" in verdict.failed

    def test_inverted_range_fails(self):
        verdict = validate_draft_contract(_valid_draft(falsifiable_ic_range=(0.02, -0.02)))
        assert "falsifiable_ic_range" in verdict.failed


class TestMemoryCheck:
    def test_no_collision_allowed(self, tmp_path):
        registry, _ = _killed_memory_seed(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(_valid_draft(source="ma_crossover"), memories)
        assert check.allowed
        assert not check.collides

    def test_killed_collision_blocked_without_override(self, tmp_path):
        registry, _ = _killed_memory_seed(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(_valid_draft(source="ob_imbalance"), memories)
        assert check.collides
        assert not check.allowed
        assert check.killed_hypothesis_ids == ("H02",)
        assert check.reason_primary is None

    def test_regime_all_overlaps_any_regime(self, tmp_path):
        registry, _ = _killed_memory_seed(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(
            _valid_draft(source="ob_imbalance", effective_regime="trending"), memories
        )
        assert check.collides
        assert not check.allowed

    def test_extends_prior_allows(self, tmp_path):
        registry, _ = _killed_memory_seed(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(
            _valid_draft(source="ob_imbalance", extends_prior="H02"), memories
        )
        assert check.allowed
        assert check.reason_primary == "EXTENDS_PRIOR"

    def test_human_override_allows(self, tmp_path):
        registry, _ = _killed_memory_seed(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(
            _valid_draft(
                source="news_sentiment",
                effective_regime="event_risk",
                human_override="new regime-labelled data; prior used raw labels",
            ),
            memories,
        )
        assert check.allowed
        assert check.reason_primary == "HUMAN_OVERRIDE"


class TestApprove:
    def test_approve_registers_hypothesis_with_author_evidence(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = approve_draft(_valid_draft(), registry, author_of_record="analyst-1")
        assert decision.action == "approved"
        assert decision.hypothesis_id == "H06"
        hypothesis = registry.get("H06")
        assert hypothesis is not None
        assert hypothesis.status == "backlog"
        assert hypothesis.source == "funding_zscore"
        assert hypothesis.expected_direction == "long"
        events = lifecycle.events("H06")
        assert len(events) == 1
        evidence = json.loads(events[0].reason.evidence)
        assert evidence["event"] == "draft_approved"
        assert evidence["author_of_record"] == "analyst-1"
        assert evidence["provenance"] == []
        lifecycle.close()

    def test_approve_blocked_on_contract_violation(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = approve_draft(_valid_draft(expected_direction=""), registry)
        assert decision.action == "blocked"
        assert "expected_direction" in decision.failed
        assert registry.get("H06") is None
        lifecycle.close()

    def test_approve_blocked_on_death_collision(self, tmp_path):
        registry, lifecycle = _killed_memory_seed(tmp_path)
        decision = approve_draft(_valid_draft(source="ob_imbalance"), registry)
        assert decision.action == "blocked"
        assert "H02" in decision.reason
        assert registry.get("H06") is None
        lifecycle.close()

    def test_approve_extends_prior_records_provenance(self, tmp_path):
        registry, lifecycle = _killed_memory_seed(tmp_path)
        decision = approve_draft(
            _valid_draft(
                source="ob_imbalance",
                extends_prior="H02",
                provenance=("H02",),
                description="ob imbalance with volatility filter",
            ),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.action == "approved"
        assert decision.hypothesis_id == "H06"
        evidence = json.loads(lifecycle.events("H06")[0].reason.evidence)
        assert evidence["extends_prior"] == "H02"
        assert evidence["provenance"] == ["H02"]
        assert evidence["reason_primary"] == "EXTENDS_PRIOR"
        lifecycle.close()

    def test_approve_sequence_increments_ids(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        first = approve_draft(_valid_draft(draft_id="DR-1", source="ma_crossover"), registry)
        second = approve_draft(_valid_draft(draft_id="DR-2", source="volatility_breakout"), registry)
        assert (first.hypothesis_id, second.hypothesis_id) == ("H06", "H07")
        lifecycle.close()


    def test_approve_records_school_in_creation_evidence(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = approve_draft(
            _valid_draft(school="school_macro"), registry, author_of_record="analyst-1"
        )
        assert decision.action == "approved"
        evidence = json.loads(lifecycle.events(decision.hypothesis_id)[0].reason.evidence)
        assert evidence["school"] == "school_macro"
        lifecycle.close()

    def test_school_none_absent_from_creation_evidence(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = approve_draft(_valid_draft(), registry, author_of_record="analyst-1")
        assert decision.action == "approved"
        evidence = json.loads(lifecycle.events(decision.hypothesis_id)[0].reason.evidence)
        assert evidence.get("school") is None
        lifecycle.close()


class TestReject:
    def test_reject_returns_decision_without_ledger_writes(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = reject_draft(_valid_draft(), reason="author withdrawn")
        assert decision.action == "rejected"
        assert decision.hypothesis_id is None
        assert lifecycle.count() == 5  # builtin registrations only
        assert len(registry.all()) == 5
        lifecycle.close()


class TestLegacyAdapter:
    def test_draft_from_legacy_maps_known_fields(self):
        legacy = FactorHypothesis(
            symbol="BTC/USDT",
            description="Extreme funding rate mean-reverts",
            factor_id="funding_zscore",
            rationale="funding=0.001",
            source="rule",
        )
        result = draft_from_legacy(legacy, author_of_record="analyst-1")
        assert result.mapped_fields == ("source", "description", "rationale")
        assert result.missing_fields == (
            "expected_direction",
            "effective_regime",
            "falsifiable_ic_range",
            "invalidation_condition",
        )
        assert result.draft.source == "funding_zscore"
        assert result.draft.description == legacy.description
        assert result.draft.falsifiable_ic_range is None
        assert result.draft.symbol == "BTC/USDT"

    def test_legacy_alignment_report(self):
        legacy = FactorHypothesis(
            symbol="BTC/USDT", description="x", factor_id="return_7d",
            rationale="default", source="rule",
        )
        report = legacy_alignment_report(draft_from_legacy(legacy))
        assert report["status"] == "deprecated"
        assert report["legacy_generator"] == (
            "sigforge.layer3_research.hypothesis.generate_factor_hypothesis"
        )
        assert set(report["missing_fields"]) == {
            "expected_direction",
            "effective_regime",
            "falsifiable_ic_range",
            "invalidation_condition",
        }


@pytest.mark.asyncio
async def test_legacy_generator_deprecated_but_works():
    from sigforge.layer1_data.models import MarketSnapshot

    snap = MarketSnapshot(symbol="BTC/USDT", funding_rate=0.001)
    with pytest.warns(DeprecationWarning):
        hyp = await generate_factor_hypothesis("BTC/USDT", snap, [], use_llm=False)
    assert hyp.factor_id in ("funding_zscore", "return_7d", "liq_bias")


class TestDraftStore:
    def test_roundtrip(self, tmp_path):
        store = DraftStore(tmp_path / "drafts.json")
        store.save(_valid_draft())
        drafts = store.all()
        assert len(drafts) == 1
        loaded = store.load("DR-TEST-000001")
        assert loaded is not None
        assert loaded.source == "funding_zscore"
        assert loaded.falsifiable_ic_range == (-0.02, 0.02)
        assert loaded.author_of_record == "analyst-1"
        assert store.remove("DR-TEST-000001")
        assert store.all() == []

    def test_school_roundtrip_via_store(self, tmp_path):
        store = DraftStore(tmp_path / "drafts.json")
        draft = _valid_draft(draft_id="DR-SCHOOL-1", school="school_turtle")
        store.save(draft)
        loaded = store.load("DR-SCHOOL-1")
        assert loaded is not None
        assert loaded.school == "school_turtle"

    def test_remove_missing_returns_false(self, tmp_path):
        store = DraftStore(tmp_path / "drafts.json")
        store.save(_valid_draft())
        assert not store.remove("DR-NOPE")

    def test_terminal_state_roundtrip(self, tmp_path):
        store = DraftStore(tmp_path / "drafts.json")
        draft = mark_reviewed(_valid_draft(), state=ReviewState.REJECTED, reason="duplicate")
        store.save(draft)
        loaded = store.load("DR-TEST-000001")
        assert loaded is not None
        assert loaded.review_state is ReviewState.REJECTED
        assert loaded.review_reason == "duplicate"


class TestCliFlow:
    @staticmethod
    def _ns(data_dir: Path, **kwargs) -> argparse.Namespace:
        base = {"data_dir": str(data_dir), "json": True}
        base.update(kwargs)
        return argparse.Namespace(**base)

    def test_draft_approve_list_flow(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_approve, cmd_alpha_draft, cmd_alpha_list

        ns = self._ns(
            tmp_path,
            symbol="BTC/USDT",
            source="ma_crossover",
            direction="long",
            regime="trending",
            ic_range=(-0.015, 0.015),
            invalidation="IC negative in trending for 200+ samples",
            description="ma crossover with regime filter",
            author="cli-user",
            name="",
            rationale="",
            provenance="",
            extends=None,
            override=None,
            from_legacy=False,
            no_llm=False,
        )
        assert cmd_alpha_draft(ns) == 0
        draft_payload = json.loads(capsys.readouterr().out)
        draft_id = draft_payload["draft_id"]
        assert draft_payload["contract"]["ok"] is True
        assert (tmp_path / "alpha_drafts.json").exists()

        assert cmd_alpha_list(self._ns(tmp_path)) == 0
        assert json.loads(capsys.readouterr().out)["count"] == 1

        assert cmd_alpha_approve(self._ns(tmp_path, draft_id=draft_id, author="cli-user")) == 0
        decision = json.loads(capsys.readouterr().out)
        assert decision["action"] == "approved"
        assert decision["hypothesis_id"] == "H06"

        assert cmd_alpha_list(self._ns(tmp_path)) == 0
        assert json.loads(capsys.readouterr().out)["count"] == 0
        # approved hypothesis persisted in the file-backed lifecycle ledger
        assert (tmp_path / "alpha_lifecycle.db").exists()

    def test_draft_reject_flow(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_draft, cmd_alpha_list, cmd_alpha_reject

        ns = self._ns(
            tmp_path,
            symbol="BTC/USDT",
            source="return_7d",
            direction="long",
            regime="all",
            ic_range=(-0.02, 0.02),
            invalidation="IC below range for 200+ samples",
            description="7d momentum",
            author="cli-user",
            name="",
            rationale="",
            provenance="",
            extends=None,
            override=None,
            from_legacy=False,
            no_llm=False,
        )
        assert cmd_alpha_draft(ns) == 0
        draft_id = json.loads(capsys.readouterr().out)["draft_id"]
        assert cmd_alpha_reject(self._ns(tmp_path, draft_id=draft_id, reason="duplicate")) == 0
        decision = json.loads(capsys.readouterr().out)
        assert decision["action"] == "rejected"
        # B1-I6 (ADR-0501 AD-9): REJECTED keeps a terminal state + reason.
        assert cmd_alpha_list(self._ns(tmp_path)) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["count"] == 1
        kept = payload["drafts"][0]
        assert kept["draft_id"] == draft_id
        assert kept["review_state"] == "rejected"
        assert kept["review_reason"] == "duplicate"
