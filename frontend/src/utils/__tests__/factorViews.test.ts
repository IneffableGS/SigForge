import { describe, expect, it } from 'vitest';

import {
  correlationTint,
  diagnosticsDrawable,
  familyCounts,
  hexToRgba,
  latestNoise,
  ledgerCategory,
  ledgerPoints,
  monthDay,
  panelFactorCount,
  passedCount,
  screenedInQuarter,
  strongestPair,
  yearRows,
} from '../factorViews';
import type { FactorCatalog, FactorEntry, LedgerBatch } from '../researchObjects';

const batch = (over: Partial<LedgerBatch>): LedgerBatch => ({
  unit_id: 'B',
  first_day: '2026-11-03',
  trials: 1,
  cumulative: 1,
  kind: 'discovery',
  spec_sha256: null,
  noise_benchmark_sharpe: null,
  ...over,
});

describe('correlation tint', () => {
  it('tints positive with the primary series colour and negative with the second, stronger when larger', () => {
    expect(correlationTint(0.5)).toBe('rgba(4, 98, 211, 0.4)');
    expect(correlationTint(-0.5)).toBe('rgba(194, 124, 18, 0.4)');
    expect(correlationTint(-0.92)).toBe('rgba(194, 124, 18, 0.736)');
    expect(correlationTint(1)).toBe('rgba(4, 98, 211, 0.75)');
  });

  it('has no tint for a missing value', () => {
    expect(correlationTint(null)).toBeNull();
    expect(correlationTint(undefined)).toBeNull();
    expect(correlationTint(Number.NaN)).toBeNull();
  });

  it('converts hex colours', () => {
    expect(hexToRgba('#fff', 1)).toBe('rgba(255, 255, 255, 1)');
  });
});

describe('strongestPair', () => {
  it('finds the largest absolute off-diagonal correlation once per pair', () => {
    const c = { ids: ['A', 'B', 'C'], matrix: [[1, 0.2, -0.9], [0.2, 1, null], [-0.9, null, 1]] };
    expect(strongestPair(c)).toEqual({ a: 'A', b: 'C', value: -0.9 });
  });

  it('is null without a usable cell', () => {
    expect(strongestPair(null)).toBeNull();
    expect(strongestPair({ ids: ['A'], matrix: [[1]] })).toBeNull();
    expect(strongestPair({ ids: ['A', 'B'], matrix: [[1, null], [null, 1]] })).toBeNull();
  });
});

describe('library grouping', () => {
  it('counts entries per family in first-seen order', () => {
    expect(familyCounts([{ family: 'price' }, { family: 'funding' }, { family: 'price' }])).toEqual([
      { family: 'price', count: 2 },
      { family: 'funding', count: 1 },
    ]);
  });

  it('counts panel factors from a mapping or a list, and is null when unknown', () => {
    const panels = (factors: unknown) => ({ panels: { '1w': { factors } } }) as unknown as FactorCatalog['panels'];
    expect(panelFactorCount(panels({ a: {}, b: {} }))).toBe(2);
    expect(panelFactorCount(panels(['a', 'b', 'c']))).toBe(3);
    expect(panelFactorCount(panels(undefined))).toBeNull();
    expect(panelFactorCount(null)).toBeNull();
  });
});

describe('quarter counts', () => {
  const entry = (quarter: string | null, passed: boolean | null) =>
    ({ latest_screen: quarter ? { quarter } : null, passed }) as unknown as FactorEntry;
  const entries = [entry('2026Q4', false), entry('2026Q3', true), entry(null, null), entry('2026Q4', true)];

  it('counts the entries screened in a quarter and the ones that passed', () => {
    expect(screenedInQuarter(entries, '2026Q4')).toBe(2);
    expect(screenedInQuarter(entries, '2027Q1')).toBe(0);
    expect(screenedInQuarter(entries, null)).toBeNull();
    expect(passedCount(entries)).toBe(2);
  });
});

describe('diagnostics', () => {
  const point = { ts: '2021-01-04T00:00:00+00:00', rank_ic: 0.1, gross_bps: 1, turnover: 1, net_bps: 1, symbols: 60 };

  it('draws only reconciled diagnostics that carry a series', () => {
    expect(diagnosticsDrawable({ status: 'RECONCILED', reason: null, series: [point] })).toBe(true);
    expect(diagnosticsDrawable({ status: 'RECONCILED', reason: null, series: [] })).toBe(false);
    expect(diagnosticsDrawable({ status: 'NOT_RECONCILED', reason: 'x', series: [point] })).toBe(false);
    expect(diagnosticsDrawable({ status: 'NOT_AVAILABLE', reason: 'x' })).toBe(false);
    expect(diagnosticsDrawable(null)).toBe(false);
  });

  it('orders by-year rows by year', () => {
    expect(yearRows({ '2023': { periods: 52, mean_net_bps: -3 }, '2021': { periods: 50, mean_net_bps: 4 } })).toEqual([
      { year: '2021', periods: 50, mean: 4 },
      { year: '2023', periods: 52, mean: -3 },
    ]);
    expect(yearRows(undefined)).toEqual([]);
  });
});

describe('ledger chart inputs', () => {
  const batches = [batch({ cumulative: 2 }), batch({ cumulative: 12, noise_benchmark_sharpe: 0.7 }), batch({ cumulative: 14 })];

  it('positions points by batch order and leaves no point for a missing value', () => {
    expect(ledgerPoints(batches, b => b.cumulative)).toEqual([{ t: 1, v: 2 }, { t: 2, v: 12 }, { t: 3, v: 14 }]);
    expect(ledgerPoints(batches, b => b.noise_benchmark_sharpe)).toEqual([{ t: 2, v: 0.7 }]);
  });

  it('takes the newest noise benchmark, or null when no batch has one', () => {
    expect(latestNoise(batches)).toBe(0.7);
    expect(latestNoise([batch({})])).toBeNull();
    expect(latestNoise([])).toBeNull();
  });

  it('writes a short day', () => {
    expect(monthDay('2026-11-08')).toBe('11-08');
    expect(monthDay(null)).toBe('--');
  });

  it('classifies ledger batches by origin', () => {
    expect(ledgerCategory(batch({ unit_id: 'MR-20261121-01', kind: 'strategy' }))).toBe('mining');
    expect(ledgerCategory(batch({ unit_id: 'DISCOVERY-B2', kind: 'discovery' }))).toBe('discovery');
    expect(ledgerCategory(batch({ unit_id: 'H-FUND-4H', kind: 'unit' }))).toBe('unit');
    expect(ledgerCategory(batch({ unit_id: 'MX-20261121-01', kind: 'strategy' }))).toBe('strategy');
  });
});
