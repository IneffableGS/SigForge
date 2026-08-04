# B4-I4: `sf alpha cycle advance` CLI (ADR-0504 BC-2 / BC-3; B4-E1 / E2).

"""Covers the frozen I4 acceptance criteria:
- --dry-run zero writes: no alpha_cycle.db, no EvaluationLedger file, lifecycle
  ledger untouched beyond the builtin creation rows;
- normal advance: ADVANCED event + cursor move + derived boundary;
- exit codes: 0 ADVANCED; 1 BLOCKED or REJECTED;
- json output carries the full AdvanceOutcome (status / cursor / assertions).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # repo tests convention
import test_cycle_advance as tca  # same-dir fixture family (seed + cycle-2 content)


def _ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "cycle": "B3C-1",
        "dry_run": False,
        "data_dir": str(data_dir),
        "eval_db": None,
        "json": True,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _run(data_dir, capsys, **kwargs):
    from sigforge.cli.alpha import cmd_alpha_cycle_advance

    code = cmd_alpha_cycle_advance(_ns(data_dir, **kwargs))
    payload = json.loads(capsys.readouterr().out)
    return code, payload


class TestDryRunZeroWrite:
    def test_fresh_dir_dry_run_creates_no_cycle_db(self, tmp_path, capsys):
        code, payload = _run(tmp_path, capsys, dry_run=True)

        assert code == 0
        assert payload["status"] == "ADVANCED"
        assert payload["appended"] is False
        assert payload["cursor_after"] is None

        # B4 dry-run zero write: no alpha_cycle.db, no EvaluationLedger file
        assert not (tmp_path / "alpha_cycle.db").exists()
        assert not (tmp_path / "sigforge_evaluation.db").exists()

        # lifecycle ledger untouched beyond the 5 builtin creation rows
        from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

        ledger = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        try:
            assert ledger.count() == 5
        finally:
            ledger.close()

    def test_dry_run_does_not_append_on_existing_ledger(self, tmp_path, capsys):
        registry, lifecycle, evaluation = tca._seed_cycle1(tmp_path)
        lifecycle.close()
        assert _run(tmp_path, capsys, cycle="B3C-1")[0] == 0

        before = _cycle_rows(tmp_path)
        code, payload = _run(tmp_path, capsys, cycle="B3C-2", dry_run=True)
        assert code == 0
        assert payload["status"] == "ADVANCED"
        assert payload["appended"] is False
        assert payload["cursor_after"] == "B3C-1"  # dry-run never moves the cursor
        assert _cycle_rows(tmp_path) == before


def _cycle_rows(data_dir) -> int:
    from sigforge.layer7_evolution.alpha.cycle_ledger import CycleLedger

    ledger = CycleLedger(data_dir / "alpha_cycle.db")
    try:
        return ledger.count()
    finally:
        ledger.close()


class TestAdvance:
    def test_single_cycle_advance(self, tmp_path, capsys):
        registry, lifecycle, evaluation = tca._seed_cycle1(tmp_path)
        lifecycle.close()
        code, payload = _run(tmp_path, capsys, cycle="B3C-1")

        assert code == 0
        assert payload["status"] == "ADVANCED"
        assert payload["appended"] is True
        assert payload["cursor_before"] is None
        assert payload["cursor_after"] == "B3C-1"
        assert payload["boundary"] == tca.BOUNDARY
        assert (tmp_path / "alpha_cycle.db").exists()
        assert [c["name"] for c in payload["report"]["checks"]] == [
            "a_collision_justification",
            "b_provenance_reference",
            "c_evidence_chain",
            "d_allocation_queryable",
        ]

    def test_cycle2_with_justification_advances(self, tmp_path, capsys):
        registry, lifecycle, evaluation = tca._seed_cycle1(tmp_path)
        try:
            tca._add_cycle2_content(registry, evaluation)
        finally:
            lifecycle.close()
        assert _run(tmp_path, capsys, cycle="B3C-1")[0] == 0
        code, payload = _run(tmp_path, capsys, cycle="B3C-2")

        assert code == 0
        assert payload["status"] == "ADVANCED"
        assert payload["cursor_after"] == "B3C-2"
        assert payload["assertions"]["a_collision_justification"]["ok"] is True


class TestExitCodes:
    def test_rejected_returns_1(self, tmp_path, capsys):
        registry, lifecycle, evaluation = tca._seed_cycle1(tmp_path)
        lifecycle.close()
        # B3C-2 before any ADVANCED violates strict order (must be B3C-1 first)
        code, payload = _run(tmp_path, capsys, cycle="B3C-2")
        assert code == 1
        assert payload["status"] == "REJECTED"
        assert payload["appended"] is False
        assert not (tmp_path / "alpha_cycle.db").exists()  # rejected before any write

    def test_blocked_returns_1(self, tmp_path, capsys):
        registry, lifecycle, evaluation = tca._seed_cycle1(tmp_path)
        try:
            tca._add_cycle2_content(registry, evaluation)
            tca._register_repeat(registry)
        finally:
            lifecycle.close()
        assert _run(tmp_path, capsys, cycle="B3C-1")[0] == 0
        code, payload = _run(tmp_path, capsys, cycle="B3C-2")

        assert code == 1
        assert payload["status"] == "BLOCKED"
        assert "H08" in payload["assertions"]["a_collision_justification"]["violations"]
        assert payload["cursor_after"] == "B3C-1"  # BLOCKED never advances
