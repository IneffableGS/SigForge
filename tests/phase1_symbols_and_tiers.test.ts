/**
 * Phase 1 Tests: BinanceMetadataRegistry & 6-Tier Candidate Pool
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import { BinanceMetadataRegistry, SymbolTier } from '../src/server/services/BinanceMetadataRegistry.js';

test('Phase 1: BinanceMetadataRegistry Candidate Pools', async (t) => {
  const registry = new BinanceMetadataRegistry();

  await t.test('seeds canonical top assets with valid Tier 6 qualification', () => {
    const btc = registry.getContract('BTCUSDT');
    assert.ok(btc, 'BTCUSDT should be present in seed registry');
    assert.equal(btc.tier, 'QUALIFIED_TRADING');
    assert.equal(btc.tierLevel, 6);
    assert.equal(btc.stepSize, '0.001');
    assert.equal(btc.tickSize, '0.10');
    assert.equal(btc.minNotional, '5.00');

    const doge = registry.getContract('DOGEUSDT');
    assert.ok(doge, 'DOGEUSDT should be present in seed registry');
    assert.equal(doge.tier, 'QUALIFIED_TRADING');
    assert.equal(doge.stepSize, '1', 'DOGE should have integer lot step size');
    assert.equal(doge.tickSize, '0.00001');

    const sui = registry.getContract('SUIUSDT');
    assert.ok(sui, 'SUIUSDT should be present in seed registry');
    assert.equal(sui.tier, 'QUALIFIED_TRADING');
  });

  await t.test('queries symbols with tier hierarchy filtering', () => {
    const tier6Query = registry.querySymbols({ minTier: 'QUALIFIED_TRADING' });
    assert.ok(tier6Query.total >= 8, 'Should return at least 8 Tier 6 qualified symbols');
    for (const sym of tier6Query.symbols) {
      assert.equal(sym.tierLevel, 6);
    }

    const allQuery = registry.querySymbols({ minTier: 'ALL_ACTIVE' });
    assert.ok(allQuery.total >= tier6Query.total);
  });

  await t.test('supports searching symbols by base asset or contract symbol', () => {
    const ethSearch = registry.querySymbols({ search: 'ETH' });
    assert.ok(ethSearch.symbols.length > 0);
    assert.ok(ethSearch.symbols.some(s => s.symbol === 'ETHUSDT'));

    const solSearch = registry.querySymbols({ search: 'sol' });
    assert.ok(solSearch.symbols.some(s => s.symbol === 'SOLUSDT'));
  });

  await t.test('returns pool statistics accurately', () => {
    const stats = registry.getPoolStatistics();
    assert.ok(stats.totalSymbols >= 10);
    assert.ok(stats.tierCounts.QUALIFIED_TRADING >= 8);
    assert.ok(stats.lastUpdatedUtc);
  });
});
