"""Synthetic execution edge cases found by independent review."""
from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer7_evolution.research.intraday_structure_timing import TimingSignal
from sigforge.layer7_evolution.research.target_instructions import timing_instruction
from tests.test_shared_events import A, B, H, T, add, edit, run, sample


def test_same_clock_funding_is_in_decision_cash_not_next_period():
    d = sample(fee=0)
    add(d, 5, 0.04)
    r = run(d)
    at = next(p for p in r["periods"] if p["ts_ms"] == T + 6*H)
    assert at["funding_usdt"] == pytest.approx(-2.2)
    assert at["cash"] == pytest.approx(99997.8)
    assert r["fills"][1]["post_position_qty"] == pytest.approx(19.99)


def test_cancelled_leg_does_not_fund_opposite_risk():
    d = sample(weight=0.01, fee=0)
    add(d, 3, -0.02, B)
    edit(d, budget=replace(d["execution"].budget, max_net=0.01))
    d["panels"][A].volume[3] = 0
    r = run(d)
    assert all(f["symbol"] == B for f in r["fills"])
    assert r["fills"][0]["notional_usdt"] <= 1000


def test_same_position_cannot_hide_group_risk_on_top_up():
    d = sample(fee=0)
    edit(d, budget=replace(d["execution"].budget, group_cap=0.03))
    add(d, 3, 0.02, group="x")
    add(d, 4, 0.04, group="y")
    r = run(d)
    assert len(r["fills"]) == 2
    assert any(row["status"] == "PROTECTION_CHANGE" for row in r["orders"])


def test_stop_must_be_valid_at_raw_open_and_after_slippage():
    d = sample(slip=100)
    add(d, 3, 0.02, stop=100.5)
    assert not run(d)["fills"]


def test_profit_gap_uses_executable_open_not_off_bar_price():
    d = sample()
    add(d, 3, 0.02, target=104)
    for field in ("open", "high", "low", "close"):
        getattr(d["panels"][A], field)[6] = 110
    r = run(d)
    assert r["fills"][-1]["reference_price"] == 110


def test_incomplete_neutral_pair_blocked_before_any_increase():
    d = sample(fee=0, weight=0.10)
    for sym, weight in ((A, 0.10), (B, -0.10)):
        add(d, 3, weight, sym, beta=2.0, requires_beta=True, stop=98 if weight > 0 else 102)
    with pytest.raises(ValueError, match="BN_REQUIRES"):
        run(d)
    edit(d, budget=replace(d["execution"].budget, max_abs_beta=0.05))
    assert len(run(d)["fills"]) == 4
    d["panels"][A].volume[3] = 0
    result = run(d)
    assert not result["fills"]
    assert any(r["status"] == "BETA_INCOMPLETE_BATCH" for r in result["orders"])


def test_15m_trail_waits_for_close_and_cannot_leak_back_to_earlier_bar():
    q = H // 4
    d = sample(n=40, step=q, weight=0, book="INTRA", slots=(8, 16, 24, 32, 40))
    d["execution"].terms.clear()
    signal = TimingSignal(f"STRUCTURE:{A}:{T+16*q}:{'a'*64}", "setup", A, T+16*q, 1, 100, 94, None,
                          108, "ATR_TRAIL", True, 2, None, False, snapshot_sha256="a"*64)
    with pytest.raises(ValueError):
        timing_instruction(signal, fraction=0.02, rule_score=1, horizon_hours=4)
    instruction = timing_instruction(signal, fraction=0.02, rule_score=1, horizon_hours=4,
                                     trail_multiple=2)
    d["execution"].terms[instruction.decision_ms, A] = instruction.terms
    d["signals"][A][15] = instruction.weight
    p = d["panels"][A]
    p.high[:] = 101
    p.low[:] = 99
    p.high[17], p.close[17] = 112, 110
    r = run(d)
    first = next(o for o in r["orders"] if o["status"] == "TIGHTEN_STOP")
    assert first["event_ms"] == T + 19*q and first["stop"] > 100
    assert r["fills"][-1]["reason"] == "STOP_GAP" and r["fills"][-1]["fill_bar"] == 19
    p.high[21:] += 1000
    assert run(d)["fills"] == r["fills"]


def test_queued_signal_cannot_revive_a_stopped_trade():
    d = sample(book="INTRA")
    add(d, 3, 0.02, stop=99)
    add(d, 4, 0.02, stop=99)
    d["panels"][A].low[5] = 95
    assert len(run(d)["fills"]) == 2


def test_equity_tracks_every_close_and_cash_sign_for_mixed_sides():
    d = sample()
    add(d, 3, -0.01, B)
    for s, move in ((A, 1.0), (B, -2.0)):
        p = d["execution"].marks[s]
        p.close[5:] += move
        p.low[:] = np.minimum(p.low, p.close)
        p.high[:] = np.maximum(p.high, p.close)
    r = run(d)
    for p in r["periods"]:
        if not 5 <= p["bar"] < 23:
            continue
        expected_cash = 100_000 - 1.5 - 1.1 * sum(t <= p["ts_ms"] for t in d["settlement_calendar"][A][1:])
        assert p["cash"] == pytest.approx(expected_cash, abs=1e-8)
        assert p["equity"] == pytest.approx(expected_cash + 40, abs=1e-8)


def test_fractional_filled_order_has_zero_reservation():
    from sigforge.layer7_evolution.research.sleeve_attribution import (
        SleeveState, Sleeves, net_plan, reconcile,
    )
    p = net_plan(SleeveState("A", 1, 100, 1), Sleeves(0.1, 0.2), account_qty=0)
    s = reconcile(p, event_ms=2, mark=100, filled_qty=0.3, fill_price=100, fee=0, funding=0,
                  cancelled=False, account_qty=0.3, account_pnl_delta=0)
    assert s.reserved_notional == 0
    assert net_plan(s, Sleeves(), account_qty=0.3).new_delta == pytest.approx(-0.3)


def test_stop_loss_has_one_entry_slippage_and_one_exit_slippage():
    d = sample(slip=100, fee=0)
    add(d, 3, 0.25, stop=99)
    r = run(d)
    opened = r["fills"][0]
    # Price 101 -> 99, plus exit friction 1.0201 and gap 0.101 / base.
    # Entry slip is deducted when projecting post-fill equity only.
    assert opened["fill_price"] == 101
    ceiling = 500 / (2 * (2 + 1.0201 + 0.101 + 0.005))
    assert opened["filled_qty"] == np.floor(ceiling * 100) / 100
