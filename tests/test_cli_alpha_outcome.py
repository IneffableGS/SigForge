"""B5-I7: `sf alpha outcome` CLI (reward / settle / rollback / query), G-4 layering.

Covers the frozen I7 acceptance criteria:
- smoke: parser accepts the four frozen command names;
- exit code semantics: 0 success / 1 rejection;
- `--dry-run` zero writes (no new ledger rows / byte-identical db);
- `--json` structured output;
- settle / reward distinguishable: reward leaves policy state unchanged,
  settle updates it.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pytest

from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _seed_ledger(
    eval_db: Path, trace_id: str = "t1", return_pct: float = 0.02, symbol: str = "BTCUSDT"
) -> EvaluationLedger:
    ledger = EvaluationLedger(eval_db)
    ledger.append(
        trace_id=trace_id, symbol=symbol, kind="paper_alpha",
        payload={"return_pct": return_pct, "symbol": symbol},
    )
    return ledger


def _ns(data_dir, **kwargs) -> argparse.Namespace:
    base = {
        "trace": "t1",
        "data_dir": str(data_dir),
        "eval_db": None,
        "dry_run": False,
        "json": True,
        "arm": None,
        "hypothesis_id": None,
        "symbol": None,
        "context_json": None,
        "reason": "",
        "by": None,
        "value": None,
    }
    base.update(kwargs)
    return argparse.Namespace(**base)


def _ctx(first: float = 1.0, size: int = 11) -> str:
    values = [0.0] * size
    values[0] = first
    return json.dumps(values)


def _policy_state(eval_db: Path) -> dict:
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS
    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
    from sigforge.layer7_evolution.bandit.outcome_replay import rebuild_policy_from_ledger
    from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB

    template = DiscountedLinUCB(arms=ARM_IDS, dim=CONTEXT_DIM, alpha=1.0, gamma=0.98)
    return rebuild_policy_from_ledger(EvaluationLedger(eval_db), policy=template)


def _alpha_parser() -> argparse.ArgumentParser:
    from sigforge.cli import alpha

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    alpha.register_parsers(sub)
    return parser


class TestParserSmoke:
    def test_frozen_command_names_accepted(self):
        parser = _alpha_parser()
        for argv in (
            ["alpha", "outcome", "reward", "--trace", "t1"],
            ["alpha", "outcome", "settle", "--trace", "t1", "--arm", "school_livermore"],
            ["alpha", "outcome", "rollback", "--trace", "t1", "--reason", "bad"],
            ["alpha", "outcome", "query", "--by", "arm", "--value", "school_livermore"],
        ):
            args = parser.parse_args(argv)
            assert args.alpha_command == "outcome"


class TestReward:
    def test_writes_reward_policy_untouched(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_reward

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        before = _policy_state(eval_db)
        code = cmd_alpha_outcome_reward(_ns(tmp_path, eval_db=str(eval_db)))
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["reward"] == pytest.approx(0.02)
        assert payload["wrote_reward"] is True
        assert EvaluationLedger(eval_db).count("bandit_outcome_reward") == 1
        assert _policy_state(eval_db) == before

    def test_dry_run_zero_writes(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_reward

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        bytes_before = eval_db.read_bytes()
        code = cmd_alpha_outcome_reward(_ns(tmp_path, eval_db=str(eval_db), dry_run=True))
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["dry_run"] is True
        assert payload["wrote_reward"] is False
        assert eval_db.read_bytes() == bytes_before
        assert EvaluationLedger(eval_db).count("bandit_outcome_reward") == 0

    def test_missing_outcome_exit_1(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_reward

        eval_db = tmp_path / "eval.db"
        EvaluationLedger(eval_db)
        code = cmd_alpha_outcome_reward(_ns(tmp_path, eval_db=str(eval_db)))
        out = capsys.readouterr().out
        assert code == 1
        assert "no parsable paper_alpha outcome" in out


class TestSettle:
    def test_settle_updates_policy(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        before = _policy_state(eval_db)
        code = cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["applied"] is True
        assert payload["arm"] == "school_livermore"
        assert payload["reward"] == pytest.approx(0.02)
        assert _policy_state(eval_db) != before
        assert EvaluationLedger(eval_db).count("bandit_state") == 1

    def test_dry_run_zero_writes(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        bytes_before = eval_db.read_bytes()
        code = cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), dry_run=True, arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["dry_run"] is True
        assert payload["would_apply"] is True
        assert eval_db.read_bytes() == bytes_before
        ledger = EvaluationLedger(eval_db)
        assert ledger.count("bandit_outcome_reward") == 0
        assert ledger.count("bandit_state") == 0

    def test_settle_after_rollback_exit_1(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_rollback, cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        assert cmd_alpha_outcome_rollback(
            _ns(tmp_path, eval_db=str(eval_db), reason="bad")
        ) == 0
        capsys.readouterr()
        code = cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        out = capsys.readouterr().out
        assert code == 1
        assert "voided" in out


class TestRollback:
    def test_voids_and_rebuilds_idempotent(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_rollback, cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        capsys.readouterr()
        code = cmd_alpha_outcome_rollback(_ns(tmp_path, eval_db=str(eval_db), reason="bad"))
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["wrote_void"] is True
        assert EvaluationLedger(eval_db).count("bandit_reward_void") == 1
        assert OutcomeQuery(EvaluationLedger(eval_db)).by_trace("t1")["voided"] is True

        capsys.readouterr()
        code = cmd_alpha_outcome_rollback(_ns(tmp_path, eval_db=str(eval_db), reason="again"))
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["wrote_void"] is False
        assert payload["already_voided"] is True
        assert EvaluationLedger(eval_db).count("bandit_reward_void") == 1

    def test_dry_run_no_void_row(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_rollback

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        code = cmd_alpha_outcome_rollback(_ns(tmp_path, eval_db=str(eval_db), dry_run=True))
        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["dry_run"] is True
        assert EvaluationLedger(eval_db).count("bandit_reward_void") == 0


class TestQuery:
    def test_three_keys_agree(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_query, cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        capsys.readouterr()

        assert cmd_alpha_outcome_query(
            _ns(tmp_path, eval_db=str(eval_db), by="trace", value="t1")
        ) == 0
        assert json.loads(capsys.readouterr().out)["applied_count"] == 1

        assert cmd_alpha_outcome_query(
            _ns(tmp_path, eval_db=str(eval_db), by="hypothesis", value="H001")
        ) == 0
        assert json.loads(capsys.readouterr().out)["settle_count"] == 1

        assert cmd_alpha_outcome_query(
            _ns(tmp_path, eval_db=str(eval_db), by="arm", value="school_livermore")
        ) == 0
        assert json.loads(capsys.readouterr().out)["settle_count"] == 1

    def test_empty_db_returns_zero(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_query

        eval_db = tmp_path / "eval.db"
        EvaluationLedger(eval_db)
        assert cmd_alpha_outcome_query(
            _ns(tmp_path, eval_db=str(eval_db), by="arm", value="school_livermore")
        ) == 0
        assert json.loads(capsys.readouterr().out)["settle_count"] == 0
        assert cmd_alpha_outcome_query(
            _ns(tmp_path, eval_db=str(eval_db), by="trace", value="missing")
        ) == 0
        assert json.loads(capsys.readouterr().out)["records"] == 0


class TestSettleGuards:
    def test_double_settle_exit_1(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        args = _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                   hypothesis_id="H001", context_json=_ctx())
        from sigforge.cli.alpha import cmd_alpha_outcome_settle as settle
        assert settle(args) == 0
        capsys.readouterr()
        code = settle(args)
        out = capsys.readouterr().out
        assert code == 1
        assert "already has an applied settlement" in out

    def test_double_settle_dry_run_exit_1(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db)
        first = _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                    hypothesis_id="H001", context_json=_ctx())
        assert cmd_alpha_outcome_settle(first) == 0
        capsys.readouterr()
        second = _ns(tmp_path, eval_db=str(eval_db), dry_run=True, arm="school_livermore",
                     hypothesis_id="H001", context_json=_ctx())
        code = cmd_alpha_outcome_settle(second)
        out = capsys.readouterr().out
        assert code == 1
        assert "already has an applied settlement" in out

    def test_settle_symbol_propagates_from_paper_alpha(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_outcome_settle

        eval_db = tmp_path / "eval.db"
        _seed_ledger(eval_db, trace_id="t1", symbol="ETH/USDT")
        code = cmd_alpha_outcome_settle(
            _ns(tmp_path, eval_db=str(eval_db), arm="school_livermore",
                hypothesis_id="H001", context_json=_ctx())
        )
        assert code == 0
        capsys.readouterr()
        ledger = EvaluationLedger(eval_db)
        settled = [r for r in ledger.by_kind("bandit_settled") if r["trace_id"] == "t1"][0]
        assert settled["symbol"] == "ETH/USDT"
