import { apiFetch } from '../utils/api';

export type EquityMode = 'compound_live_equity' | 'fixed_base_equity';
export type RiskSizingMode = 'fixed' | 'scoring_kelly';
export type DirectionMode = 'both' | 'long_only' | 'short_only';
export type DrawdownBasis = 'peak_equity' | 'initial_equity';
export type ValueAreaMode = 'intraday_expanding' | 'rolling_24h';
export type MinStopPolicy = 'clamp' | 'reject';
export type VolumeFilterMode = 'none' | 'contracting' | 'expanding';
export type SerialFilterScope = 'per_symbol' | 'portfolio';
export type PortfolioRiskPolicy = 'scale_down' | 'reject';
export type TimeframeMinutes = 15 | 60 | 240;

export interface GianlucaWaveConfig {
  // 1. Core — Universe, Window & Direction
  symbols: string[];
  timeframe_minutes: TimeframeMinutes;
  start_date: string;
  end_date: string;
  initial_equity: number;
  direction_mode: DirectionMode;

  // 2. Core — Dynamic Compounding & Sizing
  equity_mode: EquityMode;
  risk_sizing_mode: RiskSizingMode;
  risk_per_trade_pct: number;
  max_risk_per_trade_pct: number;
  max_leverage: number;

  // 3. Core — Strategy Entry & Exit
  rr: number;
  min_stop_pct: number;
  max_stop_pct: number;
  stop_buffer_atr: number;
  min_breakout_atr: number;
  volume_filter_mode: VolumeFilterMode;
  enable_struct_cap: boolean;
  allow_continuation_entries: boolean;

  // 4. Core — Portfolio Risk & Drawdown Protection
  max_concurrent_positions: number;
  portfolio_risk_cap: number;
  drawdown_basis: DrawdownBasis;
  halt_on_max_drawdown: boolean;
  max_account_drawdown_pct: number;
  enable_drawdown_risk_scaling: boolean;
  drawdown_derisk_threshold_pct: number;
  drawdown_derisk_multiplier: number;

  // 5. Advanced — Large-Capital Guardrails, Structure Filters & Cadence
  max_equity_cap_usdt: number | null;
  max_notional_per_symbol_usdt: number | null;
  value_area_mode: ValueAreaMode;
  min_stop_policy: MinStopPolicy;
  enable_atr_regime_filter: boolean;
  allowed_atr_pct_min: number;
  allowed_atr_pct_max: number;
  enable_bocpd: boolean;
  bocpd_max_regime_age: number | null;
  enable_wave_exhaustion: boolean;
  exhaustion_scale: number;
  enable_serial_filter: boolean;
  serial_filter_scope: SerialFilterScope;
  min_quality_score: number;
  max_trades_per_day_per_symbol: number;
  symbol_loss_cooldown_bars: number;
  portfolio_risk_policy: PortfolioRiskPolicy;
}

export interface ExecutionAssumptions {
  entry_fee_bps: number;
  tp_fee_bps: number;
  sl_fee_bps: number;
  liquidation_fee_bps: number;
  slippage_bps: number;
  tp_slippage_bps: number;
  tp_requires_strict_penetration: boolean;
  leverage_safety_factor: number;
  kelly_fraction_scale: number;
  auto_min_intraday_bars: number;
}

export interface GianlucaWaveBounds {
  whitelisted_symbols: string[];
  default_core_symbols: string[];
  timeframe_minutes: number[];
  direction_modes?: DirectionMode[];
  risk_sizing_modes?: RiskSizingMode[];
  window_days: {
    min: number;
    max_15m: number;
    max_1h_4h: number;
  };
  max_leverage: {
    min: number;
    max: number;
    high_risk_warning_threshold: number;
  };
  [key: string]: unknown;
}

export interface EmpiricalRiskNotice {
  stat_kind: string;
  authorizes_orders: boolean;
  historical_6y_status: string;
  isolated_from_live_books: string[];
  high_leverage_warning_threshold: number;
  summary_code: string;
}

export interface GianlucaWaveConfigView {
  ok?: boolean;
  engine: string;
  kind: string;
  stat_kind: string;
  authorizes_orders: boolean;
  schema_version: number;
  source: 'user_saved' | 'default_yaml';
  updated_at_utc: string | null;
  spec_sha256: string;
  high_leverage_warning: boolean;
  config: GianlucaWaveConfig;
  default_config: GianlucaWaveConfig;
  bounds: GianlucaWaveBounds;
  execution_assumptions?: ExecutionAssumptions;
  available_local_symbols: string[];
  latest_local_date: string | null;
  empirical_risk_notice: EmpiricalRiskNotice;
}

export interface EquityCurvePoint {
  date: string;
  ts_ms: number;
  equity: number;
  drawdown: number;
}

export interface CostSummaryMetrics {
  initial_equity: number;
  final_equity: number | null;
  peak_equity: number | null;
  equity_mode: string;
  direction_mode?: string;
  drawdown_basis: string;
  halt_on_max_drawdown: boolean;
  gross_pnl: number | null;
  net_pnl: number | null;
  gross_return: number | null;
  total_return: number | null;
  total_fees: number | null;
  total_slippage: number | null;
  total_funding: number | null;
  trades: number;
  virtual_trades: number;
  win_rate: number | null;
  avg_win_r: number | null;
  avg_loss_r: number | null;
  payoff_ratio: number | null;
  expectancy_r: number | null;
  expectancy_usdt: number | null;
  sharpe_annualized: number | null;
  sortino_annualized: number | null;
  cagr: number | null;
  calmar: number | null;
  max_drawdown: number | null;
  liquidation_count: number;
  step_min_notional_rejections: number;
  step_min_notional_rejection_rate: number | null;
  step_min_notional_rejections_by_symbol: Record<string, number>;
  bracket_leverage_downgrades: number;
  clamped_by_max_notional_per_symbol: number;
  derisked_entries_by_drawdown: number;
  symbols_unlocked_after_compounding: Record<string, { ts_ms: number; equity: number; notional: number }>;
  circuit_breaker_triggered: boolean;
  circuit_breaker_ts_ms: number | null;
  would_halt_ts_ms: number | null;
  circuit_breaker_peak_equity: number | null;
  circuit_breaker_threshold_equity: number | null;
}

export interface FundingDiagnosticsSummary {
  status: string;
  total_active_day_slots: number;
  observed_slots: number;
  zero_rate_slots: number;
  missing_slots: number;
  coverage_ratio: number | null;
  has_silent_zero_fallback: boolean;
  observed_intervals_hours: number[];
}

export interface GianlucaWaveBacktestResult {
  run_id: string;
  created_at_utc: string;
  engine: string;
  kind: string;
  stat_kind: string;
  authorizes_orders: boolean;
  spec_sha256: string;
  config: GianlucaWaveConfig;
  window: [string, string];
  symbols_active: string[];
  high_leverage_warning: boolean;
  verdict: 'PASS_EXPLORATORY' | 'INSUFFICIENT' | string;
  verdict_reasons: string[];
  cost_1x: CostSummaryMetrics;
  cost_2x: CostSummaryMetrics | null;
  circuit_breaker_date_1x: string | null;
  equity_curve_1x: EquityCurvePoint[];
  equity_curve_2x: EquityCurvePoint[];
  funding_diagnostics: FundingDiagnosticsSummary;
  compounding_diagnostics: {
    equity_mode: string | null;
    drawdown_basis: string | null;
    halt_on_max_drawdown: boolean | null;
    peak_equity: number | null;
    bracket_leverage_downgrades: number | null;
    clamped_by_max_notional_per_symbol: number | null;
    derisked_entries_by_drawdown: number | null;
    step_min_notional_rejections_by_symbol: Record<string, number> | null;
    symbols_unlocked_after_compounding: Record<string, { ts_ms: number; equity: number; notional: number }> | null;
    would_halt_ts_ms: number | null;
    circuit_breaker_peak_equity: number | null;
    circuit_breaker_threshold_equity: number | null;
  };
  execution_elapsed_ms: number;
  execution_assumptions?: ExecutionAssumptions;
  empirical_risk_notice: EmpiricalRiskNotice;
}

export interface GianlucaWaveRunSummary {
  run_id: string;
  created_at_utc: string;
  stat_kind: string;
  authorizes_orders: boolean;
  spec_sha256: string;
  symbols: string[];
  timeframe_minutes: number;
  direction_mode?: string;
  window: [string, string];
  equity_mode: string;
  cost_stress_2x?: boolean;
  initial_equity: number;
  final_equity_1x: number | null;
  final_equity_2x: number | null;
  total_return_1x: number | null;
  total_return_2x: number | null;
  sharpe_1x: number | null;
  sharpe_2x: number | null;
  max_drawdown_1x: number | null;
  trades: number;
  win_rate: number | null;
  payoff_ratio: number | null;
  liquidation_count: number;
  step_min_notional_rejections: number;
  circuit_breaker_triggered: boolean;
  circuit_breaker_date: string | null;
  funding_status: string | null;
  verdict: string;
  verdict_reasons: string[];
  elapsed_ms: number;
}

export interface GianlucaWaveRunsResponse {
  engine: string;
  kind: string;
  stat_kind: string;
  authorizes_orders: boolean;
  count: number;
  runs: GianlucaWaveRunSummary[];
}

export interface ApiFieldError {
  field: string;
  message: string;
}

export class GianlucaWaveApiError extends Error {
  status: number;
  code: string | null;
  fieldErrors: ApiFieldError[];

  constructor(status: number, message: string, code: string | null = null, fieldErrors: ApiFieldError[] = []) {
    super(message);
    this.name = 'GianlucaWaveApiError';
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

export function parseGianlucaWaveApiError(status: number, body: unknown): GianlucaWaveApiError {
  const fieldErrors: ApiFieldError[] = [];
  let code: string | null = null;
  let message = `HTTP ${status}`;

  if (body && typeof body === 'object') {
    const detail = (body as { detail?: unknown }).detail;
    if (Array.isArray(detail)) {
      for (const item of detail) {
        if (!item || typeof item !== 'object') continue;
        const rawLoc = (item as { loc?: unknown }).loc;
        const rawMsg = String((item as { msg?: unknown }).msg ?? 'Invalid value');
        const locParts = Array.isArray(rawLoc)
          ? rawLoc.filter(p => p !== 'body' && p !== 'config').map(p => String(p))
          : [];
        fieldErrors.push({
          field: locParts.length > 0 ? locParts.join('.') : 'config',
          message: rawMsg,
        });
      }
      if (fieldErrors.length > 0) {
        code = 'VALIDATION_ERROR';
        message = fieldErrors.map(e => `${e.field}: ${e.message}`).join('; ');
      }
    } else if (detail && typeof detail === 'object') {
      const d = detail as { code?: unknown; message?: unknown };
      code = d.code ? String(d.code) : null;
      message = d.message ? String(d.message) : message;
    } else if (typeof detail === 'string' && detail.trim()) {
      message = detail.trim();
    }
  }

  return new GianlucaWaveApiError(status, message, code, fieldErrors);
}

async function handleJson<T>(res: Response): Promise<T> {
  if (res.ok) {
    return (await res.json()) as T;
  }
  let parsed: unknown = null;
  try {
    parsed = await res.json();
  } catch {
    parsed = null;
  }
  throw parseGianlucaWaveApiError(res.status, parsed);
}

export async function fetchGianlucaWaveConfig(): Promise<GianlucaWaveConfigView> {
  const res = await apiFetch('/api/research/gianluca-wave/config');
  return handleJson<GianlucaWaveConfigView>(res);
}

export async function saveGianlucaWaveConfig(config: GianlucaWaveConfig): Promise<GianlucaWaveConfigView> {
  const res = await apiFetch('/api/research/gianluca-wave/config', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  return handleJson<GianlucaWaveConfigView>(res);
}

export async function resetGianlucaWaveConfig(): Promise<GianlucaWaveConfigView> {
  const res = await apiFetch('/api/research/gianluca-wave/config/reset', {
    method: 'POST',
  });
  return handleJson<GianlucaWaveConfigView>(res);
}

export async function runGianlucaWaveBacktest(
  config: GianlucaWaveConfig,
  options: { save_config?: boolean; cost_stress_2x?: boolean } = {},
): Promise<GianlucaWaveBacktestResult> {
  const res = await apiFetch('/api/research/gianluca-wave/backtest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      config,
      save_config: options.save_config ?? false,
      cost_stress_2x: options.cost_stress_2x ?? true,
    }),
  });
  return handleJson<GianlucaWaveBacktestResult>(res);
}

export async function fetchGianlucaWaveRuns(): Promise<GianlucaWaveRunsResponse> {
  const res = await apiFetch('/api/research/gianluca-wave/runs?limit=20');
  return handleJson<GianlucaWaveRunsResponse>(res);
}
