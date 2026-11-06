"""Maker-first execution cost study (EXEC-MAKER-FIRST-1105, HG-EXEC-INFRA-1105 step 1d): the per-sample
policy costs, the sample filter and the fixed decision rule of the spec."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

from sigforge.application.quote_fill_model import FeeSchedule, Quote

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "config/research/execution/2026-11-05-maker-first-cost.json"
FEES = FeeSchedule(maker_bps=2.0, taker_bps=5.0)


def _study():
    spec = importlib.util.spec_from_file_location("maker_first_cost", ROOT / "scripts/research/maker_first_cost.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _series(start, end, *, bid=99.9, ask=100.1, low=None, high=None, overrides=None):
    """One quote per second; ``overrides`` = {second: dict(bid=, ask=, low=, high=)}."""
    out = []
    for s in range(start, end + 1):
        row = {"bid": bid, "ask": ask, "low": low, "high": high, **(overrides or {}).get(s, {})}
        out.append(Quote(ts_s=s, bid=row["bid"], bid_qty=1e9, ask=row["ask"], ask_qty=1e9, high=row["high"],
                         low=row["low"]))
    return out


def test_a_market_buy_costs_the_half_spread_plus_the_taker_fee():
    m = _study()
    costs = m.sample_costs(_series(90, 500), decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES,
                           latency_s=1, rule="strict")
    assert costs["TAKER"] == pytest.approx(15.0)  # (100.1 - 100) / 100 = 10 bps + 5


def test_a_resting_buy_filled_by_a_trade_through_earns_the_half_spread_minus_the_maker_fee():
    m = _study()
    quotes = _series(90, 500, overrides={105: {"low": 99.8}})
    costs = m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES, latency_s=1,
                           rule="strict")
    assert costs["MAKER_FIRST_10"] == pytest.approx(-8.0)  # (99.9 - 100) / 100 = -10 bps + 2


def test_an_unfilled_resting_order_falls_back_to_a_market_order_at_the_later_ask():
    m = _study()
    # the price runs away: from second 105 the book is 100.2 / 100.4 and nothing trades down to 99.9
    quotes = _series(90, 500, overrides={s: {"bid": 100.2, "ask": 100.4} for s in range(105, 501)})
    costs = m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES, latency_s=1,
                           rule="strict")
    assert costs["MAKER_FIRST_10"] == pytest.approx(45.0)  # market at 100.4 one second after the 10 s ttl + 5


def test_a_sell_is_costed_with_mirrored_signs():
    m = _study()
    quotes = _series(90, 500, overrides={103: {"high": 100.2}})
    costs = m.sample_costs(quotes, decision_s=100, side="sell", notional=100.0, ttls=(10,), fees=FEES, latency_s=1,
                           rule="strict")
    assert costs["TAKER"] == pytest.approx(15.0) and costs["MAKER_FIRST_10"] == pytest.approx(-8.0)


def test_an_equal_print_fills_only_under_the_optimistic_rule():
    m = _study()
    quotes = _series(90, 500, overrides={105: {"low": 99.9}})
    strict = m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES, latency_s=1,
                            rule="strict")
    optimistic = m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES,
                                latency_s=1, rule="optimistic")
    assert strict["MAKER_FIRST_10"] == pytest.approx(15.0)  # unfilled -> market at 100.1 + 5
    assert optimistic["MAKER_FIRST_10"] == pytest.approx(-8.0)


def test_a_gap_in_the_quotes_drops_the_sample_for_every_policy():
    m = _study()
    quotes = [q for q in _series(90, 500) if not 200 <= q.ts_s <= 204]  # a 5 s hole inside the 300 s window
    assert m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10, 300), fees=FEES,
                          latency_s=1, rule="strict") is None


def test_a_market_order_beyond_the_top_of_book_drops_the_sample():
    m = _study()
    quotes = [Quote(ts_s=q.ts_s, bid=q.bid, bid_qty=0.1, ask=q.ask, ask_qty=0.1, high=q.high, low=q.low)
              for q in _series(90, 500)]  # 0.1 at the touch < 1 unit of 100 USDT
    assert m.sample_costs(quotes, decision_s=100, side="buy", notional=100.0, ttls=(10,), fees=FEES, latency_s=1,
                          rule="strict") is None


def test_the_decision_rule_needs_the_whole_interval_below_zero():
    m = _study()
    assert m.verdict(-3.0, -0.5) == "MEASURABLE_SAVING"
    assert m.verdict(-3.0, 0.2) == "NO_MEASURABLE_SAVING"


def test_a_run_reads_the_spec_and_records_its_hash(tmp_path):
    m = _study()
    db = tmp_path / "stream_1s.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE stream_1s (symbol TEXT NOT NULL, ts_s INTEGER NOT NULL, bid REAL, bid_qty REAL, "
                     "ask REAL, ask_qty REAL, buy_qty REAL NOT NULL, sell_qty REAL NOT NULL, trades INTEGER NOT NULL, "
                     "high REAL, low REAL, PRIMARY KEY (symbol, ts_s))")
        for s in range(0, 7300):
            low = 99.8 if s % 7 == 0 else None
            conn.execute("INSERT INTO stream_1s VALUES ('SOLUSDT', ?, 99.9, 1e9, 100.1, 1e9, 0, 0, 1, NULL, ?)", (s, low))
    out = tmp_path / "result.json"
    assert m.main(["--spec", str(SPEC), "--db", str(db), "--out", str(out)]) == 0
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["spec_sha256"] == hashlib.sha256(SPEC.read_bytes()).hexdigest()
    cell = result["classes"]["A_any_time"]["strict"]["MAKER_FIRST_10"]
    assert cell["samples"] > 0 and set(cell) >= {"mean_diff_bps", "ci_low_bps", "ci_high_bps", "verdict",
                                                 "fill_rate", "decision_times"}
    assert result["step_2_cost_condition"] in (True, False)
