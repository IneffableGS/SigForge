import { beforeEach, describe, expect, it } from 'vitest';

import { filterAlerts, priorityTone, type AlertEvent } from '../alerts';
import {
  bestScreenResult,
  candidateTone,
  decisionReady,
  unitProgress,
  unitTone,
  weeklyOutcomeText,
  type ResearchUnit,
  type ScreenResult,
} from '../screening';
import { parseRoute } from '../routes';
import { setLocale } from '../../i18n';

// Labels are rendered in the active UI language; these assertions pin the Simplified Chinese copy.
beforeEach(() => setLocale('zh-CN'));

const alert = (over: Partial<AlertEvent> = {}): AlertEvent => ({
  recorded_at: '2026-11-09T00:45:00+00:00',
  event_type: 'experimental_live.alert',
  entity_id: 'mainnet',
  state: 'stopped',
  human_priority: 'P0',
  policy_reason: 'experimental_live_alert_p0',
  delivered: true,
  suppressed: null,
  title: '[SigForge 紧急] 实验交易（主网）止损触发',
  body: '累计 -30.10 USDT',
  ...over,
});

describe('alerts', () => {
  it('colours P0 as an emergency and a suppressed event as muted', () => {
    expect(priorityTone(alert())).toBe('bad');
    expect(priorityTone(alert({ human_priority: 'P2' }))).toBe('ok');
    expect(priorityTone(alert({ human_priority: 'P3', delivered: false, suppressed: 'policy:x' }))).toBe('missing');
  });

  it('filters by priority and by text in the title, body or type', () => {
    const rows = [alert(), alert({ human_priority: 'P2', title: '调仓完成', body: '成交 5 笔', state: 'rebalance_done' })];
    expect(filterAlerts(rows, { priority: 'P0', query: '' }).map((r) => r.state)).toEqual(['stopped']);
    expect(filterAlerts(rows, { priority: 'all', query: '成交' }).map((r) => r.state)).toEqual(['rebalance_done']);
    expect(filterAlerts(rows, { priority: 'all', query: '' })).toHaveLength(2);
  });
});

describe('screening', () => {
  const unit = (over: Partial<ResearchUnit> = {}): ResearchUnit => ({ unit_id: 'H-FUND-4H', state: 'WAITING', ...over });

  it('shows progress only when both counts are known', () => {
    expect(unitProgress(unit({ progress: 58, required: 360 }))).toBeCloseTo(58 / 360);
    expect(unitProgress(unit({ progress: null, required: null }))).toBeNull();
    expect(unitProgress(unit({ progress: 400, required: 360 }))).toBe(1);
  });

  it('colours final verdicts and withdrawals', () => {
    expect(unitTone(unit({ state: 'FINAL', verdict: 'PASS' }))).toBe('ok');
    expect(unitTone(unit({ state: 'FINAL', verdict: 'FAIL' }))).toBe('bad');
    expect(unitTone(unit({ state: 'WITHDRAWN' }))).toBe('missing');
    expect(unitTone(unit())).toBe('warn');
  });

  it('picks the result with the highest lower bound, ignoring missing ones', () => {
    const results: ScreenResult[] = [
      { factor: 'a', scaled_net_boot_lo_bps: -3 },
      { factor: 'b', scaled_net_boot_lo_bps: 4.1 },
      { factor: 'c', scaled_net_boot_lo_bps: null },
    ];
    expect(bestScreenResult(results)?.factor).toBe('b');
    expect(bestScreenResult([{ factor: 'c', scaled_net_boot_lo_bps: null }])).toBeNull();
  });
});

describe('discovery candidates', () => {
  it('colours a pending candidate as needing a decision and closed ones as settled', () => {
    expect(candidateTone('PENDING_PREREGISTRATION')).toBe('warn');
    expect(candidateTone('PREREGISTERED')).toBe('ok');
    expect(candidateTone('LAPSED')).toBe('missing');
    expect(candidateTone('DECLINED')).toBe('missing');
  });

  it('enables a decision only when the id is typed exactly and the approver is named', () => {
    expect(decisionReady('MOM-28D-1W', 'MOM-28D-1W', 'IneffableGS')).toBe(true);
    expect(decisionReady('MOM-28D-1W', ' MOM-28D-1W ', 'IneffableGS')).toBe(true);
    expect(decisionReady('MOM-28D-1W', 'mom-28d-1w', 'IneffableGS')).toBe(false);
    expect(decisionReady('MOM-28D-1W', 'MOM-28D-1W', '  ')).toBe(false);
  });

  it('describes the last weekly run, or that none has run yet', () => {
    expect(weeklyOutcomeText(null)).toBe('尚未运行（每周日 10:00 自动运行）');
    expect(weeklyOutcomeText({ ran_at: '2026-11-08T02:00:05+00:00', outcome: 'SCREENED', screened: 10, new_candidates: ['A'] }))
      .toBe('2026-11-08 02:00 UTC：初筛 10 个因子，新增候选 1 个');
    expect(weeklyOutcomeText({ ran_at: '2026-11-15T02:00:05+00:00', outcome: 'NOTHING_DUE', reason: 'x' }))
      .toBe('2026-11-15 02:00 UTC：本季度已全部初筛，未花费试验');
    expect(weeklyOutcomeText({ ran_at: '2026-11-15T02:00:05+00:00', outcome: 'REFUSED', reason: 'panels stale' }))
      .toBe('2026-11-15 02:00 UTC：拒绝运行（panels stale）');
  });
});

describe('routes', () => {
  it('has the alerts and screening sub-workbenches', () => {
    expect(parseRoute('#/governance/alerts')).toEqual({ tab: 'governance', sub: 'alerts' });
    expect(parseRoute('#/research/screening')).toEqual({ tab: 'research', sub: 'discovery' }); // moved 2026-11-11
    expect(parseRoute('#/research/discovery')).toEqual({ tab: 'research', sub: 'discovery' });
  });
});
