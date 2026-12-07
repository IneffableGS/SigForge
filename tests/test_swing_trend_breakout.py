"""Isolated unit tests for the Swing Trend Breakout (4H/1H) exploratory research module.

Zero live DB writes, zero network calls, zero touches to Frozen Zone / S1-S2-S4.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sigforge.application.cost_semantics import build_research_cost_binding
from sigforge.application.exploratory_result_adapter import (
    adapt_exploratory_result,
    build_exploratory_closure_report,
)
from sigforge.contracts.funding_semantics import FundingCoverageStatus
from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.series import OHLCVSeries
from sigforge.layer7_evolution.research.ai_model_benchmark import check_truncation_invariance
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    ExecutionCostConfig,
    PerpetualVenueConstraint,
)
from sigforge.layer7_evolution.research.swing_trend_breakout import (
    ENGINE,
    BreakoutVolumeFilter,
    DirectionMode,
    ExitMode,
    SwingBreakoutConfig,
    build_causal_4h_feature_trace,
    load_config_yaml,
    run_swing_breakout_backtest,
    select_best_is_scenario,
)

HOUR_MS = 3_600_000
FOUR_HOUR_MS = 4 * HOUR_MS
BASE_TS = 1_704_067_200_000  # 2024-01-01 00:00:00 UTC


def _make_1h_series(
    closes: list[float],
    *,
    opens: list[float] | None = None,
    highs: list[float] | None = None,
    lows: list[float] | None = None,
    volumes: list[float] | None = None,
    ts_list: list[int] | None = None,
    spread_pct: float = 0.003,
) -> OHLCVSeries:
    n = len(closes)
    ts = np.array(ts_list if ts_list is not None else [BASE_TS + i * HOUR_MS for i in range(n)], dtype=np.int64)
    c = np.asarray(closes, dtype=np.float64)
    o = np.asarray(opens, dtype=np.float64) if opens is not None else np.r_[c[0], c[:-1]]
    h = np.asarray(highs, dtype=np.float64) if highs is not None else np.maximum(o, c) * (1.0 + spread_pct)
    lo = np.asarray(lows, dtype=np.float64) if lows is not None else np.minimum(o, c) * (1.0 - spread_pct)
    v = np.asarray(volumes, dtype=np.float64) if volumes is not None else np.full(n, 1_000.0, dtype=np.float64)
    qv = c * v
    return OHLCVSeries(ts=ts, open=o, high=h, low=lo, close=c, volume=v, timeframe_minutes=60, quote_volume=qv)


def _make_4h_series_with_gap(n_bars: int = 240, *, seed: int = 7) -> OHLCVSeries:
    rng = np.random.default_rng(seed)
    ts: list[int] = []
    cur_ts = BASE_TS
    closes: list[float] = []
    opens: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    vols: list[float] = []
    px = 100.0
    for i in range(n_bars):
        if i == 120:
            cur_ts += 120 * HOUR_MS  # Explicit 120h gap
        ts.append(cur_ts)
        cur_ts += FOUR_HOUR_MS
        drift = 0.004 if (40 <= i < 90 or 160 <= i < 210) else -0.002
        ret = drift + float(rng.normal(0.0, 0.012))
        o = px
        c = max(10.0, o * (1.0 + ret))
        h = max(o, c) * (1.0 + abs(float(rng.normal(0.004, 0.003))))
        lo = min(o, c) * (1.0 - abs(float(rng.normal(0.004, 0.003))))
        v = float(rng.uniform(500.0, 3000.0))
        opens.append(o)
        closes.append(c)
        highs.append(h)
        lows.append(lo)
        vols.append(v)
        px = c
    return OHLCVSeries(
        ts=np.array(ts, dtype=np.int64),
        open=np.array(opens, dtype=np.float64),
        high=np.array(highs, dtype=np.float64),
        low=np.array(lows, dtype=np.float64),
        close=np.array(closes, dtype=np.float64),
        volume=np.array(vols, dtype=np.float64),
        timeframe_minutes=240,
        quote_volume=np.array(closes, dtype=np.float64) * np.array(vols, dtype=np.float64),
    )


def _build_breakout_1h_fixture(
    *,
    warmup_4h_bars: int = 60,
    base_price: float = 100.0,
    breakout_close: float = 106.0,
    post_entry_1h_bars: list[tuple[float, float, float, float]],
    volume_base: float = 1_000.0,
    breakout_volume: float = 2_000.0,
) -> OHLCVSeries:
    """Build deterministic 1H bars that guarantee a clean 4H long breakout at warmup_4h_bars-1."""
    opens: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    vols: list[float] = []

    # Warmup 4H bars (each = 4x 1H bars) drifting gently upward so EMA(50) < breakout_close
    for b4 in range(warmup_4h_bars - 1):
        p = base_price * (0.95 + 0.05 * (b4 / max(1, warmup_4h_bars - 2)))
        for h_sub in range(4):
            o = p
            c = p
            h = p * 1.004
            lo = p * 0.996
            opens.append(o)
            highs.append(h)
            lows.append(lo)
            closes.append(c)
            vols.append(volume_base)

    # Final 4H warmup bar = decisive long breakout above Donchian(20) & EMA(50)
    for h_sub in range(4):
        o = base_price if h_sub == 0 else breakout_close
        c = breakout_close
        h = breakout_close * 1.002
        lo = o * 0.998
        opens.append(o)
        highs.append(h)
        lows.append(lo)
        closes.append(c)
        vols.append(breakout_volume)

    # Post-entry 1H bars (first one is the entry 1H bar at ts == breakout_4h_close_ts)
    for o, h, lo, c in post_entry_1h_bars:
        opens.append(o)
        highs.append(h)
        lows.append(lo)
        closes.append(c)
        vols.append(volume_base)

    return _make_1h_series(closes, opens=opens, highs=highs, lows=lows, volumes=vols)


def test_swing_breakout_no_lookahead_truncation() -> None:
    """Verify 4H EMA, Donchian, ATR, signal, and Chandelier trailing-stop trace have zero lookahead."""
    ser_4h = _make_4h_series_with_gap(240, seed=11)
    cfg = SwingBreakoutConfig(
        symbols=("ETHUSDT",),
        trend_ema_len=20,
        breakout_len=10,
        atr_period=10,
        volume_filter=BreakoutVolumeFilter.EXPANDING,
    )
    for cut in (45, 95, 130, 185, 225):
        report = check_truncation_invariance(
            lambda sub: build_causal_4h_feature_trace(sub, cfg),
            full_input=ser_4h,
            truncated_input=ser_4h.slice(0, cut),
            cutoff_ts=int(ser_4h.ts[cut]),
        )
        assert report["status"] == "CLEAN", f"leakage at cutoff={cut}: {report['truncation_leakage_alerts'][:3]}"
        assert report["alert_count"] == 0, f"truncation leakage detected at cutoff={cut}: {report}"


def test_swing_breakout_trailing_stop_next_bar_only() -> None:
    """Regression test: 4H Chandelier trailing stop update NEVER triggers on the same 1H/4H bar."""
    # Entry occurs at 1H bar index 60*4 = 240 (open = 106.0).
    # Initial stop ~ 106 * (1 - 0.015) = 104.41 (since ATR is small, floored at min_stop_pct=0.015).
    # First 4H holding bucket = 4x 1H bars (indices 240..243):
    #   On bar 243 (the 4th 1H bar closing the 4H bar), price dips to low=108.0 and closes at 120.0.
    #   With ATR_4h ~ 3-4, new_trail at 4H close = 120.0 - 2.5 * ATR_4h > 109.0 > bar_243.low (108.0)!
    #   If there were a same-bar bug, bar 243 would self-trigger TRAILING_STOP at 108.0!
    #   Strictly causal behavior: bar 243 checks the OLD initial stop (~104.41), stays OPEN,
    #   updates trail_stop strictly at bar 243 close, and bar 244 (next 1H bar) with low=105.0
    #   triggers TRAILING_STOP on bar 244!
    post_bars = [
        (106.0, 108.0, 105.5, 107.5),  # idx 240 (entry 1H bar, 00:00..01:00)
        (107.5, 110.0, 107.0, 109.5),  # idx 241 (01:00..02:00)
        (109.5, 112.0, 109.0, 111.5),  # idx 242 (02:00..03:00)
        (111.5, 121.0, 108.0, 120.0),  # idx 243 (03:00..04:00 -> closes 4H bar, low=108.0 < new_trail!)
        (119.5, 119.8, 105.0, 106.0),  # idx 244 (next 1H bar -> MUST trigger TRAILING_STOP here!)
        (106.0, 107.0, 105.5, 106.5),  # idx 245
        (106.5, 107.0, 106.0, 106.5),  # idx 246
        (106.5, 107.0, 106.0, 106.5),  # idx 247
    ]
    ser_1h = _build_breakout_1h_fixture(post_entry_1h_bars=post_bars)
    cfg = SwingBreakoutConfig(
        symbols=("ETHUSDT",),
        exit_mode=ExitMode.TRAILING_PURE,
        trail_atr_mult=2.5,
        min_stop_pct=0.015,
        max_stop_pct=0.045,
        bootstrap_n_boot=20,
    )
    res = run_swing_breakout_backtest({"ETHUSDT": ser_1h}, None, cfg, capture_stop_audit_log=True)
    trades = res["trades"]
    assert len(trades) == 1
    tr = trades[0]

    bar_243_open_ts = BASE_TS + 243 * HOUR_MS
    bar_244_open_ts = BASE_TS + 244 * HOUR_MS
    bar_244_close_ts = bar_244_open_ts + HOUR_MS

    assert tr["exit_reason"] == "TRAILING_STOP"
    assert tr["exit_ts"] == bar_244_close_ts, "trailing stop must trigger on bar 244, never bar 243"
    assert tr["trail_updates"] >= 1

    # Verify stop audit log directly: bar 243 checked initial stop (< 108.0), bar 244 checked updated trail (> 108.0)
    log_by_ts = {row["bar_1h_open_ts"]: row for row in res["stop_audit_log"]}
    assert log_by_ts[bar_243_open_ts]["stop_kind"] == "STOP_LOSS"
    assert log_by_ts[bar_243_open_ts]["active_stop_checked"] < 108.0
    assert log_by_ts[bar_244_open_ts]["stop_kind"] == "TRAILING_STOP"
    assert log_by_ts[bar_244_open_ts]["active_stop_checked"] > 108.0
    assert log_by_ts[bar_244_open_ts]["stop_effective_from_ts"] == bar_244_open_ts


def test_swing_breakout_worst_case_bar_order_and_partial_be() -> None:
    """Verify Liquidation -> Stop -> Partial/Fixed TP worst-case ordering and +1.5R partial + BE."""
    # Case 1: Same 1H bar hits BOTH liq_price (very low), stop_price, AND fixed TP (very high) -> MUST be LIQUIDATION
    ser_liq = _build_breakout_1h_fixture(
        post_entry_1h_bars=[
            (106.0, 130.0, 80.0, 110.0),  # Spans liq (< 100), stop (~104.4), and fixed TP (~109.2)
            (110.0, 111.0, 109.0, 110.0),
            (110.0, 111.0, 109.0, 110.0),
            (110.0, 111.0, 109.0, 110.0),
        ]
    )
    cfg_rr2 = SwingBreakoutConfig(
        symbols=("ETHUSDT",),
        exit_mode=ExitMode.FIXED_RR2_CONTROL,
        bootstrap_n_boot=20,
    )
    res_liq = run_swing_breakout_backtest({"ETHUSDT": ser_liq}, None, cfg_rr2)
    assert len(res_liq["trades"]) == 1
    assert res_liq["trades"][0]["exit_reason"] == "LIQUIDATION"
    assert res_liq["summary"]["liquidation_count"] == 1

    # Case 2: Same 1H bar hits BOTH stop_price AND fixed TP (above liq) -> MUST be STOP_LOSS
    ser_sl = _build_breakout_1h_fixture(
        post_entry_1h_bars=[
            (106.0, 120.0, 103.5, 112.0),  # Above liq (~99), below stop (~104.4), above TP (~109.2)
            (112.0, 113.0, 111.0, 112.0),
            (112.0, 113.0, 111.0, 112.0),
            (112.0, 113.0, 111.0, 112.0),
        ]
    )
    res_sl = run_swing_breakout_backtest({"ETHUSDT": ser_sl}, None, cfg_rr2)
    assert len(res_sl["trades"]) == 1
    assert res_sl["trades"][0]["exit_reason"] == "STOP_LOSS"
    assert res_sl["summary"]["liquidation_count"] == 0

    # Case 2b: Exact touch of +1.5R (high == partial_tp_price) must NOT trigger Maker partial TP
    # Entry open=106.0 -> entry_px = 106.0 * (1 + 0.0002) = 106.0212; stop_dist = 0.015;
    # partial_tp_price = 106.0212 * (1 + 1.5 * 0.015) = 108.406677
    exact_tp_px = (106.0 * (1.0 + 0.0002)) * (1.0 + 1.5 * 0.015)
    ser_touch_only = _build_breakout_1h_fixture(
        post_entry_1h_bars=[
            (106.0, exact_tp_px, 105.0, 107.0),  # Touches exact_tp_px without strictly penetrating
            (107.0, 107.2, 106.5, 107.0),
            (107.0, 107.2, 106.5, 107.0),
            (107.0, 107.2, 106.5, 107.0),
        ]
    )
    cfg_pbe_1x = SwingBreakoutConfig(
        symbols=("ETHUSDT",),
        exit_mode=ExitMode.PARTIAL_BE_TRAILING,
        bootstrap_n_boot=20,
    )
    res_touch = run_swing_breakout_backtest({"ETHUSDT": ser_touch_only}, None, cfg_pbe_1x)
    assert res_touch["counters"]["partial_tp_fills"] == 0
    assert res_touch["trades"][0]["partial_taken"] is False

    # Case 3: partial_be_trailing -> strict penetration of +1.5R (~108.4) closes 50% & moves stop to BE on NEXT bar
    # On bar 240: low=105.0 (below BE ~106.15, above initial stop ~104.41), high=110.0 (> +1.5R ~108.4).
    # Must NOT self-trigger BE on bar 240! Must close 50% at +1.5R, then trigger BREAKEVEN_STOP on bar 241 (low=105.5).
    ser_pbe = _build_breakout_1h_fixture(
        post_entry_1h_bars=[
            (106.0, 110.0, 105.0, 109.0),  # idx 240: penetrates +1.5R, moves BE for bar 241
            (109.0, 109.2, 105.5, 105.8),  # idx 241: drops through BE -> exits remaining 50% at BREAKEVEN_STOP
            (105.8, 106.0, 105.5, 105.8),
            (105.8, 106.0, 105.5, 105.8),
        ]
    )
    cfg_pbe_2x = replace(cfg_pbe_1x, cost=cfg_pbe_1x.cost.with_multiplier(2.0))
    res_1x = run_swing_breakout_backtest({"ETHUSDT": ser_pbe}, None, cfg_pbe_1x)
    res_2x = run_swing_breakout_backtest({"ETHUSDT": ser_pbe}, None, cfg_pbe_2x)

    assert len(res_1x["trades"]) == 1
    t1 = res_1x["trades"][0]
    assert t1["partial_taken"] is True
    assert t1["exit_reason"] == "BREAKEVEN_STOP"
    assert t1["exit_ts"] == BASE_TS + 242 * HOUR_MS  # Closed on bar 241, NOT bar 240
    assert res_1x["counters"]["partial_tp_fills"] == 1
    # Exact equity accounting invariant: final_equity - initial_equity == net_pnl
    assert math.isclose(
        res_1x["summary"]["final_equity"] - cfg_pbe_1x.initial_equity,
        res_1x["summary"]["net_pnl"],
        abs_tol=1e-4,
    )
    # 2x stress must strictly incur higher fees AND slippage than 1x
    assert res_2x["summary"]["total_fees"] > res_1x["summary"]["total_fees"]
    assert res_2x["summary"]["total_slippage"] > res_1x["summary"]["total_slippage"]
    assert res_2x["summary"]["net_pnl"] < res_1x["summary"]["net_pnl"]


def test_swing_breakout_guardrails_gap_cooldown_and_dual_drawdown() -> None:
    """Verify concurrency=3, tie-break, 5% risk cap, 6x4H cooldown, 120h gap safety, and dual-track MDD."""
    # 1. Concurrency cap (3) + deterministic tie-break across 4 simultaneous breakouts
    #    Make SYM_D strongest breakout, SYM_B second, SYM_C third (higher quote vol than SYM_A), SYM_A weakest
    post_hold = [(106.0, 107.0, 105.5, 106.5)] * 8
    bars_4sym = {
        "BTCUSDT": _build_breakout_1h_fixture(breakout_close=105.0, post_entry_1h_bars=post_hold, breakout_volume=1000.0),
        "ETHUSDT": _build_breakout_1h_fixture(breakout_close=107.0, post_entry_1h_bars=post_hold, breakout_volume=1000.0),
        "SOLUSDT": _build_breakout_1h_fixture(breakout_close=106.0, post_entry_1h_bars=post_hold, breakout_volume=3000.0),
        "BNBUSDT": _build_breakout_1h_fixture(breakout_close=109.0, post_entry_1h_bars=post_hold, breakout_volume=1000.0),
    }
    cfg_conc = SwingBreakoutConfig(
        symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"),
        max_concurrent_positions=3,
        portfolio_risk_cap=0.05,
        risk_per_trade_pct=0.02,
        bootstrap_n_boot=20,
    )
    res_conc = run_swing_breakout_backtest(bars_4sym, None, cfg_conc)
    entered_syms = {t["symbol"] for t in res_conc["trades"]}
    assert len(entered_syms) == 3
    assert "BTCUSDT" not in entered_syms  # Weakest breakout dropped by concurrency cap=3
    assert res_conc["counters"]["rejected_concurrency_cap"] >= 1
    assert res_conc["counters"]["scaled_down_by_risk_cap"] >= 1  # 3rd trade (2% + 2% + 2% = 6% > 5%) scaled down!

    # 2. 120h gap forced exit safety
    ser_gap_base = _build_breakout_1h_fixture(
        post_entry_1h_bars=[
            (106.0, 106.5, 105.5, 106.2),  # idx 240: enters
            (106.2, 106.8, 105.8, 106.4),  # idx 241: normal
            (108.0, 109.0, 107.5, 108.5),  # idx 242: shifted +120h -> must GAP_FORCED_EXIT at open=108.0
            (108.5, 109.0, 108.0, 108.5),
        ]
    )
    ts_gap = ser_gap_base.ts.copy()
    ts_gap[242:] += 120 * HOUR_MS
    ser_gap = OHLCVSeries(
        ts=ts_gap,
        open=ser_gap_base.open,
        high=ser_gap_base.high,
        low=ser_gap_base.low,
        close=ser_gap_base.close,
        volume=ser_gap_base.volume,
        timeframe_minutes=60,
        quote_volume=ser_gap_base.quote_volume,
    )
    res_gap = run_swing_breakout_backtest(
        {"SOLUSDT": ser_gap},
        None,
        SwingBreakoutConfig(symbols=("SOLUSDT",), bootstrap_n_boot=20),
    )
    assert res_gap["summary"]["gap_events"] >= 1
    assert res_gap["summary"]["gap_forced_exits"] == 1
    assert res_gap["trades"][0]["exit_reason"] == "GAP_FORCED_EXIT"

    # 3. Cooldown (6x4H = 24h) + Dual-track drawdown (would_halt_at_20pct_date vs enforce_drawdown_halt=True)
    # Trigger a quick stop-out loss at bar 240 using high risk_per_trade_pct=0.22 so DD > 20%,
    # followed immediately by another breakout 4 hours later (within 24h cooldown)
    post_dd = [
        (106.0, 106.2, 103.5, 104.0),  # idx 240: stopped out immediately for >20% DD
        (104.0, 105.0, 104.0, 105.0),
        (105.0, 107.0, 105.0, 107.0),
        (107.0, 112.0, 107.0, 111.5),  # idx 243: closes 4H bar at new high (would signal again within 24h!)
        (111.5, 112.5, 111.0, 112.0),  # idx 244: blocked by cooldown AND (when enabled) circuit breaker
        (112.0, 112.5, 111.5, 112.0),
        (112.0, 112.5, 111.5, 112.0),
        (112.0, 112.5, 111.5, 112.0),
    ]
    ser_dd = _build_breakout_1h_fixture(post_entry_1h_bars=post_dd)
    cfg_track = SwingBreakoutConfig(
        symbols=("ETHUSDT",),
        risk_per_trade_pct=0.22,
        portfolio_risk_cap=0.30,
        max_account_drawdown_pct=0.20,
        enforce_drawdown_halt=False,
        cooldown_4h_bars=6,
        bootstrap_n_boot=20,
    )
    cfg_halt = replace(cfg_track, enforce_drawdown_halt=True)
    res_track = run_swing_breakout_backtest({"ETHUSDT": ser_dd}, None, cfg_track)
    res_halt = run_swing_breakout_backtest({"ETHUSDT": ser_dd}, None, cfg_halt)

    assert res_track["summary"]["would_halt_at_20pct_date"] is not None
    assert res_track["summary"]["circuit_breaker_triggered"] is False
    assert res_track["counters"]["rejected_cooldown"] >= 1
    assert res_halt["summary"]["circuit_breaker_triggered"] is True
    assert res_halt["summary"]["would_halt_at_20pct_date"] == res_track["summary"]["would_halt_at_20pct_date"]


def test_swing_breakout_funding_is_only_selection_yaml_and_envelope() -> None:
    """Verify mixed funding cadence, IS-only S5/S6 selection, YAML loader, and ExploratoryResultEnvelope."""
    # 1. Mixed funding cadence (2h + 4h + 8h) on SOLUSDT
    ser_1h = _build_breakout_1h_fixture(
        post_entry_1h_bars=[(106.0, 107.0, 105.2, 106.5)] * 24,
    )
    entry_ts = BASE_TS + 240 * HOUR_MS
    funding_pairs = [
        (entry_ts + 2 * HOUR_MS, 0.0005),   # +2h
        (entry_ts + 6 * HOUR_MS, 0.0005),   # +4h
        (entry_ts + 14 * HOUR_MS, 0.0005),  # +8h
        (entry_ts + 22 * HOUR_MS, 0.0005),  # +8h
    ]
    cfg = SwingBreakoutConfig(symbols=("SOLUSDT",), bootstrap_n_boot=20)
    res1 = run_swing_breakout_backtest({"SOLUSDT": ser_1h}, {"SOLUSDT": funding_pairs}, cfg)
    res2 = run_swing_breakout_backtest({"SOLUSDT": ser_1h}, {"SOLUSDT": funding_pairs}, cfg)

    assert res1["stat_kind"] == "EXPLORATORY"
    assert res1["authorizes_orders"] is False
    assert res1["summary"]["total_funding"] < 0.0  # Long paid positive funding
    fdiag = res1["funding_diagnostics"]
    assert fdiag["status"] == str(FundingCoverageStatus.COMPLETE)
    assert fdiag["has_silent_zero_fallback"] is False
    assert fdiag["mixed_interval_slots"] >= 1

    # 2. Cost semantics & ExploratoryResultEnvelope closure + deterministic replay
    cost_binding = build_research_cost_binding(ENGINE, res1["spec"])
    assert cost_binding.engine_id == ENGINE
    env1 = adapt_exploratory_result(res1)
    env2 = adapt_exploratory_result(res2)
    assert env1.engine_id == ENGINE
    assert env1.stat_kind == "EXPLORATORY"
    assert env1.authorizes_orders is False
    closure = build_exploratory_closure_report(env1, replay_envelope=env2)
    assert closure["deterministic_replay_match"] is True

    # 3. IS-only selection invariance: flipping OOS metrics wildly must NEVER change winner
    fake_is_runs_a = {
        "S1_Trailing_Pure_VolNone": {
            "is_1x": {"summary": {"trades": 100, "expectancy_r": 0.12, "total_return": 0.40}},
            "is_2x": {"summary": {"trades": 100, "expectancy_r": 0.08, "total_return": 0.25}},
            "oos_1x": {"summary": {"trades": 50, "expectancy_r": -0.50, "total_return": -0.30}},
        },
        "S2_Trailing_Pure_VolExpand": {
            "is_1x": {"summary": {"trades": 80, "expectancy_r": 0.20, "total_return": 0.55}},
            "is_2x": {"summary": {"trades": 80, "expectancy_r": 0.15, "total_return": 0.40}},
            "oos_1x": {"summary": {"trades": 50, "expectancy_r": -0.90, "total_return": -0.60}},
        },
        "S3_Partial_BE_Trailing": {
            "is_1x": {"summary": {"trades": 100, "expectancy_r": 0.10, "total_return": 0.30}},
            "is_2x": {"summary": {"trades": 100, "expectancy_r": 0.05, "total_return": 0.15}},
            "oos_1x": {"summary": {"trades": 50, "expectancy_r": 5.00, "total_return": 10.00}},
        },
    }
    winner, board = select_best_is_scenario(fake_is_runs_a)
    assert winner == "S2_Trailing_Pure_VolExpand"
    assert len(board) == 3

    # 4. YAML config loading
    yaml_path = Path("config/research/swing_trend_breakout.yaml")
    loaded_cfg, constraints, study_meta = load_config_yaml(yaml_path)
    assert loaded_cfg.symbols == ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT")
    assert loaded_cfg.trend_ema_len == 50
    assert loaded_cfg.breakout_len == 20
    assert loaded_cfg.min_stop_pct == 0.015
    assert loaded_cfg.max_stop_pct == 0.045
    assert loaded_cfg.cooldown_4h_bars == 6
    assert isinstance(constraints["BTCUSDT"], PerpetualVenueConstraint)
    assert constraints["BTCUSDT"].min_notional == 100.0
    assert study_meta["pbo_n_blocks"] == 12
    # Verify strict_resample_ohlcv compatibility
    assert len(strict_resample_ohlcv(ser_1h, 240).series) > 0
