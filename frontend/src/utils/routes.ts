export type Workbench = 'workflow' | 'trading' | 'research' | 'models' | 'governance' | 'data-layers' | 'settings';

export interface AppRoute {
  tab: Workbench;
  sub: string | null;
  /** The object a sub-page shows (a factor entry, a strategy): the third path segment, kept as written. */
  item?: string;
}

export const DEFAULT_SUB: Record<Workbench, string | null> = {
  workflow: null,
  trading: 'cockpit',
  research: 'overview',
  governance: 'audit',
  models: 'experiments',
  'data-layers': null,
  settings: null,
};

// 2026-11-10 (owner: "对这两部分功能进行重新分析，必要时可以进行增加、删除、调位子模块"; CHG-2026-11-063):
// the scanner and the market radar are gone; the experimental trader's detail moved from trading to models (runs),
// trade attribution from research to models, and the hypothesis scorecard from governance to research.
export const SUBS: Record<Workbench, readonly string[]> = {
  workflow: [],
  trading: ['cockpit', 'council', 'execution'],
  // 2026-11-11 (owner: 量化研究与因子挖掘重构): both workbenches follow the research main line. Research holds
  // hypothesis, factor, evaluation and validation; models holds model, strategy, backtest, incubation and feedback.
  research: ['overview', 'factors', 'discovery', 'validation', 'evidence', 'literature'],
  // 2026-11-11 (owner: "评估…是否有存在的必要。若没有必要，可以自行删除"; CHG-2026-11-070): the controlled
  // simulation page is gone; its old addresses land on the execution channels page.
  governance: ['audit', 'alerts'],
  models: ['experiments', 'backtests', 'strategies', 'runs', 'attribution', 'channels'],
  'data-layers': [],
  settings: [],
};

const LEGACY: Record<string, AppRoute> = {
  overview: { tab: 'trading', sub: 'cockpit' },
  council: { tab: 'trading', sub: 'council' },
  execution: { tab: 'trading', sub: 'execution' },
  simulation: { tab: 'models', sub: 'channels' },
  audit: { tab: 'governance', sub: 'audit' },
  scorecard: { tab: 'research', sub: 'validation' },
  radar: { tab: 'research', sub: 'overview' },
};

/** Pages that moved to another workbench: the old `#/<tab>/<sub>` lands on the new place. */
const MOVED: Record<string, AppRoute> = {
  'trading/experimental': { tab: 'models', sub: 'runs' },
  'trading/scanner': { tab: 'trading', sub: 'cockpit' },
  'research/attribution': { tab: 'models', sub: 'attribution' },
  'research/radar': { tab: 'research', sub: 'overview' },
  'governance/scorecard': { tab: 'research', sub: 'validation' },
  // 2026-11-11: the research main line replaced the pipeline; screening became factor discovery; the
  // hypothesis registry and lifecycle merged into hypotheses and validation; model evaluation became experiments.
  'research/pipeline': { tab: 'research', sub: 'overview' },
  'research/screening': { tab: 'research', sub: 'discovery' },
  'research/scorecard': { tab: 'research', sub: 'validation' },
  'research/lifecycle': { tab: 'research', sub: 'validation' },
  'models/evaluation': { tab: 'models', sub: 'experiments' },
  // 2026-11-11: the controlled simulation page was removed; the channels page says how orders can be placed.
  'governance/simulation': { tab: 'models', sub: 'channels' },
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

export type TradingSub = 'cockpit' | 'council' | 'execution';
export type ResearchSub = 'overview' | 'factors' | 'discovery' | 'validation' | 'evidence' | 'literature';
export type ModelsSub = 'experiments' | 'backtests' | 'strategies' | 'runs' | 'attribution' | 'channels';
export type GovernanceSub = 'audit' | 'alerts';
