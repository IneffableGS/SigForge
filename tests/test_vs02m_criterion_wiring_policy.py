"""VS-02M — criterion wiring policy: registry, record persistence, consumer rule.

Authorised by DEC-VS02L-IMPLEMENTATION-AUTHORIZATION-2026-10-01 (M1-M3) and
designed by 12-vs02i/VS-02M-implementation-design-plan.md.

VS-02U (DEC-VS02T2 U4) migrated the replication capability-absence assertions to
capability-present assertions: `replication` now has a registered verifier owner, so the
registry holds three entries. The `oos` ownership clause and the MappingProxyType
immutability invariant are unchanged.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application import qualification_result_verifier as qrv

RUN_ROOT = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "foundation_runs"
    / "vs02c-h03-foundation"
)
RUN_AVAILABLE = (RUN_ROOT / "dataset" / "bars.jsonl").is_file()
requires_run = pytest.mark.skipif(not RUN_AVAILABLE, reason="canonical H03 run not present")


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
    return datetime.fromtimestamp(
        bars[index]["timestamp"] / 1000, tz=timezone.utc
    ).isoformat()


def _robustness_record(*, returns: list[float] | None = None):
    """Build a real R1 artifact and verify it with the R3 verifier."""
    from sigforge.application import directional_claim as dc

    bars = _bars()
    indices = list(range(70, 90))
    timestamps = [_ts(bars, i) for i in indices]
    cut = bars[indices[9]]["timestamp"]

    def label_fn(window, symbol: str = "") -> str:
        return "trending" if int(window[-1]["timestamp"]) <= cut else "ranging"

    values = returns or [100.0] * 20
    artifact = dc.build_directional_robustness_artifact(
        bars=bars,
        point_timestamps=timestamps,
        signed_returns_bps=values,
        direction=1,
        research_run_id="run-x",
        dataset_ref="dataset-x",
        evidence_id="evidence-x",
        measurement_ref="measurement-x",
        symbol="BTC/USDT",
        label_fn=label_fn,
        created_at_utc="2026-10-01T00:00:00+00:00",
    )
    verification = qrv.verify_directional_robustness_artifact(
        artifact,
        bars=bars,
        point_timestamps=timestamps,
        signed_returns_bps=values,
        direction=1,
        cost_bps=dc.DIRECTIONAL_RESEARCH_COST_BPS,
        symbol="BTC/USDT",
        label_fn=label_fn,
        created_at_utc="2026-10-01T00:00:00+00:00",
    )
    return artifact, verification


def test_registry_owns_robustness_multiplicity_and_replication() -> None:
    robustness = qrv.criterion_verifier_for("robustness")
    multiplicity = qrv.criterion_verifier_for("multiplicity")
    assert robustness is not None and multiplicity is not None
    assert robustness.record_kind == qrv.ROBUSTNESS_VERIFICATION_KIND
    assert multiplicity.record_kind == qrv.MULTIPLICITY_VERIFICATION_KIND
    assert robustness.verify is qrv.verify_directional_robustness_artifact
    assert multiplicity.verify is qrv.verify_multiplicity_artifact
    # VS-02U A3: the replication criterion now has a verifier owner
    replication = qrv.criterion_verifier_for("replication")
    assert replication is not None
    assert replication.record_kind == qrv.REPLICATION_VERIFICATION_KIND
    assert replication.verify is qrv.verify_replication_artifact


def test_registry_has_no_owner_for_oos() -> None:
    # DEC-VS02I ownership clause, unchanged: the claim verdict owns `oos`, so no verifier does.
    assert qrv.criterion_verifier_for("oos") is None
    assert qrv.criterion_verifier_for("unknown") is None


def test_registry_is_immutable_and_has_exactly_three_entries() -> None:
    assert sorted(qrv.CRITERION_VERIFIER_OWNERS) == [
        "multiplicity",
        "replication",
        "robustness",
    ]
    with pytest.raises(TypeError):
        qrv.CRITERION_VERIFIER_OWNERS["oos"] = None  # type: ignore[index]


def test_record_write_read_roundtrip(tmp_path) -> None:
    _, verification = _robustness_record()
    assert verification.ok, verification.reasons
    path = tmp_path / "criterion" / "verification" / "robustness.json"
    written = qrv.write_criterion_verification(verification.record, path)
    assert Path(written).is_file()
    loaded = qrv.load_criterion_verification(path)
    assert loaded["content_fingerprint"] == verification.record["content_fingerprint"]
    assert loaded["comparison"]["outcome"] == "VERIFIED"
    assert loaded["kind"] == qrv.ROBUSTNESS_VERIFICATION_KIND


def test_record_write_rejects_tampered_fingerprint(tmp_path) -> None:
    _, verification = _robustness_record()
    tampered = dict(verification.record)
    tampered["content_fingerprint"] = "0" * 64
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.write_criterion_verification(
            tampered, tmp_path / "criterion" / "verification" / "robustness.json"
        )


def test_record_write_refuses_overwrite(tmp_path) -> None:
    _, verification = _robustness_record()
    path = tmp_path / "criterion" / "verification" / "robustness.json"
    qrv.write_criterion_verification(verification.record, path)
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.write_criterion_verification(verification.record, path)


def test_record_load_rejects_tampered_content(tmp_path) -> None:
    _, verification = _robustness_record()
    path = tmp_path / "criterion" / "verification" / "robustness.json"
    qrv.write_criterion_verification(verification.record, path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["declared"] = {"criterion_status": "PASS", "partitions": {}}
    path.write_text(
        json.dumps(document, sort_keys=True, indent=2), encoding="utf-8"
    )
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.load_criterion_verification(path)


def test_record_load_fails_closed_on_missing_and_malformed(tmp_path) -> None:
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.load_criterion_verification(tmp_path / "absent.json")
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.load_criterion_verification(malformed)
    not_dict = tmp_path / "list.json"
    not_dict.write_text("[1,2,3]", encoding="utf-8")
    with pytest.raises(qrv.CriterionVerificationError):
        qrv.load_criterion_verification(not_dict)


# ---------------------------------------------------------------------------
# M3 — consumer rule
# ---------------------------------------------------------------------------


def _artifact_file(tmp_path, name: str, payload: dict) -> tuple[str, str]:
    import hashlib

    path = tmp_path / f"{name}.json"
    text = json.dumps(payload, sort_keys=True)
    path.write_text(text, encoding="utf-8")
    return str(path), hashlib.sha256(text.encode("utf-8")).hexdigest()


def _qualification(
    *,
    artifacts: dict | None = None,
    verifications: dict | None = None,
    claim_status: str = "CLAIMED",
    governance=None,
):
    from sigforge.application.qualification_result_producer import (
        build_qualification_result,
    )

    return build_qualification_result(
        research_unit_ref="unit-x",
        research_unit_identity_sha256="a" * 64,
        research_unit_lock_sha256="b" * 64,
        hypothesis_ref="H-X",
        evaluation_contract_ref="contract-x",
        claim_verdict_fingerprint="d" * 64,
        claim_status=claim_status,
        criterion_artifacts=artifacts or {},
        criterion_verifications=verifications,
        multiplicity_governance=governance,
        producer_identity="vs02m-test",
    )


def _multiplicity_fixture():
    from sigforge.application.multiplicity_governance import (
        holm_step_down,
        one_sided_p_value,
    )

    measurements = {
        -1: {"edge_bps": 5.0, "returns_std_bps": 40.0, "sample_n": 14},
        1: {"edge_bps": 60.0, "returns_std_bps": 120.0, "sample_n": 14},
    }
    ordered = sorted(measurements.items())
    p_values = [
        one_sided_p_value(
            payload["edge_bps"], payload["returns_std_bps"], payload["sample_n"]
        )
        for _, payload in ordered
    ]
    family = {
        "directions": [direction for direction, _ in ordered],
        "tests_conducted": 2,
        "enumerated_attempt_count": 1,
        "correction_method": "holm-bonferroni",
        "p_values": p_values,
        "holm_reject": holm_step_down(list(p_values)),
    }
    return family, measurements


def _verified_multiplicity_governance():
    from sigforge.application.multiplicity_governance import (
        evaluate_multiplicity,
        record_independent_verification,
    )

    computed = evaluate_multiplicity(
        tests_conducted=2,
        enumerated_attempt_count=1,
        correction_method="holm-bonferroni",
        adjusted_statistics_ref="adjusted-stats.json",
    )
    return record_independent_verification(
        governance=computed,
        verification_fingerprint="a" * 64,
        verifier_identity=qrv.CRITERION_VERIFIER_IDENTITY,
    )


def test_oos_owned_by_claim_verdict(tmp_path) -> None:
    ref, sha = _artifact_file(tmp_path, "oos", {"edge_bps": "88.741"})
    claimed = _qualification(artifacts={"oos": (ref, sha)}, claim_status="CLAIMED")
    assert claimed.criterion_results["oos"] == "PASS"
    assert claimed.qualification_status == "NOT_QUALIFIED"  # replication unreachable

    for status in ("NOT_CLAIMED", "FALSIFIED"):
        other = _qualification(artifacts={"oos": (ref, sha)}, claim_status=status)
        assert other.criterion_results["oos"] == "NOT_RUN"


def test_oos_tampered_artifact_still_fails(tmp_path) -> None:
    ref, sha = _artifact_file(tmp_path, "oos", {"edge_bps": "1"})
    Path(ref).write_text("tampered", encoding="utf-8")
    result = _qualification(artifacts={"oos": (ref, sha)})
    assert result.criterion_results["oos"] == "FAIL"


def test_robustness_requires_declared_verdict_and_bound_record(tmp_path) -> None:
    artifact, verification = _robustness_record()
    assert artifact["criterion_status"] == "PASS"
    assert verification.ok, verification.reasons
    (ref, _sha) = _artifact_file(tmp_path, "robustness", artifact)
    import hashlib

    sha = hashlib.sha256(Path(ref).read_bytes()).hexdigest()
    record_path = tmp_path / "criterion" / "verification" / "robustness.json"
    qrv.write_criterion_verification(verification.record, record_path)

    conforming = _qualification(
        artifacts={"robustness": (ref, sha)},
        verifications={"robustness": str(record_path)},
    )
    assert conforming.criterion_results["robustness"] == "PASS"

    without_record = _qualification(artifacts={"robustness": (ref, sha)})
    assert without_record.criterion_results["robustness"] == "NOT_RUN"

    no_verdict_ref, no_verdict_sha = _artifact_file(
        tmp_path, "robustness_noverdict", {"kind": "probe"}
    )
    no_verdict = _qualification(
        artifacts={"robustness": (no_verdict_ref, no_verdict_sha)},
        verifications={"robustness": str(record_path)},
    )
    assert no_verdict.criterion_results["robustness"] == "NOT_RUN"

    # a record bound to a different artifact must not satisfy the criterion
    other_artifact, _ = _robustness_record(returns=[100.0] * 19 + [101.0])
    other_ref, other_sha = _artifact_file(tmp_path, "robustness_other", other_artifact)
    wrong_binding = _qualification(
        artifacts={"robustness": (other_ref, other_sha)},
        verifications={"robustness": str(record_path)},
    )
    assert wrong_binding.criterion_results["robustness"] == "NOT_RUN"


def test_robustness_declared_fail_is_fail(tmp_path) -> None:
    artifact, _ = _robustness_record(returns=[5.0] * 20)
    assert artifact["criterion_status"] == "FAIL"
    ref, sha = _artifact_file(tmp_path, "robustness_fail", artifact)
    result = _qualification(artifacts={"robustness": (ref, sha)})
    assert result.criterion_results["robustness"] == "FAIL"
    assert result.qualification_status == "NOT_QUALIFIED"


def test_multiplicity_requires_governance_and_positive_record(tmp_path) -> None:
    from sigforge.application.multiplicity_governance import evaluate_multiplicity

    family, measurements = _multiplicity_fixture()
    verification = qrv.verify_multiplicity_artifact(
        family=family, measurements=measurements
    )
    assert verification.ok, verification.reasons
    record_path = tmp_path / "criterion" / "verification" / "multiplicity.json"
    qrv.write_criterion_verification(verification.record, record_path)

    verified = _verified_multiplicity_governance()
    passing = _qualification(
        verifications={"multiplicity": str(record_path)}, governance=verified
    )
    assert passing.criterion_results["multiplicity"] == "PASS"

    without_record = _qualification(governance=verified)
    assert without_record.criterion_results["multiplicity"] == "NOT_RUN"

    blocked = evaluate_multiplicity(tests_conducted=2, enumerated_attempt_count=1)
    blocked_result = _qualification(
        verifications={"multiplicity": str(record_path)}, governance=blocked
    )
    assert blocked_result.criterion_results["multiplicity"] == "FAIL"

    declared = evaluate_multiplicity(
        tests_conducted=2,
        enumerated_attempt_count=1,
        correction_method="holm-bonferroni",
    )
    declared_result = _qualification(
        verifications={"multiplicity": str(record_path)}, governance=declared
    )
    assert declared_result.criterion_results["multiplicity"] == "NOT_RUN"

    no_governance = _qualification(
        verifications={"multiplicity": str(record_path)}, governance=None
    )
    assert no_governance.criterion_results["multiplicity"] == "NOT_RUN"


def test_replication_is_never_wired(tmp_path) -> None:
    ref, sha = _artifact_file(tmp_path, "replication", {"stats": {"all_positive": True}})
    result = _qualification(artifacts={"replication": (ref, sha)})
    assert result.criterion_results["replication"] == "NOT_RUN"
    assert result.qualification_status == "NOT_QUALIFIED"


def test_integrity_alone_never_yields_pass(tmp_path) -> None:
    """A correctly hashed artifact that declares FAIL must never become a criterion PASS."""
    artifact, _ = _robustness_record(returns=[5.0] * 20)
    ref, _ = _artifact_file(tmp_path, "robustness_never_pass", artifact)
    import hashlib

    sha = hashlib.sha256(Path(ref).read_bytes()).hexdigest()
    result = _qualification(artifacts={"robustness": (ref, sha)})
    assert result.criterion_results["robustness"] != "PASS"
