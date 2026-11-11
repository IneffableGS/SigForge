import { describe, expect, it } from 'vitest';
import { backendIntentFor } from '../draftIntent';
import { authView } from '../authorizationView';
import { parseRiskLimits } from '../../hooks/useRiskLimits';
import { getMaxBinanceLeverage, DEFAULT_DRAFT_LEVERAGE } from '../leverageBrackets';

const pipelineIntent = {
  symbol: 'BTCUSDT',
  side: 'SELL',
  quantity: 0.0123,
  notionalUsdt: 1200,
  stopLossPrice: 99000,
  takeProfitPrice: 95000,
  recommendedLeverage: 2,
};

describe('backendIntentFor', () => {
  it('returns nothing on HOLD (no executionIntent)', () => {
    expect(backendIntentFor({ symbol: 'BTCUSDT', executionIntent: null }, 'BTC/USDT')).toBeNull();
    expect(backendIntentFor(null, 'BTC/USDT')).toBeNull();
  });

  it('rejects an intent of another symbol (the analysis of the previous pair)', () => {
    expect(backendIntentFor({ symbol: 'BTCUSDT', executionIntent: pipelineIntent }, 'ETH/USDT')).toBeNull();
  });

  it('rejects an intent without a side or a size', () => {
    expect(backendIntentFor({ executionIntent: { ...pipelineIntent, side: 'HOLD' } }, 'BTC/USDT')).toBeNull();
    expect(backendIntentFor({ executionIntent: { ...pipelineIntent, quantity: null } }, 'BTC/USDT')).toBeNull();
  });

  it('keeps side, size, stop / target and leverage of a matching intent', () => {
    expect(backendIntentFor({ symbol: 'BTCUSDT', executionIntent: pipelineIntent }, 'BTC/USDT')).toEqual({
      side: 'SELL',
      quantity: 0.0123,
      notionalUsdt: 1200,
      stopLossPrice: 99000,
      takeProfitPrice: 95000,
      recommendedLeverage: 2,
    });
  });
});

describe('authView', () => {
  const base = { authorization_id: 'a1', symbol: 'BTCUSDT', attempt_cap: 1 };

  it('trusts the backend state and the attempt ledger, not the local clock', () => {
    expect(authView({ ...base, state: 'VALID', attempts_consumed: 0 }).status).toBe('VALID');
    expect(authView({ ...base, state: 'VALID', attempts_consumed: 1 }).status).toBe('EXHAUSTED');
    expect(authView({ ...base, state: 'INVALID:AUTHORIZATION_FINGERPRINT_TAMPERED', attempts_consumed: 0 }).status).toBe('INVALID');
    expect(authView({ ...base, state: 'EXPIRED', attempts_consumed: 0 }).status).toBe('EXPIRED');
  });

  it('an unknown state or attempt count is never usable', () => {
    expect(authView({ ...base }).usable).toBe(false);
    expect(authView({ ...base, state: 'VALID', attempts_consumed: null }).status).toBe('UNCONFIRMED');
    expect(authView({ ...base, state: 'VALID', is_revoked: true, attempts_consumed: 0 }).status).toBe('REVOKED');
  });
});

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
  it('drafts start at 1x and an unlisted symbol has an unknown maximum', () => {
    expect(DEFAULT_DRAFT_LEVERAGE).toBe(1);
    expect(getMaxBinanceLeverage('BTC/USDT')).toBe(125);
    expect(getMaxBinanceLeverage('WIFUSDT')).toBeNull();
  });
});
