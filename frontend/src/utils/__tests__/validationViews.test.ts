import { describe, expect, it } from 'vitest';

import type { ConfirmatoryTest } from '../../hooks/useResearchRegistries';
import type { WorkflowHypothesis } from '../researchObjects';
import { PROGRAMME_START, liveHypotheses, recordedHypotheses, splitTests, uiConfirmatoryTests } from '../validationViews';

const test = (unit_id: string, evaluated: string | null): ConfirmatoryTest => ({
  unit_id,
  evaluated,
  cells: 1,
  verdict: 'FAIL',
  evidence_ref: null,
  count_basis: null,
  holdout: null,
});

const hypothesis = (id: string, kind: WorkflowHypothesis['kind'], stage: string | null): WorkflowHypothesis =>
  ({ id, kind, stage, statement: null, literature: [], record: null, quantified_as: { type: kind, id }, verdict: null }) as WorkflowHypothesis;

describe('the confirmatory test register on the page', () => {
  const items = [
    test('H-XSEC-4H', '2026-08-27'),
    test('H03-SOL-1H-V1', '2026-10-09'),
    test('HO-FUNDING-7D', '2026-11-04'),
    test('S4-NEWPERP-FADE', '2026-11-05T10:00:00+00:00'),
    test('NO-DAY', null),
  ];

  it('lists the current programme and only counts the earlier tests', () => {
    const { current, earlier } = splitTests(items);
    expect(PROGRAMME_START).toBe('2026-11-04');
    expect(current.map(t => t.unit_id)).toEqual(['HO-FUNDING-7D', 'S4-NEWPERP-FADE']);
    expect(earlier).toBe(3); // every entry still counts as a trial: current + earlier is the register's size
    expect(current.length + earlier).toBe(items.length);
  });

  it('treats a free-text evaluation note as earlier, as the register writes them', () => {
    const notes = [
      test('H-FUNDREV', 'not recorded (preregistered 2026-08-28; closed by 2026-09-09)'),
      test('RG-05', 'before 2026-09-24'),
      test('H03-SOL-1H-V1', '2026-10 (first-run directory dated 2026-10-05)'),
      test('S3-FUNDCARRY-1W', '2026-11-05'),
    ];
    const { current, earlier } = splitTests(notes);
    expect(current.map(t => t.unit_id)).toEqual(['S3-FUNDCARRY-1W']);
    expect(earlier).toBe(3);
  });

  it('handles an empty register and another start day', () => {
    expect(splitTests([])).toEqual({ current: [], earlier: 0 });
    expect(splitTests(items, '2026-10-01').current.map(t => t.unit_id)).toEqual(['H03-SOL-1H-V1', 'HO-FUNDING-7D', 'S4-NEWPERP-FADE']);
  });
});

describe('the hypothesis table', () => {
  it('drops withdrawn validation units and keeps everything else', () => {
    const list = [
      hypothesis('MOM-28D-1W', 'factor', 'SCREENED'),
      hypothesis('S3-FUNDCARRY-1W', 'strategy', 'EVALUATED'),
      hypothesis('H-FUND-4H', 'unit', 'WAITING'),
      hypothesis('H-TAKER-4H', 'unit', 'WITHDRAWN'),
    ];
    expect(liveHypotheses(list)?.map(h => h.id)).toEqual(['MOM-28D-1W', 'S3-FUNDCARRY-1W', 'H-FUND-4H']);
  });

  it('keeps an unread table unread', () => {
    expect(liveHypotheses(null)).toBeNull();
    expect(liveHypotheses([])).toEqual([]);
  });

  it('filters to recorded hypothesis records only', () => {
    const list = [
      { ...hypothesis('HY-20261118-02', 'strategy', 'NO_PATH'), recorded: true },
      { ...hypothesis('MOM-28D-1W', 'factor', 'SCREENED') },
      { ...hypothesis('HY-20261118-03', 'strategy', 'QUANTIFIED'), recorded: true },
    ];
    expect(recordedHypotheses(list)?.map(h => h.id)).toEqual(['HY-20261118-02', 'HY-20261118-03']);
    expect(recordedHypotheses(null)).toBeNull();
  });

  it('keeps only UI-initiated confirmatory holdout tests', () => {
    const rows: ConfirmatoryTest[] = [
      { ...test('S4-NEWPERP-FADE', '2026-11-05'), evidence_ref: 'config/research/incubation/x.json' },
      { ...test('H-XSEC-4H', '2026-08-27'), evidence_ref: 'docs/research/x.md' },
      { ...test('HT-20261121-01', '2026-11-21'), evidence_ref: 'data/research/runs/HT-20261121-01/result.json' },
    ];
    expect(uiConfirmatoryTests(rows).map(t => t.unit_id)).toEqual(['HT-20261121-01']);
  });
});
