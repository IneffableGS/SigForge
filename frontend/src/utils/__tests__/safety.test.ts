import { describe, it, expect } from 'vitest';
import {
  interpretKillSwitchResponse,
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

describe('interpretKillSwitchResponse', () => {
  it('accepts 2xx with ok:true', () => {
    expect(interpretKillSwitchResponse(200, { ok: true })).toEqual({ ok: true });
  });
  it('reports a 200 ok:false refusal', () => {
    expect(interpretKillSwitchResponse(200, { ok: false, message: 'truth_not_verified' })).toEqual({
      ok: false,
      error: '200 truth_not_verified',
    });
  });
  it('reports 401 detail', () => {
    expect(interpretKillSwitchResponse(401, { detail: 'Unauthorized' })).toEqual({ ok: false, error: '401 Unauthorized' });
  });
  it('reports 422 detail', () => {
    expect(interpretKillSwitchResponse(422, { detail: 'KILL_SWITCH_RESUME_REJECTED: bad' }).error).toBe(
      '422 KILL_SWITCH_RESUME_REJECTED: bad',
    );
  });
  it('stringifies non-string detail', () => {
    expect(interpretKillSwitchResponse(422, { detail: [{ a: 1 }] }).error).toBe('422 [{"a":1}]');
  });
  it('treats non-object body as refusal', () => {
    expect(interpretKillSwitchResponse(200, null)).toEqual({ ok: false, error: '200 rejected' });
    expect(interpretKillSwitchResponse(500, 'x', 'Server Error')).toEqual({ ok: false, error: '500 Server Error' });
  });
});

describe('refusal copy', () => {
  it('is exact', () => {
    expect(MAINNET_EXTERNAL_ONLY).toBe(
      '主网下单只能经后端 POST /trade（API key + 生产执行授权 + HITL；CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。',
    );
    expect(PROMOTION_EXTERNAL_ONLY).toBe('前端不执行晋级：晋级须经 sf alpha-lifecycle 门禁与人工批准。');
  });
});
