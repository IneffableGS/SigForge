import type { SafetyState } from '../types';
import safetyMessages from '../i18n/messages/safety';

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

/**
 * Read the backend kill-switch status, fail-closed and bounded in time.
 *
 * Resolves to null (=> UNKNOWN, opens blocked) on a non-OK response, a rejected
 * fetch, an unparsable or non-object body, or when the fetch or its body has not
 * finished within `timeoutMs`. On timeout the signal handed to `fetcher` is
 * aborted, but the result does not depend on the fetcher honouring it: a hung
 * request can never keep a stale status alive.
 */
export async function readKillSwitchStatus(
  fetcher: (signal: AbortSignal) => Promise<Response>,
  timeoutMs: number,
): Promise<KillSwitchStatus | null> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timedOut = new Promise<null>(resolve => {
    timer = setTimeout(() => {
      controller.abort();
      resolve(null);
    }, timeoutMs);
  });
  const read = (async (): Promise<KillSwitchStatus | null> => {
    try {
      const res = await fetcher(controller.signal);
      if (!res.ok) return null;
      const body: unknown = await res.json();
      if (body === null || typeof body !== 'object' || Array.isArray(body)) return null;
      return body as KillSwitchStatus;
    } catch {
      return null;
    }
  })();
  try {
    return await Promise.race([read, timedOut]);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Interpret a kill-switch POST response. The backend answers refused
 * transitions (e.g. resume with truth_not_verified) with HTTP 200 and
 * `ok:false`, so HTTP success alone is not acceptance.
 */
export function interpretKillSwitchResponse(
  httpStatus: number,
  body: unknown,
  fallbackDetail = 'Unauthorized',
): { ok: boolean; error?: string } {
  const obj = body !== null && typeof body === 'object' ? (body as Record<string, unknown>) : null;
  if (httpStatus >= 200 && httpStatus < 300) {
    if (obj && obj.ok === true) return { ok: true };
    const msg = obj && obj.message !== undefined && obj.message !== null ? String(obj.message) : 'rejected';
    return { ok: false, error: `${httpStatus} ${msg}` };
  }
  let detail = fallbackDetail;
  if (obj && obj.detail !== undefined) {
    detail = typeof obj.detail === 'string' ? obj.detail : JSON.stringify(obj.detail);
  }
  return { ok: false, error: `${httpStatus} ${detail}` };
}

export function opensBlocked(state: SafetyState): boolean {
  return state !== 'NORMAL';
}

// Canonical (zh-CN) wording; views render the active-language text via t('safety.*').
export const MAINNET_EXTERNAL_ONLY = safetyMessages.zh.mainnetExternalOnly;

export const PROMOTION_EXTERNAL_ONLY = safetyMessages.zh.promotionExternalOnly;
