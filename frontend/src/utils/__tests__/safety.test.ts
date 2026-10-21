import { describe, it, expect } from 'vitest';
import {
  mapSafetyStatus,
  opensBlocked,
  MAINNET_EXTERNAL_ONLY,
  PROMOTION_EXTERNAL_ONLY,
  type KillSwitchStatus,
} from '../safety';

const base: KillSwitchStatus = {
  state: 'normal',
  kill_switch: false,
  kill_armed: false,
  opens_allowed: true,
  promotion_locked: false,
  last_reason: '',
  last_source: '',
};

describe('mapSafetyStatus', () => {
  it('null -> UNKNOWN', () => expect(mapSafetyStatus(null)).toBe('UNKNOWN'));
  it('normal -> NORMAL', () => expect(mapSafetyStatus(base)).toBe('NORMAL'));
  it('normal with kill_switch -> HALTED', () =>
    expect(mapSafetyStatus({ ...base, kill_switch: true })).toBe('HALTED'));
  it('halted/emergency -> HALTED', () => {
    expect(mapSafetyStatus({ ...base, state: 'halted' })).toBe('HALTED');
    expect(mapSafetyStatus({ ...base, state: 'emergency' })).toBe('HALTED');
  });
  it('reducing/recovery -> DEGRADED', () => {
    expect(mapSafetyStatus({ ...base, state: 'reducing' })).toBe('DEGRADED');
    expect(mapSafetyStatus({ ...base, state: 'recovery' })).toBe('DEGRADED');
  });
  it('unknown state -> UNKNOWN', () =>
    expect(mapSafetyStatus({ ...base, state: 'weird' })).toBe('UNKNOWN'));
});

describe('opensBlocked', () => {
  it('only NORMAL allows opens', () => {
    expect(opensBlocked('NORMAL')).toBe(false);
    expect(opensBlocked('DEGRADED')).toBe(true);
    expect(opensBlocked('HALTED')).toBe(true);
    expect(opensBlocked('UNKNOWN')).toBe(true);
  });
});

describe('refusal copy', () => {
  it('is exact', () => {
    expect(MAINNET_EXTERNAL_ONLY).toBe(
      '主网下单只能经后端 POST /trade（API key + D7 授权 + HITL；CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。',
    );
    expect(PROMOTION_EXTERNAL_ONLY).toBe('前端不执行晋级：晋级须经 sf alpha-lifecycle 门禁与人工批准。');
  });
});
