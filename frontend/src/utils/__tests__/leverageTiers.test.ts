import { describe, expect, it } from 'vitest';
import { checkLeverageAtMargin, maxLeverageAtMargin, parseLeverageBrackets, tierForNotional } from '../leverageTiers';

// Shape of a real synced GET /api/binance/leverage-brackets?symbol=TRXUSDT (first tiers, 2026-11-10).
const SYNCED = {
  symbol: 'TRXUSDT',
  maxLeverage: 75,
  synced: true,
  source: 'binance-fapi-signed-leverageBracket',
  syncError: null,
  fetchedAt: '2026-11-10T06:00:00+00:00',
  brackets: [
    { bracket: 2, initialLeverage: 50, notionalFloor: 10000, notionalCap: 90000, maintMarginRatio: 0.01 },
    { bracket: 1, initialLeverage: 75, notionalFloor: 0, notionalCap: 10000, maintMarginRatio: 0.0065 },
    { bracket: 3, initialLeverage: 40, notionalFloor: 90000, notionalCap: 120000, maintMarginRatio: 0.0125 },
  ],
};

describe('parseLeverageBrackets', () => {
  it('takes the synced tiers in notional order and the first tier as the cap', () => {
    const b = parseLeverageBrackets(SYNCED, 'TRXUSDT');
    expect(b.synced).toBe(true);
    expect(b.maxLeverage).toBe(75);
    expect(b.tiers!.map(t => t.bracket)).toEqual([1, 2, 3]);
    expect(b.staticMaxLeverage).toBeNull();
  });

  it('fails closed when not synced: no cap, the static value only for reference', () => {
    const b = parseLeverageBrackets(
      { symbol: 'BTCUSDT', maxLeverage: 125, synced: false, brackets: null, syncError: 'NO_CREDENTIALS: x' },
      'BTCUSDT',
    );
    expect(b.synced).toBe(false);
    expect(b.maxLeverage).toBeNull();
    expect(b.staticMaxLeverage).toBe(125);
    expect(b.syncError).toBe('NO_CREDENTIALS: x');
  });

  it('reads an old backend (no synced field) as unsynced, never as the static cap', () => {
    const b = parseLeverageBrackets({ symbol: 'BTCUSDT', maxLeverage: 125, listed: true, source: 'static-official-table' }, 'BTCUSDT');
    expect(b.maxLeverage).toBeNull();
    expect(b.syncError).toMatch(/^BACKEND_TOO_OLD/);
  });

  it('rejects malformed tiers instead of using them', () => {
    const bad = { ...SYNCED, brackets: [{ bracket: 1, initialLeverage: 0, notionalFloor: 0, notionalCap: 10 }] };
    expect(parseLeverageBrackets(bad, 'TRXUSDT').maxLeverage).toBeNull();
  });
});

describe('tier checks', () => {
  const tiers = parseLeverageBrackets(SYNCED, 'TRXUSDT').tiers!;

  it('finds the tier a notional falls in (floor inclusive, cap exclusive)', () => {
    expect(tierForNotional(tiers, 0)!.bracket).toBe(1);
    expect(tierForNotional(tiers, 9999.99)!.bracket).toBe(1);
    expect(tierForNotional(tiers, 10000)!.bracket).toBe(2);
    expect(tierForNotional(tiers, 120000)).toBeNull();
  });

  it('allows a leverage only up to the tier its notional falls in', () => {
    expect(checkLeverageAtMargin(tiers, 75, 100).ok).toBe(true); // 7,500 USDT -> tier 1 (75x)
    expect(checkLeverageAtMargin(tiers, 75, 200).ok).toBe(false); // 15,000 USDT -> tier 2 (50x)
    expect(checkLeverageAtMargin(tiers, 50, 200).ok).toBe(true);
    expect(checkLeverageAtMargin(tiers, 2, 70000).ok).toBe(false); // 140,000 USDT: beyond every tier
  });

  it('gives the highest leverage a margin can use', () => {
    expect(maxLeverageAtMargin(tiers, 100)).toBe(75);
    expect(maxLeverageAtMargin(tiers, 200)).toBe(50);
    expect(maxLeverageAtMargin(tiers, 3000)).toBe(39); // 39x -> 117,000 in tier 3 (40x); 40x -> 120,000 = cap, beyond
  });
});
