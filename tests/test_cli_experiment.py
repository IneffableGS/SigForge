"""B3-I7: `sf alpha experiment run` CLI + --dry-run (ADR-B3 v0.3 BE-6 / B3-E1 / B3-E3).

Covers the frozen I7 acceptance criteria:
- `--dry-run` zero writes: no EvaluationLedger file, no DraftStore save, no
  Ledger transitions (Ledger / DraftStore / EvaluationLedger counts unchanged);
- normal single-round run: schedule PASS, candidates stop at the human queue
  (W2: the CLI never approves);
- `--max-rounds` bounds the round loop;
- exit code semantics: 0 on success, non-zero on rejection (bad cycle id);
- the CLI module never calls or imports approve_draft (static guard).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _ns(data_dir: Path, **kwargs) -> argparse.Namespace:
    base = {
        "cycle": "B3C-1",
        "symbols": "BTC/USDT",
        "sources": "open_interest",
        "contexts": "",
        "budget": 3,
        "allowed_lineage": "",
        "seed": 7,
        "max_rounds": 1,
        "min_interval": 0.0,
        "cycle_floor": None,
        "dry_run": False,
        "data_dir": str(data_dir),
        "json": True,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _run(data_dir, capsys, **kwargs) -> dict:
    from sigforge.cli.alpha import cmd_alpha_experiment

    code = cmd_alpha_experiment(_ns(data_dir, **kwargs))
    payload = json.loads(capsys.readouterr().out)
    return code, payload


class TestDryRunZeroWrite:
    def test_fresh_dir_creates_no_evaluation_or_draft_files(self, tmp_path, capsys):
        code, payload = _run(tmp_path, capsys, dry_run=True)

        assert code == 0
        assert payload["cycle_id"] == "B3C-1"
        assert payload["schedule"]["passed"] is True
        assert len(payload["rounds"]) == 1

        # read-only simulation: no EvaluationLedger, no DraftStore on disk
        assert not (tmp_path / "sigforge_evaluation.db").exists()
        assert not (tmp_path / "alpha_drafts.json").exists()

        # the only Ledger rows are the 5 builtin creation events ? no transitions
        ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        try:
            assert ledger.count() == 5
        finally:
            ledger.close()

    def test_counts_unchanged_after_normal_run(self, tmp_path, capsys):
        assert _run(tmp_path, capsys)[0] == 0

        def counts():
            ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
            try:
                ledger_n = ledger.count()
            finally:
                ledger.close()
            drafts_n = len(DraftStore(tmp_path / "alpha_drafts.json").all())
            eval_n = EvaluationLedger(tmp_path / "sigforge_evaluation.db").count()
            return ledger_n, drafts_n, eval_n

        before = counts()
        assert before == (5, 2, 0)

        # dry-run over the same directive leaves every line count untouched
        code, _ = _run(tmp_path, capsys, dry_run=True)
        assert code == 0
        assert counts() == before


class TestNormalRunSmoke:
    def test_single_round_stops_at_queue(self, tmp_path, capsys):
        code, payload = _run(tmp_path, capsys)

        assert code == 0
        assert payload["schedule"]["passed"] is True
        assert len(payload["rounds"]) == 1
        round0 = payload["rounds"][0]
        assert round0["batch_id"].startswith("B3-B3C-1-R1-")
        assert round0["generated"] == 2
        assert round0["filtered"] == 0
        assert round0["queued"] == 2
        assert round0["approved_ids"] == []
        assert round0["validated_ids"] == []

        # W2: machine path persists the queue, nothing was approved
        drafts = DraftStore(tmp_path / "alpha_drafts.json").all()
        assert [d.draft_id for d in drafts] == round0["queue_ids"]
        ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        try:
            assert ledger.count() == 5
        finally:
            ledger.close()

    def test_max_rounds_bounds_the_loop(self, tmp_path, capsys):
        code, payload = _run(tmp_path, capsys, max_rounds=2)

        assert code == 0
        assert [r["round_index"] for r in payload["rounds"]] == [1, 2]
        assert payload["rounds"][0]["batch_id"] != payload["rounds"][1]["batch_id"]
        assert payload["rounds"][1]["batch_id"].startswith("B3-B3C-1-R2-")

    def test_cycle_floor_advisory_warning(self, tmp_path, capsys):
        code, payload = _run(tmp_path, capsys, dry_run=True, cycle_floor=1)

        assert code == 0
        assert payload["schedule"]["passed"] is True
        assert any("monotonic" in w for w in payload["warnings"])


class TestExitCodeSemantics:
    def test_invalid_cycle_rejected(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_experiment

        code = cmd_alpha_experiment(_ns(tmp_path, cycle="B1-EXIT"))
        out = capsys.readouterr().out
        assert code == 1
        assert "cycle_id must match B3C-<n>" in out

    def test_no_work_before_cycle_validation(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_experiment

        assert cmd_alpha_experiment(_ns(tmp_path, cycle="B1-EXIT")) == 1
        capsys.readouterr()
        # rejection happens before any DB / store file is created
        assert not (tmp_path / "alpha_lifecycle.db").exists()
        assert not (tmp_path / "sigforge_evaluation.db").exists()
        assert not (tmp_path / "alpha_drafts.json").exists()


class TestW2StaticGuard:
    def test_cli_never_approves(self):
        # the CLI hosts the HUMAN approve channel (cmd_alpha_approve) by design;
        # the guard applies to the experiment machine path only
        import inspect

        from sigforge.cli.alpha import cmd_alpha_experiment

        body = inspect.getsource(cmd_alpha_experiment)
        assert "approve_draft" not in body
        assert "approval_callback" not in body
