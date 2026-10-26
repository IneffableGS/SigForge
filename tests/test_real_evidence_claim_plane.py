"""VS-02C: real evidence -> existing claim plane -> real Qualification.

Static bars are SYNTHETIC test-only scaffolding for logic; the live proof
is data/foundation_runs/vs02b-h03 (1000 real klines). No orders, no synthetic
qualification/candidate/certification, no legacy imports.
"""

from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.claim_plane_adapter import (
    CLAIM_ADAPTER_VERSION,
    claim_to_qualification,
    read_universe_fingerprint,
    run_claim,
)
from sigforge.application.research_foundation_run import (
    FoundationRunConfig,
    run_foundation,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _synthetic_bars(n: int = 120) -> list[dict]:
    bars = []
    price = 30000.0
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _config(tmp_path: Path) -> FoundationRunConfig:
    return FoundationRunConfig(bars=120, ma_fast=5, ma_slow=10,
                               run_root=tmp_path / "run", producer_identity="vs02c-test-v1")


def _req(parent: Path) -> Path:
    """Test-only static requirement record (never production)."""
    import json as _json
    Path(parent).mkdir(parents=True, exist_ok=True)
    path = Path(parent) / 'req.jsonl'
    record = {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "vs02c-test",
        "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    path.write_text(_json.dumps(record, sort_keys=True) + chr(10), encoding='utf-8')
    return path


def _run(tmp_path: Path) -> dict:
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    bars = _synthetic_bars()
    return asyncio.run(run_foundation(_config(tmp_path), bars=bars,
                                     source=StaticOHLCVSource(bars=bars),
                                     requirements_path=_req(tmp_path)))


UNIVERSE_CONTRACT = Path("data") / "universe" / "binance_spot_v1.json"


def _require_universe() -> None:
    # The claim plane binds to the real universe contract, which is a local,
    # git-ignored runtime artifact the adapter never mints. Skip (do not fake
    # it) where it is absent, e.g. a fresh CI checkout.
    if not UNIVERSE_CONTRACT.is_file():
        pytest.skip(f"requires local universe contract {UNIVERSE_CONTRACT} (git-ignored runtime data)")


def _claim_inputs(out: dict, tmp_path: Path):
    _require_universe()
    root = tmp_path / "run"
    manifest = json.loads((root / "run_manifest.json").read_text())
    record = json.loads((root / "evidence" / "alpha_evidence.json").read_text())["record"]
    return root, manifest, record, out["bars"]


# T1 — real Evidence -> Claim measurement (run-scoped ledger rows)

def test_t1_evidence_to_claim_measurement(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    measurement = json.loads((root / "claim" / "measurement.json").read_text())
    assert measurement["rows"] == 1
    ledger = EvaluationLedger(root / "claim" / "evaluation.db")
    rows = ledger.by_kind("alpha_validation")
    assert len(rows) == 1
    assert rows[0]["payload"]["hypothesis_id"] == "H03"
    assert rows[0]["payload"]["measurement_source"] == "measured"
    assert claimed["verdict"].status in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED")


# T2 — submission persistence with run binding

def test_t2_submission_persisted_with_binding(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    submission = json.loads((root / "claim" / "submission.json").read_text())
    assert submission["research_run_id"] == manifest["research_run_id"]
    assert submission["dataset_ref"] == manifest["dataset_ref"]
    assert submission["hypothesis_id"] == "H03"
    assert submission["claim_type"] == "all"
    assert submission["universe_version"] == "binance_spot_v1"


def test_t2b_submission_binds_explicit_universe_version(tmp_path, monkeypatch) -> None:
    # OI-17: v1 stays the H03 default; another contract is bound only when named.
    out = _run(tmp_path)
    root = tmp_path / "run"
    manifest = json.loads((root / "run_manifest.json").read_text())
    record = json.loads((root / "evidence" / "alpha_evidence.json").read_text())["record"]
    contract_dir = tmp_path / "cwd" / "data" / "universe"
    contract_dir.mkdir(parents=True)
    (contract_dir / "binance_spot_v2.json").write_text(
        json.dumps({"universe_version": "binance_spot_v2", "fingerprint": "fp-v2",
                    "symbols": ["BTC/USDT"]}), encoding="utf-8")
    monkeypatch.chdir(tmp_path / "cwd")
    assert read_universe_fingerprint(universe_version="binance_spot_v2") == "fp-v2"
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=out["bars"], falsifiable_ic_range=(-0.015, 0.015),
              universe_version="binance_spot_v2")
    submission = json.loads((root / "claim" / "submission.json").read_text())
    assert submission["universe_version"] == "binance_spot_v2"
    assert submission["fingerprint"] == "fp-v2"


# T3 — evaluate_claim real execution (Path B: honest INSUFFICIENT)

def test_t3_real_verdict_insufficient(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    verdict = claimed["verdict"]
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason in ("panel_unavailable", "real_provenance_missing")
    persisted = json.loads((root / "claim" / "verdict.json").read_text())
    assert persisted["status"] == "INSUFFICIENT"
    assert persisted["hypothesis_id"] == "H03"


# T4/T5 — verdict -> Qualification (INSUFFICIENT, artifacts PASS)

def test_t4_verdict_to_qualification(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    qualification = claim_to_qualification(
        run_root=root, manifest=manifest, verdict=claimed["verdict"],
        evidence_identity_fp=out["evidence"]["identity"].evidence_identity_fingerprint,
        lock_sha=out["run"]["lock_sha"], producer_identity="vs02c-test-v1")
    assert qualification.qualification_status == "INSUFFICIENT"
    # VS-02M wiring policy (DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01):
    # `oos` is owned by the claim verdict (INSUFFICIENT) and the remaining
    # criteria require a declared verdict + positive verification record that
    # this run does not produce -> all honestly NOT_RUN, nothing resolved.
    assert all(v == "NOT_RUN" for v in qualification.criterion_results.values())
    assert qualification.criterion_artifacts == {}
    assert (root / "claim" / "qualification.json").is_file()


# T6 — insufficient -> no Candidate

def test_t6_no_candidate_without_qualified(tmp_path) -> None:
    _run(tmp_path)
    assert not (tmp_path / "run" / "candidate.json").exists()
    assert not (tmp_path / "run" / "claim" / "candidate.json").exists()


# T7 — wrong run/hypothesis rejected (no measured rows)

def test_t7_wrong_hypothesis_no_rows(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    bad_manifest = dict(manifest, hypothesis={"id": "HXX", "name": "nope"})
    claimed = run_claim(run_root=root, manifest=bad_manifest, evidence_record=record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    assert claimed["verdict"].status == "INSUFFICIENT"
    assert claimed["verdict"].status != "CLAIMED"


# T8 — wrong evidence (trace mismatch) rejected

def test_t8_trace_mismatch_rejected(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    bad_record = dict(record, _evidence_trace_id="0" * 64)
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=bad_record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    assert claimed["verdict"].status == "INSUFFICIENT"


# T9 — universe fingerprint mismatch rejected (not bypassed)

def test_t9_universe_mismatch_rejected(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission, load_claim_evidence
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    ledger = EvaluationLedger(root / "claim" / "evaluation.db")
    submission = ClaimSubmission(hypothesis_id="H03", claim_type="all",
                                 data_cutoff="2026-01-01", window_end="2026-02-01",
                                 universe_version="binance_spot_v1",
                                 fingerprint="deadbeef", panel_db=str(root / "claim" / "panel.db"))
    result = load_claim_evidence(submission, ledger)
    assert result.reason == "universe_fingerprint_mismatch"


# T10 — tampered identity (wrong dataset binding) visible in submission

def test_t10_submission_binds_dataset(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    submission = json.loads((root / "claim" / "submission.json").read_text())
    assert submission["dataset_ref"] == out["run"]["dataset_identity"].dataset_ref


# T11 — missing panel fails closed (not CLAIMED)

def test_t11_missing_panel_fails_closed(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission, load_claim_evidence
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    ledger = EvaluationLedger(root / "claim" / "evaluation.db")
    submission = ClaimSubmission(hypothesis_id="H03", claim_type="all",
                                 data_cutoff="2026-01-01", window_end="2026-02-01",
                                 universe_version="binance_spot_v1",
                                 fingerprint=read_universe_fingerprint(),
                                 panel_db=str(root / "claim" / "no-such-panel.db"))
    result = load_claim_evidence(submission, ledger)
    assert result.reason == "panel_unavailable"


# T12 — legacy claim contamination rejected (no legacy plane rows accepted blindly)

def test_t12_no_legacy_rows_in_run_ledger(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    ledger = EvaluationLedger(root / "claim" / "evaluation.db")
    for row in ledger.by_kind("alpha_validation"):
        assert row["payload"]["research_run_id"] == manifest["research_run_id"]
        assert row["payload"]["dataset_ref"] == manifest["dataset_ref"]


# T13 — deterministic replay (same bars -> same verdict)

def test_t13_deterministic_replay(tmp_path) -> None:
    _require_universe()
    bars = _synthetic_bars()
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    first = asyncio.run(run_foundation(_config(tmp_path / "a"), bars=bars,
                                      source=StaticOHLCVSource(bars=bars),
                                      requirements_path=_req(tmp_path / "a")))
    second = asyncio.run(run_foundation(_config(tmp_path / "b"), bars=bars,
                                       source=StaticOHLCVSource(bars=bars),
                                       requirements_path=_req(tmp_path / "b")))

    def _verdict(out, tag):
        root = tmp_path / tag / "run"
        manifest = json.loads((root / "run_manifest.json").read_text())
        record = json.loads((root / "evidence" / "alpha_evidence.json").read_text())["record"]
        return run_claim(run_root=root, manifest=manifest, evidence_record=record,
                         bars=bars, falsifiable_ic_range=(-0.015, 0.015))["verdict"]

    first_v, second_v = _verdict(first, "a"), _verdict(second, "b")
    assert (first_v.status, first_v.reason) == (second_v.status, second_v.reason)


# T14 — provenance complete (run -> claim -> qualification files)

def test_t14_provenance_complete(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    for rel in ("claim/measurement.json", "claim/submission.json", "claim/verdict.json",
                "claim/panel.db", "claim/evaluation.db"):
        assert (root / rel).is_file(), rel


# T15 — no synthetic submission (ledger holds exactly our row)

def test_t15_no_synthetic_submission(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record, bars = _claim_inputs(out, tmp_path)
    run_claim(run_root=root, manifest=manifest, evidence_record=record,
              bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    ledger = EvaluationLedger(root / "claim" / "evaluation.db")
    assert ledger.count("alpha_validation") == 1
    assert CLAIM_ADAPTER_VERSION == "vs02c-claim-adapter-v1"


# T16 — canonical module legacy import isolation

def test_t16_no_legacy_imports() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    tree = ast.parse((root / "application" / "claim_plane_adapter.py").read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    forbidden = ("analyze", "trade_service", "workflow", "shadow", "paper",
                 "legacy_adapter", "intent_adapter", "freqtrade", "serve")
    assert [m for m in modules if any(t in m for t in forbidden)] == []
