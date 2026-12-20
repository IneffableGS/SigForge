"""Synthetic mechanical reconciliation, never a market experiment or qualification."""
from dataclasses import replace

import pytest

from sigforge.layer2_factor.multiscale import compute_factor_frame
from sigforge.layer7_evolution.research.cross_sectional_momentum import generate_targets
from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory, eligible_universe
from sigforge.layer7_evolution.research.net_expectancy import ForecastKey, SignalFeatures, realize_label
from sigforge.layer7_evolution.research.target_instructions import daily_instructions
from tests.test_multiscale import hourly
from tests.test_shared_events import A, B, H, T, run, sample


def test_eligible_simple_signal_delayed_fills_funding_and_reconciled_net_label():
    end = T + 24 * H
    names = (A, B, *(f"S{i}USDT" for i in range(10)))
    histories, states = {}, []
    for i, s in enumerate(names):
        bars = hourly(i, end, days=7)
        k = 100 / bars.close[-1]
        bars = replace(bars, open=bars.open*k, high=bars.high*k, low=bars.low*k, close=bars.close*k,
                       quote_volume=bars.volume*bars.close*k)
        histories[s] = MarketHistory(bars, bars.ts + H, "invented/1")
        states.append(ContractState(s, 1, 1, "TRADING", "test"))
    states.append(ContractState(B, end, end, "HALTED", "test"))
    universe = eligible_universe(histories, states, end, min_quote_24h=1)
    assert universe.excluded[B] == "HALTED"
    frame = compute_factor_frame(universe.eligible, end, snapshot_sha256=universe.fingerprint)
    targets = generate_targets(frame, model="A02")
    instructions = daily_instructions(frame, targets, horizon_hours=24, exit_rule="FIXED")
    assert instructions and B not in targets.weights
    d = sample(n=54, symbols=names, weight=0, slots=(8, 16, 24, 32, 40, 48), slip=3.5)
    d["execution"].terms.clear()
    for intent in instructions:
        assert not intent.authorizes_orders
        d["signals"][intent.symbol][23] = intent.weight
        d["execution"].terms[end, intent.symbol] = intent.terms
    report = run(d)
    assert not report["authorizes_orders"] and report["stat_kind"] == "EXPLORATORY"
    filled = {r["symbol"] for r in report["fills"]}
    assert filled and filled <= set(targets.weights)
    pnl = 0.0
    for s in filled:
        fills = [f for f in report["fills"] if f["symbol"] == s]
        assert fills[0]["fill_ts_ms"] == end + H
        assert fills[-1]["fill_ts_ms"] == end + 25 * H
        funding = [f for f in report["funding_events"] if f["symbol"] == s]
        key = ForecastKey("CS", 1 if targets.weights[s] > 0 else -1, 24, "FIXED",
                          "synthetic-taker", frame.version, source_model=targets.model)
        signal = SignalFeatures(key, s, end, end, ("A02",), (targets.scores[s],), "ALL", frame.data_sha256)
        label = realize_label(signal, fills, funding, expected_funding_ms=(T+32*H, T+40*H, T+48*H),
                              available_at_ms=end+25*H)
        pnl += label.entry_notional * label.net_return
    assert pnl == pytest.approx(report["summary"]["ending_equity"] - 100_000, abs=1e-8)
    with pytest.raises(ValueError):
        daily_instructions(replace(frame, as_of_ms=end+1), targets, horizon_hours=24)
