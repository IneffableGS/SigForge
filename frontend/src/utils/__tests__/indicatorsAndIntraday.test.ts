import { describe, expect, it } from 'vitest';

import {
  buildIntradayBody,
  buildParamsFromSchema,
  buildStrictIntradayBody,
  canCheckIntradaySpec,
  canProposeIntradaySpec,
  computeGateState,
  EMPTY_CONFIRMATION_STATE,
  emptyIntradayDraft,
  extractDraftValues,
  formatSymbolSources,
  getEffectiveParamClass,
  isFieldApplicable,
  validateDraftLocally,
  type ConfirmationState,
  type IntradayForm,
  type IntradayStrategyMeta,
  type ParamSchemaField,
} from '../intradaySpecs';
import { calculateBB, calculateEMA } from '../math';

describe('TradingView math overlay helpers', () => {
  it('computes SMA-seeded EMA matching TradingView ta.ema', () => {
    const closes = [10, 12, 11, 13, 15];
    const ema3 = calculateEMA(closes, 3);
    expect(ema3[0]).toBeUndefined();
    expect(ema3[1]).toBeUndefined();
    const seed = (10 + 12 + 11) / 3;
    expect(ema3[2]).toBeCloseTo(seed, 8);
    expect(ema3[3]).toBeCloseTo(0.5 * 13 + 0.5 * seed, 8);
  });

  it('computes Bollinger Bands using population std (ddof=0)', () => {
    const closes = [10, 12, 14, 16];
    const bands = calculateBB(closes, 4, 2.0);
    expect(bands.basis[3]).toBeCloseTo(13, 8);
    const sd = Math.sqrt((9 + 1 + 1 + 9) / 4);
    expect(bands.upper[3]).toBeCloseTo(13 + 2 * sd, 8);
    expect(bands.lower[3]).toBeCloseTo(13 - 2 * sd, 8);
  });
});

describe('intraday strategy spec builders', () => {
  it('validates readiness, auto-generates name/owner, and builds leverage-aware realistic payload', () => {
    const d = {
      ...emptyIntradayDraft(),
      symbol: 'btcusdt',
      start: '2025-01-01',
      end: '2025-01-07',
      preset_resistance_text: '95000-95500; 98000-98500',
    };
    expect(canCheckIntradaySpec(d)).toBe(true);
    expect(canProposeIntradaySpec(d)).toBe(true);

    const body = buildIntradayBody(d, false);
    expect(body.symbol).toBe('BTCUSDT');
    expect(body.name).toBe('BTCUSDT · divergence_reversal · 5m');
    expect(body.submitted_by).toBe('owner');
    expect(body.strategy_id).toBe('divergence_reversal');
    expect(body.dry_run).toBe(false);
    expect(body.instrument).toMatchObject({
      commission_bps: 4.0,
      slippage_bps: 2.0,
      funding_bps_per_8h: 1.0,
    });
    expect(body.risk).toMatchObject({
      initial_equity: 100000,
      max_leverage: 3,
      risk_per_trade: 500,
    });
    expect(body.params).toMatchObject({
      trigger_mode: 'trade',
      tp1_position_ratio: 0.5,
      preset_resistance_zones: [
        [95000, 95500],
        [98000, 98500],
      ],
    });
  });

  it('builds ma_crossover_intraday payload with TradingView MA settings', () => {
    const d = {
      ...emptyIntradayDraft(),
      strategy_id: 'ma_crossover_intraday' as const,
      symbol: 'ETHUSDT',
      start: '2025-01-01',
      end: '2025-01-07',
      ma_type: 'sma' as const,
      fast_length: '20',
      slow_length: '50',
      submitted_by: 'tester',
    };
    const body = buildIntradayBody(d, true);
    expect(body.dry_run).toBe(true);
    expect(body.params).toEqual({
      exec_timeframe_minutes: 5,
      ma_type: 'sma',
      fast_length: 20,
      slow_length: 50,
    });
  });

  it('builds configurable_ta_rule payload cleanly with HTF filter and R:R exit settings', () => {
    const d = {
      ...emptyIntradayDraft(),
      strategy_id: 'configurable_ta_rule' as const,
      symbol: 'BTCUSDT',
      start: '2025-01-01',
      end: '2025-01-10',
      signal_kind: 'bb_reversion' as const,
      htf_filter_mode: 'supertrend' as const,
      stop_mode: 'swing' as const,
      submitted_by: 'owner',
    };
    const body = buildIntradayBody(d, false);
    expect(body.strategy_id).toBe('configurable_ta_rule');
    expect(body.params).toMatchObject({
      signal_kind: 'bb_reversion',
      htf_filter_mode: 'supertrend',
      stop_mode: 'swing',
      move_to_breakeven_on_tp1: true,
    });
  });

  it('builds generic_strategy payload and schema-driven parameter map cleanly', () => {
    const d = {
      ...emptyIntradayDraft(),
      strategy_id: 'generic_strategy',
      symbol: 'ETHUSDT',
      start: '2025-02-01',
      end: '2025-02-15',
      submitted_by: 'owner',
    };
    const body = buildIntradayBody(d, false);
    expect(body.strategy_id).toBe('generic_strategy');
    expect(Array.isArray((body.params as Record<string, unknown>).indicators)).toBe(true);
    expect(Array.isArray((body.params as Record<string, unknown>).long_entry_rules)).toBe(true);

    const norm = buildParamsFromSchema(
      {
        strategy_id: 'custom_plugin',
        name: 'Custom Plugin',
        description: 'test',
        default_params: { exec_timeframe_minutes: 5, lookback: 20, ratio: 0.5, zones: [] },
        param_schema: [
          { key: 'lookback', label: 'LB', group: 'signal', type: 'int', default: 20 },
          { key: 'ratio', label: 'R', group: 'entry', type: 'float', default: 0.5 },
          { key: 'zones', label: 'Z', group: 'filter', type: 'zones', default: [] },
        ],
      },
      { lookback: '34.4', ratio: '0.35', zones: '100-110; 120-130' },
      15,
    );
    expect(norm).toEqual({
      exec_timeframe_minutes: 15,
      lookback: 34,
      ratio: 0.35,
      zones: [
        [100, 110],
        [120, 130],
      ],
    });
  });

  it('formats multi-timeframe symbol sources safely from backend coverage shape', () => {
    expect(
      formatSymbolSources({
        sources: ['1m', '15m'],
        timeframes: {
          '1': { bars: 1200, start: '2026-10-01', end: '2026-10-10' },
          '15': { bars: 96, start: '2026-10-01', end: '2026-10-10' },
        },
      }),
    ).toBe('1m:1,200 · 15m:96');
    expect(formatSymbolSources({ sources: ['1m', '60m'] })).toBe('1m · 60m');
    expect(formatSymbolSources(null)).toBeNull();
  });

  it('evaluates conditional visibility, unknown-symbol manual downgrade, gate state machine, and strict payload', () => {
    const depField: ParamSchemaField = {
      key: 'tp1_atr_mult',
      label: 'TP1 ATR',
      group: 'risk_exit',
      type: 'float',
      default: 2.0,
    };
    depField.depends_on = { tp_mode: 'atr' };
    expect(isFieldApplicable(depField, { tp_mode: 'rr' })).toBe(false);
    expect(isFieldApplicable(depField, { tp_mode: 'atr' })).toBe(true);

    const tickField: ParamSchemaField = {
      key: 'tick_size',
      scope: 'instrument',
      label: 'Tick',
      group: 'contract',
      step: 7,
      param_class: 'auto',
      type: 'float',
      default: 0.1,
    };
    expect(
      getEffectiveParamClass(
        tickField,
        {
          symbol: 'BTCUSDT',
          start: '2025-01-01',
          end: '2025-01-10',
          start_ts: 1735689600000,
          end_ts: 1736467200000,
          bars: 1000,
          instrument_profile: {
            symbol: 'BTCUSDT',
            auto_resolved: true,
            source: 'binance',
            catalog_version: '1',
            tick_size: 0.1,
            point_value: 1,
            qty_step: 0.001,
            min_qty: 0.001,
          },
        },
        { tick_size: 0.1 },
      ),
    ).toBe('auto');
    expect(
      getEffectiveParamClass(
        tickField,
        {
          symbol: 'NEWCOINUSDT',
          start: '2025-01-01',
          end: '2025-01-10',
          start_ts: 1735689600000,
          end_ts: 1736467200000,
          bars: 1000,
          instrument_profile: {
            symbol: 'NEWCOINUSDT',
            auto_resolved: false,
            source: 'unknown_manual_required',
            catalog_version: '1',
            tick_size: null,
            point_value: null,
            qty_step: null,
            min_qty: null,
          },
        },
        { tick_size: 0.01 },
      ),
    ).toBe('manual');

    const strategyMeta: IntradayStrategyMeta = {
      strategy_id: 'divergence_reversal',
      version: 'divergence_reversal/2.0',
      name: 'Divergence',
      description: 'desc',
      default_params: {
        exec_timeframe_minutes: 5,
        divergence_timeframe_minutes: 5,
        trigger_mode: 'close',
        fib_entry_ratio: 0.236,
        enable_orderflow_confirm: false,
      },
      param_schema: [
        {
          key: 'divergence_timeframe_minutes',
          scope: 'params',
          label: 'Div TF',
          group: 'timeframe',
          step: 1,
          param_class: 'manual',
          type: 'select',
          default: 5,
        },
        {
          key: 'trigger_mode',
          scope: 'params',
          label: 'Trigger',
          group: 'entry',
          step: 3,
          param_class: 'manual',
          type: 'select',
          default: 'close',
        },
        {
          key: 'fib_entry_ratio',
          scope: 'params',
          label: 'Fib Entry',
          group: 'entry',
          step: 3,
          param_class: 'recommended',
          type: 'float',
          default: 0.236,
          recommended_value: 0.236,
        },
        {
          key: 'enable_orderflow_confirm',
          scope: 'params',
          label: 'Orderflow',
          group: 'filter',
          step: 2,
          param_class: 'manual',
          type: 'bool',
          default: false,
        },
      ],
    };

    const form: IntradayForm = {
      engine: 'intraday_backtest/1',
      symbols: [
        {
          symbol: 'BTCUSDT',
          start: '2025-01-01',
          end: '2025-01-10',
          start_ts: 1735689600000,
          end_ts: 1736467200000,
          bars: 14400,
          sources: ['1m'],
          data_version: 'dataver12345',
          timeframes: { '1': { bars: 14400, start: '2025-01-01', end: '2025-01-10' } },
          capabilities: { has_taker_buy_volume: false, has_spread: false, has_session_tags: false },
          instrument_profile: {
            symbol: 'BTCUSDT',
            auto_resolved: true,
            source: 'binance_usdt_perp_catalog',
            catalog_version: '2026-11-23.2',
            tick_size: 0.1,
            point_value: 1,
            qty_step: 0.001,
            min_qty: 0.001,
          },
        },
      ],
      strategies: [strategyMeta],
      exec_timeframes: [1, 5, 15, 60, 240],
      default_instrument: {},
      default_risk: {},
      spec_core_schema: [
        { key: 'symbol', scope: 'spec', label: 'Symbol', group: 'scope', step: 1, param_class: 'manual', type: 'select', default: '' },
        { key: 'name', scope: 'spec', label: 'Name', group: 'scope', step: 1, param_class: 'recommended', type: 'text', default: '', recommended_value: '' },
      ],
      instrument_schema: [
        tickField,
        { key: 'slippage_ticks', scope: 'instrument', label: 'SlipTicks', group: 'cost', step: 3, param_class: 'recommended', type: 'float', default: 0, recommended_value: 0 },
        { key: 'opening_avoidance_minutes', scope: 'instrument', label: 'OpenAvoid', group: 'session', step: 2, param_class: 'manual', type: 'int', default: 0 },
        { key: 'session_open_utc_minutes', scope: 'instrument', label: 'SessOpen', group: 'session', step: 2, param_class: 'recommended', type: 'optional_int', default: null, recommended_value: null },
      ],
      risk_schema: [
        { key: 'slippage_limit_ticks', scope: 'risk', label: 'SlipLim', group: 'cost_gate', step: 3, param_class: 'manual', type: 'optional_float', default: 8, recommended_value: 8 },
      ],
    };

    // Unconfigured: missing name + cross-field issues
    const badDraft = {
      ...emptyIntradayDraft(),
      symbol: 'BTCUSDT',
      start: '2025-01-02',
      end: '2025-01-08',
      opening_avoidance_minutes: '15',
      slippage_ticks: '12',
      slippage_limit_ticks: '8',
      dynamic_params: {
        ...strategyMeta.default_params,
        enable_orderflow_confirm: true,
      },
    };
    const issues = validateDraftLocally(badDraft, form, strategyMeta, EMPTY_CONFIRMATION_STATE);
    const issueFields = issues.map(i => i.field);
    expect(issueFields).toContain('session_open_utc_minutes');
    expect(issueFields).toContain('slippage_ticks');
    expect(issueFields).toContain('enable_orderflow_confirm');
    expect(issueFields).not.toContain('submitted_by');
    expect(
      computeGateState(badDraft, form, strategyMeta, EMPTY_CONFIRMATION_STATE, { backendChecked: false }).state,
    ).toBe('unconfigured');

    // Valid values without per-field confirmation clicks -> validated immediately -> ready after backend check
    const cleanDraft = {
      ...emptyIntradayDraft(),
      name: 'BTC strict test',
      submitted_by: '',
      symbol: 'BTCUSDT',
      start: '2025-01-02',
      end: '2025-01-08',
      dynamic_params: { ...strategyMeta.default_params },
    };
    const valGate = computeGateState(cleanDraft, form, strategyMeta, EMPTY_CONFIRMATION_STATE, {
      backendChecked: false,
    });
    expect(valGate.state).toBe('validated');
    expect(valGate.blockingIssues).toHaveLength(0);
    expect(valGate.unconfirmedKeys).toHaveLength(0);

    const conf: ConfirmationState = {
      manual: {},
      recommended: {},
    };
    const readyGate = computeGateState(cleanDraft, form, strategyMeta, conf, { backendChecked: true });
    expect(readyGate.state).toBe('ready');

    const strictBody = buildStrictIntradayBody(cleanDraft, form, strategyMeta, conf, true);
    expect(strictBody.strict_confirm).toBe(true);
    expect(strictBody.submitted_by).toBe('owner');
    expect(strictBody.confirmation.confirmed_by).toBe('owner');
    expect(strictBody.confirmation.expected_auto.data_version).toBe('dataver12345');
    expect(strictBody.confirmation.manual.trigger_mode.confirmed).toBe(true);
    expect(strictBody.confirmation.recommended.fib_entry_ratio.confirmed).toBe(true);
  });

  it('auto-defaults cleared Step 3 fields and infers recommended param_class when backend omits param_class', () => {
    const legacyField: ParamSchemaField = {
      key: 'fib_tp1_ratio',
      scope: 'params',
      label: 'Fib TP1',
      group: 'risk_exit',
      step: 3,
      type: 'float',
      default: 0.382,
      recommended_value: 0.382,
    };
    expect(getEffectiveParamClass(legacyField, null, {})).toBe('recommended');

    const strategyMeta: IntradayStrategyMeta = {
      strategy_id: 'divergence_reversal',
      name: 'Div',
      description: 'Divergence reversal strategy',
      param_schema: [
        legacyField,
        {
          key: 'fib_tp2_ratio',
          scope: 'params',
          label: 'Fib TP2',
          group: 'risk_exit',
          step: 3,
          param_class: 'recommended',
          type: 'float',
          default: 0.66,
          recommended_value: 0.66,
        },
      ],
      default_params: { exec_timeframe_minutes: 5, fib_tp1_ratio: 0.382, fib_tp2_ratio: 0.66 },
    };
    const symbolMeta = {
      symbol: 'BTCUSDT',
      start: '2025-01-01',
      end: '2025-01-10',
      start_ts: 0,
      end_ts: 0,
      bars: 1000,
      instrument_profile: {
        symbol: 'BTCUSDT',
        auto_resolved: true,
        source: 'catalog',
        catalog_version: '1',
        tick_size: 0.1,
        point_value: 1,
        qty_step: 0.001,
        min_qty: 0.001,
      },
    };
    const clearedStep3Draft = {
      ...emptyIntradayDraft(),
      name: 'Optional Step 3',
      symbol: 'BTCUSDT',
      start: '2025-01-02',
      end: '2025-01-08',
      tick_size: '',
      point_value: '',
      qty_step: '',
      min_qty: '',
      commission_bps: '',
      slippage_bps: '',
      funding_bps_per_8h: '',
      initial_equity: '',
      risk_per_trade: '',
      max_daily_loss: '',
      max_trades_per_day: '',
      max_total_position: '',
      dynamic_params: { fib_tp1_ratio: '', fib_tp2_ratio: '' },
    };
    const extracted = extractDraftValues(clearedStep3Draft, strategyMeta, symbolMeta);
    expect(extracted.instrument.tick_size).toBe(0.1);
    expect(extracted.instrument.commission_bps).toBe(4);
    expect(extracted.risk.initial_equity).toBe(10000);
    expect(extracted.risk.max_trades_per_day).toBe(6);
    expect(extracted.params.fib_tp1_ratio).toBe(0.382);
    expect(extracted.params.fib_tp2_ratio).toBe(0.66);

    const form: IntradayForm = {
      engine: 'intraday_backtest/1',
      symbols: [symbolMeta],
      strategies: [strategyMeta],
      exec_timeframes: [1, 5, 15, 60, 240],
      default_instrument: {},
      default_risk: {},
      spec_core_schema: [],
      instrument_schema: [],
      risk_schema: [],
    };
    const issues = validateDraftLocally(clearedStep3Draft, form, strategyMeta, EMPTY_CONFIRMATION_STATE);
    expect(issues.filter(i => i.step === 3)).toHaveLength(0);
  });
});
