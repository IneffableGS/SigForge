"""Tests for application.alpha_draft_batch / alpha_registry_view (P3 Task 1)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.alpha_draft_batch import run_draft_batch
from sigforge.application.alpha_registry_view import LEDGER_DB_NAME, readonly_ledger_copy
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.research_agent import GeneratorProvenance
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

_NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


def _run(store_path: Path) -> dict:
    return run_draft_batch(
        memories=[],
        store_path=store_path,
        directive=ResearchDirective(symbols=["BTC/USDT"], budget=3),
        seed=7,
        use_llm=False,
        now=lambda: _NOW,
    )


def _content(draft: dict) -> dict:
    skip = {"draft_id", "batch_id", "created_at", "generated_at", "reviewed_at"}
    return {k: v for k, v in draft.items() if k not in skip}


def test_run_draft_batch_rule_path_persists_pending_drafts(tmp_path):
    payload = _run(tmp_path / "drafts.db")
    assert set(payload) == {"batch", "survivors", "eliminated", "queue"}
    stored = {d.draft_id for d in DraftStore(tmp_path / "drafts.db").all()}
    assert payload["queue"] and set(payload["queue"]) <= stored
    for survivor in payload["survivors"]:
        lines = [GeneratorProvenance.from_line(p) for p in survivor["provenance"]]
        assert lines and all(p.seed == 7 for p in lines)

    again = _run(tmp_path / "drafts2.db")
    assert [_content(d) for d in payload["survivors"]] == [_content(d) for d in again["survivors"]]


def _seed_ledger(path: Path) -> None:
    ledger = LifecycleLedger(path)
    ledger.append(
        HypothesisTransitionEvent(
            "H-X", "backlog", "validating", TransitionReason("GATE_PASSED"), "2026-01-01T00:00:00+00:00"
        )
    )
    ledger.close()


def test_readonly_ledger_copy_never_writes(tmp_path):
    path = tmp_path / LEDGER_DB_NAME
    _seed_ledger(path)
    before = path.read_bytes()
    copy = readonly_ledger_copy(tmp_path)
    assert copy.replay() == {"H-X": "validating"}
    copy.append(
        HypothesisTransitionEvent(
            "H-Y", "backlog", "validating", TransitionReason("GATE_PASSED"), "2026-01-02T00:00:00+00:00"
        )
    )
    copy.close()
    assert path.read_bytes() == before


def test_readonly_ledger_copy_missing_file_is_empty(tmp_path):
    copy = readonly_ledger_copy(tmp_path)
    assert copy.replay() == {}
    assert not (tmp_path / LEDGER_DB_NAME).exists()
