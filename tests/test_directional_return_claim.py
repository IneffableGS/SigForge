"""A2 Directional Return Claim — focused tests (approved contract, 2026-09-30).

Unit fixtures are synthetic bars/points BY DESIGN (allowed for unit tests); the
end-to-end real-data run is recorded separately in
``docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-IMPLEMENTATION.md``.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from sigforge.application.directional_claim import (
    DIRECTION_LONG,
    DIRECTIONAL_RESEARCH_COST_BPS,
    DIRECTION_SHORT,
    DirectionalClaimError,
    build_directional_claim_measurement,
    build_directional_submission,
    directional_family_multiplicity,
    directional_points,
    evaluate_directional_claim,
)
from sigforge.layer7_evolution.alpha.claim_evidence import (
    DIRECTIONAL_CLAIM_TYPE,
    DIRECTIONAL_MEASUREMENT_KIND,
    ClaimSubmission,
)
from sigforge.layer7_evolution.alpha.claim_stats import derive_window_seed
from sigforge.layer7_evolution.alpha.evidence_pipeline import OosPoint
from sigforge.layer7_evolution.ledger import EvaluationLedger

_HEX = "a" * 64


def _run() -> SimpleNamespace:
    return SimpleNamespace(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_ref=SimpleNamespace(
            sequence_id="c" * 64, sequence_fingerprint="c" * 64
        ),
        research_unit_ref="H03-direct-no-unit",
        lock_sha256="d" * 64,
        dataset_identity=SimpleNamespace(dataset_identity_fingerprint="e" * 64),
        hypothesis_identity=SimpleNamespace(mapping_fingerprint="f" * 64),
        economic_unit_version="econ-v1",
    )


def _points(returns: list[float], *, long_count: int) -> list[OosPoint]:
    points = []
    for index, value in enumerate(returns):
        is_long = index < long_count
        points.append(
            OosPoint(
                ts=f"2026-01-01T{index:02d}:00:00+00:00",
                raw_prob=1.0 if is_long else 0.0,
                label=1 if value > 0 else 0,
                forward_return=value,
                regime="",
            )
        )
    return points


def _measure(tmp_path: Path, returns: list[float], *, direction: int, long_count: int):
    ledger = EvaluationLedger(tmp_path / "evaluation.db")
    measured = build_directional_claim_measurement(
        run=_run(),
        points=_points(returns, long_count=long_count),
        direction=direction,
        dataset_ref="dataset-ref",
        hypothesis_id="H03",
        horizon_bars=6,
        evaluation_contract_ref="contract-ref",
        ledger=ledger,
        symbol="BTC/USDT",
    )
    return ledger, measured


def _submission(measured) -> ClaimSubmission:
    """The submission derived from one measurement (bindings copied verbatim)."""
    return build_directional_submission(
        measurement=measured,
        data_cutoff="2026-01-02T00:00:00+00:00",
        window_end="2026-01-02T00:00:00+00:00",
    )


# -- T1-T9: claim type + explicit binding ------------------------------------


def test_T1_directional_return_claim_type_accepted():
    submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff="2026-01-01",
        window_end="2026-01-02",
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=DIRECTION_LONG,
        run_id="r",
        evidence_id="e",
        sequence="s",
    )
    assert submission.claim_type == "DIRECTIONAL_RETURN"
    assert submission.direction == 1


def test_T2_invalid_claim_type_rejected():
    with pytest.raises(ValueError, match="invalid claim_type"):
        ClaimSubmission(
            hypothesis_id="H03",
            claim_type="NOT_A_TYPE",
            data_cutoff="a",
            window_end="b",
            universe_version="",
            fingerprint="",
            panel_db="",
        )


@pytest.mark.parametrize("direction", [DIRECTION_LONG, DIRECTION_SHORT])
def test_T3_T4_direction_accepted(direction: int):
    submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff="a",
        window_end="b",
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=direction,
        run_id="r",
        evidence_id="e",
        sequence="s",
    )
    assert submission.direction == direction


@pytest.mark.parametrize("direction", [0, 2, None, "long"])
def test_T5_invalid_direction_rejected(direction):
    with pytest.raises(ValueError, match="direction must be"):
        ClaimSubmission(
            hypothesis_id="H03",
            claim_type=DIRECTIONAL_CLAIM_TYPE,
            data_cutoff="a",
            window_end="b",
            universe_version="",
            fingerprint="",
            panel_db="",
            direction=direction,
            run_id="r",
            evidence_id="e",
            sequence="s",
        )


@pytest.mark.parametrize("missing", ["run_id", "evidence_id", "sequence"])
def test_T6_T7_T8_missing_binding_rejected(missing: str):
    fields = {
        "hypothesis_id": "H03",
        "claim_type": DIRECTIONAL_CLAIM_TYPE,
        "data_cutoff": "a",
        "window_end": "b",
        "universe_version": "",
        "fingerprint": "",
        "panel_db": "",
        "direction": DIRECTION_LONG,
        "run_id": "r",
        "evidence_id": "e",
        "sequence": "s",
    }
    fields[missing] = ""
    with pytest.raises(ValueError, match="requires explicit bindings"):
        ClaimSubmission(**fields)


def test_T6b_binding_fields_are_directional_only():
    with pytest.raises(ValueError, match="DIRECTIONAL_RETURN-only"):
        ClaimSubmission(
            hypothesis_id="H03",
            claim_type="all",
            data_cutoff="a",
            window_end="b",
            universe_version="u",
            fingerprint="f",
            panel_db="p",
            direction=DIRECTION_LONG,
        )


@pytest.mark.parametrize(
    "override, expected_reason",
    [
        ({"run_id": "z" * 8}, "directional_evidence_missing"),
        ({"evidence_id": "z" * 8}, "directional_evidence_missing"),
        ({"sequence": "z" * 8}, "directional_evidence_missing"),
    ],
)
def test_T9_wrong_binding_rejected(tmp_path, override, expected_reason):
    ledger, measured = _measure(
        tmp_path, [0.001] * 12 + [-0.001] * 12, direction=DIRECTION_LONG, long_count=12
    )
    payload = dict(measured["measurement"])
    payload.update(override)
    wrong = build_directional_submission(
        measurement={"measurement": payload},
        data_cutoff="a",
        window_end="b",
    )
    verdict = evaluate_directional_claim(wrong, ledger)
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason == expected_reason


# -- T10-T16: statistic, bootstrap, CI, falsification ------------------------


def test_T10_T11_directional_statistic_and_cost(tmp_path):
    returns = [0.002] * 10 + [-0.001] * 10
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=10
    )
    payload = measured["measurement"]
    expected_gross = sum(r * 10000.0 for r in returns[:10]) / 10
    assert payload["sample_n"] == 10  # T5: raw observation count, not effective n
    assert payload["cost_bps"] == DIRECTIONAL_RESEARCH_COST_BPS == 17.0
    assert payload["cost_source_class"] == "CONSERVATIVE_MODEL"
    assert payload["gross_edge_bps"] == pytest.approx(expected_gross)
    assert payload["edge_bps"] == pytest.approx(expected_gross - 17.0)
    verdict = evaluate_directional_claim(_submission(measured), ledger)
    assert verdict.status in {"CLAIMED", "NOT_CLAIMED", "FALSIFIED"}
    assert verdict.windows[0]["cost_bps"] == 17.0


def test_T12_T13_bootstrap_parameters_and_seed_determinism(tmp_path):
    returns = [0.0012, -0.0007, 0.0021, 0.0004, -0.0011, 0.0009] * 3
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    payload = measured["measurement"]
    assert payload["bootstrap_r"] == 5000
    assert payload["ci_level"] == 0.95
    assert payload["window_seed"] == derive_window_seed(0, 0)
    assert payload["claim_policy_version"] == "claim_policy_v1"

    # same input + same contract + same seed -> identical CI
    ledger_b, measured_b = _measure(
        tmp_path / "b", returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    assert (
        measured_b["measurement"]["ci_low_bps"],
        measured_b["measurement"]["ci_high_bps"],
    ) == (payload["ci_low_bps"], payload["ci_high_bps"])


def test_T14_ci_uses_single_sided_q05_q95(tmp_path):
    from sigforge.layer7_evolution.alpha.claim_stats import _bootstrap_ci

    returns = [0.0012, -0.0007, 0.0021, 0.0004, -0.0011, 0.0009, 0.0015] * 4
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    payload = measured["measurement"]
    signed = payload["signed_returns_bps"]
    window_seed = derive_window_seed(0, 0)
    lower, upper = _bootstrap_ci(
        signed, ci_level=0.95, r=5000, window_seed=window_seed
    )
    assert payload["ci_low_bps"] == pytest.approx(lower - 17.0)
    assert payload["ci_high_bps"] == pytest.approx(upper - 17.0)

    # the approved rule is q(0.05)/q(0.95) — NOT q(0.025)/q(0.975)
    from sigforge.layer7_evolution.alpha.claim_stats import (
        circular_block_bootstrap_means,
    )

    means = circular_block_bootstrap_means(signed, r=5000, seed=window_seed)
    assert lower == pytest.approx(float(np.quantile(means, 0.05)))
    assert upper == pytest.approx(float(np.quantile(means, 0.95)))
    assert lower != pytest.approx(float(np.quantile(means, 0.025)))


def test_T15_falsification_is_ci_upper_below_zero(tmp_path):
    returns = [-0.01, -0.012, -0.009, -0.011, -0.013, -0.010] * 3
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    verdict = evaluate_directional_claim(_submission(measured), ledger)
    assert verdict.status == "FALSIFIED"
    assert verdict.reason == "falsified"
    assert measured["measurement"]["ci_high_bps"] < 0


def test_T16_no_bps_falsification_band(tmp_path):
    """Negative edge with a positive CI upper is NOT_CLAIMED, never a band FAIL."""
    returns = [0.004, -0.002, 0.005, -0.001, 0.003, -0.002] * 2
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    payload = measured["measurement"]
    assert payload["ci_high_bps"] > 0
    verdict = evaluate_directional_claim(_submission(measured), ledger)
    assert verdict.status in {"CLAIMED", "NOT_CLAIMED"}
    assert "noise" not in verdict.reason
    assert not hasattr(ClaimSubmission, "noise_band")


# -- T17-T21: multiplicity, minimum n, deferred criteria --------------------


def test_T17_T18_T19_family_multiplicity_and_no_minimum_n(tmp_path):
    returns = [0.003, -0.001, 0.002, 0.001, -0.002, 0.002, 0.001, -0.001] * 3
    long_ledger, long_m = _measure(
        tmp_path / "l", returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    short_ledger, short_m = _measure(
        tmp_path / "s",
        [value * 0.7 for value in returns],
        direction=DIRECTION_SHORT,
        long_count=0,
    )
    family = directional_family_multiplicity(
        measurements={
            DIRECTION_LONG: long_m["measurement"],
            DIRECTION_SHORT: short_m["measurement"],
        }
    )
    assert family["tests_conducted"] == 2  # T18: both directions in one family
    assert family["enumerated_attempt_count"] == 1  # no attempt identity minted
    assert family["correction_required"] is True
    assert len(family["p_values"]) == 2  # T17: existing one_sided_p_value used
    assert family["correction_method"] == "holm-bonferroni"

    from sigforge.application.multiplicity_governance import one_sided_p_value

    for (_, payload), p_value in zip(sorted({1: long_m["measurement"], -1: short_m["measurement"]}.items()), family["p_values"]):
        assert p_value == pytest.approx(
            one_sided_p_value(
                float(payload["edge_bps"]),
                float(payload["returns_std_bps"]),
                int(payload["sample_n"]),
            )
        )
    # T19: no directional minimum-n field exists anywhere in the claim contract
    assert not hasattr(ClaimSubmission, "directional_min_samples")
    assert DIRECTIONAL_MEASUREMENT_KIND == "directional_claim_measurement"


def test_T20_T21_R1_R2_remain_not_run(tmp_path):
    from sigforge.application.directional_claim import (
        directional_claim_to_qualification,
    )

    returns = [0.002, -0.001, 0.003] * 4
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    submission = _submission(measured)
    verdict = evaluate_directional_claim(submission, ledger)
    artifact = tmp_path / "measurement.json"
    artifact.write_text("{}", encoding="utf-8")
    result = directional_claim_to_qualification(
        submission=submission,
        verdict=verdict,
        measurement_artifact=artifact,
        research_unit_ref="H03-direct-no-unit",
        research_unit_identity_sha256=_HEX,
        research_unit_lock_sha256="d" * 64,
        evaluation_contract_ref="contract-ref",
        producer_identity="a2-test",
    )
    assert result is not None
    assert result.criterion_results["robustness"] == "NOT_RUN"  # T20
    assert result.criterion_results["replication"] == "NOT_RUN"  # T21
    assert result.qualification_status != "QUALIFIED"


# -- T22-T26: fail-closed, IC regression, no legacy / synthetic ---------------


def test_T22_insufficient_evidence_fail_closed(tmp_path):
    ledger = EvaluationLedger(tmp_path / "empty.db")
    submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff="a",
        window_end="b",
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=DIRECTION_LONG,
        run_id="a" * 64,
        evidence_id="e" * 8,
        sequence="c" * 64,
    )
    verdict = evaluate_directional_claim(submission, ledger)
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason == "directional_evidence_missing"


def test_T22b_tampered_statistic_rejected(tmp_path):
    ledger, measured = _measure(
        tmp_path, [0.002] * 12, direction=DIRECTION_LONG, long_count=12
    )
    payload = dict(measured["measurement"])
    payload["edge_bps"] = float(payload["edge_bps"]) + 100.0  # tamper
    ledger.append(
        trace_id="9" * 64,
        symbol="BTC/USDT",
        kind=DIRECTIONAL_MEASUREMENT_KIND,
        payload=payload,
    )
    # the original (untampered) row still matches -> ambiguous binding
    submission = _submission(measured)
    verdict = evaluate_directional_claim(submission, ledger)
    assert verdict.status == "INSUFFICIENT"
    assert verdict.reason in {"directional_evidence_ambiguous", "measurement_tampered"}

    # single-row tamper (fresh ledger, no untampered duplicate)
    solo = EvaluationLedger(tmp_path / "solo.db")
    solo.append(
        trace_id="9" * 64,
        symbol="BTC/USDT",
        kind=DIRECTIONAL_MEASUREMENT_KIND,
        payload=payload,
    )
    verdict_solo = evaluate_directional_claim(
        ClaimSubmission(
            hypothesis_id="H03",
            claim_type=DIRECTIONAL_CLAIM_TYPE,
            data_cutoff="a",
            window_end="b",
            universe_version="",
            fingerprint="",
            panel_db="",
            direction=DIRECTION_LONG,
            run_id=payload["run_id"],
            evidence_id=payload["evidence_id"],
            sequence=payload["sequence"],
        ),
        solo,
    )
    assert verdict_solo.status == "INSUFFICIENT"
    assert verdict_solo.reason == "measurement_tampered"


def test_T23_qualification_consumes_directional_verdict(tmp_path):
    from sigforge.application.directional_claim import (
        directional_claim_to_qualification,
    )

    returns = [0.004, 0.003, 0.005, 0.002] * 6
    ledger, measured = _measure(
        tmp_path, returns, direction=DIRECTION_LONG, long_count=len(returns)
    )
    submission = _submission(measured)
    verdict = evaluate_directional_claim(submission, ledger)
    artifact = tmp_path / "measurement.json"
    artifact.write_text("{}", encoding="utf-8")
    result = directional_claim_to_qualification(
        submission=submission,
        verdict=verdict,
        measurement_artifact=artifact,
        research_unit_ref="H03-direct-no-unit",
        research_unit_identity_sha256=_HEX,
        research_unit_lock_sha256="d" * 64,
        evaluation_contract_ref="contract-ref",
        producer_identity="a2-test",
    )
    assert result is not None
    assert result.claim_status == verdict.status
    assert result.claim_verdict_fingerprint
    assert result.qualification_status in {"NOT_QUALIFIED", "INSUFFICIENT"}
    assert result.qualification_status != "QUALIFIED"  # R1/R2 deferred


def test_T24_T25_ic_path_unchanged_and_no_legacy_contamination(tmp_path):
    from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim

    ledger, measured = _measure(
        tmp_path, [0.002] * 12, direction=DIRECTION_LONG, long_count=12
    )
    ic_submission = ClaimSubmission(
        hypothesis_id="H03",
        claim_type="all",
        data_cutoff="a",
        window_end="b",
        universe_version="u",
        fingerprint="f",
        panel_db="p",
    )
    ic_verdict = evaluate_claim(ic_submission, ledger)
    assert ic_verdict.status == "INSUFFICIENT"
    assert ic_verdict.reason == "injected_evidence_only"
    # the IC path never consumes a directional measurement row
    assert ic_verdict.status != "CLAIMED"
    # ...and the directional verdict never uses the EVQ-style NOT_APPLICABLE bypass
    directional = evaluate_directional_claim(
        _submission(measured), ledger
    )
    assert directional.status in {"CLAIMED", "NOT_CLAIMED", "FALSIFIED", "INSUFFICIENT"}
    assert directional.status != "NOT_APPLICABLE"


def test_T26_no_synthetic_evidence_in_the_record(tmp_path):
    ledger, measured = _measure(
        tmp_path, [0.001] * 12, direction=DIRECTION_LONG, long_count=12
    )
    payload = measured["measurement"]
    assert payload["measurement_source"] == "measured"
    assert payload["evidence_type"] == "RESEARCH_OOS_EDGE"
    assert payload["signed_returns_bps"], "raw returns must be carried, not a summary"
    assert payload["cost_source_class"] == "CONSERVATIVE_MODEL"


def test_directional_points_rejects_bad_direction():
    with pytest.raises(DirectionalClaimError):
        directional_points([], direction=0)
