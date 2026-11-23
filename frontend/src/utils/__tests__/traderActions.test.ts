import { describe, expect, it } from 'vitest';

import { baseSymbol, closeReady, flattenReady, parseTraderAction, venueSymbol } from '../traderActions';

describe('venueSymbol / baseSymbol', () => {
  it('turns the page symbol into the venue code and base coin name', () => {
    expect(venueSymbol('SOL/USDT')).toBe('SOLUSDT');
    expect(venueSymbol(' 1000pepe/usdt ')).toBe('1000PEPEUSDT');
    expect(baseSymbol('BTC/USDT')).toBe('BTC');
    expect(baseSymbol('SOLUSDT')).toBe('SOL');
  });
});

describe('closeReady / flattenReady', () => {
  it('arms close when the base coin name or contract symbol matches', () => {
    expect(closeReady('BTC/USDT', 'BTC')).toBe(true);
    expect(closeReady('BTC/USDT', 'btc')).toBe(true);
    expect(closeReady('SOL/USDT', 'SOL', 'IneffableGS')).toBe(true);
    expect(closeReady('SOL/USDT', 'SOLUSDT', 'IneffableGS')).toBe(true);
    expect(closeReady('SOL/USDT', 'sol/usdt')).toBe(true);
    expect(closeReady('SOL/USDT', 'ETH')).toBe(false);
    expect(closeReady('SOL/USDT', '')).toBe(false);
    expect(closeReady('SOL/USDT', 'SOLUSDT', '  ')).toBe(false);
  });

  it('arms flatten only for FLATTEN and a named operator', () => {
    expect(flattenReady('FLATTEN', 'x')).toBe(true);
    expect(flattenReady('flatten', 'x')).toBe(false);
    expect(flattenReady('FLATTEN', '')).toBe(false);
  });
});

describe('parseTraderAction', () => {
  it('reads a successful close', () => {
    const r = parseTraderAction(200, { ok: true, result: { orders: 1, acknowledged: 1, excluded: true, error: null }, detail: null });
    expect(r).toEqual({ ok: true, status: 200, detail: null, orders: 1, acknowledged: 1, excluded: true, closed: null });
  });

  it('reads a successful flatten', () => {
    expect(parseTraderAction(200, { ok: true, result: { closed: 10 } }).closed).toBe(10);
  });

  it('keeps the reason of a refusal or failure', () => {
    const refused = parseTraderAction(409, { ok: false, result: { excluded: false, orders: 0 }, detail: 'NOT_OWNED: never opened' });
    expect(refused.ok).toBe(false);
    expect(refused.detail).toBe('NOT_OWNED: never opened');
    const busy = parseTraderAction(409, { ok: false, result: { excluded: true, orders: 0 }, detail: 'TRADE_LOCK_BUSY: ...' });
    expect(busy.excluded).toBe(true);
  });

  it('reads FastAPI validation details and bare HTTP failures', () => {
    expect(parseTraderAction(422, { detail: [{ msg: 'String should have at least 1 character' }] }).detail).toBe(
      'String should have at least 1 character',
    );
    expect(parseTraderAction(422, { detail: 'CONFIRMATION_MISMATCH: retype SOLUSDT' }).detail).toContain('CONFIRMATION_MISMATCH');
    expect(parseTraderAction(401, null).detail).toBe('HTTP 401');
  });

  it('never reads a 200 without ok:true as a success', () => {
    expect(parseTraderAction(200, { ok: false, detail: 'x' }).ok).toBe(false);
  });
});
