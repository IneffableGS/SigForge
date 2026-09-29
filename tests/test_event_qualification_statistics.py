"""EVQ-2 tests: directional event statistics and shared bootstrap reuse."""

from __future__ import annotations

import pytest

from sigforge.application.event_qualification_statistics import (
    compute_directional_stats,
    derive_event_seed,
)
from sigforge.layer7_evolution.alpha.claim_stats import (
    circular_block_bootstrap_means,
)


def _returns(n: int, mean: float) -> list[float]:
    base = [mean - 4.0, mean - 1.0, mean + 1.0, mean + 4.0]
    return [base[i % 4] for i in range(n)]


def _kwargs(**over: object) -> dict:
    args: dict = {
        "direction": "long",
        "gross_returns_bps": _returns(60, 25.0),
        "cost_bps": 17.0,
        "cost_provenance": "evidence_pipeline.conservative_tca",
        "min_n": 50,
        "bootstrap_r": 2000,
        "seed": 7,
    }
    args.update(over)
    return args


def test_positive_edge_records_gates() -> None:
    stats = compute_directional_stats(**_kwargs())
    assert stats.n == 60
    assert stats.sample_sufficient is True
    assert stats.gross_mean_bps == pytest.approx(25.0)
    assert stats.net_edge_bps == pytest.approx(25.0 - 17.0)
    assert stats.ci_low_bps is not None and stats.ci_high_bps is not None
    assert stats.ci_low_bps <= stats.net_edge_bps <= stats.ci_high_bps


def test_deterministic_same_inputs() -> None:
    first = compute_directional_stats(**_kwargs())
    second = compute_directional_stats(**_kwargs())
    assert first == second


def test_shared_core_consistency() -> None:
    import numpy as np

    values = _returns(60, 25.0)
    means = circular_block_bootstrap_means(values, r=2000, seed=7)
    stats = compute_directional_stats(**_kwargs())
    assert stats.ci_low_bps == pytest.approx(float(np.quantile(means, 0.025)) - 17.0)
    assert stats.ci_high_bps == pytest.approx(float(np.quantile(means, 0.975)) - 17.0)


def test_small_n_insufficient_but_descriptive() -> None:
    stats = compute_directional_stats(**_kwargs(gross_returns_bps=_returns(5, 40.0)))
    assert stats.n == 5
    assert stats.sample_sufficient is False
    assert stats.net_edge_bps == pytest.approx(39.2 - 17.0)
    assert stats.ci_low_bps is not None


def test_n1_no_ci() -> None:
    stats = compute_directional_stats(**_kwargs(gross_returns_bps=[30.0]))
    assert stats.sample_sufficient is False
    assert stats.gross_mean_bps == pytest.approx(30.0)
    assert stats.ci_low_bps is None and stats.ci_high_bps is None


def test_empty_series() -> None:
    stats = compute_directional_stats(**_kwargs(gross_returns_bps=[]))
    assert stats.n == 0
    assert stats.sample_sufficient is False
    assert stats.gross_mean_bps is None and stats.net_edge_bps is None
    assert stats.ci_low_bps is None


def test_negative_edge_recorded() -> None:
    stats = compute_directional_stats(**_kwargs(gross_returns_bps=_returns(60, 5.0)))
    assert stats.sample_sufficient is True
    assert stats.net_edge_bps == pytest.approx(5.0 - 17.0)


def test_no_verdict_in_stats() -> None:
    assert not hasattr(compute_directional_stats(**_kwargs()), "verdict")


def test_stability_diagnostic_only() -> None:
    stats = compute_directional_stats(**_kwargs())
    diag = stats.stability_diagnostic
    assert diag["status"] == "diagnostic_only" and diag["blocking"] is False
    assert diag["first_half_n"] == 30 and diag["second_half_n"] == 30


def test_stability_unavailable_small_n() -> None:
    stats = compute_directional_stats(**_kwargs(gross_returns_bps=[30.0]))
    assert stats.stability_diagnostic["status"] == "unavailable"


def test_regime_unavailable_by_default() -> None:
    assert (
        compute_directional_stats(**_kwargs()).regime_diagnostic["status"]
        == "unavailable"
    )


def test_regime_counts_recorded() -> None:
    tags = ["trending"] * 40 + ["ranging"] * 20
    stats = compute_directional_stats(**_kwargs(regime_tags=tags))
    assert stats.regime_diagnostic["status"] == "diagnostic_only"
    assert stats.regime_diagnostic["counts"] == {"trending": 40, "ranging": 20}


def test_derive_event_seed_canonical() -> None:
    assert derive_event_seed("a", "b") == derive_event_seed("a", "b")
    assert derive_event_seed("a", "b") != derive_event_seed("a", "c")
    with pytest.raises(Exception, match="EVENT_SEED_PART"):
        derive_event_seed()


@pytest.mark.parametrize(
    "key,bad,reason",
    [
        ("direction", "up", "EVENT_DIRECTION_INVALID"),
        ("direction", "LONG", "EVENT_DIRECTION_INVALID"),
        ("gross_returns_bps", None, "EVENT_RETURNS_INVALID"),
        ("gross_returns_bps", "x", "EVENT_RETURNS_INVALID"),
        ("gross_returns_bps", [1.0, float("nan")], "EVENT_RETURNS_INVALID"),
        ("gross_returns_bps", [1.0, float("inf")], "EVENT_RETURNS_INVALID"),
        ("gross_returns_bps", [1.0, "2"], "EVENT_RETURNS_INVALID"),
        ("gross_returns_bps", [1.0, True], "EVENT_RETURNS_INVALID"),
        ("cost_bps", 0.0, "EVENT_COST_INVALID"),
        ("cost_bps", -3.0, "EVENT_COST_INVALID"),
        ("cost_bps", float("nan"), "EVENT_COST_INVALID"),
        ("cost_bps", "17", "EVENT_COST_INVALID"),
        ("cost_provenance", "", "EVENT_COST_PROVENANCE_MISSING"),
        ("min_n", 0, "EVENT_SAMPLE_THRESHOLD_INVALID"),
        ("min_n", "50", "EVENT_SAMPLE_THRESHOLD_INVALID"),
        ("min_n", True, "EVENT_SAMPLE_THRESHOLD_INVALID"),
        ("bootstrap_r", 0, "EVENT_BOOTSTRAP_CONFIG_INVALID"),
        ("bootstrap_r", "2000", "EVENT_BOOTSTRAP_CONFIG_INVALID"),
        ("seed", None, "EVENT_BOOTSTRAP_CONFIG_INVALID"),
        ("seed", "7", "EVENT_BOOTSTRAP_CONFIG_INVALID"),
        ("seed", True, "EVENT_BOOTSTRAP_CONFIG_INVALID"),
        ("regime_tags", ["a", "b"], "EVENT_REGIME_INVALID"),
        ("regime_tags", "trending", "EVENT_REGIME_INVALID"),
    ],
)
def test_fail_closed(key: str, bad: object, reason: str) -> None:
    with pytest.raises(Exception, match=reason):
        compute_directional_stats(**_kwargs(**{key: bad}))
