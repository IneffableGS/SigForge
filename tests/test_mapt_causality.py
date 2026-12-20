"""Regressions for the sealed-candidate audit. All observations are synthetic."""
from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.multiscale import compute_factor_frame
from sigforge.layer7_evolution.research.cross_sectional_momentum import Holding, generate_targets
from sigforge.layer7_evolution.research.intraday_momentum import IntradaySelection, select_intraday, update_structure
from sigforge.layer7_evolution.research.intraday_structure_timing import FirstExit, StructureTiming
from sigforge.layer7_evolution.research.market_snapshot import ContractState, as_of, eligible_universe
from sigforge.layer7_evolution.research.target_instructions import daily_instructions, timing_instruction
from sigforge.layer7_evolution.research.volume_profile import BAR_MS, VolumeProfile, profiles_from_minutes
from tests.test_intraday_momentum import END as INTRA_END, H, inputs
from tests.test_intraday_structure_timing import ROWS, T, history as waves, step
from tests.test_market_snapshot import history as hourly
from tests.test_multiscale import END, sealed_frame, tags, universe
from tests.test_volume_profile import END as VP_END, history as minutes, real, trades


@pytest.mark.parametrize(("model", "variant"), [
    ("A04", "LS"), ("A07", "LS"), ("A07_ER", "LO"), ("A07_GROUPS", "LS"),
    ("A05", "LS"), ("A06", "LS"), ("A02", "BN"),
])
def test_static_daily_regressions_are_diagnostic_only_and_do_not_block_exits(model, variant):
    panel = universe()
    static = compute_factor_frame(panel, END, sectors=tags(panel), snapshot_sha256="a"*64)
    assert static.status["S00"]["F3"] == "OK"
    result = generate_targets(static, model=model, variant=variant, holdings={"S00": Holding(1, END-1)})
    assert result.status == "BLOCKED_UNSEALED_HISTORY"
    assert not result.scores and not result.weights
    exits = daily_instructions(static, result, horizon_hours=24)
    assert [(i.symbol, i.weight) for i in exits] == [("S00", 0)]


def test_sealed_targets_cannot_be_paired_with_static_replay_or_leak_static_beta():
    panel = universe()
    sealed = sealed_frame(panel)
    proposed = generate_targets(sealed)
    assert proposed.status == "OK" and daily_instructions(sealed, proposed, horizon_hours=24)
    with pytest.raises(ValueError):
        daily_instructions(replace(sealed, vintage="STATIC_VINTAGE_ONLY"), proposed, horizon_hours=24)
    static = compute_factor_frame(panel, END)
    simple = generate_targets(static, model="A02")
    assert simple.weights and simple.beta_exposure is simple.beta_se_bound is None
    assert all(x.terms.beta is None for x in daily_instructions(static, simple, horizon_hours=24))


def test_exact_rank_sum_breaks_entry_tie_by_symbol_not_last_float_bit():
    f = sealed_frame(universe(10))
    # First place is S02, then S00 and S01 tie at 5/9 for the second and final slot.
    ranks = [(7, 9), (8, 8), (10, 10), (9, 1), (6, 7), (5, 6), (4, 5), (3, 4), (2, 3), (1, 2)]
    rows = {s: dict(v) for s, v in f.values.items()}
    for i, (x, y) in enumerate(ranks):
        rows[f"S{i:02}"].update(F1=x, F3=y)
    for data in (rows, dict(reversed(rows.items()))):
        targets = generate_targets(replace(f, values=data))
        assert targets.scores["S00"] == targets.scores["S01"] == 5 / 9
        assert {s for s, w in targets.weights.items() if w > 0} == {"S00", "S02"}


@pytest.mark.parametrize("change", [
    {"available_at_ms": np.nan}, {"effective_from_ms": np.nan}, {"valid_until_ms": np.nan},
    {"member": "False"}, {"valid_until_ms": 0},
])
def test_contract_metadata_is_explicit_and_finite(change):
    with pytest.raises(ValueError):
        state = replace(ContractState("X", 0, 0, "TRADING", "v"), **change)
        eligible_universe({"X": hourly(72, 60)}, [state], END, min_quote_24h=1)


def test_liquidity_and_momentum_do_not_reach_before_listing_or_across_a_halt():
    h = hourly(72, 60)
    t = int(h.bars.ts[0]) + 48*H + 500
    opened = int(h.bars.ts[0])
    initial = ContractState("X", opened, opened, "TRADING", "v1")
    interrupted = replace(initial, effective_from_ms=opened + 12*H, status="HALTED")
    resume = replace(initial, effective_from_ms=opened + 19*H, version="v2")

    def data(*states):
        return eligible_universe({"X": h}, states, t, min_quote_24h=1)

    late = replace(resume, effective_from_ms=opened + 25*H)
    assert "X" not in data(replace(initial, status="NOT_LISTED"), late).eligible
    assert "X" not in data(initial, interrupted, late).eligible
    assert len(data(resume, initial, interrupted).eligible["X"]) == 29
    # A metadata-only revision leaves traded history intact.
    assert len(data(initial, late).eligible["X"]) == 48
    assert "X" not in data(replace(initial, valid_until_ms=opened + 20*H), late).eligible
    with pytest.raises(ValueError):
        eligible_universe({"X": replace(h, symbol="Y")}, [initial], t, min_quote_24h=1)


def test_delayed_decisions_preserve_closed_buckets_and_hourly_innovations():
    sources, states = inputs()
    base = select_intraday(sources, states, decision_ms=INTRA_END, min_quote_24h=10, model="CSMOM")
    for src in sources.values():
        src.available_at_ms[:] += 1

    def choose(delay):
        return select_intraday(sources, states, decision_ms=INTRA_END+delay, publication_delay_ms=delay,
                               min_quote_24h=10, model="CSMOM")

    assert not choose(0).sides
    actual = choose(1)
    assert actual.sides == base.sides and actual.features == base.features
    assert actual.decision_ms == INTRA_END + 1 and actual.fingerprint != base.fingerprint
    assert actual.residual_status["S1USDT"] == "OK"
    sources["S1USDT"].available_at_ms[-17] += 1
    assert "S1USDT" not in choose(1).features
    with pytest.raises(ValueError):
        choose(BAR_MS)


@pytest.mark.parametrize("model", ["TSMOM", "CSMOM"])
def test_pure_baselines_ignore_unrelated_degenerate_momentum(model):
    sources, states = inputs(11, days=3)
    t = INTRA_END - H - BAR_MS
    prices = sources["S1USDT"].bars
    closes = prices.ts + BAR_MS
    if model == "TSMOM":
        # Last 4 hourly changes vanish, but the 24h trend on the 4h grid is positive.
        prices.close[(closes >= t - 4*H) & (closes <= t)] = 106
        prices.close[closes == t - 24*H] = 100
    else:
        # Every 4h close is 100. All the hourly windows still have variation.
        prices.close[closes % (4*H) == 0] = 100
    prices.open[:] = prices.close
    prices.low[:] = prices.close - 1
    prices.high[:] = prices.close + 1
    selected = select_intraday(sources, states, decision_ms=t, min_quote_24h=10, model=model)
    assert "S1USDT" in selected.scores
    if model == "TSMOM":
        assert selected.sides["S1USDT"] == 1
    combined = select_intraday(sources, states, decision_ms=t, min_quote_24h=10, model="STRUCTURE")
    assert "S1USDT" in combined.excluded


def test_hourly_baseline_needs_25_closes_without_extra_four_hour_warmup():
    sources, states = inputs(11, days=3)
    src = sources["S1USDT"]
    t = INTRA_END - H - BAR_MS
    i = np.searchsorted(src.bars.ts, t-25*H)
    sources["S1USDT"] = replace(src, bars=src.bars.slice(i), available_at_ms=src.available_at_ms[i:])
    selected = select_intraday(sources, states, decision_ms=t, min_quote_24h=10, model="CSMOM")
    assert "S1USDT" in selected.scores
    stricter = select_intraday(sources, states, decision_ms=t, min_quote_24h=10, model="STRUCTURE")
    assert stricter.excluded["S1USDT"] == "MISSING_HIGHER_CLOCK"


def test_trade_attestation_with_unknown_availability_cannot_seal_any_bucket():
    rows, coverage = trades([1, 2, 3, 4], [3, 4, 3, 1])
    coverage[0] = replace(coverage[0], available_at_ms=np.nan)
    assert real(rows, coverage).status == "BLOCKED"


@pytest.mark.parametrize("override", [{"symbol": "Y"}, {"version": "different-feed"}])
def test_minute_seal_cannot_cross_instruments_or_sources(override):
    source = replace(minutes(), symbol="X")
    sealed = profiles_from_minutes(as_of(source, T, minutes=1), decision_ms=T, tick_size=1).previous
    assert sealed.status == "AVAILABLE" and len(sealed.data_sha256) == 64
    other = as_of(replace(source, **override), VP_END, minutes=1)
    with pytest.raises(ValueError):
        profiles_from_minutes(other, decision_ms=VP_END, tick_size=1, sealed_previous=sealed)


def test_prior_day_with_explicit_publication_delay_is_not_published_early_or_repainted():
    source = replace(minutes(), symbol="X")
    source.available_at_ms[:] += 1

    def calc(t):
        return profiles_from_minutes(as_of(source, t, minutes=1), decision_ms=t, tick_size=1,
                                     publication_delay_ms=1).previous

    assert calc(T).status == "BLOCKED"
    sealed = calc(T+1)
    assert sealed.status == "AVAILABLE" and sealed.available_at_ms == T+1
    assert calc(VP_END+1) == sealed
    source.available_at_ms[1439] += 1
    assert calc(VP_END+1).status == "BLOCKED"


@pytest.mark.parametrize("override", [
    {"available_at_ms": None}, {"available_at_ms": np.nan}, {"available_at_ms": T+1},
    {"available_at_ms": T-1}, {"symbol": "Y"}, {"source_version": ""}, {"data_sha256": ""},
    {"source_version": "another-minute-source"},
])
def test_wave_rejects_unsealed_or_misbound_prior_area(override):
    profile = VolumeProfile(T-DAY_MS, T, "APPROX_VP", 1, "quote", "AVAILABLE",
                            val=97, vah=100, available_at_ms=T, symbol="X",
                            source_version="synthetic", data_sha256="a"*64)
    out = step(StructureTiming("X"), waves(), 2, previous=replace(profile, **override))
    assert out.status == "MISSING_PROFILE" and out.signal is None


def test_structure_adapter_preserves_receipts_and_binds_source_to_signal():
    src = replace(waves([*ROWS[:6], (108, 109.5, 107, 109)]), symbol="X")
    area = VolumeProfile(T-DAY_MS, T, "APPROX_VP", 1, "quote", "AVAILABLE", val=97, vah=100,
                         available_at_ms=T, symbol="X", source_version="synthetic", data_sha256="a"*64)

    def run(profile, *, profit):
        machine = StructureTiming("X", allow_reentry=True)
        signals, receipt = [], None
        for i in range(2, 7):
            t = int(src.bars.close_ts[i])
            digest = as_of(src, t, minutes=15).fingerprint
            selection = IntradaySelection(t, "STRUCTURE", {"X": {"atr_15m": 2.0}}, {}, {"X": 1},
                                          {"X": 1}, (), {}, {"X": digest}, "b"*64, {"X": 0})
            out = update_structure(selection, src, machine, previous=profile, risk_valid=True, cost_per_unit=0,
                                   first_exit=receipt)
            if out.signal:
                sig = out.signal
                assert sig.signal_id == f"STRUCTURE:X:{t}:{sig.snapshot_sha256}"
                assert len(sig.snapshot_sha256) == 64
                receipt = FirstExit(sig.signal_id, t+1, t+2, t+3, profit, True, False)
                signals.append(sig)
        return signals

    full = run(area, profit=1)
    assert len(full) == 2
    assert run(area, profit=-1) == full[:1]
    assert run(replace(area, data_sha256="c"*64), profit=1)[0].signal_id != full[0].signal_id
    assert timing_instruction(full[0], fraction=.01, rule_score=1, horizon_hours=4).terms.signal_id == full[0].signal_id
    with pytest.raises(ValueError):
        timing_instruction(replace(full[0], snapshot_sha256="f"*64), fraction=.01, rule_score=1, horizon_hours=4)
    with pytest.raises(ValueError):
        timing_instruction(replace(full[0], snapshot_sha256="", signal_id="id"), fraction=.01, rule_score=1,
                           horizon_hours=4)


def test_daily_profile_identity_locks_on_breakout_even_when_prices_match():
    prior = VolumeProfile(T-DAY_MS, T, "APPROX_VP", 1, "quote", "AVAILABLE", val=97, vah=100,
                          available_at_ms=T, symbol="X", source_version="synthetic", data_sha256="a"*64)
    machine = StructureTiming("X")
    src = waves()
    assert step(machine, src, 2, previous=prior).status == "BREAKOUT"
    assert step(machine, src, 3, previous=replace(prior, data_sha256="b"*64)).status == "PROFILE_CHANGED"
