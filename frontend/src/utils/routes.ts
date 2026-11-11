export type Workbench = 'workflow' | 'trading' | 'research' | 'models' | 'governance' | 'data-layers' | 'settings';

export interface AppRoute {
  tab: Workbench;
  sub: string | null;
}

export const DEFAULT_SUB: Record<Workbench, string | null> = {
  workflow: null,
  trading: 'cockpit',
  research: 'pipeline',
  governance: 'simulation',
  models: 'strategies',
  'data-layers': null,
  settings: null,
};

// 2026-11-10 (owner: "对这两部分功能进行重新分析，必要时可以进行增加、删除、调位子模块"; CHG-2026-11-063):
// the scanner and the market radar are gone; the experimental trader's detail moved from trading to models (runs),
// trade attribution from research to models, and the hypothesis scorecard from governance to research.
export const SUBS: Record<Workbench, readonly string[]> = {
  workflow: [],
  trading: ['cockpit', 'council', 'execution'],
  research: ['pipeline', 'screening', 'scorecard', 'evidence', 'lifecycle', 'literature'],
  governance: ['simulation', 'audit', 'alerts'],
  models: ['strategies', 'runs', 'attribution', 'evaluation', 'channels'],
  'data-layers': [],
  settings: [],
};

const LEGACY: Record<string, AppRoute> = {
  overview: { tab: 'trading', sub: 'cockpit' },
  council: { tab: 'trading', sub: 'council' },
  execution: { tab: 'trading', sub: 'execution' },
  simulation: { tab: 'governance', sub: 'simulation' },
  audit: { tab: 'governance', sub: 'audit' },
  scorecard: { tab: 'research', sub: 'scorecard' },
  radar: { tab: 'research', sub: 'pipeline' },
};

/** Pages that moved to another workbench: the old `#/<tab>/<sub>` lands on the new place. */
const MOVED: Record<string, AppRoute> = {
  'trading/experimental': { tab: 'models', sub: 'runs' },
  'trading/scanner': { tab: 'trading', sub: 'cockpit' },
  'research/attribution': { tab: 'models', sub: 'attribution' },
  'research/radar': { tab: 'research', sub: 'pipeline' },
  'governance/scorecard': { tab: 'research', sub: 'scorecard' },
};

const isWorkbench = (s: string): s is Workbench => Object.prototype.hasOwnProperty.call(SUBS, s);

export function parseRoute(hash: string): AppRoute {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const head = parts[0] ?? '';
  const moved = MOVED[`${head}/${parts[1] ?? ''}`];
  if (moved) return { ...moved };
  if (isWorkbench(head)) {
    const subs = SUBS[head];
    const sub = parts[1] ?? '';
    return { tab: head, sub: subs.includes(sub) ? sub : DEFAULT_SUB[head] };
  }
  if (Object.prototype.hasOwnProperty.call(LEGACY, head)) {
    return { ...LEGACY[head] };
  }
  return { tab: 'trading', sub: DEFAULT_SUB.trading };
}

export function formatRoute(r: AppRoute): string {
  return r.sub ? `#/${r.tab}/${r.sub}` : `#/${r.tab}`;
}

/** Coerce any route (legacy ids, unknown tab/sub) into a valid one. */
export function normalizeRoute(r: AppRoute): AppRoute {
  return parseRoute(formatRoute(r));
}

export type TradingSub = 'cockpit' | 'council' | 'execution';
export type ResearchSub = 'pipeline' | 'screening' | 'scorecard' | 'evidence' | 'lifecycle' | 'literature';
export type ModelsSub = 'strategies' | 'runs' | 'attribution' | 'evaluation' | 'channels';
export type GovernanceSub = 'simulation' | 'audit' | 'alerts';
