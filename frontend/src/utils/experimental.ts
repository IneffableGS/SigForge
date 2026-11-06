// Experimental trader and account event stream (HG-EXEC-INFRA-1105; owner 2026-11-05 "增加对应的前端页面").
// Read-only view helpers over GET /api/experimental/*. Missing data stays missing ("--"); nothing is
// derived that the backend does not carry.

export type Level = 'ok' | 'warn' | 'bad' | 'missing';

export interface Health {
  level: Level;
  label: string;
}

export interface ExperimentalPosition {
  symbol: string;
  amount: number;
  position_side?: string;
  unrealized_usdt?: number;
}

export interface ExperimentalStatus {
  at: string;
  env: string;
  pnl_usdt: number;
  stop_at_usdt: number;
  stopped: boolean;
  positions: ExperimentalPosition[];
  scope_expires_at?: string;
  last_plan_id?: string | null;
  last_unattended_run?: UnattendedRun | null;
}

export interface UnattendedRun {
  at: string;
  env?: string;
  plan_id?: string | null;
  executed?: number;
  orders?: number;
  result: 'OK' | 'FAILED' | 'STOPPED' | string;
  error?: string;
  notes?: string[];
}

export interface StreamStatus {
  connected?: boolean;
  updated_at?: string;
  sessions?: number;
  reconnects?: number;
  last_error?: string | null;
  last_message_at?: string | null;
  fills_by_source?: Record<string, number>;
  events?: number;
  parse_errors?: number;
}

export interface CommissionRates {
  at: string;
  rates: { symbol: string; makerCommissionRate?: string; takerCommissionRate?: string; error?: string }[];
}

export interface ExperimentalAccount {
  env: 'demo' | 'mainnet';
  status: ExperimentalStatus | null;
  state: Record<string, unknown> | null;
  stop_file: boolean;
  last_unattended_run: UnattendedRun | null;
  account_events: StreamStatus | null;
  commission_rates: CommissionRates | null;
}

export interface OrderRow {
  at: string;
  client_order_id: string;
  symbol: string;
  side: string;
  quantity: string;
  purpose: string;
  notional_usdt: number | null;
  outcome: string;
  detail: string | null;
  executed_qty: string | null;
  avg_price: string | null;
}

export interface FillRow {
  symbol: string;
  trade_id: string;
  order_id: string;
  side: string;
  qty: string;
  price: string;
  commission: string;
  commission_asset: string;
  maker: boolean;
  trade_ms: number;
  source: string;
}

const HOUR_MS = 3600_000;

const ageMs = (iso: string | undefined | null, nowMs: number): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isFinite(t) ? nowMs - t : null;
};

export function accountHealth(account: ExperimentalAccount, nowMs: number): Health {
  if (account.stop_file || account.status?.stopped) return { level: 'bad', label: '已停止（恢复需要你确认）' };
  if (!account.status) return { level: 'missing', label: '无数据' };
  const age = ageMs(account.status.at, nowMs);
  if (age === null || age > HOUR_MS) return { level: 'warn', label: '状态超过 1 小时未更新' };
  return { level: 'ok', label: '运行中' };
}

export function streamHealth(stream: StreamStatus | null, nowMs: number): Health {
  if (!stream) return { level: 'missing', label: '未运行' };
  const age = ageMs(stream.updated_at, nowMs);
  if (age === null || age > HOUR_MS) return { level: 'bad', label: '已停止更新' };
  return stream.connected ? { level: 'ok', label: '在线' } : { level: 'warn', label: '重连中' };
}

/** USDT of further loss allowed before the cumulative stop flattens everything. */
export function stopDistanceUsdt(status: ExperimentalStatus | null): number | null {
  if (!status || !Number.isFinite(status.pnl_usdt) || !Number.isFinite(status.stop_at_usdt)) return null;
  return status.pnl_usdt - status.stop_at_usdt;
}

export function outcomeTone(outcome: string): Level {
  if (outcome === 'FILLED') return 'ok';
  if (outcome === 'ERROR') return 'bad';
  return 'warn';
}

export const TONE_CLASS: Record<Level, string> = {
  ok: 'text-emerald-300 border-emerald-800 bg-emerald-950/40',
  warn: 'text-amber-300 border-amber-800 bg-amber-950/40',
  bad: 'text-rose-300 border-rose-800 bg-rose-950/40',
  missing: 'text-slate-400 border-slate-700 bg-slate-900',
};

export const fmt = (value: number | null | undefined, digits = 2): string =>
  value === null || value === undefined || !Number.isFinite(value) ? '--' : value.toFixed(digits);

// ---- strategies, exits inside the week, S4 events, routes (GET /api/experimental/{env}/strategies;
// CHG-2026-11-050) ----

export interface StrategyRow {
  id: string;
  rule: string;
  tier: number;
  equity_usdt: number;
  stop_usdt: number;
  active_from: string | null;
  active: boolean;
  virtual: { cum_pnl_usdt: number | null; stopped: boolean; last_at: string | null; gross_usdt: number } | null;
  ladder: { verdict?: string; weeks?: number; events_completed?: number; criteria?: Record<string, boolean> } | null;
}

export interface ExitLevel {
  symbol: string;
  side: number;
  entry: number | null;
  stop: number | null;
  take: number | null;
  notional_usdt: number | null;
  mode: 'exchange' | 'monitor';
  state: string;
  closed_mark: number | null;
}

export interface RouteSummary {
  runs: number;
  failed_runs: number;
  direct_ok: number;
  direct_fail: number;
  fallback_ok: number;
  fallback_fail: number;
}

export interface S4Event {
  symbol: string;
  kind?: string;
  status: string;
  entry_day?: string;
  exit_day?: string;
  note?: string;
}

export interface StrategiesView {
  strategies: StrategyRow[];
  exits: { set_at: string | null; levels: ExitLevel[]; orders_failed: Record<string, string> } | null;
  s4: { events: S4Event[]; stopped: boolean; last_run: { at: string; result: string; blockers?: string[] } | null };
  routes: RouteSummary & { last: Record<string, unknown> | null };
}

const EXIT_STATE: Record<string, Health> = {
  open: { level: 'ok', label: '挂单中' },
  stop: { level: 'bad', label: '已止损' },
  take: { level: 'ok', label: '已止盈' },
};

export function exitState(state: string): Health {
  return EXIT_STATE[state] ?? { level: 'warn', label: '已平仓（其他原因）' };
}

export const exitModeLabel = (mode: string): string => (mode === 'exchange' ? '交易所条件单' : '监控执行');

/** Percent move from the entry to a level (positive = up). */
export function levelMovePct(entry: number | null | undefined, level: number | null | undefined): number | null {
  if (!entry || level === null || level === undefined || !Number.isFinite(entry) || !Number.isFinite(level)) return null;
  return (level / entry - 1) * 100;
}

export function routeHealth(r: RouteSummary | null | undefined): Health {
  if (!r || !r.runs) return { level: 'missing', label: '无记录' };
  const share = r.failed_runs / r.runs;
  const label = `近 24 小时监控失败 ${r.failed_runs} / ${r.runs} 次`;
  if (share === 0) return { level: 'ok', label };
  return { level: share <= 0.1 ? 'warn' : 'bad', label };
}

const EVENT_STATUS: Record<string, string> = {
  PENDING: '待入场', OPEN: '持有中', CLOSED: '已到期平仓', GONE: '被交易所平掉', MISSED: '错过', SKIPPED: '跳过',
};
export const eventStatusLabel = (s: string): string => EVENT_STATUS[s] ?? s;

const VERDICT: Record<string, string> = { PROMOTABLE: '可进级', OBSERVING: '观察中', DEMOTE: '应降级', STOPPED: '已停止' };
export const verdictLabel = (v: string | undefined | null): string => (v ? VERDICT[v] ?? v : '--');
