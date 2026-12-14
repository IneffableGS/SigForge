import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  fetchGianlucaWaveConfig,
  fetchGianlucaWaveRuns,
  parseGianlucaWaveApiError,
  resetGianlucaWaveConfig,
  runGianlucaWaveBacktest,
  saveGianlucaWaveConfig,
  type GianlucaWaveBacktestResult,
  type GianlucaWaveConfig,
  type GianlucaWaveConfigView,
} from '../../../api/gianlucaWave';
import {
  GianlucaWaveConfigPanel,
  autoMinIntradayBars,
  displayToPct,
  fmtNum,
  fmtPct,
  fmtUsdt,
  formatBarsDuration,
  isHighLeverage,
  pctToDisplay,
  verdictTone,
} from '../GianlucaWaveConfigPanel';

const SAMPLE_CONFIG: GianlucaWaveConfig = {
  symbols: ['BTCUSDT', 'ETHUSDT', 'SOLUSDT'],
  timeframe_minutes: 60,
  start_date: '2025-01-01',
  end_date: '2026-12-06',
  initial_equity: 130,
  direction_mode: 'both',

  equity_mode: 'compound_live_equity',
  risk_sizing_mode: 'scoring_kelly',
  risk_per_trade_pct: 0.015,
  max_risk_per_trade_pct: 0.02,
  max_leverage: 15,

  rr: 2.0,
  min_stop_pct: 0.006,
  max_stop_pct: 0.045,
  stop_buffer_atr: 0.2,
  min_breakout_atr: 0.15,
  volume_filter_mode: 'contracting',
  enable_struct_cap: true,
  allow_continuation_entries: true,

  max_concurrent_positions: 3,
  portfolio_risk_cap: 0.05,
  drawdown_basis: 'peak_equity',
  halt_on_max_drawdown: true,
  max_account_drawdown_pct: 0.2,
  enable_drawdown_risk_scaling: false,
  drawdown_derisk_threshold_pct: 0.1,
  drawdown_derisk_multiplier: 0.5,

  max_equity_cap_usdt: null,
  max_notional_per_symbol_usdt: null,
  value_area_mode: 'intraday_expanding',
  min_stop_policy: 'clamp',
  enable_atr_regime_filter: false,
  allowed_atr_pct_min: 25,
  allowed_atr_pct_max: 85,
  enable_bocpd: true,
  bocpd_max_regime_age: 60,
  enable_wave_exhaustion: true,
  exhaustion_scale: 0.5,
  enable_serial_filter: true,
  serial_filter_scope: 'per_symbol',
  min_quality_score: 0,
  max_trades_per_day_per_symbol: 3,
  symbol_loss_cooldown_bars: 6,
  portfolio_risk_policy: 'scale_down',
};

const SAMPLE_VIEW: GianlucaWaveConfigView = {
  engine: 'gianluca_wave_expectancy/1',
  kind: 'gianluca_wave_expectancy',
  stat_kind: 'EXPLORATORY',
  authorizes_orders: false,
  schema_version: 2,
  source: 'default_yaml',
  updated_at_utc: null,
  spec_sha256: 'a'.repeat(64),
  high_leverage_warning: false,
  config: SAMPLE_CONFIG,
  default_config: SAMPLE_CONFIG,
  bounds: {
    whitelisted_symbols: ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT'],
    default_core_symbols: ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT'],
    timeframe_minutes: [15, 60, 240],
    window_days: { min: 14, max_15m: 365, max_1h_4h: 2500 },
    max_leverage: { min: 1, max: 30, high_risk_warning_threshold: 15 },
  },
  execution_assumptions: {
    entry_fee_bps: 5,
    tp_fee_bps: 2,
    sl_fee_bps: 5,
    liquidation_fee_bps: 50,
    slippage_bps: 2,
    tp_slippage_bps: 0,
    tp_requires_strict_penetration: true,
    leverage_safety_factor: 0.45,
    kelly_fraction_scale: 0.25,
    auto_min_intraday_bars: 6,
  },
  available_local_symbols: ['BTCUSDT', 'ETHUSDT', 'SOLUSDT'],
  latest_local_date: '2026-12-06',
  empirical_risk_notice: {
    stat_kind: 'EXPLORATORY',
    authorizes_orders: false,
    historical_6y_status: 'INSUFFICIENT',
    isolated_from_live_books: ['S1', 'S2', 'S4'],
    high_leverage_warning_threshold: 15,
    summary_code: 'EXPLORATORY_OFFLINE_ONLY_NOT_CERTIFIED',
  },
};

const SAMPLE_BACKTEST_INSUFFICIENT: GianlucaWaveBacktestResult = {
  run_id: 'GW-20261207T150000Z-aaaaaaaa',
  created_at_utc: '2026-12-07T15:00:00+00:00',
  engine: 'gianluca_wave_expectancy/1',
  kind: 'gianluca_wave_expectancy',
  stat_kind: 'EXPLORATORY',
  authorizes_orders: false,
  spec_sha256: 'a'.repeat(64),
  config: SAMPLE_CONFIG,
  window: ['2025-01-01', '2026-12-06'],
  symbols_active: ['ETHUSDT', 'SOLUSDT'],
  high_leverage_warning: false,
  verdict: 'INSUFFICIENT',
  verdict_reasons: ['TRADES_BELOW_30(12)', 'NET_RETURN_2X_NON_POSITIVE'],
  cost_1x: {
    initial_equity: 130,
    final_equity: 121.4,
    peak_equity: 142.0,
    equity_mode: 'compound_live_equity',
    direction_mode: 'both',
    drawdown_basis: 'peak_equity',
    halt_on_max_drawdown: true,
    gross_pnl: 3.1,
    net_pnl: -8.6,
    gross_return: 0.0238,
    total_return: -0.0662,
    total_fees: 9.2,
    total_slippage: 2.1,
    total_funding: -0.4,
    trades: 12,
    virtual_trades: 20,
    win_rate: 0.3333,
    avg_win_r: 1.85,
    avg_loss_r: 1.02,
    payoff_ratio: null,
    expectancy_r: -0.11,
    expectancy_usdt: -0.72,
    sharpe_annualized: null,
    sortino_annualized: null,
    cagr: null,
    calmar: null,
    max_drawdown: 0.145,
    liquidation_count: 0,
    step_min_notional_rejections: 5,
    step_min_notional_rejection_rate: 0.25,
    step_min_notional_rejections_by_symbol: { BTCUSDT: 5 },
    bracket_leverage_downgrades: 0,
    clamped_by_max_notional_per_symbol: 0,
    derisked_entries_by_drawdown: 0,
    symbols_unlocked_after_compounding: {},
    circuit_breaker_triggered: false,
    circuit_breaker_ts_ms: null,
    would_halt_ts_ms: null,
    circuit_breaker_peak_equity: null,
    circuit_breaker_threshold_equity: null,
  },
  cost_2x: {
    initial_equity: 130,
    final_equity: 109.0,
    peak_equity: 138.0,
    equity_mode: 'compound_live_equity',
    direction_mode: 'both',
    drawdown_basis: 'peak_equity',
    halt_on_max_drawdown: true,
    gross_pnl: 3.1,
    net_pnl: -21.0,
    gross_return: 0.0238,
    total_return: -0.1615,
    total_fees: 18.4,
    total_slippage: 4.2,
    total_funding: -0.4,
    trades: 12,
    virtual_trades: 20,
    win_rate: 0.3333,
    avg_win_r: 1.8,
    avg_loss_r: 1.05,
    payoff_ratio: 1.71,
    expectancy_r: -0.22,
    expectancy_usdt: -1.75,
    sharpe_annualized: -0.82,
    sortino_annualized: -1.1,
    cagr: -0.09,
    calmar: null,
    max_drawdown: 0.21,
    liquidation_count: 0,
    step_min_notional_rejections: 5,
    step_min_notional_rejection_rate: 0.25,
    step_min_notional_rejections_by_symbol: { BTCUSDT: 5 },
    bracket_leverage_downgrades: 0,
    clamped_by_max_notional_per_symbol: 0,
    derisked_entries_by_drawdown: 0,
    symbols_unlocked_after_compounding: {},
    circuit_breaker_triggered: true,
    circuit_breaker_ts_ms: 1750000000000,
    would_halt_ts_ms: 1750000000000,
    circuit_breaker_peak_equity: 138.0,
    circuit_breaker_threshold_equity: 110.4,
  },
  circuit_breaker_date_1x: null,
  equity_curve_1x: [
    { date: '2025-01-01', ts_ms: 1735689600000, equity: 130, drawdown: 0 },
    { date: '2025-02-01', ts_ms: 1738368000000, equity: 121.4, drawdown: 0.066 },
  ],
  equity_curve_2x: [
    { date: '2025-01-01', ts_ms: 1735689600000, equity: 130, drawdown: 0 },
    { date: '2025-02-01', ts_ms: 1738368000000, equity: 109.0, drawdown: 0.161 },
  ],
  funding_diagnostics: {
    status: 'COMPLETE',
    total_active_day_slots: 18,
    observed_slots: 18,
    zero_rate_slots: 0,
    missing_slots: 0,
    coverage_ratio: 1.0,
    has_silent_zero_fallback: false,
    observed_intervals_hours: [8],
  },
  compounding_diagnostics: {
    equity_mode: 'compound_live_equity',
    drawdown_basis: 'peak_equity',
    halt_on_max_drawdown: true,
    peak_equity: 142.0,
    bracket_leverage_downgrades: 0,
    clamped_by_max_notional_per_symbol: 0,
    derisked_entries_by_drawdown: 0,
    step_min_notional_rejections_by_symbol: { BTCUSDT: 5 },
    symbols_unlocked_after_compounding: {},
    would_halt_ts_ms: null,
    circuit_breaker_peak_equity: null,
    circuit_breaker_threshold_equity: null,
  },
  execution_elapsed_ms: 142,
  execution_assumptions: SAMPLE_VIEW.execution_assumptions,
  empirical_risk_notice: SAMPLE_VIEW.empirical_risk_notice,
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('GianlucaWaveConfigPanel helpers & visual honesty', () => {
  it('never renders INSUFFICIENT/UNKNOWN as passing green ("up") and converts pct / bar durations cleanly', () => {
    expect(verdictTone('INSUFFICIENT')).toBe('warn');
    expect(verdictTone('INSUFFICIENT')).not.toBe('up');
    expect(verdictTone('UNKNOWN')).toBe('neutral');
    expect(verdictTone('PASS_EXPLORATORY')).toBe('sim');
    expect(verdictTone(null)).toBe('neutral');

    expect(fmtPct(null)).toBe('--');
    expect(fmtPct(Number.NaN)).toBe('--');
    expect(fmtNum(undefined)).toBe('--');
    expect(fmtUsdt(Number.POSITIVE_INFINITY)).toBe('--');

    expect(pctToDisplay(0.015)).toBe(1.5);
    expect(displayToPct(1.5)).toBe(0.015);
    expect(pctToDisplay(0.006)).toBe(0.6);
    expect(displayToPct(0.6)).toBe(0.006);

    expect(autoMinIntradayBars(15)).toBe(24);
    expect(autoMinIntradayBars(60)).toBe(6);
    expect(autoMinIntradayBars(240)).toBe(2);

    expect(formatBarsDuration(6, 60)).toBe('6h');
    expect(formatBarsDuration(6, 240)).toBe('24h');
    expect(formatBarsDuration(6, 15)).toBe('1.5h');
    expect(formatBarsDuration(48, 60)).toBe('2d (48h)');

    expect(isHighLeverage(15)).toBe(false);
    expect(isHighLeverage(16)).toBe(true);
    expect(isHighLeverage(30)).toBe(true);
  });

  it('renders clean core view with % inputs, collapsed advanced drawer, conditional fields hidden, and non-green INSUFFICIENT badge', () => {
    const html = renderToStaticMarkup(
      React.createElement(GianlucaWaveConfigPanel, {
        initialConfigView: SAMPLE_VIEW,
        initialBacktest: SAMPLE_BACKTEST_INSUFFICIENT,
        skipAutoLoad: true,
      }),
    );

    expect(html).toContain('EXPLORATORY');
    expect(html).toContain('authorizes_orders=false');
    expect(html).toContain('compound_live_equity');
    expect(html).toContain('peak_equity');
    expect(html).toContain('long_only');
    // Percentage inputs display human % values (1.5%, 0.6%, 20%) rather than raw decimals
    expect(html).toContain('value="1.5"');
    expect(html).toContain('value="0.6"');
    expect(html).toContain('value="20"');
    // Read-only execution assumptions & 2x cost stress toggle are visible
    expect(html).toContain('5bps');
    expect(html).toContain('0.45');
    // Conditional sub-fields hidden when disabled & advanced drawer collapsed by default
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain('value_area_mode');
    expect(html).not.toContain('intraday_expanding');
    // Missing values & honest verdict styling
    expect(html).toContain('--');
    expect(html).toContain('INSUFFICIENT');
    expect(html).toContain('TRADES_BELOW_30(12)');
    expect(html).toContain('data-tone="warn">INSUFFICIENT');
    expect(html).not.toContain('data-tone="up">INSUFFICIENT');
    expect(html).not.toContain('16x');
  });

  it('hides max_risk_per_trade_pct in fixed mode and renders conditional fields & bar durations in expanded advanced drawer', () => {
    const fixedView: GianlucaWaveConfigView = {
      ...SAMPLE_VIEW,
      config: {
        ...SAMPLE_CONFIG,
        timeframe_minutes: 240,
        risk_sizing_mode: 'fixed',
        max_risk_per_trade_pct: 0.037,
        enable_atr_regime_filter: false,
        enable_bocpd: true,
        bocpd_max_regime_age: 12,
        symbol_loss_cooldown_bars: 6,
      },
    };

    const html = renderToStaticMarkup(
      React.createElement(GianlucaWaveConfigPanel, {
        initialConfigView: fixedView,
        initialAdvancedOpen: true,
        skipAutoLoad: true,
      }),
    );

    expect(html).toContain('aria-expanded="true"');
    // 4h timeframe: auto cold-start = 2 bars, 12 bars = 2d (48h), 6 bars = 24h
    expect(html).toContain('2d (48h)');
    expect(html).toContain('24h');
    expect(html).toContain('intraday_expanding');
    // ATR percentile min/max inputs stay hidden while enable_atr_regime_filter is false
    expect(html).not.toContain('value="25"');
    expect(html).not.toContain('value="85"');
    // Kelly max risk cap input (3.7%) is hidden in fixed sizing mode
    expect(html).not.toContain('value="3.7"');
  });

  it('renders high-leverage liquidation risk alert when max_leverage > 15 and displays HTTP 422 field errors', () => {
    const highLevView: GianlucaWaveConfigView = {
      ...SAMPLE_VIEW,
      high_leverage_warning: true,
      config: { ...SAMPLE_CONFIG, max_leverage: 22 },
    };

    const html = renderToStaticMarkup(
      React.createElement(GianlucaWaveConfigPanel, {
        initialConfigView: highLevView,
        initialFieldErrors: [
          { field: 'max_leverage', message: 'Input should be less than or equal to 30' },
          { field: 'risk_per_trade_pct', message: 'Input should be less than or equal to 0.05' },
        ],
        skipAutoLoad: true,
      }),
    );

    expect(html).toContain('22x');
    expect(html).toContain('role="alert"');
    expect(html).toContain('max_leverage: Input should be less than or equal to 30');
    expect(html).toContain('risk_per_trade_pct: Input should be less than or equal to 0.05');
  });
});

describe('gianlucaWave API client contract & error parsing', () => {
  it('parses FastAPI 422 validation errors and 409 conflict details', () => {
    const err422 = parseGianlucaWaveApiError(422, {
      detail: [
        { loc: ['body', 'max_leverage'], msg: 'Input should be less than or equal to 30', type: 'less_than_equal' },
      ],
    });
    expect(err422.status).toBe(422);
    expect(err422.code).toBe('VALIDATION_ERROR');
    expect(err422.fieldErrors).toEqual([
      { field: 'max_leverage', message: 'Input should be less than or equal to 30' },
    ]);

    const err409 = parseGianlucaWaveApiError(409, {
      detail: { code: 'BACKTEST_IN_PROGRESS', message: 'Busy' },
    });
    expect(err409.status).toBe(409);
    expect(err409.code).toBe('BACKTEST_IN_PROGRESS');
  });

  it('calls exact backend routes for load, save, reset, backtest, and runs', async () => {
    const mockFetch = vi.fn().mockImplementation(async () => ({
      ok: true,
      status: 200,
      json: async () => SAMPLE_VIEW,
    }));
    vi.stubGlobal('fetch', mockFetch);

    await fetchGianlucaWaveConfig();
    await saveGianlucaWaveConfig(SAMPLE_CONFIG);
    await resetGianlucaWaveConfig();
    await runGianlucaWaveBacktest(SAMPLE_CONFIG, { cost_stress_2x: false });
    await fetchGianlucaWaveRuns();

    const calls = mockFetch.mock.calls.map(([url, init]) => ({
      url: String(url),
      method: (init as RequestInit | undefined)?.method ?? 'GET',
      body: (init as RequestInit | undefined)?.body ? String((init as RequestInit).body) : null,
    }));
    expect(calls.map(c => ({ url: c.url, method: c.method }))).toEqual([
      { url: '/api/research/gianluca-wave/config', method: 'GET' },
      { url: '/api/research/gianluca-wave/config', method: 'PUT' },
      { url: '/api/research/gianluca-wave/config/reset', method: 'POST' },
      { url: '/api/research/gianluca-wave/backtest', method: 'POST' },
      { url: '/api/research/gianluca-wave/runs?limit=20', method: 'GET' },
    ]);
    expect(calls[3]?.body).toContain('"cost_stress_2x":false');
  });
});
