from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.measured_edge import resolve_measured_edge
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _record(**over):
    payload = {
        "hypothesis_id": "ob_alpha_v1",
        "measurement_source": "measured",
        "sample_n": 20,
        "window_returns": [0.00125] * 20,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": iso_before(days=5),
        "direction": "long",
        "horizon": 6,
    }
    payload.update(over)
    return payload


def test_direction_and_horizon_are_preserved():
    edge = resolve_measured_edge(
        _record(),
        hypothesis_id="ob_alpha_v1",
        min_edge_bps=8.0,
        require_direction=True,
        require_horizon=True,
    )
    assert edge is not None
    assert edge.direction == "long"
    assert edge.horizon == 6


def test_missing_direction_fails_closed_when_required():
    edge = resolve_measured_edge(
        _record(direction=None),
        hypothesis_id="ob_alpha_v1",
        require_direction=True,
    )
    assert edge is None


def test_missing_horizon_fails_closed_when_required():
    edge = resolve_measured_edge(
        _record(horizon=None),
        hypothesis_id="ob_alpha_v1",
        require_horizon=True,
    )
    assert edge is None
