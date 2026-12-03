/**
 * Extract the explicit backend enforcement flag from `/api/notifications/config` payloads.
 */
export function parseRulesApplied(payload: unknown): boolean | null {
  if (!payload || typeof payload !== 'object') return null;
  const flag = (payload as Record<string, unknown>).rules_applied_by_dispatcher;
  return typeof flag === 'boolean' ? flag : null;
}

/**
 * Only show the unapplied-rules warning when the backend explicitly reports `false`.
 */
export function shouldShowUnappliedRulesNotice(rulesApplied: boolean | null): boolean {
  return rulesApplied === false;
}
