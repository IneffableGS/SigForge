"""Task 6: advisory CLI — paper only, no auto-approval."""

from __future__ import annotations

from pathlib import Path

from sigforge.cli.research_advisory import main
from sigforge.research_advisory.proposal_store import AdvisoryProposalStore


def _data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_DATA_DIR", str(tmp_path))
    return tmp_path


def test_propose_blocked_with_empty_source_set(tmp_path, monkeypatch):
    _data_dir(tmp_path, monkeypatch)
    rc = main(["propose", "--artifact", "analysis-1"])
    assert rc == 4


def test_approve_requires_existing_proposal(tmp_path, monkeypatch):
    _data_dir(tmp_path, monkeypatch)
    rc = main(["approve", "--proposal-id", "adv-missing", "--approver", "h"])
    assert rc != 0


def test_list_and_show_empty(tmp_path, monkeypatch):
    _data_dir(tmp_path, monkeypatch)
    assert main(["list"]) == 0
    assert main(["show", "--proposal-id", "adv-missing"]) != 0


def test_exec_paper_requires_persisted_approval(tmp_path, monkeypatch):
    _data_dir(tmp_path, monkeypatch)
    rc = main(["exec", "--proposal-id", "adv-1", "--mode", "paper"])
    assert rc == 5


def test_exec_does_not_approve(tmp_path, monkeypatch):
    _data_dir(tmp_path, monkeypatch)
    rc = main(["exec", "--proposal-id", "adv-1", "--mode", "paper"])
    assert rc == 5
    store = AdvisoryProposalStore(
        Path(tmp_path) / "research_advisory" / "proposals.jsonl"
    )
    assert store.approval_for("adv-1") is None
