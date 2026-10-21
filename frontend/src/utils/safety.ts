import type { SafetyState } from '../types';

export interface KillSwitchStatus {
  state: string;
  kill_switch: boolean;
  kill_armed: boolean;
  opens_allowed: boolean;
  promotion_locked: boolean;
  last_reason: string;
  last_source: string;
}

/** Fail-closed mapping of backend kill switch status to a UI safety state. */
export function mapSafetyStatus(status: KillSwitchStatus | null): SafetyState {
  if (!status) return 'UNKNOWN';
  if (status.kill_switch) return 'HALTED';
  switch (status.state) {
    case 'normal':
      return 'NORMAL';
    case 'halted':
    case 'emergency':
      return 'HALTED';
    case 'reducing':
    case 'recovery':
      return 'DEGRADED';
    default:
      return 'UNKNOWN';
  }
}

export function opensBlocked(state: SafetyState): boolean {
  return state !== 'NORMAL';
}

export const MAINNET_EXTERNAL_ONLY =
  '主网下单只能经后端 POST /trade（API key + D7 授权 + HITL；CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。';

export const PROMOTION_EXTERNAL_ONLY = '前端不执行晋级：晋级须经 sf alpha-lifecycle 门禁与人工批准。';
