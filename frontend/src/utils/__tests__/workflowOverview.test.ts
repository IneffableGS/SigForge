import { describe, expect, it } from 'vitest';

import { formatRoute, parseRoute } from '../routes';
import { DATA_LOOP, OVERVIEW_LINKS, PANEL_H, PANEL_W, pctX, pctY } from '../workflowOverview';

describe('workflow overview', () => {
  it('is a workbench of its own, not the legacy cockpit alias', () => {
    expect(parseRoute('#/workflow')).toEqual({ tab: 'workflow', sub: null });
    expect(parseRoute('#/overview')).toEqual({ tab: 'trading', sub: 'cockpit' });
  });

  it('links only to routes that exist (no fallback to the default)', () => {
    for (const link of Object.values(OVERVIEW_LINKS)) {
      expect(formatRoute(parseRoute(link))).toBe(link);
    }
  });

  it('places the data loop inside the reference panel and names a script for every step', () => {
    for (const n of DATA_LOOP) {
      expect(n.x).toBeGreaterThan(0);
      expect(n.x).toBeLessThan(PANEL_W);
      expect(n.y).toBeGreaterThan(0);
      expect(n.y).toBeLessThan(PANEL_H);
      expect(n.script).toMatch(/\.py$/);
    }
    expect(pctX(260)).toBe('50%');
    expect(pctY(160)).toBe('50%');
  });
});
