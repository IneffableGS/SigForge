import { describe, expect, it } from 'vitest';
import { parseRiskLimits } from '../../hooks/useRiskLimits';
import { DEFAULT_DRAFT_LEVERAGE } from '../leverageBrackets';

describe('parseRiskLimits', () => {
  it('reads the live chain limits', () => {
    const s = parseRiskLimits({
      configFile: 'soak_demo/sigforge_risk.yaml',
      limits: {
        maxOpenPositions: 3,
        maxPositionPct: 0.08,
        maxLeverage: 3,
        maxNotionalHardCapUsdt: 5000,
        maxDailyLossPct: 0.03,
        maxDrawdownPct: 0.1,
        approvalTimeoutSec: 600,
      },
    });
    expect(s.error).toBeNull();
    expect(s.limits?.maxNotionalHardCapUsdt).toBe(5000);
    expect(s.configFile).toBe('soak_demo/sigforge_risk.yaml');
  });

  it('a backend error or a malformed body yields no limits', () => {
    expect(parseRiskLimits({ limits: null, error: 'FileNotFoundError: x' })).toMatchObject({ limits: null, error: 'FileNotFoundError: x' });
    expect(parseRiskLimits({ limits: { maxOpenPositions: 3 } }).limits).toBeNull();
  });
});

describe('leverage defaults', () => {
  it('drafts start at 1x', () => {
    expect(DEFAULT_DRAFT_LEVERAGE).toBe(1);
  });
});
