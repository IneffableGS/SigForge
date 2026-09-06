"""Task 4: append-only advisory decision log + fingerprint integrity."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    proposal_fingerprint,
)
from sigforge.research_advisory.proposal_store import AdvisoryProposalStore


def _sample_proposal(**overrides):
    base = {
        "proposal_id": "adv-abc123",
        "analysis_id": "analysis-1",
        "unit_ref": None,
        "symbol": "BTCUSDT",
        "direction": "long",
        "confidence": 0.6,
        "rationale": "sealed research artifact advisory",
        "artifact_fingerprint": "0" * 64,
        "artifact_type": "sealed_analysis",
        "generated_at_utc": datetime(2026, 9, 6, tzinfo=timezone.utc),
        "expires_at_utc": datetime(2099, 1, 1, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return ResearchSignalProposal(**base)


def test_create_and_list(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    store.create(_sample_proposal())
    assert len(store.list()) == 1


def test_duplicate_create_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    store.create(_sample_proposal())
    with pytest.raises(ValueError, match="duplicate"):
        store.create(_sample_proposal())


def test_approve_binds_fingerprint(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    rec = store.approve(p, approver="human-1")
    assert rec["proposal_fingerprint"] == proposal_fingerprint(p)
    assert rec["approver"] == "human-1"


def test_approve_missing_or_decided_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    stored = _sample_proposal(proposal_id="adv-stored")
    missing = _sample_proposal(proposal_id="adv-missing")
    store.create(stored)
    with pytest.raises(ValueError, match="missing"):
        store.approve(missing, approver="human-1")


def test_expired_approval_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    store.create(p)
    with pytest.raises(ValueError, match="expired"):
        store.approve(
            p, approver="human-1", now=datetime(2021, 1, 1, tzinfo=timezone.utc)
        )


def test_replay_and_duplicate_approval_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    store.approve(p, approver="human-1")
    with pytest.raises(ValueError, match="already"):
        store.approve(p, approver="human-1")


def test_fingerprint_mutation_detected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    line = (tmp_path / "proposals.jsonl").read_text(encoding="utf-8")
    (tmp_path / "proposals.jsonl").write_text(
        line.replace(p.proposal_id, "adv-evil"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="integrity|fingerprint"):
        store.list()


def test_approval_for_returns_latest_approved(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    assert store.approval_for(p.proposal_id) is None
    rec = store.approve(p, approver="human-1")
    got = store.approval_for(p.proposal_id)
    assert got is not None
    assert got["event"] == "approved"
    assert got["proposal_fingerprint"] == rec["proposal_fingerprint"]
