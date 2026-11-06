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


# 2026-11-04: the first screen on the crypto 20 index panels (CHG-2026-11-013).

def _index_spec(tmp_path, **override):
    import json as _json

    cand = {"factor": "size_qv90", "source": "index_panel", "universe": "index20", "panel": "1w",
            "direction": "short", "rebalance_every": 1, "rationale": "size: hold the smallest"}
    cand.update(override)
    spec = {"batch_id": "DISCOVERY-TEST", "declared_at": "2026-11-04", "discovery_end": "2027-01-01T00:00:00+00:00",
            "index_period": ["2026-01-01T00:00:00+00:00", "2026-12-31T00:00:00+00:00"],
            "cost_bps_round_trip": 17.0, "candidates": [cand]}
    path = tmp_path / "spec.json"
    path.write_text(_json.dumps(spec), encoding="utf-8")
    return path


def test_index_panel_specs_need_the_index_universe_and_a_panel(tmp_path):
    from sigforge.layer7_evolution.research.factor_screen import load_screen_spec

    assert load_screen_spec(_index_spec(tmp_path))["candidates"][0]["panel"] == "1w"
    with pytest.raises(ValueError):
        load_screen_spec(_index_spec(tmp_path, universe="v2"))
    with pytest.raises(ValueError):
        load_screen_spec(_index_spec(tmp_path, panel="4h"))


def test_runner_screens_an_index_panel_and_records_the_trial(tmp_path):
    import importlib.util
    import json as _json
    from datetime import datetime, timedelta, timezone
    from pathlib import Path as _Path

    import numpy as np

    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary

    rng = np.random.default_rng(0)
    db = tmp_path / "research" / "crypto_index" / "factor_panel_index20_1w.db"
    db.parent.mkdir(parents=True)
    factor_rows, forward_rows = [], []
    start = datetime(2026, 1, 5, tzinfo=timezone.utc)
    for k in range(40):
        ts = (start + timedelta(days=7 * k)).isoformat()
        for i in range(8):
            sym = f"S{i}/USDT"
            for fid in ("size_qv90", "ret_1d", "vol_28d"):
                factor_rows.append((ts, "binance", sym, fid, float(rng.normal()), "slow"))
            forward_rows.append((ts, "binance", sym, "1w", float(rng.normal(0, 0.05))))
    FactorPanelStore(db).upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)

    root = _Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("factor_screen_run", root / "scripts/research/factor_screen_run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.main(["--spec", str(_index_spec(tmp_path)), "--data-dir", str(tmp_path)]) == 0
    assert exploration_summary(tmp_path / "research" / "discovery" / "exploration_ledger.jsonl")["tests_conducted"] == 1
    report = _json.loads((tmp_path / "research" / "factor_screen_discovery-test.json").read_text(encoding="utf-8"))
    assert report["results"][0]["status"] == "OK" and report["results"][0]["n_periods"] == 40


# 2026-11-04: weekly derivative screens read a week of metrics (two-stage batch 2 discovery).

def test_vision_candidates_may_declare_the_signal_window(tmp_path):
    from sigforge.layer7_evolution.research.factor_screen import load_screen_spec

    cand = {"factor": "vis_taker_ratio", "source": "vision", "universe": "v2", "direction": "short",
            "rebalance_every": 7, "window_hours": 168, "rationale": "fade a week of aggressive buying"}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"batch_id": "B", "candidates": [cand]}), encoding="utf-8")
    assert load_screen_spec(path)["candidates"][0]["window_hours"] == 168
    for bad in ({"window_hours": 0}, {"window_hours": 2.5},
                {"window_hours": 168, "source": "pit_price", "universe": "pit_top20", "factor": "vol_28d"}):
        path.write_text(json.dumps({"batch_id": "B", "candidates": [{**cand, **bad}]}), encoding="utf-8")
        with pytest.raises(ValueError):
            load_screen_spec(path)


# 2026-11-05: the research universe panels (HG-UNIVERSE-DISCOVERY-1105, weekly discovery).

def _research_spec(tmp_path, **override):
    cand = {"factor": "funding_7d", "source": "research_panel", "universe": "u100", "panel": "1w",
            "direction": "short", "rebalance_every": 1, "library_entry": "FUNDING-7D-1W", "quarter": "2026Q2",
            "period": ["2026-01-05T00:00:00+00:00", "2027-01-01T00:00:00+00:00"], "rationale": "fade expensive longs"}
    cand.update(override)
    spec = {"batch_id": "DISCOVERY-WEEKLY-TEST", "declared_at": "2026-11-05", "discovery_end": "2027-01-01T00:00:00+00:00",
            "cost_bps_round_trip": 17.0, "candidates": [cand]}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_research_panel_specs_need_the_research_universe_a_panel_and_a_period(tmp_path):
    from sigforge.layer7_evolution.research.factor_screen import load_screen_spec

    assert load_screen_spec(_research_spec(tmp_path))["candidates"][0]["universe"] == "u100"
    for bad in ({"universe": "index20"}, {"panel": "4h"}, {"period": None},
                {"period": ["2027-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"]},
                {"source": "index_panel"}):
        with pytest.raises(ValueError):
            load_screen_spec(_research_spec(tmp_path, **bad))


def test_runner_screens_a_research_panel_inside_the_declared_period(tmp_path):
    import importlib.util
    from datetime import datetime, timedelta, timezone
    from pathlib import Path as _Path

    import numpy as np

    from sigforge.layer2_factor.store import FactorPanelStore

    rng = np.random.default_rng(1)
    db = tmp_path / "research" / "universe100" / "factor_panel_u100_1w.db"
    db.parent.mkdir(parents=True)
    factor_rows, forward_rows = [], []
    start = datetime(2025, 12, 1, tzinfo=timezone.utc)
    for k in range(45):  # 2025-12-01 .. ; the declared period starts 2026-01-05 (5 weeks later)
        ts = (start + timedelta(days=7 * k)).isoformat()
        for i in range(12):
            sym = f"S{i}USDT"
            for fid in ("funding_7d", "ret_1d", "vol_28d", "size_qv90"):
                factor_rows.append((ts, "binance", sym, fid, float(rng.normal()), "slow"))
            forward_rows.append((ts, "binance", sym, "1w", float(rng.normal(0, 0.05))))
    FactorPanelStore(db).upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)

    root = _Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("factor_screen_run", root / "scripts/research/factor_screen_run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.main(["--spec", str(_research_spec(tmp_path)), "--data-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "research" / "factor_screen_discovery-weekly-test.json").read_text(encoding="utf-8"))
    card = report["results"][0]
    assert card["status"] == "OK" and card["n_periods"] == 40 and card["first_ts"] == "2026-01-05T00:00:00+00:00"
    assert card["leg_liquidity_usdt"] > 0
    ledger = (tmp_path / "research" / "discovery" / "exploration_ledger.jsonl").read_text(encoding="utf-8")
    assert json.loads(ledger.splitlines()[0])["parameters"]["library_entry"] == "FUNDING-7D-1W"
