import { describe, expect, it } from 'vitest';

import { chainGaps, strategyLineage, summarizeFlow, type FlowInputs } from '../researchFlow';

const empty: FlowInputs = {
  screening: null,
  preRegistered: null,
  tests: null,
  certification: null,
  drafts: null,
  knowledge: null,
  literature: null,
  decay: null,
  drift: null,
  models: null,
  evaluations: null,
  governance: null,
  strategies: [],
};

// Shapes copied from the 2026-11-10 responses of the running backend (trimmed).
const inputs: FlowInputs = {
  screening: {
    index: { status: 'OK', members: Array(20).fill('X'), core: [], watch: [] },
    research_universe: { status: 'OK', members: Array(100).fill('X') },
    units: [
      { unit_id: 'H-LOWVOL-1W', state: 'WAITING', progress: 1, required: 52 },
      { unit_id: 'H-XREV-4H', state: 'WITHDRAWN', progress: null, required: null },
    ],
    certified_candidates: 0,
    candidates: [{ candidate_id: 'C1', status: 'PENDING_PREREGISTRATION' }, { candidate_id: 'C0', status: 'DECLINED' }],
    weekly_discovery: {
      ran_at: '2026-11-08T02:00:02+00:00',
      outcome: 'SCREENED',
      screened: 10,
      passed: [],
      number_of_trials: 69,
      ledger: { tests_conducted: 69 },
    },
  },
  preRegistered: { hypotheses: [{ status: 'backlog' }, { status: 'backlog' }, { status: 'killed' }] },
  tests: {
    tests: [
      { unit_id: 'HO-FUNDING-7D', verdict: 'FAIL (holdout stage)', holdout: { n_periods: 60 } },
      { unit_id: 'S4-NEWPERP-FADE', verdict: 'ENTER_TIER0 (119 events)', evaluated: '2026-11-06' },
    ],
    not_counted: 7,
  },
  certification: { certification: null, certified_candidate: null, decisions: [] },
  drafts: { recommendations: [{ approval_status: 'PENDING_HUMAN_APPROVAL' }, { approval_status: 'APPROVED' }] },
  knowledge: { knowledge: [{}, {}], sources_exhausted: [{ exhausted: true }, { exhausted: false }] },
  literature: { summary: { papers: 32, claims_verified: 0 } },
  decay: { decay_trackers: [] },
  drift: { drift_metrics: [], drift_monitor: { available: false, reason: 'no KS/PSI feature-drift monitor exists' } },
  models: { registered: ['heuristic', 'structural', 'x'], ensemble: { direction_qualified: [] } },
  evaluations: { volatility: { kind: 'research evaluation (OI-11 step 1), not wired into sizing' } },
  governance: { active_authorizations_count: 0 },
  strategies: [
    {
      env: 'demo',
      body: {
        strategies: [
          { id: 'S1', rule: 'H-LOWVOL-1W', kind: 'weekly_book', tier: 1, active: true, ladder: { verdict: 'OBSERVING' }, virtual: { stopped: false } },
          { id: 'S2', rule: 'S2-TSMOM-VT-1W', kind: 'weekly_book', tier: 0, active: true, evidence: 'config/research/incubation/s2.json', ladder: null },
        ],
      },
    },
    {
      env: 'mainnet',
      body: {
        strategies: [
          { id: 'S1', rule: 'H-LOWVOL-1W', kind: 'weekly_book', tier: 1, active: true, ladder: { verdict: 'OBSERVING' } },
          { id: 'S2', rule: 'S2-TSMOM-VT-1W', kind: 'weekly_book', tier: 1, active: false, active_from: '2026-11-16' },
          { id: 'S4', rule: 'S4-NEWPERP-FADE', kind: 'event', tier: 1, active: true, ladder: { verdict: 'OBSERVING' } },
        ],
      },
    },
  ],
};

describe('summarizeFlow', () => {
  it('counts each stage from the listed records only', () => {
    const f = summarizeFlow(inputs);
    expect(f.discovery).toEqual({
      weeklyRanAt: '2026-11-08T02:00:02+00:00',
      weeklyOutcome: 'SCREENED',
      weeklyScreened: 10,
      weeklyPassed: 0,
      trials: 69,
      researchPool: 100,
      tradingPool: 20,
      papers: 32,
      claimsVerified: 0,
    });
    expect(f.candidates).toEqual({ pending: 1, draftsPending: 1 });
    expect(f.registered.ledger).toEqual({ backlog: 2, killed: 1 });
    expect(f.registered.ledgerTotal).toBe(3);
    expect(f.registered.units?.[0]).toEqual({ id: 'H-LOWVOL-1W', state: 'WAITING', progress: 1, required: 52 });
    expect(f.confirmatory).toEqual({ counted: 2, notCounted: 7, withHoldout: 1 });
    expect(f.certification).toEqual({ certified: 0, decisions: 0 });
    expect(f.incubation).toEqual({ inForce: 3, declared: 3 });
    expect(f.feedback).toEqual({ killed: 2, exhaustedSources: 1, decayTracked: 0 });
  });

  it('keeps every figure missing when nothing arrived', () => {
    const f = summarizeFlow(empty);
    expect(Object.values(f.discovery).every(v => v === null)).toBe(true);
    expect(f.candidates).toEqual({ pending: null, draftsPending: null });
    expect(f.registered).toEqual({ ledger: null, ledgerTotal: null, units: null });
    expect(f.confirmatory).toEqual({ counted: null, notCounted: null, withHoldout: null });
    expect(f.certification).toEqual({ certified: null, decisions: null });
    expect(f.incubation).toEqual({ inForce: null, declared: null });
  });

  it('does not count a strategy that only starts later or was stopped as in force', () => {
    const f = summarizeFlow({
      ...inputs,
      strategies: [
        { env: 'mainnet', body: { strategies: [{ id: 'S2', rule: 'R', active: false }, { id: 'S1', rule: 'Q', active: true, virtual: { stopped: true } }] } },
      ],
    });
    expect(f.incubation).toEqual({ inForce: 0, declared: 2 });
  });
});

describe('strategyLineage', () => {
  it('joins each strategy to its research record by the exact rule id', () => {
    const rows = Object.fromEntries(strategyLineage(inputs).map(r => [r.id, r]));
    expect(rows.S1.unit).toEqual({ id: 'H-LOWVOL-1W', state: 'WAITING', progress: 1, required: 52 });
    expect(rows.S1.test).toBeNull();
    expect(rows.S4.test).toEqual({ verdict: 'ENTER_TIER0 (119 events)', evaluated: '2026-11-06' });
    expect(rows.S4.unit).toBeNull();
    expect(rows.S2.evidence).toBe('config/research/incubation/s2.json');
  });

  it('lists mainnet before demo for each strategy', () => {
    const s1 = strategyLineage(inputs).find(r => r.id === 'S1')!;
    expect(s1.envs.map(e => e.env)).toEqual(['mainnet', 'demo']);
    const s2 = strategyLineage(inputs).find(r => r.id === 'S2')!;
    expect(s2.envs[0]).toMatchObject({ env: 'mainnet', tier: 1, active: false, activeFrom: '2026-11-16' });
  });

  it('is empty when no strategies view could be read', () => {
    expect(strategyLineage(empty)).toEqual([]);
  });
});

describe('chainGaps', () => {
  it('pairs each gap with what the backend reports now', () => {
    const gaps = Object.fromEntries(chainGaps(inputs).map(g => [g.id, g.live]));
    expect(gaps.driftMonitor).toBe('no KS/PSI feature-drift monitor exists');
    expect(gaps.decayPairs).toBe('0');
    expect(gaps.directionModels).toBe('0 / 3');
    expect(gaps.harSizing).toContain('not wired into sizing');
    expect(gaps.productionChain).toBe('0');
    expect(gaps.walkForward).toBeNull();
  });

  it('has no live reading without data, but keeps every gap listed', () => {
    const gaps = chainGaps(empty);
    expect(gaps).toHaveLength(8);
    expect(gaps.every(g => g.live === null)).toBe(true);
  });
});
