export type HealthResponseLike = { ok?: boolean } | null | undefined;

/**
 * Pure check for whether a `/api/health` fetch result proves backend connectivity.
 * Missing, timed-out (`null`), or non-2xx responses always evaluate to `false`
 * so a stale `connected` state never lingers after the backend stops responding.
 */
export function isHealthResponseOk(res: HealthResponseLike): boolean {
  return Boolean(res && res.ok);
}

/**
 * Probe `/api/health` under an abort timeout and map any failure/non-OK status to `false`.
 */
export async function readBackendConnected(
  fetchHealth: (signal: AbortSignal) => Promise<{ ok?: boolean } | null>,
  timeoutMs: number,
): Promise<boolean> {
  try {
    const res = await fetchHealth(AbortSignal.timeout(timeoutMs));
    return isHealthResponseOk(res);
  } catch {
    return false;
  }
}
