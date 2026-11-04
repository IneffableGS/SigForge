"""Exploratory factor screen (HG-EVOLVE-1103 D2): card statistics, degenerate guard, accounting."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary
from sigforge.layer7_evolution.research.factor_screen import (
    STATUS_INSUFFICIENT,
    STATUS_OK,
    record_screen,
    screen_factor,
)

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
SYMS = [f"S{i}" for i in range(10)]


def _stamps(n: int) -> list[str]:
    return [(T0 + timedelta(hours=4 * i)).isoformat() for i in range(n)]


def _forwards(n: int, seed: int = 1) -> dict[str, dict[str, float]]:
    rng = random.Random(seed)
    return {ts: {s: rng.gauss(0, 0.02) for s in SYMS} for ts in _stamps(n)}


def test_a_factor_equal_to_the_forward_return_ranks_perfectly() -> None:
    fwd = _forwards(60)
    card = screen_factor(fwd, fwd, direction="long", cost_bps=17.0, block_size=6)
    assert card["status"] == STATUS_OK and card["n_periods"] == 60
    assert card["rank_ic_mean"] == pytest.approx(1.0) and card["direction_rank_ic_mean"] == pytest.approx(1.0)
    assert card["gross_bps"] > 100
    short = screen_factor(fwd, fwd, direction="short", cost_bps=17.0, block_size=6)
    assert short["gross_bps"] == pytest.approx(-card["gross_bps"])
    assert short["direction_rank_ic_mean"] == pytest.approx(-1.0)


def test_a_constant_factor_is_insufficient() -> None:
    fwd = _forwards(60)
    constant = {ts: {s: 0.0001 for s in SYMS} for ts in fwd}
    card = screen_factor(constant, fwd, direction="long", cost_bps=17.0, block_size=6)
    assert card["status"] == STATUS_INSUFFICIENT and card["reason"] == "DEGENERATE_SIGNAL"
    assert card["degenerate_periods"] == 60 and "gross_bps" not in card


def test_turnover_scales_the_cost() -> None:
    fwd = _forwards(40)
    fixed_rank = {ts: {s: float(i) for i, s in enumerate(SYMS)} for ts in fwd}  # never changes -> one entry
    card = screen_factor(fixed_rank, fwd, direction="long", cost_bps=17.0, block_size=6)
    assert card["mean_turnover"] == pytest.approx(1 / 40)
    assert card["net_full_turnover_bps"] == pytest.approx(card["gross_bps"] - 34.0)
    assert card["net_turnover_scaled_bps"] == pytest.approx(card["gross_bps"] - 34.0 / 40)


def test_rebalancing_every_n_periods_holds_the_weights_in_between() -> None:
    # 07 DP-6: the cost wall is turnover; holding a portfolio for n periods cuts it to about 1/n.
    rng = random.Random(9)
    fwd = _forwards(60)
    noisy = {ts: {s: rng.gauss(0, 1) for s in SYMS} for ts in fwd}
    daily = screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6)
    weekly = screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, rebalance_every=6)
    assert weekly["rebalance_every"] == 6 and weekly["n_periods"] == daily["n_periods"]
    assert weekly["mean_turnover"] < daily["mean_turnover"] / 3
    # the first period's holdings decide the first six returns
    first = sorted(fwd)[0]
    six = sorted(fwd)[:6]
    w_long = sorted(SYMS, key=lambda s: noisy[first][s])[-3:]
    w_short = sorted(SYMS, key=lambda s: noisy[first][s])[:3]
    expected = sum(sum(fwd[t][s] for s in w_long) / 3 - sum(fwd[t][s] for s in w_short) / 3 for t in six) / 6
    held = screen_factor({t: noisy[t] for t in six}, fwd, direction="long", cost_bps=17.0, block_size=2,
                         rebalance_every=6, min_periods=6)
    assert held["gross_bps"] == pytest.approx(expected * 1e4)


def test_incremental_ic_removes_what_the_baseline_already_explains() -> None:
    rng = random.Random(5)
    fwd = _forwards(80)
    baseline = {ts: {s: rng.gauss(0, 1) for s in SYMS} for ts in fwd}
    copy = screen_factor(baseline, fwd, direction="long", cost_bps=17.0, block_size=6,
                         baselines={"base": baseline})
    assert copy["incremental_rank_ic_mean"] is None  # nothing left after removing the baseline
    informative = {ts: {s: fwd[ts][s] + rng.gauss(0, 0.02) for s in SYMS} for ts in fwd}
    card = screen_factor(informative, fwd, direction="long", cost_bps=17.0, block_size=6,
                         baselines={"base": baseline})
    assert card["incremental_rank_ic_mean"] == pytest.approx(card["rank_ic_mean"], abs=0.1)


def test_screen_spec_is_validated_and_fingerprinted(tmp_path: Path) -> None:
    # 07 DP-7: directions and the number of candidates are fixed in a file before the run.
    from sigforge.layer7_evolution.research.factor_screen import load_screen_spec

    good = {"batch_id": "DISCOVERY-B", "candidates": [
        {"factor": "vol_28d", "source": "pit_price", "universe": "pit_top20", "direction": "short",
         "rebalance_every": 7, "rationale": "low volatility"}]}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(good), encoding="utf-8")
    spec = load_screen_spec(path)
    assert spec["batch_id"] == "DISCOVERY-B" and len(spec["spec_sha256"]) == 64
    for bad in ({"direction": "up"}, {"source": "magic"}, {"rationale": ""}):
        path.write_text(json.dumps({**good, "candidates": [{**good["candidates"][0], **bad}]}), encoding="utf-8")
        with pytest.raises(ValueError):
            load_screen_spec(path)


def test_record_screen_counts_every_attempt_without_formal_names(tmp_path: Path) -> None:
    fwd = _forwards(40)
    card = screen_factor(fwd, fwd, direction="long", cost_bps=17.0, block_size=6)
    ledger = tmp_path / "discovery" / "ledger.jsonl"
    record_screen(card, ledger, unit_id="DISCOVERY-TEST", description="perfect factor", parameters={"tf": "4h"})
    record_screen(card, ledger, unit_id="DISCOVERY-TEST", description="again", parameters={"tf": "4h"})
    assert exploration_summary(ledger)["tests_conducted"] == 2
    row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert row["exploratory_stat"]["stat_kind"] == "EXPLORATORY"
    assert row["outcome"] == "RECORDED"


def test_inverse_vol_weighting_needs_a_risk_panel_and_reduces_to_equal_weights_at_equal_risk() -> None:
    rng = random.Random(4)
    fwd = _forwards(60)
    noisy = {ts: {s: rng.gauss(0, 1) for s in SYMS} for ts in fwd}
    flat_risk = {ts: {s: 0.03 for s in SYMS} for ts in fwd}
    equal = screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, rebalance_every=6)
    balanced = screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, rebalance_every=6,
                             weighting="inverse_vol", risk=flat_risk)
    assert balanced["weighting"] == "inverse_vol"
    assert balanced["gross_bps"] == pytest.approx(equal["gross_bps"])
    assert balanced["mean_turnover"] == pytest.approx(equal["mean_turnover"])
    skewed = {ts: {s: 0.01 * (1 + i) for i, s in enumerate(SYMS)} for ts in fwd}
    assert screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, weighting="inverse_vol",
                         risk=skewed)["gross_bps"] != pytest.approx(equal["gross_bps"])
    with pytest.raises(ValueError):
        screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, weighting="inverse_vol")
    with pytest.raises(ValueError):
        screen_factor(noisy, fwd, direction="long", cost_bps=17.0, block_size=6, weighting="cap")


def test_screen_spec_rejects_an_unknown_weighting(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.research.factor_screen import load_screen_spec

    cand = {"factor": "vol_28d", "source": "pit_price", "universe": "pit_top20", "direction": "short",
            "rebalance_every": 7, "rationale": "low volatility, risk balanced", "weighting": "inverse_vol"}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"batch_id": "B", "candidates": [cand]}), encoding="utf-8")
    assert load_screen_spec(path)["candidates"][0]["weighting"] == "inverse_vol"
    for bad in ({"weighting": "cap"}, {"weighting": "inverse_vol", "source": "vision", "universe": "v2"}):
        path.write_text(json.dumps({"batch_id": "B", "candidates": [{**cand, **bad}]}), encoding="utf-8")
        with pytest.raises(ValueError):
            load_screen_spec(path)
