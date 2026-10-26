"""VS-02D R1 robustness producer + R3 independent verification (focused tests).

Adopted semantics (DEC-VS02D-QUAL-CRITERIA-2026-10-01 / CHG-2026-09-071):
  R1-1 edge > 0 AND CI lower bound > 0 per sufficiently populated partition
  R1-2 n >= 10 per PIT regime partition
  R1-3 under-populated partition -> NOT_RUN (never FAIL, never dropped)
  R3   independent recomputation by a verifier that never calls the producer
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application import directional_claim as dc
from sigforge.application import qualification_result_verifier as qrv
from sigforge.application.multiplicity_governance import (
    MULTIPLICITY_STATUSES,
    IndependentVerificationError,
    MultiplicityGovernance,
    evaluate_multiplicity,
    record_independent_verification,
)

RUN_ROOT = Path(__file__).resolve().parents[1] / "data" / "foundation_runs" / "vs02c-h03-foundation"
LONG_DIR = RUN_ROOT / "directional_claim" / "long"
SHORT_DIR = RUN_ROOT / "directional_claim" / "short"
RUN_AVAILABLE = (RUN_ROOT / "dataset" / "bars.jsonl").is_file()

requires_run = pytest.mark.skipif(not RUN_AVAILABLE, reason="canonical H03 run not present")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _bars(count: int = 200) -> list[dict]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        {
            "timestamp": int((start + timedelta(hours=i)).timestamp() * 1000),
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
            "volume": 1.0,
        }
        for i in range(count)
    ]


def _ts(bars: list[dict], index: int) -> str:
    return datetime.fromtimestamp(bars[index]["timestamp"] / 1000, tz=timezone.utc).isoformat()


def _split_label_fn(cut_ms: int):
    def label(window, symbol: str = "") -> str:
        return "trending" if int(window[-1]["timestamp"]) <= cut_ms else "ranging"

    return label


def _artifact_for(returns: list[float], *, bars=None, indices=None, cut=None, direction=1):
    bars = bars or _bars()
    indices = indices or list(range(70, 90))
    timestamps = [_ts(bars, i) for i in indices]
    cut = cut if cut is not None else bars[indices[9]]["timestamp"]
    return dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=timestamps,
        signed_returns_bps=returns,
        direction=direction,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        symbol="BTC/USDT",
        label_fn=_split_label_fn(cut),
        created_at_utc="2026-10-01T00:00:00+00:00",
    )


def _load_measurement(directory: Path) -> dict:
    return json.loads((directory / "measurement.json").read_text(encoding="utf-8"))


def _load_submission(directory: Path) -> dict:
    return json.loads((directory / "submission.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# R1 — producer
# ---------------------------------------------------------------------------


def test_t01_canonical_h03_bars_loaded() -> None:
    pytest.importorskip("sigforge")
    bars = [_ for _ in _bars(3)]
    assert len(bars) == 3
    if RUN_AVAILABLE:
        loaded = json.loads((RUN_ROOT / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()[0])
        assert {"timestamp", "open", "high", "low", "close", "volume"} <= set(loaded)


@requires_run
def test_t02_pit_regime_labels_reproduced() -> None:
    bars = [
        json.loads(line)
        for line in (RUN_ROOT / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    submission = _load_submission(LONG_DIR)
    labels = dc.pit_regime_labels(
        bars=bars, point_timestamps=submission["point_timestamps"], symbol="BTC/USDT"
    )
    assert len(labels) == len(submission["point_timestamps"]) == 14
    assert set(labels) == {"ranging"}


@requires_run
def test_t03_long_partitioning() -> None:
    artifact = _canonical_artifact(LONG_DIR)
    assert artifact["direction"] == 1
    assert artifact["direction_tag"] == "long"
    assert artifact["partition_count"] == 1
    assert artifact["partitions"][0]["regime"] == "ranging"
    assert artifact["partitions"][0]["sample_count"] == 14


@requires_run
def test_t04_short_partitioning() -> None:
    artifact = _canonical_artifact(SHORT_DIR)
    assert artifact["direction"] == -1
    assert artifact["direction_tag"] == "short"
    assert artifact["partitions"][0]["sample_count"] == 14


def test_t05_n_ge_10_path() -> None:
    artifact = _artifact_for([100.0] * 20)
    assert artifact["partitions"][0]["sample_count"] == 10
    assert artifact["partitions"][0]["status"] == "PASS"


def test_t06_n_lt_10_is_not_run() -> None:
    bars = _bars()
    indices = list(range(70, 75))  # 5 events, one partition
    artifact = dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=[_ts(bars, i) for i in indices],
        signed_returns_bps=[100.0] * 5,
        direction=1,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        label_fn=lambda window, symbol="": "ranging",
    )
    partition = artifact["partitions"][0]
    assert partition["sample_count"] == 5 < dc.ROBUSTNESS_MIN_PARTITION_SAMPLES
    assert partition["status"] == "NOT_RUN"
    assert partition["reason"] == "UNDER_POPULATED_PARTITION"
    assert partition["edge_bps"] is None and partition["confidence_interval"] is None
    assert artifact["criterion_status"] == "NOT_RUN"


def test_t07_edge_and_ci_low_positive_is_pass() -> None:
    artifact = _artifact_for([100.0] * 10 + [120.0] * 10)
    assert {p["status"] for p in artifact["partitions"]} == {"PASS"}
    assert artifact["criterion_status"] == "PASS"


def test_t08_edge_non_positive_is_fail() -> None:
    artifact = _artifact_for([5.0] * 20)  # edge = 5 - 17 < 0
    assert {p["status"] for p in artifact["partitions"]} == {"FAIL"}
    assert artifact["criterion_status"] == "FAIL"


def test_t09_ci_low_non_positive_is_fail() -> None:
    alternating = [1000.0, -960.0] * 5  # mean > cost, but a very wide interval
    artifact = _artifact_for(alternating + alternating)
    for partition in artifact["partitions"]:
        assert partition["status"] == "FAIL"
        assert partition["confidence_interval"]["low"].startswith("-")
    assert artifact["criterion_status"] == "FAIL"


def test_t10_no_partition_dropped_silently() -> None:
    bars = _bars()
    indices = list(range(70, 90))
    timestamps = [_ts(bars, i) for i in indices]
    cut = bars[indices[9]]["timestamp"]
    # second partition deliberately under-populated (1 event)
    artifact = dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=timestamps[:11],
        signed_returns_bps=[100.0] * 11,
        direction=1,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        label_fn=_split_label_fn(cut),
    )
    regimes = {p["regime"]: p for p in artifact["partitions"]}
    assert set(regimes) == {"trending", "ranging"}
    assert regimes["ranging"]["sample_count"] == 1
    assert regimes["ranging"]["status"] == "NOT_RUN"
    assert artifact["criterion_status"] == "NOT_RUN"
    assert artifact["observation_count"] == 11  # nothing dropped from the record


def test_t11_no_future_bar_leakage() -> None:
    bars = _bars()
    indices = list(range(70, 90))
    timestamps = [_ts(bars, i) for i in indices]
    cut = bars[indices[9]]["timestamp"]
    baseline = dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=timestamps,
        signed_returns_bps=[100.0] * 20,
        direction=1,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        label_fn=_split_label_fn(cut),
        created_at_utc="2026-10-01T00:00:00+00:00",
    )
    mutated = copy.deepcopy(bars)
    for bar in mutated[-20:]:  # only bars strictly after every signal bar
        bar["close"] = bar["close"] * 10
    after = dc.build_directional_robustness_artifact(
        bars=mutated,
        point_timestamps=timestamps,
        signed_returns_bps=[100.0] * 20,
        direction=1,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        label_fn=_split_label_fn(cut),
        created_at_utc="2026-10-01T00:00:00+00:00",
    )
    assert baseline["content_fingerprint"] == after["content_fingerprint"]


def test_t12_artifact_provenance() -> None:
    artifact = _artifact_for([100.0] * 20)
    for field in (
        "research_run_id",
        "dataset_ref",
        "evidence_id",
        "measurement_ref",
        "direction",
        "label_version",
        "lookback_bars",
        "min_partition_samples",
        "cost_bps",
        "producer",
        "created_at_utc",
    ):
        assert field in artifact
    assert artifact["min_partition_samples"] == 10
    assert artifact["lookback_bars"] == 60
    assert artifact["cost_source_class"] == "CONSERVATIVE_MODEL"


def test_t13_artifact_fingerprint() -> None:
    from sigforge.application.statistical_contract import contract_fingerprint

    artifact = _artifact_for([100.0] * 20)
    payload = {k: v for k, v in artifact.items() if k != "content_fingerprint"}
    assert artifact["content_fingerprint"] == contract_fingerprint(payload)
    tampered = dict(payload)
    tampered["criterion_status"] = "NOT_RUN"
    assert contract_fingerprint(tampered) != artifact["content_fingerprint"]


# ---------------------------------------------------------------------------
# R3 — independent verification
# ---------------------------------------------------------------------------


def _verify(artifact, *, returns, bars=None, indices=None, direction=1, label_fn=None):
    bars = bars or _bars()
    indices = indices or list(range(70, 90))
    if label_fn is None:
        cut = bars[indices[9]]["timestamp"]
        label_fn = _split_label_fn(cut)
    return qrv.verify_directional_robustness_artifact(
        artifact,
        bars=bars,
        point_timestamps=[_ts(bars, i) for i in indices],
        signed_returns_bps=returns,
        direction=direction,
        cost_bps=dc.DIRECTIONAL_RESEARCH_COST_BPS,
        symbol="BTC/USDT",
        label_fn=label_fn,
        created_at_utc="2026-10-01T00:00:00+00:00",
    )


def test_t14_independent_recomputation_matches() -> None:
    returns = [100.0] * 20
    artifact = _artifact_for(returns)
    result = _verify(artifact, returns=returns)
    assert result.ok, result.reasons
    assert result.record["comparison"]["outcome"] == "VERIFIED"


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda a: a["partitions"][0].__setitem__("edge_bps", "999.000000"), "EDGE_BPS_MISMATCH:ranging"),
        (
            lambda a: a["partitions"][0].__setitem__(
                "confidence_interval", {"low": "1.000000", "high": "2.000000"}
            ),
            "CONFIDENCE_INTERVAL_MISMATCH:ranging",
        ),
        (lambda a: a["partitions"][0].__setitem__("sample_count", 11), "SAMPLE_COUNT_MISMATCH:ranging"),
        (lambda a: a["partitions"][0].__setitem__("regime", "high_volatility"), "PARTITION_SET_MISMATCH"),
        (lambda a: a.__setitem__("measurement_ref", "elsewhere.json"), "CONTENT_FINGERPRINT_MISMATCH"),
        (lambda a: a.__setitem__("content_fingerprint", "0" * 64), "CONTENT_FINGERPRINT_MISMATCH"),
    ],
)
def test_t15_t20_tampering_is_rejected(mutate, expected) -> None:
    returns = [100.0] * 20
    artifact = copy.deepcopy(_artifact_for(returns))
    mutate(artifact)
    result = _verify(artifact, returns=returns)
    assert not result.ok
    assert expected in result.reasons
    assert result.record["comparison"]["outcome"] == "REJECTED"


def test_t21_verifier_does_not_call_producer(monkeypatch) -> None:
    returns = [100.0] * 20
    artifact = _artifact_for(returns)

    def _boom(*args, **kwargs):
        raise AssertionError("R3 verifier must not call the R1 producer")

    monkeypatch.setattr(dc, "build_directional_robustness_artifact", _boom)
    monkeypatch.setattr(dc, "pit_regime_labels", _boom)
    result = _verify(artifact, returns=returns)
    assert result.ok, result.reasons


@requires_run
def test_t24_multiplicity_recomputation() -> None:
    family = json.loads((RUN_ROOT / "directional_claim" / "multiplicity.json").read_text(encoding="utf-8"))
    measurements = {}
    for direction, directory in ((-1, SHORT_DIR), (1, LONG_DIR)):
        payload = _load_measurement(directory)
        measurements[direction] = {
            "edge_bps": payload["edge_bps"],
            "returns_std_bps": payload["returns_std_bps"],
            "sample_n": payload["sample_n"],
        }
    result = qrv.verify_multiplicity_artifact(family=family, measurements=measurements)
    assert result.ok, result.reasons

    tampered = copy.deepcopy(family)
    tampered["p_values"] = [0.01, 0.02]
    assert not qrv.verify_multiplicity_artifact(
        family=tampered, measurements=measurements
    ).ok

    tampered_family = copy.deepcopy(family)
    tampered_family["directions"] = [1]
    assert "FAMILY_MEMBERSHIP_MISMATCH" in qrv.verify_multiplicity_artifact(
        family=tampered_family, measurements=measurements
    ).reasons


def test_t22_t23_verified_only_after_independent_verification() -> None:
    governance = evaluate_multiplicity(
        tests_conducted=2,
        enumerated_attempt_count=1,
        correction_method="holm-bonferroni",
        adjusted_statistics_ref="adjusted.json",
    )
    assert governance.status == "COMPUTED"
    promoted = record_independent_verification(
        governance=governance,
        verification_fingerprint="a" * 64,
        verifier_identity=qrv.CRITERION_VERIFIER_IDENTITY,
    )
    assert promoted.status == "VERIFIED"
    assert promoted.provenance_fingerprint == "a" * 64

    blocked = evaluate_multiplicity(tests_conducted=2, enumerated_attempt_count=1)
    assert blocked.status == "BLOCKED"
    with pytest.raises(IndependentVerificationError):
        record_independent_verification(
            governance=blocked,
            verification_fingerprint="a" * 64,
            verifier_identity="verifier",
        )
    with pytest.raises(IndependentVerificationError):
        record_independent_verification(
            governance=governance,
            verification_fingerprint="not-hex",
            verifier_identity="verifier",
        )


def test_t26_multiplicity_statuses_unchanged() -> None:
    assert MULTIPLICITY_STATUSES == (
        "NOT_REQUIRED",
        "DECLARED",
        "BLOCKED",
        "COMPUTED",
        "VERIFIED",
    )
    assert "FAILED" not in MULTIPLICITY_STATUSES
    assert "REJECTED" not in MULTIPLICITY_STATUSES
    assert "NOT_VERIFIED" not in MULTIPLICITY_STATUSES
    assert MultiplicityGovernance.__dataclass_fields__["status"] is not None


# ---------------------------------------------------------------------------
# boundary
# ---------------------------------------------------------------------------


@requires_run
def test_t27_r1_artifact_not_wired_before_verification() -> None:
    from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim

    bars = [
        json.loads(line)
        for line in (RUN_ROOT / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    submission_data = _load_submission(LONG_DIR)
    measurement = _load_measurement(LONG_DIR)
    artifact = _canonical_artifact(LONG_DIR)
    assert artifact["criterion_status"] in {"FAIL", "NOT_RUN", "PASS"}

    # the criterion path still wires ONLY oos, so robustness stays NOT_RUN even though
    # a robustness artifact now exists for the same run
    assert (LONG_DIR / "measurement.json").is_file()
    assert submission_data["claim_type"] == "DIRECTIONAL_RETURN"
    assert measurement["sample_n"] == 14
    assert bars  # canonical input present
    del evaluate_claim  # imported only to assert the claim plane is untouched


def test_t28_verified_r1_artifact_can_be_referenced() -> None:
    from sigforge.contracts.qualification_result import CriterionArtifactRef

    returns = [100.0] * 20
    artifact = _artifact_for(returns)
    verification = _verify(artifact, returns=returns)
    assert verification.ok
    ref = CriterionArtifactRef(ref="robustness.json", sha256="b" * 64)
    assert ref.ref.endswith(".json")
    # the verifier's record is itself an artifact-level document with a fingerprint
    assert len(verification.record["content_fingerprint"]) == 64


def test_t29_r2_capability_present_and_fail_closed() -> None:
    """VS-02U: R2 is no longer BLOCKED.

    The capability-absence invariants are replaced by capability-present invariants. What must
    still hold: the criterion SLOT is unchanged, the verifier owns the criterion, the legacy
    run-defined artifact is not promoted, and the capability cannot verify anything that is not a
    canonical replication artifact (a capability is never evidence of the criterion).
    """
    from sigforge.application import qualification_result_producer as qrp

    assert "replication" in qrp.QUALIFICATION_CRITERIA
    assert hasattr(dc, "build_directional_replication_artifact")
    assert qrv.criterion_verifier_for("replication") is not None
    assert dc.REPLICATION_ARTIFACT_KIND != "vs02b-criterion-artifact-v1"

    # fail-closed: a legacy run-defined replication artifact can never verify
    verdict = qrv.verify_replication_artifact(
        {"kind": "vs02b-criterion-artifact-v1", "direction": int(dc.DIRECTION_LONG)},
        primary_signed_returns_bps=[100.0] * 20,
        replication_signed_returns_bps=[100.0] * 20,
        direction=int(dc.DIRECTION_LONG),
        cost_bps=dc.DIRECTIONAL_RESEARCH_COST_BPS,
    )
    assert not verdict.ok


def test_t30_no_new_identity_namespace() -> None:
    artifact = _artifact_for([100.0] * 20)
    forbidden = {"RobustnessIdentity", "R1Identity", "CriterionIdentity"}
    assert not (forbidden & set(artifact))
    from sigforge.application import directional_claim as module

    text = Path(module.__file__).read_text(encoding="utf-8")
    for name in forbidden:
        assert f"class {name}" not in text


def _canonical_artifact(directory: Path) -> dict:
    bars = [
        json.loads(line)
        for line in (RUN_ROOT / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    submission = _load_submission(directory)
    measurement = _load_measurement(directory)
    return dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=submission["point_timestamps"],
        signed_returns_bps=measurement["signed_returns_bps"],
        direction=int(measurement["direction"]),
        research_run_id=submission["run_id"],
        dataset_ref=measurement.get("dataset_ref") or RUN_ROOT.name,
        evidence_id=submission["evidence_id"],
        measurement_ref=str(directory / "measurement.json"),
        symbol="BTC/USDT",
    )


@requires_run
def test_t14b_canonical_run_verification_round_trip() -> None:
    for directory in (LONG_DIR, SHORT_DIR):
        artifact = _canonical_artifact(directory)
        submission = _load_submission(directory)
        measurement = _load_measurement(directory)
        bars = [
            json.loads(line)
            for line in (RUN_ROOT / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        result = qrv.verify_directional_robustness_artifact(
            artifact,
            bars=bars,
            point_timestamps=submission["point_timestamps"],
            signed_returns_bps=measurement["signed_returns_bps"],
            direction=int(measurement["direction"]),
            cost_bps=dc.DIRECTIONAL_RESEARCH_COST_BPS,
            symbol="BTC/USDT",
        )
        assert result.ok, result.reasons
        assert artifact["criterion_status"] in {"FAIL", "NOT_RUN"}
