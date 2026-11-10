import { describe, expect, it } from 'vitest';
import { backendIntentFor, sizeDraft } from '../draftIntent';
import { QUOTE_MAX_AGE_MS, quoteProblem } from '../tickerFeed';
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

describe('sizeDraft', () => {
  it('a manual draft has no stop / target and snaps to the exchange step', () => {
    const d = sizeDraft({ direction: 'BUY', equity: 1000, marginPct: 0.1, leverage: 2, markPrice: 100, stepSize: '0.01' });
    expect(d.origin).toBe('manual');
    expect(d.marginUsdt).toBe(100);
    expect(d.coinQuantity).toBe(2);
    expect(d.notionalUsdt).toBe(200);
    expect(d.stopLossPrice).toBeNull();
    expect(d.takeProfitPrice).toBeNull();
    expect(d.estimatedRiskUsdt).toBeNull();
    expect(d.venueFiltersApplied).toBe(true);
  });

  it('a manual draft reports the margin its rounded-down quantity actually uses, not the budget', () => {
    // 127.97 x 5% = 6.40 budget at 1x; ETH step 0.001 at 2067.56 -> 0.003 ETH = 6.20 notional
    const d = sizeDraft({ direction: 'BUY', equity: 127.97, marginPct: 0.05, leverage: 1, markPrice: 2067.56, stepSize: '0.001' });
    expect(d.coinQuantity).toBe(0.003);
    expect(d.notionalUsdt).toBe(6.2);
    expect(d.marginUsdt).toBe(6.2);
    expect(d.marginPct).toBeCloseTo(6.2 / 127.97, 10);
    const lev3 = sizeDraft({ direction: 'SELL', equity: 127.97, marginPct: 0.05, leverage: 3, markPrice: 2067.56, stepSize: '0.001' });
    expect(lev3.notionalUsdt).toBe(18.61); // 0.009 ETH x 2067.56
    expect(lev3.marginUsdt).toBe(6.2);
  });

  it('without exchange filters the quantity is not snapped to an invented step', () => {
    const d = sizeDraft({ direction: 'BUY', equity: 1000, marginPct: 0.1, leverage: 1, markPrice: 3 });
    expect(d.venueFiltersApplied).toBe(false);
    expect(d.coinQuantity).toBeCloseTo(33.33333333, 6);
  });

  it('a backend intent fixes the quantity and its stop / target', () => {
    const backend = backendIntentFor({ symbol: 'BTCUSDT', executionIntent: pipelineIntent }, 'BTC/USDT');
    const d = sizeDraft({ direction: 'SELL', equity: 10000, marginPct: 0.05, leverage: 2, markPrice: 97000, stepSize: '0.001', backend });
    expect(d.origin).toBe('backend_intent');
    expect(d.coinQuantity).toBe(0.012);
    expect(d.stopLossPrice).toBe(99000);
    expect(d.estimatedRiskUsdt).toBe(24);
  });

  it('a backend intent of the other side is ignored', () => {
    const backend = backendIntentFor({ symbol: 'BTCUSDT', executionIntent: pipelineIntent }, 'BTC/USDT');
    const d = sizeDraft({ direction: 'BUY', equity: 1000, marginPct: 0.1, leverage: 1, markPrice: 100, backend });
    expect(d.origin).toBe('manual');
  });
});

describe('quoteProblem', () => {
  const now = 1_000_000;
  const ok = { updatedAt: now, error: null };

  it('no premiumIndex mark is NO_MARK', () => {
    expect(quoteProblem({ markPrice: null, quotedAt: now }, ok, now)).toBe('NO_MARK');
    expect(quoteProblem(undefined, ok, now)).toBe('NO_MARK');
  });

  it('a failing ticker feed or an old quote is not live', () => {
    expect(quoteProblem({ markPrice: 100, quotedAt: now }, { updatedAt: now, error: 'HTTP 429' }, now)).toBe('FEED_ERROR');
    expect(quoteProblem({ markPrice: 100, quotedAt: now - QUOTE_MAX_AGE_MS - 1 }, ok, now)).toBe('STALE');
  });

  it('a fresh mark is live', () => {
    expect(quoteProblem({ markPrice: 100, quotedAt: now - 1000 }, ok, now)).toBeNull();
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
