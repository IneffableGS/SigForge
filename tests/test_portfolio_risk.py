"""Volatility-targeted sizing (owner 2026-11-06: "可以改为按目标波动率配仓"): a book is scaled so its ex-ante
annual volatility is a target fraction of equity, estimated from the closes before the rebalance day with
the larger of a 28-day sample estimate and a RiskMetrics EWMA (de-risks fast, re-risks slowly), never above
the gross cap."""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pytest

from sigforge.layer2_factor import portfolio_risk as pr

DAY = date(2026, 11, 9)


def _closes(daily_returns, end=DAY - timedelta(days=1)):
    n = len(daily_returns)
    price, out = 100.0, {}
    first = end - timedelta(days=n)
    out[first.isoformat()] = price
    for k, r in enumerate(daily_returns, start=1):
        price *= math.exp(r)
        out[(first + timedelta(days=k)).isoformat()] = price
    return out


def test_ex_ante_vol_of_a_single_position_is_its_annualized_daily_vol():
    rng = np.random.default_rng(1)
    r = list(rng.normal(0, 0.03, 60))
    vol = pr.ex_ante_annual_vol({"AUSDT": 1.0}, {"AUSDT": _closes(r)}, DAY)
    sample = float(np.std(r[-28:], ddof=1)) * math.sqrt(365)
    assert vol >= sample - 1e-12  # the larger of the sample and the EWMA estimate
    assert vol == pytest.approx(max(sample, pr.ewma_annual_vol(r)), rel=1e-9)


def test_offsetting_positions_in_correlated_symbols_have_little_risk():
    rng = np.random.default_rng(2)
    common = rng.normal(0, 0.04, 60)
    a, b = common + rng.normal(0, 0.002, 60), common + rng.normal(0, 0.002, 60)
    closes = {"AUSDT": _closes(list(a)), "BUSDT": _closes(list(b))}
    hedged = pr.ex_ante_annual_vol({"AUSDT": 1.0, "BUSDT": -1.0}, closes, DAY)
    stacked = pr.ex_ante_annual_vol({"AUSDT": 1.0, "BUSDT": 1.0}, closes, DAY)
    assert hedged < 0.1 * stacked


def test_the_scale_meets_the_target_and_never_exceeds_the_cap():
    rng = np.random.default_rng(3)
    closes = {"AUSDT": _closes(list(rng.normal(0, 0.05, 60)))}
    notional = {"AUSDT": 200.0}  # USDT
    k = pr.vol_target_scale(notional, closes, DAY, equity=120.0, target_annual_vol=0.25)
    assert 0 < k < 1
    scaled_vol = pr.ex_ante_annual_vol({"AUSDT": 200.0 * k}, closes, DAY)  # in USDT per year
    assert scaled_vol == pytest.approx(0.25 * 120.0, rel=1e-9)
    calm = {"AUSDT": _closes(list(rng.normal(0, 0.001, 60)))}
    assert pr.vol_target_scale(notional, calm, DAY, equity=120.0, target_annual_vol=0.25) == 1.0  # capped


def test_missing_history_gives_no_scale_rather_than_a_guess():
    closes = {"AUSDT": _closes([0.01, -0.01] * 5)}  # 10 days: too short for the 28-day window
    assert pr.vol_target_scale({"AUSDT": 100.0}, closes, DAY, equity=120.0, target_annual_vol=0.25) is None


def test_a_rebalance_reads_nothing_from_the_rebalance_day_on():
    rng = np.random.default_rng(4)
    closes = {"AUSDT": _closes(list(rng.normal(0, 0.03, 60)))}
    before = pr.ex_ante_annual_vol({"AUSDT": 1.0}, closes, DAY)
    closes["AUSDT"][DAY.isoformat()] = 1.0  # a crash on the rebalance day itself
    assert pr.ex_ante_annual_vol({"AUSDT": 1.0}, closes, DAY) == before


def test_a_risk_multiplier_scales_the_estimate_for_risk_the_daily_covariance_misses():
    rng = np.random.default_rng(5)
    closes = {"AUSDT": _closes(list(rng.normal(0, 0.05, 60)))}
    plain = pr.vol_target_scale({"AUSDT": 200.0}, closes, DAY, equity=120.0, target_annual_vol=0.25)
    damped = pr.vol_target_scale({"AUSDT": 200.0}, closes, DAY, equity=120.0, target_annual_vol=0.25,
                                 risk_multiplier=1.8)
    assert damped == pytest.approx(plain / 1.8)
