import { createContext } from 'react';

import profile from '../../../config/research/cs_mapt_scope.json';
import type { GuidedWorkflowState } from './guidedWorkflow';

// A display preference only. The backend still owns all proposals, records and permissions.
export { profile };
export type ResearchView = 'core' | 'history';
export const defaultResearchView: ResearchView = profile.default_view === 'history' ? 'history' : 'core';
export const ResearchViewContext = createContext<ResearchView>(defaultResearchView);
export const candidateIds = profile.active_strategy_ids.filter(id => id !== profile.retained.strategy_id);

export const workbenchStrategyIds = ['CS-MAPT-CS', 'CS-MAPT-INTRA', 'CS-MAPT-EVT'] as const;
export type WorkbenchStrategyId = (typeof workbenchStrategyIds)[number];

export function normalizeWorkbenchStrategyId(id: string | undefined): WorkbenchStrategyId | null {
  if (!id) return null;
  const upper = id.trim().toUpperCase();
  return (workbenchStrategyIds as readonly string[]).includes(upper) ? (upper as WorkbenchStrategyId) : null;
}

export function isWorkbenchStrategyId(id: string | undefined): id is WorkbenchStrategyId {
  return normalizeWorkbenchStrategyId(id) !== null;
}

/** Existing object links and research handoffs keep their original destination. */
export function resolveResearchScope(
  item: string | undefined,
  guided: Pick<GuidedWorkflowState, 'target' | 'prefill'> | null,
  view: ResearchView = defaultResearchView,
): 'overview' | 'workbench' | 'retained' | 'history' {
  if (item === profile.retained.strategy_id) return 'retained';
  if (isWorkbenchStrategyId(item)) return 'workbench';
  if (item) return candidateIds.includes(item) ? 'overview' : 'history';
  if (view === 'history' || guided?.target === 'strategy_spec') return 'history';
  if (guided?.target === 'intraday_spec') {
    const id = guided.prefill?.strategy_id;
    return id && id !== profile.retained.strategy_id ? 'history' : 'retained';
  }
  return 'overview';
}

/** Filter only visible options. Keep a selected historical draft editable without modifying it. */
export function filterIntradayChoices<T extends { strategy_id: string }>(
  choices: readonly T[],
  view: ResearchView,
  selected?: string,
): readonly T[] {
  if (view === 'history') return choices;
  return choices.filter(({ strategy_id }) =>
    strategy_id === profile.retained.strategy_id || (strategy_id === selected && !candidateIds.includes(strategy_id)),
  );
}
