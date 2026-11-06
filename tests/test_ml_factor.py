"""S5 machine-learning factor (CHG-2026-11-036): cross-sectional ranked features, a walk-forward fit that only
learns from labels complete before each retraining Monday, and the tradable 10-a-side book."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from sigforge.layer7_evolution.research import ml_factor as ml

MONDAY = date(2024, 6, 3)


def test_features_are_ranked_across_the_coins_of_each_monday():
    ranks = ml.cross_sectional_ranks({"A": 3.0, "B": 1.0, "C": 3.0, "D": None}, ["A", "B", "C", "D"])
    assert ranks["B"] == pytest.approx(1 / 3) and ranks["A"] == ranks["C"] == pytest.approx(5 / 6)
    assert ranks["D"] == 0.5  # unknown sits in the middle, it carries no information


def test_close_features_only_read_closes_up_to_the_sunday_before_the_monday():
    closes = {(MONDAY - timedelta(days=k)).isoformat(): 100.0 for k in range(1, 90)}
    closes[(MONDAY - timedelta(days=1)).isoformat()] = 120.0   # the Sunday close: +20% that day
    closes[MONDAY.isoformat()] = 1_000.0                         # Monday's own close is in the future
    f = ml.close_features(closes, MONDAY)
    assert f["ret_84d"] == pytest.approx(0.2) and f["max_ret_28d"] == pytest.approx(0.2)
    assert ml.close_features({}, MONDAY) == {"ret_84d": None, "max_ret_28d": None}


class _Recorder:
    """A model that remembers what it was trained on and scores by the first feature."""
    fits: list[int] = []

    def fit(self, x, y):
        _Recorder.fits.append(len(y))
        return self

    def predict(self, x):
        return np.asarray(x)[:, 0]


def _rows(n_weeks, n_syms=4):
    rows = {}
    for w in range(n_weeks):
        day = MONDAY + timedelta(weeks=w)
        x = np.arange(n_syms, dtype=float).reshape(-1, 1)
        rows[day] = {"symbols": [f"S{i}" for i in range(n_syms)], "X": x, "y": x[:, 0] / n_syms - 0.5}
    return rows


def test_each_retraining_only_learns_labels_complete_before_it():
    _Recorder.fits = []
    rows = _rows(10)
    scores, log = ml.walk_forward_scores(rows, make_model=_Recorder, first_training_week=MONDAY,
                                         oos_start=MONDAY + timedelta(weeks=4), oos_end=MONDAY + timedelta(weeks=9),
                                         retrain_every=3)
    # retrain on week 4: weeks 0-3 have complete labels (week 3's ends the Sunday before week 4); then on week 7
    assert [r["retrained_on"] for r in log] == [(MONDAY + timedelta(weeks=4)).isoformat(),
                                                 (MONDAY + timedelta(weeks=7)).isoformat()]
    assert _Recorder.fits == [4 * 4, 7 * 4] and [r["training_weeks"] for r in log] == [4, 7]
    assert sorted(scores) == [MONDAY + timedelta(weeks=k) for k in range(4, 10)]
    assert scores[MONDAY + timedelta(weeks=4)]["S3"] == 3.0


def test_a_linear_model_recovers_a_planted_cross_sectional_relation():
    from sklearn.linear_model import Ridge

    rng = np.random.default_rng(0)
    rows = {}
    for w in range(30):
        x = rng.random((40, 2))
        rows[MONDAY + timedelta(weeks=w)] = {"symbols": [f"S{i}" for i in range(40)], "X": x, "y": x[:, 1] - 0.5}
    scores, _ = ml.walk_forward_scores(rows, make_model=lambda: Ridge(alpha=1.0), first_training_week=MONDAY,
                                       oos_start=MONDAY + timedelta(weeks=20), oos_end=MONDAY + timedelta(weeks=29),
                                       retrain_every=5)
    day = MONDAY + timedelta(weeks=25)
    s = [scores[day][f"S{i}"] for i in range(40)]
    assert np.corrcoef(s, rows[day]["X"][:, 1])[0, 1] > 0.99


def test_the_book_is_ten_a_side_inverse_volatility_at_gross_one():
    scores = {f"S{i:02d}": float(i) for i in range(40)}
    vols = {s: (2.0 if s == "S39" else 1.0) for s in scores}
    w = ml.book_weights(scores, vols)
    longs, shorts = {s for s, v in w.items() if v > 0}, {s for s, v in w.items() if v < 0}
    assert longs == {f"S{i:02d}" for i in range(30, 40)} and shorts == {f"S{i:02d}" for i in range(10)}
    assert sum(abs(v) for v in w.values()) == pytest.approx(1.0)
    assert w["S39"] == pytest.approx(w["S38"] / 2)  # the more volatile coin carries half the notional
    assert ml.book_weights(dict(list(scores.items())[:29]), vols) == {}  # fewer than 30 eligible: nothing held


def _closes(path):
    """Daily closes from 40 days before MONDAY: a noisy flat history, then the given Sunday and next-Sunday closes."""
    out = {(MONDAY - timedelta(days=k)).isoformat(): 100.0 * (1.01 if k % 2 else 0.99) for k in range(2, 41)}
    out[(MONDAY - timedelta(days=1)).isoformat()] = path[0]
    out[(MONDAY + timedelta(days=6)).isoformat()] = path[1]
    return out


def test_feature_rows_rank_the_features_and_label_the_next_week_of_eligible_members():
    closes = {"AUSDT": _closes((100.0, 110.0)), "BUSDT": _closes((100.0, 100.0)), "CUSDT": _closes((100.0, 90.0)),
              "XUSDT": _closes((100.0, 200.0)),                                  # not a member that month
              "NUSDT": {(MONDAY - timedelta(days=1)).isoformat(): 1.0}}          # no volatility history
    members = {"2024-06": ["AUSDT", "BUSDT", "CUSDT", "NUSDT"]}
    values = {"ret_7d": {MONDAY: {"AUSDT": 0.3, "BUSDT": 0.1, "CUSDT": 0.2}}}
    rows = ml.feature_rows(members, values, closes, days=[MONDAY], features=["ret_7d", "ret_84d"])
    r = rows[MONDAY]
    assert r["symbols"] == ["AUSDT", "BUSDT", "CUSDT"]
    assert r["X"][:, 0].tolist() == pytest.approx([1.0, 1 / 3, 2 / 3])
    assert r["X"][:, 1].tolist() == [0.5, 0.5, 0.5]  # 84 days of closes are not there
    assert r["y"].tolist() == pytest.approx([1.0 - 0.5, 2 / 3 - 0.5, 1 / 3 - 0.5])
    assert r["ret"]["AUSDT"] == pytest.approx(0.1) and r["vol"]["AUSDT"] > 0
