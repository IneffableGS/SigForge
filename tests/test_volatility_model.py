"""HAR volatility model: point-in-time features, fit, walk-forward without look-ahead, metrics."""

from __future__ import annotations

import numpy as np

from sigforge.layer2_forecast.volatility import (
    DAY_H,
    MONTH_H,
    diebold_mariano,
    evaluate,
    features_at,
    fit,
    log_returns,
    qlike,
    target_at,
    walk_forward,
)


def _garch_like_closes(n: int, seed: int = 0) -> list[float]:
    """Persistent volatility regimes, so trailing volatility carries information."""
    rng = np.random.default_rng(seed)
    vol = np.exp(np.cumsum(rng.normal(0, 0.02, n)) * 0.5 - 5.0)
    returns = rng.normal(0, 1, n) * vol
    return list(100 * np.exp(np.cumsum(returns)))


def test_features_and_target_respect_time() -> None:
    r = log_returns(_garch_like_closes(2000))
    assert features_at(r, MONTH_H - 1) is None
    x = features_at(r, 800)
    assert x is not None and x.shape == (3,)
    # the day feature uses only r[776:800]
    assert np.isclose(np.exp(x[0]), np.sum(r[776:800] ** 2))
    assert np.isclose(np.exp(target_at(r, 800)), np.sum(r[800:824] ** 2))
    assert target_at(r, len(r) - 10) is None


def test_fit_recovers_a_linear_relation() -> None:
    rng = np.random.default_rng(1)
    xs = rng.normal(size=(500, 3))
    ys = 0.5 + xs @ np.array([0.4, 0.3, 0.2]) + rng.normal(0, 0.01, 500)
    model = fit(xs, ys)
    assert np.allclose(model.coef, [0.5, 0.4, 0.3, 0.2], atol=0.01)
    assert model.predict_vol(np.zeros(3)) > 0


def test_walk_forward_uses_only_past_targets_and_beats_naive_on_persistent_vol() -> None:
    closes = _garch_like_closes(24 * 400)
    points = walk_forward(closes)
    assert points and all(p.t >= MONTH_H for p in points)
    assert len({p.t for p in points}) == len(points)
    assert all(b.t - a.t >= DAY_H for a, b in zip(points, points[1:]))  # non-overlapping
    report = evaluate(points)
    assert report["n"] == len(points)
    assert report["mse_log_har"] < report["mse_log_naive"]


def test_losses() -> None:
    y = np.log(np.array([1.0, 2.0, 4.0]))
    assert qlike(y, y) == 0.0 and qlike(y, y + 0.5) > 0
    assert diebold_mariano(np.array([1.0, 1.0, 1.0]), np.array([1.0, 1.0, 1.0])) != diebold_mariano(
        np.array([0.0, 0.1, 0.2]), np.array([1.0, 1.1, 1.3]))
    assert evaluate([]) == {"n": 0}
