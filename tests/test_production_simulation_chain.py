"""Production E2E simulation chain — scenarios, isolation, replay."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from sigforge.application.production_simulation import chain as chain_mod
from sigforge.application.production_simulation.verify import verify_run


def _chain(tmp_path: Path) -> chain_mod.SimulationChain:
    return chain_mod.SimulationChain(
        store_root=tmp_path / "runs",
        production_data_dir=tmp_path / "production",
    )


# --- Scenario 1: valid full chain ------------------------------------------


def test_valid_full_chain_reaches_simulation_pass(tmp_path) -> None:
    run, summary = _chain(tmp_path).run(scenario="valid")
    assert summary["verdict"] == "SIMULATION_PASS", summary
    assert summary["stages"] == {
        stage: "PASS" for stage in chain_mod.REQUIRED_STAGES
    }
    assert verify_run(run.path)["verdict"] == "PASS"


def test_valid_chain_keeps_production_state_unchanged(tmp_path) -> None:
    _, summary = _chain(tmp_path).run(scenario="valid")
    assert summary["production_state_unchanged"] is True
    assert summary["production_before"] == summary["production_after"]


def test_simulation_state_stays_inside_the_run_directory(tmp_path) -> None:
    run, _ = _chain(tmp_path).run(scenario="valid")
    assert (run.path / "sigforge.db").is_file()
    assert (run.path / "run.json").is_file()
    doc = json.loads((run.path / "run.json").read_text(encoding="utf-8"))
    assert doc["scope"] == "simulation"
    input_stage = json.loads(
        (run.path / "stage_01_input.json").read_text(encoding="utf-8")
    )
    assert input_stage["payload"]["authority_scope"] == "simulation"


def test_no_network_is_reachable_during_a_run(tmp_path, monkeypatch) -> None:
    """Any real socket connect during the chain fails the test loudly."""

    def _blocked(self, *args, **kwargs):  # pragma: no cover - guard
        raise AssertionError(f"network attempt blocked: {self!r} {args} {kwargs}")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)
    run, summary = _chain(tmp_path).run(scenario="valid")
    assert summary["verdict"] == "SIMULATION_PASS"
    assert verify_run(run.path)["verdict"] == "PASS"


# --- Scenario 2/3/4 ---------------------------------------------------------


def test_policy_deny_stops_before_execution(tmp_path) -> None:
    run, summary = _chain(tmp_path).run(scenario="policy_deny")
    assert summary["verdict"] == "SIMULATION_FAIL"
    assert summary["stages"]["OMS"] == "DENY"
    assert summary["stages"]["EXECUTION"] == "SKIPPED"
    assert summary["stages"]["LEDGER"] == "SKIPPED"
    assert verify_run(run.path)["verdict"] == "PASS"  # evidence is consistent
    assert json.loads((run.path / "verdict.json").read_text(encoding="utf-8"))[
        "verdict"
    ] == "SIMULATION_FAIL"


def test_risk_deny_stops_before_order_command(tmp_path) -> None:
    run, summary = _chain(tmp_path).run(scenario="risk_deny")
    assert summary["verdict"] == "SIMULATION_FAIL"
    assert summary["stages"]["RISK"] == "DENY"
    assert summary["stages"]["ORDER_COMMAND"] == "SKIPPED"
    assert summary["stages"]["EXECUTION"] == "SKIPPED"
    assert verify_run(run.path)["verdict"] == "PASS"


def test_reconciliation_failure_fails_the_verdict(tmp_path) -> None:
    run, summary = _chain(tmp_path).run(scenario="reconciliation_fail")
    assert summary["verdict"] == "SIMULATION_FAIL"
    assert summary["stages"]["EXECUTION"] == "PASS"
    assert summary["stages"]["RECONCILIATION"] == "FAIL"
    assert summary["stages"]["TCA"] == "SKIPPED"
    assert verify_run(run.path)["verdict"] == "PASS"


# --- Deterministic replay ---------------------------------------------------


def test_deterministic_replay_matches_fingerprints(tmp_path) -> None:
    chain = _chain(tmp_path)
    run_a, _ = chain.run(scenario="valid", run_id="sim-a")
    run_b, _ = chain.run(scenario="valid", run_id="sim-b")
    doc_a = json.loads((run_a.path / "run.json").read_text(encoding="utf-8"))
    doc_b = json.loads((run_b.path / "run.json").read_text(encoding="utf-8"))
    assert doc_a["input_fingerprint"] == doc_b["input_fingerprint"]
    assert doc_a["chain_fingerprint"] == doc_b["chain_fingerprint"]
    assert doc_a["evidence_fingerprint"] == doc_b["evidence_fingerprint"]
    stages_a = [
        {k: v for k, v in row.items() if k not in ("at",)}
        for row in run_a.stages()
    ]
    stages_b = [
        {k: v for k, v in row.items() if k not in ("at",)}
        for row in run_b.stages()
    ]
    assert stages_a == stages_b
    assert run_a.verdict() == run_b.verdict() == "SIMULATION_PASS"


# --- Safety -----------------------------------------------------------------


def test_real_trading_eligible_remains_false_after_runs(tmp_path) -> None:
    from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
    )

    _chain(tmp_path).run(scenario="valid")
    assert current_readiness_verdict().eligible is False


def test_verifier_does_not_rerun_the_chain(tmp_path, monkeypatch) -> None:
    run, _ = _chain(tmp_path).run(scenario="valid")

    def _forbidden(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("verifier must not execute the chain")

    monkeypatch.setattr(chain_mod, "build_advisory_paper_pipeline", _forbidden)
    assert verify_run(run.path)["verdict"] == "PASS"


def test_frozen_zone_untouched_by_simulation(tmp_path) -> None:
    import subprocess

    root = Path(__file__).resolve().parents[1]
    out = subprocess.run(
        ["git", "diff", "--name-only", "--", "src/sigforge/layer5_execution"],
        cwd=str(root), capture_output=True, text=True, check=False,
    )
    assert out.stdout.strip() == ""
