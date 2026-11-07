import { beforeEach, describe, expect, it } from 'vitest';

import {
  accountHealth,
  eventStatusLabel,
  exitModeLabel,
  exitState,
  levelMovePct,
  outcomeTone,
  routeHealth,
  stopDistanceUsdt,
  streamHealth,
  verdictLabel,
  type ExperimentalAccount,
} from '../experimental';
import { parseRoute } from '../routes';
import { setLocale } from '../../i18n';

// Labels are rendered in the active UI language; these assertions pin the Simplified Chinese copy.
beforeEach(() => setLocale('zh-CN'));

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

describe('strategy and exit views (CHG-2026-11-050)', () => {
  it('names how an exit level stands and how it is carried out', () => {
    expect(exitState('open')).toEqual({ level: 'ok', label: '挂单中' });
    expect(exitState('stop')).toEqual({ level: 'bad', label: '已止损' });
    expect(exitState('take')).toEqual({ level: 'ok', label: '已止盈' });
    expect(exitState('closed').level).toBe('warn');
    expect(exitModeLabel('exchange')).toBe('交易所条件单');
    expect(exitModeLabel('monitor')).toBe('监控执行');
  });

  it('distance to a level is the percent move still needed from the entry', () => {
    expect(levelMovePct(5, 6)).toBeCloseTo(20);
    expect(levelMovePct(5, 4)).toBeCloseTo(-20);
    expect(levelMovePct(null, 4)).toBeNull();
  });

  it('judges the routes by the share of failed monitor runs', () => {
    expect(routeHealth({ runs: 0, failed_runs: 0, direct_ok: 0, direct_fail: 0, fallback_ok: 0, fallback_fail: 0 }).level).toBe('missing');
    expect(routeHealth({ runs: 100, failed_runs: 0, direct_ok: 300, direct_fail: 0, fallback_ok: 0, fallback_fail: 0 }).level).toBe('ok');
    expect(routeHealth({ runs: 100, failed_runs: 5, direct_ok: 200, direct_fail: 100, fallback_ok: 90, fallback_fail: 10 }).level).toBe('warn');
    const bad = routeHealth({ runs: 100, failed_runs: 20, direct_ok: 10, direct_fail: 290, fallback_ok: 80, fallback_fail: 200 });
    expect(bad.level).toBe('bad');
    expect(bad.label).toContain('20 / 100');
  });

  it('labels the S4 event states and the ladder verdicts in Chinese', () => {
    expect(eventStatusLabel('PENDING')).toBe('待入场');
    expect(eventStatusLabel('GONE')).toBe('被交易所平掉');
    expect(eventStatusLabel('WHATEVER')).toBe('WHATEVER');
    expect(verdictLabel('PROMOTABLE')).toBe('可进级');
    expect(verdictLabel(undefined)).toBe('--');
  });
});
