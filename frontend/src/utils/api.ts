/**
 * fetch() for SigForge backend calls.
 *
 * Security hardening: long-lived API keys are NEVER baked into static frontend
 * bundles (no VITE_SIGFORGE_API_KEY inlining). Sensitive reads (/api/binance/account,
 * /api/audit, etc.) and POST writes authenticate strictly via browser sessionStorage
 * ('sigforge_api_key'), which is isolated per tab and cleared automatically on tab close.
 */
const SESSION_KEY_STORAGE = 'sigforge_api_key';

export function getSessionApiKey(): string {
  try {
    return typeof window !== 'undefined' ? (window.sessionStorage?.getItem(SESSION_KEY_STORAGE) ?? '').trim() : '';
  } catch {
    return '';
  }
}

export function hasSessionApiKey(): boolean {
  return getSessionApiKey().length > 0;
}

export function setSessionApiKey(key: string): void {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return;
    const trimmed = key.trim();
    if (trimmed) {
      window.sessionStorage.setItem(SESSION_KEY_STORAGE, trimmed);
    } else {
      window.sessionStorage.removeItem(SESSION_KEY_STORAGE);
    }
  } catch {
    // ignore storage access restrictions
  }
}

export function clearSessionApiKey(): void {
  setSessionApiKey('');
}

export function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const key = getSessionApiKey();
  if (!key) return fetch(input, init);
  const headers = new Headers(init.headers);
  if (!headers.has('X-API-Key')) headers.set('X-API-Key', key);
  return fetch(input, { ...init, headers });
}
