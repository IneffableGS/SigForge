// OMS account helpers: the account status tag and the position-mode label. Pure, so they are testable without the view.
import type { MessageKey } from '../i18n';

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
