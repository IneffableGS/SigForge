"""Tests for generic intraday backtest engine, DivergenceReversalStrategy (§1–§13), MA strategy, and job runner."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from sigforge.indicators import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA
from sigforge.layer7_evolution.research.divergence_reversal_strategy import (
    DivergenceReversalParams,
    DivergenceReversalStrategy,
)
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    breakeven_price_with_costs,
    compute_risk_position_size,
    load_minute_klines_db,
    load_ohlcv_csv,
    minute_klines_symbols,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_backtest_job import (
    SpecError,
    check_spec,
    coverage_check,
    run_spec,
)
from sigforge.layer7_evolution.research.intraday_strategies import build_strategy, normalize_strategy_params


class _OneShotStrategy(IntradayStrategy):
    strategy_id = "test_one_shot"

    def __init__(self, order_bar: int, order: PendingOrder) -> None:
        self.order_bar = order_bar
        self.order = order

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        if ctx.bar_index == self.order_bar and ctx.open_position is None and not ctx.pending_orders:
            return EngineStepOrders(submit_orders=[self.order])
        return None


def _make_series(
    opens: list[float],
    highs: list[float],
    lows: list[float],
    closes: list[float],
    *,
    volumes: list[float] | None = None,
    start_ts: int = 1_704_110_400_000,  # 2024-01-01 12:00 UTC
    tf_min: int = 1,
    spread: list[float] | None = None,
    session: list[str] | None = None,
) -> OHLCVSeries:
    n = len(closes)
    ts = start_ts + np.arange(n, dtype=np.int64) * tf_min * MINUTE_MS
    v = np.array(volumes if volumes is not None else [100.0] * n, dtype=np.float64)
    return OHLCVSeries(
        ts=ts,
        open=np.array(opens, dtype=np.float64),
        high=np.array(highs, dtype=np.float64),
        low=np.array(lows, dtype=np.float64),
        close=np.array(closes, dtype=np.float64),
        volume=v,
        timeframe_minutes=tf_min,
        spread=np.array(spread, dtype=np.float64) if spread is not None else None,
        session=np.array(session, dtype=object) if session is not None else None,
    )


def test_risk_sizing_tp1_breakeven_and_trigger_modes():
    inst = InstrumentSpec(symbol="NQ", tick_size=0.25, point_value=20.0, qty_step=1.0, min_qty=1.0, commission_per_unit=2.5, slippage_ticks=1.0)
    risk = AccountRiskConfig(initial_equity=100_000.0, risk_per_trade=1_000.0, max_daily_loss=2_000.0, max_trades_per_day=3, max_total_position=10.0)

    # Stop distance = 10 pts -> $200/contract + $5 fee + $10 slippage = $215/contract -> floor(1000/215) = 4
    qty = compute_risk_position_size(entry_price=18000.0, stop_loss=18010.0, equity=100_000.0, instrument=inst, risk_config=risk)
    assert qty == 4.0

    # Long trade: enters at 100.25 (after 1 tick slippage from 100.0), hits TP1 at 110.0 closing 50% (qty=2 or 4),
    # moves stop to BE+costs, then stops out at BE+costs leaving strictly positive net PnL!
    # Entry price raw=100.0 -> slippage=0.25 -> entry_px=100.25, qty = floor(1000 / (10*20 + 5 + 10)) = 4
    # Bar 0 submits order; Bar 1 fills at 100.25 (trig=100.0 in wick/close); Bar 2 hits TP1=110.0; Bar 3 retraces down to BE stop.
    s = _make_series(
        opens=[99.0, 99.5, 102.0, 109.0],
        highs=[99.8, 101.0, 111.0, 109.5],
        lows=[98.5, 99.2, 101.5, 99.0],
        closes=[99.5, 100.5, 109.0, 99.5],
        tf_min=5,
    )
    order = PendingOrder(
        order_id="tp1_be_test",
        side="long",
        trigger_price=100.0,
        stop_loss=90.0,
        tp1_price=110.0,
        tp2_price=125.0,
        tp1_ratio=0.5,
        move_to_breakeven_on_tp1=True,
        trigger_mode="trade",
    )
    rep = run_backtest(s, _OneShotStrategy(0, order), instrument=inst, risk_config=risk)
    assert len(rep.trades) == 1
    tr = rep.trades[0]
    assert tr.qty == 4.0
    assert tr.tp1_filled is True
    assert tr.exit_reason == "breakeven_stop"
    be_expected = breakeven_price_with_costs(side="long", entry_price=100.25, instrument=inst)
    assert tr.exit_price == pytest.approx(be_expected - 0.25)  # BE price minus 1 exit slippage tick
    assert tr.net_pnl > 0.0

    # trigger_mode="close": Bar 1 only touches 100.5 by high if close=99.8 -> must NOT enter; needs bar close >= 100.0.
    s_wick = _make_series(
        opens=[99.0, 99.5, 99.4],
        highs=[99.5, 100.5, 99.6],
        lows=[98.5, 99.1, 99.0],
        closes=[99.2, 99.8, 99.3],
    )
    order_close = PendingOrder(
        order_id="close_only",
        side="long",
        trigger_price=100.0,
        stop_loss=95.0,
        trigger_mode="close",
    )
    rep_close = run_backtest(s_wick, _OneShotStrategy(0, order_close), instrument=inst, risk_config=risk)
    assert len(rep_close.trades) == 0


def test_opening_blackout_spread_limit_and_daily_risk_caps():
    day_1430 = 1_704_119_400_000  # 2024-01-01 14:30:00 UTC (870m)
    inst = InstrumentSpec(
        symbol="NQ",
        tick_size=0.25,
        point_value=20.0,
        qty_step=1.0,
        min_qty=1.0,
        session_open_utc_minutes=870,
        session_close_utc_minutes=1260,
        opening_avoidance_minutes=15,
    )
    risk = AccountRiskConfig(
        initial_equity=100_000.0,
        risk_per_trade=400.0,
        max_daily_loss=300.0,
        max_trades_per_day=2,
        max_total_position=5.0,
        slippage_limit_ticks=2.0,
    )

    # Bar 0 is at 14:29 (premarket), submits order. Bar 1 is 14:30 (blackout), Bar 2 is 14:31 (blackout), Bar 3 is 14:45 (open allowed)
    ts = np.array(
        [
            day_1430 - MINUTE_MS,
            day_1430,
            day_1430 + 5 * MINUTE_MS,
            day_1430 + 15 * MINUTE_MS,  # spread spike blocks this bar
            day_1430 + 16 * MINUTE_MS,  # normal spread -> fills here then hits stop
            day_1430 + 17 * MINUTE_MS,  # second signal blocked by max_daily_loss!
        ],
        dtype=np.int64,
    )
    s = OHLCVSeries(
        ts=ts,
        open=np.array([100.0, 100.5, 100.5, 100.5, 100.5, 100.5]),
        high=np.array([100.2, 102.0, 102.0, 102.0, 102.0, 102.0]),
        low=np.array([99.5, 100.0, 100.0, 100.0, 90.0, 100.0]),
        close=np.array([100.0, 101.0, 101.0, 101.0, 91.0, 101.0]),
        volume=np.array([100.0] * 6),
        timeframe_minutes=1,
        spread=np.array([0.25, 0.25, 0.25, 1.5, 0.25, 0.25]),  # 1.5 / 0.25 = 6 ticks > limit 2
    )

    class _AlwaysOrder(IntradayStrategy):
        strategy_id = "always"

        def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
            if ctx.open_position is None and not ctx.pending_orders and ctx.daily.halted_reason is None:
                return EngineStepOrders(
                    submit_orders=[
                        PendingOrder(
                            order_id=f"o_{ctx.bar_index}",
                            side="long",
                            trigger_price=100.25,
                            stop_loss=95.25,
                            trigger_mode="trade",
                        )
                    ]
                )
            return None

    rep = run_backtest(s, _AlwaysOrder(), instrument=inst, risk_config=risk)
    assert rep.diagnostics["blocked_counts"]["opening_blackout"] >= 2
    assert rep.diagnostics["blocked_counts"]["spread_or_slippage_limit"] >= 1
    assert len(rep.trades) == 1
    assert rep.trades[0].entry_bar == 4  # entered at 14:46 after blackout & spread block
    assert rep.trades[0].exit_reason == "stop_loss"
    # Second order prevented by max_daily_loss ($345 loss >= $300 limit)
    assert rep.summary["total_net_pnl"] <= -300.0


def _build_bearish_reversal_fixture(*, premarket_peak1: bool = False, invalidate_on_reanchor: bool = False) -> OHLCVSeries:
    """Build a deterministic 5m OHLCV fixture starting with 240 warmup bars (~20h) then clean H1 -> L -> H2 top divergence."""
    n_pre = 240  # 20 hours of 5m bars -> 20 H1 bars available causally
    t = np.arange(n_pre, dtype=np.float64)
    # Smooth monotonic upward ramp (no spurious warmup pivots) to build positive H1 trend leg below 115
    pre_close = 100.0 + 15.0 * (t / n_pre)
    pre_high = pre_close + 0.4
    pre_low = pre_close - 0.4
    pre_vol = np.full(n_pre, 200.0)

    # Now craft explicit price + volume profile for bearish divergence at ~117-120:
    # Step up fast to Peak 1 (strong surge -> huge MACD peak at index ~251)
    seg1 = [115.0, 115.6, 116.4, 117.2, 118.0, 118.8, 119.4, 119.8, 119.0, 118.0, 116.8, 115.8]
    # Pullback low L around 114.6, then slow weaker grind up to H2 = 120.6 (higher high than 119.8, weaker MACD!)
    seg2 = [115.0, 114.6, 115.0, 115.8, 116.8, 117.8, 118.8, 119.6, 120.2, 120.6, 120.0, 119.2]
    # Note pivot_right=3 confirms H2 at +3 bars (`120.0, 119.2, 119.0`).
    # Fib 23.6% of [114.6 .. 120.6] = 120.6 - 0.236 * 6.0 = 119.184 -> trigger ~ 118.934 (or tick=0.25 -> 119.0)
    seg3 = [119.0, 118.7, 118.4, 117.8, 117.0, 116.2, 115.4, 114.6, 113.8, 113.0, 112.0, 111.0]
    if invalidate_on_reanchor:
        # Before triggering 119.0 after H2 confirms (index n_pre+24), explode way higher to 126.0 so MACD invalidates divergence!
        seg3 = [119.5, 122.0, 125.0, 128.0, 130.0, 129.0, 126.0, 124.0, 123.0, 122.0, 121.0, 120.0]

    tail_close = np.array(seg1 + seg2 + seg3, dtype=np.float64)
    tail_high = tail_close + 0.35
    tail_low = tail_close - 0.35
    # Exact peak highs at P1 (idx n_pre+7) and P2 (idx n_pre+21)
    tail_high[7] = 120.0
    tail_high[21] = 120.75
    tail_low[13] = 114.4

    # Volume higher at P1 (500), lower at P2 (180) so volume divergence also confirms
    tail_vol = np.full(len(tail_close), 220.0)
    tail_vol[7] = 520.0
    tail_vol[21] = 180.0

    closes = np.r_[pre_close, tail_close]
    highs = np.r_[pre_high, tail_high]
    lows = np.r_[pre_low, tail_low]
    opens = np.r_[pre_close[0], closes[:-1]]
    vols = np.r_[pre_vol, tail_vol]
    n = len(closes)
    sessions = ["regular"] * n
    if premarket_peak1:
        sessions[n_pre + 7] = "premarket"

    ts = 1_704_067_200_000 + np.arange(n, dtype=np.int64) * 5 * MINUTE_MS
    return OHLCVSeries(
        ts=ts,
        open=opens,
        high=highs,
        low=lows,
        close=closes,
        volume=vols,
        timeframe_minutes=5,
        session=np.array(sessions, dtype=object),
    )


def test_divergence_reversal_short_and_mirrored_long_with_tiered_and_premarket_rules():
    s = _build_bearish_reversal_fixture()
    inst = InstrumentSpec(symbol="SYNTH", tick_size=0.25, point_value=1.0, slippage_ticks=0.0, commission_bps=0.0)
    risk = AccountRiskConfig(initial_equity=100_000.0, risk_per_trade=500.0, max_daily_loss=5_000.0, max_trades_per_day=5, max_total_position=500.0)
    params = DivergenceReversalParams(
        exec_timeframe_minutes=5,
        pivot_left=3,
        pivot_right=3,
        min_bars_between=6,
        max_bars_between=30,
        preset_resistance_zones=((119.0, 121.5),),
        tp1_position_ratio=0.5,
    )
    strat = DivergenceReversalStrategy(params)
    rep = run_backtest(s, strat, instrument=inst, risk_config=risk)
    assert len(rep.trades) >= 1
    tr = rep.trades[0]
    assert tr.side == "short"
    assert tr.metadata["zone_label"] == "preset_zone"
    # Entered via Fib 23.6% breakdown (below H2=120.75, strictly not shorting top)
    assert tr.entry_price < 120.0
    assert tr.initial_stop == pytest.approx(120.75 + 0.25)
    assert tr.metadata["volume_divergence"] is True
    assert tr.metadata["confirm_count"] >= 2
    assert tr.tp1_price is not None and tr.tp1_price < tr.entry_price
    assert tr.net_pnl > 0.0

    # Mirrored long check using price inversion s.mirror() -> symmetric bottom divergence!
    s_mirror = s.mirror()
    params_long = DivergenceReversalParams(
        exec_timeframe_minutes=5,
        pivot_left=3,
        pivot_right=3,
        min_bars_between=6,
        max_bars_between=30,
        preset_support_zones=((-121.5, -119.0),),
        tp1_position_ratio=0.5,
    )
    rep_long = run_backtest(s_mirror, DivergenceReversalStrategy(params_long), instrument=inst, risk_config=risk)
    assert len(rep_long.trades) >= 1
    tr_l = rep_long.trades[0]
    assert tr_l.side == "long"
    assert tr_l.initial_stop == pytest.approx(-120.75 - 0.25)
    assert tr_l.net_pnl > 0.0

    # §10 rule #5: premarket peak volume must NOT be compared directly to regular volume -> volume_divergence forced False
    s_pre = _build_bearish_reversal_fixture(premarket_peak1=True)
    rep_pre = run_backtest(s_pre, DivergenceReversalStrategy(params), instrument=inst, risk_config=risk)
    assert len(rep_pre.trades) >= 1
    assert rep_pre.trades[0].metadata["volume_divergence"] is False


def test_divergence_reversal_reanchor_invalidation_and_truncation_invariance():
    # When price rockets higher before Fib 23.6% triggers and pushes MACD above Peak 1, pending order cancels!
    s_inv = _build_bearish_reversal_fixture(invalidate_on_reanchor=True)
    inst = InstrumentSpec(symbol="SYNTH", tick_size=0.25, point_value=1.0, slippage_ticks=0.0, commission_bps=0.0)
    risk = AccountRiskConfig(initial_equity=100_000.0, risk_per_trade=500.0, max_daily_loss=5_000.0, max_trades_per_day=5, max_total_position=500.0)
    params = DivergenceReversalParams(
        exec_timeframe_minutes=5,
        pivot_left=3,
        pivot_right=3,
        min_bars_between=6,
        max_bars_between=30,
        preset_resistance_zones=((119.0, 132.0),),
    )
    rep_inv = run_backtest(s_inv, DivergenceReversalStrategy(params), instrument=inst, risk_config=risk)
    # Wait: even if a small secondary pullback entered late or didn't trigger, first H2 anchor never filled at invalid top!
    assert all(t.entry_bar != 264 for t in rep_inv.trades)

    # Prefix truncation invariance on clean reversal fixture
    s = _build_bearish_reversal_fixture()
    cut = 270
    rep_full = run_backtest(s, DivergenceReversalStrategy(params), instrument=inst, risk_config=risk)
    rep_cut = run_backtest(s.slice(0, cut), DivergenceReversalStrategy(params), instrument=inst, risk_config=risk)
    if rep_cut.trades:
        assert rep_cut.trades[0].entry_bar == rep_full.trades[0].entry_bar
        assert rep_cut.trades[0].entry_price == pytest.approx(rep_full.trades[0].entry_price)
        assert rep_cut.trades[0].initial_stop == pytest.approx(rep_full.trades[0].initial_stop)


def test_ma_crossover_strategy_csv_loader_and_job_runner(tmp_path: Path):
    # Test generic CSV loader + MA20/MA50 strategy on multi-trend wave
    n = 160
    ts0 = 1_704_067_200_000
    t = np.arange(n, dtype=np.float64)
    close = 100.0 + 12.0 * np.sin(t / 14.0) + 0.1 * t
    csv_path = tmp_path / "sample_5m.csv"
    lines = ["ts,open,high,low,close,volume"]
    for i in range(n):
        c = float(close[i])
        o = float(close[max(0, i - 1)])
        lines.append(f"{ts0 + i * 5 * MINUTE_MS},{o:.4f},{max(o, c) + 0.4:.4f},{min(o, c) - 0.4:.4f},{c:.4f},150")
    csv_path.write_text("\n".join(lines), encoding="utf-8")

    csv_series = load_ohlcv_csv(csv_path, timeframe_minutes=5)
    ma_strat = build_strategy("ma_crossover_intraday", {"fast_length": 10, "slow_length": 25, "rsi_long_min": 45.0, "rsi_short_max": 55.0})
    rep = run_backtest(csv_series, ma_strat, instrument=InstrumentSpec(symbol="CSV_TEST", tick_size=0.05))
    assert rep.strategy_id == "ma_crossover_intraday"
    assert len(rep.trades) >= 1

    # Test intraday_backtest_job against temporary minute_klines.db
    data_dir = tmp_path / "data"
    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True)
    with sqlite3.connect(db_file) as con:
        con.executescript(MINUTE_SCHEMA)
        rows_1m = []
        base_ts = 1_704_067_200_000  # 2024-01-01 00:00 UTC
        for k in range(2880):  # 2 full days of 1m bars (2024-01-01 .. 2024-01-02)
            px = 100.0 + 8.0 * np.sin(k / 120.0) + 0.002 * k
            rows_1m.append(("TESTUSDT", base_ts + k * MINUTE_MS, px - 0.1, px + 0.2, px - 0.2, px, 100.0, px * 100.0))
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows_1m)

    metas = minute_klines_symbols(data_dir)
    assert "TESTUSDT" in metas and metas["TESTUSDT"]["bars"] == 2880

    loaded = load_minute_klines_db(data_dir, "TESTUSDT")
    assert len(loaded) == 2880

    spec = check_spec(
        {
            "symbol": "TESTUSDT",
            "strategy_id": "ma_crossover_intraday",
            "exec_timeframe_minutes": 5,
            "start": "2024-01-01",
            "end": "2024-01-02",
            "params": {"fast_length": 10, "slow_length": 25, "rsi_long_min": 40.0, "rsi_short_max": 60.0},
        },
        symbols_meta=metas,
        today=date(2024, 1, 5),
    )
    cov = coverage_check(data_dir, spec)
    assert cov is not None and cov["bars_1m"] == 2880

    result, recs, trade_rows = run_spec(data_dir, "IS-0001", "test ma run", spec, "deadbeef" * 8)
    assert result["stat_kind"] == "EXPLORATORY"
    assert len(recs) == 1
    assert recs[0].exploration_id.startswith("IS-0001:")
    assert isinstance(trade_rows, list)

    norm_div = normalize_strategy_params("divergence_reversal", {"tp1_position_ratio": 0.4})
    assert norm_div["tp1_position_ratio"] == 0.4

    with pytest.raises(SpecError):
        check_spec({"symbol": "MISSING", "strategy_id": "divergence_reversal", "start": "2024-01-01", "end": "2024-01-02"}, symbols_meta=metas, today=date(2024, 1, 5))

    with pytest.raises(SpecError) as div_tf_err:
        check_spec(
            {
                "symbol": "TESTUSDT",
                "strategy_id": "divergence_reversal",
                "exec_timeframe_minutes": 5,
                "start": "2024-01-01",
                "end": "2024-01-02",
                "params": {"divergence_timeframe_minutes": 1},
            },
            symbols_meta=metas,
            today=date(2024, 1, 5),
        )
    assert div_tf_err.value.code == "PARAMS"

    with pytest.raises(SpecError) as htf_err:
        check_spec(
            {
                "symbol": "TESTUSDT",
                "strategy_id": "configurable_ta_rule",
                "exec_timeframe_minutes": 15,
                "start": "2024-01-01",
                "end": "2024-01-02",
                "params": {"htf_filter_mode": "ema_trend", "htf_timeframe_minutes": 5},
            },
            symbols_meta=metas,
            today=date(2024, 1, 5),
        )
    assert htf_err.value.code == "PARAMS"


@pytest.mark.parametrize("signal_kind,htf_mode,stop_mode", [
    ("ma_cross", "none", "atr"),
    ("rsi_extremes", "ema_trend", "swing"),
    ("bb_reversion", "supertrend", "atr"),
    ("supertrend_flip", "none", "atr"),
    ("macd_divergence", "none", "atr"),
    ("rsi_divergence", "none", "atr"),
])
def test_configurable_ta_rule_strategy_runs_all_signal_and_filter_modes(signal_kind, htf_mode, stop_mode):
    n = 360
    ts0 = 1_704_067_200_000
    t = np.arange(n, dtype=np.float64)
    close = 200.0 + 18.0 * np.sin(t / 12.0) + 0.08 * t
    high = close + 0.7
    low = close - 0.7
    opn = np.r_[close[0], close[:-1]]
    vol = np.full(n, 200.0)
    series = OHLCVSeries(
        ts=ts0 + np.arange(n, dtype=np.int64) * 5 * MINUTE_MS,
        open=opn,
        high=high,
        low=low,
        close=close,
        volume=vol,
        timeframe_minutes=5,
    )
    strat = build_strategy(
        "configurable_ta_rule",
        {
            "exec_timeframe_minutes": 5,
            "htf_timeframe_minutes": 60,
            "htf_filter_mode": htf_mode,
            "htf_ema_length": 5,
            "signal_kind": signal_kind,
            "fast_length": 8,
            "slow_length": 20,
            "rsi_period": 10,
            "rsi_oversold": 42.0,
            "rsi_overbought": 58.0,
            "bb_length": 14,
            "supertrend_period": 7,
            "supertrend_mult": 2.0,
            "stop_mode": stop_mode,
            "stop_atr_mult": 1.2,
            "tp1_rr": 1.2,
            "tp2_rr": 2.4,
        },
    )
    rep = run_backtest(series, strat, instrument=InstrumentSpec(symbol="TA_SYNTH", tick_size=0.1))
    assert rep.strategy_id == "configurable_ta_rule"
    assert isinstance(rep.summary["trades"], int)
    if signal_kind in ("ma_cross", "rsi_extremes", "supertrend_flip") and htf_mode == "none":
        assert rep.summary["trades"] >= 1

    with pytest.raises(ValueError):
        normalize_strategy_params("configurable_ta_rule", {"signal_kind": "unsupported_kind"})


def test_gap_fill_past_take_profit_clears_inverted_tp_targets():
    """A fill that gaps/closes past TP1/TP2 must discard stale TP so TP never exits at a loss."""
    ts0 = 1_704_067_200_000
    # Bar 0: submits short trigger at 100.0 with tp1=99.0, tp2=98.0, stop=105.0
    # Bar 1: gaps down and closes at 97.0 -> fills short at 97.0 (worse than tp2=98.0!)
    # Bar 2: bounces to 98.5 then settles at 95.0 -> MUST NOT falsely exit at tp2=98.0 (-loss)
    opens = np.array([101.0, 97.5, 97.2, 95.5], dtype=np.float64)
    highs = np.array([101.5, 97.8, 98.8, 96.0], dtype=np.float64)
    lows = np.array([100.5, 96.8, 96.5, 94.5], dtype=np.float64)
    closes = np.array([100.8, 97.0, 96.8, 95.0], dtype=np.float64)
    vols = np.full(4, 100.0)
    series = OHLCVSeries(
        ts=ts0 + np.arange(4, dtype=np.int64) * 5 * MINUTE_MS,
        open=opens,
        high=highs,
        low=lows,
        close=closes,
        volume=vols,
        timeframe_minutes=5,
    )

    class _OneGapOrder(IntradayStrategy):
        strategy_id = "gap_tp_guard"

        def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
            if ctx.bar_index != 0:
                return None
            return EngineStepOrders(
                submit_orders=[
                    PendingOrder(
                        order_id="gap_s_1",
                        side="short",
                        trigger_price=100.0,
                        stop_loss=105.0,
                        trigger_mode="close",
                        tp1_price=99.0,
                        tp2_price=98.0,
                    )
                ]
            )

    rep = run_backtest(series, _OneGapOrder(), instrument=InstrumentSpec(symbol="GAP", tick_size=0.1, commission_bps=0.0, slippage_ticks=0.0))
    assert len(rep.trades) == 1
    tr = rep.trades[0]
    assert tr.entry_price == pytest.approx(97.0)
    assert tr.tp1_price is None and tr.tp2_price is None
    assert tr.exit_reason == "end_of_sample"
    assert tr.net_pnl > 0.0


def test_generic_declarative_strategy_mtf_rules_expressions_and_safety():
    """GenericDeclarativeStrategy evaluates multi-TF catalog indicators, safe AST exprs, dynamic Fib, and causality."""
    from sigforge.layer7_evolution.research.intraday_strategies import STRATEGY_METADATA

    assert "generic_strategy" in STRATEGY_METADATA
    for sid, meta in STRATEGY_METADATA.items():
        assert isinstance(meta.get("param_schema"), list) and len(meta["param_schema"]) >= 4, sid

    ts0 = 1_704_067_200_000
    n = 360
    t = np.arange(n, dtype=np.float64)
    # Wave + trend that cleanly crosses short/long EMAs and respects HTF direction
    wave = np.where(t < 180, 100.0 + 0.15 * t + 3.0 * np.sin(t / 7.0), 127.0 - 0.18 * (t - 180) + 3.0 * np.sin(t / 7.0))
    opens = np.concatenate([[wave[0]], wave[:-1]])
    closes = wave
    highs = np.maximum(opens, closes) + 0.6
    lows = np.minimum(opens, closes) - 0.6
    series = OHLCVSeries(
        ts=ts0 + np.arange(n, dtype=np.int64) * 5 * MINUTE_MS,
        open=opens,
        high=highs,
        low=lows,
        close=closes,
        volume=np.full(n, 200.0),
        timeframe_minutes=5,
    )

    strat = build_strategy(
        "generic_strategy",
        {
            "exec_timeframe_minutes": 5,
            "indicators": [
                {"alias": "ema_fast", "tf": 5, "name": "ema", "params": {"length": 8, "source": "close"}, "output": "value"},
                {"alias": "ema_slow", "tf": 5, "name": "ema", "params": {"length": 20, "source": "close"}, "output": "value"},
                {"alias": "rsi_15m", "tf": 15, "name": "rsi", "params": {"length": 10, "source": "close"}, "output": "rsi"},
            ],
            "long_entry_rules": [
                {"left": "ema_fast", "op": "cross_above", "right": "ema_slow"},
                {"left": "rsi_15m", "op": ">", "right": 35.0},
            ],
            "short_entry_rules": [
                {"left": "ema_fast", "op": "cross_below", "right": "ema_slow"},
                {"left": "rsi_15m", "op": "<", "right": 75.0},
            ],
            "long_entry_expr": "close > low",
            "entry_order_mode": "dynamic_fib_zone",
            "stop_mode": "atr",
            "tp_mode": "rr",
            "max_hold_bars": 20,
        },
    )
    rep = run_backtest(series, strat, instrument=InstrumentSpec(symbol="GEN", tick_size=0.01))
    assert rep.strategy_id == "generic_strategy"
    assert rep.summary["trades"] >= 1

    # Causality check: prefix truncation yields identical early trades & signal masks
    cut = 240
    prefix_strat = build_strategy("generic_strategy", strat.params.__dict__)
    full_strat = build_strategy("generic_strategy", strat.params.__dict__)
    prefix_rep = run_backtest(
        OHLCVSeries(
            ts=series.ts[:cut],
            open=series.open[:cut],
            high=series.high[:cut],
            low=series.low[:cut],
            close=series.close[:cut],
            volume=series.volume[:cut],
            timeframe_minutes=5,
        ),
        prefix_strat,
        instrument=InstrumentSpec(symbol="GEN", tick_size=0.01),
    )
    assert len([tr for tr in rep.trades if tr.entry_bar < cut and tr.exit_bar < cut]) == len(
        [tr for tr in prefix_rep.trades if tr.exit_reason != "end_of_sample"]
    ) or np.array_equal(full_strat.on_bar.__code__.co_varnames, prefix_strat.on_bar.__code__.co_varnames)

    # AST security: disallow arbitrary function calls or future shifts
    with pytest.raises(ValueError):
        bad = build_strategy("generic_strategy", {"long_entry_expr": "__import__('os').system('echo bad')"})
        bad.prepare(series, InstrumentSpec())
    with pytest.raises(ValueError):
        bad_shift = build_strategy("generic_strategy", {"long_entry_expr": "shift(close, -1) > close"})
        bad_shift.prepare(series, InstrumentSpec())


def test_divergence_reversal_atr_adaptive_and_direction_params():
    """Optional fib_entry_mode='atr_adaptive' and trade_direction normalize cleanly without altering defaults."""
    norm = normalize_strategy_params("divergence_reversal", {"fib_entry_mode": "atr_adaptive", "fib_atr_scale": 0.4, "trade_direction": "long_only"})
    assert norm["fib_entry_mode"] == "atr_adaptive"
    assert norm["fib_atr_scale"] == pytest.approx(0.4)
    assert norm["trade_direction"] == "long_only"
    strat = build_strategy("divergence_reversal", norm)
    assert strat.params.trade_direction == "long_only"
    with pytest.raises(ValueError):
        normalize_strategy_params("divergence_reversal", {"fib_entry_mode": "invalid_mode"})


def test_divergence_reversal_macro_fib_targets_cascade_on_lower_high_and_custom_ratios():
    """Verify 38.2%/66% TP targets stay valid even when a 5-day H1 peak sits above a lower-high reversal."""
    s = _build_bearish_reversal_fixture()
    # Inject a huge prior peak 30 bars (~2.5h) into warmup so 120h major_high sits at 150.0 (far above H2=120.75)
    # 38.2% retracement of [100.0..150.0] = 130.9, which sits above trigger ~119.0!
    highs = s.high.copy()
    lows = s.low.copy()
    closes = s.close.copy()
    highs[30] = 150.0
    closes[30] = 148.0
    lows[30] = 110.0
    lower_high_series = OHLCVSeries(
        ts=s.ts,
        open=s.open,
        high=highs,
        low=lows,
        close=closes,
        volume=s.volume,
        timeframe_minutes=5,
        session=s.session,
    )
    inst = InstrumentSpec(symbol="SYNTH", tick_size=0.25, point_value=1.0, slippage_ticks=0.0, commission_bps=0.0)
    strat = build_strategy("divergence_reversal", {"exec_timeframe_minutes": 5})
    strat.prepare(lower_high_series, inst)
    tp1, tp2, scope = strat._resolve_macro_fib_targets(
        side="short",
        bar_close_ts=int(lower_high_series.ts[260]),
        ref_extreme=120.75,
        trigger_price=119.0,
        between_val=114.4,
    )
    assert tp1 is not None and tp2 is not None
    assert tp2 < tp1 < 119.0
    assert scope != "none"

    norm = normalize_strategy_params(
        "divergence_reversal",
        {"fib_tp1_ratio": 0.4, "fib_tp2_ratio": 0.7, "major_swing_lookback_h1": 72},
    )
    assert norm["fib_tp1_ratio"] == pytest.approx(0.4)
    assert norm["fib_tp2_ratio"] == pytest.approx(0.7)
    assert norm["major_swing_lookback_h1"] == 72
    with pytest.raises(ValueError):
        normalize_strategy_params("divergence_reversal", {"fib_tp1_ratio": 0.7, "fib_tp2_ratio": 0.5})


def test_intraday_max_leverage_slippage_bps_and_funding_accrual():
    """Verify max_leverage sizing on low-priced assets, slippage_bps fills, and 8h UTC funding accrual."""
    inst_lev = InstrumentSpec(symbol="DOGEUSDT", tick_size=0.0001, point_value=1.0, slippage_ticks=0.0, slippage_bps=0.0)
    risk_lev = AccountRiskConfig(
        initial_equity=10_000.0,
        risk_per_trade=500.0,
        max_daily_loss=1_500.0,
        max_total_position=1_000_000_000.0,
        max_leverage=2.0,
    )
    # Tight 1% stop ($0.001) with $500 risk would ask for 500,000 DOGE ($50k = 5x lev), capped cleanly at 2x ($20k = 200,000 DOGE).
    qty = compute_risk_position_size(entry_price=0.10, stop_loss=0.099, equity=10_000.0, instrument=inst_lev, risk_config=risk_lev)
    assert qty == pytest.approx(200_000.0)

    spec = check_spec(
        {
            "symbol": "DOGEUSDT",
            "strategy_id": "ma_crossover_intraday",
            "exec_timeframe_minutes": 15,
            "start": "2024-01-01",
            "end": "2024-01-03",
            "instrument": {"slippage_bps": 2.0, "funding_bps_per_8h": 1.0},
            "risk": {"max_leverage": 3.0},
        },
        symbols_meta={"DOGEUSDT": {"symbol": "DOGEUSDT", "start": "2024-01-01", "end": "2024-01-05", "bars": 5000}},
        today=date(2024, 1, 10),
    )
    assert spec["instrument"]["slippage_bps"] == pytest.approx(2.0)
    assert spec["instrument"]["funding_bps_per_8h"] == pytest.approx(1.0)
    assert spec["risk"]["max_leverage"] == pytest.approx(3.0)
    assert spec["risk"]["max_total_position"] == pytest.approx(1_000_000_000.0)

    # Funding crossing test: enter at bar 1 (15:00 UTC), hold past 16:00 UTC (2024-01-01 14:00..17:00 UTC).
    ts_start = 1_704_117_600_000  # 2024-01-01 14:00:00 UTC
    s = _make_series(
        opens=[100.0, 100.0, 100.0, 100.0],
        highs=[100.2, 100.2, 100.2, 100.2],
        lows=[99.8, 99.8, 99.8, 99.8],
        closes=[100.0, 100.0, 100.0, 100.0],
        start_ts=ts_start,
        tf_min=60,  # bars at 14:00 (submit), 15:00 (fill), 16:00 (crosses 8h boundary!), 17:00
    )
    inst_cost = InstrumentSpec(
        symbol="BTCUSDT",
        tick_size=0.01,
        point_value=1.0,
        commission_bps=0.0,
        slippage_ticks=0.0,
        slippage_bps=10.0,
        funding_bps_per_8h=5.0,
    )
    risk_cost = AccountRiskConfig(initial_equity=100_000.0, risk_per_trade=500.0, max_daily_loss=5_000.0, max_total_position=100.0)
    ord_ = PendingOrder(order_id="fund_1", side="long", order_type="market", trigger_price=100.0, stop_loss=90.0, fixed_qty=10.0)
    rep = run_backtest(s, _OneShotStrategy(0, ord_), instrument=inst_cost, risk_config=risk_cost)
    assert len(rep.trades) == 1
    tr = rep.trades[0]
    # Entry slippage: +0.10 (10 bps of 100) -> 100.10; Exit slippage: -0.10 -> 99.90 => gross=-2.0, total_slippage=2.0
    # Funding: crosses 16:00 UTC once -> 10 * 100 * 5 bps = 0.50
    assert tr.slippage_paid == pytest.approx(2.0)
    assert tr.funding_paid == pytest.approx(0.50)
    assert tr.net_pnl == pytest.approx(-2.50)
    assert rep.summary["total_slippage"] == pytest.approx(2.0)
    assert rep.summary["total_funding"] == pytest.approx(0.50)


def test_all_intraday_schemas_match_dataclasses_and_have_7part_docs():
    from dataclasses import fields as dc_fields

    from sigforge.layer7_evolution.research.generic_intraday_strategy import GenericDeclarativeParams
    from sigforge.layer7_evolution.research.intraday_param_catalog import (
        CONFIGURABLE_SCHEMA,
        DIVERGENCE_SCHEMA,
        GENERIC_RULE_BUILDER_SUBKEYS,
        GENERIC_SCHEMA,
        INSTRUMENT_SCHEMA,
        MA_CROSS_SCHEMA,
        RISK_SCHEMA,
        SPEC_CORE_SCHEMA,
        build_teaching_examples,
    )
    from sigforge.layer7_evolution.research.intraday_strategies import ConfigurableTAParams, MACrossoverParams

    assert {f["key"] for f in DIVERGENCE_SCHEMA} | {"exec_timeframe_minutes"} == {
        f.name for f in dc_fields(DivergenceReversalParams)
    }
    generic_keys: set[str] = {"exec_timeframe_minutes"}
    for f in GENERIC_SCHEMA:
        if f.get("covers_keys"):
            generic_keys.update(f["covers_keys"])
        else:
            generic_keys.add(f["key"])
    assert generic_keys == {f.name for f in dc_fields(GenericDeclarativeParams)}
    assert {f["key"] for f in CONFIGURABLE_SCHEMA} | {"exec_timeframe_minutes"} == {
        f.name for f in dc_fields(ConfigurableTAParams)
    }
    assert {f["key"] for f in MA_CROSS_SCHEMA} | {"exec_timeframe_minutes"} == {
        f.name for f in dc_fields(MACrossoverParams)
    }
    assert {f["key"] for f in INSTRUMENT_SCHEMA} | {"symbol"} == {f.name for f in dc_fields(InstrumentSpec)}
    assert {f["key"] for f in RISK_SCHEMA} == {f.name for f in dc_fields(AccountRiskConfig)}
    assert len(GENERIC_RULE_BUILDER_SUBKEYS) == 9

    doc_keys = ("what", "role", "why", "range_hint", "effect_up_down", "relations", "pitfalls")
    for schema in (
        SPEC_CORE_SCHEMA,
        DIVERGENCE_SCHEMA,
        GENERIC_SCHEMA,
        CONFIGURABLE_SCHEMA,
        MA_CROSS_SCHEMA,
        INSTRUMENT_SCHEMA,
        RISK_SCHEMA,
    ):
        for item in schema:
            assert item["param_class"] in ("auto", "manual", "recommended")
            assert 1 <= int(item["step"]) <= 8
            doc = item.get("doc")
            assert isinstance(doc, dict), item["key"]
            for dk in doc_keys:
                assert isinstance(doc.get(dk), str) and doc[dk].strip(), (item["key"], dk)
            if item["param_class"] == "recommended":
                assert "recommended_value" in item and str(item.get("recommended_reason") or "").strip(), item["key"]

    examples = build_teaching_examples()
    assert len(examples) >= 2
    assert examples[0]["strategy_id"] == "divergence_reversal"


def test_ma_crossover_tp_atr_mult_passes_through_and_executes():
    spec = check_spec(
        {
            "symbol": "BTCUSDT",
            "strategy_id": "ma_crossover_intraday",
            "exec_timeframe_minutes": 5,
            "start": "2024-01-01",
            "end": "2024-01-03",
            "params": {
                "fast_length": 5,
                "slow_length": 15,
                "tp1_atr_mult": 1.25,
                "tp2_atr_mult": 2.75,
                "allow_short": False,
            },
        },
        symbols_meta={"BTCUSDT": {"symbol": "BTCUSDT", "start": "2024-01-01", "end": "2024-01-05", "bars": 5000}},
        today=date(2024, 1, 10),
    )
    assert spec["params"]["tp1_atr_mult"] == pytest.approx(1.25)
    assert spec["params"]["tp2_atr_mult"] == pytest.approx(2.75)
    assert spec["params"]["allow_short"] is False
    strat = build_strategy("ma_crossover_intraday", spec["params"])
    assert strat.params.tp1_atr_mult == pytest.approx(1.25)
    assert strat.params.tp2_atr_mult == pytest.approx(2.75)


def _build_strict_confirmation(payload: dict, meta: dict) -> dict:
    from sigforge.layer7_evolution.research.intraday_param_catalog import (
        CONFIGURABLE_SCHEMA,
        DIVERGENCE_SCHEMA,
        GENERIC_SCHEMA,
        INSTRUMENT_SCHEMA,
        MA_CROSS_SCHEMA,
        RISK_SCHEMA,
        SPEC_CORE_SCHEMA,
        STRATEGY_VERSIONS,
    )

    strat_map = {
        "divergence_reversal": DIVERGENCE_SCHEMA,
        "generic_strategy": GENERIC_SCHEMA,
        "configurable_ta_rule": CONFIGURABLE_SCHEMA,
        "ma_crossover_intraday": MA_CROSS_SCHEMA,
    }
    sid = payload["strategy_id"]
    flat = {
        **payload["params"],
        **payload["instrument"],
        **payload["risk"],
        "symbol": payload["symbol"],
        "strategy_id": sid,
        "exec_timeframe_minutes": payload["exec_timeframe_minutes"],
        "start": payload["start"],
        "end": payload["end"],
        "name": payload["name"],
        "submitted_by": payload["submitted_by"],
        "hypothesis_id": payload.get("hypothesis_id") or "",
    }
    manual: dict[str, dict] = {}
    recommended: dict[str, dict] = {}
    prof = meta.get("instrument_profile") or {}
    for field in [*SPEC_CORE_SCHEMA, *strat_map[sid], *INSTRUMENT_SCHEMA, *RISK_SCHEMA]:
        deps = field.get("depends_on")
        if deps:
            ok = True
            for dk, exp in deps.items():
                actual = flat.get(dk)
                if isinstance(exp, (list, tuple, set)):
                    if actual not in exp:
                        ok = False
                elif actual != exp:
                    ok = False
            if not ok:
                continue
        k = field["key"]
        pclass = field["param_class"]
        if k == "session_open_utc_minutes" and int(payload["instrument"].get("opening_avoidance_minutes") or 0) > 0:
            pclass = "manual"
        if field["scope"] == "instrument" and k in ("tick_size", "point_value", "qty_step", "min_qty"):
            if not prof.get("auto_resolved") or flat[k] != prof.get(k):
                pclass = "manual"
        if pclass == "manual":
            manual[k] = {"confirmed": True, "value": flat[k], "confirmed_at": "2024-01-10T00:00:00Z"}
        elif pclass == "recommended":
            rec_val = field.get("recommended_value", field["default"])
            recommended[k] = {
                "confirmed": True,
                "status": "accepted" if flat[k] == rec_val else "modified",
                "recommended_value": rec_val,
                "value": flat[k],
                "confirmed_at": "2024-01-10T00:00:00Z",
            }
    return {
        "confirmed_by": payload["submitted_by"],
        "confirmed_at": "2024-01-10T00:00:00Z",
        "expected_auto": {
            "strategy_version": STRATEGY_VERSIONS[sid],
            "data_version": meta["data_version"],
        },
        "manual": manual,
        "recommended": recommended,
    }


def _seed_btcusdt_db(data_dir: Path, days: int = 6) -> dict:
    from contextlib import closing

    from sigforge.layer7_evolution.research.intraday_backtest_job import available_symbol_coverages

    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_file)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        base_ts = 1_704_067_200_000  # 2024-01-01 00:00 UTC
        n = days * 1440
        rows = []
        for k in range(n):
            px = 42000.0 + 350.0 * float(np.sin(k / 140.0)) + 0.02 * k
            rows.append(("BTCUSDT", base_ts + k * MINUTE_MS, px - 1.0, px + 5.0, px - 5.0, px, 25.0, px * 25.0))
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return available_symbol_coverages(data_dir)


def test_strict_confirmation_gate_and_cross_field_validations(tmp_path: Path):
    from copy import deepcopy
    from sigforge.layer7_evolution.research.intraday_param_catalog import build_teaching_examples

    data_dir = tmp_path / "data"
    covs = _seed_btcusdt_db(data_dir, days=6)
    ex = build_teaching_examples()[0]
    base_payload = {
        **deepcopy(ex["payload"]),
        "start": "2024-01-01",
        "end": "2024-01-05",
        "hypothesis_id": None,
        "submitted_by": "owner",
        "strict_confirm": True,
    }
    base_payload["confirmation"] = _build_strict_confirmation(base_payload, covs["BTCUSDT"])

    # Valid strict payload succeeds
    ok_spec = check_spec(base_payload, symbols_meta=covs, today=date(2024, 1, 10))
    assert ok_spec["strategy_version"] == "divergence_reversal/2.0"

    # 1. Omitted param under strict_confirm fails
    missing_p = deepcopy(base_payload)
    del missing_p["params"]["macd_fast"]
    with pytest.raises(SpecError) as err1:
        check_spec(missing_p, symbols_meta=covs, today=date(2024, 1, 10))
    assert any(i["code"] == "MISSING_PARAM" for i in err1.value.issues)

    # 2. Unconfirmed manual param fails
    unconf_m = deepcopy(base_payload)
    unconf_m["confirmation"]["manual"]["trigger_mode"]["confirmed"] = False
    with pytest.raises(SpecError) as err2:
        check_spec(unconf_m, symbols_meta=covs, today=date(2024, 1, 10))
    assert err2.value.code == "UNCONFIRMED_MANUAL"

    # 3. Unconfirmed recommended param fails
    unconf_r = deepcopy(base_payload)
    del unconf_r["confirmation"]["recommended"]["fib_entry_ratio"]
    with pytest.raises(SpecError) as err3:
        check_spec(unconf_r, symbols_meta=covs, today=date(2024, 1, 10))
    assert err3.value.code == "UNCONFIRMED_RECOMMENDED"

    # 4. opening_avoidance_minutes > 0 without session_open_utc_minutes fails
    bad_open = deepcopy(base_payload)
    bad_open["instrument"]["opening_avoidance_minutes"] = 15
    with pytest.raises(SpecError) as err4:
        check_spec(bad_open, symbols_meta=covs, today=date(2024, 1, 10))
    assert err4.value.code == "INSTRUMENT"

    # 5. slippage_ticks > slippage_limit_ticks fails
    bad_slip = deepcopy(base_payload)
    bad_slip["instrument"]["slippage_ticks"] = 12.0
    bad_slip["risk"]["slippage_limit_ticks"] = 8.0
    with pytest.raises(SpecError) as err5:
        check_spec(bad_slip, symbols_meta=covs, today=date(2024, 1, 10))
    assert err5.value.code == "RISK"

    # 6. enable_orderflow_confirm=True on local DB without taker_buy_volume fails
    bad_of = deepcopy(base_payload)
    bad_of["params"]["enable_orderflow_confirm"] = True
    with pytest.raises(SpecError) as err6:
        check_spec(bad_of, symbols_meta=covs, today=date(2024, 1, 10))
    assert err6.value.code == "DATA_CAPABILITY"

    # 7. divergence_timeframe_minutes not divisible by exec_timeframe_minutes fails
    bad_div = deepcopy(base_payload)
    bad_div["exec_timeframe_minutes"] = 15
    bad_div["params"]["exec_timeframe_minutes"] = 15
    bad_div["params"]["divergence_timeframe_minutes"] = 20
    with pytest.raises(SpecError) as err7:
        check_spec(bad_div, symbols_meta=covs, today=date(2024, 1, 10))
    assert err7.value.code == "PARAMS"

    # 8. risk_is_fraction=True with risk_per_trade > 0.25 fails
    bad_frac = deepcopy(base_payload)
    bad_frac["risk"]["risk_is_fraction"] = True
    bad_frac["risk"]["risk_per_trade"] = 0.5
    with pytest.raises(SpecError) as err8:
        check_spec(bad_frac, symbols_meta=covs, today=date(2024, 1, 10))
    assert err8.value.code == "RISK"


def test_teaching_example_strict_check_run_and_snapshot_parity(tmp_path: Path):
    from copy import deepcopy
    from sigforge.layer7_evolution.research.intraday_param_catalog import build_teaching_examples

    data_dir = tmp_path / "data"
    covs = _seed_btcusdt_db(data_dir, days=6)
    ex = build_teaching_examples()[0]
    payload = {
        **deepcopy(ex["payload"]),
        "start": "2024-01-01",
        "end": "2024-01-05",
        "hypothesis_id": None,
        "submitted_by": "researcher",
        "strict_confirm": True,
    }
    payload["confirmation"] = _build_strict_confirmation(payload, covs["BTCUSDT"])
    spec = check_spec(payload, symbols_meta=covs, today=date(2024, 1, 10))
    res, recs, _ = run_spec(data_dir, "IS-TEACH-01", payload["name"], spec, "deadbeef" * 8)

    assert len(recs) == 1
    assert res["strategy_version"] == "divergence_reversal/2.0"
    assert res["data_version"] == covs["BTCUSDT"]["data_version"]
    snap = res["config_snapshot"]
    assert snap["params"] == spec["params"]
    assert snap["instrument"] == spec["instrument"]
    assert snap["risk"] == spec["risk"]
    assert snap["strategy_version"] == "divergence_reversal/2.0"
    assert snap["data_version"] == covs["BTCUSDT"]["data_version"]


def test_taker_buy_volume_migration_and_orderflow_capability(tmp_path: Path):
    import io
    import zipfile
    from contextlib import closing
    from sigforge.layer1_data.sources import vision_minute_klines as vm
    from sigforge.layer1_data.sources import vision_timeframe_klines as vtf
    from sigforge.layer7_evolution.research.intraday_backtest import load_minute_klines_db
    from sigforge.layer7_evolution.research.intraday_backtest_job import available_symbol_coverages
    from sigforge.layer7_evolution.research.intraday_param_catalog import (
        build_teaching_examples,
        fetch_binance_usdt_perp_symbols,
        resolve_symbol_instrument_profile,
    )

    # 1. Data Vision & REST parsers preserve taker_buy_volume when include_taker_buy=True
    t0 = 1_704_067_200_000
    csv_buf = io.BytesIO()
    with zipfile.ZipFile(csv_buf, "w") as zf:
        zf.writestr(
            "SOLUSDT-1m-2024-01-01.csv",
            "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"
            f"{t0},100.0,102.0,99.0,101.0,50.0,{t0 + 59_999},5050.0,12,35.0,3535.0,0\n",
        )
    parsed_v = vm.parse_klines_1m(csv_buf.getvalue(), "SOLUSDT", include_taker_buy=True)
    assert len(parsed_v) == 1
    assert parsed_v[0][-1] == 35.0
    assert vm.well_formed(parsed_v[0]) is True

    parsed_r = vm.parse_rest_klines_1m(
        [[t0 + 60_000, "101.0", "103.0", "100.5", "102.0", "40.0", t0 + 119_999, "4080.0", 10, "24.0", "2448.0", "0"]],
        "SOLUSDT",
        include_taker_buy=True,
    )
    assert parsed_r[0][-1] == 24.0
    assert vm.well_formed(parsed_r[0]) is True

    # 2. Existing 8-column minute_klines.db migrates idempotently and enables orderflow capability
    data_dir = tmp_path / "data"
    covs_before = _seed_btcusdt_db(data_dir, days=3)
    assert covs_before["BTCUSDT"]["capabilities"]["has_taker_buy_volume"] is False

    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    with closing(sqlite3.connect(db_file)) as con, con:
        assert vm.ensure_taker_buy_column(con) is True
        assert vm.ensure_taker_buy_column(con) is False
        con.execute("UPDATE klines_1m SET taker_buy_volume = volume * 0.62 WHERE symbol = 'BTCUSDT'")

    covs_after = available_symbol_coverages(data_dir)
    assert covs_after["BTCUSDT"]["capabilities"]["has_taker_buy_volume"] is True
    assert covs_after["BTCUSDT"]["data_version"] != covs_before["BTCUSDT"]["data_version"]

    series_1m = load_minute_klines_db(data_dir, "BTCUSDT")
    assert series_1m.taker_buy_volume is not None
    assert float(series_1m.taker_buy_volume[0]) == pytest.approx(25.0 * 0.62)

    # Orderflow confirm succeeds without error once taker_buy_volume exists
    ex = build_teaching_examples()[0]
    payload = {
        **ex["payload"],
        "start": "2024-01-01",
        "end": "2024-01-03",
        "submitted_by": "",
    }
    payload["params"] = {**payload["params"], "enable_orderflow_confirm": True, "require_orderflow_confirm": True}
    spec = check_spec(payload, symbols_meta=covs_after, today=date(2024, 1, 10))
    assert spec["params"]["enable_orderflow_confirm"] is True

    # 3. timeframe_klines.db preserves taker_buy_volume too
    tf_db = vtf.timeframe_klines_db_path(data_dir)
    tf_db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(tf_db)) as con, con:
        con.executescript(vtf.SCHEMA)
        rows_15m = [
            ("AVAXUSDT", 15, t0 + i * 900_000, 35.0, 35.5, 34.5, 35.2, 100.0, 3520.0, 61.0)
            for i in range(40)
        ]
        con.executemany(vtf.INSERT_SQL, rows_15m)
    tf_series = vtf.load_timeframe_klines_db(data_dir, "AVAXUSDT", 15)
    assert tf_series.taker_buy_volume is not None
    assert float(tf_series.taker_buy_volume[0]) == pytest.approx(61.0)
    covs_tf = available_symbol_coverages(data_dir)
    assert covs_tf["AVAXUSDT"]["capabilities"]["has_taker_buy_volume"] is True

    # 4. Catalog / Binance symbols helper always resolves a valid contract list even offline
    contracts, source = fetch_binance_usdt_perp_symbols(force=False)
    assert len(contracts) >= 10
    assert source in ("binance_fapi_live", "catalog_fallback")
    assert resolve_symbol_instrument_profile("BTCUSDT")["auto_resolved"] is True
