import { describe, expect, it } from 'vitest';

import {
  BOT_CAPABILITIES,
  automationLoop,
  ladderCriteria,
  stopMechanisms,
  strategyState,
  type DeskAccount,
  type StrategyDetail,
} from '../strategyDesk';
import type { StrategiesView } from '../experimental';

const NOW = Date.parse('2026-11-10T12:30:00Z');

const account = (over: Partial<DeskAccount> = {}): DeskAccount => ({
  env: 'mainnet',
  status: { at: '2026-11-10T12:28:53Z', env: 'mainnet', pnl_usdt: -4.29, stop_at_usdt: -30, stopped: false, positions: [] },
  state: null,
  stop_file: false,
  stop_unattended_file: false,
  stop_s4_file: false,
  monitor_health: { consecutive_failures: 0, last_ok_at: '2026-11-10T12:28:53Z' },
  last_unattended_run: { at: '2026-11-09T02:11:29Z', result: 'OK', orders: 7, executed: 7 },
  account_events: { connected: true, updated_at: '2026-11-10T12:29:00Z' },
  commission_rates: null,
  ...over,
});

const s1: StrategyDetail = {
  id: 'S1',
  rule: 'H-LOWVOL-1W',
  tier: 1,
  equity_usdt: 120,
  stop_usdt: 30,
  active_from: null,
  active: true,
  kind: 'weekly_book',
  environments: ['demo', 'mainnet'],
  exits: { environments: ['demo', 'mainnet'], legs: 'short', stop_sigma: 2, take_sigma: 2, exchange_environments: ['mainnet'] },
  virtual: { cum_pnl_usdt: 0, stopped: false, last_at: '2026-11-09T02:11:29Z', gross_usdt: 96.6 },
  ladder: { verdict: 'OBSERVING', criteria: { weeks: false, operations: false, cost: true, returns: false } },
};
const s4: StrategyDetail = {
  ...s1,
  id: 'S4',
  rule: 'S4-NEWPERP-FADE',
  kind: 'event',
  environments: ['mainnet'],
  exits: null,
  virtual: null,
  ladder: { verdict: 'OBSERVING', criteria: { weeks: false, events: false, operations: true, returns: false } },
};
const s2: StrategyDetail = { ...s1, id: 'S2', rule: 'S2-TSMOM-VT-1W', active: false, active_from: '2026-11-16', exits: null, virtual: null, ladder: null };

const view = (over: Partial<StrategiesView> = {}): StrategiesView => ({
  strategies: [s1, s2, s4],
  exits: { set_at: '2026-11-09T02:11:29Z', levels: [], orders_failed: {} },
  s4: { events: [], stopped: false, last_run: { at: '2026-11-10T01:15:31Z', result: 'OK' } },
  routes: { runs: 288, failed_runs: 19, direct_ok: 1, direct_fail: 0, fallback_ok: 0, fallback_fail: 0, last: { at: '2026-11-10T12:28:53Z', result: 'ok' } },
  ...over,
});

describe('strategyState', () => {
  it('reads a strategy the scope declares for today, with nothing stopping it, as in force', () => {
    expect(strategyState(s1, account())).toEqual({ state: 'in_force', level: 'ok' });
  });

  it('reads a strategy that starts later as scheduled, never as running', () => {
    expect(strategyState(s2, account())).toEqual({ state: 'scheduled', level: 'missing' });
  });

  it('lets the account STOP file and the cumulative stop override every strategy', () => {
    expect(strategyState(s1, account({ stop_file: true })).state).toBe('account_stopped');
    expect(strategyState(s1, account({ status: { ...account().status!, stopped: true } })).state).toBe('account_stopped');
  });

  it('reads a strategy zeroed by its own stop line, and S4 under STOP_S4, as stopped', () => {
    expect(strategyState({ ...s1, virtual: { ...s1.virtual!, stopped: true } }, account()).state).toBe('strategy_stopped');
    expect(strategyState(s4, account({ stop_s4_file: true })).state).toBe('strategy_stopped');
    expect(strategyState(s1, account({ stop_s4_file: true })).state).toBe('in_force');
  });
});

describe('ladderCriteria', () => {
  it('lists the reported conditions in a fixed order and leaves absent ones out', () => {
    expect(ladderCriteria(s1.ladder)).toEqual([
      { key: 'weeks', met: false },
      { key: 'operations', met: false },
      { key: 'cost', met: true },
      { key: 'returns', met: false },
    ]);
    expect(ladderCriteria(s4.ladder).map(c => c.key)).toEqual(['weeks', 'events', 'operations', 'returns']);
    expect(ladderCriteria(null)).toEqual([]);
  });
});

describe('automationLoop', () => {
  it('takes each step time from what the trader wrote', () => {
    const steps = Object.fromEntries(automationLoop('mainnet', account(), view()).map(s => [s.id, s]));
    expect(steps.rebalance).toMatchObject({ lastAt: '2026-11-09T02:11:29Z', result: 'OK', applies: true });
    expect(steps.exits).toMatchObject({ lastAt: '2026-11-09T02:11:29Z', applies: true });
    expect(steps.monitor).toMatchObject({ lastAt: '2026-11-10T12:28:53Z', result: 'ok' });
    expect(steps.event).toMatchObject({ lastAt: '2026-11-10T01:15:31Z', result: 'OK', applies: true });
    expect(steps.fills.lastAt).toBe('2026-11-10T12:29:00Z');
    expect(steps.ladder.lastAt).toBeNull();
    const withLadder = automationLoop('mainnet', account(), { ...view(), ladder_generated_at: '2026-11-09T02:11:29Z' });
    expect(withLadder.find(s => s.id === 'ladder')!.lastAt).toBe('2026-11-09T02:11:29Z');
  });

  it('marks the event strategy as not applying where the scope does not declare it', () => {
    const demo = view({ strategies: [s1, s2] });
    const event = automationLoop('demo', account({ env: 'demo' }), demo).find(s => s.id === 'event')!;
    expect(event).toEqual({ id: 'event', applies: false, lastAt: null, result: null });
  });

  it('leaves every time missing without data', () => {
    expect(automationLoop('demo', null, null).every(s => s.lastAt === null)).toBe(true);
  });
});

describe('stopMechanisms', () => {
  const scope = { consecutive_failure_limit: 2, expires_at: '2027-01-31T23:59:59+00:00', cumulative_stop_usdt: 30 };

  it('reads every stop with its state now', () => {
    const byId = Object.fromEntries(stopMechanisms(account(), scope, [s1, s2, s4], NOW).map(m => [m.id, m]));
    expect(byId.stop_file.engaged).toBe(false);
    expect(byId.account_stop).toEqual({ id: 'account_stop', engaged: false, value: 25.71 });
    expect(byId.strategy_stop.engaged).toBe(false);
    expect(byId.unattended_breaker).toEqual({ id: 'unattended_breaker', engaged: false, value: 2 });
    expect(byId.s4_stop.engaged).toBe(false);
    expect(byId.scope_expiry).toEqual({ id: 'scope_expiry', engaged: false, value: '2027-01-31' });
  });

  it('names the stopped strategies and shows the engaged markers', () => {
    const stopped = { ...s1, virtual: { ...s1.virtual!, stopped: true } };
    const byId = Object.fromEntries(
      stopMechanisms(account({ stop_unattended_file: true, stop_s4_file: true }), scope, [stopped, s4], NOW).map(m => [m.id, m]),
    );
    expect(byId.strategy_stop).toMatchObject({ engaged: true, value: 'S1' });
    expect(byId.unattended_breaker.engaged).toBe(true);
    expect(byId.s4_stop.engaged).toBe(true);
  });

  it('reads the backend Kill Switch the trader obeys (CHG-2026-11-064)', () => {
    const withKs = (state: 'normal' | 'stopped' | 'unreadable') => account({
      status: { ...account().status!, kill_switch: { state, detail: 'x', store: 'D:/SigForge/data/soak_demo/sigforge.db',
                                                     read_at: '2026-11-10T12:28:53Z' } },
    });
    const pick = (a: DeskAccount | null) => stopMechanisms(a, scope, [s1], NOW).find(m => m.id === 'kill_switch');
    expect(pick(withKs('normal'))).toEqual({ id: 'kill_switch', engaged: false, value: 'normal' });
    expect(pick(withKs('stopped'))).toEqual({ id: 'kill_switch', engaged: true, value: 'stopped' });
    expect(pick(withKs('unreadable'))).toEqual({ id: 'kill_switch', engaged: true, value: 'unreadable' });
    expect(pick(account())).toEqual({ id: 'kill_switch', engaged: null, value: null });  // no reading yet
  });

  it('has no reading without an account, and no S4 stop where S4 is not declared', () => {
    const byId = Object.fromEntries(stopMechanisms(null, null, [s1], NOW).map(m => [m.id, m]));
    expect(byId.stop_file.engaged).toBeNull();
    expect(byId.account_stop).toEqual({ id: 'account_stop', engaged: null, value: null });
    expect(byId.s4_stop.engaged).toBeNull();
    expect(byId.scope_expiry.engaged).toBeNull();
  });
});

describe('BOT_CAPABILITIES', () => {
  it('has unique ids and only the four statuses', () => {
    const ids = BOT_CAPABILITIES.map(r => r.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(BOT_CAPABILITIES.every(r => ['have', 'partial', 'missing', 'declined'].includes(r.status))).toBe(true);
  });
});
