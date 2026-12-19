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
    intents = intraday_instructions(v, fraction=.02, horizon_hours=4)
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
        key = ForecastKey("INTRA", v.sides[s], 4, "FIXED", "synthetic-taker", v.version)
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
