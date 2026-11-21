import { describe, expect, it } from 'vitest';

import {
  buildIntradayBody,
  buildParamsFromSchema,
  canCheckIntradaySpec,
  canProposeIntradaySpec,
  emptyIntradayDraft,
  formatSymbolSources,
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
});
