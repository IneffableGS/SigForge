import { describe, expect, it } from 'vitest';
import { councilSymbolOptions, toCouncilSymbol } from '../councilSymbols';

// Shapes of real backend rows: GET /api/binance/symbols items and universe-scan results.
const BTC = { symbol: 'BTCUSDT', status: 'TRADING', contractType: 'PERPETUAL', isDelistedOrSuspended: false };
const ETH = { symbol: 'ETHUSDT', status: 'TRADING', contractType: 'PERPETUAL', isDelistedOrSuspended: false };
const SOL = { symbol: 'SOLUSDT', status: 'TRADING', contractType: 'PERPETUAL', isDelistedOrSuspended: false };

describe('toCouncilSymbol', () => {
  it('normalises the backend and UI spellings to BASE/USDT', () => {
    expect(toCouncilSymbol('BTCUSDT')).toBe('BTC/USDT');
    expect(toCouncilSymbol('btc/usdt')).toBe('BTC/USDT');
    expect(toCouncilSymbol('1000PEPEUSDT')).toBe('1000PEPE/USDT');
    expect(toCouncilSymbol('ETH/USDT:USDT')).toBe('ETH/USDT');
  });

  it('rejects what is not a USDT pair', () => {
    expect(toCouncilSymbol('BTCUSDC')).toBeNull();
    expect(toCouncilSymbol('USDT')).toBeNull();
    expect(toCouncilSymbol('')).toBeNull();
    expect(toCouncilSymbol(null)).toBeNull();
    expect(toCouncilSymbol(42)).toBeNull();
  });
});

describe('councilSymbolOptions', () => {
  it('puts the scan rows first, in scan order, and drops them from the listed group', () => {
    const opts = councilSymbolOptions([{ symbol: 'ETHUSDT' }, { symbol: 'BTCUSDT' }], [BTC, ETH, SOL]);
    expect(opts.scanned).toEqual(['ETH/USDT', 'BTC/USDT']);
    expect(opts.listed).toEqual(['SOL/USDT']);
  });

  it('keeps only tradable perpetuals from the backend list', () => {
    const opts = councilSymbolOptions(null, [
      BTC,
      { ...ETH, status: 'SETTLING' },
      { ...SOL, isDelistedOrSuspended: true },
      { symbol: 'BTCUSDT_261225', status: 'TRADING', contractType: 'CURRENT_QUARTER' },
    ]);
    expect(opts.listed).toEqual(['BTC/USDT']);
  });

  it('offers nothing without backend data (no hard-coded fallback list)', () => {
    expect(councilSymbolOptions(undefined, undefined)).toEqual({ scanned: [], listed: [] });
    expect(councilSymbolOptions([], [])).toEqual({ scanned: [], listed: [] });
  });
});
