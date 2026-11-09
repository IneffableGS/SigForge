export type AuthStatus = 'VALID' | 'EXHAUSTED' | 'REVOKED' | 'EXPIRED' | 'NOT_YET_EFFECTIVE' | 'INVALID' | 'UNCONFIRMED';

const intOrNull = (v: unknown): number | null => (typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null);

/**
 * Authorization records may come in the bridge's or the master's field names. The status is the
 * backend's derived ``state`` (VALID / EXPIRED / NOT_YET_EFFECTIVE / REVOKED / INVALID:...) plus
 * the attempt ledger: VALID only while consumed attempts are known and below the cap. A record
 * the backend has not reported yet (just issued here) is UNCONFIRMED, never assumed valid.
 */
export function authView(a: any) {
  const id: string = a?.authorization_id ?? '';
  const revoked: boolean = a?.is_revoked === true || a?.status === 'REVOKED';
  const validUntil: string | null = a?.valid_until_utc ?? a?.valid_until ?? null;
  const maxNotional = Number(a?.maximum_notional_usdt ?? a?.maximum_notional);
  const maxLeverage = Number(a?.maximum_leverage ?? a?.risk_scope?.maximum_leverage);
  const state: string | null = typeof a?.state === 'string' ? a.state : null;
  const attemptsConsumed = intOrNull(a?.attempts_consumed);
  const attemptCap = intOrNull(a?.attempt_cap);
  let status: AuthStatus;
  if (revoked || state === 'REVOKED') status = 'REVOKED';
  else if (state === null) status = 'UNCONFIRMED';
  else if (state.startsWith('INVALID')) status = 'INVALID';
  else if (state === 'EXPIRED' || state === 'NOT_YET_EFFECTIVE') status = state;
  else if (state !== 'VALID' || attemptsConsumed === null || attemptCap === null) status = 'UNCONFIRMED';
  else status = attemptsConsumed >= attemptCap ? 'EXHAUSTED' : 'VALID';
  return {
    id,
    symbol: String(a?.symbol ?? ''),
    approvedBy: String(a?.approved_by ?? ''),
    revoked: status === 'REVOKED',
    validUntil,
    status,
    stateDetail: state,
    usable: status === 'VALID',
    maxNotional: Number.isFinite(maxNotional) ? maxNotional : null,
    maxLeverage: Number.isFinite(maxLeverage) ? maxLeverage : null,
    attemptsConsumed,
    attemptCap,
  };
}
