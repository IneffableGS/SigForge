// Research screening page (CHG-2026-11-021): index membership, preregistered units, discovery batches and
// candidate counts (GET /api/research/screening). Read-only; exploratory screens are not evidence.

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
