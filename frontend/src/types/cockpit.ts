export interface PositionChartOverlay {
  symbol: string;
  side: 'LONG' | 'SHORT';
  qty: number | null;
  entry: number | null;
  mark: number | null;
  liq: number | null;
  stop: number | null;
  take: number | null;
  exitMode?: 'exchange' | 'monitor' | null;
}

export interface LiveOrderBookQuote {
  symbol: string;
  status: 'LIVE' | 'RESYNCING' | 'STALE' | 'UNAVAILABLE';
  bestBid: number | null;
  bestAsk: number | null;
  midPrice: number | null;
  spreadBps: number | null;
  totalBidNotional: number;
  totalAskNotional: number;
  imbalance: number | null;
  ts: number;
}

export interface NormalizedPositionRow {
  id: string;
  symbol: string;
  venueCode: string;
  side: 'LONG' | 'SHORT';
  leverage: number | null;
  marginType: string | null;
  qty: number | null;
  entry: number | null;
  mark: number | null;
  liq: number | null;
  liqDistancePct: number | null;
  notional: number | null;
  isolatedMargin: number | null;
  pnl: number | null;
  pnlPct: number | null;
  stop: number | null;
  take: number | null;
  exitMode: 'exchange' | 'monitor' | null;
  exitState: string | null;
}
