import { describe, expect, it } from 'vitest';

import { accountHealth, outcomeTone, stopDistanceUsdt, streamHealth, type ExperimentalAccount } from '../experimental';
import { parseRoute } from '../routes';

const NOW = Date.parse('2026-11-05T07:00:00Z');

const account = (over: Partial<ExperimentalAccount> = {}): ExperimentalAccount => ({
  env: 'demo',
  status: { at: '2026-11-05T06:55:00Z', env: 'demo', pnl_usdt: 0.19, stop_at_usdt: -30, stopped: false, positions: [] },
  state: null,
  stop_file: false,
  last_unattended_run: null,
  account_events: null,
  commission_rates: null,
  ...over,
});

describe('accountHealth', () => {
  it('reports a running account', () => {
    expect(accountHealth(account(), NOW)).toEqual({ level: 'ok', label: '运行中' });
  });

  it('reports a stopped account before anything else', () => {
    expect(accountHealth(account({ stop_file: true }), NOW).level).toBe('bad');
  });

  it('reports a status older than an hour as stale', () => {
    const stale = account({ status: { ...account().status!, at: '2026-11-05T05:30:00Z' } });
    expect(accountHealth(stale, NOW)).toEqual({ level: 'warn', label: '状态超过 1 小时未更新' });
  });

  it('reports an account without data as missing, not as running', () => {
    expect(accountHealth(account({ status: null }), NOW)).toEqual({ level: 'missing', label: '无数据' });
  });
});

describe('streamHealth', () => {
  it('follows the daily report rule: no update for an hour means stopped', () => {
    const fresh = { connected: true, updated_at: '2026-11-05T06:59:00Z' };
    expect(streamHealth(fresh, NOW).level).toBe('ok');
    expect(streamHealth({ ...fresh, updated_at: '2026-11-05T05:00:00Z' }, NOW)).toEqual({
      level: 'bad',
      label: '已停止更新',
    });
    expect(streamHealth({ connected: false, updated_at: '2026-11-05T06:59:00Z' }, NOW).level).toBe('warn');
    expect(streamHealth(null, NOW).level).toBe('missing');
  });
});

describe('stopDistanceUsdt', () => {
  it('is the loss still allowed before the cumulative stop', () => {
    expect(stopDistanceUsdt(account().status)).toBeCloseTo(30.19);
    expect(stopDistanceUsdt(null)).toBeNull();
  });
});

describe('outcomeTone', () => {
  it('colours fills, errors and skips differently', () => {
    expect(outcomeTone('FILLED')).toBe('ok');
    expect(outcomeTone('ERROR')).toBe('bad');
    expect(outcomeTone('SKIPPED')).toBe('warn');
  });
});

describe('route', () => {
  it('has an experimental trading sub-workbench', () => {
    expect(parseRoute('#/trading/experimental')).toEqual({ tab: 'trading', sub: 'experimental' });
  });
});
