// Trade attribution from real fills (GET /api/experimental/{env}/attribution; CHG-2026-11-063): the experimental
// trader's fills on the account, by book and by contract. The former page read the production chain's ledger
// (live_alpha / paper_alpha), which has no fills. Values are copied; a missing one stays null ("--").

export type Book = 'weekly_book' | 'event' | 'other';

export interface AttributionTotals {
  fills: number;
  notional_usdt: number;
  realized_pnl_usdt: number;
  fees_usdt: number;
  net_usdt: number;
  /** Fills whose fee was charged in another asset (not counted in fees_usdt). */
  other_fee_fills: number;
}

export interface BookRow {
  book: Book;
  symbols: string[];
  fills: number;
  notional_usdt: number;
  realized_pnl_usdt: number;
  fees_usdt: number;
  net_usdt: number;
}

export interface SymbolRow {
  symbol: string;
  book: Book;
  fills: number;
  buy_qty: number;
  sell_qty: number;
  notional_usdt: number;
  realized_pnl_usdt: number;
  fees_usdt: number;
  net_usdt: number;
  last_ms: number | null;
}

export interface FillAttribution {
  totals: AttributionTotals | null;
  byBook: BookRow[];
  bySymbol: SymbolRow[];
  sinceMs: number | null;
  untilMs: number | null;
}

const BOOKS: readonly Book[] = ['weekly_book', 'event', 'other'];
const n = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const book = (v: unknown): Book | null => (BOOKS.includes(v as Book) ? (v as Book) : null);

/** Parse the response defensively: rows without a known book or numbers are dropped, never filled in. */
export function parseFillAttribution(body: any): FillAttribution {
  const t = body?.totals;
  const totals: AttributionTotals | null =
    t && [t.fills, t.notional_usdt, t.realized_pnl_usdt, t.fees_usdt, t.net_usdt].every(v => n(v) !== null)
      ? {
          fills: t.fills,
          notional_usdt: t.notional_usdt,
          realized_pnl_usdt: t.realized_pnl_usdt,
          fees_usdt: t.fees_usdt,
          net_usdt: t.net_usdt,
          other_fee_fills: n(t.other_fee_fills) ?? 0,
        }
      : null;
  const byBook: BookRow[] = (Array.isArray(body?.by_book) ? body.by_book : [])
    .filter((r: any) => book(r?.book) && n(r?.net_usdt) !== null)
    .map((r: any) => ({
      book: r.book,
      symbols: Array.isArray(r.symbols) ? r.symbols.filter((s: unknown) => typeof s === 'string') : [],
      fills: n(r.fills) ?? 0,
      notional_usdt: n(r.notional_usdt) ?? 0,
      realized_pnl_usdt: n(r.realized_pnl_usdt) ?? 0,
      fees_usdt: n(r.fees_usdt) ?? 0,
      net_usdt: r.net_usdt,
    }));
  const bySymbol: SymbolRow[] = (Array.isArray(body?.by_symbol) ? body.by_symbol : [])
    .filter((r: any) => typeof r?.symbol === 'string' && book(r?.book) && n(r?.net_usdt) !== null)
    .map((r: any) => ({
      symbol: r.symbol,
      book: r.book,
      fills: n(r.fills) ?? 0,
      buy_qty: n(r.buy_qty) ?? 0,
      sell_qty: n(r.sell_qty) ?? 0,
      notional_usdt: n(r.notional_usdt) ?? 0,
      realized_pnl_usdt: n(r.realized_pnl_usdt) ?? 0,
      fees_usdt: n(r.fees_usdt) ?? 0,
      net_usdt: r.net_usdt,
      last_ms: n(r.last_ms),
    }));
  return { totals, byBook, bySymbol, sinceMs: n(body?.since_ms), untilMs: n(body?.until_ms) };
}
