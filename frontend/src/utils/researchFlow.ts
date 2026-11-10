// Research pipeline (研究流水线, #/research/pipeline): one read of the whole chain from discovery to the running
// strategies, built from the endpoints each stage already has. Pure helpers over the raw bodies: a body that did
// not arrive is null and every figure from it stays null ("--"); nothing is counted that the backend does not list.

export type Body = Record<string, any> | null;

const arr = (v: unknown): any[] | null => (Array.isArray(v) ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const countBy = (items: any[], key: (x: any) => string | null): Record<string, number> =>
  items.reduce<Record<string, number>>((acc, x) => {
    const k = key(x) ?? '--';
    acc[k] = (acc[k] ?? 0) + 1;
    return acc;
  }, {});

export interface FlowInputs {
  screening: Body;
  preRegistered: Body;
  tests: Body;
  certification: Body;
  drafts: Body;
  knowledge: Body;
  literature: Body;
  decay: Body;
  drift: Body;
  models: Body;
  evaluations: Body;
  governance: Body;
  /** GET /api/experimental/{env}/strategies per environment (null = not readable, e.g. no API key). */
  strategies: { env: 'demo' | 'mainnet'; body: Body }[];
}

export interface ForwardUnit {
  id: string;
  state: string | null;
  progress: number | null;
  required: number | null;
}

export interface FlowSummary {
  discovery: {
    weeklyRanAt: string | null;
    weeklyOutcome: string | null;
    weeklyScreened: number | null;
    weeklyPassed: number | null;
    trials: number | null;
    researchPool: number | null;
    tradingPool: number | null;
    papers: number | null;
    claimsVerified: number | null;
  };
  candidates: { pending: number | null; draftsPending: number | null };
  registered: { ledger: Record<string, number> | null; ledgerTotal: number | null; units: ForwardUnit[] | null };
  confirmatory: { counted: number | null; notCounted: number | null; withHoldout: number | null };
  certification: { certified: number | null; decisions: number | null };
  incubation: { inForce: number | null; declared: number | null };
  feedback: { killed: number | null; exhaustedSources: number | null; decayTracked: number | null };
}

/** The strategies the signed scope declares, across environments (one entry per strategy id). */
function scopeStrategies(inputs: FlowInputs): Map<string, { rule: string; kind: string | null; evidence: string | null; envs: EnvLadder[] }> {
  const out = new Map<string, { rule: string; kind: string | null; evidence: string | null; envs: EnvLadder[] }>();
  for (const { env, body } of inputs.strategies) {
    for (const s of arr(body?.strategies) ?? []) {
      if (typeof s?.id !== 'string') continue;
      const entry = out.get(s.id) ?? { rule: String(s.rule ?? '--'), kind: str(s.kind), evidence: str(s.evidence), envs: [] };
      entry.envs.push({
        env,
        tier: num(s.tier),
        active: s.active === true,
        activeFrom: str(s.active_from),
        verdict: str(s.ladder?.verdict),
        stopped: s.virtual?.stopped === true,
      });
      out.set(s.id, entry);
    }
  }
  return out;
}

export function summarizeFlow(inputs: FlowInputs): FlowSummary {
  const sc = inputs.screening;
  const weekly = sc?.weekly_discovery ?? null;
  const candidates = arr(sc?.candidates);
  const drafts = arr(inputs.drafts?.recommendations);
  const hypotheses = arr(inputs.preRegistered?.hypotheses);
  const units = arr(sc?.units);
  const tests = arr(inputs.tests?.tests);
  const decisions = arr(inputs.certification?.decisions);
  const killed = arr(inputs.knowledge?.knowledge);
  const exhausted = arr(inputs.knowledge?.sources_exhausted);
  const decay = arr(inputs.decay?.decay_trackers);
  const strategies = scopeStrategies(inputs);
  const anyStrategies = inputs.strategies.some(s => arr(s.body?.strategies) !== null);
  return {
    discovery: {
      weeklyRanAt: str(weekly?.ran_at),
      weeklyOutcome: str(weekly?.outcome),
      weeklyScreened: num(weekly?.screened),
      weeklyPassed: arr(weekly?.passed)?.length ?? null,
      trials: num(weekly?.ledger?.tests_conducted) ?? num(weekly?.number_of_trials),
      researchPool: sc?.research_universe?.status === 'OK' ? arr(sc.research_universe.members)?.length ?? null : null,
      tradingPool: sc?.index?.status === 'OK' ? arr(sc.index.members)?.length ?? null : null,
      papers: num(inputs.literature?.summary?.papers),
      claimsVerified: num(inputs.literature?.summary?.claims_verified),
    },
    candidates: {
      pending: candidates ? candidates.filter(c => c?.status === 'PENDING_PREREGISTRATION').length : null,
      draftsPending: drafts ? drafts.filter(d => d?.approval_status === 'PENDING_HUMAN_APPROVAL').length : null,
    },
    registered: {
      ledger: hypotheses ? countBy(hypotheses, h => str(h?.status)) : null,
      ledgerTotal: hypotheses ? hypotheses.length : null,
      units: units
        ? units
            .filter(u => typeof u?.unit_id === 'string')
            .map(u => ({ id: u.unit_id, state: str(u.state), progress: num(u.progress), required: num(u.required) }))
        : null,
    },
    confirmatory: {
      counted: tests ? tests.length : null,
      notCounted: num(inputs.tests?.not_counted) ?? arr(inputs.tests?.not_counted)?.length ?? null,
      withHoldout: tests ? tests.filter(t => t?.holdout && typeof t.holdout === 'object').length : null,
    },
    certification: {
      certified: num(sc?.certified_candidates) ?? (inputs.certification ? (inputs.certification.certified_candidate ? 1 : 0) : null),
      decisions: decisions ? decisions.length : null,
    },
    incubation: {
      inForce: anyStrategies ? [...strategies.values()].filter(s => s.envs.some(e => e.active && !e.stopped)).length : null,
      declared: anyStrategies ? strategies.size : null,
    },
    feedback: {
      killed: killed ? killed.length : null,
      exhaustedSources: exhausted ? exhausted.filter(s => s?.exhausted === true).length : null,
      decayTracked: decay ? decay.length : null,
    },
  };
}

export interface EnvLadder {
  env: 'demo' | 'mainnet';
  tier: number | null;
  active: boolean;
  activeFrom: string | null;
  verdict: string | null;
  stopped: boolean;
}

export interface LineageRow {
  id: string;
  rule: string;
  kind: string | null;
  evidence: string | null;
  /** The forward research unit with the strategy's rule id (GET /api/research/screening `units`). */
  unit: ForwardUnit | null;
  /** The confirmatory test registered under the rule id (docs/registries/confirmatory_tests.json). */
  test: { verdict: string | null; evaluated: string | null } | null;
  envs: EnvLadder[];
}

/** Each strategy the signed scope declares, joined to its research record by the rule id (exact match only). */
export function strategyLineage(inputs: FlowInputs): LineageRow[] {
  const units = new Map<string, ForwardUnit>();
  for (const u of arr(inputs.screening?.units) ?? []) {
    if (typeof u?.unit_id === 'string') {
      units.set(u.unit_id, { id: u.unit_id, state: str(u.state), progress: num(u.progress), required: num(u.required) });
    }
  }
  const tests = new Map<string, { verdict: string | null; evaluated: string | null }>();
  for (const t of arr(inputs.tests?.tests) ?? []) {
    if (typeof t?.unit_id === 'string') tests.set(t.unit_id, { verdict: str(t.verdict), evaluated: str(t.evaluated) });
  }
  return [...scopeStrategies(inputs).entries()]
    .map(([id, s]) => ({
      id,
      rule: s.rule,
      kind: s.kind,
      evidence: s.evidence,
      unit: units.get(s.rule) ?? null,
      test: tests.get(s.rule) ?? null,
      envs: s.envs.sort((a, b) => (a.env === 'mainnet' ? -1 : 1) - (b.env === 'mainnet' ? -1 : 1)),
    }))
    .sort((a, b) => a.id.localeCompare(b.id));
}

export type GapId =
  | 'walkForward'
  | 'claimGate'
  | 'driftMonitor'
  | 'decayPairs'
  | 'certLayerD'
  | 'directionModels'
  | 'harSizing'
  | 'productionChain';

export interface Gap {
  id: GapId;
  /** What the backend reports for it now; null when the page could not read it (the static fact still holds). */
  live: string | null;
}

/**
 * Links of the chain that exist on paper but are not wired, each with what the backend reports now. These are code
 * facts of 2026-11-10 (the 501 routes, the absent drift monitor, the not-built certification layer D); the live
 * reading is shown next to each so the page never claims more than the backend.
 */
export function chainGaps(inputs: FlowInputs): Gap[] {
  const drift = inputs.drift?.drift_monitor;
  const decay = arr(inputs.decay?.decay_trackers);
  const qualified = arr(inputs.models?.ensemble?.direction_qualified);
  const registered = arr(inputs.models?.registered);
  const volKind = str(inputs.evaluations?.volatility?.kind);
  const auths = num(inputs.governance?.active_authorizations_count);
  return [
    { id: 'walkForward', live: null },
    { id: 'claimGate', live: null },
    { id: 'driftMonitor', live: drift && drift.available === false ? str(drift.reason) : null },
    { id: 'decayPairs', live: decay ? String(decay.length) : null },
    { id: 'certLayerD', live: null },
    { id: 'directionModels', live: qualified && registered ? `${qualified.length} / ${registered.length}` : null },
    { id: 'harSizing', live: volKind },
    { id: 'productionChain', live: auths === null ? null : String(auths) },
  ];
}
