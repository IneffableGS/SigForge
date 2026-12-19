"""Synthetic return paths only. These tests do not validate economic performance."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.research.risk_dependence import dependence_snapshot
from sigforge.layer7_evolution.research.tail_risk import HOUR_MS, ewma_residuals


def snapshot(r, *, step=HOUR_MS, as_of=None, threshold=.85, available=None, times=None, version="a"):
    n = len(r["B"])
    t = np.arange(1, n+1) * step if times is None else times
    return dependence_snapshot(
        r, benchmark="B", step_ms=step, data_version=version, min_abs_correlation=threshold,
        as_of_ms=n*step if as_of is None else as_of, event_time_ms=t,
        available_at_ms=t if available is None else available,
    )


@pytest.mark.parametrize("step", (HOUR_MS, 4*HOUR_MS))
def test_matrix_matches_independent_recursion_and_scalar_scales(step):
    r = np.random.default_rng(617).normal(0, .01, (97, 3))
    v = snapshot(dict(zip("ABC", r.T, strict=True)), step=step)
    centered = r[:20] - r[:20].mean(axis=0)
    matrix = centered.T @ centered / 19
    for row in r[20:]:
        matrix = .94 * matrix + .06 * np.outer(row, row)
    assert v.symbols == ("A", "B", "C") and v.n == 97 and v.step_ms == step
    np.testing.assert_allclose(v.covariance, matrix, atol=1e-14, rtol=1e-12)
    np.testing.assert_allclose(np.diag(v.covariance), [ewma_residuals(x)[1]**2 for x in r.T])
    assert min(np.linalg.eigvalsh(v.covariance)) >= -1e-14
    assert v.beta == pytest.approx(tuple(matrix[:, 1]/matrix[1, 1]))
    assert v.beta[1] == 1.
    assert v.as_of_ms == v.end_ms == 97 * step


def test_signed_absolute_edges_transitive_groups_and_no_tail_claim():
    # Orthogonal signs. A versus B and C versus B are .8 in absolute value,
    # while A versus C is -.28. D is independent in the sample.
    x = np.tile([.01, -.01, .01, -.01], 5)
    y = np.tile([.01, .01, -.01, -.01], 5)
    z = np.tile([.01, -.01, -.01, .01], 5)
    r = {"C": -.8*x + .6*y, "B": x, "D": z, "A": .8*x + .6*y}
    v = snapshot(r, threshold=.78)
    assert v.groups == (("A", "B", "C"), ("D",))
    assert [(a, b) for a, b, _ in v.edges] == [("A", "B"), ("B", "C")]
    assert [c for _, _, c in v.edges] == pytest.approx([.8, -.8])
    assert v.correlation[0][2] == pytest.approx(-.28)
    assert v == snapshot(dict(reversed(r.items())), threshold=.78)
    assert v.data_sha256 != snapshot(r, threshold=.85).data_sha256
    assert v.data_sha256 != snapshot(r, threshold=.78, version="b").data_sha256
    assert v.tail_dependence is None and not v.authorizes_orders


def test_prefix_invariance_and_common_latest_availability():
    x = np.random.default_rng(758).normal(0, .01, 50)
    for n in range(20, 50):
        a = snapshot({"B": x[:n], "A": -2*x[:n]})
        altered = x.copy()
        altered[n:] = np.nan
        b = snapshot({"A": -2*altered, "B": x}, as_of=n*HOUR_MS)
        assert a == b
        assert b.beta == pytest.approx((-2., 1.))
    t = np.arange(1, 51)*HOUR_MS
    with pytest.raises(ValueError, match="UNAVAILABLE"):
        snapshot({"B": x, "A": x}, available=t+1)
    with pytest.raises(ValueError):
        snapshot({"B": x, "A": x}, times=np.where(t == 4*HOUR_MS, 3*HOUR_MS, t))


@pytest.mark.parametrize("case", ("short", "flat", "bad_start", "misaligned", "missing",
                                  "off_grid", "no_version", "nonfinite", "unbounded", "zero_threshold"))
def test_no_fabricated_beta_or_silent_repair(case):
    x = np.linspace(-.1, .1, 21)
    r = {"A": x.copy(), "B": x.copy()}
    kw = {}
    if case == "short":
        kw["as_of"] = 19*HOUR_MS
    if case == "flat":
        r["B"][:] = 0
    if case == "bad_start":
        r["A"][:20] = .03
    if case == "misaligned":
        r["A"] = x[:20]
    if case == "missing":
        del r["A"]
    if case == "off_grid":
        kw["step"] = HOUR_MS//4
    if case == "no_version":
        kw["version"] = ""
    if case == "nonfinite":
        r["A"][-1] = np.nan
    if case == "unbounded":
        kw["threshold"] = 1.1
    if case == "zero_threshold":
        kw["threshold"] = 0.
    with pytest.raises(ValueError):
        snapshot(r, **kw)
