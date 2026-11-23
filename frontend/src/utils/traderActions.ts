// Owner close actions on the experimental trader from the OMS page (owner 2026-11-10; CHG-2026-11-062):
// POST /api/experimental/{env}/positions/{symbol}/close and POST /api/experimental/{env}/flatten. The backend runs the
// trader's own `close` / `flatten` commands (reduce only); nothing here builds an order. The typed confirmation is sent
// as the operator typed it, so the backend's check is the real one.
import { apiFetch } from './api';

export type TraderEnv = 'demo' | 'mainnet';
export const FLATTEN_CONFIRMATION = 'FLATTEN';

export interface TraderActionResult {
  ok: boolean;
  /** HTTP status; 0 when the request itself failed. */
  status: number;
  /** Why it was refused or failed (trader error code, validation message, network error); null on success. */
  detail: string | null;
  /** close: orders planned / acknowledged by the venue; null when the trader did not report them. */
  orders: number | null;
  acknowledged: number | null;
  /** close: the contract is on the exclusion list (later rebalances will not reopen it). */
  excluded: boolean | null;
  /** flatten: orders the trader sent. */
  closed: number | null;
}

/** `SOL/USDT` / `solusdt` -> `SOLUSDT` (the venue code the trader and the route use). */
export const venueSymbol = (symbol: string): string => symbol.replace('/', '').trim().toUpperCase();

/** `SOL/USDT` / `SOLUSDT` -> `SOL` (the base coin name accepted for single-input close confirmation). */
export const baseSymbol = (symbol: string): string => {
  const code = venueSymbol(symbol);
  return code.endsWith('USDT') && code.length > 4 ? code.slice(0, -4) : code;
};

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** One response of either route -> what the page shows. FastAPI 422 details may be a string or a list. */
export function parseTraderAction(status: number, body: any): TraderActionResult {
  const result = body && typeof body.result === 'object' ? body.result : null;
  let detail: string | null = typeof body?.detail === 'string' && body.detail ? body.detail : null;
  if (!detail && Array.isArray(body?.detail)) {
    detail = body.detail.map((d: any) => (typeof d?.msg === 'string' ? d.msg : JSON.stringify(d))).join('; ');
  }
  const ok = status === 200 && body?.ok === true;
  return {
    ok,
    status,
    detail: ok ? null : detail ?? (status ? `HTTP ${status}` : null),
    orders: num(result?.orders),
    acknowledged: num(result?.acknowledged),
    excluded: typeof result?.excluded === 'boolean' ? result.excluded : null,
    closed: num(result?.closed),
  };
}

async function post(request: Promise<Response>): Promise<TraderActionResult> {
  try {
    const res = await request;
    const body = await res.json().catch(() => null);
    return parseTraderAction(res.status, body);
  } catch (e) {
    return { ok: false, status: 0, detail: e instanceof Error ? e.message : String(e), orders: null, acknowledged: null, excluded: null, closed: null };
  }
}

/** Close one contract the trader owns: `confirm` accepts the base coin name (e.g. `BTC`) or full symbol. */
export function closeTraderPosition(env: TraderEnv, symbol: string, confirm: string, operator: string = 'owner', reason?: string) {
  const code = venueSymbol(symbol);
  const op = operator.trim() || 'owner';
  return post(
    apiFetch(`/api/experimental/${env}/positions/${encodeURIComponent(code)}/close`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm, operator: op, ...(reason ? { reason } : {}) }),
    }),
  );
}

/** Close everything the trader owns and write STOP: `confirm` must be FLATTEN. */
export function flattenTrader(env: TraderEnv, confirm: string, operator: string, reason?: string) {
  return post(
    apiFetch(`/api/experimental/${env}/flatten`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm, operator, ...(reason ? { reason } : {}) }),
    }),
  );
}

/** The close button is armed when the user enters the coin base name (e.g. `BTC`) or contract symbol. */
export const closeReady = (symbol: string, typed: string, operator: string = 'owner'): boolean => {
  const norm = typed.trim().toUpperCase().replace('/', '');
  if (!norm || operator.trim().length === 0) return false;
  return norm === baseSymbol(symbol) || norm === venueSymbol(symbol);
};

export const flattenReady = (typed: string, operator: string): boolean =>
  typed.trim() === FLATTEN_CONFIRMATION && operator.trim().length > 0;
