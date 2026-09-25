"""``sig-forge futures-measurement`` surface stays read-only and closed."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.cli.main import main


def _run(capsys, *argv: str) -> dict:
    # ``--json`` is a root-level flag, exactly like the bootstrap-measurement CLI.
    code = main(["futures-measurement", "--json", *argv])
    assert code == 0
    return json.loads(capsys.readouterr().out)


def test_status_reports_every_closed_gate(capsys) -> None:
    payload = _run(capsys, "status")
    assert payload["real_measurement_authorized"] is False
    assert payload["futures_measurement_authorization_approved"] is True
    assert payload["canonical_account_scope_approved"] is True
    assert payload["final_identity_approved"] is True
    assert payload["bbo_capture_authorized"] is True
    assert payload["account_scope_status"] == "UNPROVEN"


def test_bbo_dry_run_starts_nothing(capsys) -> None:
    payload = _run(capsys, "bbo-dry-run")
    assert payload["capture_started"] is False
    assert payload["network_connected"] is False
    assert payload["blocker"] is None


def test_identity_requirements_show_the_materialized_gate_1_unit(capsys) -> None:
    payload = _run(capsys, "identity-requirements")
    assert payload["materialized"] is True
    assert payload["final_identity_approved"] is True
    assert payload["identity_artifact"] == (
        "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity.json"
    )
    assert len(payload["requirements"]) == 6


def test_account_scope_stays_unapproved_for_observed_facts(capsys, tmp_path: Path) -> None:
    facts = tmp_path / "facts.json"
    facts.write_text(
        json.dumps(
            {
                "environment": "MAINNET",
                "credential_fingerprint": "feb7613d5785bd62",
                "futures_permission": True,
                "can_trade": True,
                "position_mode": "HEDGE",
                "margin_mode": "CROSS",
                "leverage": 20,
                "wallet_usdt": "120.04482161",
                "available_margin_usdt": "120.04482161",
            }
        ),
        encoding="utf-8",
    )
    payload = _run(capsys, "account-scope", "--facts-file", str(facts))
    assert payload["ok"] is True
    assert payload["approved"] is False
    assert payload["evidence"]["status"] == "UNPROVEN"
