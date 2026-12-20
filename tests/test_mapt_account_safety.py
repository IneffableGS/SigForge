"""Invented one-way perpetuals only. No archive or strategy run is involved."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.planned_risk import Exposure, RiskBudget, account_risk
from sigforge.layer7_evolution.research.shared_events import OrderTerms
from tests.test_shared_events import A, B, H, T, add, edit, run, sample


def _bar(panel, i, price):
    for field in ("open", "high", "low", "close"):
        getattr(panel, field)[i] = price


def _settlement(d, when, known):
    """Move the second event, keeping the independent schedule and receipt aligned."""
    d["settlement_calendar"][A][1] = when
    d["funding_rates"][A][1] = when, .001
    d["execution"].settlement_marks[A][1] = when, 110.
    d["execution"].settlement_available_at_ms[A][1] = when, known


@pytest.mark.parametrize("side, mark", [(1, 110), (-1, 90)])
def test_risk_is_covered_at_execution_and_at_the_first_mark(side, mark):
    d = sample(weight=side*.2, fee=0)
    add(d, 3, side*.2, stop=100-side)
    _bar(d["execution"].marks[A], 5, mark)
    r = run(d)
    row = next(p for p in r["periods"] if p["bar"] == 5)
    assert 0 < abs(r["fills"][0]["filled_qty"]) < 100
    assert 0 < row["planned_loss_usdt"] <= .005 * row["equity"]
    assert row["planned_loss_usdt"] == pytest.approx(
        abs(r["fills"][0]["filled_qty"]) * 2 * (11 + .01 + .001 * mark))


def test_isolated_unrealized_profit_never_unlocks_another_wallet():
    names = A, B, "CCCUSDT", "DDDUSDT", "EEEUSDT"
    d = sample(weight=-.25, fee=0, symbols=names)
    edit(d, budget=RiskBudget(stress_loss=.01, gap_fraction=.001))
    for s in names:
        d["funding_rates"][s] = [(t, 0.) for t in d["settlement_calendar"][s]]
    for s in names[:4]:
        add(d, 3, -.25, s)
        for panel in (d["panels"][s], d["execution"].marks[s]):
            _bar(panel, slice(6, None), 99.)
    add(d, 5, .02, names[4])
    r = run(d)
    assert {f["symbol"] for f in r["fills"]} == set(names[:4])
    row = next(p for p in r["periods"] if p["bar"] == 7)
    assert row["equity"] == 101_000
    assert row["margin_usdt"] == row["cash"] == 100_000
    assert row["free_collateral_usdt"] == 0


def test_marked_net_and_signed_beta_are_not_entry_notional():
    a = Exposure("CS", A, 10, 95, 2, 0, entry=105, beta=-2)
    b = Exposure("CS", B, -10, 100, 2, 0, entry=103, beta=1)
    risk = account_risk([a, b], RiskBudget(.01, 0))
    assert risk.net == -100
    assert risk.beta_usdt == -5800
    assert risk.gross == 3900
    assert risk.margin == 4160


@pytest.mark.parametrize("increase", [True, False])
def test_reduced_residual_uses_new_beta_even_without_an_increase(increase):
    d = sample(fee=0)
    edit(d, budget=replace(d["execution"].budget, max_abs_beta=.05))
    add(d, 3, .04, A, beta=1, requires_beta=True)
    add(d, 3, -.04, B, beta=1, requires_beta=True)
    add(d, 5, .03, A, beta=4, requires_beta=True)
    if increase:
        add(d, 5, -.12, B, beta=1, requires_beta=True)
    r = run(d)
    assert [f["post_position_qty"] for f in r["fills"] if f["reason"] == "REDUCE"] == [15]
    assert not any(f["fill_bar"] >= 7 and f["reason"] == "OPEN_OR_INCREASE" for f in r["fills"])
    assert any(o["status"] == "BETA_BREACH" for o in r["orders"])
    assert any(f["reason"] == "RISK_EXIT" for f in r["fills"])


def test_realized_stop_gap_rechecks_halt_before_another_open():
    d = sample(fee=0)
    d["spec"] = replace(d["spec"], max_drawdown_halt=.001)
    add(d, 3, .02, stop=99)
    add(d, 4, .02, B)
    _bar(d["panels"][A], 6, 90.)
    r = run(d)
    assert [f["symbol"] for f in r["fills"]] == [A, A]
    assert r["fills"][-1]["realized_pnl_usdt"] == -200
    assert r["summary"]["halted_by_drawdown"]


def test_prioritized_first_plan_still_fits_after_all_batch_fees():
    d = sample(weight=.25)
    for s in (A, B):
        add(d, 3, .25, s, stop=98)
    r = run(d)
    opens = [f for f in r["fills"] if f["reason"] == "OPEN_OR_INCREASE"]
    assert len(opens) == 2
    cash = 100_000 - sum(f["fee_usdt"] for f in opens)
    for fill in opens:
        # Entry fee, exit fee, tick, gap buffer and the actual price distance.
        assert fill["filled_qty"] * 2 * (2 + .05 + .05 + .01 + .1) <= .005*cash + 1e-9


@pytest.mark.parametrize("rule, kwargs", [
    ("FIXED_2R", {}), ("FIXED_2R", {"stop": 99}),
    ("STRUCTURE", {"target": 105}), ("ATR_TRAIL", {"stop": 99}),
    ("ATR_TRAIL", {"stop": 99, "target": 104}),
    ("RANK_BUFFER", {"stop": 99}), ("RANK_BUFFER", {"target": 105}),
])
def test_exit_rule_requires_its_protective_terms(rule, kwargs):
    with pytest.raises(ValueError):
        OrderTerms(T, 1., book="INTRA", horizon_hours=4, exit_rule=rule, **kwargs)


@pytest.mark.parametrize("side", [-1, 1])
def test_fixed_two_r_freezes_from_actual_fill_including_adverse_tick(side):
    d = sample(weight=side*.02, book="INTRA", slip=1.)
    add(d, 3, side*.02, stop=100-side, target=100+side*2, book="INTRA",
        horizon_hours=4, exit_rule="FIXED_2R", signal_id="first")
    _bar(d["panels"][A], 5, 100+side)
    if side > 0:
        d["panels"][A].high[6:8] = [103., 106.]
    else:
        d["panels"][A].low[6:8] = [97., 94.]
    r = run(d)
    opened, closed = r["fills"]
    target = opened["fill_price"] + 2*(opened["fill_price"] - (100-side))
    assert closed["reason"] == "TARGET" and closed["fill_bar"] == 7
    assert closed["reference_price"] == pytest.approx(target)
    for row in r["fills"]:
        assert row["effective_target"] == pytest.approx(target)
        assert row["effective_stop"] == 100-side and row["trail_multiple"] is None
        assert row["signal_id"] == "first"
        assert row["scheduled_exit_ms"] == T+9*H
    assert opened["exit_trigger_ms"] is None
    assert closed["exit_trigger_ms"] == closed["fill_ts_ms"]


def test_delayed_publication_uses_the_closed_bucket_and_full_execution_delay():
    d = sample()
    t = T + 4*H
    previous = d["execution"].terms.pop((t, A))
    d["execution"].terms[t+1, A] = replace(previous, available_at_ms=t+1)
    opened = run(d)["fills"][0]
    assert opened["decision_ts_ms"] == t+1
    assert opened["fill_ts_ms"] == t+2*H


def test_settlement_keeps_its_exact_millisecond_and_receipt_time():
    d = sample()
    event = T + 6*H + 1
    _settlement(d, event, event+10)
    r = run(d)
    first = r["funding_events"][0]
    assert first["settlement_ts_ms"] == event
    assert first["available_at_ms"] == event+10
    assert first["cashflow_usdt"] == pytest.approx(-2.2)
    assert next(p for p in r["periods"] if p["ts_ms"] == T+6*H)["funding_usdt"] == 0.
    assert next(p for p in r["periods"] if p["ts_ms"] == T+7*H)["funding_usdt"] == pytest.approx(-2.2)
    add(d, 4, 0.)
    assert run(d)["funding_events"] == []


def test_ambiguous_order_and_unavailable_funding_are_not_assumed_known():
    d = sample()
    event = T + 6*H + 1
    _settlement(d, event, event+1)
    add(d, 3, .02, stop=99)
    d["panels"][A].low[6] = 98
    with pytest.raises(ValueError, match="AMBIGUOUS_INTRABAR"):
        run(d)
    d["panels"][A].low[6] = 100
    _settlement(d, event-1, event)
    with pytest.raises(ValueError, match="SETTLEMENT_PUBLICATION"):
        run(d)
    _settlement(d, event, event-1)
    with pytest.raises(ValueError, match="SETTLEMENT_PUBLICATION"):
        run(d)
    d["execution"].settlement_available_at_ms[A].pop()
    with pytest.raises(ValueError, match="SETTLEMENT"):
        run(d)


def test_time_exit_receipt_survives_a_halt_and_partial_close():
    d = sample(n=36, book="INTRA")
    add(d, 3, .02, horizon_hours=24, book="INTRA", exit_rule="FIXED", signal_id="entry")
    d["execution"].status[A][29] = "HALTED"
    d["panels"][A].volume[28] = 40.
    r = run(d)
    assert [f["fill_bar"] for f in r["fills"]] == [5, 30, 31]
    assert all(f["scheduled_exit_ms"] == f["exit_trigger_ms"] == T+29*H
               for f in r["fills"][1:])
    assert all(f["signal_id"] == "entry" for f in r["fills"])


def test_opening_identity_and_scheduled_exit_survive_topup_and_trim():
    d = sample(n=36, book="INTRA")
    for i, weight in ((3, .02), (5, .03), (7, .01)):
        add(d, i, weight, book="INTRA", horizon_hours=12, exit_rule="RANK_BUFFER", signal_id=str(i))
    opened, added, trimmed, closed = run(d)["fills"]
    assert opened["instruction_signal_id"] == "3" and added["instruction_signal_id"] == "5"
    assert trimmed["exit_trigger_ms"] == trimmed["fill_ts_ms"] == T+9*H
    assert closed["exit_trigger_ms"] == closed["fill_ts_ms"] == T+17*H
    assert all(f["signal_id"] == "3" and f["scheduled_exit_ms"] == T+17*H
               for f in (opened, added, trimmed, closed))


def test_daily_open_count_uses_actual_fills_and_resets_at_the_utc_boundary():
    d = sample(n=30, book="INTRA", weight=0)
    for i in (3, 7, 11, 15, 22):
        add(d, i, .02)
        add(d, i+1, 0.)
    r = run(d)
    assert [f["fill_bar"] for f in r["fills"] if f["reason"] == "OPEN_OR_INCREASE"] == [5, 9, 13, 24]
    assert [e["event_ms"] for e in r["orders"] if e["status"] == "DAILY_LIMIT"] == [T+17*H]


def test_several_settlements_keep_calendar_order_and_credit_position_before_open():
    d = sample()
    a, b = T + 5*H + 1, T + 5*H + 2
    _settlement(d, a, a+3)
    d["settlement_calendar"][A].append(b)
    d["funding_rates"][A].append((b, -.002))
    d["execution"].settlement_marks[A].append((b, 101.))
    d["execution"].settlement_available_at_ms[A].append((b, b))
    add(d, 4, 0.)
    r = run(d)
    assert [x["settlement_ts_ms"] for x in r["funding_events"]] == [a, b]
    assert [x["available_at_ms"] for x in r["funding_events"]] == [a+3, b]
    assert r["summary"]["total_funding_usdt"] == pytest.approx(-2.2+4.04)


def test_settlement_mark_cannot_hide_a_liquidation_between_bar_marks():
    d = sample(weight=-.02)
    d["execution"].settlement_marks[A][1] = T+6*H, 210.
    with pytest.raises(ValueError, match="SETTLEMENT_LIQUIDATION"):
        run(d)


def test_failed_protective_exit_blocks_other_increases_until_filled():
    d = sample()
    add(d, 3, .02, stop=99)
    add(d, 4, .02, B)
    d["panels"][A].volume[4] = 20.
    _bar(d["panels"][A], 6, 98)
    r = run(d)
    assert [f["symbol"] for f in r["fills"]] == [A, A, A]
    assert r["fills"][1]["post_position_qty"] == 9
    assert r["fills"][-1]["exit_trigger_ms"] == T+6*H
    assert any(o["status"] == "PROTECTIVE_EXIT_PENDING" for o in r["orders"])


def test_actual_entry_fees_cannot_trigger_an_immediate_round_trip_through_drawdown_gate():
    d = sample(fee=10.)
    d["spec"] = replace(d["spec"], max_drawdown_halt=.00001)
    r = run(d)
    assert r["fills"] == []
    assert r["orders"][0]["status"] == "PROJECTED_DRAWDOWN"


def test_explicit_reduce_only_exit_survives_missing_beta():
    d = sample()
    edit(d, budget=replace(d["execution"].budget, max_abs_beta=.05))
    add(d, 3, .02, requires_beta=True, beta=1.)
    add(d, 4, 0., requires_beta=True)
    r = run(d)
    assert [f["reason"] for f in r["fills"]] == ["OPEN_OR_INCREASE", "TARGET_EXIT"]


def test_intrabar_exit_on_another_symbol_must_not_invent_a_shared_cash_order():
    d = sample()
    add(d, 3, .02, B, stop=99)
    event = T+6*H+12
    _settlement(d, event, event)
    d["panels"][B].low[6] = 97.
    with pytest.raises(ValueError, match="AMBIGUOUS_INTRABAR"):
        run(d)


@pytest.mark.parametrize("fault", ["absent", "duplicate", "fractional", "float", "bool"])
def test_publication_clock_requires_a_complete_integral_mapping(fault):
    d = sample()
    clocks = d["execution"].settlement_available_at_ms[A]
    t = clocks[1][0]
    if fault == "absent":
        edit(d, settlement_available_at_ms=None)
    elif fault == "duplicate":
        clocks.append(clocks[1])
    elif fault == "fractional":
        clocks[1] = t, t+.01
    elif fault == "float":
        clocks[1] = float(t), t
    else:
        clocks[1] = t, True
    with pytest.raises(ValueError):
        run(d)


def test_settlement_debit_can_breach_the_isolated_wallet_at_its_own_mark():
    d = sample(weight=-.02)
    d["execution"].settlement_marks[A][1] = T+6*H, 190.
    d["funding_rates"][A][1] = T+6*H, -.05
    with pytest.raises(ValueError, match="SETTLEMENT_LIQUIDATION"):
        run(d)


def test_ambiguous_late_instructions_cannot_overwrite_an_earlier_target():
    d = sample()
    t = T + 4*H
    d["execution"].terms[t+1, A] = OrderTerms(t+1, 1.)
    with pytest.raises(ValueError, match="AMBIGUOUS_BATCH_CLOCK"):
        run(d)


@pytest.mark.parametrize("field", ["stop", "target", "trail_multiple", "beta", "score"])
def test_boolean_is_not_an_order_price_or_a_risk_input(field):
    values = dict(available_at_ms=T, score=1., stop=99.)
    values[field] = True
    with pytest.raises(ValueError):
        OrderTerms(**values)


def test_isolated_short_unfunded_at_first_mark_blocks_entire_executable_batch():
    d = sample(weight=-.001, fee=0, multiplier=1)
    add(d, 3, .001, B)
    _bar(d["execution"].marks[A], 5, 205.)
    report = run(d)
    assert not report["fills"]
    assert {o["symbol"] for o in report["orders"] if o["status"] == "PROJECTED_LIQUIDATION"} == {A, B}


def test_increase_cannot_liquidate_an_existing_wallet_or_change_its_cost_basis():
    d = sample(weight=-.001, fee=0, multiplier=1)
    add(d, 5, -.003, A)
    _bar(d["panels"][A], 7, 30.)
    _bar(d["execution"].marks[A], 7, 190.)
    report = run(d)
    assert any(o["status"] == "PROJECTED_LIQUIDATION" for o in report["orders"])
    assert [f["filled_qty"] for f in report["fills"]] == [-1., 1.]
    assert report["fills"][-1]["realized_pnl_usdt"] == 0.
