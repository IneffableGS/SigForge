import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { DecimalPrecisionEngine } from '../src/server/services/DecimalPrecisionEngine.js';
import { BinanceService, DEFAULT_CANONICAL_SPECS } from '../src/server/services/BinanceService.js';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { ResearchService } from '../src/server/services/ResearchService.js';
import { SimulationService } from '../src/server/services/SimulationService.js';
import { createApiRouter } from '../src/server/routes/api.js';

describe('Phase 0: DecimalPrecisionEngine & Binance Filter Tests', () => {
  it('correctly calculates step decimals without floating point bias', () => {
    assert.equal(DecimalPrecisionEngine.getStepDecimals('0.001'), 3);
    assert.equal(DecimalPrecisionEngine.getStepDecimals('0.01'), 2);
    assert.equal(DecimalPrecisionEngine.getStepDecimals('1'), 0);
    assert.equal(DecimalPrecisionEngine.getStepDecimals('0.00001'), 5);
    assert.equal(DecimalPrecisionEngine.getStepDecimals('100'), 0);
  });

  it('snaps order quantities strictly DOWNWARD (Floor) to avoid margin over-allocation', () => {
    // BTC: stepSize = 0.001
    const resBtc = DecimalPrecisionEngine.snapQuantity(0.05499, '0.001', '0.001', '1000');
    assert.equal(resBtc.valid, true);
    assert.equal(resBtc.quantityStr, '0.054');
    assert.equal(resBtc.quantityNum, 0.054);

    // SOL: stepSize = 0.01
    const resSol = DecimalPrecisionEngine.snapQuantity(4.999, '0.01', '0.01', '10000');
    assert.equal(resSol.valid, true);
    assert.equal(resSol.quantityStr, '4.99');
    assert.equal(resSol.quantityNum, 4.99);

    // DOGE: stepSize = 1 (Integer contracts)
    const resDoge = DecimalPrecisionEngine.snapQuantity(1249.999, '1', '1', '10000000');
    assert.equal(resDoge.valid, true);
    assert.equal(resDoge.quantityStr, '1249');
    assert.equal(resDoge.quantityNum, 1249);

    // PEPE: stepSize = 100
    const resPepe = DecimalPrecisionEngine.snapQuantity(12590, '100', '100', '100000000');
    assert.equal(resPepe.valid, true);
    assert.equal(resPepe.quantityStr, '12500');
    assert.equal(resPepe.quantityNum, 12500);
  });

  it('rejects order quantities that are below minQty', () => {
    const res = DecimalPrecisionEngine.snapQuantity(0.0005, '0.001', '0.001', '1000');
    assert.equal(res.valid, false);
    assert.match(res.reason || '', /below minimum allowed/);
  });

  it('rejects order quantities that exceed maxQty', () => {
    const res = DecimalPrecisionEngine.snapQuantity(1500, '0.001', '0.001', '1000');
    assert.equal(res.valid, false);
    assert.match(res.reason || '', /exceeds maximum allowed/);
  });

  it('snaps prices directionally to tickSize (BUY floors, SELL ceils)', () => {
    // BTC: tickSize = 0.10
    const buyBtc = DecimalPrecisionEngine.snapPrice(65432.18, '0.10', 'BUY');
    assert.equal(buyBtc.valid, true);
    assert.equal(buyBtc.priceStr, '65432.10');

    const sellBtc = DecimalPrecisionEngine.snapPrice(65432.12, '0.10', 'SELL');
    assert.equal(sellBtc.valid, true);
    assert.equal(sellBtc.priceStr, '65432.20');

    // SOL: tickSize = 0.01
    const buySol = DecimalPrecisionEngine.snapPrice(104.958, '0.01', 'BUY');
    assert.equal(buySol.valid, true);
    assert.equal(buySol.priceStr, '104.95');

    // DOGE: tickSize = 0.00001
    const buyDoge = DecimalPrecisionEngine.snapPrice(0.080456, '0.00001', 'BUY');
    assert.equal(buyDoge.valid, true);
    assert.equal(buyDoge.priceStr, '0.08045');
  });

  it('never outputs scientific notation for small decimal quantities', () => {
    const res = DecimalPrecisionEngine.snapQuantity(0.00000018, '0.0000001', '0.0000001', '1000');
    assert.equal(res.valid, true);
    assert.equal(res.quantityStr, '0.0000001');
    assert.equal(res.quantityStr.includes('e'), false);
  });

  it('validates MIN_NOTIONAL filter thresholds correctly', () => {
    // 60,000 * 0.00005 = 3.00 USDT < 5.00 USDT -> REJECT
    const failCheck = DecimalPrecisionEngine.checkMinNotional(60000, 0.00005, '5.00');
    assert.equal(failCheck.passed, false);
    assert.match(failCheck.error || '', /below minimum required/);

    // 60,000 * 0.001 = 60.00 USDT >= 5.00 USDT -> PASS
    const passCheck = DecimalPrecisionEngine.checkMinNotional(60000, 0.001, '5.00');
    assert.equal(passCheck.passed, true);
    assert.equal(passCheck.notionalStr, '60.00');
  });

  it('eliminates IEEE-754 binary floating point addition errors in notional', () => {
    const rawVal = 0.1 + 0.2; // in JS: 0.30000000000000004
    const res = DecimalPrecisionEngine.snapQuantity(rawVal, '0.1', '0.1', '100');
    assert.equal(res.valid, true);
    assert.equal(res.quantityStr, '0.3');
  });
});

describe('Phase 0: BinanceService Contract Specification & Pre-Flight Integration', () => {
  it('loads canonical specifications for major Binance Futures contracts', async () => {
    const service = new BinanceService();
    const btcSpec = await service.getContractSpec('BTCUSDT');
    assert.equal(btcSpec.symbol, 'BTCUSDT');
    assert.equal(btcSpec.tickSize, '0.10');
    assert.equal(btcSpec.stepSize, '0.001');
    assert.equal(btcSpec.minNotional, '5.00');

    const dogeSpec = await service.getContractSpec('DOGE/USDT');
    assert.equal(dogeSpec.symbol, 'DOGEUSDT');
    assert.equal(dogeSpec.stepSize, '1');
    assert.equal(dogeSpec.tickSize, '0.00001');

    const pepeSpec = await service.getContractSpec('PEPEUSDT');
    assert.equal(pepeSpec.symbol, 'PEPEUSDT');
    assert.equal(pepeSpec.stepSize, '100');
    assert.equal(pepeSpec.tickSize, '0.0000001');
  });

  it('intercepts and rejects orders with quantity below minQty before hitting Binance network', async () => {
    const service = new BinanceService();
    service.updateCredentials('test-api-key', 'test-api-secret');

    // Attempt to order 0.0001 BTC (minQty is 0.001)
    const result = await service.submitOrder({
      symbol: 'BTCUSDT',
      side: 'BUY',
      quantity: 0.0001,
      price: 65000,
    });

    assert.equal(result.success, false);
    assert.match(result.error || '', /Quantity Precision Error/);
  });

  it('intercepts and rejects orders with notional value below minNotional before hitting Binance network', async () => {
    const service = new BinanceService();
    service.updateCredentials('test-api-key', 'test-api-secret');

    // Attempt to order 1 DOGE at 0.08 USDT -> Notional = 0.08 USDT (< 5.00 USDT)
    const result = await service.submitOrder({
      symbol: 'DOGEUSDT',
      side: 'BUY',
      quantity: 1,
      price: 0.08,
      type: 'LIMIT',
    });

    assert.equal(result.success, false);
    assert.match(result.error || '', /Pre-flight Filter Rejected/);
  });
});
