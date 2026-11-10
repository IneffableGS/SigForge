// OMS approval helpers: the human-approval clock of a drafted intent, whether the paper account can fill an
// approval at all, and the position-mode label. Pure, so the desk's rules are testable without the view.
import type { MessageKey } from '../i18n';
import type { ExecutionEnvironment } from '../types';

/**
 * The approval timeout used when the backend risk config gives none. It mirrors the default
 * `approval_timeout_sec` of the live chain (config sigforge_risk.yaml); GET /api/execution/risk-limits wins.
 */
export const DEFAULT_APPROVAL_TIMEOUT_S = 600;

/** Whole seconds left to approve a draft created at `createdAtMs` (each draft runs its own clock). */
export function approvalRemainingSec(createdAtMs: number, timeoutSec: number | null, nowMs: number): number {
  const timeout = timeoutSec !== null && Number.isFinite(timeoutSec) && timeoutSec > 0 ? timeoutSec : DEFAULT_APPROVAL_TIMEOUT_S;
  return Math.max(0, Math.ceil(timeout - (nowMs - createdAtMs) / 1000));
}

/**
 * Demo and paper approvals fill on the backend paper account, which fills only on recorded quotes. When the
 * paper state says no quote source exists (the per-second collector was retired on 2026-11-10), an approval
 * can neither be submitted nor fill; `null` (state not read yet) does not block. Mainnet has its own rule.
 */
export function paperFillBlocked(environment: ExecutionEnvironment, quotesAvailable: boolean | null): boolean {
  return environment !== 'mainnet' && quotesAvailable === false;
}

/**
 * The account status tag from what the backend reported: "unconfigured" only without a key, "-2015" only when
 * Binance returned it, a configured key that could not reach Binance reads as a failed connection.
 */
export function accountStatusKey(
  account: { connected?: boolean; authenticated?: boolean; hasApiKey?: boolean; authError?: { code?: number | null } | null } | null,
): MessageKey {
  if (account?.authenticated) return 'execAccount.authenticated';
  if (!account || !account.hasApiKey) return 'execAccount.unconfigured';
  if (account.authError?.code === -2015) return 'execAccount.authRequired';
  return account.connected ? 'execAccount.unauthed' : 'execAccount.unreachable';
}

/** The position-mode tag: named only when the backend read it, never assumed. */
export function positionModeLabelKey(mode: 'HEDGE' | 'ONE_WAY' | null | undefined): MessageKey {
  return mode === 'HEDGE' ? 'execAccount.hedge' : mode === 'ONE_WAY' ? 'execAccount.oneWay' : 'execAccount.modeUnknown';
}
