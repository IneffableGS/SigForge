"""P0-D Step B: risk-based sizing tests incl. decimal-fraction magnitude (TDD)."""

from __future__ import annotations

from types import SimpleNamespace

from sigforge.layer4_decision.sizing import estimate_volatility_pct, risk_based_size


def _limits(max_position_pct: float = 0.08, risk_per_trade_pct: float = 0.015):
    return SimpleNamespace(
        max_position_pct=max_position_pct,
        max_risk_per_trade_pct=risk_per_trade_pct,
    )


def test_bounds_respected() -> None:
    limits = _limits()
    size = risk_based_size(
        risk_limits=limits,
        volatility_pct=0.01,
        stop_loss_pct=0.01,
        confidence=1.0,
    )
    assert 0.01 <= size.size_pct_equity <= 0.08


def test_volatility_scales_down() -> None:
    low_vol = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.02, stop_loss_pct=0.02, confidence=1.0
    )
    high_vol = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.06, stop_loss_pct=0.02, confidence=1.0
    )
    assert high_vol.size_pct_equity <= low_vol.size_pct_equity


def test_edge_tilt_only_positive_measured_edge() -> None:
    no_edge = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.30, stop_loss_pct=0.02, confidence=1.0
    )
    positive_edge = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.30, stop_loss_pct=0.02,
        confidence=1.0, edge_bps=100.0,
    )
    negative_edge = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.30, stop_loss_pct=0.02,
        confidence=1.0, edge_bps=-50.0,
    )
    assert positive_edge.size_pct_equity > no_edge.size_pct_equity
    assert negative_edge.size_pct_equity == no_edge.size_pct_equity  # never boost on negative
    assert no_edge.sizing_rationale["edge_tilt"] == 1.0


def test_fraction_scale_magnitude() -> None:
    """All rate inputs are decimal fractions (2% = 0.02), never percent-scale."""
    fraction = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.02, stop_loss_pct=0.02, confidence=1.0
    )
    wrong_scale = risk_based_size(
        risk_limits=_limits(), volatility_pct=2.0, stop_loss_pct=0.02, confidence=1.0
    )
    # fraction: base = 0.015/0.02 = 0.75 -> capped at 0.08
    assert fraction.size_pct_equity == 0.08
    assert wrong_scale.size_pct_equity != fraction.size_pct_equity
    assert fraction.sizing_rationale["volatility_pct"] == 0.02


def test_confidence_scales_before_cap() -> None:
    full = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.10, stop_loss_pct=0.02, confidence=1.0
    )
    half = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.10, stop_loss_pct=0.02, confidence=0.5
    )
    assert half.size_pct_equity < full.size_pct_equity


def test_rationale_fields_complete() -> None:
    verdict = risk_based_size(
        risk_limits=_limits(), volatility_pct=0.04, stop_loss_pct=0.02,
        confidence=0.8, edge_bps=50.0,
    )
    r = verdict.sizing_rationale
    assert r["method"] == "risk_budget_v0"
    for key in ("risk_per_trade_pct", "volatility_pct", "stop_loss_pct",
                "edge_bps", "hard_cap_pct", "size_pct_equity"):
        assert key in r
    assert verdict.risk_budget["risk_per_trade_pct"] == 0.015


def test_deterministic() -> None:
    kwargs = dict(
        risk_limits=_limits(), volatility_pct=0.04, stop_loss_pct=0.02,
        confidence=0.8, edge_bps=50.0,
    )
    assert risk_based_size(**kwargs) == risk_based_size(**kwargs)


def _bar(close: float):
    return SimpleNamespace(close=close)


def test_estimate_volatility_fraction() -> None:
    bars = [_bar(100.0 + i) for i in range(20)]  # ~1% drift per bar
    vol = estimate_volatility_pct(bars)
    assert 0.0 <= vol <= 0.5
    assert isinstance(vol, float)


def test_estimate_volatility_floor_and_default() -> None:
    flat = [_bar(100.0)] * 20
    assert estimate_volatility_pct(flat) == 0.01  # floor
    assert estimate_volatility_pct([_bar(100.0), _bar(101.0)]) == 0.02  # default
    assert estimate_volatility_pct([]) == 0.02
