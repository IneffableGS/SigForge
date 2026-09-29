"""EVQ-3 tests: directional verdicts, HD-07b aggregation, criterion mapping."""

from __future__ import annotations

import pytest

from sigforge.application.event_qualification_verdict import (
    aggregate_directions,
    build_criterion_results,
    qualify_direction,
)


def _direction(**over: object) -> dict:
    args: dict = {"n": 60, "min_n": 50, "net_edge_bps": 8.0, "ci_low_bps": 1.5}
    args.update(over)
    return args


def test_direction_qualified() -> None:
    assert qualify_direction(**_direction()) == "QUALIFIED"


def test_sample_gate_no_bypass() -> None:
    assert (
        qualify_direction(**_direction(n=49, net_edge_bps=500.0, ci_low_bps=400.0))
        == "INSUFFICIENT"
    )
    assert qualify_direction(**_direction(n=0)) == "INSUFFICIENT"


def test_net_boundary() -> None:
    assert qualify_direction(**_direction(net_edge_bps=0.0)) == "NOT_QUALIFIED"
    assert qualify_direction(**_direction(net_edge_bps=-0.1)) == "NOT_QUALIFIED"


def test_ci_boundary() -> None:
    assert qualify_direction(**_direction(ci_low_bps=0.0)) == "NOT_QUALIFIED"
    assert qualify_direction(**_direction(net_edge_bps=5.0, ci_low_bps=-2.0)) == (
        "NOT_QUALIFIED"
    )


def test_missing_stats_fail_closed() -> None:
    with pytest.raises(Exception, match="EVENT_VERDICT_STATS_MISSING"):
        qualify_direction(**_direction(net_edge_bps=None))
    with pytest.raises(Exception, match="EVENT_VERDICT_STATS_MISSING"):
        qualify_direction(**_direction(ci_low_bps=None))


def test_invalid_inputs_fail_closed() -> None:
    with pytest.raises(Exception, match="EVENT_VERDICT_N_INVALID"):
        qualify_direction(**_direction(n=-1))
    with pytest.raises(Exception, match="EVENT_VERDICT_N_INVALID"):
        qualify_direction(**_direction(n=True))
    with pytest.raises(Exception, match="EVENT_VERDICT_MIN_N_INVALID"):
        qualify_direction(**_direction(min_n=0))
    with pytest.raises(Exception, match="EVENT_VERDICT_STATS_INVALID"):
        qualify_direction(**_direction(net_edge_bps=float("nan")))
    with pytest.raises(Exception, match="EVENT_VERDICT_STATS_INVALID"):
        qualify_direction(**_direction(ci_low_bps="1"))


@pytest.mark.parametrize(
    "long_v,short_v,expected",
    [
        ("QUALIFIED", "QUALIFIED", "QUALIFIED"),
        ("INSUFFICIENT", "QUALIFIED", "INSUFFICIENT"),
        ("QUALIFIED", "INSUFFICIENT", "INSUFFICIENT"),
        ("INSUFFICIENT", "NOT_QUALIFIED", "INSUFFICIENT"),
        ("NOT_QUALIFIED", "INSUFFICIENT", "INSUFFICIENT"),
        ("INSUFFICIENT", "NOT_RUN", "INSUFFICIENT"),
        ("NOT_QUALIFIED", "NOT_QUALIFIED", "NOT_QUALIFIED"),
        ("QUALIFIED", "NOT_QUALIFIED", "NOT_QUALIFIED"),
        ("NOT_QUALIFIED", "QUALIFIED", "NOT_QUALIFIED"),
        ("NOT_QUALIFIED", "NOT_RUN", "NOT_QUALIFIED"),
        ("QUALIFIED", "NOT_RUN", "NOT_RUN"),
        ("NOT_RUN", "QUALIFIED", "NOT_RUN"),
        ("NOT_RUN", "NOT_RUN", "NOT_RUN"),
    ],
)
def test_aggregation_matrix(long_v: str, short_v: str, expected: str) -> None:
    assert aggregate_directions(long_verdict=long_v, short_verdict=short_v) == expected


def test_not_run_not_insufficient() -> None:
    assert aggregate_directions(long_verdict="NOT_RUN", short_verdict="NOT_RUN") == (
        "NOT_RUN"
    )
    assert aggregate_directions(
        long_verdict="NOT_RUN", short_verdict="NOT_RUN"
    ) != ("INSUFFICIENT")


def test_aggregation_rejects_unknown() -> None:
    with pytest.raises(Exception, match="EVENT_VERDICT_INVALID"):
        aggregate_directions(long_verdict="PARTIAL", short_verdict="QUALIFIED")


def test_criteria_all_pass_when_qualified() -> None:
    results = build_criterion_results(
        long_verdict="QUALIFIED", short_verdict="QUALIFIED", stability_recorded=True
    )
    assert results == {
        "oos": "PASS",
        "robustness": "PASS",
        "replication": "PASS",
        "multiplicity": "PASS",
    }


def test_criteria_carry_directional_outcome() -> None:
    results = build_criterion_results(
        long_verdict="NOT_QUALIFIED",
        short_verdict="QUALIFIED",
        stability_recorded=True,
    )
    assert results["oos"] == "FAIL"
    assert results["replication"] == "PASS"
    results = build_criterion_results(
        long_verdict="INSUFFICIENT",
        short_verdict="QUALIFIED",
        stability_recorded=True,
    )
    assert results["oos"] == "NOT_RUN"
    assert results["multiplicity"] == "PASS"


def test_criteria_not_run_propagation() -> None:
    results = build_criterion_results(
        long_verdict="NOT_RUN", short_verdict="QUALIFIED", stability_recorded=False
    )
    assert results["oos"] == "NOT_RUN"
    assert results["robustness"] == "NOT_RUN"
    assert results["multiplicity"] == "NOT_RUN"
