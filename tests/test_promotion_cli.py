"""Sprint 7 Commit 2: `admin model-promote` + `admin promotion-history` CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import make_envelope
from sigforge.cli.admin import register_admin_parsers
from sigforge.cli.main import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]


def _manifest(model_id: str) -> dict:
    return {
        "model_id": model_id,
        "symbol": "BTC/USDT",
        "horizon": 12,
        "manifest_fingerprint": "fp_manifest",
    }


def _setup(
    evidence_dir: Path,
    model_id: str,
    stage: str,
    names: tuple[str, ...],
    *,
    research_only: bool = False,
) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "run_manifest-000000000001.json").write_text(
        json.dumps(_manifest(model_id)), encoding="utf-8"
    )
    for name in names:
        scope = (
            "system" if name in ("risk_evidence", "tca", "live_preflight") else "model"
        )
        envelope = make_envelope(
            model_id="" if scope == "system" else model_id,
            manifest_fingerprint="" if scope == "system" else "fp_manifest",
            evidence_name=name,
            stage=stage,
            scope=scope,
            data={"producer": "test"},
            research_only=research_only,
        )
        (evidence_dir / f"{name}.json").write_text(
            json.dumps(envelope.to_dict()), encoding="utf-8"
        )


def _admin_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="admin_command")
    register_admin_parsers(sub)
    return parser


def test_model_promote_parser_registered(tmp_path) -> None:
    parser = _admin_parser()
    args = parser.parse_args(
        [
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "backtest",
            "--data-dir",
            str(tmp_path / "data"),
        ]
    )
    assert args.admin_command == "model-promote"
    assert args.model_id == "m1"
    assert args.to_stage == "backtest"
    assert args.data_dir == str(tmp_path / "data")


def test_promotion_history_parser_registered(tmp_path) -> None:
    parser = _admin_parser()
    args = parser.parse_args(
        [
            "promotion-history",
            "--model-id",
            "m1",
            "--data-dir",
            str(tmp_path / "data"),
            "--json",
        ]
    )
    assert args.admin_command == "promotion-history"
    assert args.model_id == "m1"
    assert args.data_dir == str(tmp_path / "data")
    assert args.json is True


def test_model_promote_success_writes_receipt(tmp_path, capsys) -> None:
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    _setup(evidence_dir, "m1", "research", ())
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "research",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"]["allowed"] is True
    assert payload["receipt"] is not None
    assert payload["receipt"]["to_stage"] == "research"
    assert len(payload["receipt"]["receipt_hash"]) == 64
    assert (data_dir / "promotion" / "promotion_registry.db").exists()


def test_model_promote_missing_evidence_fails_closed(tmp_path, capsys) -> None:
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    _setup(evidence_dir, "m1", "research", ())
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "research",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--json",
        ]
    )
    assert rc == 0  # research only needs manifest
    capsys.readouterr()
    # promote to backtest without backtest_disclosure -> blocked
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "backtest",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--json",
        ]
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"]["allowed"] is False
    assert payload["receipt"] is None
    assert any(
        "missing evidence: backtest_disclosure" in r
        for r in payload["verdict"]["reasons"]
    )


def test_model_promote_unknown_stage_fails_closed(tmp_path, capsys) -> None:
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    _setup(evidence_dir, "m1", "research", ())
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "production",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--json",
        ]
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"]["allowed"] is False
    assert any("unknown stage" in r for r in payload["verdict"]["reasons"])


def test_model_promote_small_live_requires_human_approval(
    tmp_path, capsys
) -> None:
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    all_evidence = (
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
        "live_preflight",
    )
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "run_manifest-000000000001.json").write_text(
        json.dumps(_manifest("m1")), encoding="utf-8"
    )
    for stage in ("research", "backtest", "paper", "dry_run", "demo"):
        _setup(evidence_dir, "m1", stage, all_evidence)
        rc = cli_main(
            [
                "admin",
                "model-promote",
                "--model-id",
                "m1",
                "--to-stage",
                stage,
                "--data-dir",
                str(data_dir),
                "--evidence-dir",
                str(evidence_dir),
                "--json",
            ]
        )
        assert rc == 0, stage
        capsys.readouterr()
    _setup(evidence_dir, "m1", "small_live", all_evidence)
    # without explicit human approval -> blocked
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "small_live",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--json",
        ]
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"]["allowed"] is False
    assert any("human approval" in r for r in payload["verdict"]["reasons"])
    # explicit human approval -> allowed
    rc = cli_main(
        [
            "admin",
            "model-promote",
            "--model-id",
            "m1",
            "--to-stage",
            "small_live",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--human-approve",
            "--promoted-by",
            "reviewer",
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["receipt"]["human_approved"] is True
    assert payload["receipt"]["promoted_by"] == "reviewer"


def test_promotion_history_read_only(tmp_path, capsys) -> None:
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    _setup(evidence_dir, "m1", "research", ())
    assert (
        cli_main(
            [
                "admin",
                "model-promote",
                "--model-id",
                "m1",
                "--to-stage",
                "research",
                "--data-dir",
                str(data_dir),
                "--evidence-dir",
                str(evidence_dir),
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    db_path = data_dir / "promotion" / "promotion_registry.db"
    before = db_path.read_bytes()
    before_mtime = db_path.stat().st_mtime_ns
    rc = cli_main(
        [
            "admin",
            "promotion-history",
            "--model-id",
            "m1",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 1
    assert payload["current_stage"] == "research"
    assert payload["records"][0]["receipt_hash"]
    # read-only: registry file untouched
    assert db_path.read_bytes() == before
    assert db_path.stat().st_mtime_ns == before_mtime


def test_promotion_history_missing_db_is_read_only(tmp_path, capsys) -> None:
    data_dir = tmp_path / "data"
    db_path = data_dir / "promotion" / "promotion_registry.db"
    rc = cli_main(
        [
            "admin",
            "promotion-history",
            "--model-id",
            "m1",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 0
    assert payload["current_stage"] is None
    # strictly read-only: no registry file created
    assert not db_path.exists()


def _tree_snapshot(path: Path):
    """(relpath, size, mtime_ns) of every file under ``path``; None if absent.

    Isolation is "this test did not create or modify it": the repo's own
    data/promotion may legitimately exist from real operator promotions.
    """
    if not path.exists():
        return None
    return sorted(
        (str(p.relative_to(path)), p.stat().st_size, p.stat().st_mtime_ns)
        for p in path.rglob("*")
        if p.is_file()
    )


def test_promotion_cli_data_isolation(tmp_path, capsys) -> None:
    repo_promotion = REPO_ROOT / "data" / "promotion"
    before = _tree_snapshot(repo_promotion)
    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "ev"
    _setup(evidence_dir, "m1", "research", ())
    assert (
        cli_main(
            [
                "admin",
                "model-promote",
                "--model-id",
                "m1",
                "--to-stage",
                "research",
                "--data-dir",
                str(data_dir),
                "--evidence-dir",
                str(evidence_dir),
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (data_dir / "promotion" / "promotion_registry.db").exists()
    # no canonical repo data touched (it may hold real operator promotions)
    assert _tree_snapshot(repo_promotion) == before
    assert not (REPO_ROOT / "data" / "promotion_registry.db").exists()
