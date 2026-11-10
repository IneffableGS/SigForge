import type { MarketSymbol } from '../types';

/** `BTCUSDT` / `BTC/USDT` / `btc/usdt` -> `BTC/USDT`; anything not quoted in USDT -> null. */
export function toCouncilSymbol(raw: unknown): MarketSymbol | null {
  if (typeof raw !== 'string') return null;
  const s = raw.trim().toUpperCase().split(':', 1)[0];
  const base = s.includes('/') ? (s.endsWith('/USDT') ? s.slice(0, -5) : '') : s.endsWith('USDT') ? s.slice(0, -4) : '';
  return /^[A-Z0-9]{1,20}$/.test(base) ? (`${base}/USDT` as MarketSymbol) : null;
}

export interface CouncilSymbolOptions {
  /** Rows of the last universe scan, in scan rank order. */
  scanned: MarketSymbol[];
  /** The backend's Binance USDⓈ-M perpetual list (tradable only), minus the scanned rows. */
  listed: MarketSymbol[];
}

/**
 * The symbols the decision council can be asked to vote on, from backend data only:
 * the universe scan's rows first, then the backend's tradable perpetual list. Nothing is
 * added from a hard-coded list; with no backend data both groups are empty.
 */
export function councilSymbolOptions(scanResults: unknown, availableSymbols: unknown): CouncilSymbolOptions {
  const seen = new Set<string>();
  const take = (raw: unknown, into: MarketSymbol[]) => {
    const sym = toCouncilSymbol(raw);
    if (sym && !seen.has(sym)) {
      seen.add(sym);
      into.push(sym);
    }
  };
  const scanned: MarketSymbol[] = [];
  for (const row of Array.isArray(scanResults) ? scanResults : []) take(row?.symbol, scanned);
  const listed: MarketSymbol[] = [];
  for (const row of Array.isArray(availableSymbols) ? availableSymbols : []) {
    if (!row || row.status !== 'TRADING' || row.isDelistedOrSuspended === true) continue;
    if (row.contractType != null && row.contractType !== 'PERPETUAL') continue;
    take(row.symbol, listed);
  }
  return { scanned, listed };
}
