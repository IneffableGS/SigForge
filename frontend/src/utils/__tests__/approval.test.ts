import { describe, expect, it } from 'vitest';

import { accountStatusKey, positionModeLabelKey } from '../approval';

describe('accountStatusKey', () => {
  const base = { connected: true, authenticated: false, hasApiKey: true } as const;

  it('says authenticated only for an authenticated account', () => {
    expect(accountStatusKey({ ...base, authenticated: true })).toBe('execAccount.authenticated');
  });

  it('says unconfigured only when no key is configured', () => {
    expect(accountStatusKey(null)).toBe('execAccount.unconfigured');
    expect(accountStatusKey({ ...base, connected: false, hasApiKey: false })).toBe('execAccount.unconfigured');
  });

  it('names -2015 only when Binance returned it', () => {
    expect(accountStatusKey({ ...base, authError: { code: -2015 } })).toBe('execAccount.authRequired');
    expect(accountStatusKey({ ...base, authError: { code: -1022 } })).toBe('execAccount.unauthed');
  });

  it('reads a configured key that could not reach Binance as a failed connection, not as unconfigured', () => {
    expect(accountStatusKey({ ...base, connected: false })).toBe('execAccount.unreachable');
  });
});

describe('positionModeLabelKey', () => {
  it('names the mode only when the backend read it', () => {
    expect(positionModeLabelKey('HEDGE')).toBe('execAccount.hedge');
    expect(positionModeLabelKey('ONE_WAY')).toBe('execAccount.oneWay');
    expect(positionModeLabelKey(null)).toBe('execAccount.modeUnknown');
    expect(positionModeLabelKey(undefined)).toBe('execAccount.modeUnknown');
  });
});
