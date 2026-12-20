"""No venue, price archive or user state is read by these accounting checks."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer7_evolution.research.historical_precision import (
    HistoricalPrecisionRecord, HistoricalPrecisionRegistry,
)
from sigforge.layer7_evolution.research.planned_risk import RiskBudget
from sigforge.layer7_evolution.research.shared_capital_portfolio import (
    AssetBarPanel, SharedPortfolioSpec, run_shared_capital_portfolio,
)
from sigforge.layer7_evolution.research.shared_events import OrderTerms, SharedExecution

H = 3_600_000
T = 1_728_000_000_000
A, B = "AAAUSDT", "BBBUSDT"


def sample(*, n=24, weight=0.02, multiplier=2, book="CS", fee=5, slip=0,
           step=H, symbols=(A, B), slots=(5, 6, 10, 18, 24)):
    ts = np.arange(n) * step + T
    spec = SharedPortfolioSpec(
        symbols, bar_hours=step / H, vol_window=3, fee_bps=fee, slippage_bps=slip,
        n_boot=25, max_volume_participation=0.1, require_historical_precision=True,
    )

    def panel(s):
        def col(x):
            return np.full(n, float(x))
        return AssetBarPanel(s, col(100), col(100), col(100), col(100), col(20_000))

    calendar = {s: [T + i * step for i in slots] for s in symbols}
    rates = {s: [(t, 0.001) for t in calendar[s]] for s in symbols}
    precision = HistoricalPrecisionRegistry(
        HistoricalPrecisionRecord(s, T, T + n * step, 0.01, 0.01, 0.01, 5, multiplier,
                                  "synthetic", "a" * 64) for s in symbols
    )
    signals = {s: np.zeros(n) for s in symbols}
    signals[A][3] = weight
    terms = {(T + 4 * step, A): OrderTerms(available_at_ms=T + 4 * step, score=1)}
    execution = SharedExecution(
        book=book, budget=RiskBudget(stress_loss=0.1, gap_fraction=0.001),
        terms=terms, marks={s: panel(s) for s in symbols},
        settlement_marks={s: [(t, 110.0) for t in calendar[s]] for s in symbols},
        settlement_available_at_ms={s: [(t, t) for t in calendar[s]] for s in symbols},
        status={s: ["TRADING"] * n for s in symbols},
        maintenance_fraction={s: 0.01 for s in symbols}, liquidation_fee_bps=50,
        contract_sha256="b" * 64, data_sha256="c" * 64,
    )
    return dict(timestamps_ms=ts, panels={s: panel(s) for s in symbols}, signals=signals,
                spec=spec, funding_rates=rates, settlement_calendar=calendar,
                precision_registry=precision, execution=execution)


def run(d):
    return run_shared_capital_portfolio(**d)


def edit(d, **changes):
    d["execution"] = replace(d["execution"], **changes)


def add(d, i, weight, symbol=A, **kwargs):
    d["signals"][symbol][i] = weight
    t = int(d["timestamps_ms"][i + 1])
    d["execution"].terms[t, symbol] = OrderTerms(available_at_ms=t, score=1.0, **kwargs)


@pytest.mark.parametrize("direction", [1, -1])
def test_exact_cashflows_and_terminal_boundary(direction):
    d = sample(weight=direction * 0.02)
    report = run(d)
    assert not report["authorizes_orders"]
    assert report["execution_timing"]["fill_basis"] == "DELAYED_OPEN_IOC"
    opened, closed = report["fills"]
    assert opened["decision_ts_ms"] == T + 4 * H < opened["fill_ts_ms"] == T + 5 * H
    assert opened["filled_qty"] == direction * 10
    assert closed["fill_ts_ms"] == report["end_ts_ms"] == T + 24 * H
    assert [f["settlement_ts_ms"] for f in report["funding_events"]] == [
        T + i * H for i in (6, 10, 18, 24)]
    assert all(f["cashflow_usdt"] == pytest.approx(-direction * 2.2)
               for f in report["funding_events"])
    expected = 100_000 - 2 - direction * 8.8
    assert report["summary"]["ending_equity"] == pytest.approx(expected)
    assert report["summary"]["total_return_2x_cost"] == pytest.approx((expected - 2) / 100_000 - 1)
    assert report["summary"]["total_fees_usdt"] == 2
    assert report["summary"]["total_slippage_usdt"] == 0
    assert report["summary"]["p_positive"] is None
    assert report["funding_diagnostics"]["observed_intervals_hours"] == [1, 4, 6, 8]
    assert len(report["artifact_sha256"]) == 64
    assert run(d)["artifact_sha256"] == report["artifact_sha256"]


def test_settle_before_exit_and_exact_zero_not_missing():
    d = sample()
    add(d, 4, 0)
    d["funding_rates"][A][1] = (T + 6 * H, 0.0)
    r = run(d)
    assert [f["fill_ts_ms"] for f in r["fills"]] == [T + 5 * H, T + 6 * H]
    assert r["funding_diagnostics"]["zero_rate_slots"] == 1
    assert len(r["funding_events"]) == 1
    assert r["funding_events"][0]["cashflow_usdt"] == 0
    assert r["summary"]["ending_equity"] == 99_998


def test_fee_and_tick_slippage_once_and_funding_pnl_reconcile():
    d = sample(slip=3.5)
    r = run(d)
    b, s = r["fills"]
    assert (b["fill_price"], s["fill_price"]) == pytest.approx((100.04, 99.96))
    qty = b["filled_qty"] * 2
    summary = r["summary"]
    assert summary["total_slippage_usdt"] == pytest.approx(qty * 0.08)
    assert summary["total_fees_usdt"] == pytest.approx(qty * 200 * 0.0005)
    assert summary["ending_equity"] == pytest.approx(
        100_000 - qty * (0.08 + 200 * 0.0005 + 0.44))
    assert sum(p["fee_usdt"] for p in r["periods"]) == pytest.approx(summary["total_fees_usdt"])
    assert abs(summary["reconciliation_usdt"]) < 1e-8


def test_prior_available_volume_caps_partial_fill_remainder_cancel_and_determinism():
    d = sample()
    d["panels"][A].volume[3] = 20  # capacity 2 base units = one contract
    r = run(d)
    assert r["fills"][0]["filled_qty"] == 1
    assert r["summary"]["partial_fills"] == 1
    assert "PARTIAL_CANCELLED" in [e["status"] for e in r["orders"]]
    d["panels"][A].volume[4:6] = 1e9
    d["funding_rates"][A][-1] = (T + 24 * H, 0.002)
    new = run(d)
    assert r["fills"][0] == new["fills"][0]
    assert r["periods"][:-1] == new["periods"][:-1]
    assert r["artifact_sha256"] != new["artifact_sha256"]
    assert run(sample(symbols=(B, A)))["fills"] == run(sample())["fills"]


def test_close_terms_missing_do_not_mean_liquidate_and_limits_do_not_chase():
    d = sample()
    add(d, 3, 0.02, limit=99)
    r = run(d)
    assert not r["fills"] and r["orders"][0]["status"] == "LIMIT_UNFILLED"
    add(d, 3, 0.02, stop=98, target=104)
    d["panels"][A].open[5] = d["panels"][A].high[5] = 105
    r = run(d)
    assert not r["fills"] and r["orders"][0]["status"] == "GAP_INVALID"


@pytest.mark.parametrize("side", [-1, 1])
def test_intra_stop_first_on_ambiguous_bar_and_gap_adverse(side):
    d = sample(book="INTRA", weight=0.02 * side)
    add(d, 3, 0.02 * side, stop=100 - side * 2, target=100 + side * 4)
    p = d["panels"][A]
    p.high[5], p.low[5] = 106, 94
    stop = run(d)["fills"][-1]
    assert stop["reason"] == "STOP" and stop["fill_price"] == 100 - side * 2
    assert stop["fill_ts_ms"] > T + 5 * H
    p.high[5] = p.low[5] = 100
    p.open[6] = 100 - side * 10
    p.high[6], p.low[6] = max(100, p.open[6]), min(100, p.open[6])
    gap = run(d)["fills"][-1]
    assert gap["reason"] == "STOP_GAP" and gap["fill_price"] == p.open[6]


def test_actual_open_rechecks_quantity_and_stop_cannot_loosen():
    d = sample(book="INTRA", weight=0.2)
    add(d, 3, 0.2, stop=99, target=130)
    p = d["panels"][A]
    p.open[5] = p.high[5] = 110
    add(d, 4, 0.2, stop=90, target=140)
    r = run(d)
    assert r["fills"][0]["filled_qty"] * 11 * 2 < 500
    assert any(e["status"] == "PROTECTION_CHANGE" for e in r["orders"])


def test_mark_liquidation_has_priority_over_trade_bar_and_charges_extra_fee():
    d = sample(weight=-0.02)
    d["execution"].marks[A].high[6] = 210
    p = d["panels"][A]
    p.high[6] = 205
    r = run(d)
    liquidation = r["fills"][-1]
    assert liquidation["reason"] == "ISOLATED_LIQUIDATION"
    assert liquidation["fill_price"] == 205
    assert liquidation["fee_usdt"] == pytest.approx(205 * 20 * 0.0055)
    assert r["summary"]["margin_model"] == "RESTRICTED_ISOLATED_1X_FLAT_MMR"


def test_time_exit_actual_opens_count_and_halt_carries_risk():
    d = sample(n=36, book="INTRA")
    add(d, 3, 0.02, stop=99)
    d["execution"].status[A][29] = "HALTED"
    r = run(d)
    assert r["fills"][-1]["fill_ts_ms"] == T + 30 * H
    assert r["fills"][-1]["reason"] == "TIME_EXIT"
    assert any(e["status"] == "EXIT_PENDING" for e in r["orders"])
    d["execution"].status[A][29] = "DELISTED"
    with pytest.raises(ValueError, match="DELIST"):
        run(d)


def test_circuit_breaker_exits_first_even_if_other_increases_are_requested():
    d = sample()
    d["spec"] = replace(d["spec"], max_drawdown_halt=0.001)
    p = d["execution"].marks[A]
    p.close[5] = p.low[5] = 90
    add(d, 4, 0.02, B)
    r = run(d)
    assert [f["symbol"] for f in r["fills"]] == [A, A]
    assert r["fills"][-1]["reason"] == "RISK_EXIT"
    assert r["summary"]["halted_by_drawdown"]


@pytest.mark.parametrize("case", [
    "precision", "calendar", "rate", "mark", "empty", "offgrid", "late", "absent",
    "future_precision", "status", "multiplier", "missing_source",
])
def test_missing_execution_contracts_never_fall_back_to_legacy(case):
    d = sample()
    if case == "precision":
        d["precision_registry"] = None
    elif case == "future_precision":
        d["precision_registry"] = HistoricalPrecisionRegistry(
            HistoricalPrecisionRecord(s, T + H, None, 0.01, 0.01, 0.01, 5) for s in (A, B))
    elif case == "calendar":
        d["settlement_calendar"] = None
    elif case == "rate":
        d["funding_rates"][A].pop()
    elif case == "mark":
        d["execution"].settlement_marks[A].pop()
    elif case == "empty":
        d["settlement_calendar"][A].clear()
        d["funding_rates"][A].clear()
        d["execution"].settlement_marks[A].clear()
    elif case == "offgrid":
        d["settlement_calendar"][A][1] += 1
        d["funding_rates"][A][1] = (T + 6 * H + 1, 0.001)
        d["execution"].settlement_marks[A][1] = (T + 6 * H + 1, 110.0)
    elif case == "late":
        add(d, 3, 0.02)
        k = T + 4 * H, A
        d["execution"].terms[k] = replace(d["execution"].terms[k], available_at_ms=T + 4 * H + 1)
    elif case == "absent":
        d["execution"].terms.clear()
    elif case == "status":
        d["execution"].status[A][6] = "UNKNOWN"
    elif case == "multiplier":
        d["precision_registry"] = HistoricalPrecisionRegistry(
            HistoricalPrecisionRecord(s, T, None, 0.01, 0.01, 0.01, 5, float("inf")) for s in (A, B))
    else:
        with pytest.raises(ValueError, match="source fingerprint"):
            edit(d, data_sha256="")
        return
    with pytest.raises(ValueError):
        run(d)
