"""Offline strategy, time and cost checks on deterministic synthetic bars."""
import numpy as np
import pytest

from sigforge.layer7_evolution.research.intraday_backtest import InstrumentSpec, run_backtest
from sigforge.layer7_evolution.research.intraday_strategies import build_strategy
from tests.test_intraday_backtest import _make_series


def strategy(tf):
    return build_strategy("configurable_ta_rule", dict(signal_kind="dual_tsmom", fast_length=4,
                          slow_length=16, exec_timeframe_minutes=tf, htf_filter_mode="none"))


def series(tf, n):
    c = 100 + 8 * np.sin(np.arange(n) / 9)
    return _make_series(c, c+1, c-1, c, tf_min=tf)


@pytest.mark.parametrize("tf", [5, 15, 60, 240])
def test_consensus_edges_prefix_and_cash(tf):
    bars = series(tf, 240)
    inst = InstrumentSpec(tick_size=.01, commission_bps=4, slippage_bps=2)
    model = strategy(tf)
    report = run_backtest(bars, model, instrument=inst)
    assert report.trades
    prev = 0
    for i, price in enumerate(bars.close):
        direction = 0
        if i >= 16:
            if price > max(bars.close[i-4], bars.close[i-16]):
                direction = 1
            if price < min(bars.close[i-4], bars.close[i-16]):
                direction = -1
        assert bool(model._bull_signal[i]) == (direction == 1 and prev != 1)
        assert bool(model._bear_signal[i]) == (direction == -1 and prev != -1)
        prev = direction
    for t in report.trades:
        assert t.entry_bar > 16
        assert t.net_pnl == pytest.approx(t.gross_pnl - t.commission_paid - t.funding_paid)
    cut = strategy(tf)
    cut.prepare(series(tf, 121), inst)
    np.testing.assert_array_equal(model._bull_signal[:121], cut._bull_signal)
    np.testing.assert_array_equal(model._bear_signal[:121], cut._bear_signal)


def test_gap_rejected():
    bars = series(5, 60)
    bars.ts[22:] += 300000
    with pytest.raises(ValueError, match="MOMENTUM_CLOCK"):
        strategy(5).prepare(bars, InstrumentSpec())


def test_hypothesis_to_job_and_partial_buckets(tmp_path):
    from datetime import date

    from sigforge.application.research_authoring import spec_sha256
    from sigforge.application.research_hypothesis_assist import _rule_based_assist
    from sigforge.layer7_evolution.research import intraday_backtest_job as job

    idea = _rule_based_assist("BTCUSDT 5m 日内双窗口动量策略", data_dir=tmp_path, locale="zh")
    draft = idea["next_step"]["prefill"]
    assert draft["signal_kind"] == "dual_tsmom"
    payload = dict(strategy_id=draft["strategy_id"], symbol="BTCUSDT", start="2024-01-01",
                   end="2024-01-02", exec_timeframe_minutes=5,
                   params=dict(signal_kind=draft["signal_kind"], htf_filter_mode="none"))
    meta = dict(start=payload["start"], end=payload["end"], bars=2880)
    spec = job.check_spec(payload, symbols_meta={"BTCUSDT": meta}, today=date(2024, 1, 4))

    def run(n):
        raw = series(1, n)
        raw.ts[:] -= 12 * 3600000
        return job.run_spec(tmp_path, "IS-TEST", "fixture", spec, spec_sha256(spec), series_override=raw)

    result, records, trades = run(2880)
    assert trades and len(records) == 1 and result["stat_kind"] == "EXPLORATORY"
    for n in (2879, 2875):
        with pytest.raises(job.SpecError, match="complete execution buckets"):
            run(n)
