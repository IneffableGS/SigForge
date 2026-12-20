"""Deterministic synthetic 15m structures. No economic assertions."""
from dataclasses import FrozenInstanceError, replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer7_evolution.research.intraday_structure_timing import (
    FirstExit, StructureTiming, trail_stop,
)
from sigforge.layer7_evolution.research.market_snapshot import MarketHistory, as_of
from sigforge.layer7_evolution.research.volume_profile import BAR_MS, VolumeProfile

T = 10 * DAY_MS
ROWS = [
    (100, 100.5, 96.5, 97),  # latest qualified bearish anchor
    (97, 99.5, 96, 99),      # lower low after anchor
    (99, 104, 98, 103),       # breakout above 100
    (103, 110, 102, 109),
    (106, 106.5, 99.5, 103),  # complete leg 1 and touch
    (107, 108, 107, 107.5),   # confirmation
    (107, 112, 100, 111),     # new impulse
    (110, 111, 100, 106),     # complete leg 2
    (106, 114, 104, 113),
]


def history(rows=ROWS, side=1, start=T):
    x = np.array(rows, dtype=float).T
    if side == -1:
        x = 250 - x[[0, 2, 1, 3]]
    ts = start + np.arange(len(rows)) * BAR_MS
    b = OHLCVSeries(ts, *x, np.ones(len(rows)), 15)
    return MarketHistory(b, b.close_ts, "synthetic", symbol="X")


def step(machine, src, i, **kwargs):
    t = int(src.bars.close_ts[i])
    day = t if machine.rolling else t // DAY_MS * DAY_MS
    previous = VolumeProfile(day - DAY_MS, day, "APPROX_VP", 1, "quote", "AVAILABLE",
                             val=97 if machine.side == 1 else 150,
                             vah=100 if machine.side == 1 else 153, available_at_ms=day, symbol="X",
                             source_version="synthetic", data_sha256="a"*64)
    options = dict(decision_ms=t, atr=2.0, direction_allowed=True, risk_valid=True, previous=previous)
    options.update(kwargs)
    return machine.update(as_of(src, t, minutes=15), **options)


def run(rows=ROWS, side=1, **options):
    src = history(rows, side)
    machine = StructureTiming("X", side, **options)
    return [step(machine, src, i, atr=4 if i == 6 else 2) for i in range(2, len(rows))]


def test_completed_waves_use_start_atr_and_cannot_rewrite_frozen_targets():
    start, rising, done, confirmed, new, done2, third = run()
    assert start.state == "IMPULSE" and start.leg_count == 1
    assert start.structure_floor == start.impulse_origin == 96
    assert rising.extreme == 110 and rising.last_completed_gain is None
    assert done.state == "PULLBACK" and done.signal is None and done.touched
    assert done.last_completed_gain == 7 and done.momentum_ratio is None
    assert confirmed.signal_validity and not confirmed.signal.authorizes_orders
    assert confirmed.signal.frozen_extreme == 110
    assert confirmed.signal.stop == 106.5  # minimum half an ATR
    assert confirmed.signal.target == confirmed.target_at_entry == 109.5
    assert new.structure_floor == new.impulse_origin == 99.5
    assert new.leg_count == 2 and new.extreme == 112 and new.momentum_ratio is None
    assert new.last_completed_gain == 7 and not new.exhausted
    assert done2.prior_completed_gain == 7
    assert done2.last_completed_gain == (112 - 99.5) / 4
    assert done2.momentum_ratio == done2.last_completed_gain / 7
    assert done2.exhausted
    assert third.leg_count == 3 and third.momentum_ratio is None and third.exhausted
    assert third.target_at_entry == confirmed.signal.target
    with pytest.raises(FrozenInstanceError):
        confirmed.signal.target = 120


@pytest.mark.parametrize("mode", ["FIXED_2R", "STRUCTURE", "ATR_TRAIL"])
def test_long_short_exact_mirror_and_independent_exit_controls(mode):
    long = run(exit_mode=mode)
    short = run(side=-1, exit_mode=mode)
    for a, b in zip(long, short, strict=True):
        assert (a.state, a.status, a.momentum_ratio, a.exhausted) == (
            b.state, b.status, b.momentum_ratio, b.exhausted)
        assert a.structure_floor + b.structure_floor == 250
    a, b = long[3].signal, short[3].signal
    assert a.side == -b.side == 1
    assert a.entry + b.entry == a.stop + b.stop == a.frozen_extreme + b.frozen_extreme == 250
    if mode == "ATR_TRAIL":
        assert a.target is b.target is None
    else:
        assert a.target == (110 if mode == "STRUCTURE" else 109.5)
        assert a.target + b.target == 250
    assert trail_stop(side=1, stop=99, closed_price=100, atr=2, multiple=2) == 99
    assert trail_stop(side=-1, stop=99, closed_price=93, atr=2, multiple=2) == 97


def test_no_fallback_body_tie_and_maximum_anchor_distance():
    assert run([(100, 103, 96.5, 97), *ROWS[1:]])[0].status == "NO_ANCHOR"
    for distance in (20, 21):
        rows = [ROWS[0], *([ROWS[1]] * (distance - 1)), ROWS[2]]
        result = step(StructureTiming("X"), history(rows), distance)
        assert result.status == ("BREAKOUT" if distance == 20 else "NO_ANCHOR")
    assert run([*ROWS[:2], (99, 102, 98, 100.3)])[0].status == "NO_BREAKOUT"


def test_prior_touch_required_and_risk_rejection_remains_trackable():
    rows = [*ROWS[:4], (106, 106.5, 101, 103), (103, 108, 99, 107), (107, 109, 105, 109)]
    src = history(rows)
    m = StructureTiming("X")
    results = [step(m, src, i) for i in range(2, 6)]
    assert not results[-2].touched
    assert results[-1].touched and results[-1].signal is None
    denied = step(m, src, 6, risk_valid=False)
    assert denied.status == "RISK_REJECTED" and not denied.signal_validity
    assert denied.signal.stop == 105 and not denied.signal.risk_valid


def test_structural_break_precedes_floor_revision_and_never_loosens_floor():
    invalid = run([*ROWS[:5], (103, 111, 93, 95)])[-1]
    assert invalid.state == "IDLE" and invalid.status == "INVALIDATED"
    assert invalid.setup_id is None and invalid.signal is None and not invalid.touched
    wick = run([*ROWS[:5], (103, 112, 93, 111)])[-1]
    assert wick.state == "IMPULSE" and wick.leg_count == 2
    assert wick.structure_floor == 96 and wick.impulse_origin == 93
    assert wick.signal.frozen_extreme == 110 and wick.signal.leg_count == 1
    assert run([*ROWS[:3], (99, 101, 93, 95)])[-1].status == "INVALIDATED"


@pytest.mark.parametrize("options, expected", [
    (dict(estimated_entry=110), "INVALID_STRUCTURE_TARGET"),
    (dict(cost_per_unit=2.5), "INVALID_STRUCTURE_TARGET"),
    (dict(direction_allowed=False), "DIRECTION_BLOCKED"),
    (dict(estimated_entry=100), "INVALID_ENTRY"),
])
def test_hard_direction_and_structural_target_feasibility(options, expected):
    src, m = history(), StructureTiming("X", exit_mode="STRUCTURE")
    for i in range(2, 5):
        step(m, src, i)
    result = step(m, src, 5, **options)
    assert result.status == expected and result.signal is None


def test_contraction_control_is_opt_in_and_missing_inputs_cancel_pending_setup():
    assert run(require_contraction=True)[3].signal is None
    src, m = history(), StructureTiming("X", require_contraction=True)
    src.bars.volume[5] = 0.5
    assert [step(m, src, i) for i in range(2, 6)][-1].signal.volume_contracted
    assert step(m, src, 7).status == "GAP"
    with pytest.raises(ValueError, match="CLOCK"):
        step(m, src, 7)
    for opts in [dict(atr=np.nan), dict(previous=VolumeProfile(T - DAY_MS, T, "APPROX_VP", 1, "quote"))]:
        m = StructureTiming("X")
        step(m, src, 2)
        assert step(m, src, 3, **opts).state == "IDLE"
    src.available_at_ms[4] += 1
    m = StructureTiming("X")
    assert [step(m, src, i) for i in range(2, 5)][-1].status == "MISSING_BAR_OR_ATR"


def test_cross_midnight_cancels_and_prefixes_ignore_future_rows():
    src = history(start=T - 6 * BAR_MS)
    m = StructureTiming("X")
    out = [step(m, src, i) for i in range(2, 6)]
    assert out[-2].touched and out[-1].state == "IDLE" and out[-1].signal is None
    all_results = run()
    for n in range(3, len(ROWS)):
        assert run(ROWS[:n]) == all_results[:n - 2]
        perturbed = ROWS[:n] + [(np.nan,) * 4] * (len(ROWS) - n)
        assert run(perturbed)[:n - 2] == all_results[:n - 2]


def test_rolling_is_distinct_and_level_locked_at_breakout():
    src, m = history(), StructureTiming("X", rolling=True)
    initial = step(m, src, 2)
    t = int(src.bars.close_ts[3])
    moving = VolumeProfile(t - DAY_MS, t, "APPROX_VP", 1, "quote", "AVAILABLE", val=101, vah=104,
                           available_at_ms=t, symbol="X", source_version="synthetic", data_sha256="b"*64)
    assert step(m, src, 3, previous=moving).breakout_level == initial.breakout_level == 100
    assert initial.setup_id != run()[0].setup_id
    blocked = step(StructureTiming("X", rolling=True), src, 3,
                   previous=replace(moving, available_at_ms=t + 1))
    assert blocked.status == "MISSING_PROFILE"


@pytest.mark.parametrize("enabled, changes, allowed", [
    (False, {}, False), (True, {"actual_fill": False}, False),
    (True, {"frozen_target_touched": True}, False), (True, {"net_pnl": -1}, False),
    (True, {"available_at_ms": T + 9 * BAR_MS}, False), (True, {"signal_id": "unrelated"}, False),
    (True, {}, True),
])
def test_optional_reentry_requires_settled_actual_profit(enabled, changes, allowed):
    src = history([*ROWS[:6], (108, 109.5, 107, 109)])
    m = StructureTiming("X", allow_reentry=enabled)
    first = [step(m, src, i) for i in range(2, 6)][-1].signal
    t = first.decision_ms
    evidence = FirstExit(first.signal_id, t + 1, t + 2, t + 3, 1.0, True, False)
    candidate = step(m, src, 6, first_exit=replace(evidence, **changes))
    assert candidate.signal_validity == allowed
    if allowed:
        assert candidate.target_at_entry == candidate.signal.target != first.target
