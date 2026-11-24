import { describe, it, expect } from 'vitest';
import { parseRoute, formatRoute, normalizeRoute, SUBS, type Workbench } from '../routes';

describe('normalizeRoute', () => {
  it('maps a legacy id entering as a tab to its workbench/sub', () => {
    expect(normalizeRoute({ tab: 'execution' as Workbench, sub: null })).toEqual({
      tab: 'trading',
      sub: 'execution',
    });
  });

  it('maps an unknown id to the default route', () => {
    expect(normalizeRoute({ tab: 'bogus' as Workbench, sub: null })).toEqual({
      tab: 'trading',
      sub: 'cockpit',
    });
  });

  it('keeps valid routes unchanged', () => {
    expect(normalizeRoute({ tab: 'governance', sub: 'audit' })).toEqual({ tab: 'governance', sub: 'audit' });
    expect(normalizeRoute({ tab: 'research', sub: 'factors', item: 'MOM-28D-1W' })).toEqual({
      tab: 'research',
      sub: 'factors',
      item: 'MOM-28D-1W',
    });
  });
});

describe('parseRoute', () => {
  it('falls back to trading/cockpit for empty or unknown hashes', () => {
    for (const h of ['', '#/nope', '#///']) {
      expect(parseRoute(h)).toEqual({ tab: 'trading', sub: 'cockpit' });
    }
  });

  it('parses valid tab/sub', () => {
    expect(parseRoute('#/research/validation')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/research/factors')).toEqual({ tab: 'research', sub: 'factors' });
    expect(parseRoute('#/trading/execution')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/models/sequence')).toEqual({ tab: 'models', sub: 'backtests' });
    expect(parseRoute('#/governance/usage')).toEqual({ tab: 'governance', sub: 'evidence' });
  });

  it('falls back to default sub for invalid sub', () => {
    expect(parseRoute('#/research/bogus')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/models/bogus')).toEqual({ tab: 'models', sub: 'backtests' });
  });

  it('gives null sub for tabs without subs', () => {
    expect(parseRoute('#/settings/x')).toEqual({ tab: 'settings', sub: null });
  });

  it('opens hypotheses under research and strategy builder under models by default', () => {
    expect(parseRoute('#/research')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/models')).toEqual({ tab: 'models', sub: 'backtests' });
    expect(parseRoute('#/models/strategies')).toEqual({ tab: 'models', sub: 'strategies' });
  });

  it('maps legacy tab ids', () => {
    expect(parseRoute('#/overview')).toEqual({ tab: 'trading', sub: 'cockpit' });
    expect(parseRoute('#/council')).toEqual({ tab: 'trading', sub: 'council' });
    expect(parseRoute('#/execution')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/simulation')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/audit')).toEqual({ tab: 'governance', sub: 'audit' });
    expect(parseRoute('#/scorecard')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/radar')).toEqual({ tab: 'workflow', sub: null });
  });

  it('lands old links of moved or consolidated pages on their new place', () => {
    expect(parseRoute('#/trading/experimental')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/research/attribution')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/models/runs')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/models/attribution')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/models/channels')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/trading/channels')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/research/overview')).toEqual({ tab: 'workflow', sub: null });
    expect(parseRoute('#/research/literature')).toEqual({ tab: 'research', sub: 'factors' });
    expect(parseRoute('#/governance/scorecard')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/governance/simulation')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/governance')).toEqual({ tab: 'governance', sub: 'audit' });
    expect(parseRoute('#/trading/scanner')).toEqual({ tab: 'trading', sub: 'cockpit' });
    expect(parseRoute('#/research/radar')).toEqual({ tab: 'workflow', sub: null });
  });

  it('lands the pages regrouped along the research main line on their new place', () => {
    expect(parseRoute('#/research/pipeline')).toEqual({ tab: 'workflow', sub: null });
    expect(parseRoute('#/research/screening')).toEqual({ tab: 'research', sub: 'discovery' });
    expect(parseRoute('#/research/scorecard')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/research/lifecycle')).toEqual({ tab: 'research', sub: 'validation' });
    expect(parseRoute('#/models/evaluation')).toEqual({ tab: 'research', sub: 'experiments' });
    expect(parseRoute('#/models/experiments')).toEqual({ tab: 'research', sub: 'experiments' });
    expect(parseRoute('#/research/evidence')).toEqual({ tab: 'governance', sub: 'evidence' });
  });

  it('keeps the object a sub-page shows as the third segment, only where a sub-page has one', () => {
    expect(parseRoute('#/research/factors/LOWVOL-28D-1W')).toEqual({
      tab: 'research',
      sub: 'factors',
      item: 'LOWVOL-28D-1W',
    });
    expect(parseRoute('#/models/backtests/S5-ML-GBM-1W')).toEqual({
      tab: 'models',
      sub: 'backtests',
      item: 'S5-ML-GBM-1W',
    });
    expect(parseRoute('#/research/factors')).toEqual({ tab: 'research', sub: 'factors' });
    expect(parseRoute('#/research/discovery/LOWVOL-28D-1W')).toEqual({ tab: 'research', sub: 'discovery' });
    expect(parseRoute('#/research/bogus/LOWVOL-28D-1W')).toEqual({ tab: 'research', sub: 'validation' });
  });

  it('drops a third segment that is not an id', () => {
    for (const h of ['#/research/factors/..%2F..%2Fx', '#/research/factors/%E0%A4%A', '#/research/factors/a b']) {
      expect(parseRoute(h)).toEqual({ tab: 'research', sub: 'factors' });
    }
  });

  it('round-trips an item with a plus sign', () => {
    const r = { tab: 'models' as Workbench, sub: 'backtests', item: 'S1DX-GBM+BR2' };
    expect(formatRoute(r)).toBe('#/models/backtests/S1DX-GBM%2BBR2');
    expect(parseRoute(formatRoute(r))).toEqual(r);
  });

  it('round-trips every tab and sub', () => {
    for (const tab of Object.keys(SUBS) as Workbench[]) {
      const subs: (string | null)[] = SUBS[tab].length ? [...SUBS[tab]] : [null];
      for (const sub of subs) {
        const r = { tab, sub };
        expect(parseRoute(formatRoute(r))).toEqual(r);
      }
    }
  });
});
