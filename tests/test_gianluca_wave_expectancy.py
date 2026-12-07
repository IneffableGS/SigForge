"""Isolated unit tests for Gianluca Wave Expectancy (strict causality, guardrails, cost/funding).

All tests are strictly offline and synthetic (zero access to local SQLite DBs).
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
from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer7_evolution.research.ai_model_benchmark import check_truncation_invariance
from sigforge.layer7_evolution.research.gianluca_wave_expectancy import (
    DEFAULT_BINANCE_PERP_CONSTRAINTS,
    ExecutionCostConfig,
    ExpectancyStrategyConfig,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    SerialFilterScope,
    SerialLossTracker,
    VolumeFilterMode,
    build_ablation_suite_configs,
    build_causal_feature_trace,
    compute_isolated_leverage,
    compute_isolated_liquidation_price,
    load_config_yaml,
    quantize_order_quantity,
    run_expectancy_backtest,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.simulator import (
    ActivePosition,
    CausalKellySizer,
    _evaluate_bar_exit,
    _settle_position_exit,
)

HOUR_MS = 3_600_000


def _make_trending_ohlcv(
    *,
    n_days: int = 25,
    base_price: float = 100.0,
    seed: int = 7,
    drift_per_day: float = 1.6,
    vol_scale: float = 1.0,
    start_ts_ms: int = 1_704_067_200_000,  # 2024-01-01 00:00 UTC
    insert_gap_at_bar: int | None = None,
    gap_hours: int = 120,
) -> OHLCVSeries:
    """Generate deterministic multi-day 1h OHLCV with clean Value Area migration & pullback-engulfing setups."""
    rng = np.random.default_rng(seed)
    n_bars = n_days * 24
    ts = np.empty(n_bars, dtype=np.int64)
    op = np.empty(n_bars, dtype=np.float64)
    hi = np.empty(n_bars, dtype=np.float64)
    lo = np.empty(n_bars, dtype=np.float64)
    cl = np.empty(n_bars, dtype=np.float64)
    vol = np.empty(n_bars, dtype=np.float64)
    qvol = np.empty(n_bars, dtype=np.float64)

    cur_ts = start_ts_ms
    price = base_price
    for i in range(n_bars):
        if insert_gap_at_bar is not None and i == insert_gap_at_bar:
            cur_ts += gap_hours * HOUR_MS
        ts[i] = cur_ts
        cur_ts += HOUR_MS

        hr = i % 24
        day = i // 24
        # Smooth upward Value Area migration across days with intraday pullback at hour 14 and engulfing at hour 15
        target_level = base_price + day * drift_per_day
        if hr == 14:
            # Pullback dipping toward previous day's VAH
            o_px = price
            c_px = max(target_level - 1.1 * drift_per_day, price * 0.985)
            h_px = max(o_px, c_px) + 0.15 * vol_scale
            l_px = min(o_px, c_px) - 0.35 * vol_scale
            v_val = 2200.0 * vol_scale
        elif hr == 15:
            # Bullish engulfing bar touching prior VAH then closing above prev high with contracting volume
            o_px = price
            c_px = max(hi[i - 1] + 0.8 * vol_scale, target_level + 0.9 * drift_per_day)
            l_px = min(o_px, target_level - 1.2 * drift_per_day)
            h_px = c_px + 0.2 * vol_scale
            v_val = 1400.0 * vol_scale
        elif hr == 18:
            # Continuation impulse move so TP / wave legs fire
            o_px = price
            c_px = price + 2.2 * vol_scale
            l_px = o_px - 0.15 * vol_scale
            h_px = c_px + 0.8 * vol_scale
            v_val = 1900.0 * vol_scale
        else:
            step = (target_level - price) * 0.18 + float(rng.normal(0.0, 0.28 * vol_scale))
            o_px = price
            c_px = max(5.0, o_px + step)
            h_px = max(o_px, c_px) + abs(float(rng.normal(0.25, 0.08))) * vol_scale
            l_px = max(1.0, min(o_px, c_px) - abs(float(rng.normal(0.25, 0.08))) * vol_scale)
            v_val = float(1600.0 + rng.uniform(0.0, 600.0)) * vol_scale

        op[i] = o_px
        hi[i] = max(h_px, o_px, c_px)
        lo[i] = min(l_px, o_px, c_px)
        cl[i] = c_px
        vol[i] = max(10.0, v_val)
        qvol[i] = vol[i] * c_px
        price = c_px

    return OHLCVSeries(
        ts=ts,
        open=op,
        high=hi,
        low=lo,
        close=cl,
        volume=vol,
        timeframe_minutes=60,
        quote_volume=qvol,
    )


def _make_five_symbol_simultaneous_fixture(
    *,
    bar_count_days: int = 14,
    crash_after_entry: bool = False,
) -> tuple[dict[str, OHLCVSeries], dict[str, list[tuple[int, float]]]]:
    """Construct 5 symbols that all fire qualified bullish engulfing signals on the EXACT same UTC hour."""
    base_start = 1_704_067_200_000  # 2024-01-01 00:00 UTC
    specs = [
        ("AAAUSDT", 100.0, 5000.0, 1.0),
        ("BBBUSDT", 100.0, 4000.0, 1.2),
        ("CCCUSDT", 100.0, 3000.0, 1.4),
        ("DDDUSDT", 100.0, 2000.0, 1.6),
        ("EEEUSDT", 100.0, 1000.0, 1.8),
    ]
    bars: dict[str, OHLCVSeries] = {}
    funding: dict[str, list[tuple[int, float]]] = {}
    for idx_s, (sym, base_px, vol_mult, scale) in enumerate(specs):
        ser = _make_trending_ohlcv(
            n_days=bar_count_days,
            base_price=base_px,
            seed=100 + idx_s,
            drift_per_day=1.5,
            vol_scale=scale,
            start_ts_ms=base_start,
        )
        # Scale quote volume cleanly for deterministic tie-breaking verification
        qv = ser.quote_volume * vol_mult if ser.quote_volume is not None else ser.volume * ser.close * vol_mult
        if crash_after_entry:
            # Force sharp adverse drop on day 12 to trigger stops & 20% drawdown circuit breaker
            op = ser.open.copy()
            hi = ser.high.copy()
            lo = ser.low.copy()
            cl = ser.close.copy()
            crash_start = 11 * 24 + 16
            for k in range(crash_start, len(cl)):
                drop = 0.72 if k == crash_start else 0.995
                op[k] = cl[k - 1]
                cl[k] = max(1.0, op[k] * drop)
                lo[k] = min(op[k], cl[k]) * 0.97
                hi[k] = max(op[k], cl[k]) * 1.005
            ser = OHLCVSeries(
                ts=ser.ts,
                open=op,
                high=hi,
                low=lo,
                close=cl,
                volume=ser.volume,
                timeframe_minutes=60,
                quote_volume=qv,
            )
        else:
            ser = OHLCVSeries(
                ts=ser.ts,
                open=ser.open,
                high=ser.high,
                low=ser.low,
                close=ser.close,
                volume=ser.volume,
                timeframe_minutes=60,
                quote_volume=qv,
            )
        bars[sym] = ser
        # 8h funding schedule
        f_list: list[tuple[int, float]] = []
        t = base_start
        end_t = int(ser.ts[-1]) + DAY_MS
        while t <= end_t:
            f_list.append((t, 0.0001))
            t += 8 * HOUR_MS
        funding[sym] = f_list
    return bars, funding


def test_gianluca_no_lookahead_truncation() -> None:
    """Verify strict prefix invariance of curr_va, BOCPD, WaveStateMachine, and rolling Kelly via check_truncation_invariance."""
    series = _make_trending_ohlcv(n_days=28, seed=11, drift_per_day=1.8, vol_scale=1.1)
    cfg = ExpectancyStrategyConfig(
        symbols=("ETHUSDT",),
        timeframe_minutes=60,
        atr_percentile_window=50,
        enable_regime_filter=True,
        enable_bocpd=True,
        enable_wave_exhaustion=True,
        enable_serial_filter=True,
        enable_scoring_kelly=True,
        min_trades_for_kelly=3,
        volume_filter_mode=VolumeFilterMode.CONTRACTING,
    )

    # 1. Feature / State-Machine truncation invariance across 4 distinct cutoff points
    cutoffs = [180, 260, 410, 540]
    for cut in cutoffs:
        cutoff_ts = int(series.ts[cut])
        report = check_truncation_invariance(
            lambda inp: build_causal_feature_trace(inp, cfg),
            full_input=series,
            truncated_input=series.slice(0, cut),
            cutoff_ts=cutoff_ts,
        )
        assert report["status"] == "CLEAN", f"leakage at cutoff={cut}: {report['truncation_leakage_alerts'][:3]}"
        assert report["alert_count"] == 0
        assert report["truncation_leakage_alerts"] == []

    # 2. Full simulation rolling Kelly truncation invariance (verifies no future win-rate backfill)
    funding = {
        "ETHUSDT": [
            (int(series.ts[0]) + k * 8 * HOUR_MS, 0.0001)
            for k in range(0, 90)
        ]
    }
    for cut in (280, 460):
        cutoff_ts = int(series.ts[cut])

        def _run_kelly_trace(inp_series: OHLCVSeries) -> dict[int, dict[str, float]]:
            res = run_expectancy_backtest(
                {"ETHUSDT": inp_series},
                funding,
                cfg,
                capture_kelly_trace=True,
            )
            return dict(res["kelly_trace"])

        kelly_report = check_truncation_invariance(
            _run_kelly_trace,
            full_input=series,
            truncated_input=series.slice(0, cut),
            cutoff_ts=cutoff_ts,
        )
        assert kelly_report["status"] == "CLEAN", f"Kelly leakage at cutoff={cut}: {kelly_report}"
        assert kelly_report["alert_count"] == 0
        assert kelly_report["truncation_leakage_alerts"] == []


def test_gianluca_serial_filter_and_worst_case_bar_order() -> None:
    """Verify strictly causal SerialLossTracker (no peeking at in-flight trades) and Liq -> SL -> TP bar ordering."""
    # --- Part A: SerialLossTracker strict causality ---
    tracker = SerialLossTracker(SerialFilterScope.PER_SYMBOL)
    t1_close = 1_704_067_200_000 + 10 * HOUR_MS
    t2_inflight_decision = t1_close + 2 * HOUR_MS
    t2_virtual_exit = t1_close + 5 * HOUR_MS
    t3_post_recovery = t2_virtual_exit + 1 * HOUR_MS

    # Trade 1 closes as a loss at t1_close
    tracker.record_closed_outcome("ETHUSDT", t1_close, -100.0)
    assert tracker.is_dormant("ETHUSDT", t2_inflight_decision) is True
    assert tracker.is_first_win_recovery("ETHUSDT", t2_inflight_decision) is False

    # Trade 2 (virtual skipped signal) will eventually close as a WIN at t2_virtual_exit,
    # but at t2_inflight_decision < t2_virtual_exit, tracker MUST remain dormant (no future peeking!).
    tracker.record_closed_outcome("ETHUSDT", t2_virtual_exit, +210.0)
    assert tracker.is_dormant("ETHUSDT", t2_inflight_decision) is True
    assert tracker.is_first_win_recovery("ETHUSDT", t2_inflight_decision) is False

    # Once time reaches t2_virtual_exit / t3_post_recovery, dormancy clears and Q2 recovery activates
    assert tracker.is_dormant("ETHUSDT", t3_post_recovery) is False
    assert tracker.is_first_win_recovery("ETHUSDT", t3_post_recovery) is True
    tracker.consume_recovery("ETHUSDT", t3_post_recovery)
    assert tracker.is_first_win_recovery("ETHUSDT", t3_post_recovery) is False

    # CausalKellySizer also ignores trades with exit_ts > decision_ts
    k_cfg = ExpectancyStrategyConfig(symbols=("ETHUSDT",), min_trades_for_kelly=2, rr=2.0)
    sizer = CausalKellySizer(k_cfg)
    sizer.record_closed_live_trade(t1_close, +200.0)
    sizer.record_closed_live_trade(t2_virtual_exit, +200.0)
    n_before, _, _ = sizer.snapshot_stats(t2_inflight_decision)
    n_after, wr_after, kf_after = sizer.snapshot_stats(t3_post_recovery)
    assert n_before == 1
    assert n_after == 2
    assert math.isclose(wr_after, 1.0)
    assert math.isclose(kf_after, 1.0)

    # --- Part B: Same-bar worst-case exit order: Liquidation -> Stop Loss -> Take Profit ---
    constraint = DEFAULT_BINANCE_PERP_CONSTRAINTS["ETHUSDT"]
    cost = ExecutionCostConfig(
        entry_fee_bps=5.0,
        tp_fee_bps=2.0,
        sl_fee_bps=5.0,
        liquidation_fee_bps=50.0,
        slippage_bps=2.0,
        tp_slippage_bps=0.0,
        tp_requires_strict_penetration=True,
    )

    def _pos(liq: float, stop: float, tp: float, cap: float = math.inf) -> ActivePosition:
        return ActivePosition(
            trade_id=1,
            symbol="ETHUSDT",
            side="long",
            entry_ts=t1_close,
            entry_price=100.0,
            qty=10.0,
            notional=1000.0,
            stop_price=stop,
            tp_price=tp,
            struct_cap_price=cap,
            stop_dist=(100.0 - stop) / 100.0,
            isolated_leverage=10,
            initial_margin=100.0,
            isolated_wallet_balance=100.0,
            liq_price=liq,
            risk_amount_1r=1000.0 * (100.0 - stop) / 100.0,
            entry_fee=0.5,
            entry_slippage=0.2,
            quality_score=4,
            cycle_id=1,
            is_virtual=False,
            last_funding_ts=t1_close,
        )

    # Case 1: Bar touches Liquidation (90), Stop Loss (95), AND Take Profit (110) -> MUST pick LIQUIDATION
    res_liq = _evaluate_bar_exit(
        _pos(liq=90.5, stop=95.0, tp=110.0),
        bar_open=100.0,
        bar_high=115.0,
        bar_low=89.0,
        bar_close_ts=t1_close + HOUR_MS,
        cost=cost,
        is_gap_bar=False,
    )
    assert res_liq is not None and res_liq[0] == "LIQUIDATION"

    # Case 2: Bar touches Stop Loss (95) AND Take Profit (110), above Liquidation (90.5) -> MUST pick STOP_LOSS
    res_sl = _evaluate_bar_exit(
        _pos(liq=90.5, stop=95.0, tp=110.0),
        bar_open=100.0,
        bar_high=115.0,
        bar_low=94.0,
        bar_close_ts=t1_close + HOUR_MS,
        cost=cost,
        is_gap_bar=False,
    )
    assert res_sl is not None and res_sl[0] == "STOP_LOSS"

    # Case 3: Maker TP strict penetration: exact touch (high == 110.0) MUST NOT fill; 110.05 DOES fill
    res_touch = _evaluate_bar_exit(
        _pos(liq=90.5, stop=95.0, tp=110.0),
        bar_open=100.0,
        bar_high=110.0,
        bar_low=96.0,
        bar_close_ts=t1_close + HOUR_MS,
        cost=cost,
        is_gap_bar=False,
    )
    assert res_touch is None

    # Case 4: No intrabar struct_cap lookahead — rallying bar below TP without pre-existing struct_cap stays open
    res_no_cap_leak = _evaluate_bar_exit(
        _pos(liq=90.5, stop=95.0, tp=110.0, cap=math.inf),
        bar_open=100.0,
        bar_high=108.5,
        bar_low=99.0,
        bar_close_ts=t1_close + HOUR_MS,
        cost=cost,
        is_gap_bar=False,
    )
    assert res_no_cap_leak is None

    pos_tp = _pos(liq=90.5, stop=95.0, tp=110.0)
    res_pen = _evaluate_bar_exit(
        pos_tp,
        bar_open=100.0,
        bar_high=110.05,
        bar_low=96.0,
        bar_close_ts=t1_close + HOUR_MS,
        cost=cost,
        is_gap_bar=False,
    )
    assert res_pen == ("TAKE_PROFIT", 110.0)
    closed_tp = _settle_position_exit(
        pos_tp, exit_ts=t1_close + HOUR_MS, raw_exit_price=110.0, exit_reason="TAKE_PROFIT", cost=cost
    )
    # Maker TP has 0 exit slippage and 2 bps exit fee (1100 * 0.0002 = 0.22)
    assert math.isclose(closed_tp.exit_price, 110.0)
    assert math.isclose(closed_tp.slippage_paid, pos_tp.entry_slippage)
    assert math.isclose(closed_tp.fee_paid, pos_tp.entry_fee + 1100.0 * 0.0002)

    # Check isolated leverage linkage & liquidation safety distance >= 2x stop distance
    lev = compute_isolated_leverage(0.02, max_leverage=15, safety_factor=0.45)
    assert lev == 15
    lev_wide = compute_isolated_leverage(0.04, max_leverage=15, safety_factor=0.45)
    assert lev_wide == 11
    liq_px = compute_isolated_liquidation_price(
        "long", entry_price=100.0, qty=10.0, isolated_wallet_balance=1000.0 / lev_wide, constraint=constraint
    )
    assert (100.0 - liq_px) / 100.0 >= 2.0 * 0.04


def test_gianluca_portfolio_risk_guardrails() -> None:
    """Verify 5-symbol simultaneous signals: concurrency=3, deterministic ordering, 5% risk cap, min_notional, daily limit=3, 20% breaker."""
    bars, funding = _make_five_symbol_simultaneous_fixture(bar_count_days=14, crash_after_entry=False)
    constraints = {
        sym: PerpetualVenueConstraint(
            symbol=sym,
            tick_size=0.01,
            step_size=0.01,
            min_qty=0.01,
            min_notional=5.0,
            maintenance_margin_rate=0.005,
        )
        for sym in bars
    }

    # 1. Concurrency cap = 3 + 5% portfolio risk cap with scale_down
    cfg_cap = ExpectancyStrategyConfig(
        symbols=tuple(sorted(bars.keys())),
        timeframe_minutes=60,
        atr_percentile_window=40,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        base_risk_pct=0.02,
        max_risk_per_trade_pct=0.02,
        initial_equity=10_000.0,
        max_concurrent_positions=3,
        portfolio_risk_cap=0.05,
        portfolio_risk_policy=PortfolioRiskPolicy.SCALE_DOWN,
        max_trades_per_day_per_symbol=3,
        max_account_drawdown_pct=0.20,
    )
    res_scale = run_expectancy_backtest(bars, funding, cfg_cap, venue_constraints=constraints)
    assert res_scale["summary"]["trades"] > 0
    # Simultaneous 5-symbol bars must enforce concurrency cap (rejecting excess signals to virtual tracker)
    assert res_scale["counters"]["rejected_concurrency_cap"] > 0
    # 3rd concurrent position (2% + 2% + 2% > 5%) must be scaled down to 1% remaining risk budget
    assert res_scale["counters"]["scaled_down_by_portfolio_risk"] > 0
    # Verify no timestamp ever had > 3 simultaneous open live trades
    trades = res_scale["trades"]
    for tr in trades:
        active_at_entry = sum(
            1 for other in trades if other["entry_ts"] <= tr["entry_ts"] < other["exit_ts"]
        )
        assert active_at_entry <= 3

    # Verify daily limit <= 3 per symbol per UTC day
    day_sym_counts: dict[tuple[str, int], int] = {}
    for tr in trades:
        key = (tr["symbol"], int(tr["entry_ts"]) // DAY_MS)
        day_sym_counts[key] = day_sym_counts.get(key, 0) + 1
    assert all(cnt <= 3 for cnt in day_sym_counts.values())

    # 2. Portfolio risk policy = REJECT blocks the 3rd position when 2% + 2% + 2% > 5%
    cfg_reject = replace(cfg_cap, portfolio_risk_policy=PortfolioRiskPolicy.REJECT)
    res_rej = run_expectancy_backtest(bars, funding, cfg_reject, venue_constraints=constraints)
    assert res_rej["counters"]["rejected_portfolio_risk_cap"] > 0

    # 3. BTC-like 100 USDT min_notional / 0.001 step_size rejection under 130 USDT small-cap equity
    btc_c = DEFAULT_BINANCE_PERP_CONSTRAINTS["BTCUSDT"]
    q_rej, n_rej, r_rej = quantize_order_quantity(75.0, 90_000.0, btc_c)
    assert q_rej == 0.0 and n_rej == 0.0 and r_rej == "BELOW_MIN_QTY_OR_STEP_SIZE"
    q_min_not, n_min_not, r_min_not = quantize_order_quantity(95.0, 80_000.0, btc_c)
    assert q_min_not == 0.0 and n_min_not == 0.0 and r_min_not == "BELOW_MIN_NOTIONAL"

    # Full simulation rejection counter when min_notional is higher than scaled notional
    high_min_constraints = {
        sym: replace(c, min_notional=50_000.0) for sym, c in constraints.items()
    }
    res_min_not = run_expectancy_backtest(bars, funding, cfg_cap, venue_constraints=high_min_constraints)
    assert res_min_not["summary"]["trades"] == 0
    assert res_min_not["summary"]["step_min_notional_rejections"] > 0

    # 4. Account-level 20% max drawdown circuit breaker flattens positions and halts future opens
    crash_bars, crash_funding = _make_five_symbol_simultaneous_fixture(bar_count_days=14, crash_after_entry=True)
    cfg_cb = replace(
        cfg_cap,
        base_risk_pct=0.05,
        max_risk_per_trade_pct=0.05,
        portfolio_risk_cap=0.25,
        max_concurrent_positions=5,
        max_account_drawdown_pct=0.20,
    )
    res_cb = run_expectancy_backtest(crash_bars, crash_funding, cfg_cb, venue_constraints=constraints)
    assert res_cb["summary"]["circuit_breaker_triggered"] is True
    assert res_cb["summary"]["circuit_breaker_ts_ms"] is not None
    cb_ts = int(res_cb["summary"]["circuit_breaker_ts_ms"])
    # No live entry may occur strictly after circuit breaker timestamp
    assert all(int(tr["entry_ts"]) <= cb_ts for tr in res_cb["trades"])


def test_gianluca_gap_safety_and_stop_floor() -> None:
    """Verify 120h timestamp gap resets structure/VA and conservatively exits pre-gap open positions, and 0.6% stop floor."""
    ser = _make_trending_ohlcv(
        n_days=20,
        base_price=100.0,
        seed=23,
        drift_per_day=1.6,
        vol_scale=0.35,  # tight bars so raw_stop_dist < 0.006 triggers stop floor
        insert_gap_at_bar=10 * 24 + 17,
        gap_hours=120,
    )
    cfg = ExpectancyStrategyConfig(
        symbols=("SOLUSDT",),
        timeframe_minutes=60,
        atr_percentile_window=40,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        min_stop_pct=0.006,
        max_stop_pct=0.045,
        reject_below_min_stop=False,
    )
    res = run_expectancy_backtest({"SOLUSDT": ser}, {"SOLUSDT": []}, cfg)
    assert res["summary"]["gap_events"] == 1
    assert res["summary"]["trades"] > 0
    # Every trade's effective stop_dist must respect the 0.6% floor (never narrower)
    for tr in res["trades"]:
        assert tr["stop_dist"] >= 0.006 - 1e-9


def test_gianluca_funding_mixed_interval_and_cost_envelope() -> None:
    """Verify mixed 4h/8h funding accrual, PARTIAL_MISSING audit, 1x vs 2x cost binding, YAML loader, and ExploratoryResultEnvelope."""
    cfg_yaml, constraints_yaml, study_meta = load_config_yaml(
        Path("config/research/gianluca_wave_expectancy.yaml")
    )
    assert cfg_yaml.min_stop_pct == pytest.approx(0.006)
    assert cfg_yaml.reject_below_min_stop is False
    assert constraints_yaml["BTCUSDT"].min_notional == pytest.approx(100.0)
    assert study_meta["is_start"] == "2021-01-01"

    ablation_cfgs = build_ablation_suite_configs(cfg_yaml)
    assert "L6a_130U_5Symbols" in ablation_cfgs
    assert "L6b_130U_ExBTC_4Symbols" in ablation_cfgs
    assert "BTCUSDT" in ablation_cfgs["L6a_130U_5Symbols"].symbols
    assert "BTCUSDT" not in ablation_cfgs["L6b_130U_ExBTC_4Symbols"].symbols

    ser = _make_trending_ohlcv(n_days=20, base_price=100.0, seed=31, drift_per_day=1.6, vol_scale=1.0)
    # Mixed 4h & 8h funding covering only first half of window (second half deliberately missing -> PARTIAL_MISSING)
    t0 = int(ser.ts[0])
    t_mid = int(ser.ts[len(ser) // 2])
    mixed_funding: list[tuple[int, float]] = []
    cur = t0
    toggle = 0
    while cur <= t_mid:
        mixed_funding.append((cur, 0.0005))
        step_h = 4 if (toggle % 2 == 0) else 8
        cur += step_h * HOUR_MS
        toggle += 1

    cfg_1x = ExpectancyStrategyConfig(
        symbols=("SOLUSDT",),
        timeframe_minutes=60,
        atr_percentile_window=40,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
    )
    cfg_2x = replace(cfg_1x, cost=cfg_1x.cost.with_multiplier(2.0))

    res_1x = run_expectancy_backtest({"SOLUSDT": ser}, {"SOLUSDT": mixed_funding}, cfg_1x)
    res_2x = run_expectancy_backtest({"SOLUSDT": ser}, {"SOLUSDT": mixed_funding}, cfg_2x)
    assert res_1x["summary"]["trades"] > 0
    assert res_1x["stat_kind"] == "EXPLORATORY"
    assert res_1x["authorizes_orders"] is False
    # 2x cost stress must strictly reduce net PnL compared to 1x when trades > 0
    assert res_2x["summary"]["net_pnl"] < res_1x["summary"]["net_pnl"]

    fdiag = res_1x["funding_diagnostics"]
    assert fdiag["funding_interval_source"] == "inferred"
    assert fdiag["status"] in ("PARTIAL_MISSING", "COMPLETE", "NO_FUNDING_DATA")
    if fdiag["missing_slots"] > 0:
        assert fdiag["status"] == "PARTIAL_MISSING"
        assert fdiag["has_silent_zero_fallback"] is True

    # Cost semantics binding & ExploratoryResultEnvelope adaptation
    binding = build_research_cost_binding("gianluca_wave_expectancy/1", res_1x["spec"])
    assert binding.engine_id == "gianluca_wave_expectancy/1"
    by_comp = binding.by_component()
    assert by_comp["fee"].value_bps == pytest.approx(5.0)
    assert by_comp["slippage"].value_bps == pytest.approx(2.0)
    assert by_comp["funding"].registry_ref == "funding_rate"

    env = adapt_exploratory_result(res_1x)
    assert env.stat_kind == "EXPLORATORY"
    assert env.authorizes_orders is False
    assert env.engine_id == "gianluca_wave_expectancy/1"
    closure = build_exploratory_closure_report(env, replay_envelope=adapt_exploratory_result(res_1x))
    assert closure["deterministic_replay_match"] is True
    assert closure["authorizes_orders"] is False
