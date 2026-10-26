"""VS-02C focused tests (T1-T29): real H03 EVENT evidence -> claim -> qualification.

Reads the REAL artifacts of run b50a4cbc… in
``data/foundation_runs/vs02c-h03-foundation`` (read-only) and re-derives the
canonical EVENT measurement to prove reproducibility and that no STATE fallback,
legacy path or fabricated runtime artifact is involved.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.h03_event_claim import (
    build_event_directional_measurement,
    locked_h03_parameters,
    measure_event_signed_returns,
)
from sigforge.application.h03_measurement_pipeline import load_canonical_run
from sigforge.application.research_run_store import (
    CANONICAL_BOUND,
    classify_run_canonical_class,
)
from sigforge.layer7_evolution.alpha.claim_evidence import (
    DIRECTIONAL_CLAIM_TYPE,
    ClaimSubmission,
    load_directional_claim_evidence,
)
from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
from sigforge.layer7_evolution.ledger import EvaluationLedger
from tests.conftest import requires_local_data

ROOT = Path("data/foundation_runs/vs02c-h03-foundation")
OLD_ROOT = Path("data/foundation_runs/vs02b-h03")
REQ = Path("config/research/requirements-h03-v2.jsonl")
REQ_ID = "req-h03-direct-v2"
RUN_ID = "b50a4cbc2e64553d91d5ab7235eb1285b9c2726d0f6b5413cfea77df1a89f5f5"
OLD_RUN_ID = "50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736"
V2_FP = "c3dbf40df93eaa06f3c994071710eabac72a7915e90481c51107df72df0c25e2"


def _need() -> None:
    if not (ROOT / "directional_claim").is_dir():
        pytest.skip("VS-02C claim artifacts not present")


def _measurement(tag: str) -> dict:
    return json.loads(
        (ROOT / "directional_claim" / tag / "measurement.json").read_text(
            encoding="utf-8"
        )
    )


def _verdict(tag: str) -> dict:
    return json.loads(
        (ROOT / "directional_claim" / tag / "verdict.json").read_text(encoding="utf-8")
    )


def _qualification(tag: str) -> dict:
    return json.loads(
        (ROOT / "directional_claim" / tag / "qualification.json").read_text(
            encoding="utf-8"
        )
    )


# --- T1 / T2 / T3 / T4 : real run + EVENT-only + horizon 9 --------------------


@requires_local_data("data/foundation_runs/vs02c-h03-foundation", "data/foundation_runs/vs02b-h03")
def test_t1_real_h03_run_loads_and_is_canonical_bound() -> None:
    bundle = load_canonical_run(ROOT, requirements_path=REQ, requirement_id=REQ_ID)
    run = bundle["run"]
    assert run.research_run_id == RUN_ID
    assert classify_run_canonical_class(run) == CANONICAL_BOUND


@requires_local_data("data/foundation_runs/vs02c-h03-foundation", "data/foundation_runs/vs02b-h03")
def test_t2_t3_t4_event_measurement_only_with_locked_horizon() -> None:
    params = locked_h03_parameters(ROOT)
    assert params["observation_semantics"] == "EVENT"
    assert params["horizon_bars"] == 9
    assert params["contract_fingerprint"] == V2_FP
    measured = measure_event_signed_returns(
        ROOT, requirements_path=REQ, requirement_id=REQ_ID
    )
    assert measured["parameters"]["horizon_bars"] == 9
    # T3: EVENT population, not the per-bar STATE population (which would be ~950)
    assert len(measured["long_returns_bps"]) == 14
    assert len(measured["short_returns_bps"]) == 14
    source = Path(
        __import__("sigforge.application.h03_event_claim", fromlist=["x"]).__file__
    ).read_text(encoding="utf-8")
    assert "measure_oos(" not in source
    assert "measure_event_direction_oos" in source
    assert "horizon_bars=6" not in source


# --- T5 - T8 : sample size, gross edge, single cost ---------------------------


def test_t5_t6_t7_t8_sample_size_gross_and_cost_once() -> None:
    _need()
    long_m, short_m = _measurement("long"), _measurement("short")
    assert long_m["sample_n"] == 14 and short_m["sample_n"] == 14
    assert long_m["gross_edge_bps"] == pytest.approx(105.741182, abs=1e-5)
    assert short_m["gross_edge_bps"] == pytest.approx(9.749105, abs=1e-5)
    for payload in (long_m, short_m):
        assert payload["cost_applied_count"] == 1
        assert payload["cost_bps"] == 17
        assert payload["edge_bps"] == pytest.approx(
            payload["gross_edge_bps"] - 17.0, abs=1e-6
        )
        assert abs(payload["gross_edge_bps"] - 88.741182) > 1e-3


# --- T9 / T10 : direction-level identity + research evidence provenance -------


def test_t9_t10_direction_level_evidence_identity_and_research_ref() -> None:
    _need()
    long_m, short_m = _measurement("long"), _measurement("short")
    assert long_m["evidence_id"] != short_m["evidence_id"]
    submission = json.loads(
        (ROOT / "directional_claim" / "long" / "submission.json").read_text(
            encoding="utf-8"
        )
    )
    assert submission["hypothesis_id"] == "H03"


# --- T11 - T14 : exact bindings ----------------------------------------------


def test_t11_to_t14_exact_bindings() -> None:
    _need()
    bundle = load_canonical_run(ROOT, requirements_path=REQ, requirement_id=REQ_ID)
    sequence = bundle["run"].sequence_ref.sequence_id
    for tag in ("long", "short"):
        payload = _measurement(tag)
        assert payload["run_id"] == RUN_ID
        assert payload["hypothesis_id"] == "H03"
        assert payload["claim_type"] == DIRECTIONAL_CLAIM_TYPE
        assert payload["sequence"] == sequence
        assert payload["direction"] == (1 if tag == "long" else -1)
        assert len(str(payload["evidence_id"])) == 64


# --- T15 / T16 : submission + ledger persistence ------------------------------


def test_t15_t16_submission_and_ledger_entry_persisted() -> None:
    _need()
    ledger = EvaluationLedger(ROOT / "directional_claim" / "evaluation.db")
    rows = ledger.by_kind("directional_claim_measurement")
    assert rows
    bound = {
        (
            row["payload"]["run_id"],
            row["payload"]["direction"],
            row["payload"]["evidence_id"],
            row["payload"]["sequence"],
        )
        for row in rows
    }
    for tag in ("long", "short"):
        payload = _measurement(tag)
        assert (
            RUN_ID,
            payload["direction"],
            payload["evidence_id"],
            payload["sequence"],
        ) in bound
        assert (ROOT / "directional_claim" / tag / "submission.json").is_file()


# --- T17 - T19 : real verdicts -------------------------------------------------


def test_t17_t18_t19_real_verdicts_reproducible() -> None:
    _need()
    ledger = EvaluationLedger(ROOT / "directional_claim" / "evaluation.db")
    for tag, direction in (("long", 1), ("short", -1)):
        stored = _verdict(tag)
        payload = _measurement(tag)
        submission = ClaimSubmission(
            hypothesis_id="H03",
            claim_type=DIRECTIONAL_CLAIM_TYPE,
            data_cutoff=str(payload["last_observation_ts"]),
            window_end=str(payload["last_observation_ts"]),
            universe_version="",
            fingerprint="",
            panel_db="",
            direction=direction,
            run_id=str(payload["run_id"]),
            evidence_id=str(payload["evidence_id"]),
            sequence=str(payload["sequence"]),
        )
        verdict = evaluate_claim(submission, ledger, expected_direction=tag)
        assert verdict.status == stored["status"]
    assert _verdict("long")["status"] == "CLAIMED"
    assert _verdict("short")["status"] == "NOT_CLAIMED"
    assert _measurement("long")["ci_low_bps"] > 0
    assert _measurement("short")["ci_low_bps"] < 0


# --- T20 : Claim -> Qualification ---------------------------------------------


def test_t20_real_qualification_from_real_verdict() -> None:
    _need()
    for tag in ("long", "short"):
        result = _qualification(tag)
        payload = _measurement(tag)
        assert result["claim_status"] == _verdict(tag)["status"]
        assert result["criterion_results"]["oos"] == "PASS"
        assert result["qualification_status"] in (
            "QUALIFIED",
            "NOT_QUALIFIED",
            "INSUFFICIENT",
        )
        assert result["research_unit_ref"] == "H03-direct-no-unit"
        assert result["research_unit_lock_sha256"]
        assert result["evidence_refs"]["run_id"] == RUN_ID
        assert result["evidence_refs"]["evidence_id"] == payload["evidence_id"]
        assert result["evaluation_contract_ref"] == V2_FP
        assert result["criterion_results"]["robustness"] == "NOT_RUN"
        assert result["qualification_status"] != "QUALIFIED"
        assert (
            ROOT / "qualification_store" / tag / "qualification_result.json"
        ).is_file()


# --- T21 / T22 : invalid binding + tampered measurement ------------------------


def test_t21_wrong_binding_is_rejected() -> None:
    _need()
    ledger = EvaluationLedger(ROOT / "directional_claim" / "evaluation.db")
    payload = _measurement("long")
    wrong = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff=str(payload["last_observation_ts"]),
        window_end=str(payload["last_observation_ts"]),
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=1,
        run_id="f" * 64,
        evidence_id=str(payload["evidence_id"]),
        sequence=str(payload["sequence"]),
    )
    loaded = load_directional_claim_evidence(wrong, ledger)
    assert not hasattr(loaded, "signed_returns_bps")
    assert evaluate_claim(wrong, ledger, expected_direction="long").status == (
        "INSUFFICIENT"
    )


def test_t22_tampered_measurement_is_rejected(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "tampered.db")
    returns = [10.0, -20.0, 30.0, -5.0]
    run = type(
        "R",
        (),
        {
            "research_run_id": RUN_ID,
            "run_fingerprint": "0" * 64,
            "sequence_ref": type(
                "S",
                (),
                {"sequence_id": "1" * 64, "sequence_fingerprint": "1" * 64},
            )(),
            "research_unit_ref": "H03-direct-no-unit",
            "lock_sha256": "2" * 64,
            "dataset_identity": type(
                "D", (), {"dataset_identity_fingerprint": "3" * 64}
            )(),
            "hypothesis_identity": type(
                "H", (), {"mapping_fingerprint": "4" * 64}
            )(),
            "economic_unit_version": "hg09-economic-unit-v1",
        },
    )()
    points = [
        type("P", (), {"ts": "2026-09-01T00:00:00+00:00"})(),
        type("P", (), {"ts": "2026-09-02T00:00:00+00:00"})(),
    ]
    built = build_event_directional_measurement(
        run=run,
        direction=1,
        signed_returns_bps=returns,
        points=points,
        dataset_ref="d",
        parameters={
            "horizon_bars": 9,
            "observation_semantics": "EVENT",
            "overlap_policy": "ALLOW",
            "contract_fingerprint": V2_FP,
        },
        ledger=ledger,
        symbol="BTC/USDT",
    )
    payload = built["measurement"]
    assert "research_inference_ref" not in payload
    tampered = dict(payload)
    tampered["edge_bps"] = float(payload["edge_bps"]) + 1000.0
    ledger.append(
        trace_id=str(payload["evidence_trace_id"]),
        symbol="BTC/USDT",
        kind="directional_claim_measurement",
        payload=tampered,
    )
    submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff="2026-09-02T00:00:00+00:00",
        window_end="2026-09-02T00:00:00+00:00",
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=1,
        run_id=RUN_ID,
        evidence_id=str(payload["evidence_id"]),
        sequence=str(payload["sequence"]),
    )
    verdict = evaluate_claim(submission, ledger, expected_direction="long")
    assert verdict.status == "INSUFFICIENT"


# --- T23 - T27 : legacy isolation ---------------------------------------------


def test_t23_t24_old_state_artifacts_and_old_run_are_not_used() -> None:
    _need()
    ledger = EvaluationLedger(ROOT / "directional_claim" / "evaluation.db")
    assert all(
        row["payload"]["run_id"] != OLD_RUN_ID
        for row in ledger.by_kind("directional_claim_measurement")
    )
    old_payload = json.loads(
        (OLD_ROOT / "directional_claim" / "long" / "submission.json").read_text(
            encoding="utf-8"
        )
    )
    submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff=str(old_payload["data_cutoff"]),
        window_end=str(old_payload["window_end"]),
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=1,
        run_id=OLD_RUN_ID,
        evidence_id=str(old_payload["evidence_id"]),
        sequence=str(old_payload["sequence"]),
    )
    assert evaluate_claim(submission, ledger, expected_direction="long").status == (
        "INSUFFICIENT"
    )


def test_t25_t26_t27_no_legacy_path_or_runtime_artifacts() -> None:
    _need()
    assert not (ROOT / "run_manifest.json").exists()
    assert not (ROOT / "evaluation_contract.json").exists()
    for tag in ("long", "short"):
        result = _qualification(tag)
        assert result["producer_identity"] == "vs02c-h03-event-claim-v1"
        assert result["producer_identity"] != "vs02b-foundation-run-v1"
    source = Path(
        __import__("sigforge.application.h03_event_claim", fromlist=["x"]).__file__
    ).read_text(encoding="utf-8")
    assert "research_evidence_qualification" not in source
    assert "run_manifest.json" not in source
    assert "evaluation_contract.json" not in source


# --- T28 / T29 : deterministic replay + provenance chain -----------------------


def test_t28_deterministic_replay_of_the_event_measurement() -> None:
    _need()
    measured = measure_event_signed_returns(
        ROOT, requirements_path=REQ, requirement_id=REQ_ID
    )
    for tag, key in (("long", "long_returns_bps"), ("short", "short_returns_bps")):
        payload = _measurement(tag)
        assert measured[key] == pytest.approx(payload["signed_returns_bps"])
        assert payload["sample_n"] == len(measured[key])
        assert float(payload["gross_edge_bps"]) == pytest.approx(
            sum(measured[key]) / len(measured[key]), abs=1e-9
        )


def test_t29_provenance_chain_is_complete() -> None:
    _need()
    bundle = load_canonical_run(ROOT, requirements_path=REQ, requirement_id=REQ_ID)
    run = bundle["run"]
    for tag in ("long", "short"):
        payload = _measurement(tag)
        submission = ClaimSubmission(
            hypothesis_id="H03",
            claim_type=DIRECTIONAL_CLAIM_TYPE,
            data_cutoff=str(payload["last_observation_ts"]),
            window_end=str(payload["last_observation_ts"]),
            universe_version="",
            fingerprint="",
            panel_db="",
            direction=int(payload["direction"]),
            run_id=str(payload["run_id"]),
            evidence_id=str(payload["evidence_id"]),
            sequence=str(payload["sequence"]),
        )
        assert submission.run_id == run.research_run_id
        assert submission.sequence == run.sequence_ref.sequence_id
        assert payload["evaluation_contract_ref"] == V2_FP
        assert _qualification(tag)["claim_verdict_fingerprint"]


@requires_local_data("data/foundation_runs/vs02c-h03-foundation")
def test_negative_semantics_guard_raises_on_non_event_contract(
    tmp_path: Path,
) -> None:
    root = tmp_path / "run"
    (root / "statistical_contract").mkdir(parents=True)
    contract = json.loads(
        (ROOT / "statistical_contract" / "statistical_contract_v2.json").read_text(
            encoding="utf-8"
        )
    )
    contract["observation_semantics"] = "STATE"
    (root / "statistical_contract" / "statistical_contract_v2.json").write_text(
        json.dumps(contract), encoding="utf-8"
    )
    with pytest.raises(Exception):
        locked_h03_parameters(root)

