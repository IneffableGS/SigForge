// Strategy desk (策略运行台, #/models/strategies): the strategies the experimental trader runs inside the signed
// envelope, read from GET /api/experimental/overview and /api/experimental/{env}/strategies. Pure helpers: they
// return codes and numbers, the component translates. Nothing is derived that the backend does not carry; a missing
// value stays null and renders "--".
import type { ExperimentalAccount, Level, StrategiesView, StrategyRow } from './experimental';

export type StrategyKind = 'weekly_book' | 'event';

/** The strategy row with the fields the signed scope declares (bridge_experimental._strategies). */
export interface StrategyDetail extends StrategyRow {
  kind?: StrategyKind;
  environments?: string[];
  evidence?: string | null;
  expectation?: {
    weekly_return?: number | null;
    weekly_std?: number | null;
    event_return?: number | null;
    event_std?: number | null;
    source?: string | null;
  } | null;
  gross_cap_usdt?: number | null;
  max_gross_usdt?: number | null;
  target_annual_vol?: number | null;
  risk_multiplier?: number | null;
  excluded_symbols?: string[];
  requires_demo_promotable?: string[];
  exits?: {
    environments?: string[] | null;
    legs?: string | null;
    stop_sigma?: number | null;
    take_sigma?: number | null;
    exchange_environments?: string[] | null;
  } | null;
  event?: {
    notional_usdt?: number | null;
    max_concurrent?: number | null;
    hold_days?: number | null;
    short_leverage?: number | null;
    hedge_symbol?: string | null;
    hedge_leverage?: number | null;
    active_from?: string | null;
  } | null;
  ladder: (StrategyRow['ladder'] & {
    tier?: number;
    weeks_to_go?: number;
    events_to_go?: number;
    runs_failed?: number;
    cum_pnl_usdt?: number;
    cost?: { fee_bps_per_side?: number; slippage_bps_per_side?: number; notional_usdt?: number; orders?: number } | null;
  }) | null;
}

/** The scope fields the desk reads (GET /api/experimental/overview `scope`). */
export interface ScopeView {
  exception_id?: string | null;
  expires_at?: string | null;
  equity_usdt?: number | null;
  gross_cap_usdt?: number | null;
  per_symbol_cap_usdt?: number | null;
  symbol_leverage?: number | null;
  margin_type?: string | null;
  excluded_symbols?: string[] | null;
  cumulative_stop_usdt?: number | null;
  mainnet_unattended?: boolean | null;
  unattended_requires_prior_attended_rebalance?: boolean | null;
  warning_loss_usdt?: number | null;
  max_run_notional_usdt?: number | null;
  max_run_orders?: number | null;
  max_price_deviation?: number | null;
  consecutive_failure_limit?: number | null;
  monitor_max_age_minutes?: number | null;
  plan_ttl_minutes?: number | null;
  path?: string | null;
}

/** The overview account with the stop markers and the monitor health (bridge_experimental.experimental_overview). */
export interface DeskAccount extends ExperimentalAccount {
  stop_unattended_file?: boolean;
  stop_s4_file?: boolean;
  monitor_health?: { consecutive_failures?: number; last_ok_at?: string | null; last_error?: string | null } | null;
}

export type StrategyState = 'account_stopped' | 'strategy_stopped' | 'scheduled' | 'in_force';

/**
 * Where a strategy stands. `in_force` means the signed scope declares it for today and no stop marker or stop line
 * has zeroed it; whether its runs actually happened is what the run timestamps on the page show.
 */
export function strategyState(s: StrategyDetail, account: DeskAccount | null): { state: StrategyState; level: Level } {
  if (account?.stop_file || account?.status?.stopped) return { state: 'account_stopped', level: 'bad' };
  if (s.virtual?.stopped || (s.kind === 'event' && account?.stop_s4_file)) return { state: 'strategy_stopped', level: 'bad' };
  if (!s.active) return { state: 'scheduled', level: 'missing' };
  return { state: 'in_force', level: 'ok' };
}

export type CriterionKey = 'weeks' | 'events' | 'operations' | 'cost' | 'returns';
const CRITERIA_ORDER: CriterionKey[] = ['weeks', 'events', 'operations', 'cost', 'returns'];

/** The ladder's promotion conditions as the report gives them, in a fixed order; absent ones are left out. */
export function ladderCriteria(ladder: StrategyDetail['ladder']): { key: CriterionKey; met: boolean }[] {
  const criteria = ladder?.criteria ?? {};
  return CRITERIA_ORDER.filter(k => typeof criteria[k] === 'boolean').map(k => ({ key: k, met: criteria[k] === true }));
}

export type LoopStepId = 'rebalance' | 'exits' | 'monitor' | 'event' | 'fills' | 'ladder';

export interface LoopStep {
  id: LoopStepId;
  /** The step does not run in this environment (the event strategy is declared for mainnet only). */
  applies: boolean;
  lastAt: string | null;
  /** The last run's result code as the trader wrote it (OK / FAILED / STOPPED / DISABLED, ok / failed). */
  result: string | null;
}

const declaresFor = (strategies: StrategyDetail[], env: string, pick: (s: StrategyDetail) => boolean) =>
  strategies.some(s => pick(s) && (s.environments ?? [env]).includes(env));

/** The automated loop of one environment with the last time each step was observed to run. */
export function automationLoop(
  env: string,
  account: DeskAccount | null,
  view: (StrategiesView & { ladder_generated_at?: string | null }) | null,
): LoopStep[] {
  const strategies = (view?.strategies ?? []) as StrategyDetail[];
  const run = account?.last_unattended_run ?? account?.status?.last_unattended_run ?? null;
  const routeLast = (view?.routes?.last ?? null) as { at?: string; result?: string } | null;
  const hasExits = declaresFor(strategies, env, s => !!s.exits && (s.exits.environments ?? []).includes(env));
  const hasEvent = declaresFor(strategies, env, s => s.kind === 'event');
  return [
    { id: 'rebalance', applies: true, lastAt: run?.at ?? null, result: run?.result ?? null },
    { id: 'exits', applies: hasExits, lastAt: view?.exits?.set_at ?? null, result: null },
    { id: 'monitor', applies: true, lastAt: routeLast?.at ?? account?.status?.at ?? null, result: routeLast?.result ?? null },
    {
      id: 'event',
      applies: hasEvent,
      lastAt: hasEvent ? view?.s4?.last_run?.at ?? null : null,
      result: hasEvent ? view?.s4?.last_run?.result ?? null : null,
    },
    { id: 'fills', applies: true, lastAt: account?.account_events?.updated_at ?? null, result: null },
    { id: 'ladder', applies: true, lastAt: view?.ladder_generated_at ?? null, result: null },
  ];
}

export type StopId =
  | 'stop_file' | 'kill_switch' | 'account_stop' | 'strategy_stop' | 'unattended_breaker' | 's4_stop' | 'scope_expiry';

export interface StopMechanism {
  id: StopId;
  /** true = engaged now, false = not engaged, null = the page has no reading for it. */
  engaged: boolean | null;
  /** The figure that goes with it (USDT to the stop, failure limit, ids, expiry day). */
  value: string | number | null;
}

/** Every way the running strategies stop, with its state now (the trader's markers and the scope's lines). */
export function stopMechanisms(
  account: DeskAccount | null,
  scope: ScopeView | null,
  strategies: StrategyDetail[],
  nowMs: number,
): StopMechanism[] {
  const status = account?.status ?? null;
  const toStop = status && Number.isFinite(status.pnl_usdt) && Number.isFinite(status.stop_at_usdt)
    ? Number((status.pnl_usdt - status.stop_at_usdt).toFixed(2))
    : null;
  const stoppedIds = strategies.filter(s => s.virtual?.stopped).map(s => s.id);
  const expiry = scope?.expires_at ? Date.parse(scope.expires_at) : NaN;
  const hasEvent = strategies.some(s => s.kind === 'event');
  const ks = status?.kill_switch ?? null;  // the backend Kill Switch as the trader last read it (CHG-2026-11-064)
  return [
    { id: 'stop_file', engaged: account ? account.stop_file : null, value: null },
    { id: 'kill_switch', engaged: ks ? ks.state !== 'normal' : null, value: ks ? ks.state : null },
    { id: 'account_stop', engaged: status ? status.stopped === true : null, value: toStop },
    { id: 'strategy_stop', engaged: strategies.length ? stoppedIds.length > 0 : null, value: stoppedIds.join(', ') || null },
    {
      id: 'unattended_breaker',
      engaged: account && typeof account.stop_unattended_file === 'boolean' ? account.stop_unattended_file : null,
      value: scope?.consecutive_failure_limit ?? null,
    },
    {
      id: 's4_stop',
      engaged: hasEvent && account && typeof account.stop_s4_file === 'boolean' ? account.stop_s4_file : null,
      value: null,
    },
    {
      id: 'scope_expiry',
      engaged: Number.isFinite(expiry) ? expiry <= nowMs : null,
      value: scope?.expires_at ? scope.expires_at.slice(0, 10) : null,
    },
  ];
}

/**
 * Capability comparison with the Binance trading bots (2026-11-10 review). Each row is a fact of this repository:
 * `have` = built and running, `partial` = part of it, `missing` = not built, `declined` = deliberately not offered.
 * `ref` names the code or record that decides it.
 */
export type CapabilityStatus = 'have' | 'partial' | 'missing' | 'declined';
export interface CapabilityRow {
  id: string;
  status: CapabilityStatus;
  ref: string;
}

export const BOT_CAPABILITIES: readonly CapabilityRow[] = [
  { id: 'periodicRebalance', status: 'have', ref: 'scripts/ops/experimental_trader.py unattended-rebalance' },
  { id: 'thresholdRebalance', status: 'have', ref: 'application/sleeves.py evaluate_rebalance_drift · drift-check' },
  { id: 'multiStrategy', status: 'have', ref: 'application/sleeves.py' },
  { id: 'eventStrategy', status: 'have', ref: 'application/event_sleeve.py' },
  { id: 'stopTake', status: 'have', ref: 'application/leg_exits.py (long / short / both)' },
  { id: 'lossStops', status: 'have', ref: 'experimental_trader.py monitor · sleeves.apply_stops' },
  { id: 'terminateFlatten', status: 'have', ref: 'experimental_trader.py flatten' },
  { id: 'orderStates', status: 'have', ref: 'experimental_live ledger.jsonl' },
  { id: 'fillStream', status: 'have', ref: 'application/account_event_stream.py' },
  { id: 'pnlSplit', status: 'partial', ref: 'sleeves.provisional_pnl (virtual)' },
  { id: 'twap', status: 'have', ref: 'experimental_live.plan_twap_slices (--twap-slices)' },
  { id: 'grid', status: 'partial', ref: 'research intraday generic_strategy (exploratory)' },
  { id: 'dca', status: 'declined', ref: '--' },
  { id: 'fundingArb', status: 'missing', ref: 'confirmatory_tests.json S3-FUNDCARRY-1W' },
  { id: 'liquidationRisk', status: 'have', ref: 'bridge_experimental._liquidation_risk' },
  { id: 'editWhileRunning', status: 'declined', ref: 'docs/governance/2026-11-05-experimental-live-unattended-scope.json' },
  { id: 'uiStartStop', status: 'declined', ref: 'CLAUDE.md' },
  { id: 'aiParams', status: 'declined', ref: 'FREEZE-2026-11-05' },
];
