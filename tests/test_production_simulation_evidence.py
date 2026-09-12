"""Production E2E simulation — evidence chain + independent verifier.

Engineering evidence only: these tests must never create a real approval,
order, exchange call, or production-authority mutation.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EV_PATH = ROOT / "src/sigforge/application/production_simulation/evidence.py"
VERIFY_PATH = ROOT / "src/sigforge/application/production_simulation/verify.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _ev():
    return _load("sim_evidence_under_test", EV_PATH)


def _vf():
    return _load("sim_verify_under_test", VERIFY_PATH)


INPUT = {
    "symbol": "BTCUSDT",
    "side": "long",
    "notional_usdt": "50",
    "leverage": 1,
    "candidate_scope": "simulation",
}


def _good_run(tmp_path: Path, *, run_id: str = "sim-run-0001") -> Path:
    """Build a well-formed synthetic run (stand-in for a real chain run)."""
    ev = _ev()
    store = ev.SimulationRunStore(tmp_path)
    run = store.create(run_id=run_id, input_payload=INPUT)
    prev = ev.fingerprint(INPUT)
    for stage in ev.REQUIRED_STAGES:
        payload = {"stage": stage, "value": f"{stage}-ok"}
        out = ev.fingerprint(payload)
        run.append_stage(
            stage=stage,
            status="PASS",
            reason="ok",
            input_fingerprint=prev,
            output_fingerprint=out,
            payload=payload,
        )
        prev = out
    run.write_verdict("SIMULATION_PASS")
    return run.path


# --- evidence store ---------------------------------------------------------


def test_create_run_records_chain_identity(tmp_path) -> None:
    ev = _ev()
    run = ev.SimulationRunStore(tmp_path).create(run_id="sim-1", input_payload=INPUT)
    doc = json.loads((run.path / "run.json").read_text(encoding="utf-8"))
    assert doc["simulation_run_id"] == "sim-1"
    assert doc["scope"] == "simulation"
    assert doc["input_fingerprint"] == ev.fingerprint(INPUT)
    assert doc["git_head_sha"]
    assert isinstance(doc["dirty"], bool)
    assert (run.path / "stages.jsonl").exists()


def test_duplicate_run_id_is_refused(tmp_path) -> None:
    ev = _ev()
    store = ev.SimulationRunStore(tmp_path)
    store.create(run_id="sim-dup", input_payload=INPUT)
    with pytest.raises(FileExistsError):
        store.create(run_id="sim-dup", input_payload=INPUT)


def test_stage_append_is_append_only_and_single_shot(tmp_path) -> None:
    ev = _ev()
    run = ev.SimulationRunStore(tmp_path).create(run_id="sim-2", input_payload=INPUT)
    run.append_stage(
        stage="INPUT",
        status="PASS",
        reason="ok",
        input_fingerprint="a" * 64,
        output_fingerprint="b" * 64,
        payload={"stage": "INPUT"},
    )
    lines = (run.path / "stages.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    with pytest.raises(ValueError):
        run.append_stage(
            stage="INPUT",
            status="PASS",
            reason="again",
            input_fingerprint="a" * 64,
            output_fingerprint="b" * 64,
            payload={},
        )
    assert len((run.path / "stages.jsonl").read_text(encoding="utf-8").strip().splitlines()) == 1


def test_invalid_stage_and_status_are_refused(tmp_path) -> None:
    ev = _ev()
    run = ev.SimulationRunStore(tmp_path).create(run_id="sim-3", input_payload=INPUT)
    with pytest.raises(ValueError):
        run.append_stage(
            stage="NOT_A_STAGE",
            status="PASS",
            reason="x",
            input_fingerprint="a" * 64,
            output_fingerprint="b" * 64,
            payload={},
        )
    with pytest.raises(ValueError):
        run.append_stage(
            stage="INPUT",
            status="MAYBE",
            reason="x",
            input_fingerprint="a" * 64,
            output_fingerprint="b" * 64,
            payload={},
        )


def test_verdict_vocabulary_is_simulation_only(tmp_path) -> None:
    ev = _ev()
    run = ev.SimulationRunStore(tmp_path).create(run_id="sim-4", input_payload=INPUT)
    with pytest.raises(ValueError):
        run.write_verdict("CERTIFIED")
    with pytest.raises(ValueError):
        run.write_verdict("REAL_TRADING_ELIGIBLE")
    run.write_verdict("SIMULATION_FAIL")
    with pytest.raises(ValueError):
        run.write_verdict("SIMULATION_PASS")  # write-once


def test_fingerprints_are_deterministic_and_sensitive(tmp_path) -> None:
    ev = _ev()
    assert ev.fingerprint(INPUT) == ev.fingerprint(dict(reversed(list(INPUT.items()))))
    assert ev.fingerprint(INPUT) != ev.fingerprint({**INPUT, "notional_usdt": "51"})
    assert len(ev.fingerprint(INPUT)) == 64


def test_zero_side_effect_snapshot_reports_production_counts(tmp_path) -> None:
    ev = _ev()
    snap = ev.snapshot_production_state(tmp_path)
    assert set(snap) >= {"pending_approvals", "execution_fills", "oms_orders"}
    assert all(isinstance(v, int) for v in snap.values())


def test_real_trading_eligible_stays_false() -> None:
    from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
    )

    assert current_readiness_verdict().eligible is False


# --- independent verifier ---------------------------------------------------


def test_verifier_passes_a_well_formed_run(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "PASS", report["problems"]
    assert report["problems"] == []
    assert report["checks"]["stages"] == list(_ev().REQUIRED_STAGES)


def test_verifier_fails_closed_when_a_stage_snapshot_is_deleted(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    (run_dir / "stage_04_risk.json").unlink()
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any("RISK" in p for p in report["problems"])


def test_verifier_detects_modified_stage_payload(tmp_path) -> None:
    vf = _vf()
    ev = _ev()
    run_dir = _good_run(tmp_path)
    path = run_dir / "stage_03_policy.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["payload"]["value"] = "tampered"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any(
        "POLICY" in p and "fingerprint" in p for p in report["problems"]
    ), report["problems"]
    assert ev  # module loaded for symmetry with the store under test


def test_verifier_detects_stage_order_violation(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    lines = (run_dir / "stages.jsonl").read_text(encoding="utf-8").strip().splitlines()
    reordered = [lines[0], lines[2], lines[1], *lines[3:]]
    (run_dir / "stages.jsonl").write_text("\n".join(reordered) + "\n", encoding="utf-8")
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any("order" in p.lower() for p in report["problems"])


def test_verifier_detects_verdict_tampering(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    (run_dir / "verdict.json").write_text(
        json.dumps({"verdict": "PRODUCTION_READY"}), encoding="utf-8"
    )
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any("verdict" in p.lower() for p in report["problems"])


def test_verifier_detects_evidence_fingerprint_mismatch(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    doc = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    doc["evidence_fingerprint"] = "0" * 64
    (run_dir / "run.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any("evidence_fingerprint" in p for p in report["problems"])


def test_verifier_fails_closed_on_missing_run_json(tmp_path) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    (run_dir / "run.json").unlink()
    report = vf.verify_run(run_dir)
    assert report["verdict"] == "FAIL"
    assert any("run.json" in p for p in report["problems"])


def test_verifier_cli_refuses_to_overwrite_published_report(tmp_path, capsys) -> None:
    vf = _vf()
    run_dir = _good_run(tmp_path)
    out = tmp_path / "published_report.json"
    out.write_text("{}", encoding="utf-8")
    rc = vf.main(["--run", str(run_dir), "--out", str(out)])
    assert rc == 3
    assert "refus" in capsys.readouterr().out.lower()
    assert out.read_text(encoding="utf-8") == "{}"
