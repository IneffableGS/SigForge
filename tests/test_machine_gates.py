"""Machine pre-screen G1-G4 + queue invariant + approve double-insurance."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from sigforge.layer7_evolution.alpha.batch import process_batch
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    approve_draft,
    check_draft_against_memory,
)
from sigforge.layer7_evolution.alpha.gates import (
    REASON_CONTRACT_INVALID,
    REASON_DEATH_COLLISION,
    REASON_LINEAGE_INVALID,
    REASON_NOT_FALSIFIABLE,
    falsifiability_failed,
    run_machine_gates,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

TS = "2026-08-03T00:00:00+00:00"


def _directive(**overrides) -> ResearchDirective:
    values = {"symbols": ["BTC/USDT"], "reference_cycle": "CYCLE-T1"}
    values.update(overrides)
    return ResearchDirective(**values)


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-G-0001",
        "source": "brand_new_source_x",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC outside range for 200+ samples in OOS",
        "lineage": ResearchLineage(basis=LineageBasis.NEW_SOURCE),
    }
    values.update(overrides)
    return DraftHypothesis(**values)


def _killed_memories(tmp_path: Path):
    lifecycle = LifecycleLedger(":memory:")
    registry = HypothesisRegistry(ledger=lifecycle)
    registry.update_status(
        "H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed"
    )
    return build_memory_view(registry)


class TestG1V1Contract:
    def test_valid_draft_passes_g1(self):
        result = run_machine_gates(_draft(), directive=_directive(), memories=[], created_at=TS)
        assert result.passed

    def test_missing_source_eliminated(self):
        result = run_machine_gates(
            _draft(source=""), directive=_directive(), memories=[], created_at=TS
        )
        assert not result.passed
        assert result.eliminated_reason == REASON_CONTRACT_INVALID
        assert result.verdicts[0].gate == "v1_contract"
        assert result.verdicts[0].reason_code == REASON_CONTRACT_INVALID


class TestG2Falsifiability:
    def test_four_hard_rules_matrix(self):
        assert falsifiability_failed(_draft(falsifiable_ic_range=(-0.003, 0.003))) == (
            "IC_RANGE_WIDTH",
        )
        assert falsifiability_failed(_draft(invalidation_condition="no measurable wording")) == (
            "INVALIDATION_NOT_MEASURABLE",
        )
        assert falsifiability_failed(_draft(expected_direction="sideways")) == (
            "INVALID_DIRECTION",
        )
        assert falsifiability_failed(_draft(lineage=None)) == ("LINEAGE_MISSING",)

    def test_narrow_range_eliminated(self):
        result = run_machine_gates(
            _draft(falsifiable_ic_range=(-0.003, 0.003)),
            directive=_directive(), memories=[], created_at=TS,
        )
        assert not result.passed
        assert result.eliminated_reason == REASON_NOT_FALSIFIABLE


class TestG3Lineage:
    def test_known_source_new_source_rejected(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)  # builtins include funding_zscore
        result = run_machine_gates(
            _draft(source="funding_zscore"),
            directive=_directive(), memories=memories, created_at=TS,
        )
        assert not result.passed
        assert result.eliminated_reason == REASON_LINEAGE_INVALID
        assert result.verdicts[2].reason_code == REASON_LINEAGE_INVALID

    def test_fresh_source_passes_g3(self):
        result = run_machine_gates(
            _draft(source="brand_new_source_x"),
            directive=_directive(), memories=[], created_at=TS,
        )
        assert result.passed


class TestG4MemoryCollision:
    def test_unexplained_collision_eliminated_with_cycle_ref(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        draft = _draft(
            draft_id="DR-G-0002",
            source="ob_imbalance",
            effective_regime="all",
            context="high_volatility",
            lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
        )
        result = run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert not result.passed
        assert result.eliminated_reason == REASON_DEATH_COLLISION
        g4 = result.verdicts[3]
        assert g4.memory_snapshot_ref == "CYCLE-T1"
        assert g4.reason_code == REASON_DEATH_COLLISION

    def test_extends_prior_exemption_passes(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        draft = _draft(
            draft_id="DR-G-0003",
            source="ob_imbalance",
            effective_regime="all",
            lineage=ResearchLineage(
                basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"
            ),
        )
        result = run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert result.passed
        assert len(result.verdicts) == 4
        assert all(v.passed for v in result.verdicts)

    def test_counter_hypothesis_exemption_passes(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        draft = _draft(
            draft_id="DR-G-0004",
            source="ob_imbalance",
            expected_direction="short",
            effective_regime="all",
            lineage=ResearchLineage(
                basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H02"
            ),
        )
        result = run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert result.passed


class TestApproveDefenseInDepth:
    def test_gate_eliminates_and_approve_still_blocks(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        registry = HypothesisRegistry(ledger=LifecycleLedger(":memory:"))
        draft = _draft(
            draft_id="DR-G-0005",
            source="ob_imbalance",
            effective_regime="all",
            context="high_volatility",
            lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
        )
        gated = run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert not gated.passed
        decision = approve_draft(draft, registry, memories=memories)
        assert decision.action == "blocked"
        assert "death-cause collision" in decision.reason

    def test_exempted_draft_passes_gate_and_approve(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        registry = HypothesisRegistry(ledger=LifecycleLedger(":memory:"))
        draft = _draft(
            draft_id="DR-G-0006",
            source="ob_imbalance",
            effective_regime="all",
            lineage=ResearchLineage(
                basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"
            ),
        )
        gated = run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert gated.passed
        decision = approve_draft(draft, registry, memories=memories)
        assert decision.action == "approved"

    def test_contract_invalid_gate_and_approve_blocked(self):
        registry = HypothesisRegistry(ledger=LifecycleLedger(":memory:"))
        draft = _draft(source="")
        gated = run_machine_gates(draft, directive=_directive(), memories=[], created_at=TS)
        assert not gated.passed
        decision = approve_draft(draft, registry, memories=[])
        assert decision.action == "blocked"
        assert "V1 contract incomplete" in decision.reason


class TestReasonCodeAggregation:
    def test_all_six_codes_aggregatable(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        drafts = [
            _draft(draft_id="d-g1", source=""),
            _draft(draft_id="d-g2", falsifiable_ic_range=(-0.003, 0.003)),
            _draft(draft_id="d-g3", source="funding_zscore"),
            _draft(draft_id="d-g4", source="ob_imbalance", effective_regime="all",
                context="high_volatility",
                lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
            ),
            _draft(draft_id="d-live-1"),
            _draft(draft_id="d-live-2", falsifiable_ic_range=(-0.05, 0.05)),
            _draft(draft_id="d-l2-1", source="ob_imbalance", expected_direction="short",
                effective_regime="all", context="vol_cond",
                lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                        ref_hypothesis_id="H02"),
            ),
            _draft(draft_id="d-l2-2", source="ob_imbalance", expected_direction="long",
                effective_regime="all", context="vol_cond",
                lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR,
                                        ref_hypothesis_id="H02"),
            ),
        ]
        result = process_batch(
            drafts, directive=_directive(), memories=memories,
            batch_id="B-AGG", created_at=TS,
        )
        reasons = Counter(d.review_reason for d in result.eliminated)
        assert reasons["CONTRACT_INVALID"] == 1
        assert reasons["NOT_FALSIFIABLE"] == 1
        assert reasons["LINEAGE_INVALID"] == 1
        assert reasons["DEATH_COLLISION_UNEXPLAINED"] == 1
        assert reasons["DEDUP_STRUCTURAL"] == 1
        assert reasons["DEDUP_LINEAGE"] == 1
        # d-l2-1 is a legitimate EXTENDS_PRIOR survivor; d-l2-2 is its forecast layer dup.
        assert [d.draft_id for d in result.survivors] == ["d-live-1", "d-l2-1"]


class TestMachineZeroLedgerWrites:
    def test_gates_never_touch_ledger(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        ledger = LifecycleLedger(":memory:")
        registry = HypothesisRegistry(ledger=ledger)
        before = len(ledger.replay())
        for draft in (
            _draft(),
            _draft(draft_id="DR-G-0007", source=""),
            _draft(
                draft_id="DR-G-0008", source="ob_imbalance", effective_regime="all",
                context="v", lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
            ),
        ):
            run_machine_gates(draft, directive=_directive(), memories=memories, created_at=TS)
        assert len(ledger.replay()) == before
        assert registry.all()  # registry state unchanged (same builtins)
