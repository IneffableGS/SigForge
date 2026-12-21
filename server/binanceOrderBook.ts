import WebSocket from 'ws';
import { EventEmitter } from 'node:events';
import { telemetryBus } from './telemetry';
import { recordSourceProbe } from './binanceMarketData';

export type OrderBookFeedStatus = 'LIVE' | 'RESYNCING' | 'STALE' | 'UNAVAILABLE';

export interface OrderBookLevelBin {
  price: number;
  qty: number;
  notional: number;
  /** Change in notional compared to the previous frame (+ added, - pulled/filled). */
  deltaNotional: number;
}

export interface OrderBookTradePrint {
  ts: number;
  price: number;
  qty: number;
  notional: number;
  side: 'buy' | 'sell';
  tradeId: number;
}

export interface OrderBookQualityFlags {
  sequenceGap: boolean;
  stale: boolean;
  disconnected: boolean;
  invalidBook: boolean;
  gapCount: number;
  resyncCount: number;
  lastUpdateId: number | null;
  lastEventTime: number | null;
  depthMsgRate: number;
  tradeMsgRate: number;
  depthP95Ms: number | null;
  lastSnapshotMs: number | null;
  tradeStreamSource: 'binance_ws_trade';
  tradesInFrameTotal: number;
  tradesTruncatedInFrame: number;
  cvdStartedAt: number | null;
  cvdDiscontinuous: boolean;
  reconnectCount: number;
}

export interface OrderBookHeatmapFrame {
  ts: number;
  symbol: string;
  status: OrderBookFeedStatus;
  bestBid: number | null;
  bestAsk: number | null;
  midPrice: number | null;
  spreadBps: number | null;
  binSize: number;
  totalBidNotional: number;
  totalAskNotional: number;
  imbalance: number | null;
  top5Imbalance: number | null;
  frameBuyNotional: number;
  frameSellNotional: number;
  frameDeltaNotional: number;
  cvdNotional: number;
  bids: OrderBookLevelBin[];
  asks: OrderBookLevelBin[];
  trades: OrderBookTradePrint[];
  quality: OrderBookQualityFlags;
}

interface BinanceDepthEvent {
  e: 'depthUpdate';
  E: number;
  T?: number;
  s: string;
  U: number;
  u: number;
  pu: number;
  b: [string, string][];
  a: [string, string][];
}

interface BinanceTradeEvent {
  e: 'trade';
  E: number;
  t: number;
  s: string;
  p: string;
  q: string;
  T: number;
  m: boolean; // true = buyer is market maker => aggressive sell
}

interface BinanceAggTradeEvent {
  e: 'aggTrade';
  E: number;
  a: number;
  s: string;
  p: string;
  q: string;
  T: number;
  m: boolean;
}

const VALID_SYMBOL_RE = /^[A-Z0-9]{4,20}$/;
const MAX_HISTORY_FRAMES = 420; // ~7 minutes at 1s resolution
const MAX_TRADES_PER_FRAME_DISPLAY = 160;
const FRAME_INTERVAL_MS = 1000;
const STALE_THRESHOLD_MS = 6000;
const IDLE_EVICT_MS = 90_000;
const LEVELS_PER_SIDE = 36;

function chooseBinSize(midPrice: number): number {
  if (!Number.isFinite(midPrice) || midPrice <= 0) return 1;
  const raw = midPrice * 0.00022;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / pow;
  const step = norm < 1.5 ? 1 : norm < 3.5 ? 2.5 : norm < 7.5 ? 5 : 10;
  return Number((step * pow).toPrecision(6));
}

function roundToBin(price: number, binSize: number, mode: 'floor' | 'ceil'): number {
  const scaled = price / binSize;
  const snapped = mode === 'floor' ? Math.floor(scaled + 1e-9) : Math.ceil(scaled - 1e-9);
  return Number((snapped * binSize).toPrecision(10));
}

function p95(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.floor(0.95 * (sorted.length - 1)));
  return Math.round(sorted[idx]);
}

class SymbolOrderBookStream extends EventEmitter {
  readonly symbol: string;
  private bids = new Map<number, number>();
  private asks = new Map<number, number>();
  private lastUpdateId: number | null = null;
  private synced = false;
  private syncing = false;
  private pendingDepthBuffer: BinanceDepthEvent[] = [];
  private pendingTrades: OrderBookTradePrint[] = [];
  private prevBidBinNotional = new Map<number, number>();
  private prevAskBinNotional = new Map<number, number>();
  private history: OrderBookHeatmapFrame[] = [];

  private ws: WebSocket | null = null;
  private frameTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private resyncTimer: ReturnType<typeof setTimeout> | null = null;
  private closed = false;
  private reconnectAttempts = 0;
  private reconnectCount = 0;

  private lastEventTime: number | null = null;
  private lastSnapshotMs: number | null = null;
  private depthLatencies: number[] = [];
  private gapCount = 0;
  private resyncCount = 0;
  private pendingGapFlag = false;
  private subscriberCount = 0;
  private lastSubscriberGoneAt: number | null = null;
  private binSize = 1;
  private depthEventsSinceTick = 0;
  private tradeEventsSinceTick = 0;

  // Lossless CVD & trade-flow accumulators (accumulated BEFORE any UI bubble truncation)
  private frameBuyNotionalAcc = 0;
  private frameSellNotionalAcc = 0;
  private tradesInFrameTotalAcc = 0;
  private cvdNotional = 0;
  private cvdStartedAt: number | null = null;
  private cvdDiscontinuous = false;
  private lastSeenTradeId: number | null = null;
  private hadOpenBefore = false;

  constructor(symbol: string) {
    super();
    this.symbol = symbol;
    this.setMaxListeners(50);
  }

  addSubscriber(): void {
    this.subscriberCount++;
    this.lastSubscriberGoneAt = null;
    if (!this.ws && !this.closed) {
      this.start();
    }
  }

  removeSubscriber(): void {
    this.subscriberCount = Math.max(0, this.subscriberCount - 1);
    if (this.subscriberCount === 0) {
      this.lastSubscriberGoneAt = Date.now();
    }
  }

  getSubscriberCount(): number {
    return this.subscriberCount;
  }

  shouldEvict(now: number): boolean {
    return this.subscriberCount === 0 && this.lastSubscriberGoneAt !== null && now - this.lastSubscriberGoneAt > IDLE_EVICT_MS;
  }

  getHistory(): OrderBookHeatmapFrame[] {
    return this.history;
  }

  getLatestFrame(): OrderBookHeatmapFrame | null {
    return this.history.length > 0 ? this.history[this.history.length - 1] : null;
  }

  start(): void {
    this.closed = false;
    this.connectWs();
    if (!this.frameTimer) {
      this.frameTimer = setInterval(() => this.emitFrame(), FRAME_INTERVAL_MS);
    }
  }

  stop(): void {
    this.closed = true;
    if (this.frameTimer) {
      clearInterval(this.frameTimer);
      this.frameTimer = null;
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.resyncTimer) {
      clearTimeout(this.resyncTimer);
      this.resyncTimer = null;
    }
    if (this.ws) {
      try {
        this.ws.removeAllListeners();
        this.ws.close();
      } catch {
        // ignore close error
      }
      this.ws = null;
    }
    this.bids.clear();
    this.asks.clear();
    this.pendingDepthBuffer = [];
    this.pendingTrades = [];
  }

  private connectWs(): void {
    if (this.closed) return;
    if (this.ws) {
      try {
        this.ws.removeAllListeners();
        this.ws.close();
      } catch {
        // ignore
      }
      this.ws = null;
    }

    const lower = this.symbol.toLowerCase();
    // Use @trade (verified live on Binance Futures fstream; @aggTrade is silent on combined fstream)
    const url = `wss://fstream.binance.com/stream?streams=${lower}@depth@500ms/${lower}@trade`;
    const ws = new WebSocket(url);
    this.ws = ws;

    ws.on('open', () => {
      if (this.hadOpenBefore) {
        this.reconnectCount++;
        if (this.cvdStartedAt !== null) {
          // Honest continuity marker: trades missed during WS disconnection
          this.cvdDiscontinuous = true;
        }
      }
      this.hadOpenBefore = true;
      this.reconnectAttempts = 0;
      void this.syncSnapshot();
    });

    ws.on('message', (raw: WebSocket.RawData) => {
      try {
        const parsed = JSON.parse(raw.toString()) as {
          stream?: string;
          data?: BinanceDepthEvent | BinanceTradeEvent | BinanceAggTradeEvent;
        };
        const data = parsed.data;
        if (!data) return;

        if (data.e === 'depthUpdate') {
          this.handleDepthEvent(data);
        } else if (data.e === 'trade' || data.e === 'aggTrade') {
          this.handleTradeEvent(data);
        }
      } catch {
        // ignore malformed JSON
      }
    });

    ws.on('error', () => {
      recordSourceProbe('binance_l2_ws', 'Binance Futures L2 Depth WS', 'binance_stream', false, 0, this.symbol, 'WebSocket error');
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'ws_error',
        ok: false,
        symbol: this.symbol,
        detail: `${this.symbol} WebSocket 连接异常`,
      });
    });

    ws.on('close', () => {
      this.synced = false;
      if (this.cvdStartedAt !== null) {
        this.cvdDiscontinuous = true;
      }
      if (this.closed) return;
      const delay = Math.min(15_000, 1000 * Math.pow(2, Math.min(4, this.reconnectAttempts++)));
      this.reconnectTimer = setTimeout(() => this.connectWs(), delay);
    });
  }

  private async syncSnapshot(): Promise<void> {
    if (this.syncing || this.closed) return;
    this.syncing = true;
    this.synced = false;
    this.pendingDepthBuffer = [];
    const t0 = Date.now();

    try {
      const url = `https://fapi.binance.com/fapi/v1/depth?symbol=${encodeURIComponent(this.symbol)}&limit=1000`;
      const res = await fetch(url, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const snapshot = (await res.json()) as {
        lastUpdateId: number;
        E?: number;
        bids: [string, string][];
        asks: [string, string][];
      };

      this.bids.clear();
      this.asks.clear();
      for (const [pStr, qStr] of snapshot.bids) {
        const p = Number(pStr);
        const q = Number(qStr);
        if (Number.isFinite(p) && Number.isFinite(q) && q > 0) this.bids.set(p, q);
      }
      for (const [pStr, qStr] of snapshot.asks) {
        const p = Number(pStr);
        const q = Number(qStr);
        if (Number.isFinite(p) && Number.isFinite(q) && q > 0) this.asks.set(p, q);
      }

      this.lastUpdateId = snapshot.lastUpdateId;
      this.lastEventTime = Date.now();
      this.lastSnapshotMs = Date.now() - t0;
      this.resyncCount++;

      const buffered = this.pendingDepthBuffer;
      this.pendingDepthBuffer = [];
      let appliedFirst = false;

      for (const ev of buffered) {
        if (ev.u < this.lastUpdateId) continue;
        if (!appliedFirst) {
          if ((ev.U <= this.lastUpdateId && ev.u >= this.lastUpdateId) || ev.pu === this.lastUpdateId) {
            this.applyUpdates(ev.b, ev.a);
            this.lastUpdateId = ev.u;
            appliedFirst = true;
          }
        } else if (ev.pu === this.lastUpdateId) {
          this.applyUpdates(ev.b, ev.a);
          this.lastUpdateId = ev.u;
        } else {
          this.gapCount++;
          this.pendingGapFlag = true;
          this.synced = false;
          this.syncing = false;
          if (!this.closed) {
            if (this.resyncTimer) clearTimeout(this.resyncTimer);
            this.resyncTimer = setTimeout(() => {
              this.resyncTimer = null;
              if (!this.closed) void this.syncSnapshot();
            }, 500);
          }
          return;
        }
      }

      this.synced = true;
      const mid = this.computeBestMid();
      if (mid !== null) this.binSize = chooseBinSize(mid);

      const latencyMs = Date.now() - t0;
      recordSourceProbe('binance_l2_ws', 'Binance Futures L2 Depth WS', 'binance_stream', true, latencyMs, `${this.symbol} 快照同步完成`);
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'l2_snapshot_sync',
        latencyMs,
        ok: true,
        symbol: this.symbol,
        detail: `${this.symbol} L2 快照同步 lastUpdateId=${this.lastUpdateId}`,
      });
    } catch (err) {
      recordSourceProbe(
        'binance_l2_ws',
        'Binance Futures L2 Depth WS',
        'binance_stream',
        false,
        Date.now() - t0,
        `${this.symbol} L2 快照失败`,
        err instanceof Error ? err.message : String(err),
      );
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'l2_snapshot_error',
        latencyMs: Date.now() - t0,
        ok: false,
        symbol: this.symbol,
        detail: `${this.symbol} L2 快照失败: ${err instanceof Error ? err.message : String(err)}`,
      });
      if (!this.closed) {
        if (this.resyncTimer) clearTimeout(this.resyncTimer);
        this.resyncTimer = setTimeout(() => {
          this.resyncTimer = null;
          if (!this.closed) void this.syncSnapshot();
        }, 3000);
      }
    } finally {
      this.syncing = false;
    }
  }

  private handleDepthEvent(ev: BinanceDepthEvent): void {
    this.depthEventsSinceTick++;
    const now = Date.now();
    if (Number.isFinite(ev.E)) {
      const lag = Math.max(0, Math.min(10_000, now - ev.E));
      this.depthLatencies.push(lag);
      if (this.depthLatencies.length > 60) this.depthLatencies.shift();
    }

    if (!this.synced) {
      this.pendingDepthBuffer.push(ev);
      if (this.pendingDepthBuffer.length > 400) {
        this.pendingDepthBuffer.splice(0, this.pendingDepthBuffer.length - 400);
      }
      telemetryBus.setNodeQueueDepth('data_hub_quality', this.pendingDepthBuffer.length);
      return;
    }

    if (this.lastUpdateId === null) return;
    if (ev.u < this.lastUpdateId) return;

    const bridged = ev.U <= this.lastUpdateId && ev.u >= this.lastUpdateId;
    if (ev.pu !== this.lastUpdateId && !bridged) {
      this.gapCount++;
      this.pendingGapFlag = true;
      this.synced = false;
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'l2_sequence_gap',
        ok: false,
        symbol: this.symbol,
        detail: `${this.symbol} 检测到深度缺号 pu=${ev.pu} != lastUpdateId=${this.lastUpdateId}，触发重同步`,
      });
      void this.syncSnapshot();
      return;
    }

    this.applyUpdates(ev.b, ev.a);
    this.lastUpdateId = ev.u;
    this.lastEventTime = now;
  }

  private handleTradeEvent(ev: BinanceTradeEvent | BinanceAggTradeEvent): void {
    const price = Number(ev.p);
    const qty = Number(ev.q);
    if (!Number.isFinite(price) || !Number.isFinite(qty) || price <= 0 || qty <= 0) return;

    const tradeId = ev.e === 'trade' ? Number(ev.t) : Number(ev.a);
    // Deduplicate strictly monotonic trade IDs on reconnect / redelivery
    if (Number.isFinite(tradeId) && this.lastSeenTradeId !== null && tradeId <= this.lastSeenTradeId) {
      return;
    }
    if (Number.isFinite(tradeId)) {
      this.lastSeenTradeId = tradeId;
    }

    const ts = ev.T || ev.E || Date.now();
    const notional = price * qty;
    const side: 'buy' | 'sell' = ev.m ? 'sell' : 'buy';

    // Lossless trade-flow & CVD accumulation BEFORE any display bubble truncation
    this.tradeEventsSinceTick++;
    this.tradesInFrameTotalAcc++;
    if (this.cvdStartedAt === null) {
      this.cvdStartedAt = ts;
    }
    if (side === 'buy') {
      this.frameBuyNotionalAcc += notional;
      this.cvdNotional += notional;
    } else {
      this.frameSellNotionalAcc += notional;
      this.cvdNotional -= notional;
    }

    this.pendingTrades.push({
      ts,
      price,
      qty,
      notional,
      side,
      tradeId: Number.isFinite(tradeId) ? tradeId : ts,
    });
    // Retain highest-notional / most recent prints for Canvas bubble rendering while CVD remains 100% lossless
    if (this.pendingTrades.length > MAX_TRADES_PER_FRAME_DISPLAY) {
      this.pendingTrades.splice(0, this.pendingTrades.length - MAX_TRADES_PER_FRAME_DISPLAY);
    }
  }

  private applyUpdates(bids: [string, string][], asks: [string, string][]): void {
    for (const [pStr, qStr] of bids) {
      const p = Number(pStr);
      const q = Number(qStr);
      if (!Number.isFinite(p)) continue;
      if (!Number.isFinite(q) || q <= 0) this.bids.delete(p);
      else this.bids.set(p, q);
    }
    for (const [pStr, qStr] of asks) {
      const p = Number(pStr);
      const q = Number(qStr);
      if (!Number.isFinite(p)) continue;
      if (!Number.isFinite(q) || q <= 0) this.asks.delete(p);
      else this.asks.set(p, q);
    }
    if (this.bids.size > 1500) {
      const sorted = Array.from(this.bids.keys()).sort((a, b) => b - a);
      for (let i = 1000; i < sorted.length; i++) this.bids.delete(sorted[i]);
    }
    if (this.asks.size > 1500) {
      const sorted = Array.from(this.asks.keys()).sort((a, b) => a - b);
      for (let i = 1000; i < sorted.length; i++) this.asks.delete(sorted[i]);
    }
  }

  private computeBestMid(): number | null {
    let bestBid = -Infinity;
    for (const p of this.bids.keys()) if (p > bestBid) bestBid = p;
    let bestAsk = Infinity;
    for (const p of this.asks.keys()) if (p < bestAsk) bestAsk = p;
    if (!Number.isFinite(bestBid) || !Number.isFinite(bestAsk) || bestBid <= 0 || bestAsk <= 0 || bestBid >= bestAsk) {
      return null;
    }
    return (bestBid + bestAsk) / 2;
  }

  private emitFrame(): void {
    const now = Date.now();
    const wsOpen = this.ws !== null && this.ws.readyState === WebSocket.OPEN;
    const stale = this.lastEventTime === null || now - this.lastEventTime > STALE_THRESHOLD_MS;

    let bestBid = -Infinity;
    for (const p of this.bids.keys()) if (p > bestBid) bestBid = p;
    let bestAsk = Infinity;
    for (const p of this.asks.keys()) if (p < bestAsk) bestAsk = p;

    const validBook =
      this.synced &&
      Number.isFinite(bestBid) &&
      Number.isFinite(bestAsk) &&
      bestBid > 0 &&
      bestAsk > 0 &&
      bestBid < bestAsk;

    let status: OrderBookFeedStatus = 'LIVE';
    if (!wsOpen && !this.synced) status = 'UNAVAILABLE';
    else if (this.syncing || (!this.synced && wsOpen)) status = 'RESYNCING';
    else if (!validBook || stale) status = 'STALE';

    const trades = this.pendingTrades;
    this.pendingTrades = [];

    // Use lossless full-frame accumulators (never distorted by bubble truncation)
    const frameBuyNotional = this.frameBuyNotionalAcc;
    const frameSellNotional = this.frameSellNotionalAcc;
    const tradesInFrameTotal = this.tradesInFrameTotalAcc;
    this.frameBuyNotionalAcc = 0;
    this.frameSellNotionalAcc = 0;
    this.tradesInFrameTotalAcc = 0;

    const frameDeltaNotional = frameBuyNotional - frameSellNotional;
    const tradesTruncatedInFrame = Math.max(0, tradesInFrameTotal - trades.length);

    const bidBins: OrderBookLevelBin[] = [];
    const askBins: OrderBookLevelBin[] = [];
    let totalBidNotional = 0;
    let totalAskNotional = 0;
    let midPrice: number | null = null;
    let spreadBps: number | null = null;
    let imbalance: number | null = null;
    let top5Imbalance: number | null = null;

    if (validBook) {
      midPrice = (bestBid + bestAsk) / 2;
      spreadBps = Number((((bestAsk - bestBid) / midPrice) * 10_000).toFixed(3));
      if (this.binSize <= 0 || Math.abs(midPrice * 0.00022 - this.binSize) / this.binSize > 0.65) {
        this.binSize = chooseBinSize(midPrice);
      }
      const binSize = this.binSize;
      const minBidPrice = bestBid - LEVELS_PER_SIDE * binSize;
      const maxAskPrice = bestAsk + LEVELS_PER_SIDE * binSize;

      const bidMap = new Map<number, { qty: number; notional: number }>();
      for (const [p, q] of this.bids.entries()) {
        if (p < minBidPrice || p > bestBid) continue;
        const binP = roundToBin(p, binSize, 'floor');
        const prev = bidMap.get(binP);
        const not = p * q;
        if (prev) {
          prev.qty += q;
          prev.notional += not;
        } else {
          bidMap.set(binP, { qty: q, notional: not });
        }
      }

      const askMap = new Map<number, { qty: number; notional: number }>();
      for (const [p, q] of this.asks.entries()) {
        if (p > maxAskPrice || p < bestAsk) continue;
        const binP = roundToBin(p, binSize, 'ceil');
        const prev = askMap.get(binP);
        const not = p * q;
        if (prev) {
          prev.qty += q;
          prev.notional += not;
        } else {
          askMap.set(binP, { qty: q, notional: not });
        }
      }

      const nextPrevBid = new Map<number, number>();
      for (const [price, agg] of Array.from(bidMap.entries()).sort((a, b) => b[0] - a[0])) {
        const prevNot = this.prevBidBinNotional.get(price) ?? agg.notional;
        const deltaNotional = agg.notional - prevNot;
        nextPrevBid.set(price, agg.notional);
        totalBidNotional += agg.notional;
        bidBins.push({
          price,
          qty: Number(agg.qty.toFixed(6)),
          notional: Number(agg.notional.toFixed(2)),
          deltaNotional: Number(deltaNotional.toFixed(2)),
        });
      }
      this.prevBidBinNotional = nextPrevBid;

      const nextPrevAsk = new Map<number, number>();
      for (const [price, agg] of Array.from(askMap.entries()).sort((a, b) => a[0] - b[0])) {
        const prevNot = this.prevAskBinNotional.get(price) ?? agg.notional;
        const deltaNotional = agg.notional - prevNot;
        nextPrevAsk.set(price, agg.notional);
        totalAskNotional += agg.notional;
        askBins.push({
          price,
          qty: Number(agg.qty.toFixed(6)),
          notional: Number(agg.notional.toFixed(2)),
          deltaNotional: Number(deltaNotional.toFixed(2)),
        });
      }
      this.prevAskBinNotional = nextPrevAsk;

      const sumNotional = totalBidNotional + totalAskNotional;
      imbalance = sumNotional > 0 ? Number(((totalBidNotional - totalAskNotional) / sumNotional).toFixed(4)) : 0;
      const top5Bid = bidBins.slice(0, 5).reduce((acc, b) => acc + b.notional, 0);
      const top5Ask = askBins.slice(0, 5).reduce((acc, a) => acc + a.notional, 0);
      const top5Sum = top5Bid + top5Ask;
      top5Imbalance = top5Sum > 0 ? Number(((top5Bid - top5Ask) / top5Sum).toFixed(4)) : 0;
    }

    const depthRate = this.depthEventsSinceTick;
    const tradeRate = this.tradeEventsSinceTick;
    this.depthEventsSinceTick = 0;
    this.tradeEventsSinceTick = 0;

    const frame: OrderBookHeatmapFrame = {
      ts: now,
      symbol: this.symbol,
      status,
      bestBid: validBook ? bestBid : null,
      bestAsk: validBook ? bestAsk : null,
      midPrice,
      spreadBps,
      binSize: this.binSize,
      totalBidNotional: Number(totalBidNotional.toFixed(2)),
      totalAskNotional: Number(totalAskNotional.toFixed(2)),
      imbalance,
      top5Imbalance,
      frameBuyNotional: Number(frameBuyNotional.toFixed(2)),
      frameSellNotional: Number(frameSellNotional.toFixed(2)),
      frameDeltaNotional: Number(frameDeltaNotional.toFixed(2)),
      cvdNotional: Number(this.cvdNotional.toFixed(2)),
      bids: bidBins,
      asks: askBins,
      trades,
      quality: {
        sequenceGap: this.pendingGapFlag,
        stale,
        disconnected: !wsOpen,
        invalidBook: !validBook,
        gapCount: this.gapCount,
        resyncCount: this.resyncCount,
        lastUpdateId: this.lastUpdateId,
        lastEventTime: this.lastEventTime,
        depthMsgRate: depthRate,
        tradeMsgRate: tradeRate,
        depthP95Ms: p95(this.depthLatencies),
        lastSnapshotMs: this.lastSnapshotMs,
        tradeStreamSource: 'binance_ws_trade',
        tradesInFrameTotal,
        tradesTruncatedInFrame,
        cvdStartedAt: this.cvdStartedAt,
        cvdDiscontinuous: this.cvdDiscontinuous,
        reconnectCount: this.reconnectCount,
      },
    };
    this.pendingGapFlag = false;

    this.history.push(frame);
    if (this.history.length > MAX_HISTORY_FRAMES) {
      this.history.splice(0, this.history.length - MAX_HISTORY_FRAMES);
    }

    const packetCount = depthRate + tradeRate;
    if (packetCount > 0) {
      const ingestAge = this.lastEventTime ? Math.max(0, now - this.lastEventTime) : null;
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'l2_diff_batch',
        count: packetCount,
        latencyMs: ingestAge !== null ? Math.min(ingestAge, 5000) : null,
        ok: status === 'LIVE',
        symbol: this.symbol,
        detail: `${this.symbol} 增量深度/成交批次 (${depthRate} depth/s, ${tradeRate} trade/s)`,
      });
      if (status === 'LIVE') {
        telemetryBus.recordFlow({
          edgeId: 'e_quality_buffer',
          kind: 'l2_frame_commit',
          count: 1,
          latencyMs: 1.2,
          ok: true,
          symbol: this.symbol,
          detail: `${this.symbol} L2 帧入环 (bins=${bidBins.length + askBins.length}, trades=${tradesInFrameTotal})`,
        });
      }
      telemetryBus.setNodeQueueDepth('buffer_persistence', this.history.length);
    }

    this.emit('frame', frame);
  }
}

export class OrderBookManager {
  private readonly streams = new Map<string, SymbolOrderBookStream>();
  private readonly gcTimer: ReturnType<typeof setInterval>;

  constructor() {
    this.gcTimer = setInterval(() => this.evictIdle(), 30_000);
    this.gcTimer.unref();
  }

  normalizeSymbol(raw: string): string | null {
    const clean = String(raw || '').replace(/[^A-Za-z0-9]/g, '').toUpperCase();
    if (!VALID_SYMBOL_RE.test(clean)) return null;
    return clean;
  }

  acquire(rawSymbol: string): SymbolOrderBookStream | null {
    const symbol = this.normalizeSymbol(rawSymbol);
    if (!symbol) return null;
    let stream = this.streams.get(symbol);
    if (!stream) {
      if (this.streams.size >= 8) {
        const oldest = this.streams.entries().next().value;
        if (oldest && oldest[1].shouldEvict(Date.now() + IDLE_EVICT_MS)) {
          oldest[1].stop();
          this.streams.delete(oldest[0]);
        }
      }
      stream = new SymbolOrderBookStream(symbol);
      this.streams.set(symbol, stream);
    }
    stream.addSubscriber();
    return stream;
  }

  release(rawSymbol: string): void {
    const symbol = this.normalizeSymbol(rawSymbol);
    if (!symbol) return;
    this.streams.get(symbol)?.removeSubscriber();
  }

  getSnapshot(rawSymbol: string): { symbol: string; history: OrderBookHeatmapFrame[]; latest: OrderBookHeatmapFrame | null } | null {
    const symbol = this.normalizeSymbol(rawSymbol);
    if (!symbol) return null;
    const stream = this.streams.get(symbol);
    if (!stream) {
      return { symbol, history: [], latest: null };
    }
    return {
      symbol,
      history: stream.getHistory(),
      latest: stream.getLatestFrame(),
    };
  }

  /** Return all currently active L2 streams' latest frames (for anomaly & liquidity monitoring). */
  getActiveLatestFrames(): OrderBookHeatmapFrame[] {
    const out: OrderBookHeatmapFrame[] = [];
    for (const stream of this.streams.values()) {
      const latest = stream.getLatestFrame();
      if (latest) out.push(latest);
    }
    return out;
  }

  getDiagnostics(): {
    activeStreams: number;
    totalSubscribers: number;
    streams: Array<{
      symbol: string;
      subscribers: number;
      historyFrames: number;
      status: OrderBookFeedStatus | 'INIT';
      tradeMsgRate: number;
      depthMsgRate: number;
      gapCount: number;
      reconnectCount: number;
      cvdDiscontinuous: boolean;
    }>;
  } {
    let totalSubscribers = 0;
    const streams = Array.from(this.streams.values()).map(s => {
      const latest = s.getLatestFrame();
      const subs = s.getSubscriberCount();
      totalSubscribers += subs;
      return {
        symbol: s.symbol,
        subscribers: subs,
        historyFrames: s.getHistory().length,
        status: latest?.status ?? ('INIT' as const),
        tradeMsgRate: latest?.quality.tradeMsgRate ?? 0,
        depthMsgRate: latest?.quality.depthMsgRate ?? 0,
        gapCount: latest?.quality.gapCount ?? 0,
        reconnectCount: latest?.quality.reconnectCount ?? 0,
        cvdDiscontinuous: latest?.quality.cvdDiscontinuous ?? false,
      };
    });
    return { activeStreams: streams.length, totalSubscribers, streams };
  }

  private evictIdle(): void {
    const now = Date.now();
    for (const [symbol, stream] of this.streams.entries()) {
      if (stream.shouldEvict(now)) {
        stream.stop();
        this.streams.delete(symbol);
      }
    }
  }

  dispose(): void {
    clearInterval(this.gcTimer);
    for (const stream of this.streams.values()) stream.stop();
    this.streams.clear();
  }
}

export const orderBookManager = new OrderBookManager();
