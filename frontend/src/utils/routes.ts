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

export const SUBS: Record<Workbench, readonly string[]> = {
  workflow: [],
  trading: ['cockpit', 'scanner', 'council', 'execution', 'experimental'],
  research: ['pipeline', 'screening', 'evidence', 'lifecycle', 'attribution', 'literature', 'radar'],
  governance: ['simulation', 'audit', 'scorecard', 'alerts'],
  models: ['strategies', 'evaluation', 'channels'],
  'data-layers': [],
  settings: [],
};

const LEGACY: Record<string, AppRoute> = {
  overview: { tab: 'trading', sub: 'cockpit' },
  council: { tab: 'trading', sub: 'council' },
  execution: { tab: 'trading', sub: 'execution' },
  simulation: { tab: 'governance', sub: 'simulation' },
  audit: { tab: 'governance', sub: 'audit' },
  scorecard: { tab: 'governance', sub: 'scorecard' },
  radar: { tab: 'research', sub: 'radar' },
};

const isWorkbench = (s: string): s is Workbench => Object.prototype.hasOwnProperty.call(SUBS, s);

export function parseRoute(hash: string): AppRoute {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const head = parts[0] ?? '';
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

export type TradingSub = 'cockpit' | 'scanner' | 'council' | 'execution' | 'experimental';
export type ResearchSub = 'pipeline' | 'screening' | 'evidence' | 'lifecycle' | 'attribution' | 'literature' | 'radar';
export type ModelsSub = 'strategies' | 'evaluation' | 'channels';
export type GovernanceSub = 'simulation' | 'audit' | 'scorecard' | 'alerts';
