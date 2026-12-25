/**
 * fetch() for SigForge backend calls. Attaches X-API-Key when provided via
 * sessionStorage ('sigforge_api_key', cleared on tab close) or optional build-time
 * VITE_SIGFORGE_API_KEY (single-user loopback SSH tunnel only).
 */
const BUILD_TIME_API_KEY = (import.meta.env.VITE_SIGFORGE_API_KEY ?? '').trim();

function resolveApiKey(): string {
  try {
    const sessionKey = typeof window !== 'undefined' ? window.sessionStorage?.getItem('sigforge_api_key')?.trim() : '';
    if (sessionKey) return sessionKey;
  } catch {
    // ignore storage access restrictions
  }
  return BUILD_TIME_API_KEY;
}

export function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const key = resolveApiKey();
  if (!key) return fetch(input, init);
  const headers = new Headers(init.headers);
  if (!headers.has('X-API-Key')) headers.set('X-API-Key', key);
  return fetch(input, { ...init, headers });
}
