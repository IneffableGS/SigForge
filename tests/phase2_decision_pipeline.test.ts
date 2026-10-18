/**
 * Phase 2 Tests: Real L1-L4 Decision Pipeline & Regime Adaptation
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import { BinanceService } from '../src/server/services/BinanceService.js';
import { BinanceMetadataRegistry } from '../src/server/services/BinanceMetadataRegistry.js';
import { DecisionPipelineService } from '../src/server/services/DecisionPipelineService.js';

test('Phase 2: DecisionPipelineService (L1 to L4 Cognition Engine)', async (t) => {
  const binanceService = new BinanceService();
  const metadataRegistry = new BinanceMetadataRegistry();
  const pipeline = new DecisionPipelineService(binanceService, metadataRegistry);

  await t.test('computes deterministic technical indicators and regime on BTCUSDT', async () => {
    const analysis = await pipeline.analyzeSymbol('BTCUSDT', '1h', 10000);

    assert.equal(analysis.symbol, 'BTCUSDT');
    assert.ok(analysis.indicators.currentPrice > 0);
    assert.ok(analysis.indicators.ema9 > 0);
    assert.ok(analysis.indicators.ema21 > 0);
    assert.ok(analysis.indicators.ema50 > 0);
    assert.ok(analysis.indicators.rsi14 >= 0 && analysis.indicators.rsi14 <= 100);
    assert.ok(analysis.indicators.atr14 > 0);
    assert.ok(analysis.indicators.volatilityPercentile >= 0 && analysis.indicators.volatilityPercentile <= 100);
    
    // Check regime
    assert.ok([
      'TRENDING_BULLISH',
      'TRENDING_BEARISH',
      'HIGH_VOLATILITY_EXPANSION',
      'LOW_VOLATILITY_RANGE',
      'FUNDING_ARBITRAGE',
    ].includes(analysis.regime));
    assert.ok(analysis.regimeExplanation.length > 0);
  });

  await t.test('generates 4 quantitative seats with dynamic regime weights summing to ~1.0', async () => {
    const analysis = await pipeline.analyzeSymbol('ETHUSDT', '1h', 10000);

    assert.equal(analysis.seats.length, 4);
    const weightSum = analysis.seats.reduce((acc, s) => acc + s.weight, 0);
    assert.ok(Math.abs(weightSum - 1.0) <= 0.05, `Weight sum ${weightSum} should be ~1.0`);

    for (const seat of analysis.seats) {
      assert.ok(seat.score >= -1.0 && seat.score <= 1.0);
      assert.ok(seat.confidence >= 0.0 && seat.confidence <= 1.0);
      assert.ok(['LONG', 'SHORT', 'NEUTRAL'].includes(seat.direction));
      assert.ok(seat.rationale.length > 0);
    }
  });

  await t.test('enforces strict DecimalPrecisionEngine snapping when generating execution intent', async () => {
    const analysis = await pipeline.analyzeSymbol('DOGEUSDT', '1h', 10000);

    if (analysis.executionIntent) {
      const intent = analysis.executionIntent;
      assert.equal(intent.symbol, 'DOGEUSDT');
      assert.ok(intent.quantity > 0);
      assert.equal(intent.stepSize, '1', 'DOGE stepSize should be 1');
      assert.ok(intent.tickSize === '0.00001' || intent.tickSize === '0.000010');
      
      // DOGE quantity must be an integer (stepSize = 1)
      assert.equal(intent.quantity, Math.floor(intent.quantity), 'DOGE quantity must be integer');
      assert.ok(intent.notionalUsdt >= 5.0, 'Notional must satisfy >= $5.00 min notional');
      assert.ok(intent.stopLossPrice > 0);
      assert.ok(intent.takeProfitPrice > 0);
    }
  });
});
