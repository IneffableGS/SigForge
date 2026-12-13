// Intraday multi-timeframe strategy specs (/api/research/intraday-specs*).
import { translate } from '../i18n';
import type { MinuteSymbolMeta } from './indicators';
import type { RunView } from './runRecords';

export type ParamClass = 'auto' | 'manual' | 'recommended';

export interface ParamDoc {
  what: string;
  role: string;
  why: string;
  range_hint: string;
  effect_up_down: string;
  relations: string;
  pitfalls: string;
}

export interface ParamSchemaOption {
  value: string | number;
  label: string;
}

export interface ParamSchemaField {
  key: string;
  scope?: 'spec' | 'params' | 'instrument' | 'risk' | string;
  label: string;
  group: string;
  step?: number;
  timeframe_scope?: string;
  param_class?: ParamClass;
  type:
    | 'int'
    | 'float'
    | 'bool'
    | 'select'
    | 'zones'
    | 'rule_builder'
    | 'tier_triple'
    | 'optional_float'
    | 'optional_int'
    | 'date'
    | 'text'
    | string;
  default: unknown;
  recommended_value?: unknown;
  recommended_reason?: string;
  auto_source?: string;
  unit?: string;
  min?: number;
  max?: number;
  step_inc?: number;
  stepSize?: number;
  options?: ParamSchemaOption[];
  required?: boolean;
  depends_on?: Record<string, unknown>;
  covers_keys?: string[];
  help?: string;
  doc?: ParamDoc;
}

export interface WizardStepMeta {
  step: number;
  id: string;
  title: string;
  subtitle: string;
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
  version?: string;
  name: string;
  description: string;
  default_params: Record<string, unknown>;
  param_schema?: ParamSchemaField[];
}

export interface SymbolCapabilities {
  has_taker_buy_volume: boolean;
  has_spread: boolean;
  has_session_tags: boolean;
}

export interface SymbolInstrumentProfile {
  symbol: string;
  auto_resolved: boolean;
  source: string;
  catalog_version: string;
  tick_size: number | null;
  point_value: number | null;
  qty_step: number | null;
  min_qty: number | null;
}

export interface IntradaySymbolCoverage extends MinuteSymbolMeta {
  sources?: string[];
  timeframes?: Record<string, { bars: number; start: string; end: string }>;
  data_version?: string;
  inspected_at?: string;
  capabilities?: SymbolCapabilities;
  instrument_profile?: SymbolInstrumentProfile;
}

export interface BinanceFuturesSymbol {
  symbol: string;
  base_asset: string;
  quote_asset: string;
  tick_size: number | null;
  point_value: number | null;
  qty_step: number | null;
  min_qty: number | null;
  min_notional?: number;
  onboard_date?: string | null;
  hydrated: boolean;
  has_taker_buy_volume: boolean;
  local_start?: string | null;
  local_end?: string | null;
  local_sources?: string[];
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

export interface TeachingExample {
  example_id: string;
  title: string;
  strategy_id: string;
  symbol: string;
  scenario_summary: string;
  auto_params: { key: string; value: unknown; source: string }[];
  manual_params: { key: string; choice: string; why: string }[];
  recommended_params: { key: string; choice: string; why: string }[];
  payload: {
    name: string;
    symbol: string;
    strategy_id: string;
    exec_timeframe_minutes: number;
    params: Record<string, unknown>;
    instrument: Record<string, unknown>;
    risk: Record<string, unknown>;
  };
  validation_checklist: string[];
  engine_execution_map: string[];
  result_reading_guide: string[];
}

export interface IntradayForm {
  engine: string;
  param_catalog_version?: string;
  wizard_steps?: WizardStepMeta[];
  spec_core_schema?: ParamSchemaField[];
  instrument_schema?: ParamSchemaField[];
  risk_schema?: ParamSchemaField[];
  teaching_examples?: TeachingExample[];
  form_generated_at?: string;
  symbols: IntradaySymbolCoverage[];
  catalog_symbols?: BinanceFuturesSymbol[];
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
  strategy_version?: string;
  exec_timeframe_minutes: number;
  bar_source?: string;
  data_version?: string;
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
  | 'dual_tsmom'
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
  dynamic_params: Record<string, unknown>;
  // Legacy typed fields kept compatible with guided handoffs & existing builders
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
  ma_type: 'ema' | 'sma' | 'hma';
  fast_length: string;
  slow_length: string;
  // Instrument (§2, §11, §13)
  tick_size: string;
  point_value: string;
  qty_step: string;
  min_qty: string;
  commission_per_unit: string;
  commission_bps: string;
  slippage_ticks: string;
  slippage_bps: string;
  funding_bps_per_8h: string;
  opening_avoidance_minutes: string;
  session_open_utc_minutes: string;
  session_close_utc_minutes: string;
  // Account Risk (§11)
  initial_equity: string;
  risk_is_fraction: boolean;
  risk_per_trade: string;
  max_daily_loss: string;
  daily_profit_target: string;
  max_trades_per_day: string;
  max_leverage: string;
  max_total_position: string;
  slippage_limit_ticks: string;
  // Meta
  hypothesis_id: string;
  submitted_by: string;
}

export interface ManualConfirmationEntry {
  confirmed: boolean;
  value: unknown;
  confirmed_at?: string;
}

export interface RecommendedConfirmationEntry {
  confirmed: boolean;
  status: 'pending' | 'accepted' | 'modified';
  recommended_value: unknown;
  value: unknown;
  confirmed_at?: string;
}

export interface ConfirmationState {
  manual: Record<string, ManualConfirmationEntry>;
  recommended: Record<string, RecommendedConfirmationEntry>;
}

export interface ValidationIssue {
  field: string;
  scope: string;
  step: number;
  code: string;
  message: string;
}

export type WorkflowGateState =
  | 'unconfigured'
  | 'pending_confirmation'
  | 'validated'
  | 'ready'
  | 'running'
  | 'done'
  | 'failed';

export interface StepGateStatus {
  step: number;
  issues: ValidationIssue[];
  autoCount: number;
  manualTotal: number;
  manualConfirmed: number;
  recommendedTotal: number;
  recommendedConfirmed: number;
  complete: boolean;
}

export interface GateEvaluation {
  state: WorkflowGateState;
  autoCount: number;
  manualTotal: number;
  manualConfirmed: number;
  recommendedTotal: number;
  recommendedConfirmed: number;
  blockingIssues: ValidationIssue[];
  unconfirmedKeys: string[];
  stepStatusByStep: Record<number, StepGateStatus>;
}

export const EMPTY_CONFIRMATION_STATE: ConfirmationState = {
  manual: {},
  recommended: {},
};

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
    sequence_model_id: '',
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
    tick_size: '0.1',
    point_value: '1.0',
    qty_step: '0.001',
    min_qty: '0.001',
    commission_per_unit: '0',
    commission_bps: '4.0',
    slippage_ticks: '0',
    slippage_bps: '2.0',
    funding_bps_per_8h: '1.0',
    opening_avoidance_minutes: '0',
    session_open_utc_minutes: '',
    session_close_utc_minutes: '',
    initial_equity: '100000',
    risk_is_fraction: false,
    risk_per_trade: '500',
    max_daily_loss: '1500',
    daily_profit_target: '',
    max_trades_per_day: '5',
    max_leverage: '3',
    max_total_position: '1000000000',
    slippage_limit_ticks: '8',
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

export function formatZonesText(zones: unknown): string {
  if (!Array.isArray(zones)) return '';
  return zones
    .filter(
      (z): z is [number, number] =>
        Array.isArray(z) && z.length === 2 && typeof z[0] === 'number' && typeof z[1] === 'number',
    )
    .map(z => `${z[0]}-${z[1]}`)
    .join('; ');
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
    } else if (field?.type === 'tier_triple' && Array.isArray(rawVal) && rawVal.length === 3) {
      out[k] = rawVal.map(v => Number(v));
    } else if (field?.type === 'int') {
      if (rawVal === '' || rawVal === null || rawVal === undefined) continue;
      const n = Number(rawVal);
      if (Number.isFinite(n)) out[k] = Math.round(n);
    } else if (field?.type === 'float') {
      if (rawVal === '' || rawVal === null || rawVal === undefined) continue;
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

export function isFieldApplicable(field: ParamSchemaField, allValues: Record<string, unknown>): boolean {
  const deps = field.depends_on;
  if (!deps || typeof deps !== 'object') return true;
  for (const [depKey, expected] of Object.entries(deps)) {
    const actual = allValues[depKey];
    if (Array.isArray(expected)) {
      if (!expected.includes(actual)) return false;
    } else if (actual !== expected) {
      return false;
    }
  }
  return true;
}

export function valuesRoughlyEqual(a: unknown, b: unknown): boolean {
  if (typeof a === 'boolean' || typeof b === 'boolean') return a === b;
  if (typeof a === 'number' && typeof b === 'number') {
    if (!Number.isFinite(a) || !Number.isFinite(b)) return false;
    return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b));
  }
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((v, idx) => valuesRoughlyEqual(v, b[idx]));
  }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    const ak = Object.keys(a as Record<string, unknown>);
    const bk = Object.keys(b as Record<string, unknown>);
    return (
      ak.length === bk.length &&
      ak.every(k =>
        valuesRoughlyEqual((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k]),
      )
    );
  }
  if (a === null || b === null || a === undefined || b === undefined) {
    return (a ?? null) === (b ?? null);
  }
  return String(a).trim() === String(b).trim();
}

const INFERRED_AUTO_KEYS = new Set(['symbol_meta']);
const INFERRED_MANUAL_KEYS = new Set([
  'name',
  'symbol',
  'strategy_id',
  'exec_timeframe_minutes',
  'divergence_timeframe_minutes',
  'htf_timeframe_minutes',
  'start',
  'end',
  'hypothesis_id',
  'submitted_by',
  'trade_direction',
  'indicators',
  'long_entry_rules',
  'short_entry_rules',
  'initial_equity',
  'risk_is_fraction',
  'risk_per_trade',
  'max_daily_loss',
  'max_trades_per_day',
  'max_leverage',
  'max_total_position',
  'commission_bps',
  'slippage_bps',
]);

export function getEffectiveParamClass(
  field: ParamSchemaField,
  symbolMeta?: IntradaySymbolCoverage | null,
  allValues?: Record<string, unknown>,
): ParamClass {
  const inferredBase: ParamClass = INFERRED_AUTO_KEYS.has(field.key)
    ? 'auto'
    : INFERRED_MANUAL_KEYS.has(field.key)
    ? 'manual'
    : 'recommended';
  const base: ParamClass = field.param_class ?? inferredBase;
  if (field.key === 'session_open_utc_minutes' && allValues) {
    const avoid = Number(allValues.opening_avoidance_minutes ?? 0);
    if (Number.isFinite(avoid) && avoid > 0) return 'manual';
  }
  if (
    field.scope === 'instrument' &&
    (field.key === 'tick_size' || field.key === 'point_value' || field.key === 'qty_step' || field.key === 'min_qty')
  ) {
    const prof = symbolMeta?.instrument_profile;
    if (!prof || !prof.auto_resolved) return 'manual';
    const autoVal = prof[field.key as keyof SymbolInstrumentProfile];
    if (allValues && !valuesRoughlyEqual(allValues[field.key], autoVal)) {
      return 'manual';
    }
    return 'auto';
  }
  return base;
}

const STEP3_INSTRUMENT_DEFAULTS: Record<string, number> = {
  tick_size: 0.01,
  point_value: 1,
  qty_step: 0.001,
  min_qty: 0.001,
  commission_per_unit: 0,
  commission_bps: 4,
  slippage_ticks: 0,
  slippage_bps: 2,
  funding_bps_per_8h: 1,
  opening_avoidance_minutes: 0,
};

const STEP3_RISK_DEFAULTS: Record<string, number> = {
  initial_equity: 10000,
  risk_per_trade: 100,
  max_daily_loss: 500,
  max_trades_per_day: 6,
  max_total_position: 100000,
};

function parseOptionalNumber(raw: string, integer: boolean): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n)) return Number.NaN;
  return integer ? Math.round(n) : n;
}

function parseNumberWithFallback(raw: string, fallback: number, integer: boolean): number {
  const trimmed = raw.trim();
  if (!trimmed) return fallback;
  const n = Number(trimmed);
  if (!Number.isFinite(n)) return Number.NaN;
  return integer ? Math.round(n) : n;
}

export function extractDraftValues(
  d: IntradayDraft,
  strategyMeta?: IntradayStrategyMeta,
  symbolMeta?: IntradaySymbolCoverage | null,
): {
  spec: Record<string, unknown>;
  params: Record<string, unknown>;
  instrument: Record<string, unknown>;
  risk: Record<string, unknown>;
  flat: Record<string, unknown>;
} {
  const dynMerged: Record<string, unknown> = {
    ...(strategyMeta?.default_params ?? {}),
    ...(d.dynamic_params ?? {}),
  };
  const params = strategyMeta
    ? buildParamsFromSchema(strategyMeta, dynMerged, d.exec_timeframe_minutes)
    : { ...dynMerged, exec_timeframe_minutes: d.exec_timeframe_minutes };

  const prof = symbolMeta?.instrument_profile;
  const instrument: Record<string, unknown> = {
    tick_size: parseNumberWithFallback(d.tick_size, Number(prof?.tick_size ?? STEP3_INSTRUMENT_DEFAULTS.tick_size), false),
    point_value: parseNumberWithFallback(d.point_value, Number(prof?.point_value ?? STEP3_INSTRUMENT_DEFAULTS.point_value), false),
    qty_step: parseNumberWithFallback(d.qty_step, Number(prof?.qty_step ?? STEP3_INSTRUMENT_DEFAULTS.qty_step), false),
    min_qty: parseNumberWithFallback(d.min_qty, Number(prof?.min_qty ?? STEP3_INSTRUMENT_DEFAULTS.min_qty), false),
    commission_per_unit: parseNumberWithFallback(d.commission_per_unit, STEP3_INSTRUMENT_DEFAULTS.commission_per_unit, false),
    commission_bps: parseNumberWithFallback(d.commission_bps, STEP3_INSTRUMENT_DEFAULTS.commission_bps, false),
    slippage_ticks: parseNumberWithFallback(d.slippage_ticks, STEP3_INSTRUMENT_DEFAULTS.slippage_ticks, false),
    slippage_bps: parseNumberWithFallback(d.slippage_bps, STEP3_INSTRUMENT_DEFAULTS.slippage_bps, false),
    funding_bps_per_8h: parseNumberWithFallback(d.funding_bps_per_8h, STEP3_INSTRUMENT_DEFAULTS.funding_bps_per_8h, false),
    opening_avoidance_minutes: parseNumberWithFallback(d.opening_avoidance_minutes, STEP3_INSTRUMENT_DEFAULTS.opening_avoidance_minutes, true),
    session_open_utc_minutes: parseOptionalNumber(d.session_open_utc_minutes, true),
    session_close_utc_minutes: parseOptionalNumber(d.session_close_utc_minutes, true),
  };

  const rptFallback = d.risk_is_fraction ? 0.01 : STEP3_RISK_DEFAULTS.risk_per_trade;
  const risk: Record<string, unknown> = {
    initial_equity: parseNumberWithFallback(d.initial_equity, STEP3_RISK_DEFAULTS.initial_equity, false),
    risk_is_fraction: Boolean(d.risk_is_fraction),
    risk_per_trade: parseNumberWithFallback(d.risk_per_trade, rptFallback, false),
    max_daily_loss: parseNumberWithFallback(d.max_daily_loss, STEP3_RISK_DEFAULTS.max_daily_loss, false),
    daily_profit_target: parseOptionalNumber(d.daily_profit_target, false),
    max_trades_per_day: parseNumberWithFallback(d.max_trades_per_day, STEP3_RISK_DEFAULTS.max_trades_per_day, true),
    max_leverage: parseOptionalNumber(d.max_leverage, false),
    max_total_position: parseNumberWithFallback(d.max_total_position, STEP3_RISK_DEFAULTS.max_total_position, false),
    slippage_limit_ticks: parseOptionalNumber(d.slippage_limit_ticks, false),
  };

  const spec: Record<string, unknown> = {
    name: d.name.trim(),
    symbol: d.symbol.trim().toUpperCase(),
    strategy_id: d.strategy_id,
    exec_timeframe_minutes: d.exec_timeframe_minutes,
    start: d.start,
    end: d.end,
    hypothesis_id: d.hypothesis_id.trim(),
    submitted_by: d.submitted_by.trim(),
  };

  return {
    spec,
    params,
    instrument,
    risk,
    flat: { ...params, ...instrument, ...risk, ...spec },
  };
}

export function allWizardSchemaFields(
  form: IntradayForm | null | undefined,
  strategyMeta?: IntradayStrategyMeta,
): ParamSchemaField[] {
  return [
    ...(form?.spec_core_schema ?? []),
    ...(strategyMeta?.param_schema ?? []),
    ...(form?.instrument_schema ?? []),
    ...(form?.risk_schema ?? []),
  ];
}

export function validateDraftLocally(
  draft: IntradayDraft,
  form: IntradayForm | null | undefined,
  strategyMeta: IntradayStrategyMeta | undefined,
  confirmations: ConfirmationState,
): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  const push = (field: string, scope: string, step: number, code: string, message: string) => {
    issues.push({ field, scope, step, code, message });
  };

  const symbolMeta = form?.symbols.find(s => s.symbol === draft.symbol.trim().toUpperCase());
  const { spec, params, instrument, risk, flat } = extractDraftValues(draft, strategyMeta, symbolMeta);
  const execTf = Number(spec.exec_timeframe_minutes || 5);
  const fields = allWizardSchemaFields(form, strategyMeta);
  const labelFor = (key: string) => fields.find(f => f.key === key)?.label ?? key;

  if (!spec.symbol) {
    push('symbol', 'spec', 1, 'SYMBOL', translate('intraday.validate.symbolMissing'));
  } else if (!symbolMeta) {
    push(
      'symbol',
      'spec',
      1,
      'HYDRATE_REQUIRED',
      translate('intraday.validate.symbolNotHydrated', { symbol: String(spec.symbol) }),
    );
  }
  if (!spec.start || !spec.end || String(spec.start) >= String(spec.end)) {
    push('start', 'spec', 1, 'WINDOW', translate('intraday.validate.windowInvalid'));
  } else if (symbolMeta) {
    const tfs = symbolMeta.timeframes ?? {};
    const has1m = Boolean(tfs['1']);
    const compatibleTfs: { start: string; end: string }[] = [];
    if (has1m && tfs['1']) compatibleTfs.push(tfs['1']);
    if (execTf >= 15) {
      for (const [k, info] of Object.entries(tfs)) {
        const tfNum = Number(k);
        if (tfNum >= 15 && execTf % tfNum === 0 && info) compatibleTfs.push(info);
      }
    }
    if (Object.keys(tfs).length > 0 && compatibleTfs.length === 0) {
      push(
        'exec_timeframe_minutes',
        'spec',
        1,
        'TIMEFRAME',
        translate('intraday.validate.tfIncompatible', {
          sources: symbolMeta.sources?.join('/') || '--',
          execTf,
        }),
      );
    } else if (compatibleTfs.length > 0) {
      const ok = compatibleTfs.some(c => String(spec.start) >= c.start && String(spec.end) <= c.end);
      if (!ok) {
        push(
          'start',
          'spec',
          1,
          'WINDOW',
          translate('intraday.validate.windowOutOfBounds', {
            start: String(spec.start),
            end: String(spec.end),
          }),
        );
      }
    }
  }
  if (!spec.name) {
    push('name', 'spec', 1, 'NAME', translate('intraday.validate.nameMissing'));
  }

  // Strategy-specific semantic & dependency checks
  if (draft.strategy_id === 'divergence_reversal') {
    const divTf = Number(params.divergence_timeframe_minutes || execTf);
    if (divTf < execTf || divTf % execTf !== 0) {
      push(
        'divergence_timeframe_minutes',
        'params',
        1,
        'TIMEFRAME',
        translate('intraday.validate.divTfInvalid', { divTf, execTf }),
      );
    }
    if (Number(params.macd_fast) >= Number(params.macd_slow)) {
      push('macd_fast', 'params', 2, 'PARAMS', translate('intraday.validate.macdOrder'));
    }
    if (Number(params.rsi_oversold) >= Number(params.rsi_overbought)) {
      push('rsi_oversold', 'params', 2, 'PARAMS', translate('intraday.validate.rsiOrder'));
    }
    if (Number(params.min_bars_between) >= Number(params.max_bars_between)) {
      push('min_bars_between', 'params', 2, 'PARAMS', translate('intraday.validate.divBarsOrder'));
    }
    if (Number(params.fib_tp1_ratio) >= Number(params.fib_tp2_ratio)) {
      push('fib_tp1_ratio', 'params', 3, 'PARAMS', translate('intraday.validate.fibTpOrder'));
    }
    if (
      (params.enable_orderflow_confirm || params.require_orderflow_confirm) &&
      !(symbolMeta?.capabilities?.has_taker_buy_volume ?? false)
    ) {
      push('enable_orderflow_confirm', 'params', 2, 'DATA_CAPABILITY', translate('intraday.validate.orderflowMissing'));
    }
  } else if (draft.strategy_id === 'configurable_ta_rule') {
    const htfMode = String(params.htf_filter_mode ?? 'none');
    const htfTf = Number(params.htf_timeframe_minutes ?? 60);
    if (htfMode !== 'none' && (htfTf < execTf || htfTf % execTf !== 0)) {
      push(
        'htf_timeframe_minutes',
        'params',
        1,
        'TIMEFRAME',
        translate('intraday.validate.htfInvalid', { htfTf, execTf }),
      );
    }
    if (Number(params.fast_length) >= Number(params.slow_length)) {
      push('fast_length', 'params', 2, 'PARAMS', translate('intraday.validate.fastSlowOrder'));
    }
    if (Number(params.tp1_rr) >= Number(params.tp2_rr)) {
      push('tp1_rr', 'params', 3, 'PARAMS', translate('intraday.validate.tpRrOrder'));
    }
  } else if (draft.strategy_id === 'ma_crossover_intraday') {
    if (Number(params.fast_length) >= Number(params.slow_length)) {
      push('fast_length', 'params', 2, 'PARAMS', translate('intraday.validate.fastSlowOrder'));
    }
    if (Number(params.tp1_atr_mult) >= Number(params.tp2_atr_mult)) {
      push('tp1_atr_mult', 'params', 3, 'PARAMS', translate('intraday.validate.tpAtrOrder'));
    }
  } else if (draft.strategy_id === 'generic_strategy') {
    const inds = Array.isArray(params.indicators) ? (params.indicators as GenericIndicatorSlot[]) : [];
    for (const ind of inds) {
      const tf = Number(ind.tf || 0);
      if (tf < execTf || tf % execTf !== 0) {
        push(
          'indicators',
          'params',
          2,
          'TIMEFRAME',
          translate('intraday.validate.indTfInvalid', {
            alias: ind.alias || ind.name,
            tf,
            execTf,
          }),
        );
        break;
      }
    }
    const td = String(params.trade_direction ?? 'both');
    const hasLong =
      (Array.isArray(params.long_entry_rules) && params.long_entry_rules.length > 0) ||
      Boolean(String(params.long_entry_expr ?? '').trim());
    const hasShort =
      (Array.isArray(params.short_entry_rules) && params.short_entry_rules.length > 0) ||
      Boolean(String(params.short_entry_expr ?? '').trim());
    if ((td === 'both' || td === 'long_only') && !hasLong) {
      push('indicators', 'params', 2, 'PARAMS', translate('intraday.validate.longRulesEmpty'));
    }
    if ((td === 'both' || td === 'short_only') && !hasShort) {
      push('indicators', 'params', 2, 'PARAMS', translate('intraday.validate.shortRulesEmpty'));
    }
  }

  // Instrument & session invariants
  const avoidMin = Number(instrument.opening_avoidance_minutes);
  if (!Number.isFinite(avoidMin) || avoidMin < 0) {
    push('opening_avoidance_minutes', 'instrument', 2, 'INSTRUMENT', translate('intraday.validate.openingNeg'));
  } else if (avoidMin > 0 && instrument.session_open_utc_minutes === null) {
    push(
      'session_open_utc_minutes',
      'instrument',
      2,
      'INSTRUMENT',
      translate('intraday.validate.openingNeedsOpen'),
    );
  }
  if (
    instrument.session_open_utc_minutes !== null &&
    (!Number.isFinite(Number(instrument.session_open_utc_minutes)) ||
      Number(instrument.session_open_utc_minutes) < 0 ||
      Number(instrument.session_open_utc_minutes) > 1439)
  ) {
    push('session_open_utc_minutes', 'instrument', 2, 'INSTRUMENT', translate('intraday.validate.sessionOpenRange'));
  }
  if (
    instrument.session_close_utc_minutes !== null &&
    (!Number.isFinite(Number(instrument.session_close_utc_minutes)) ||
      Number(instrument.session_close_utc_minutes) < 0 ||
      Number(instrument.session_close_utc_minutes) > 1439)
  ) {
    push('session_close_utc_minutes', 'instrument', 2, 'INSTRUMENT', translate('intraday.validate.sessionCloseRange'));
  }

  for (const key of ['tick_size', 'point_value'] as const) {
    const val = Number(instrument[key]);
    if (!Number.isFinite(val) || val <= 0) {
      push(key, 'instrument', 3, 'INSTRUMENT', translate('intraday.validate.mustBePositive', { key: labelFor(key) }));
    }
  }
  for (const key of [
    'qty_step',
    'min_qty',
    'commission_per_unit',
    'commission_bps',
    'slippage_ticks',
    'slippage_bps',
    'funding_bps_per_8h',
  ] as const) {
    const val = Number(instrument[key]);
    if (!Number.isFinite(val) || val < 0) {
      push(key, 'instrument', 3, 'INSTRUMENT', translate('intraday.validate.mustBeNonNeg', { key: labelFor(key) }));
    }
  }

  // Risk & cross-cost invariants
  const eq = Number(risk.initial_equity);
  const rpt = Number(risk.risk_per_trade);
  const mdl = Number(risk.max_daily_loss);
  const mtd = Number(risk.max_trades_per_day);
  const mtp = Number(risk.max_total_position);
  if (!Number.isFinite(eq) || eq < 100) {
    push('initial_equity', 'risk', 3, 'RISK', translate('intraday.validate.equityMin'));
  }
  if (!Number.isFinite(rpt) || rpt <= 0) {
    push('risk_per_trade', 'risk', 3, 'RISK', translate('intraday.validate.riskPos'));
  } else if (risk.risk_is_fraction) {
    if (rpt > 0.25) {
      push('risk_per_trade', 'risk', 3, 'RISK', translate('intraday.validate.riskFracMax'));
    }
  } else {
    if (Number.isFinite(eq) && rpt >= eq) {
      push('risk_per_trade', 'risk', 3, 'RISK', translate('intraday.validate.riskLtEquity'));
    }
    if (Number.isFinite(mdl) && rpt > mdl) {
      push('risk_per_trade', 'risk', 3, 'RISK', translate('intraday.validate.riskLeDaily'));
    }
  }
  if (!Number.isFinite(mdl) || mdl <= 0) {
    push('max_daily_loss', 'risk', 3, 'RISK', translate('intraday.validate.dailyLossPos'));
  }
  if (!Number.isFinite(mtd) || mtd < 1) {
    push('max_trades_per_day', 'risk', 3, 'RISK', translate('intraday.validate.maxTradesMin'));
  }
  if (!Number.isFinite(mtp) || mtp <= 0) {
    push('max_total_position', 'risk', 3, 'RISK', translate('intraday.validate.maxPosPos'));
  }
  if (
    risk.daily_profit_target !== null &&
    (!Number.isFinite(Number(risk.daily_profit_target)) || Number(risk.daily_profit_target) <= 0)
  ) {
    push('daily_profit_target', 'risk', 3, 'RISK', translate('intraday.validate.dailyProfitPos'));
  }
  if (risk.max_leverage !== null && (!Number.isFinite(Number(risk.max_leverage)) || Number(risk.max_leverage) <= 0)) {
    push('max_leverage', 'risk', 3, 'RISK', translate('intraday.validate.maxLevPos'));
  }
  if (risk.slippage_limit_ticks !== null) {
    const lim = Number(risk.slippage_limit_ticks);
    const slipT = Number(instrument.slippage_ticks);
    if (!Number.isFinite(lim) || lim < 0) {
      push('slippage_limit_ticks', 'risk', 3, 'RISK', translate('intraday.validate.slipLimitNonNeg'));
    } else if (Number.isFinite(slipT) && slipT > lim) {
      push(
        'slippage_ticks',
        'instrument',
        3,
        'RISK',
        translate('intraday.validate.slipExceedsLimit', { slip: slipT, limit: lim }),
      );
    }
  }

  // Generic numeric field min/max checks from schema
  for (const field of fields) {
    if (!isFieldApplicable(field, flat)) continue;
    const val = flat[field.key];
    if (field.type === 'int' || field.type === 'float') {
      const n = Number(val);
      if (!Number.isFinite(n)) {
        push(
          field.key,
          field.scope ?? 'params',
          field.step ?? 2,
          'INVALID_NUM',
          translate('intraday.validate.invalidNum', { label: field.label }),
        );
        continue;
      }
      if (field.min !== undefined && n < field.min) {
        push(
          field.key,
          field.scope ?? 'params',
          field.step ?? 2,
          'RANGE',
          translate('intraday.validate.belowMin', { label: field.label, min: field.min }),
        );
      }
      if (field.max !== undefined && n > field.max) {
        push(
          field.key,
          field.scope ?? 'params',
          field.step ?? 2,
          'RANGE',
          translate('intraday.validate.aboveMax', { label: field.label, max: field.max }),
        );
      }
    } else if (field.type === 'tier_triple') {
      if (!Array.isArray(val) || val.length !== 3 || val.some(v => !Number.isFinite(Number(v)) || Number(v) <= 0)) {
        push(
          field.key,
          field.scope ?? 'params',
          field.step ?? 3,
          'RANGE',
          translate('intraday.validate.tierTriplePos', { label: field.label }),
        );
      }
    }
  }

  void confirmations;
  return issues;
}

export function buildAutoConfirmationState(
  draft: IntradayDraft,
  form: IntradayForm | null | undefined,
  strategyMeta: IntradayStrategyMeta | undefined,
): ConfirmationState {
  const symbolMeta = form?.symbols.find(s => s.symbol === draft.symbol.trim().toUpperCase());
  const { flat } = extractDraftValues(draft, strategyMeta, symbolMeta);
  const fields = allWizardSchemaFields(form, strategyMeta);
  const nowIso = new Date().toISOString();
  const manual: Record<string, ManualConfirmationEntry> = {};
  const recommended: Record<string, RecommendedConfirmationEntry> = {};

  for (const field of fields) {
    if (!isFieldApplicable(field, flat)) continue;
    const effClass = getEffectiveParamClass(field, symbolMeta, flat);
    if (effClass === 'manual') {
      manual[field.key] = {
        confirmed: true,
        value: flat[field.key],
        confirmed_at: nowIso,
      };
    } else if (effClass === 'recommended') {
      const recVal = field.recommended_value ?? field.default;
      const same = valuesRoughlyEqual(flat[field.key], recVal);
      recommended[field.key] = {
        confirmed: true,
        status: same ? 'accepted' : 'modified',
        recommended_value: recVal,
        value: flat[field.key],
        confirmed_at: nowIso,
      };
    }
  }
  return { manual, recommended };
}

export function computeGateState(
  draft: IntradayDraft,
  form: IntradayForm | null | undefined,
  strategyMeta: IntradayStrategyMeta | undefined,
  confirmations: ConfirmationState,
  opts: {
    backendChecked: boolean;
    submittedState?: 'PROPOSED' | 'QUEUED' | 'RUNNING' | 'DONE' | 'FAILED' | null;
  },
): GateEvaluation {
  const symbolMeta = form?.symbols.find(s => s.symbol === draft.symbol.trim().toUpperCase());
  const { spec, flat } = extractDraftValues(draft, strategyMeta, symbolMeta);
  const blockingIssues = validateDraftLocally(draft, form, strategyMeta, confirmations);
  const fields = allWizardSchemaFields(form, strategyMeta);

  let autoCount = 0;
  let manualTotal = 0;
  let recommendedTotal = 0;

  const stepStatusByStep: Record<number, StepGateStatus> = {};
  for (let s = 1; s <= 4; s++) {
    stepStatusByStep[s] = {
      step: s,
      issues: [],
      autoCount: 0,
      manualTotal: 0,
      manualConfirmed: 0,
      recommendedTotal: 0,
      recommendedConfirmed: 0,
      complete: true,
    };
  }

  for (const iss of blockingIssues) {
    const clampedStep = Math.min(4, Math.max(1, Number(iss.step) || 1));
    const bucket = stepStatusByStep[clampedStep];
    bucket.issues.push(iss);
    bucket.complete = false;
  }

  for (const field of fields) {
    if (!isFieldApplicable(field, flat)) continue;
    const stepNo = Math.min(4, Math.max(1, Number(field.step) || 2));
    const bucket = stepStatusByStep[stepNo];
    const effClass = getEffectiveParamClass(field, symbolMeta, flat);

    if (effClass === 'auto') {
      autoCount += 1;
      bucket.autoCount += 1;
    } else if (effClass === 'manual') {
      manualTotal += 1;
      bucket.manualTotal += 1;
      bucket.manualConfirmed += 1;
    } else {
      recommendedTotal += 1;
      bucket.recommendedTotal += 1;
      bucket.recommendedConfirmed += 1;
    }
  }

  // Step 1 also reflects auto data-source items
  stepStatusByStep[1].autoCount += symbolMeta ? 3 : 0;
  autoCount += symbolMeta ? 3 : 0;
  stepStatusByStep[4].complete = blockingIssues.length === 0 && opts.backendChecked;

  let state: WorkflowGateState;
  if (opts.submittedState === 'RUNNING' || opts.submittedState === 'QUEUED') {
    state = 'running';
  } else if (opts.submittedState === 'DONE') {
    state = 'done';
  } else if (opts.submittedState === 'FAILED') {
    state = 'failed';
  } else if (blockingIssues.length > 0) {
    state = 'unconfigured';
  } else if (opts.submittedState === 'PROPOSED' || opts.backendChecked) {
    state = 'ready';
  } else {
    state = 'validated';
  }

  return {
    state,
    autoCount,
    manualTotal,
    manualConfirmed: manualTotal,
    recommendedTotal,
    recommendedConfirmed: recommendedTotal,
    blockingIssues,
    unconfirmedKeys: [],
    stepStatusByStep,
  };
}

export function buildStrictIntradayBody(
  d: IntradayDraft,
  form: IntradayForm | null | undefined,
  strategyMeta: IntradayStrategyMeta | undefined,
  confirmations: ConfirmationState,
  dryRun: boolean,
) {
  const symbolMeta = form?.symbols.find(s => s.symbol === d.symbol.trim().toUpperCase());
  const { spec, params, instrument, risk, flat } = extractDraftValues(d, strategyMeta, symbolMeta);
  const fields = allWizardSchemaFields(form, strategyMeta);
  const nowIso = new Date().toISOString();
  const submitter = String(spec.submitted_by || '').trim() || 'owner';

  const manualOut: Record<string, { confirmed: boolean; value: unknown; confirmed_at?: string }> = {};
  const recommendedOut: Record<
    string,
    { confirmed: boolean; status: string; recommended_value: unknown; value: unknown; confirmed_at?: string }
  > = {};

  for (const field of fields) {
    if (!isFieldApplicable(field, flat)) continue;
    const effClass = getEffectiveParamClass(field, symbolMeta, flat);
    if (effClass === 'manual') {
      const entry = confirmations.manual[field.key];
      manualOut[field.key] = {
        confirmed: true,
        value: flat[field.key],
        confirmed_at: entry?.confirmed_at ?? nowIso,
      };
    } else if (effClass === 'recommended') {
      const entry = confirmations.recommended[field.key];
      const recVal = field.recommended_value ?? field.default;
      const same = valuesRoughlyEqual(flat[field.key], recVal);
      recommendedOut[field.key] = {
        confirmed: true,
        status: same ? 'accepted' : 'modified',
        recommended_value: recVal,
        value: flat[field.key],
        confirmed_at: entry?.confirmed_at ?? nowIso,
      };
    }
  }

  const execTf = Number(spec.exec_timeframe_minutes || 5);
  const expectedAuto: Record<string, unknown> = {
    strategy_version: strategyMeta?.version ?? `${d.strategy_id}/2.0`,
  };
  if (symbolMeta?.data_version) expectedAuto.data_version = symbolMeta.data_version;

  return {
    name: String(spec.name),
    symbol: String(spec.symbol),
    strategy_id: d.strategy_id,
    exec_timeframe_minutes: execTf,
    start: String(spec.start),
    end: String(spec.end),
    params,
    instrument,
    risk,
    hypothesis_id: d.hypothesis_id ? d.hypothesis_id : null,
    submitted_by: submitter,
    dry_run: dryRun,
    strict_confirm: true,
    confirmation: {
      confirmed_by: submitter,
      confirmed_at: nowIso,
      expected_auto: expectedAuto,
      manual: manualOut,
      recommended: recommendedOut,
    },
  };
}

/** Legacy payload builder preserved for backwards compatibility with non-wizard callers and existing unit tests. */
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
