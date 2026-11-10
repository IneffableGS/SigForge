// POST /api/lifecycle/drafts: the REST twin of `sf alpha draft`. A draft is a proposal awaiting a
// human `sf alpha approve`; it is not a hypothesis and never reaches the Lifecycle Ledger from here.

export const DRAFT_DIRECTIONS = ['long', 'short', 'neutral', 'both'] as const;
export const DRAFT_REGIMES = ['all', 'trending', 'ranging', 'high_volatility'] as const;

export interface DraftForm {
  name: string;
  author: string;
  source: string;
  direction: string;
  regime: string;
  icLo: string;
  icHi: string;
  invalidation: string;
  symbol: string;
  rationale: string;
  description: string;
  extendsPrior: string;
}

export const EMPTY_DRAFT: DraftForm = {
  name: '',
  author: '',
  source: '',
  direction: 'long',
  regime: 'all',
  icLo: '',
  icHi: '',
  invalidation: '',
  symbol: 'BTC/USDT',
  rationale: '',
  description: '',
  extendsPrior: '',
};

const parsed = (raw: string): number | null => {
  if (raw.trim() === '') return null;
  const v = Number(raw);
  return Number.isFinite(v) ? v : null;
};

/** The request body; an IC bound left blank or not a number sends no range (the contract then fails it). */
export function draftBody(f: DraftForm, dryRun: boolean): Record<string, unknown> {
  const lo = parsed(f.icLo);
  const hi = parsed(f.icHi);
  return {
    name: f.name.trim(),
    author_of_record: f.author.trim(),
    source: f.source.trim(),
    expected_direction: f.direction,
    effective_regime: f.regime,
    falsifiable_ic_range: lo !== null && hi !== null ? [lo, hi] : null,
    invalidation_condition: f.invalidation.trim(),
    symbol: f.symbol.trim(),
    rationale: f.rationale.trim(),
    description: f.description.trim(),
    extends_prior: f.extendsPrior.trim() || null,
    dry_run: dryRun,
  };
}

export interface DraftMemory {
  collides: boolean;
  killedIds: string[];
  allowed: boolean;
  reason: string | null;
  message: string;
}

export interface DraftResult {
  saved: boolean;
  dryRun: boolean;
  draftId: string | null;
  contractOk: boolean;
  contractFailed: string[];
  memory: DraftMemory;
  /** The memory view the check ran against (number of registered hypotheses). */
  memoryHypotheses: number | null;
  blockedBy: string[];
  nextSteps: string[];
  savedTo: string | null;
}

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);

export function parseDraftResult(body: any): DraftResult | null {
  if (!body || typeof body.saved !== 'boolean' || !body.contract || !body.memory) return null;
  return {
    saved: body.saved,
    dryRun: body.dry_run === true,
    draftId: typeof body.draft_id === 'string' ? body.draft_id : null,
    contractOk: body.contract.ok === true,
    contractFailed: strings(body.contract.failed),
    memory: {
      collides: body.memory.collides === true,
      killedIds: strings(body.memory.killed_hypothesis_ids),
      allowed: body.memory.allowed !== false,
      reason: typeof body.memory.reason_primary === 'string' ? body.memory.reason_primary : null,
      message: typeof body.memory.message === 'string' ? body.memory.message : '',
    },
    memoryHypotheses: typeof body.memory_hypotheses === 'number' ? body.memory_hypotheses : null,
    blockedBy: strings(body.blocked_by),
    nextSteps: strings(body.next_steps),
    savedTo: typeof body.saved_to === 'string' ? body.saved_to : null,
  };
}

/** A non-2xx body's reason: FastAPI `detail` (string or validation list), else the status. */
export function errorDetail(status: number, body: any): string {
  const d = body?.detail;
  if (typeof d === 'string') return `HTTP ${status}: ${d}`;
  if (Array.isArray(d) && d.length) {
    const first = d[0];
    const where = Array.isArray(first?.loc) ? first.loc.filter((x: unknown) => x !== 'body').join('.') : '';
    return `HTTP ${status}: ${where ? `${where}: ` : ''}${first?.msg ?? ''}`;
  }
  return `HTTP ${status}`;
}
