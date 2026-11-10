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
  });
});

describe('parseRoute', () => {
  it('falls back to trading/cockpit for empty or unknown hashes', () => {
    for (const h of ['', '#/nope', '#///']) {
      expect(parseRoute(h)).toEqual({ tab: 'trading', sub: 'cockpit' });
    }
  });

  it('parses valid tab/sub', () => {
    expect(parseRoute('#/research/lifecycle')).toEqual({ tab: 'research', sub: 'lifecycle' });
    expect(parseRoute('#/research/literature')).toEqual({ tab: 'research', sub: 'literature' });
  });

  it('falls back to default sub for invalid sub', () => {
    expect(parseRoute('#/research/bogus')).toEqual({ tab: 'research', sub: 'pipeline' });
    expect(parseRoute('#/models/bogus')).toEqual({ tab: 'models', sub: 'strategies' });
  });

  it('gives null sub for tabs without subs', () => {
    expect(parseRoute('#/settings/x')).toEqual({ tab: 'settings', sub: null });
  });

  it('opens the research pipeline and the strategy desk by default', () => {
    expect(parseRoute('#/research')).toEqual({ tab: 'research', sub: 'pipeline' });
    expect(parseRoute('#/models')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/models/channels')).toEqual({ tab: 'models', sub: 'channels' });
  });

  it('maps legacy tab ids', () => {
    expect(parseRoute('#/overview')).toEqual({ tab: 'trading', sub: 'cockpit' });
    expect(parseRoute('#/council')).toEqual({ tab: 'trading', sub: 'council' });
    expect(parseRoute('#/execution')).toEqual({ tab: 'trading', sub: 'execution' });
    expect(parseRoute('#/simulation')).toEqual({ tab: 'governance', sub: 'simulation' });
    expect(parseRoute('#/audit')).toEqual({ tab: 'governance', sub: 'audit' });
    expect(parseRoute('#/scorecard')).toEqual({ tab: 'research', sub: 'scorecard' });
    expect(parseRoute('#/radar')).toEqual({ tab: 'research', sub: 'pipeline' });
  });

  it('lands old links of moved or removed pages on their new place (2026-11-10)', () => {
    expect(parseRoute('#/trading/experimental')).toEqual({ tab: 'models', sub: 'runs' });
    expect(parseRoute('#/research/attribution')).toEqual({ tab: 'models', sub: 'attribution' });
    expect(parseRoute('#/governance/scorecard')).toEqual({ tab: 'research', sub: 'scorecard' });
    expect(parseRoute('#/trading/scanner')).toEqual({ tab: 'trading', sub: 'cockpit' });
    expect(parseRoute('#/research/radar')).toEqual({ tab: 'research', sub: 'pipeline' });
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
