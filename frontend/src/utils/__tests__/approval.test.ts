import { describe, expect, it } from 'vitest';

import { DEFAULT_APPROVAL_TIMEOUT_S, accountStatusKey, approvalRemainingSec, paperFillBlocked, positionModeLabelKey } from '../approval';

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

describe('approvalRemainingSec', () => {
  const created = Date.parse('2026-11-10T13:00:00Z');

  it('counts down from the draft time with the backend timeout', () => {
    expect(approvalRemainingSec(created, 600, created)).toBe(600);
    expect(approvalRemainingSec(created, 600, created + 90_500)).toBe(510);
    expect(approvalRemainingSec(created, 300, created + 60_000)).toBe(240);
  });

  it('never goes below zero', () => {
    expect(approvalRemainingSec(created, 600, created + 700_000)).toBe(0);
  });

  it('falls back to the default timeout when the backend gives none', () => {
    expect(approvalRemainingSec(created, null, created)).toBe(DEFAULT_APPROVAL_TIMEOUT_S);
  });

  it('starts a new draft at the full timeout (each draft has its own clock)', () => {
    const later = created + 400_000;
    expect(approvalRemainingSec(later, 600, later)).toBe(600);
  });
});

describe('paperFillBlocked', () => {
  it('blocks demo and paper approvals when the paper account has no quote source', () => {
    expect(paperFillBlocked('demo', false)).toBe(true);
    expect(paperFillBlocked('paper', false)).toBe(true);
  });

  it('does not block before the paper state is read, or when quotes exist', () => {
    expect(paperFillBlocked('demo', null)).toBe(false);
    expect(paperFillBlocked('demo', true)).toBe(false);
  });

  it('leaves mainnet to its own rule (the browser never sends mainnet orders)', () => {
    expect(paperFillBlocked('mainnet', false)).toBe(false);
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
