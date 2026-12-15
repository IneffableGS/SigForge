import { isRuleKind, type RuleKind, type SpecDraft } from './strategySpecs';

export interface InterviewDraft {
  name: string;
  universe: string;
  symbols: string[];
  rule: string;
  direction: string;
  quantile: number;
  per_leg: number;
  lookbacks_days: number[];
  signal_source: string;
  factor: string;
  experiment: string;
  start: string;
  end: string;
}

export interface InterviewReply {
  status: 'ask' | 'ready';
  mode: 'llm' | 'rule_fallback';
  llm_configured?: boolean;
  llm_error?: string | null;
  question: string | null;
  missing: string[];
  summary: string | null;
  assumptions: string[];
  draft: InterviewDraft;
}

export function interviewDraftToSpec(draft: InterviewDraft): SpecDraft {
  const rule: RuleKind = isRuleKind(draft.rule) ? draft.rule : 'trend_sign';
  return {
    name: draft.name,
    universe: draft.universe === 'index20' ? 'index20' : 'u100',
    symbols: Array.isArray(draft.symbols) ? draft.symbols : [],
    rule,
    direction: draft.direction === 'short' ? 'short' : 'long',
    quantile: typeof draft.quantile === 'number' ? draft.quantile : 0.2,
    perLeg: typeof draft.per_leg === 'number' ? draft.per_leg : 10,
    lookbacks: Array.isArray(draft.lookbacks_days) ? draft.lookbacks_days : [],
    signalSource: draft.signal_source === 'model_experiment' ? 'model_experiment' : 'panel_factor',
    factor: draft.factor ?? '',
    experiment: draft.experiment ?? '',
    start: draft.start,
    end: draft.end,
    hypothesisId: '',
    submittedBy: 'owner',
  };
}
