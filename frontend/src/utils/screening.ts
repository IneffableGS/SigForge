// Research screening page (CHG-2026-11-021): index membership, preregistered units, discovery batches and
// candidate counts (GET /api/research/screening); exploratory screens are not evidence. Since CHG-2026-11-023:
// the research universe, the weekly discovery run and its candidates, which the owner preregisters or declines
// (POST /api/research/candidates/{id}/preregister | decline, API key + the typed candidate id).

import type { Level } from './experimental';

export interface ResearchUnit {
  unit_id: string;
  state: string;
  progress?: number | null;
  required?: number | null;
  projected_completion?: string | null;
  verdict?: string | null;
  amendment?: string | null;
}

export interface ScreenResult {
  factor: string;
  source?: string | null;
  direction?: string | null;
  rebalance_every?: number | null;
  status?: string | null;
  n_periods?: number | null;
  rank_ic_mean?: number | null;
  net_turnover_scaled_bps?: number | null;
  scaled_net_boot_lo_bps?: number | null;
  scaled_net_boot_hi_bps?: number | null;
  deflated_sharpe_probability?: number | null;
  rationale?: string | null;
  library_entry?: string | null;
  panel?: string | null;
  direction_rank_ic_mean?: number | null;
  leg_liquidity_usdt?: number | null;
}

export interface ScreenBatch {
  batch_id: string | null;
  file: string;
  generated_at: string | null;
  number_of_trials: number | null;
  results: ScreenResult[];
}

export function unitProgress(unit: ResearchUnit): number | null {
  const { progress, required } = unit;
  if (typeof progress !== 'number' || typeof required !== 'number' || required <= 0) return null;
  return Math.min(1, progress / required);
}

export function unitTone(unit: ResearchUnit): Level {
  if (unit.state === 'WITHDRAWN') return 'missing';
  if (unit.verdict === 'PASS') return 'ok';
  if (unit.verdict === 'FAIL') return 'bad';
  return 'warn';
}

/** The result with the highest bootstrap lower bound of the net return (null when none has one). */
export function bestScreenResult(results: ScreenResult[]): ScreenResult | null {
  const scored = results.filter((r) => typeof r.scaled_net_boot_lo_bps === 'number');
  if (!scored.length) return null;
  return scored.reduce((a, b) => ((b.scaled_net_boot_lo_bps as number) > (a.scaled_net_boot_lo_bps as number) ? b : a));
}

export const UNIT_STATE_LABEL: Record<string, string> = {
  WAITING: '前瞻评估中',
  FINAL: '已出结论',
  WITHDRAWN: '已撤回',
  'EVIDENCE MISSING': '证据不足',
};

export interface CandidateScreen {
  batch_id: string;
  passed: boolean;
  status?: string | null;
  n_periods?: number | null;
  first_ts?: string | null;
  last_ts?: string | null;
  direction_rank_ic_mean?: number | null;
  net_turnover_scaled_bps?: number | null;
  scaled_net_boot_lo_bps?: number | null;
  scaled_net_boot_hi_bps?: number | null;
  deflated_sharpe_probability?: number | null;
  number_of_trials?: number | null;
  leg_liquidity_usdt?: number | null;
}

export interface DiscoveryCandidate {
  candidate_id: string;
  factor: string | null;
  panel: string | null;
  direction: string | null;
  status: string | null;
  first_batch: string | null;
  latest: CandidateScreen | null;
  unit_id: string | null;
  preregistered_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  screens: number;
}

export interface WeeklyStatus {
  ran_at?: string | null;
  outcome?: string | null;
  reason?: string | null;
  batch_id?: string | null;
  screened?: number | null;
  new_candidates?: string[] | null;
  number_of_trials?: number | null;
}

export interface DiscoveredUnit {
  unit_id: string;
  factor: string | null;
  direction: string | null;
  forward_start: string | null;
  approved_by: string | null;
  approved_at: string | null;
}

export const CANDIDATE_STATUS_LABEL: Record<string, string> = {
  PENDING_PREREGISTRATION: '待预注册',
  PREREGISTERED: '已预注册',
  LAPSED: '已失效（复筛未通过）',
  DECLINED: '已拒绝',
};

export function candidateTone(status: string | null | undefined): Level {
  if (status === 'PENDING_PREREGISTRATION') return 'warn';
  if (status === 'PREREGISTERED') return 'ok';
  return 'missing';
}

/** The decision button is enabled only for the exact candidate id (surrounding spaces ignored) and a named approver. */
export function decisionReady(candidateId: string, typed: string, approver: string): boolean {
  return typed.trim() === candidateId && approver.trim().length > 0;
}

function utcMinute(ts: string | null | undefined): string {
  return ts ? `${ts.slice(0, 16).replace('T', ' ')} UTC` : '--';
}

export function weeklyOutcomeText(status: WeeklyStatus | null | undefined): string {
  if (!status || !status.ran_at) return '尚未运行（每周日 10:00 自动运行）';
  const at = utcMinute(status.ran_at);
  switch (status.outcome) {
    case 'SCREENED':
      return `${at}：初筛 ${status.screened ?? '--'} 个因子，新增候选 ${status.new_candidates?.length ?? 0} 个`;
    case 'NOTHING_DUE':
      return `${at}：本季度已全部初筛，未花费试验`;
    case 'REFUSED':
      return `${at}：拒绝运行（${status.reason ?? '--'}）`;
    case 'FAILED':
      return `${at}：运行失败（${status.reason ?? '--'}）`;
    default:
      return `${at}：${status.outcome ?? '--'}`;
  }
}
