export type Workbench = 'workflow' | 'trading' | 'research' | 'models' | 'governance' | 'settings';

export interface AppRoute {
  tab: Workbench;
  sub: string | null;
  /** The object a sub-page shows (a factor entry, a strategy): the third path segment, kept as written. */
  item?: string;
}

export const DEFAULT_SUB: Record<Workbench, string | null> = {
  workflow: null,
  trading: 'cockpit',
  research: 'validation',
  governance: 'audit',
  models: 'backtests',
  settings: null,
};

// 2026-11-29: merged Contracts chart and OMS execution desk into unified cockpit view.
export const SUBS: Record<Workbench, readonly string[]> = {
  workflow: [],
  trading: ['cockpit', 'observe', 'council'],
  research: ['validation', 'discovery', 'experiments', 'factors', 'pit'],
  governance: ['audit', 'alerts', 'evidence', 'changelog'],
  models: ['backtests', 'strategies', 'risk'],
  settings: [],
};

const LEGACY: Record<string, AppRoute> = {
  overview: { tab: 'trading', sub: 'cockpit' },
  council: { tab: 'trading', sub: 'council' },
  execution: { tab: 'trading', sub: 'cockpit' },
  simulation: { tab: 'trading', sub: 'cockpit' },
  audit: { tab: 'governance', sub: 'audit' },
  scorecard: { tab: 'research', sub: 'validation' },
  radar: { tab: 'workflow', sub: null },
  'data-layers': { tab: 'workflow', sub: null },
  changelog: { tab: 'governance', sub: 'changelog' },
};

/** Pages that moved to another workbench: the old `#/<tab>/<sub>` lands on the new place. */
const MOVED: Record<string, AppRoute> = {
  'research/overview': { tab: 'workflow', sub: null },
  'research/literature': { tab: 'research', sub: 'factors' },
  'models/sequence': { tab: 'models', sub: 'backtests' },
  'models/runs': { tab: 'models', sub: 'strategies' },
  'models/attribution': { tab: 'models', sub: 'strategies' },
  'models/channels': { tab: 'trading', sub: 'cockpit' },
  'trading/channels': { tab: 'trading', sub: 'cockpit' },
  'trading/execution': { tab: 'trading', sub: 'cockpit' },
  'trading/experimental': { tab: 'models', sub: 'strategies' },
  'trading/scanner': { tab: 'trading', sub: 'cockpit' },
  'research/attribution': { tab: 'models', sub: 'strategies' },
  'research/radar': { tab: 'workflow', sub: null },
  'governance/scorecard': { tab: 'research', sub: 'validation' },
  'research/pipeline': { tab: 'workflow', sub: null },
  'research/screening': { tab: 'research', sub: 'discovery' },
  'research/scorecard': { tab: 'research', sub: 'validation' },
  'research/lifecycle': { tab: 'research', sub: 'validation' },
  'models/experiments': { tab: 'research', sub: 'experiments' },
  'models/evaluation': { tab: 'research', sub: 'experiments' },
  'research/evidence': { tab: 'governance', sub: 'evidence' },
  'governance/usage': { tab: 'governance', sub: 'evidence' },
  'governance/simulation': { tab: 'trading', sub: 'cockpit' },
};

/** Sub-pages that show one object named by the third path segment. */
const ITEM_SUBS: Record<string, true> = { 'research/factors': true, 'models/backtests': true };
const ITEM_RE = /^[A-Za-z0-9][A-Za-z0-9._+-]*$/;

function itemOf(segment: string | undefined): string | null {
  if (!segment) return null;
  try {
    const item = decodeURIComponent(segment);
    return ITEM_RE.test(item) ? item : null;
  } catch {
    return null;
  }
}

const isWorkbench = (s: string): s is Workbench => Object.prototype.hasOwnProperty.call(SUBS, s);

export function parseRoute(hash: string): AppRoute {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const head = parts[0] ?? '';
  const moved = MOVED[`${head}/${parts[1] ?? ''}`];
  if (moved) return { ...moved };
  if (isWorkbench(head)) {
    const subs = SUBS[head];
    const sub = parts[1] ?? '';
    if (!subs.includes(sub)) return { tab: head, sub: DEFAULT_SUB[head] };
    const item = ITEM_SUBS[`${head}/${sub}`] ? itemOf(parts[2]) : null;
    return item ? { tab: head, sub, item } : { tab: head, sub };
  }
  if (Object.prototype.hasOwnProperty.call(LEGACY, head)) {
    return { ...LEGACY[head] };
  }
  return { tab: 'trading', sub: DEFAULT_SUB.trading };
}

export function formatRoute(r: AppRoute): string {
  if (!r.sub) return `#/${r.tab}`;
  return r.item ? `#/${r.tab}/${r.sub}/${encodeURIComponent(r.item)}` : `#/${r.tab}/${r.sub}`;
}

/** Coerce any route (legacy ids, unknown tab/sub) into a valid one. */
export function normalizeRoute(r: AppRoute): AppRoute {
  return parseRoute(formatRoute(r));
}

export type TradingSub = 'cockpit' | 'observe' | 'council';
export type ResearchSub = 'validation' | 'discovery' | 'experiments' | 'factors' | 'pit';
export type ModelsSub = 'backtests' | 'strategies' | 'risk';
export type GovernanceSub = 'audit' | 'alerts' | 'evidence' | 'changelog';
