import { isNum } from './math';

/** One Binance notional tier of a symbol (GET /api/binance/leverage-brackets `brackets[]`). */
export interface LeverageTier {
  bracket: number;
  /** The highest leverage allowed for a position whose notional falls inside this tier. */
  initialLeverage: number;
  notionalFloor: number;
  notionalCap: number;
  maintMarginRatio: number | null;
}

/** What the backend reported for one symbol; `synced` only when the tiers came from Binance itself. */
export interface LeverageBrackets {
  symbol: string;
  synced: boolean;
  tiers: LeverageTier[] | null;
  /** First tier's leverage when synced; null otherwise (the static table is never used as the cap). */
  maxLeverage: number | null;
  /** The static table's value, shown for reference only when not synced. */
  staticMaxLeverage: number | null;
  syncError: string | null;
  fetchedAt: string | null;
}

const num = (v: unknown): number | null => (isNum(v) ? v : null);

/** Parse the route body; anything malformed or unsynced leaves `maxLeverage` null (fail closed). */
export function parseLeverageBrackets(body: any, requested: string): LeverageBrackets {
  const symbol = typeof body?.symbol === 'string' ? body.symbol : requested;
  const raw = Array.isArray(body?.brackets) ? body.brackets : null;
  const tiers: LeverageTier[] | null =
    body?.synced === true && raw && raw.length > 0
      ? raw
          .map((t: any) => ({
            bracket: num(t?.bracket),
            initialLeverage: num(t?.initialLeverage),
            notionalFloor: num(t?.notionalFloor),
            notionalCap: num(t?.notionalCap),
            maintMarginRatio: num(t?.maintMarginRatio),
          }))
          .every(
            (t: any) =>
              t.bracket !== null && t.initialLeverage !== null && t.initialLeverage >= 1 && t.notionalFloor !== null && t.notionalCap !== null && t.notionalCap > t.notionalFloor,
          )
        ? raw
            .map((t: any) => ({
              bracket: t.bracket,
              initialLeverage: t.initialLeverage,
              notionalFloor: t.notionalFloor,
              notionalCap: t.notionalCap,
              maintMarginRatio: num(t.maintMarginRatio),
            }))
            .sort((a: LeverageTier, b: LeverageTier) => a.notionalFloor - b.notionalFloor)
        : null
      : null;
  const synced = tiers !== null;
  return {
    symbol,
    synced,
    tiers,
    maxLeverage: synced ? Math.max(...tiers.map(t => t.initialLeverage)) : null,
    staticMaxLeverage: !synced ? num(body?.maxLeverage) : null,
    syncError: synced
      ? null
      : typeof body?.syncError === 'string'
      ? body.syncError
      : body?.synced === undefined
      ? 'BACKEND_TOO_OLD: no synced brackets in the response'
      : 'MALFORMED_BRACKETS',
    fetchedAt: synced && typeof body?.fetchedAt === 'string' ? body.fetchedAt : null,
  };
}

/** The tier a position notional falls in, or null beyond the last tier (Binance would refuse). */
export function tierForNotional(tiers: LeverageTier[], notional: number): LeverageTier | null {
  if (!(notional >= 0)) return null;
  return tiers.find(t => notional >= t.notionalFloor && notional < t.notionalCap) ?? null;
}

export interface TierCheck {
  ok: boolean;
  notional: number;
  /** The tier the notional falls in; null when it exceeds every tier. */
  tier: LeverageTier | null;
}

/**
 * Binance's rule for an isolated position: leverage x margin is the notional, and the leverage may
 * not exceed the tier that notional falls in. `ok` is false when it does, or beyond the last tier.
 */
export function checkLeverageAtMargin(tiers: LeverageTier[], leverage: number, marginUsdt: number): TierCheck {
  const notional = leverage * marginUsdt;
  const tier = tierForNotional(tiers, notional);
  return { ok: tier !== null && leverage <= tier.initialLeverage, notional, tier };
}

/** The highest whole leverage that passes `checkLeverageAtMargin` for this margin (0 when none does). */
export function maxLeverageAtMargin(tiers: LeverageTier[], marginUsdt: number): number {
  const top = Math.max(0, ...tiers.map(t => t.initialLeverage));
  for (let lev = top; lev >= 1; lev--) {
    if (checkLeverageAtMargin(tiers, lev, marginUsdt).ok) return lev;
  }
  return 0;
}

/** Quick-pick leverages offered by the desk (37x per the owner, 2026-11-10); the cap is added as MAX. */
export const LEVERAGE_PRESETS = [1, 2, 3, 5, 10, 20, 37] as const;
