import { describe, expect, it } from 'vitest';

import {
  buildBody,
  canCheck,
  canSubmit,
  costFigures,
  decisionReady,
  emptyDraft,
  generateProposalIds,
  groupBy,
  isKnownCode,
  pendingProposals,
  pendingSubmission,
  readRefusal,
  retireReady,
  similarRows,
  statusTone,
  topSimilarity,
  type Draft,
  type Proposal,
  type ValidationReport,
} from '../factorProposals';

const draft = (over: Partial<Draft> = {}): Draft => ({
  ...emptyDraft,
  entryId: 'X-001',
  factorId: 'x_mom',
  expression: ' delta(close, 7) ',
  rationale: ' momentum ',
  literature: 'paper-1',
  ...over,
});

const report = (rows: { factor: string; correlation: number | null }[]): ValidationReport => ({
  ok: true,
  static: null,
  coverage: null,
  degenerate: null,
  similarity: { rows: rows.map(r => ({ ...r, entries: [], weeks: 100 })), compared: rows.length, max_abs: null, reject_above: 0.9, warn_above: 0.7, min_symbols: 10 },
  truncation: null,
  problems: [],
  warnings: [],
  note: '',
});

describe('draft readiness', () => {
  it('checks and submits without a submitter or literature source', () => {
    expect(canCheck(draft({ literature: '' }))).toBe(true);
    expect(canSubmit(draft({ literature: '' }))).toBe(true);
    expect(canSubmit(draft({ submittedBy: ' Lin ' }))).toBe(true);
  });

  it('needs entryId, factorId, expression and rationale', () => {
    for (const key of ['entryId', 'factorId', 'expression', 'rationale'] as const) {
      expect(canCheck(draft({ [key]: '   ' }))).toBe(false);
    }
  });
});

describe('generateProposalIds', () => {
  it('generates rule-based entryId and factorId and avoids collisions', () => {
    const ids = generateProposalIds('ts_corr(close, quote_volume, 28)');
    expect(ids.entryId).toBe('CORR-28D-1W-01');
    expect(ids.factorId).toMatch(/^x_corr_28d_[0-9a-f]{4}$/);

    const next = generateProposalIds(
      'ts_corr(close, quote_volume, 28)',
      new Set(['CORR-28D-1W-01']),
      new Set([ids.factorId]),
    );
    expect(next.entryId).toBe('CORR-28D-1W-02');
    expect(next.factorId).toBe(`${ids.factorId}_2`);
    expect(generateProposalIds('   ')).toEqual({ entryId: '', factorId: '' });
  });
});

describe('buildBody', () => {
  it('trims and omits empty source while defaulting submitter', () => {
    const body = buildBody(draft({ literature: '', submittedBy: '' }), 'v2', true, 'Lyn');
    expect(body.expression).toBe('delta(close, 7)');
    expect(body.rationale).toBe('momentum');
    expect(body.submitted_by).toBe('Lyn');
    expect(body.reference).toEqual({});
    expect(body.dry_run).toBe(true);
    expect(body.expression_set).toBe('v2');
  });

  it('sets literature reference when chosen', () => {
    const body = buildBody(draft({ submittedBy: ' Lin ', record: 'ignored.md' }), 'v1', true);
    expect(body.submitted_by).toBe('Lin');
    expect(body.reference).toEqual({ literature: 'paper-1', record: null });
  });

  it('names the hypothesis it quantifies only when one is picked', () => {
    expect(buildBody(draft(), 'v1', false).hypothesis_id).toBeNull();
    expect(buildBody(draft({ hypothesisId: ' HY-20261111-01 ' }), 'v1', false).hypothesis_id).toBe('HY-20261111-01');
  });
});

describe('decisions', () => {
  it('needs the entry id retyped exactly and a name', () => {
    expect(decisionReady('X-001', 'X-001', 'Lin')).toBe(true);
    expect(decisionReady('X-001', ' X-001 ', 'Lin')).toBe(true);
    expect(decisionReady('X-001', 'x-001', 'Lin')).toBe(false);
    expect(decisionReady('X-001', 'X-001', '  ')).toBe(false);
  });

  it('retiring also needs a reason', () => {
    expect(retireReady('X-001', 'X-001', 'Lin', '')).toBe(false);
    expect(retireReady('X-001', 'X-001', 'Lin', 'never passed')).toBe(true);
  });
});

describe('readRefusal', () => {
  it('reads an object detail with its report', () => {
    const r = readRefusal(422, { detail: { code: 'TOO_SIMILAR', message: 'too similar', report: report([]) } });
    expect(r.code).toBe('TOO_SIMILAR');
    expect(r.message).toBe('too similar');
    expect(r.report?.ok).toBe(true);
  });

  it('reads an object detail without a report', () => {
    const r = readRefusal(409, { detail: { code: 'CONFIRM', message: 'retype' } });
    expect(r.report).toBeNull();
    expect(r.code).toBe('CONFIRM');
  });

  it('reads FastAPI array details', () => {
    const r = readRefusal(422, { detail: [{ loc: ['body', 'entry_id'], msg: 'Field required' }] });
    expect(r.code).toBe('BAD_REQUEST');
    expect(r.message).toBe('entry_id: Field required');
  });

  it('reads a string detail and a missing key', () => {
    expect(readRefusal(500, { detail: 'boom' }).message).toBe('boom');
    expect(readRefusal(401, {}).code).toBe('UNAUTHORIZED');
    expect(readRefusal(401, null).message).toBeNull();
  });
});

describe('similarity', () => {
  it('picks the largest absolute correlation and skips missing ones', () => {
    const r = report([
      { factor: 'a', correlation: 0.3 },
      { factor: 'b', correlation: -0.8 },
      { factor: 'c', correlation: null },
    ]);
    expect(topSimilarity(r)?.factor).toBe('b');
    expect(similarRows(r, 2).map(x => x.factor)).toEqual(['b', 'a']);
    expect(similarRows(r, 5).map(x => x.factor)).toEqual(['b', 'a', 'c']);
  });

  it('is null without a comparison', () => {
    expect(topSimilarity(null)).toBeNull();
    expect(topSimilarity(report([{ factor: 'a', correlation: null }]))).toBeNull();
  });
});

describe('cost and lists', () => {
  it('keeps a missing noise benchmark null', () => {
    const c = costFigures({ trials_now: 69, trials_after: 70, sample_periods: null, noise_benchmark_now: null, noise_benchmark_after: 2.1, library_entries: 10, library_retired: 0, rescreen: 'quarterly', next_full_screen: null });
    expect(c).toEqual({ from: 69, to: 70, noiseNow: null, noiseAfter: 2.1 });
    expect(costFigures(null)).toBeNull();
  });

  it('groups in the given order and appends unknown groups', () => {
    const items = [{ k: 'x' }, { k: 'b' }, { k: 'a' }, { k: 'b' }];
    const g = groupBy(items, i => i.k, ['a', 'b']);
    expect(g.map(([k, v]) => `${k}${v.length}`)).toEqual(['a1', 'b2', 'x1']);
  });

  it('tones a status and filters pending proposals', () => {
    expect(statusTone('APPROVED')).toBe('up');
    expect(statusTone('WITHDRAWN')).toBe('neutral');
    expect(statusTone('NEW')).toBe('neutral');
    const p = (status: string) => ({ status }) as Proposal;
    expect(pendingProposals([p('PROPOSED'), p('APPROVED')])).toHaveLength(1);
  });

  it('knows its codes', () => {
    expect(isKnownCode('TOO_SIMILAR')).toBe(true);
    expect(isKnownCode('NEW_CODE')).toBe(false);
    expect(isKnownCode(null)).toBe(false);
  });
});

describe('the submitted notice', () => {
  const listed = (status: Proposal['status']) => [{ proposal_id: 'FP-20261111-02', status } as Proposal];

  it('stays while the proposal waits for a decision or is not listed yet', () => {
    expect(pendingSubmission(listed('PROPOSED'), 'FP-20261111-02')).toBe('FP-20261111-02');
    expect(pendingSubmission([], 'FP-20261111-02')).toBe('FP-20261111-02');
    expect(pendingSubmission(null, 'FP-20261111-02')).toBe('FP-20261111-02');
  });

  it('goes once the proposal is approved, declined or withdrawn', () => {
    expect(pendingSubmission(listed('APPROVED'), 'FP-20261111-02')).toBeNull();
    expect(pendingSubmission(listed('DECLINED'), 'FP-20261111-02')).toBeNull();
    expect(pendingSubmission(listed('WITHDRAWN'), 'FP-20261111-02')).toBeNull();
    expect(pendingSubmission(listed('PROPOSED'), null)).toBeNull();
  });
});
