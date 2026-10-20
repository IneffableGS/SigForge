/**
 * fetch() for SigForge backend calls. Attaches the API key from
 * VITE_SIGFORGE_API_KEY (if set) as X-API-Key, which the backend requires for
 * every /api/* write and for all non-/api routes. Reads under /api stay public.
 *
 * Vite inlines VITE_* values into the bundle: only use this for a local,
 * single-user deployment.
 */
const API_KEY = (import.meta.env.VITE_SIGFORGE_API_KEY ?? '').trim();

export function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  if (!API_KEY) return fetch(input, init);
  const headers = new Headers(init.headers);
  if (!headers.has('X-API-Key')) headers.set('X-API-Key', API_KEY);
  return fetch(input, { ...init, headers });
}
