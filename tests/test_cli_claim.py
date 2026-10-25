"""Tests for `sf alpha claim` CLI (ADR-0514 / EP1 Phase 11 I6)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from sigforge.cli import alpha as cli_alpha
from sigforge.cli.alpha import cmd_alpha_claim_assess

REAL_UNIVERSE = "binance_spot_v1"
REAL_FINGERPRINT = "973815b94920"
REAL_PANEL = "data/factor_panel_phase10.db"

REAL_ARTIFACTS = (
    Path("data/factor_panel_phase10.db").is_file()
    and Path("data/phase10_r1/sigforge_evaluation.db").is_file()
)


def _ns(tmp_path, **kwargs) -> argparse.Namespace:
    base = dict(
        hypothesis="H-X",
        claim_type="all",
        direction="long",
        ic_range=(-0.02, 0.02),
        regime="all",
        data_dir=str(tmp_path),
        eval_db=None,
        panel_db=REAL_PANEL,
        universe_version=REAL_UNIVERSE,
        fingerprint=REAL_FINGERPRINT,
        data_cutoff="2026-07-01",
        window_end="2026-08-05",
        label_version="",
        label_coverage=None,
        label_source="",
        cycle_db="",
        seed=0,
        submissions_dir=str(tmp_path / "subs"),
        record_submission=True,
        out_dir=None,
        json=False,
        md=False,
        dry_run=False,
    )
    base.update(kwargs)
    return argparse.Namespace(**base)


def test_parser_smoke_claim_assess() -> None:
    parser = argparse.ArgumentParser()
    cli_alpha.register_parsers(parser.add_subparsers())
    args = parser.parse_args(
        [
            "alpha",
            "claim",
            "assess",
            "--hypothesis",
            "H-R1",
            "--type",
            "all",
            "--direction",
            "long",
            "--ic-range=-0.02,0.02",
            "--data-cutoff",
            "2026-07-01",
            "--window-end",
            "2026-08-05",
            "--panel-db",
            REAL_PANEL,
            "--cycle-db",
            "data/alpha_cycle.db",
        ]
    )
    assert args.alpha_command == "claim"
    assert args.alpha_claim_command == "assess"
    assert args.claim_type == "all"
    assert args.cycle_db == "data/alpha_cycle.db"
    # OI-17: new claims default to the current universe; v1 panels name v1.
    assert args.universe_version == "binance_spot_v2"


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
def test_phase10_all_dry_run_insufficient(tmp_path, capsys) -> None:
    rc = cmd_alpha_claim_assess(
        _ns(
            tmp_path,
            hypothesis="H-R1",
            data_dir="data/phase10_r1",
            dry_run=True,
            json=True,
        )
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "INSUFFICIENT"
    assert payload["reason"] == "insufficient_oos_cycles"


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
def test_dry_run_zero_write(tmp_path) -> None:
    out = tmp_path / "out"
    subs = tmp_path / "subs"
    rc = cmd_alpha_claim_assess(
        _ns(
            tmp_path,
            hypothesis="H-R1",
            data_dir="data/phase10_r1",
            dry_run=True,
            out_dir=str(out),
            submissions_dir=str(subs),
        )
    )
    assert rc == 0
    assert not list(out.glob("*"))
    assert not list(subs.glob("*"))


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
def test_dry_run_ignores_record_submission(tmp_path) -> None:
    rc = cmd_alpha_claim_assess(
        _ns(
            tmp_path,
            hypothesis="H-R1",
            data_dir="data/phase10_r1",
            dry_run=True,
            record_submission=True,
        )
    )
    assert rc == 0
    assert not list((tmp_path / "subs").glob("*"))


def test_per_regime_short_circuit(tmp_path, capsys) -> None:
    rc = cmd_alpha_claim_assess(_ns(tmp_path, claim_type="per_regime", json=True))
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "INSUFFICIENT"
    assert payload["reason"] == "regime_slice_evidence_missing"


def test_cross_regime_short_circuit(tmp_path, capsys) -> None:
    rc = cmd_alpha_claim_assess(_ns(tmp_path, claim_type="cross_regime", json=True))
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "INSUFFICIENT"
    assert payload["reason"] == "cross_regime_evidence_missing"


def test_event_risk_short_circuit(tmp_path, capsys) -> None:
    rc = cmd_alpha_claim_assess(_ns(tmp_path, regime="event_risk", json=True))
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "INSUFFICIENT"
    # event_risk regime no longer short-circuits claims (Node 4).
    assert payload["reason"] != "news_pit_missing"


def test_bad_claim_type_rejected(tmp_path) -> None:
    rc = cmd_alpha_claim_assess(_ns(tmp_path, claim_type="bogus"))
    assert rc == 1


@pytest.mark.skipif(
    not REAL_ARTIFACTS,
    reason="real Phase 10 artifacts absent (CI checkout has no data/)",
)
def test_report_written_non_dry(tmp_path) -> None:
    out = tmp_path / "out"
    rc = cmd_alpha_claim_assess(
        _ns(
            tmp_path,
            hypothesis="H-R1",
            data_dir="data/phase10_r1",
            out_dir=str(out),
            md=True,
        )
    )
    assert rc == 0
    files = list(out.glob("*.json")) + list(out.glob("*.md"))
    assert len(files) == 2
