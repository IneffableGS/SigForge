"""Synthetic baseline clocks through the same delayed account as CS."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.intraday_momentum import select_intraday
from sigforge.layer7_evolution.research.net_expectancy import ForecastKey, SignalFeatures, realize_label
from sigforge.layer7_evolution.research.target_instructions import intraday_instructions
from tests.test_intraday_momentum import END, Q, inputs
from tests.test_shared_events import A, B, H, T, edit, run, sample


def selection(model="TSMOM", held=None):
    histories, states = inputs(11, days=3)
    shift = T + 8*Q - END
    names = (A, B, *(f"ALT{i}USDT" for i in range(9)))
    aligned = {}
    for i, source in enumerate(histories.values()):
        b = source.bars
        k = 100 / b.close[b.ts == END-Q][0]
        new = replace(b, ts=b.ts+shift, open=b.open*k, high=b.high*k, low=b.low*k,
                      close=b.close*k, quote_volume=b.quote_volume*k)
        aligned[names[i]] = replace(source, bars=new, available_at_ms=source.available_at_ms+shift)
        states[i] = replace(states[i], symbol=names[i])
    return names, select_intraday(aligned, states, decision_ms=END+shift, model=model,
                                  min_quote_24h=10, benchmark=A, held=held)


@pytest.mark.parametrize("model", ["TSMOM", "CSMOM"])
def test_intraday_delayed_15m_open_fixed_horizon_reconciliation(model):
    names, v = selection(model)
    intents = intraday_instructions(v, fraction=.02, horizon_hours=4, exit_rule="FIXED")
    assert len(intents) > 3 and len(intents) == len(v.sides)
    d = sample(n=32, weight=0, step=Q, symbols=names, slots=(8, 12, 16, 20, 24, 28),
               book="INTRA", slip=1.)
    d["execution"].terms.clear()
    for intent in intents:
        s = intent.symbol
        assert not intent.authorizes_orders and intent.decision_ms == T+8*Q
        assert intent.weight == .02*v.sides[s]
        assert intent.terms.score == v.scores[s]*v.sides[s]
        assert v.fingerprint in intent.terms.signal_id
        d["execution"].terms[intent.decision_ms, s] = intent.terms
        d["signals"][s][7] = intent.weight
    report = run(d)
    filled = {f["symbol"] for f in report["fills"]}
    assert len(filled) == 3
    total = 0
    for s in filled:
        fills = [f for f in report["fills"] if f["symbol"] == s]
        assert [f["fill_ts_ms"] for f in fills] == [T+9*Q, T+25*Q]
        funding = [f for f in report["funding_events"] if f["symbol"] == s]
        key = ForecastKey("INTRA", v.sides[s], 4, "FIXED", "synthetic-taker", v.version, source_model=v.model)
        features = SignalFeatures(key, s, v.decision_ms, v.decision_ms, (model,), (v.scores[s],),
                                  "ALL", v.fingerprint)
        label = realize_label(features, fills, funding, expected_funding_ms=tuple(T+i*H for i in (3, 4, 5, 6)),
                              available_at_ms=T+25*Q)
        total += label.net_return*label.entry_notional
    assert total == pytest.approx(report["summary"]["ending_equity"]-100000, abs=1e-8)
    edit(d, book="CS")
    with pytest.raises(ValueError, match="WRONG_INSTRUCTION_BOOK"):
        run(d)


def test_filter_exit_cannot_open_a_reverse_or_bypass_structure():
    _, v = selection()
    _, reverse = selection(held={A: -v.sides[A]})
    rows = intraday_instructions(reverse, fraction=.25, horizon_hours=24)
    assert [(r.symbol, r.weight) for r in rows if r.symbol == A] == [(A, 0.)]
    with pytest.raises(ValueError):
        intraday_instructions(selection("STRUCTURE")[1], fraction=.02, horizon_hours=4)
    with pytest.raises(ValueError):
        intraday_instructions(v, fraction=.2501, horizon_hours=4)
    with pytest.raises(ValueError):
        intraday_instructions(v, fraction=.02, horizon_hours=48)


@pytest.mark.parametrize("rule", ["FIXED", "RANK_BUFFER"])
def test_continuous_batches_distinguish_fixed_holding_from_event_rebalance(rule):
    names, first = selection()
    initial = next(r for r in intraday_instructions(first, fraction=.02, horizon_hours=4,
                                                   exit_rule=rule) if r.symbol == A)
    d = sample(n=32, weight=0, step=Q, symbols=names, slots=(8, 12, 16, 20, 24, 28),
               book="INTRA", slip=1.)
    d["execution"].terms.clear()

    def give(row):
        d["signals"][A][(row.decision_ms - T)//Q-1] = row.weight
        d["execution"].terms[row.decision_ms, A] = row.terms

    give(initial)
    # One more decision arrives before the first fill, then a new target
    # after fill. Both must be harmless for a fixed-horizon position.
    for lag, size in [(1, .03), (2, .035)]:
        next_batch = replace(first, decision_ms=first.decision_ms+lag*Q)
        give(next(r for r in intraday_instructions(next_batch, fraction=size, horizon_hours=4,
                                                   exit_rule=rule) if r.symbol == A))
    dropped = replace(first, decision_ms=first.decision_ms+5*Q, sides={}, exits=(A,),
                      excluded={A: "EXIT_BEFORE_REVERSAL"})
    exits = intraday_instructions(dropped, fraction=.02, horizon_hours=4, exit_rule=rule)
    assert len(exits) == (0 if rule == "FIXED" else 1)
    for row in exits:
        give(row)
    result = run(d)
    fills = result["fills"]
    assert [f["fill_ts_ms"] for f in fills] == [
        T+i*Q for i in ([9, 25] if rule == "FIXED" else [9, 10, 11, 14])]
    assert all(f["exit_rule"] == rule for f in fills)
    assert fills[-1]["reason"] == ("TIME_EXIT" if rule == "FIXED" else "TARGET_EXIT")
    key = ForecastKey("INTRA", first.sides[A], 4, rule, "test", first.version, source_model=first.model)
    sig = SignalFeatures(key, A, first.decision_ms, first.decision_ms,
                         ("trend",), (first.scores[A],), "ALL", first.fingerprint)
    cal = tuple(T+i*H for i in ((3, 4, 5, 6) if rule == "FIXED" else (3,)))
    kw = dict(expected_funding_ms=cal, available_at_ms=T+25*Q)
    label = realize_label(sig, fills, result["funding_events"], **kw)
    assert label.variable_cost == pytest.approx(sum(f["fee_usdt"] + f["slippage_usdt"] for f in fills))
    assert label.net_return*label.entry_notional-label.variable_cost == pytest.approx(
        result["summary"]["total_return_2x_cost"]*100000, abs=1e-8)
    with pytest.raises(ValueError, match="SLIPPAGE_RECONCILIATION"):
        realize_label(sig, [dict(fills[0], slippage_usdt=0.), *fills[1:]], result["funding_events"], **kw)
    assert label.entry_notional * label.net_return == pytest.approx(
        result["summary"]["ending_equity"] - 100000, abs=1e-8)
    other = "RANK_BUFFER" if rule == "FIXED" else "FIXED"
    with pytest.raises(ValueError, match="LABEL_CONTRACT"):
        realize_label(replace(sig, key=replace(key, exit_rule=other)), fills, result["funding_events"], **kw)


def test_fixed_signals_do_not_block_risk_exits_or_allow_structure_as_a_baseline():
    _, v = selection()
    risk = replace(v, sides={}, exits=(A,), excluded={A: "HALTED"})
    exits = intraday_instructions(risk, fraction=.02, horizon_hours=4, exit_rule="FIXED")
    assert len(exits) == 1 and exits[0].weight == 0
    with pytest.raises(ValueError):
        intraday_instructions(v, fraction=.02, horizon_hours=4, exit_rule="FIXED_2R")
