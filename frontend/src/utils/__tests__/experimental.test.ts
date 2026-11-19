import { beforeEach, describe, expect, it } from 'vitest';

import {
  accountHealth,
  killSwitchHealth,
  eventStatusLabel,
  exitModeLabel,
  exitState,
  levelMovePct,
  outcomeTone,
  planBook,
  planOrders,
  routeHealth,
  runError,
  runNote,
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

describe('killSwitchHealth (CHG-2026-11-064)', () => {
  const reading = (state: 'normal' | 'stopped' | 'unreadable', detail = 'state halted') =>
    account({ status: { ...account().status!, kill_switch: { state, detail, store: 'D:/SigForge/data/soak_demo/sigforge.db',
                                                              read_at: '2026-11-05T06:55:00Z' } } });

  it('shows what the trader last read from the backend Kill Switch', () => {
    expect(killSwitchHealth(reading('normal', 'normal'))).toEqual({ level: 'ok', label: '正常：实验交易器照常开新仓' });
    expect(killSwitchHealth(reading('stopped'))).toEqual({ level: 'bad', label: '停止中：不开新仓，平仓照常（state halted）' });
    expect(killSwitchHealth(reading('unreadable', 'store missing'))).toEqual({
      level: 'bad', label: '读不到：按停止处理，不开新仓（store missing）' });
  });

  it('turns a running account into a warning while the Kill Switch stops its new risk', () => {
    expect(accountHealth(reading('stopped'), NOW)).toEqual({ level: 'warn', label: '运行中，Kill Switch 停开新仓' });
    expect(accountHealth(reading('unreadable'), NOW)).toEqual({ level: 'warn', label: '运行中，Kill Switch 停开新仓' });
    expect(accountHealth(reading('normal', 'normal'), NOW)).toEqual({ level: 'ok', label: '运行中' });
    expect(accountHealth({ ...reading('stopped'), stop_file: true }, NOW).level).toBe('bad');  // STOP still wins
  });

  it('has no reading before the monitor wrote one', () => {
    expect(killSwitchHealth(account())).toEqual({ level: 'missing', label: '无读数' });
    expect(killSwitchHealth(account({ status: null }))).toEqual({ level: 'missing', label: '无读数' });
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
  it('routes legacy incubation run URLs onto the unified incubation suite under models/strategies', () => {
    expect(parseRoute('#/models/runs')).toEqual({ tab: 'models', sub: 'strategies' });
    expect(parseRoute('#/trading/experimental')).toEqual({ tab: 'models', sub: 'strategies' });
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
    expect(verdictLabel('PROMOTABLE')).toBe('实盘就绪');
    expect(verdictLabel(undefined)).toBe('--');
  });
});

describe('unattended run details', () => {
  it('finds the orders of one plan in the ledger rows, oldest first', () => {
    const rows = [
      { client_order_id: 'sfx-202611090211-1' },
      { client_order_id: 'sfx-202611051701-0' },
      { client_order_id: 'sfx-202611090211-0' },
    ];
    expect(planOrders(rows, '202611090211').map((o) => o.client_order_id)).toEqual([
      'sfx-202611090211-0',
      'sfx-202611090211-1',
    ]);
    expect(planOrders(rows, null)).toEqual([]);
  });

  it('puts the trader notes in the UI language and keeps unknown ones as written', () => {
    expect(runNote('ENAUSDT: 4.57 USDT below the 5 USDT minimum order, skipped')).toEqual({
      symbol: 'ENAUSDT',
      text: '调整金额 4.57 USDT 低于最小下单额 5 USDT，跳过',
    });
    expect(runNote('NEARUSDT: +0.297470 rounds below the venue step, skipped').text).toBe(
      '调整数量 +0.297470 低于交易所最小步长，跳过',
    );
    expect(runNote('PUMPUSDT: venue status SETTLING, no new risk').text).toBe('合约状态为 SETTLING，不开新仓');
    expect(runNote('XUSDT: something new')).toEqual({ symbol: 'XUSDT', text: 'something new' });
  });

  it('splits a run error into its refusal code and message', () => {
    expect(runError('ExperimentalLiveError: BOOK_EMPTY: no book targets')).toEqual({
      code: 'BOOK_EMPTY',
      message: 'no book targets',
    });
    expect(runError('boom')).toEqual({ code: null, message: 'boom' });
  });
});

describe('planBook', () => {
  it('lists every contract of the plan with its target, its orders and why nothing was sent', () => {
    const rows = planBook({
      plan_id: '202611090211',
      created_at: null,
      expires_at: null,
      opens: [],
      targets_usdt: { BNBUSDT: 16.2, TRXUSDT: 14.1, ZECUSDT: -7.0, SOLUSDT: 14.8 },
      orders: [
        { symbol: 'BNBUSDT', side: 'SELL', quantity: '0.01', notional_usdt: 6.9, purpose: 'reduce' },
        { symbol: 'ETHUSDT', side: 'SELL', quantity: '0.014', notional_usdt: 30.0, purpose: 'reduce' },
      ],
      notes: ['ZECUSDT: 4.94 USDT below the 5 USDT minimum order, skipped'],
    });
    expect(rows.map((r) => [r.symbol, r.status])).toEqual([
      ['BNBUSDT', 'ordered'],
      ['SOLUSDT', 'unchanged'],
      ['TRXUSDT', 'unchanged'],
      ['ZECUSDT', 'skipped'],
      ['ETHUSDT', 'closed'],
    ]);
    expect(rows.find((r) => r.symbol === 'ETHUSDT')?.target).toBe(0);
    expect(rows.find((r) => r.symbol === 'ZECUSDT')?.note).toBe('调整金额 4.94 USDT 低于最小下单额 5 USDT，跳过');
  });
});
