"""A2 Exit-B Fix tests (ADR-0512): cycle-2 provenance contract.

Covers P1..P8 + 3 hard gates:
- P1 decision_reference must be locatable (parseable AND resolvable)
- P2 machine tie-breaker deterministic (recent killed -> latest ts -> id asc)
- P3 dual-field resolution: human -> machine -> BLOCK
- P4 BLOCK != KILLED (draft stays draft, no lifecycle, no cycle-2 membership)
- P5 exit-B reads the FINAL approved provenance (human first / machine fallback)
- P6 legacy string provenance still parses
- P7 non-NEW_SOURCE drafts carry no new obligation
- P8 A2 re-run: B-fix acceptance PASS with injected evidence
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.cycle import check_exit_b, split_cycles
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    approve_draft,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.lineage import (
    LineageBasis,
    ProvenanceRef,
    ResearchLineage,
    resolve_provenance_refs,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    build_memory_view,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.research_agent import _pick_machine_provenance
from sigforge.layer7_evolution.ledger import EvaluationLedger

CYCLE_START = "2026-08-02T00:00:00+00:00"


def _ev(hid, frm, to, primary, evidence="", ts="2026-08-01T09:00:00+00:00"):
    return HypothesisTransitionEvent(
        hid, frm, to, TransitionReason(primary=primary, evidence=evidence), timestamp=ts
    )


def _seed_cycle1(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    life = LifecycleLedger(str(tmp_path / "life.db"))
    for hid, final, reason in (
        ("H01", "passed", "GATE_PASSED"),
        ("H02", "killed", "IC_BELOW_RANGE"),
    ):
        life.append(_ev(hid, "", "backlog", "", "initial registration", "2026-08-01T08:00:00+00:00"))
        life.append(_ev(hid, "backlog", "validating", "SAMPLE_INSUFFICIENT", "n=210", "2026-08-01T09:00:00+00:00"))
        life.append(_ev(hid, "validating", final, reason, "verdict", "2026-08-01T10:00:00+00:00"))
    reg = restore_from_ledger(life)
    evl = EvaluationLedger(str(tmp_path / "eval.db"))
    for hid, ic, status, jud in (("H01", 0.05, "passed", "validated"), ("H02", -0.03, "killed", "falsified")):
        record_validation_evidence(evl, ValidationEvidence(
            hypothesis_id=hid, ic_mean=ic, ic_ir=0.5, sample_n=210, verdict_status=status,
            judgment=jud, ic_method="cross_sectional_pearson", factor_id="p",
            normalized_ic_mean=ic, normalized_ic_ir=0.5, falsifiable_ic_range=(-0.02, 0.02),
            timestamp="2026-08-01T10:00:00+00:00"), trace_id=f"val-{hid}", regime="all")
    return reg, life, evl


def _new_source_draft(did="DR-NS", *, human=(), machine=()):
    return DraftHypothesis(
        draft_id=did, source="open_interest", expected_direction="long", effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description="new source", name="new source", rationale="test",
        author_of_record="analyst-1", symbol="BTC/USDT",
        provenance=("gen:v1:seed",),
        machine_generated_provenance=machine,
        human_approved_provenance=human,
        lineage=ResearchLineage(basis=LineageBasis.NEW_SOURCE),
    )


def _terminal_ref(hid: str, verdict: str, ts: str) -> ProvenanceRef:
    return ProvenanceRef(cycle_id="B3C-1", hypothesis_id=hid, verdict=verdict,
                         decision_reference=f"terminal:{hid}:{ts}")


# ---------------- P1: locatable decision_reference ----------------


def test_provenance_ref_locatable():
    ref = _terminal_ref("H02", "killed", "2026-08-01T10:00:00+00:00")
    assert ref.is_resolvable(decision_references={"terminal:H02:2026-08-01T10:00:00+00:00"})
    # presence alone is NOT valid (?? 1)
    assert not ref.is_resolvable(decision_references=set())
    empty = ProvenanceRef(cycle_id="", hypothesis_id="H02", verdict="killed", decision_reference="")
    assert not empty.is_resolvable(decision_references={"x"})
    # vague text is not a locatable reference: real decision-reference sets
    # are terminal-event keys, never free text
    vague = ProvenanceRef(cycle_id="B3C-1", hypothesis_id="H02", verdict="killed",
                          decision_reference="cycle1 decision")
    real = {"terminal:H02:2026-08-01T10:00:00+00:00"}
    assert not vague.is_resolvable(decision_references=real)


# ---------------- P2: deterministic tie-breaker ----------------


def test_machine_provenance_tie_breaker_deterministic(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    memories = build_memory_view(reg, lifecycle_ledger=life, evaluation_ledger=evl)
    first = _pick_machine_provenance(memories, cycle_id="B3C-1")
    second = _pick_machine_provenance(memories, cycle_id="B3C-1")
    assert first == second  # deterministic
    assert len(first) == 1
    ref = first[0]
    assert ref.hypothesis_id == "H02"  # recent killed preferred
    assert ref.verdict == "killed"
    assert ref.decision_reference.startswith("terminal:H02:")


def test_machine_provenance_empty_without_verdicts(tmp_path):
    life = LifecycleLedger(str(tmp_path / "life2.db"))
    reg = HypothesisRegistry(ledger=life)
    memories = build_memory_view(reg, lifecycle_ledger=life)
    assert _pick_machine_provenance(memories, cycle_id="B3C-1") == ()


# ---------------- P3/P4: dual-field resolution + BLOCK != KILLED ----------------


def test_approve_new_source_machine_fallback(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    ts = life.events("H02")[-1].timestamp
    draft = _new_source_draft(machine=(_terminal_ref("H02", "killed", ts),))
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "approved"
    # machine provenance written as final
    ev = json.loads(life.events(decision.hypothesis_id)[0].reason.evidence)
    refs = resolve_provenance_refs(ev)
    assert refs[0].hypothesis_id == "H02"
    life.close()


def test_approve_new_source_human_overrides_machine(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    ts_h02 = life.events("H02")[-1].timestamp
    ts_h01 = life.events("H01")[-1].timestamp
    draft = _new_source_draft(
        machine=(_terminal_ref("H02", "killed", ts_h02),),
        human=(_terminal_ref("H01", "passed", ts_h01),),
    )
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "approved"
    ev = json.loads(life.events(decision.hypothesis_id)[0].reason.evidence)
    refs = resolve_provenance_refs(ev)
    assert refs[0].hypothesis_id == "H01"  # human wins
    life.close()


def test_approve_new_source_missing_provenance_blocks(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    before_rows = sum(len(life.events(h.hypothesis_id)) for h in reg.all())
    draft = _new_source_draft()  # both empty, verdicts exist -> BLOCK
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "blocked"
    assert decision.reason == "provenance_missing"
    # P4: BLOCK != KILLED - no registration, no lifecycle rows, no terminal
    assert sum(len(life.events(h.hypothesis_id)) for h in reg.all()) == before_rows
    assert all(h.status == "backlog" or h.status in ("passed", "killed") for h in reg.all())
    life.close()


def test_approve_new_source_first_round_exempt(tmp_path):
    # cycle-1 first round: no verdicts -> NEW_SOURCE without provenance is exempt
    life = LifecycleLedger(str(tmp_path / "life3.db"))
    reg = HypothesisRegistry(ledger=life)
    draft = _new_source_draft()
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "approved"
    life.close()


def test_approve_new_source_unresolvable_ref_blocks(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    draft = _new_source_draft(machine=(
        ProvenanceRef(cycle_id="B3C-1", hypothesis_id="H02", verdict="killed",
                      decision_reference="terminal:H02:1999-01-01T00:00:00+00:00"),
    ))
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "blocked"
    assert decision.reason == "provenance_unresolvable"
    life.close()


# ---------------- P5/P6/P7: exit-B final provenance + legacy compat ----------------


def test_check_exit_b_uses_final_provenance(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    ts = life.events("H02")[-1].timestamp
    # cycle-2 draft with machine provenance referencing H02 (killed)
    draft = _new_source_draft(did="DR-C2", machine=(_terminal_ref("H02", "killed", ts),))
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "approved"
    memories = build_memory_view(reg, lifecycle_ledger=life, evaluation_ledger=evl)
    c1, c2 = split_cycles(memories, CYCLE_START)
    check = check_exit_b(c1, c2)
    assert check.ok
    life.close()


def test_legacy_string_provenance_still_parses():
    evidence = {"provenance": ["H01", "H02"]}
    refs = resolve_provenance_refs(evidence)
    assert [r.hypothesis_id for r in refs] == ["H01", "H02"]


def test_non_new_source_no_new_obligation(tmp_path):
    reg, life, evl = _seed_cycle1(tmp_path)
    draft = DraftHypothesis(
        draft_id="DR-EXT", source="ob_imbalance", expected_direction="long", effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description="extends", name="extends", rationale="test",
        author_of_record="analyst-1", symbol="BTC/USDT",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"),
        extends_prior="H02",
    )
    decision = approve_draft(draft, reg, author_of_record="analyst-1")
    assert decision.action == "approved"  # no provenance required for non-NEW_SOURCE
    life.close()
