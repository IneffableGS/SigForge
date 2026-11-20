// Shared cross-page state for the semi-automated research workflow across all research stages:
// Hypotheses <-> Factor Discovery & Proposals <-> Factor Library <-> Model Experiments <-> Intraday/Weekly Backtests -> Governance/Incubation.

export type GuidedTarget =
  | 'intraday_spec'
  | 'strategy_spec'
  | 'factor_proposal'
  | 'model_experiment'
  | 'hypothesis_revision'
  | 'none';

export interface GuidedSourceRecord {
  id: string;
  stage: 'hypothesis' | 'intraday' | 'strategy' | 'model' | 'sequence' | 'factor' | 'mining' | 'council';
  verdict?: string;
}

export interface GuidedWorkflowState {
  ideaText: string;
  hypothesisId: string | null;
  statement: string;
  direction: string;
  target: GuidedTarget;
  rationale: string;
  missingItems: string[];
  suggestions: string[];
  prefill: Record<string, unknown>;
  mode: 'llm' | 'rule_fallback';
  model: string | null;
  updatedAt: string;
  sourceRecord?: GuidedSourceRecord;
  supersedesHypothesisId?: string | null;
}

const STORAGE_KEY = 'sigforge.guided_workflow.v1';
const AUTHOR_KEY = 'sigforge.last_author.v1';
const EVENT_NAME = 'sigforge:guided-workflow';

let memoryGuided: GuidedWorkflowState | null = null;
let memoryAuthor = '';

function safeSessionStorage(): Storage | null {
  try {
    return typeof window !== 'undefined' && window.sessionStorage ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

function safeLocalStorage(): Storage | null {
  try {
    return typeof window !== 'undefined' && window.localStorage ? window.localStorage : null;
  } catch {
    return null;
  }
}

export function loadGuidedWorkflow(): GuidedWorkflowState | null {
  const store = safeSessionStorage();
  if (!store) return memoryGuided;
  try {
    const raw = store.getItem(STORAGE_KEY);
    if (!raw) return memoryGuided;
    const parsed = JSON.parse(raw) as Partial<GuidedWorkflowState>;
    if (!parsed || typeof parsed !== 'object' || typeof parsed.target !== 'string') return memoryGuided;
    return parsed as GuidedWorkflowState;
  } catch {
    return memoryGuided;
  }
}

export function saveGuidedWorkflow(next: GuidedWorkflowState): void {
  memoryGuided = next;
  const store = safeSessionStorage();
  if (store) {
    try {
      store.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore quota / privacy mode write errors; in-memory state still updates.
    }
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(EVENT_NAME, { detail: next }));
  }
}

export function clearGuidedWorkflow(): void {
  memoryGuided = null;
  const store = safeSessionStorage();
  if (store) {
    try {
      store.removeItem(STORAGE_KEY);
    } catch {
      // ignore
    }
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(EVENT_NAME, { detail: null }));
  }
}

export function subscribeGuidedWorkflow(cb: (state: GuidedWorkflowState | null) => void): () => void {
  if (typeof window === 'undefined') return () => {};
  const handler = () => cb(loadGuidedWorkflow());
  window.addEventListener(EVENT_NAME, handler);
  return () => window.removeEventListener(EVENT_NAME, handler);
}

/** Persist a guided transition and optionally jump to the destination route. */
export function jumpGuidedWorkflow(next: GuidedWorkflowState, targetHash?: string): void {
  saveGuidedWorkflow(next);
  if (targetHash && typeof window !== 'undefined') {
    window.location.hash = targetHash;
  }
}

export function getRememberedAuthor(): string {
  const store = safeLocalStorage();
  if (!store) return memoryAuthor;
  try {
    return store.getItem(AUTHOR_KEY) ?? memoryAuthor;
  } catch {
    return memoryAuthor;
  }
}

export function setRememberedAuthor(name: string): void {
  const clean = name.trim();
  if (!clean) return;
  memoryAuthor = clean;
  const store = safeLocalStorage();
  if (!store) return;
  try {
    store.setItem(AUTHOR_KEY, clean);
  } catch {
    // ignore
  }
}
