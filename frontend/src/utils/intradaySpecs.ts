// Intraday multi-timeframe strategy specs (/api/research/intraday-specs*).
import type { MinuteSymbolMeta } from './indicators';
import type { RunView } from './runRecords';

export interface ParamSchemaOption {
  value: string | number;
  label: string;
}

export interface ParamSchemaField {
  key: string;
  label: string;
  group: 'timeframe' | 'signal' | 'filter' | 'entry' | 'risk_exit' | 'rules' | string;
  type: 'int' | 'float' | 'bool' | 'select' | 'zones' | 'rule_builder' | 'text' | string;
  default: unknown;
  min?: number;
  max?: number;
  step?: number;
  options?: ParamSchemaOption[];
  help?: string;
}

export interface IndicatorCatalogParam {
  name: string;
  kind: 'int' | 'float' | 'str' | 'bool' | string;
  default: number | string | boolean;
  min_value?: number | null;
  max_value?: number | null;
  choices?: string[] | null;
  description?: string;
}

export interface IndicatorCatalogEntry {
  id: string;
  display_name: string;
  category: string;
  params: IndicatorCatalogParam[];
  outputs: { name: string; description: string }[];
}

export interface GenericIndicatorSlot {
  alias: string;
  tf: number;
  name: string;
  params: Record<string, unknown>;
  output: string;
}

export interface GenericRuleClause {
  left?: string;
  op: string;
  right?: string | number;
  offset_atr?: number;
  offset_pct?: number;
  expr?: string;
}

export interface IntradayStrategyMeta {
  strategy_id: string;
  name: string;
  description: string;
  default_params: Record<string, unknown>;
  param_schema?: ParamSchemaField[];
}

export interface IntradaySymbolCoverage extends MinuteSymbolMeta {
  sources?: string[];
  timeframes?: Record<string, { bars: number; start: string; end: string }>;
}

export function formatSymbolSources(meta?: Partial<IntradaySymbolCoverage> | null): string | null {
  if (!meta) return null;
  if (meta.timeframes && typeof meta.timeframes === 'object') {
    const entries = Object.entries(meta.timeframes);
    if (entries.length > 0) {
      return entries
        .map(([tf, info]) => {
          const n = typeof info?.bars === 'number' ? info.bars.toLocaleString() : '--';
          return `${tf}m:${n}`;
        })
        .join(' · ');
    }
  }
  if (Array.isArray(meta.sources) && meta.sources.length > 0) {
    return meta.sources.join(' · ');
  }
  return null;
}

export interface SequenceModelOption {
  record_id: string;
  name: string;
  symbol: string;
  timeframe_minutes: number;
  start: string;
  end: string;
  oos_rank_ic_mean?: number | null;
}

export interface IntradayForm {
  engine: string;
  symbols: IntradaySymbolCoverage[];
  strategies: IntradayStrategyMeta[];
  indicator_catalog?: IndicatorCatalogEntry[];
  sequence_models?: SequenceModelOption[];
  exec_timeframes: number[];
  default_instrument: Record<string, number | null>;
  default_risk: Record<string, number | boolean | null>;
}

export interface IntradaySpec {
  engine: string;
  symbol: string;
  strategy_id: string;
  exec_timeframe_minutes: number;
  start: string;
  end: string;
  params: Record<string, unknown>;
  instrument: Record<string, unknown>;
  risk: Record<string, unknown>;
}

export interface IntradaySummary {
  initial_equity?: number;
  ending_equity?: number;
  trades?: number;
  winning_trades?: number;
  losing_trades?: number;
  win_rate?: number;
  profit_factor?: number | null;
  mean_r?: number;
  total_net_pnl?: number;
  total_return_pct?: number;
  max_drawdown_pct?: number;
  daily_sharpe?: number | null;
  total_commission?: number;
  total_slippage?: number;
  total_funding?: number;
  trading_days?: number;
  exit_reasons?: Record<string, number>;
  blocked_counts?: Record<string, number>;
}

export interface IntradayTradeRow {
  trade_id: number;
  side: string;
  entry_ts: number;
  exit_ts: number;
  entry_price: number;
  exit_price: number;
  qty: number;
  initial_stop: number;
  tp1_price: number | null;
  tp2_price: number | null;
  tp1_filled: boolean;
  exit_reason: string;
  net_pnl: number;
  r_multiple: number;
  tag: string;
}

export type IntradaySpecView = RunView<IntradaySpec, IntradayForm>;

export type IntradayStrategyId = string;
export type ConfigurableSignalKind =
  | 'macd_divergence'
  | 'rsi_divergence'
  | 'ma_cross'
  | 'rsi_extremes'
  | 'bb_reversion'
  | 'supertrend_flip';

export interface IntradayDraft {
  name: string;
  symbol: string;
  strategy_id: IntradayStrategyId;
  exec_timeframe_minutes: number;
  divergence_timeframe_minutes: number;
  start: string;
  end: string;
  // Schema-driven dynamic parameters bag (drives generic_strategy & any future backend strategy)
  dynamic_params: Record<string, unknown>;
  // Divergence Reversal core knobs (§1–§13)
  trigger_mode: 'trade' | 'close';
  tp1_position_ratio: string;
  pivot_left: string;
  pivot_right: string;
  enable_volume_profile_sr: boolean;
  allow_same_direction_reentry: boolean;
  enable_extreme_signal_size: boolean;
  extreme_signal_position: string;
  preset_resistance_text: string;
  preset_support_text: string;
  // Configurable general MTF TA rule knobs
  htf_timeframe_minutes: number;
  htf_filter_mode: 'none' | 'ema_trend' | 'supertrend';
  htf_ema_length: string;
  signal_kind: ConfigurableSignalKind;
  trade_direction: 'both' | 'long_only' | 'short_only';
  signal_length: string;
  rsi_period: string;
  rsi_oversold: string;
  rsi_overbought: string;
  bb_length: string;
  bb_std: string;
  supertrend_period: string;
  supertrend_mult: string;
  stop_mode: 'atr' | 'swing';
  stop_atr_mult: string;
  tp1_rr: string;
  tp2_rr: string;
  move_to_breakeven_on_tp1: boolean;
  exit_on_opposite_signal: boolean;
  // MA crossover & shared MA knobs
  ma_type: 'ema' | 'sma' | 'hma';
  fast_length: string;
  slow_length: string;
  // Instrument & Risk (§11)
  tick_size: string;
  point_value: string;
  commission_bps: string;
  slippage_ticks: string;
  slippage_bps: string;
  funding_bps_per_8h: string;
  opening_avoidance_minutes: string;
  initial_equity: string;
  max_leverage: string;
  risk_per_trade: string;
  max_daily_loss: string;
  daily_profit_target: string;
  max_trades_per_day: string;
  max_total_position: string;
  hypothesis_id: string;
  submitted_by: string;
}

export function defaultGenericDynamicParams(): Record<string, unknown> {
  return {
    trade_direction: 'both',
    combine_mode: 'all',
    atr_period: 14,
    indicators: [
      { alias: 'ema_fast', tf: 5, name: 'ema', params: { length: 20, source: 'close' }, output: 'value' },
      { alias: 'ema_slow', tf: 5, name: 'ema', params: { length: 50, source: 'close' }, output: 'value' },
      { alias: 'rsi_exec', tf: 5, name: 'rsi', params: { length: 14, source: 'close' }, output: 'rsi' },
      { alias: 'st_htf', tf: 60, name: 'supertrend', params: { factor: 3.0, atr_period: 10 }, output: 'direction' },
    ],
    long_entry_rules: [
      { left: 'ema_fast', op: 'cross_above', right: 'ema_slow', offset_atr: 0, offset_pct: 0 },
      { left: 'st_htf', op: '>', right: 0, offset_atr: 0, offset_pct: 0 },
      { left: 'rsi_exec', op: '<', right: 70, offset_atr: 0, offset_pct: 0 },
    ],
    short_entry_rules: [
      { left: 'ema_fast', op: 'cross_below', right: 'ema_slow', offset_atr: 0, offset_pct: 0 },
      { left: 'st_htf', op: '<', right: 0, offset_atr: 0, offset_pct: 0 },
      { left: 'rsi_exec', op: '>', right: 30, offset_atr: 0, offset_pct: 0 },
    ],
    long_exit_rules: [],
    short_exit_rules: [],
    long_entry_expr: '',
    short_entry_expr: '',
    long_exit_expr: '',
    short_exit_expr: '',
    entry_order_mode: 'market',
    trigger_mode: 'trade',
    entry_offset_atr: 0.25,
    entry_offset_pct: 0.2,
    fib_ratio: 0.236,
    order_expiry_bars: 12,
    stop_mode: 'atr',
    swing_lookback: 12,
    stop_atr_mult: 1.5,
    stop_pct: 1.0,
    tp_mode: 'rr',
    tp1_rr: 1.5,
    tp2_rr: 3.0,
    tp1_atr_mult: 2.0,
    tp2_atr_mult: 4.0,
    tp1_pct: 1.0,
    tp2_pct: 2.0,
    tp1_position_ratio: 0.5,
    move_to_breakeven_on_tp1: true,
    exit_on_opposite_signal: true,
    cooldown_bars: 0,
    max_hold_bars: 0,
  };
}

export function emptyIntradayDraft(): IntradayDraft {
  return {
    name: '',
    symbol: '',
    strategy_id: 'divergence_reversal',
    exec_timeframe_minutes: 5,
    divergence_timeframe_minutes: 5,
    start: '',
    end: '',
    dynamic_params: {},
    trigger_mode: 'trade',
    tp1_position_ratio: '0.5',
    pivot_left: '3',
    pivot_right: '3',
    enable_volume_profile_sr: true,
    allow_same_direction_reentry: false,
    enable_extreme_signal_size: false,
    extreme_signal_position: '10',
    preset_resistance_text: '',
    preset_support_text: '',
    htf_timeframe_minutes: 60,
    htf_filter_mode: 'ema_trend',
    htf_ema_length: '50',
    signal_kind: 'macd_divergence',
    trade_direction: 'both',
    signal_length: '9',
    rsi_period: '14',
    rsi_oversold: '30',
    rsi_overbought: '70',
    bb_length: '20',
    bb_std: '2.0',
    supertrend_period: '10',
    supertrend_mult: '3.0',
    stop_mode: 'atr',
    stop_atr_mult: '1.5',
    tp1_rr: '1.5',
    tp2_rr: '3.0',
    move_to_breakeven_on_tp1: true,
    exit_on_opposite_signal: true,
    ma_type: 'ema',
    fast_length: '20',
    slow_length: '50',
    tick_size: '0.01',
    point_value: '1.0',
    commission_bps: '4.0',
    slippage_ticks: '0',
    slippage_bps: '2.0',
    funding_bps_per_8h: '1.0',
    opening_avoidance_minutes: '0',
    initial_equity: '100000',
    max_leverage: '3',
    risk_per_trade: '500',
    max_daily_loss: '1500',
    daily_profit_target: '',
    max_trades_per_day: '5',
    max_total_position: '',
    hypothesis_id: '',
    submitted_by: '',
  };
}

export function parseZones(raw: string): [number, number][] {
  return raw
    .split(/[;\n]/)
    .map(chunk => chunk.trim())
    .filter(Boolean)
    .map(chunk => {
      const parts = chunk.split(/[-,~]/).map(s => Number(s.trim()));
      if (parts.length === 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1])) {
        return [parts[0], parts[1]] as [number, number];
      }
      return null;
    })
    .filter((z): z is [number, number] => z !== null);
}

export function buildParamsFromSchema(
  strategyMeta: IntradayStrategyMeta,
  dynamicParams: Record<string, unknown>,
  execTfMinutes: number,
): Record<string, unknown> {
  const defaults = { ...(strategyMeta.default_params ?? {}) };
  const schemaByKey = new Map((strategyMeta.param_schema ?? []).map(f => [f.key, f]));
  const out: Record<string, unknown> = { ...defaults };
  for (const [k, rawVal] of Object.entries(dynamicParams)) {
    if (!(k in defaults)) continue;
    const field = schemaByKey.get(k);
    if (field?.type === 'zones' && typeof rawVal === 'string') {
      out[k] = parseZones(rawVal);
    } else if (field?.type === 'int') {
      const n = Number(rawVal);
      if (Number.isFinite(n)) out[k] = Math.round(n);
    } else if (field?.type === 'float') {
      const n = Number(rawVal);
      if (Number.isFinite(n)) out[k] = n;
    } else if (rawVal !== undefined) {
      out[k] = rawVal;
    }
  }
  if ('exec_timeframe_minutes' in out) {
    out.exec_timeframe_minutes = execTfMinutes;
  }
  if (strategyMeta.strategy_id === 'divergence_reversal' && typeof out.divergence_timeframe_minutes === 'number') {
    out.divergence_timeframe_minutes = Math.max(execTfMinutes, Number(out.divergence_timeframe_minutes));
  }
  return out;
}

export function buildIntradayBody(d: IntradayDraft, dryRun: boolean, strategyMeta?: IntradayStrategyMeta) {
  const num = (raw: string, fallback: number) => {
    const v = Number(raw);
    return Number.isFinite(v) ? v : fallback;
  };
  let params: Record<string, unknown>;
  if (strategyMeta && Object.keys(d.dynamic_params ?? {}).length > 0) {
    params = buildParamsFromSchema(strategyMeta, d.dynamic_params, d.exec_timeframe_minutes);
  } else if (d.strategy_id === 'generic_strategy') {
    params = {
      ...defaultGenericDynamicParams(),
      ...(d.dynamic_params ?? {}),
      exec_timeframe_minutes: d.exec_timeframe_minutes,
    };
  } else if (d.strategy_id === 'divergence_reversal') {
    params = {
      exec_timeframe_minutes: d.exec_timeframe_minutes,
      divergence_timeframe_minutes: d.divergence_timeframe_minutes,
      trigger_mode: d.trigger_mode,
      tp1_position_ratio: num(d.tp1_position_ratio, 0.5),
      pivot_left: Math.max(1, Math.round(num(d.pivot_left, 3))),
      pivot_right: Math.max(1, Math.round(num(d.pivot_right, 3))),
      enable_volume_profile_sr: d.enable_volume_profile_sr,
      allow_same_direction_reentry: d.allow_same_direction_reentry,
      enable_extreme_signal_size: d.enable_extreme_signal_size,
      extreme_signal_position: num(d.extreme_signal_position, 10),
      preset_resistance_zones: parseZones(d.preset_resistance_text),
      preset_support_zones: parseZones(d.preset_support_text),
    };
  } else if (d.strategy_id === 'configurable_ta_rule') {
    params = {
      exec_timeframe_minutes: d.exec_timeframe_minutes,
      htf_timeframe_minutes: d.htf_timeframe_minutes,
      htf_filter_mode: d.htf_filter_mode,
      htf_ema_length: Math.max(2, Math.round(num(d.htf_ema_length, 50))),
      signal_kind: d.signal_kind,
      trade_direction: d.trade_direction,
      ma_type: d.ma_type,
      fast_length: Math.max(1, Math.round(num(d.fast_length, 12))),
      slow_length: Math.max(2, Math.round(num(d.slow_length, 26))),
      signal_length: Math.max(1, Math.round(num(d.signal_length, 9))),
      rsi_period: Math.max(2, Math.round(num(d.rsi_period, 14))),
      rsi_oversold: num(d.rsi_oversold, 30),
      rsi_overbought: num(d.rsi_overbought, 70),
      bb_length: Math.max(2, Math.round(num(d.bb_length, 20))),
      bb_std: num(d.bb_std, 2.0),
      supertrend_period: Math.max(2, Math.round(num(d.supertrend_period, 10))),
      supertrend_mult: num(d.supertrend_mult, 3.0),
      pivot_left: Math.max(1, Math.round(num(d.pivot_left, 3))),
      pivot_right: Math.max(1, Math.round(num(d.pivot_right, 2))),
      stop_mode: d.stop_mode,
      stop_atr_mult: num(d.stop_atr_mult, 1.5),
      tp1_rr: num(d.tp1_rr, 1.5),
      tp2_rr: num(d.tp2_rr, 3.0),
      tp1_position_ratio: num(d.tp1_position_ratio, 0.5),
      move_to_breakeven_on_tp1: d.move_to_breakeven_on_tp1,
      exit_on_opposite_signal: d.exit_on_opposite_signal,
    };
  } else if (d.strategy_id === 'ma_crossover_intraday') {
    params = {
      exec_timeframe_minutes: d.exec_timeframe_minutes,
      ma_type: d.ma_type === 'hma' ? 'ema' : d.ma_type,
      fast_length: Math.max(1, Math.round(num(d.fast_length, 20))),
      slow_length: Math.max(2, Math.round(num(d.slow_length, 50))),
    };
  } else {
    params = {
      ...(strategyMeta?.default_params ?? {}),
      ...(d.dynamic_params ?? {}),
      exec_timeframe_minutes: d.exec_timeframe_minutes,
    };
  }

  const sym = d.symbol.trim().toUpperCase();
  const stratLabel = strategyMeta?.name?.trim() || d.strategy_id;
  const resolvedName = d.name.trim() || `${sym} · ${stratLabel} · ${d.exec_timeframe_minutes}m`;
  const levNum = d.max_leverage.trim() ? num(d.max_leverage, 3.0) : null;
  const hasExplicitCap = !!d.max_total_position.trim() && num(d.max_total_position, 0) > 0;

  return {
    name: resolvedName,
    symbol: sym,
    strategy_id: d.strategy_id,
    exec_timeframe_minutes: d.exec_timeframe_minutes,
    start: d.start,
    end: d.end,
    params,
    instrument: {
      tick_size: num(d.tick_size, 0.01),
      point_value: num(d.point_value, 1.0),
      commission_bps: num(d.commission_bps, 4.0),
      slippage_ticks: num(d.slippage_ticks, 0.0),
      slippage_bps: num(d.slippage_bps, 2.0),
      funding_bps_per_8h: num(d.funding_bps_per_8h, 1.0),
      opening_avoidance_minutes: Math.max(0, Math.round(num(d.opening_avoidance_minutes, 0))),
    },
    risk: {
      initial_equity: Math.max(100, num(d.initial_equity, 100_000)),
      risk_per_trade: num(d.risk_per_trade, 500),
      max_daily_loss: num(d.max_daily_loss, 1500),
      daily_profit_target: d.daily_profit_target.trim() ? num(d.daily_profit_target, 0) : null,
      max_trades_per_day: Math.max(1, Math.round(num(d.max_trades_per_day, 5))),
      ...(levNum && levNum > 0 ? { max_leverage: levNum } : {}),
      ...(hasExplicitCap || !(levNum && levNum > 0) ? { max_total_position: num(d.max_total_position, 25) } : {}),
    },
    hypothesis_id: d.hypothesis_id || null,
    submitted_by: d.submitted_by.trim() || 'owner',
    dry_run: dryRun,
  };
}

export const canCheckIntradaySpec = (d: IntradayDraft): boolean =>
  !!d.symbol.trim() && !!d.start && !!d.end && d.start < d.end;

export const canProposeIntradaySpec = (d: IntradayDraft): boolean => canCheckIntradaySpec(d);
