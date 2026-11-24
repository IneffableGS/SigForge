// Experimental trader and account event stream (HG-EXEC-INFRA-1105; owner 2026-11-05 "增加对应的前端页面").
// Read-only view helpers over GET /api/experimental/*. Missing data stays missing ("--"); nothing is
// derived that the backend does not carry.
import { translate, type MessageKey } from '../i18n';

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
  mark_price?: number;
  liquidation_price?: number;
  isolated_margin?: number;
  leverage?: number;
}

export interface LiquidationRiskPosition {
  symbol: string;
  side: string;
  notional_usdt: number;
  isolated_margin_usdt: number;
  leverage: number;
  mark_price: number | null;
  liquidation_price: number | null;
  est_liq_distance_pct: number | null;
}

export interface LiquidationRiskSummary {
  margin_type: string;
  scope_leverage: number;
  positions_count: number;
  total_notional_usdt: number;
  total_isolated_margin_usdt: number;
  margin_utilization_pct: number | null;
  min_liq_distance_pct: number | null;
  risk_level: 'safe' | 'elevated' | 'critical' | string;
  positions: LiquidationRiskPosition[];
}

export interface RebalanceDriftSummary {
  has_targets: boolean;
  current_gross_usdt: number;
  target_gross_usdt: number;
  total_abs_diff_usdt: number;
  gross_drift_pct: number;
  max_symbol_drift_pct: number;
  threshold_pct: number;
  threshold_breached: boolean;
  top_drifts: {
    symbol: string;
    current_usdt: number;
    target_usdt: number;
    diff_usdt: number;
    drift_pct: number;
  }[];
}

/** What the trader last read from the backend Kill Switch (status.json ``kill_switch``; CHG-2026-11-064). */
export interface KillSwitchReading {
  state: 'normal' | 'stopped' | 'unreadable';
  detail: string;
  store: string;
  read_at: string;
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
  /** null: the scope names no Kill Switch; absent: written before the trader read one. */
  kill_switch?: KillSwitchReading | null;
}

export interface UnattendedRun {
  at: string;
  env?: string;
  plan_id?: string | null;
  executed?: number;
  orders?: number;
  /** One-sided notional of the plan's orders (USDT). */
  notional_usdt?: number;
  realized_pnl_usdt?: number | null;
  fee_usdt?: number | null;
  net_pnl_usdt?: number | null;
  is_close_event?: boolean;
  close_symbols?: string[];
  result: 'OK' | 'FAILED' | 'STOPPED' | string;
  error?: string;
  notes?: string[];
}

/** The orders a rebalance plan or close batch sent: client order ids are `<prefix>-<plan id>-<i>`. */
export function planOrders<T extends { client_order_id: string }>(orders: T[], planId: string | null | undefined): T[] {
  if (!planId) return [];
  const escaped = planId.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const suffix = new RegExp(`-${escaped}-\\d+$`);
  return orders.filter((o) => suffix.test(o.client_order_id ?? '')).reverse();
}

export function mergeRunsWithCloseEvents(runs: UnattendedRun[], orders: OrderRow[]): UnattendedRun[] {
  const knownPlanIds = new Set(runs.map(r => r.plan_id).filter((id): id is string => Boolean(id)));
  const sumOrders = (rows: OrderRow[]) => {
    const withPnl = rows.filter(o => typeof o.realized_pnl_usdt === 'number' && Number.isFinite(o.realized_pnl_usdt));
    if (!withPnl.length) return { pnl: null as number | null, fee: null as number | null, net: null as number | null };
    const pnl = withPnl.reduce((a, o) => a + (o.realized_pnl_usdt ?? 0), 0);
    const fee = withPnl.reduce((a, o) => a + (o.fee_usdt ?? 0), 0);
    const net = withPnl.reduce((a, o) => a + (o.net_pnl_usdt ?? ((o.realized_pnl_usdt ?? 0) - (o.fee_usdt ?? 0))), 0);
    return { pnl, fee, net };
  };

  const enrichedRuns: UnattendedRun[] = runs.map(r => {
    if (r.realized_pnl_usdt !== undefined) return r;
    const matched = planOrders(orders, r.plan_id);
    const { pnl, fee, net } = sumOrders(matched);
    return pnl === null ? r : { ...r, realized_pnl_usdt: pnl, fee_usdt: fee, net_pnl_usdt: net };
  });

  const extraGroups = new Map<string, OrderRow[]>();
  for (const o of orders) {
    const m = /^[a-z]+-(.+)-\d+$/i.exec(o.client_order_id ?? '');
    if (!m) continue;
    const batchId = m[1];
    if (knownPlanIds.has(batchId)) continue;
    const arr = extraGroups.get(batchId) ?? [];
    arr.push(o);
    extraGroups.set(batchId, arr);
  }

  const extraRuns: UnattendedRun[] = [];
  for (const [batchId, group] of extraGroups.entries()) {
    const sorted = [...group].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
    const notional = group.reduce((a, o) => a + (typeof o.notional_usdt === 'number' ? o.notional_usdt : 0), 0);
    const { pnl, fee, net } = sumOrders(group);
    extraRuns.push({
      at: sorted[0]?.at ?? '',
      plan_id: batchId,
      orders: group.length,
      executed: group.filter(o => o.outcome === 'FILLED').length,
      notional_usdt: notional,
      realized_pnl_usdt: pnl,
      fee_usdt: fee,
      net_pnl_usdt: net,
      is_close_event: true,
      close_symbols: Array.from(new Set(group.map(o => o.symbol).filter(Boolean))),
      result: group.some(o => o.outcome === 'ERROR') ? 'FAILED' : 'OK',
    });
  }

  return [...enrichedRuns, ...extraRuns].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

export interface RunNote {
  symbol: string | null;
  text: string;
}

/**
 * A plan note (`SYMBOL: reason`, written by the trader in English) in the UI language. Unknown
 * reasons are shown as written.
 */
export function runNote(note: string): RunNote {
  const m = /^([A-Z0-9]+):\s*(.*)$/.exec(note);
  const symbol = m ? m[1] : null;
  const reason = m ? m[2] : note;
  let r: RegExpExecArray | null;
  if ((r = /^([\d.]+) USDT below the ([\d.]+) USDT minimum order, skipped$/.exec(reason))) {
    return { symbol, text: translate('experimental.runs.note.belowMinimum', { amount: r[1], min: r[2] }) };
  }
  if ((r = /^([+-]?[\d.]+) rounds below the venue step, skipped$/.exec(reason))) {
    return { symbol, text: translate('experimental.runs.note.belowStep', { qty: r[1] }) };
  }
  if ((r = /^venue status (\w+), no new risk$/.exec(reason))) {
    return { symbol, text: translate('experimental.runs.note.venueStatus', { status: r[1] }) };
  }
  return { symbol, text: reason };
}

export interface PlanOrder {
  symbol: string;
  side: string;
  quantity: string;
  notional_usdt: number | null;
  purpose: string;
  reduce_only?: boolean;
}

/** A saved rebalance plan (GET /api/experimental/{env}/plans/{id}); absent fields are null. */
export interface RebalancePlan {
  plan_id: string;
  created_at: string | null;
  expires_at: string | null;
  targets_usdt: Record<string, number> | null;
  orders: PlanOrder[] | null;
  notes: string[] | null;
  opens: string[] | null;
}

export type BookStatus = 'ordered' | 'skipped' | 'unchanged' | 'closed';

export interface BookRow {
  symbol: string;
  /** Signed target notional in USDT (> 0 long); 0 when the plan closes a position it holds. */
  target: number;
  orders: PlanOrder[];
  status: BookStatus;
  note: string | null;
}

/**
 * The plan's target book, one row per contract: its target, the orders sent for it and why nothing was
 * sent. A contract with orders but no target is closed (target 0). Longs first, then shorts, by size.
 */
export function planBook(plan: RebalancePlan): BookRow[] {
  const targets = plan.targets_usdt ?? {};
  const orders = plan.orders ?? [];
  const notes = new Map<string, string>();
  for (const raw of plan.notes ?? []) {
    const n = runNote(raw);
    if (n.symbol) notes.set(n.symbol, n.text);
  }
  const symbols = new Set([...Object.keys(targets), ...orders.map((o) => o.symbol), ...notes.keys()]);
  const rows: BookRow[] = [...symbols].map((symbol) => {
    const mine = orders.filter((o) => o.symbol === symbol);
    const target = targets[symbol] ?? 0;
    const note = notes.get(symbol) ?? null;
    const status: BookStatus = mine.length
      ? symbol in targets ? 'ordered' : 'closed'
      : note ? 'skipped' : 'unchanged';
    return { symbol, target, orders: mine, status, note };
  });
  return rows.sort((a, b) => Number(b.target > 0) - Number(a.target > 0) || Math.abs(b.target) - Math.abs(a.target));
}

/** `ExperimentalLiveError: BOOK_EMPTY: no book targets` -> code and message (code null when there is none). */
export function runError(error: string): { code: string | null; message: string } {
  const m = /^(?:\w+Error:\s*)?([A-Z][A-Z0-9_]+):\s*(.*)$/s.exec(error);
  return m ? { code: m[1], message: m[2] } : { code: null, message: error };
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
  liquidation_risk?: LiquidationRiskSummary | null;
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
  realized_pnl_usdt?: number | null;
  fee_usdt?: number | null;
  net_pnl_usdt?: number | null;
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
  if (account.stop_file || account.status?.stopped) return { level: 'bad', label: translate('experimental.health.stopped') };
  if (!account.status) return { level: 'missing', label: translate('experimental.health.noData') };
  const age = ageMs(account.status.at, nowMs);
  if (age === null || age > HOUR_MS) return { level: 'warn', label: translate('experimental.health.stale') };
  const ks = account.status.kill_switch;
  if (ks && ks.state !== 'normal') return { level: 'warn', label: translate('experimental.health.killSwitch') };
  return { level: 'ok', label: translate('experimental.health.running') };
}

/** The backend Kill Switch as the trader last read it: anything but normal stops new risk, closing goes on. */
export function killSwitchHealth(account: ExperimentalAccount | null): Health {
  const ks = account?.status?.kill_switch;
  if (!ks) return { level: 'missing', label: translate('experimental.killSwitch.none') };
  if (ks.state === 'normal') return { level: 'ok', label: translate('experimental.killSwitch.normal') };
  const key = ks.state === 'stopped' ? 'experimental.killSwitch.stopped' : 'experimental.killSwitch.unreadable';
  return { level: 'bad', label: translate(key, { detail: ks.detail || '--' }) };
}

export function streamHealth(stream: StreamStatus | null, nowMs: number): Health {
  if (!stream) return { level: 'missing', label: translate('experimental.health.notRunning') };
  const age = ageMs(stream.updated_at, nowMs);
  if (age === null || age > HOUR_MS) return { level: 'bad', label: translate('experimental.health.streamStale') };
  return stream.connected
    ? { level: 'ok', label: translate('experimental.health.online') }
    : { level: 'warn', label: translate('experimental.health.reconnecting') };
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
  liquidation_risk?: LiquidationRiskSummary | null;
  rebalance_drift?: RebalanceDriftSummary | null;
}

const EXIT_STATE: Record<string, { level: Level; label: MessageKey }> = {
  open: { level: 'ok', label: 'experimental.exit.open' },
  stop: { level: 'bad', label: 'experimental.exit.stop' },
  take: { level: 'ok', label: 'experimental.exit.take' },
};

export function exitState(state: string): Health {
  const known = EXIT_STATE[state];
  return known
    ? { level: known.level, label: translate(known.label) }
    : { level: 'warn', label: translate('experimental.exit.other') };
}

export const exitModeLabel = (mode: string): string =>
  translate(mode === 'exchange' ? 'experimental.exit.modeExchange' : 'experimental.exit.modeMonitor');

/** Percent move from the entry to a level (positive = up). */
export function levelMovePct(entry: number | null | undefined, level: number | null | undefined): number | null {
  if (!entry || level === null || level === undefined || !Number.isFinite(entry) || !Number.isFinite(level)) return null;
  return (level / entry - 1) * 100;
}

export function routeHealth(r: RouteSummary | null | undefined): Health {
  if (!r || !r.runs) return { level: 'missing', label: translate('experimental.health.noRecord') };
  const share = r.failed_runs / r.runs;
  const label = translate('experimental.health.routeFailures', { failed: r.failed_runs, runs: r.runs });
  if (share === 0) return { level: 'ok', label };
  return { level: share <= 0.1 ? 'warn' : 'bad', label };
}

// Backend codes stay as-is; only codes with a catalog entry get a translated label.
const EVENT_STATUS = ['PENDING', 'OPEN', 'CLOSED', 'GONE', 'MISSED', 'SKIPPED'];
export const eventStatusLabel = (s: string): string =>
  EVENT_STATUS.includes(s) ? translate(`experimental.eventStatus.${s}` as MessageKey) : s;

const VERDICT = ['PROMOTABLE', 'OBSERVING', 'DEMOTE', 'STOPPED'];
export const verdictLabel = (v: string | undefined | null): string =>
  v ? (VERDICT.includes(v) ? translate(`experimental.verdict.${v}` as MessageKey) : v) : '--';
