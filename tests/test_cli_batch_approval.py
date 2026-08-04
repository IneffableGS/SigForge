"""Tests for B1-I11 CLI batch flow: agent draft -> queue -> batch approve/veto.

Covers the I11 acceptance criteria:
- directive -> batch generation -> queue (only GateStatus=PASS);
- batch approve -> Lifecycle Ledger creation events (author_of_record = approver);
- whole-batch veto path (--veto) keeps terminal REJECTED state + reason;
- machine-eliminated drafts stay visible in the audit view (reason_code).
Machines never write to the Lifecycle Ledger; only approve_draft does.
"""
from __future__ import annotations

import argparse
import json

from sigforge.layer7_evolution.alpha.batch import queue_by_batch
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger


def _agent_ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "symbols": "BTC/USDT",
        "sources": "",
        "contexts": "",
        "budget": 6,
        "allowed_lineage": "",
        "reference_cycle": "CYCLE-T1",
        "seed": 7,
        "no_llm": True,
        "data_dir": str(data_dir),
        "json": True,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _list_ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {"data_dir": str(data_dir), "json": True, "batch": None, "group": None}
    base.update(kwargs)
    return argparse.Namespace(**base)


def _approve_ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "draft_id": None,
        "batch": None,
        "author": "analyst-1",
        "data_dir": str(data_dir),
        "json": True,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _reject_ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "draft_id": None,
        "batch": None,
        "veto": False,
        "reason": "",
        "author": "analyst-1",
        "data_dir": str(data_dir),
        "json": True,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _run_agent_draft(data_dir, capsys, **kwargs) -> dict:
    from sigforge.cli.alpha import cmd_alpha_agent_draft

    ns = _agent_ns(data_dir, **kwargs)
    assert cmd_alpha_agent_draft(ns) == 0
    return json.loads(capsys.readouterr().out)


def _elimination_directive(data_dir, capsys) -> dict:
    """ma_crossover is known but not dead, so CONDITIONING + NEW_CONTEXT
    produce the same (source, direction, context) claim key and G5 dedup
    deterministically eliminates one of the two generated drafts."""
    return _run_agent_draft(
        data_dir,
        capsys,
        sources="ma_crossover",
        contexts="volatility",
        budget=2,
        seed=3,
    )


class TestAgentDraftBatch:
    def test_directive_batch_generation_queue(self, tmp_path, capsys):
        payload = _elimination_directive(tmp_path, capsys)

        batch = payload["batch"]
        assert batch["batch_id"].startswith("B-")
        assert len(batch["items"]) == 2
        assert len(payload["survivors"]) == 1
        assert len(payload["eliminated"]) == 1
        assert payload["queue"] == [d["draft_id"] for d in payload["survivors"]]

        survivor = payload["survivors"][0]
        assert survivor["batch_id"] == batch["batch_id"]
        assert "review_state" not in survivor  # PENDING serializes as omitted
        assert survivor["gate_verdicts"]
        assert all(v["passed"] for v in survivor["gate_verdicts"])
        assert all(v["gate_version"] for v in survivor["gate_verdicts"])
        assert any(
            v.get("memory_snapshot_ref") == "CYCLE-T1"
            for v in survivor["gate_verdicts"]
        )
        assert survivor["provenance"]

        eliminated = payload["eliminated"][0]
        assert eliminated["review_state"] == "eliminated"
        assert eliminated["review_reason"] == "DEDUP_STRUCTURAL"
        assert eliminated["gate_verdicts"][-1]["reason_code"] == "DEDUP_STRUCTURAL"
        assert eliminated["gate_verdicts"][-1]["gate"] == "dedup"

        # the human review queue projection only contains the PASS survivor
        store = DraftStore(tmp_path / "alpha_drafts.json")
        queue = queue_by_batch(store.all())
        assert [d.draft_id for d in queue[batch["batch_id"]]] == [
            survivor["draft_id"]
        ]

    def test_machine_draft_never_writes_ledger(self, tmp_path, capsys):
        _elimination_directive(tmp_path, capsys)
        ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        try:
            # only the 5 builtin creation events; no hypothesis was registered
            assert ledger.count() == 5
        finally:
            ledger.close()

    def test_list_batch_and_group_views(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_list

        payload = _elimination_directive(tmp_path, capsys)
        batch_id = payload["batch"]["batch_id"]

        assert cmd_alpha_list(_list_ns(tmp_path, batch=batch_id)) == 0
        listed = json.loads(capsys.readouterr().out)
        assert listed["count"] == 2
        assert all(d["batch_id"] == batch_id for d in listed["drafts"])

        for group in ("source", "lineage", "state"):
            assert cmd_alpha_list(_list_ns(tmp_path, group=group)) == 0
            assert json.loads(capsys.readouterr().out)["count"] == 2

    def test_deterministic_replay_same_seed(self, tmp_path, capsys):
        first = _elimination_directive(tmp_path, capsys)
        second = _elimination_directive(tmp_path, capsys)

        assert first["batch"]["directive_hash"] == second["batch"]["directive_hash"]
        assert first["batch"]["batch_id"] != second["batch"]["batch_id"]

        def signature(payload):
            return sorted(
                (d["source"], d["expected_direction"], d["lineage"]["basis"])
                for d in payload["survivors"] + payload["eliminated"]
            )

        assert signature(first) == signature(second)


class TestBatchApproval:
    def test_batch_approve_writes_ledger_creation_events(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_approve

        payload = _elimination_directive(tmp_path, capsys)
        batch_id = payload["batch"]["batch_id"]
        survivor = payload["survivors"][0]

        ns = _approve_ns(tmp_path, batch=batch_id, author="researcher-9")
        assert cmd_alpha_approve(ns) == 0
        decision = json.loads(capsys.readouterr().out)
        assert decision["batch"] == batch_id
        assert decision["approved"] == 1
        assert decision["blocked"] == 0

        hyp_id = decision["decisions"][0]["hypothesis_id"]
        ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        try:
            events = ledger.events(hyp_id)
        finally:
            ledger.close()
        assert len(events) == 1
        assert events[0].from_status == ""
        assert events[0].to_status == "backlog"
        evidence = json.loads(events[0].reason.evidence)
        assert evidence["event"] == "draft_approved"
        assert evidence["author_of_record"] == "researcher-9"
        assert evidence["contract"]["source"] == survivor["source"]

        # approved draft is removed; the eliminated draft stays for the audit
        store = DraftStore(tmp_path / "alpha_drafts.json")
        remaining = store.all()
        assert [d.draft_id for d in remaining] == [
            payload["eliminated"][0]["draft_id"]
        ]

    def test_single_approve_path_unchanged(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_approve

        payload = _elimination_directive(tmp_path, capsys)
        survivor = payload["survivors"][0]
        ns = _approve_ns(tmp_path, draft_id=survivor["draft_id"], author="human-1")
        assert cmd_alpha_approve(ns) == 0
        decision = json.loads(capsys.readouterr().out)
        assert decision["action"] == "approved"
        assert decision["hypothesis_id"] == "H06"


class TestBatchVeto:
    def test_batch_veto_keeps_terminal_rejected_state(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_list, cmd_alpha_reject

        payload = _elimination_directive(tmp_path, capsys)
        batch_id = payload["batch"]["batch_id"]

        ns = _reject_ns(tmp_path, batch=batch_id, veto=True, author="pm-1")
        assert cmd_alpha_reject(ns) == 0
        outcome = json.loads(capsys.readouterr().out)
        assert outcome["rejected"] == 1
        assert outcome["veto"] is True
        assert outcome["reason"] == "vetoed by pm-1"

        assert cmd_alpha_list(_list_ns(tmp_path)) == 0
        drafts = json.loads(capsys.readouterr().out)["drafts"]
        survivor = next(
            d for d in drafts if d["draft_id"] == payload["survivors"][0]["draft_id"]
        )
        assert survivor["review_state"] == "rejected"
        assert survivor["review_reason"] == "vetoed by pm-1"
        eliminated = next(
            d for d in drafts if d["draft_id"] == payload["eliminated"][0]["draft_id"]
        )
        assert eliminated["review_state"] == "eliminated"

    def test_batch_reject_with_custom_reason(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_reject

        payload = _elimination_directive(tmp_path, capsys)
        ns = _reject_ns(tmp_path, batch=payload["batch"]["batch_id"], reason="low value")
        assert cmd_alpha_reject(ns) == 0
        outcome = json.loads(capsys.readouterr().out)
        assert outcome["rejected"] == 1
        assert outcome["reason"] == "low value"
