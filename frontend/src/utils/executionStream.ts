import type { MarketSymbol } from '../types';
import { isNum } from './math';

/**
 * One row of the execution results stream, from one of two real sources:
 * - the backend paper account (GET /api/simulation/paper/state): where drafts approved on the desk fill,
 *   on recorded quotes, never at a venue;
 * - a Binance account's event journal (GET /api/experimental/{demo|mainnet}/fills and /orders): what
 *   Binance itself reported for that account.
 * Values are copied, never filled in: a field the source does not carry is null ("--").
 */
export interface StreamFill {
  id: string;
  /** epoch ms */
  time: number | null;
  symbol: MarketSymbol;
  side: 'BUY' | 'SELL';
  qty: number | null;
  price: number | null;
  notional: number | null;
  fee: number | null;
  feeAsset: string | null;
  /** Binance realized PnL of the trade (account journal only). */
  realizedPnl: number | null;
  /** maker / taker (account journal only). */
  maker: boolean | null;
  /** Fill vs decision mid, positive = cost (paper account only). */
  slippageBps: number | null;
  orderRef: string | null;
}

export interface StreamOrder {
  id: string;
  time: number | null;
  symbol: MarketSymbol;
  side: 'BUY' | 'SELL' | null;
  qty: number | null;
  /** Verbatim status / outcome: FILLED, PARTIALLY_FILLED, REJECTED, EXPIRED, OPEN, ERROR, SKIPPED, ... */
  status: string;
  detail: string | null;
  /** Why the order was placed (account journal: increase / reduce / exit ...). */
  purpose: string | null;
  executedQty: number | null;
  notional: number | null;
}

const toNum = (v: unknown): number | null => {
  const n = typeof v === 'string' && v.trim() !== '' ? Number(v) : v;
  return isNum(n) ? n : null;
};
const toSide = (v: unknown): 'BUY' | 'SELL' | null => {
  const s = typeof v === 'string' ? v.toUpperCase() : '';
  return s === 'BUY' ? 'BUY' : s === 'SELL' ? 'SELL' : null;
};
const toSymbol = (v: unknown): MarketSymbol => {
  const s = typeof v === 'string' ? v.toUpperCase() : '--';
  return (s.endsWith('USDT') && !s.includes('/') ? `${s.slice(0, -4)}/USDT` : s) as MarketSymbol;
};
const toMs = (v: unknown): number | null => {
  if (isNum(v)) return v;
  if (typeof v === 'string' && v) {
    const t = Date.parse(v);
    return Number.isFinite(t) ? t : null;
  }
  return null;
};
const product = (a: number | null, b: number | null) => (a !== null && b !== null ? a * b : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : v === null || v === undefined ? null : String(v));

/** Paper account fills (`state.fills`, oldest first) -> newest first. */
export function paperFillsToStream(fills: unknown): StreamFill[] {
  if (!Array.isArray(fills)) return [];
  return fills
    .filter(f => f && toSide(f.side))
    .map(f => {
      const qty = toNum(f.qty);
      const price = toNum(f.price);
      return {
        id: String(f.fill_id),
        time: isNum(f.ts_s) ? f.ts_s * 1000 : null,
        symbol: toSymbol(f.symbol),
        side: toSide(f.side)!,
        qty,
        price,
        notional: product(qty, price),
        fee: toNum(f.fee),
        feeAsset: toNum(f.fee) !== null ? 'USDT' : null,
        realizedPnl: null,
        maker: null,
        slippageBps: toNum(f.slippage_bps),
        orderRef: str(f.order_id),
      };
    })
    .reverse();
}

/** Paper account orders -> newest first. */
export function paperOrdersToStream(orders: unknown): StreamOrder[] {
  if (!Array.isArray(orders)) return [];
  return orders
    .filter(o => o && typeof o.status === 'string')
    .map(o => ({
      id: String(o.order_id),
      time: isNum(o.decision_ts_s) ? o.decision_ts_s * 1000 : null,
      symbol: toSymbol(o.symbol),
      side: toSide(o.side),
      qty: toNum(o.qty),
      status: o.status,
      detail: str(o.reason),
      purpose: null,
      executedQty: null,
      notional: null,
    }))
    .sort((a, b) => (b.time ?? 0) - (a.time ?? 0));
}

/** Binance account journal fills (already newest first). */
export function accountFillsToStream(fills: unknown): StreamFill[] {
  if (!Array.isArray(fills)) return [];
  return fills
    .filter(f => f && toSide(f.side))
    .map(f => {
      const qty = toNum(f.qty);
      const price = toNum(f.price);
      return {
        id: `${str(f.trade_id) ?? ''}-${str(f.order_id) ?? ''}`,
        time: toMs(f.trade_ms),
        symbol: toSymbol(f.symbol),
        side: toSide(f.side)!,
        qty,
        price,
        notional: product(qty, price),
        fee: toNum(f.commission),
        feeAsset: str(f.commission_asset),
        realizedPnl: toNum(f.realized_pnl),
        maker: typeof f.maker === 'boolean' ? f.maker : null,
        slippageBps: null,
        orderRef: str(f.order_id),
      };
    });
}

/** Binance account order ledger (the experimental trader's outcomes, already newest first). */
export function accountOrdersToStream(orders: unknown): StreamOrder[] {
  if (!Array.isArray(orders)) return [];
  return orders
    .filter(o => o && typeof o.outcome === 'string')
    .map((o, i) => ({
      id: str(o.client_order_id) ?? `row-${i}`,
      time: toMs(o.at),
      symbol: toSymbol(o.symbol),
      side: toSide(o.side),
      qty: toNum(o.quantity),
      status: o.outcome,
      detail: str(o.detail),
      purpose: str(o.purpose),
      executedQty: toNum(o.executed_qty),
      notional: toNum(o.notional_usdt),
    }));
}

export interface FillSummary {
  count: number;
  notional: number | null;
  /** Fees paid in USDT; fees in another asset are counted in `otherFeeCount`, never converted. */
  feesUsdt: number | null;
  otherFeeCount: number;
  realizedPnl: number | null;
  lastTime: number | null;
}

export function summarizeFills(fills: StreamFill[]): FillSummary {
  const sum = (vals: (number | null)[]) => {
    const known = vals.filter((v): v is number => v !== null);
    return known.length > 0 ? known.reduce((a, b) => a + b, 0) : null;
  };
  return {
    count: fills.length,
    notional: sum(fills.map(f => f.notional)),
    feesUsdt: sum(fills.map(f => (f.feeAsset === 'USDT' ? f.fee : null))),
    otherFeeCount: fills.filter(f => f.fee !== null && f.feeAsset !== null && f.feeAsset !== 'USDT').length,
    realizedPnl: sum(fills.map(f => f.realizedPnl)),
    lastTime: fills.reduce<number | null>((m, f) => (f.time !== null && (m === null || f.time > m) ? f.time : m), null),
  };
}
