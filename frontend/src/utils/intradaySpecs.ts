// Intraday multi-timeframe strategy specs (/api/research/intraday-specs*).
import type { MinuteSymbolMeta } from './indicators';
import type { RunView } from './runRecords';

export interface IntradayStrategyMeta {
  strategy_id: string;
  name: string;
  description: string;
  default_params: Record<string, unknown>;
}

export interface IntradayForm {
  engine: string;
  symbols: MinuteSymbolMeta[];
  strategies: IntradayStrategyMeta[];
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

export interface IntradayDraft {
  name: string;
  symbol: string;
  strategy_id: 'divergence_reversal' | 'ma_crossover_intraday';
  exec_timeframe_minutes: number;
  divergence_timeframe_minutes: number;
  start: string;
  end: string;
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
  // MA crossover knobs
  ma_type: 'ema' | 'sma';
  fast_length: string;
  slow_length: string;
  // Instrument & Risk (§11)
  tick_size: string;
  point_value: string;
  commission_bps: string;
  slippage_ticks: string;
  opening_avoidance_minutes: string;
  risk_per_trade: string;
  max_daily_loss: string;
  daily_profit_target: string;
  max_trades_per_day: string;
  max_total_position: string;
  hypothesis_id: string;
  submitted_by: string;
}

export function emptyIntradayDraft(): IntradayDraft {
  return {
    name: 'Divergence Reversal 5m Exploratory',
    symbol: '',
    strategy_id: 'divergence_reversal',
    exec_timeframe_minutes: 5,
    divergence_timeframe_minutes: 5,
    start: '',
    end: '',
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
    ma_type: 'ema',
    fast_length: '20',
    slow_length: '50',
    tick_size: '0.01',
    point_value: '1.0',
    commission_bps: '4.0',
    slippage_ticks: '1.0',
    opening_avoidance_minutes: '0',
    risk_per_trade: '500',
    max_daily_loss: '1500',
    daily_profit_target: '',
    max_trades_per_day: '5',
    max_total_position: '25',
    hypothesis_id: '',
    submitted_by: '',
  };
}

function parseZones(raw: string): [number, number][] {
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

export function buildIntradayBody(d: IntradayDraft, dryRun: boolean) {
  const num = (raw: string, fallback: number) => {
    const v = Number(raw);
    return Number.isFinite(v) ? v : fallback;
  };
  const params =
    d.strategy_id === 'divergence_reversal'
      ? {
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
        }
      : {
          exec_timeframe_minutes: d.exec_timeframe_minutes,
          ma_type: d.ma_type,
          fast_length: Math.max(1, Math.round(num(d.fast_length, 20))),
          slow_length: Math.max(2, Math.round(num(d.slow_length, 50))),
        };

  return {
    name: d.name.trim(),
    symbol: d.symbol.trim().toUpperCase(),
    strategy_id: d.strategy_id,
    exec_timeframe_minutes: d.exec_timeframe_minutes,
    start: d.start,
    end: d.end,
    params,
    instrument: {
      tick_size: num(d.tick_size, 0.01),
      point_value: num(d.point_value, 1.0),
      commission_bps: num(d.commission_bps, 4.0),
      slippage_ticks: num(d.slippage_ticks, 1.0),
      opening_avoidance_minutes: Math.max(0, Math.round(num(d.opening_avoidance_minutes, 0))),
    },
    risk: {
      risk_per_trade: num(d.risk_per_trade, 500),
      max_daily_loss: num(d.max_daily_loss, 1500),
      daily_profit_target: d.daily_profit_target.trim() ? num(d.daily_profit_target, 0) : null,
      max_trades_per_day: Math.max(1, Math.round(num(d.max_trades_per_day, 5))),
      max_total_position: num(d.max_total_position, 25),
    },
    hypothesis_id: d.hypothesis_id || null,
    submitted_by: d.submitted_by.trim(),
    dry_run: dryRun,
  };
}

export const canCheckIntradaySpec = (d: IntradayDraft): boolean =>
  !!d.name.trim() && !!d.symbol.trim() && !!d.start && !!d.end;

export const canProposeIntradaySpec = (d: IntradayDraft): boolean =>
  canCheckIntradaySpec(d) && !!d.submitted_by.trim();
