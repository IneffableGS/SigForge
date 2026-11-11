import { describe, expect, it } from 'vitest';

import type { StrategyRow } from '../researchObjects';
import {
  cumulativeSeries,
  experimentCounts,
  groupRows,
  importanceBars,
  retrainSummary,
  seriesRange,
  specEntries,
  strategyCounts,
  tierReadings,
  truncate,
} from '../strategyViews';

const row = (over: Partial<StrategyRow> & { decision?: string | null }): StrategyRow => ({
  strategy_id: 'X',
  name: null,
  kind: 'weekly_book',
  declared_at: null,
  spec: 'spec.json',
  spec_sha256: null,
  literature: [],
  signal: null,
  factor_ids: [],
  evidence: over.decision === undefined ? null : ({ decision: over.decision } as StrategyRow['evidence']),
  scope: null,
  unit_id: null,
  ...over,
});

describe('strategyCounts', () => {
  it('counts specs, decisions, exit rules and scope rows', () => {
    const rows = [
      row({ decision: 'ENTER_TIER0 (x)', scope: { sleeve_id: 'S4', environments: ['mainnet'] } }),
      row({ decision: 'NOT_ENTERED' }),
      row({ kind: 'exit_rule', decision: 'ADOPT S1X' }),
      row({ spec: null, unit_id: 'H-1', scope: { sleeve_id: 'S1', environments: ['demo'] } }),
    ];
    expect(strategyCounts(rows)).toEqual({ specs: 3, entered: 1, notEntered: 1, exitRules: 1, inScope: 2 });
  });
});

describe('experimentCounts', () => {
  it('counts trials and entered experiments', () => {
    const c = experimentCounts([
      { decision: 'NOT_ENTERED', trials: [{}, {}, {}] as never },
      { decision: 'ENTER_TIER0', trials: [{}] as never },
    ]);
    expect(c).toEqual({ experiments: 2, trials: 4, entered: 1 });
  });
});

describe('tierReadings', () => {
  const views = { mainnet: { strategies: [{ id: 'S4', tier: 0 }] }, demo: null };
  it('matches the sleeve id per environment and leaves failed reads null', () => {
    expect(tierReadings({ sleeve_id: 'S4', environments: ['mainnet', 'demo'] }, views)).toEqual([
      { env: 'mainnet', tier: 0 },
      { env: 'demo', tier: null },
    ]);
  });
  it('gives nothing without a scope', () => {
    expect(tierReadings(null, views)).toEqual([]);
  });
});

describe('cumulativeSeries', () => {
  const pts = [
    { day: '2026-01-05', net: 0.01, net_2x_cost: 0.005 },
    { day: '2026-01-12', net: null, net_2x_cost: null },
    { day: '2026-01-19', net: 0.02, net_2x_cost: 0.01 },
  ];
  it('adds up, scales returns to percent and keeps gaps', () => {
    const s = cumulativeSeries(pts, 'return');
    expect(s.net.map(p => p.v)).toEqual([1, 3]);
    expect(s.net2x?.map(p => p.v)).toEqual([0.5, 1.5]);
    expect(s.net[0].t).toBe(Date.parse('2026-01-05'));
  });
  it('keeps USDT unscaled and has no 2x line without 2x figures', () => {
    const s = cumulativeSeries([{ day: '2026-01-05', net: 2, net_2x_cost: null }], 'usdt');
    expect(s.net[0].v).toBe(2);
    expect(s.net2x).toBeNull();
  });
  it('reads the range', () => {
    expect(seriesRange(pts)).toEqual({ first: '2026-01-05', last: '2026-01-19' });
    expect(seriesRange(null)).toBeNull();
  });
});

describe('importanceBars and retrainSummary', () => {
  it('sorts and normalizes', () => {
    const bars = importanceBars({ a: 1, b: 4 });
    expect(bars.map(b => b.name)).toEqual(['b', 'a']);
    expect(bars[0].share).toBe(1);
    expect(bars[1].share).toBe(0.25);
    expect(importanceBars(null)).toEqual([]);
  });
  it('summarizes retrainings', () => {
    expect(retrainSummary([{ retrained_on: 'a', training_rows: 1 }, { retrained_on: 'b' }])).toEqual({
      count: 2,
      first: { on: 'a', rows: 1 },
      last: { on: 'b', rows: null },
    });
    expect(retrainSummary([])).toBeNull();
  });
});

describe('specEntries', () => {
  it('flattens text, lists and nested objects without a JSON dump', () => {
    const e = specEntries({ a: 'x', b: ['p', 'q'], c: { d: 1, e: { f: { g: 2 } } } });
    expect(e[0].value).toEqual({ kind: 'text', text: 'x' });
    expect(e[1].value).toEqual({ kind: 'list', items: ['p', 'q'], more: 0 });
    const c = e[2].value;
    expect(c.kind).toBe('object');
    if (c.kind === 'object') {
      const inner = c.entries[1].value;
      expect(inner.kind).toBe('object');
      if (inner.kind === 'object') expect(inner.entries[0].value).toEqual({ kind: 'text', text: 'g: 2' });
    }
  });
  it('limits long lists', () => {
    const v = specEntries({ l: Array.from({ length: 20 }, (_, i) => String(i)) })[0].value;
    expect(v.kind === 'list' && v.items.length).toBe(12);
    expect(v.kind === 'list' && v.more).toBe(8);
  });
  it('truncates text', () => {
    expect(truncate('abcdef', 4)).toBe('abc…');
    expect(truncate('abc', 4)).toBe('abc');
  });
});

describe('groupRows', () => {
  it('reads group tables and ignores odd shapes', () => {
    expect(groupRows({ '2024': { n: 53, mean_net_2x_cost: 0.06 } })).toEqual([{ key: '2024', n: 53, mean: 0.06 }]);
    expect(groupRows(null)).toEqual([]);
    expect(groupRows([1])).toEqual([]);
  });
});
