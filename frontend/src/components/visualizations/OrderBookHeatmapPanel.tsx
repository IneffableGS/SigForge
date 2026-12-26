import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pause, Play, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import type { MarketSymbol } from '../../types';
import type { LiveOrderBookQuote, PositionChartOverlay } from '../../types/cockpit';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import {
  formatNotionalShort,
  formatPriceAdaptive,
  formatUtcClock,
  usePageVisible,
  useSystemReducedMotion,
  VizStatusTag,
  type DataFeedState,
} from './vizUtils';

interface OrderBookLevelBin {
  price: number;
  qty: number;
  notional: number;
  deltaNotional: number;
}

interface OrderBookTradePrint {
  ts: number;
  price: number;
  qty: number;
  notional: number;
  side: 'buy' | 'sell';
  tradeId: number;
}

interface OrderBookQualityFlags {
  sequenceGap: boolean;
  stale: boolean;
  disconnected: boolean;
  invalidBook: boolean;
  gapCount: number;
  resyncCount: number;
  lastUpdateId: number | null;
  lastEventTime: number | null;
  depthMsgRate?: number;
  tradeMsgRate?: number;
  depthP95Ms?: number | null;
  lastSnapshotMs?: number | null;
  tradeStreamSource?: string;
  tradesInFrameTotal?: number;
  tradesTruncatedInFrame?: number;
  cvdStartedAt?: number | null;
  cvdDiscontinuous?: boolean;
  reconnectCount?: number;
}

interface OrderBookHeatmapFrame {
  ts: number;
  symbol: string;
  status: 'LIVE' | 'RESYNCING' | 'STALE' | 'UNAVAILABLE';
  bestBid: number | null;
  bestAsk: number | null;
  midPrice: number | null;
  spreadBps: number | null;
  binSize: number;
  totalBidNotional: number;
  totalAskNotional: number;
  imbalance: number | null;
  top5Imbalance?: number | null;
  frameBuyNotional?: number;
  frameSellNotional?: number;
  frameDeltaNotional?: number;
  cvdNotional?: number;
  bids: OrderBookLevelBin[];
  asks: OrderBookLevelBin[];
  trades: OrderBookTradePrint[];
  quality: OrderBookQualityFlags;
}

interface HoverReadout {
  frame: OrderBookHeatmapFrame;
  price: number;
  bidLevel: OrderBookLevelBin | null;
  askLevel: OrderBookLevelBin | null;
  mouseX: number;
  mouseY: number;
}

const QUICK_SYMBOLS: MarketSymbol[] = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'DOGE/USDT'];
const WINDOW_OPTIONS = [60, 120, 240, 360] as const;
const MAX_LOCAL_FRAMES = 420;

const mono = 'font-code tabular-nums';

/** Map normalized liquidity intensity [0, 1] to Bookmap-inspired light-grid colors (high legibility on white). */
function bidHeatColor(norm: number): string {
  const t = Math.max(0, Math.min(1, Math.pow(norm, 0.62)));
  if (t < 0.04) return 'rgba(13, 122, 80, 0.04)';
  if (t < 0.45) {
    // Pale mint -> clinical jade
    const u = t / 0.45;
    const r = Math.round(235 - u * 165);
    const g = Math.round(248 - u * 72);
    const b = Math.round(241 - u * 108);
    return `rgba(${r}, ${g}, ${b}, ${(0.28 + u * 0.48).toFixed(2)})`;
  }
  // Jade -> deep liquidity teal-blue highlight (institutional whale wall)
  const u = (t - 0.45) / 0.55;
  const r = Math.round(70 - u * 64);
  const g = Math.round(176 - u * 78);
  const b = Math.round(133 + u * 78);
  return `rgba(${r}, ${g}, ${b}, ${(0.76 + u * 0.22).toFixed(2)})`;
}

function askHeatColor(norm: number): string {
  const t = Math.max(0, Math.min(1, Math.pow(norm, 0.62)));
  if (t < 0.04) return 'rgba(194, 44, 68, 0.04)';
  if (t < 0.45) {
    // Pale rose-ochre -> warm crimson
    const u = t / 0.45;
    const r = Math.round(253 - u * 25);
    const g = Math.round(237 - u * 115);
    const b = Math.round(239 - u * 125);
    return `rgba(${r}, ${g}, ${b}, ${(0.28 + u * 0.48).toFixed(2)})`;
  }
  // Crimson -> deep burgundy-amber wall
  const u = (t - 0.45) / 0.55;
  const r = Math.round(228 - u * 48);
  const g = Math.round(122 - u * 88);
  const b = Math.round(114 - u * 64);
  return `rgba(${r}, ${g}, ${b}, ${(0.76 + u * 0.22).toFixed(2)})`;
}

export interface OrderBookHeatmapPanelProps {
  compact?: boolean;
  /** Compact embedded mode inside the cockpit split layout (single-row micro-readout & slim toolbar). */
  embedded?: boolean;
  canvasHeight?: number;
  /** Active position price lines for the currently selected contract. */
  positionOverlay?: PositionChartOverlay | null;
  showPositionLines?: boolean;
  /** Emit latest real L2 quote summary upward (e.g., to display live spread context during position close). */
  onLiveQuote?: (quote: LiveOrderBookQuote | null) => void;
}

export const OrderBookHeatmapPanel: React.FC<OrderBookHeatmapPanelProps> = ({
  compact = false,
  embedded = false,
  canvasHeight,
  positionOverlay = null,
  showPositionLines = true,
  onLiveQuote,
}) => {
  const { selectedSymbol, setSelectedSymbol } = useSigForge();
  const { locale, t } = useI18n();
  const sysReducedMotion = useSystemReducedMotion();
  const pageVisible = usePageVisible();
  const onLiveQuoteRef = useRef(onLiveQuote);
  onLiveQuoteRef.current = onLiveQuote;

  const [windowSec, setWindowSec] = useState<number>(120);
  const [valueMode, setValueMode] = useState<'notional' | 'qty'>('notional');
  const [priceZoom, setPriceZoom] = useState<number>(1);
  const [paused, setPaused] = useState<boolean>(false);
  const [reduceMotion, setReduceMotion] = useState<boolean>(false);
  const [showDiagnostics, setShowDiagnostics] = useState<boolean>(false);
  const [replayOffset, setReplayOffset] = useState<number>(0); // 0 = live edge, >0 = frames back
  const [queuedWhilePaused, setQueuedWhilePaused] = useState<number>(0);
  const [connState, setConnState] = useState<DataFeedState>('IDLE');
  const [frameCount, setFrameCount] = useState<number>(0);
  const [latestFrame, setLatestFrame] = useState<OrderBookHeatmapFrame | null>(null);
  const [hover, setHover] = useState<HoverReadout | null>(null);

  const pausedRef = useRef<boolean>(paused);
  pausedRef.current = paused;
  const framesRef = useRef<OrderBookHeatmapFrame[]>([]);
  const dirtyRef = useRef<boolean>(true);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewportMetaRef = useRef<{
    minPrice: number;
    maxPrice: number;
    plotLeft: number;
    plotTop: number;
    plotWidth: number;
    plotHeight: number;
    visibleFrames: OrderBookHeatmapFrame[];
  } | null>(null);

  const cleanSymbol = useMemo(() => selectedSymbol.replace('/', '').toUpperCase(), [selectedSymbol]);
  const effectiveReducedMotion = sysReducedMotion || reduceMotion;
  const resolvedCanvasHeight = canvasHeight ?? (embedded ? 276 : compact ? 350 : 430);
  const symbolChips = useMemo(() => {
    if (QUICK_SYMBOLS.includes(selectedSymbol)) return QUICK_SYMBOLS;
    return [selectedSymbol, ...QUICK_SYMBOLS.slice(0, 5)];
  }, [selectedSymbol]);

  // Subscribe to real Binance L2 SSE stream for selectedSymbol
  useEffect(() => {
    if (typeof window === 'undefined' || typeof EventSource === 'undefined') return;
    framesRef.current = [];
    setFrameCount(0);
    setLatestFrame(null);
    onLiveQuoteRef.current?.(null);
    setReplayOffset(0);
    setHover(null);
    setConnState('RESYNCING');
    dirtyRef.current = true;

    const emitQuote = (frame: OrderBookHeatmapFrame | null) => {
      if (!onLiveQuoteRef.current) return;
      if (!frame) {
        onLiveQuoteRef.current(null);
        return;
      }
      onLiveQuoteRef.current({
        symbol: frame.symbol,
        status: frame.status,
        bestBid: frame.bestBid,
        bestAsk: frame.bestAsk,
        midPrice: frame.midPrice,
        spreadBps: frame.spreadBps,
        totalBidNotional: frame.totalBidNotional,
        totalAskNotional: frame.totalAskNotional,
        imbalance: frame.imbalance,
        ts: frame.ts,
      });
    };

    const es = new EventSource(`/api/stream/orderbook?symbol=${encodeURIComponent(cleanSymbol)}`);

    es.addEventListener('history', (ev: MessageEvent) => {
      try {
        const payload = JSON.parse(ev.data) as { frames?: OrderBookHeatmapFrame[] };
        if (Array.isArray(payload.frames)) {
          framesRef.current = payload.frames.slice(-MAX_LOCAL_FRAMES);
          const last = framesRef.current[framesRef.current.length - 1] ?? null;
          setFrameCount(framesRef.current.length);
          setLatestFrame(last);
          emitQuote(last);
          setConnState(last ? last.status : 'RESYNCING');
          dirtyRef.current = true;
        }
      } catch {
        // ignore malformed frame
      }
    });

    es.addEventListener('frame', (ev: MessageEvent) => {
      try {
        const frame = JSON.parse(ev.data) as OrderBookHeatmapFrame;
        const arr = framesRef.current;
        const wasFull = arr.length >= MAX_LOCAL_FRAMES;
        arr.push(frame);
        if (arr.length > MAX_LOCAL_FRAMES) {
          arr.splice(0, arr.length - MAX_LOCAL_FRAMES);
        }
        setFrameCount(arr.length);
        setLatestFrame(frame);
        emitQuote(frame);
        setConnState(frame.status);
        if (pausedRef.current) {
          // Keep the paused observation frame strictly pinned instead of drifting forward as new frames arrive
          setQueuedWhilePaused(q => q + 1);
          if (!wasFull) {
            setReplayOffset(off => Math.min(Math.max(0, arr.length - 1), off + 1));
          }
        } else {
          dirtyRef.current = true;
        }
      } catch {
        // ignore
      }
    });

    es.onerror = () => {
      setConnState('UNAVAILABLE');
      dirtyRef.current = true;
    };

    return () => {
      es.close();
      onLiveQuoteRef.current?.(null);
    };
  }, [cleanSymbol]);

  const effectiveState: DataFeedState = useMemo(() => {
    if (paused || replayOffset > 0) return 'REPLAY';
    return connState;
  }, [paused, replayOffset, connState]);

  const drawCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(320, Math.floor(container.clientWidth));
    const height = resolvedCanvasHeight;
    if (canvas.width !== Math.floor(width * dpr) || canvas.height !== Math.floor(height * dpr)) {
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.save();
    ctx.scale(dpr, dpr);

    // Crisp white canvas per DESIGN.md
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, width, height);

    const plotLeft = 10;
    const plotTop = 18;
    const axisRightWidth = 76;
    const domWidth = 88;
    const axisBottomHeight = 28;
    const plotWidth = Math.max(160, width - plotLeft - domWidth - axisRightWidth - 12);
    const plotHeight = height - plotTop - axisBottomHeight;
    const domLeft = plotLeft + plotWidth + 6;
    const axisRightLeft = domLeft + domWidth + 6;

    const allFrames = framesRef.current;
    const maxOffset = Math.max(0, allFrames.length - 1);
    const safeOffset = paused || replayOffset > 0 ? Math.min(maxOffset, replayOffset) : 0;
    const endIdx = allFrames.length - safeOffset;
    const startIdx = Math.max(0, endIdx - windowSec);
    const visible = allFrames.slice(startIdx, endIdx);

    if (visible.length === 0) {
      ctx.fillStyle = '#6b6b6b';
      ctx.font = '13px "Source Serif 4 Variable", "Noto Serif SC Variable", Georgia, serif';
      ctx.textAlign = 'center';
      ctx.fillText(
        t('viz.heatmap.syncing', { symbol: selectedSymbol }),
        plotLeft + plotWidth / 2,
        plotTop + plotHeight / 2,
      );
      ctx.restore();
      return;
    }

    // Determine reference mid price & adaptive price window
    let lastValidMid: number | null = null;
    let maxBinSize = 0.01;
    let pMinRaw = Infinity;
    let pMaxRaw = -Infinity;
    let maxLevelValue = 0;

    for (const f of visible) {
      if (f.midPrice !== null) {
        lastValidMid = f.midPrice;
        if (f.binSize > maxBinSize) maxBinSize = f.binSize;
      }
      for (const b of f.bids) {
        const val = valueMode === 'notional' ? b.notional : b.qty;
        if (val > maxLevelValue) maxLevelValue = val;
        if (b.price < pMinRaw) pMinRaw = b.price;
      }
      for (const a of f.asks) {
        const val = valueMode === 'notional' ? a.notional : a.qty;
        if (val > maxLevelValue) maxLevelValue = val;
        if (a.price > pMaxRaw) pMaxRaw = a.price;
      }
    }

    if (lastValidMid === null) {
      ctx.fillStyle = '#9a5c0a';
      ctx.font = '13px "JetBrains Mono Variable", monospace';
      ctx.textAlign = 'center';
      ctx.fillText(
        t('viz.heatmap.unavailable'),
        plotLeft + plotWidth / 2,
        plotTop + plotHeight / 2,
      );
      ctx.restore();
      return;
    }

    const baseHalfSpan = Math.max(lastValidMid * 0.0042, maxBinSize * 18);
    const halfSpan = baseHalfSpan / priceZoom;
    const minPrice = lastValidMid - halfSpan;
    const maxPrice = lastValidMid + halfSpan;
    const priceSpan = Math.max(1e-9, maxPrice - minPrice);

    const priceToY = (p: number) => plotTop + ((maxPrice - p) / priceSpan) * plotHeight;

    // Subtle precision horizontal grid lines
    ctx.strokeStyle = '#f0f0ef';
    ctx.lineWidth = 1;
    const yTicks = 8;
    for (let i = 0; i <= yTicks; i++) {
      const y = plotTop + (i / yTicks) * plotHeight;
      ctx.beginPath();
      ctx.moveTo(plotLeft, Math.round(y) + 0.5);
      ctx.lineTo(plotLeft + plotWidth, Math.round(y) + 0.5);
      ctx.stroke();
    }

    // Clip to heatmap plot region
    ctx.save();
    ctx.beginPath();
    ctx.rect(plotLeft, plotTop, plotWidth, plotHeight);
    ctx.clip();

    const slots = Math.max(20, windowSec);
    const colW = plotWidth / slots;
    const scaleNorm = Math.max(1e-6, maxLevelValue * 0.85);

    // 1. Render Liquidity Heatmap Columns + Explicit Gap / Stale Markers
    for (let i = 0; i < visible.length; i++) {
      const f = visible[i];
      const slotIndex = slots - visible.length + i;
      const x = plotLeft + slotIndex * colW;
      const w = Math.max(1.2, colW + 0.45);

      // Explicitly flag sequence gap / stale / disconnected / invalid frames — never interpolate over them
      if (f.status !== 'LIVE' || f.quality.sequenceGap || f.quality.invalidBook) {
        ctx.fillStyle = f.quality.sequenceGap ? 'rgba(194, 44, 68, 0.14)' : 'rgba(154, 92, 10, 0.12)';
        ctx.fillRect(x, plotTop, w, plotHeight);
        ctx.strokeStyle = f.quality.sequenceGap ? '#c22c44' : '#9a5c0a';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x + w * 0.5, plotTop);
        ctx.lineTo(x + w * 0.5, plotTop + plotHeight);
        ctx.stroke();
        continue;
      }

      const binH = Math.max(2, (f.binSize / priceSpan) * plotHeight);

      for (const b of f.bids) {
        if (b.price + f.binSize < minPrice || b.price > maxPrice) continue;
        const y = priceToY(b.price + f.binSize);
        const val = valueMode === 'notional' ? b.notional : b.qty;
        ctx.fillStyle = bidHeatColor(val / scaleNorm);
        ctx.fillRect(x, y, w, binH + 0.4);
      }

      for (const a of f.asks) {
        if (a.price < minPrice || a.price - f.binSize > maxPrice) continue;
        const y = priceToY(a.price);
        const val = valueMode === 'notional' ? a.notional : a.qty;
        ctx.fillStyle = askHeatColor(val / scaleNorm);
        ctx.fillRect(x, y, w, binH + 0.4);
      }
    }

    // 2. Overlay Best Bid, Best Ask, and Midprice step paths (breaking path cleanly on gaps/stale)
    const drawSeries = (getter: (f: OrderBookHeatmapFrame) => number | null, color: string, lineWidth: number, dash?: number[]) => {
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = lineWidth;
      if (dash) ctx.setLineDash(dash);
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < visible.length; i++) {
        const f = visible[i];
        const val = f.status === 'LIVE' ? getter(f) : null;
        if (val === null) {
          started = false;
          continue;
        }
        const slotIndex = slots - visible.length + i;
        const x = plotLeft + (slotIndex + 0.5) * colW;
        const y = priceToY(val);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
      ctx.restore();
    };

    drawSeries(f => f.bestBid, '#0d7a50', 1.4);
    drawSeries(f => f.bestAsk, '#c22c44', 1.4);
    drawSeries(f => f.midPrice, '#0462d3', 1.15, [3, 3]);

    // 3. Overlay actual aggressive AggTrade prints (Bookmap trade bubbles)
    for (let i = 0; i < visible.length; i++) {
      const f = visible[i];
      if (!f.trades.length) continue;
      const slotIndex = slots - visible.length + i;
      const cx = plotLeft + (slotIndex + 0.5) * colW;
      // Aggregate trades by side inside this second if high frequency to stay legible
      for (const tr of f.trades.slice(-14)) {
        if (tr.price < minPrice || tr.price > maxPrice) continue;
        const cy = priceToY(tr.price);
        const radius = Math.max(2.2, Math.min(9.5, Math.log10(Math.max(100, tr.notional)) * 1.45 - 1.5));
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, Math.PI * 2);
        ctx.fillStyle = tr.side === 'buy' ? 'rgba(13, 122, 80, 0.72)' : 'rgba(194, 44, 68, 0.72)';
        ctx.fill();
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 0.9;
        ctx.stroke();
      }
    }

    // 3b. Overlay active position price reference lines (Entry / Liq / SL / TP) when inside visible price range
    if (showPositionLines && positionOverlay) {
      const levels: Array<{ price: number | null; label: string; color: string; dash: number[] }> = [
        { price: positionOverlay.entry, label: `ENTRY ${positionOverlay.side}`, color: '#0462d3', dash: [4, 3] },
        { price: positionOverlay.liq, label: 'LIQ', color: '#c22c44', dash: [6, 3] },
        { price: positionOverlay.stop, label: 'SL', color: '#9a5c0a', dash: [2, 2] },
        { price: positionOverlay.take, label: 'TP', color: '#0d7a50', dash: [4, 3] },
      ];
      for (const lv of levels) {
        if (lv.price === null || !Number.isFinite(lv.price) || lv.price < minPrice || lv.price > maxPrice) continue;
        const ly = Math.round(priceToY(lv.price)) + 0.5;
        ctx.save();
        ctx.strokeStyle = lv.color;
        ctx.lineWidth = 1.1;
        ctx.setLineDash(lv.dash);
        ctx.beginPath();
        ctx.moveTo(plotLeft, ly);
        ctx.lineTo(plotLeft + plotWidth, ly);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = '9.5px "JetBrains Mono Variable", monospace';
        const tagText = `${lv.label} ${formatPriceAdaptive(lv.price)}`;
        const tw = ctx.measureText(tagText).width + 8;
        ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
        ctx.fillRect(plotLeft + 4, ly - 13, tw, 12);
        ctx.strokeStyle = lv.color;
        ctx.lineWidth = 0.75;
        ctx.strokeRect(plotLeft + 4, ly - 13, tw, 12);
        ctx.fillStyle = lv.color;
        ctx.textAlign = 'left';
        ctx.fillText(tagText, plotLeft + 8, ly - 4);
        ctx.restore();
      }
    }

    ctx.restore(); // end heatmap clip

    // Plot border
    ctx.strokeStyle = '#e5e7eb';
    ctx.lineWidth = 1;
    ctx.strokeRect(plotLeft + 0.5, plotTop + 0.5, plotWidth, plotHeight);

    // 4. Right-Side Live DOM Resting Liquidity Profile + Delta Pull/Add Indicators
    const refFrame = visible[visible.length - 1];
    ctx.fillStyle = '#fafafa';
    ctx.fillRect(domLeft, plotTop, domWidth, plotHeight);
    ctx.strokeStyle = '#e5e7eb';
    ctx.strokeRect(domLeft + 0.5, plotTop + 0.5, domWidth, plotHeight);

    if (refFrame && refFrame.status === 'LIVE') {
      const domMax = Math.max(
        1e-6,
        ...refFrame.bids.map(b => (valueMode === 'notional' ? b.notional : b.qty)),
        ...refFrame.asks.map(a => (valueMode === 'notional' ? a.notional : a.qty)),
      );
      const binH = Math.max(2, (refFrame.binSize / priceSpan) * plotHeight);

      ctx.save();
      ctx.beginPath();
      ctx.rect(domLeft + 1, plotTop + 1, domWidth - 2, plotHeight - 2);
      ctx.clip();

      for (const b of refFrame.bids) {
        if (b.price + refFrame.binSize < minPrice || b.price > maxPrice) continue;
        const val = valueMode === 'notional' ? b.notional : b.qty;
        const barW = Math.max(1.5, (val / domMax) * (domWidth - 8));
        const y = priceToY(b.price + refFrame.binSize);
        ctx.fillStyle = 'rgba(13, 122, 80, 0.28)';
        ctx.fillRect(domLeft + 2, y, barW, Math.max(1.5, binH - 0.5));
        // Added (+) vs pulled (-) liquidity tick at bar edge
        if (Math.abs(b.deltaNotional) > 10_000) {
          ctx.fillStyle = b.deltaNotional > 0 ? '#0d7a50' : '#9a5c0a';
          ctx.fillRect(domLeft + 2 + barW - 2, y, 2, Math.max(1.5, binH - 0.5));
        }
      }

      for (const a of refFrame.asks) {
        if (a.price < minPrice || a.price - refFrame.binSize > maxPrice) continue;
        const val = valueMode === 'notional' ? a.notional : a.qty;
        const barW = Math.max(1.5, (val / domMax) * (domWidth - 8));
        const y = priceToY(a.price);
        ctx.fillStyle = 'rgba(194, 44, 68, 0.28)';
        ctx.fillRect(domLeft + 2, y, barW, Math.max(1.5, binH - 0.5));
        if (Math.abs(a.deltaNotional) > 10_000) {
          ctx.fillStyle = a.deltaNotional > 0 ? '#c22c44' : '#9a5c0a';
          ctx.fillRect(domLeft + 2 + barW - 2, y, 2, Math.max(1.5, binH - 0.5));
        }
      }

      ctx.restore();
    }

    // DOM header label
    ctx.fillStyle = '#5c5c5c';
    ctx.font = '10px "JetBrains Mono Variable", monospace';
    ctx.textAlign = 'left';
    ctx.fillText('DOM DEPTH', domLeft + 4, plotTop - 5);

    // 5. Price Y-Axis Labels
    ctx.fillStyle = '#5c5c5c';
    ctx.font = '11px "JetBrains Mono Variable", monospace';
    ctx.textAlign = 'left';
    for (let i = 0; i <= yTicks; i++) {
      const p = maxPrice - (i / yTicks) * priceSpan;
      const y = plotTop + (i / yTicks) * plotHeight;
      ctx.fillText(formatPriceAdaptive(p), axisRightLeft, y + 3.5);
    }

    // Highlight current mid price on axis
    if (refFrame?.midPrice !== null && refFrame?.midPrice !== undefined) {
      const midY = priceToY(refFrame.midPrice);
      if (midY >= plotTop && midY <= plotTop + plotHeight) {
        ctx.fillStyle = '#0462d3';
        ctx.fillRect(axisRightLeft - 4, midY - 8, axisRightWidth, 16);
        ctx.fillStyle = '#ffffff';
        ctx.fillText(formatPriceAdaptive(refFrame.midPrice), axisRightLeft, midY + 3.5);
      }
    }

    // 6. Time X-Axis Labels
    ctx.fillStyle = '#6b6b6b';
    ctx.font = '10.5px "JetBrains Mono Variable", monospace';
    ctx.textAlign = 'center';
    const xTickCount = 6;
    for (let t = 0; t <= xTickCount; t++) {
      const idx = Math.min(visible.length - 1, Math.floor((t / xTickCount) * (visible.length - 1)));
      const f = visible[idx];
      if (!f) continue;
      const slotIndex = slots - visible.length + idx;
      const x = plotLeft + (slotIndex + 0.5) * colW;
      ctx.fillText(formatUtcClock(f.ts, true), x, plotTop + plotHeight + 17);
    }

    // 7. Crosshair overlay on hover
    if (hover && hover.mouseX >= plotLeft && hover.mouseX <= plotLeft + plotWidth && hover.mouseY >= plotTop && hover.mouseY <= plotTop + plotHeight) {
      ctx.save();
      ctx.strokeStyle = '#141414';
      ctx.lineWidth = 0.8;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(hover.mouseX, plotTop);
      ctx.lineTo(hover.mouseX, plotTop + plotHeight);
      ctx.moveTo(plotLeft, hover.mouseY);
      ctx.lineTo(plotLeft + plotWidth, hover.mouseY);
      ctx.stroke();
      ctx.restore();
    }

    viewportMetaRef.current = {
      minPrice,
      maxPrice,
      plotLeft,
      plotTop,
      plotWidth,
      plotHeight,
      visibleFrames: visible,
    };

    ctx.restore();
  }, [windowSec, valueMode, priceZoom, paused, replayOffset, hover, t, selectedSymbol, resolvedCanvasHeight, positionOverlay, showPositionLines]);

  // Decoupled demand-driven RAF loop (skips rendering when page hidden or nothing changed)
  useEffect(() => {
    if (typeof window === 'undefined') return;
    dirtyRef.current = true;
    let rafId = 0;
    let lastRender = 0;
    const minFrameMs = effectiveReducedMotion ? 500 : 120;

    const loop = (ts: number) => {
      if (pageVisible && dirtyRef.current && ts - lastRender >= minFrameMs) {
        dirtyRef.current = false;
        lastRender = ts;
        drawCanvas();
      }
      rafId = window.requestAnimationFrame(loop);
    };
    rafId = window.requestAnimationFrame(loop);

    const ro = new ResizeObserver(() => {
      dirtyRef.current = true;
    });
    if (containerRef.current) ro.observe(containerRef.current);

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, [drawCanvas, pageVisible, effectiveReducedMotion]);

  const handleMouseMove = (ev: React.MouseEvent<HTMLCanvasElement>) => {
    const meta = viewportMetaRef.current;
    const canvas = canvasRef.current;
    if (!meta || !canvas || meta.visibleFrames.length === 0) return;
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    if (mx < meta.plotLeft || mx > meta.plotLeft + meta.plotWidth || my < meta.plotTop || my > meta.plotTop + meta.plotHeight) {
      setHover(null);
      dirtyRef.current = true;
      return;
    }

    const slots = Math.max(20, windowSec);
    const slotFrac = ((mx - meta.plotLeft) / meta.plotWidth) * slots;
    const frameIdx = Math.floor(slotFrac - (slots - meta.visibleFrames.length));
    const frame = meta.visibleFrames[frameIdx];
    if (!frame) {
      setHover(null);
      return;
    }

    const price = meta.maxPrice - ((my - meta.plotTop) / meta.plotHeight) * (meta.maxPrice - meta.minPrice);
    const bidLevel = frame.bids.find(b => price >= b.price && price <= b.price + frame.binSize) ?? null;
    const askLevel = frame.asks.find(a => price <= a.price && price >= a.price - frame.binSize) ?? null;
    setHover({ frame, price, bidLevel, askLevel, mouseX: mx, mouseY: my });
    dirtyRef.current = true;
  };

  const handleWheel = (ev: React.WheelEvent<HTMLCanvasElement>) => {
    ev.preventDefault();
    setPriceZoom(prev => {
      const next = ev.deltaY < 0 ? prev * 1.15 : prev / 1.15;
      return Number(Math.max(0.5, Math.min(3.5, next)).toFixed(2));
    });
    dirtyRef.current = true;
  };

  const displayedFrame = hover?.frame ?? (replayOffset > 0 ? framesRef.current[Math.max(0, framesRef.current.length - 1 - replayOffset)] : latestFrame);
  const maxReplay = Math.max(0, frameCount - 1);

  const imbalancePct = displayedFrame?.imbalance != null ? displayedFrame.imbalance * 100 : null;
  const bidSharePct =
    displayedFrame && displayedFrame.totalBidNotional + displayedFrame.totalAskNotional > 0
      ? (displayedFrame.totalBidNotional / (displayedFrame.totalBidNotional + displayedFrame.totalAskNotional)) * 100
      : 50;

  const controlsBar = (
    <div className="flex flex-wrap items-center gap-1.5">
      {!compact && !embedded && (
        <div role="group" aria-label={t('viz.heatmap.symbolGroup')} className="flex flex-wrap items-center border border-line bg-canvas">
          {symbolChips.map(sym => (
            <button
              key={sym}
              type="button"
              aria-pressed={selectedSymbol === sym}
              onClick={() => setSelectedSymbol(sym)}
              className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
            >
              {sym.replace('/USDT', '')}
            </button>
          ))}
        </div>
      )}

      <div role="group" aria-label={t('viz.heatmap.windowGroup')} className="flex items-center border border-line bg-canvas">
        {WINDOW_OPTIONS.map(sec => (
          <button
            key={sec}
            type="button"
            aria-pressed={windowSec === sec}
            onClick={() => { setWindowSec(sec); dirtyRef.current = true; }}
            className="px-1.5 py-0.5 text-[11px] font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
          >
            {sec}s
          </button>
        ))}
      </div>

      <div role="group" aria-label={t('viz.heatmap.unitGroup')} className="flex items-center border border-line bg-canvas">
        <button
          type="button"
          aria-pressed={valueMode === 'notional'}
          onClick={() => { setValueMode('notional'); dirtyRef.current = true; }}
          className="px-1.5 py-0.5 text-[11px] aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
        >
          {t('viz.heatmap.unitNotional')}
        </button>
        <button
          type="button"
          aria-pressed={valueMode === 'qty'}
          onClick={() => { setValueMode('qty'); dirtyRef.current = true; }}
          className="px-1.5 py-0.5 text-[11px] aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
        >
          {t('viz.heatmap.unitQty')}
        </button>
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          className="sf-btn sf-btn-secondary sf-btn-sm !px-1.5"
          onClick={() => { setPriceZoom(z => Number(Math.min(3.5, z * 1.25).toFixed(2))); dirtyRef.current = true; }}
          title={t('viz.heatmap.zoomInTitle')}
          aria-label={t('viz.heatmap.zoomInLabel')}
        >
          <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          className="sf-btn sf-btn-secondary sf-btn-sm !px-1.5"
          onClick={() => { setPriceZoom(z => Number(Math.max(0.5, z / 1.25).toFixed(2))); dirtyRef.current = true; }}
          title={t('viz.heatmap.zoomOutTitle')}
          aria-label={t('viz.heatmap.zoomOutLabel')}
        >
          <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          data-testid="heatmap-pause-toggle"
          className="sf-btn sf-btn-secondary sf-btn-sm"
          aria-pressed={paused}
          onClick={() => {
            setPaused(p => {
              const next = !p;
              if (!next) {
                setReplayOffset(0);
                setQueuedWhilePaused(0);
              }
              dirtyRef.current = true;
              return next;
            });
          }}
        >
          {paused ? <Play className="w-3 h-3" aria-hidden="true" /> : <Pause className="w-3 h-3" aria-hidden="true" />}
          <span>{paused ? t('viz.heatmap.resume') : t('viz.heatmap.pause')}</span>
        </button>
        {!embedded && (
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-pressed={reduceMotion}
            onClick={() => setReduceMotion(v => !v)}
          >
            {t('viz.heatmap.lowMotion')}
          </button>
        )}
      </div>
    </div>
  );

  const canvasAndFooter = (
    <>
      {/* Main Bookmap Canvas Container */}
      <div className={embedded ? 'relative px-2 pt-1.5' : 'mt-4 relative'} ref={containerRef}>
        <canvas
          ref={canvasRef}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => { setHover(null); dirtyRef.current = true; }}
          onWheel={handleWheel}
          className="block w-full cursor-crosshair select-none"
          role="img"
          aria-label={t('viz.heatmap.canvasAria', { symbol: selectedSymbol })}
        />

        {/* Hover precision inspector */}
        {hover && (
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-5 gap-y-1 border-t border-line pt-1.5 px-2 text-xs text-ink-3">
            <span className={mono}>
              {formatUtcClock(hover.frame.ts, true)} UTC · {t('viz.heatmap.priceLabel')} {formatPriceAdaptive(hover.price)} ·{' '}
              <strong className="text-ink">{hover.frame.status}</strong>
            </span>
            <span className={mono}>
              {hover.bidLevel
                ? `${t('viz.heatmap.bidBin')}: ${formatNotionalShort(hover.bidLevel.notional)} (${hover.bidLevel.qty.toFixed(3)} · Δ ${formatNotionalShort(hover.bidLevel.deltaNotional)})`
                : hover.askLevel
                  ? `${t('viz.heatmap.askBin')}: ${formatNotionalShort(hover.askLevel.notional)} (${hover.askLevel.qty.toFixed(3)} · Δ ${formatNotionalShort(hover.askLevel.deltaNotional)})`
                  : t('viz.heatmap.noRestingBin')}
            </span>
            <span className={mono}>
              {t('viz.heatmap.tradesInSec')}: {hover.frame.trades.length}
              {hover.frame.quality.sequenceGap && (
                <span className="ml-2 text-down font-semibold">{t('viz.heatmap.seqGapBadge')}</span>
              )}
            </span>
          </div>
        )}
      </div>

      {/* Historical Scrubber + Legend Row */}
      <div className={`${embedded ? 'mt-1.5 px-4 py-2' : 'mt-3 pt-3'} flex flex-wrap items-center justify-between gap-3 border-t border-line text-xs text-ink-3`}>
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <label className="flex items-center gap-2">
            <span className="whitespace-nowrap">{t('viz.heatmap.lookback')}</span>
            <input
              type="range"
              min={0}
              max={maxReplay}
              value={Math.min(maxReplay, replayOffset)}
              disabled={maxReplay === 0}
              onChange={e => {
                const v = Number(e.target.value);
                setReplayOffset(v);
                if (v > 0) setPaused(true);
                dirtyRef.current = true;
              }}
              className="w-28 sm:w-36 accent-tide"
            />
            <span className={mono}>
              {replayOffset === 0 ? t('viz.heatmap.liveEdge') : `-${replayOffset}s`}
            </span>
          </label>
          {(paused || replayOffset > 0) && (
            <>
              <span className={`${mono} text-[11px] text-warn`} data-testid="heatmap-paused-vs-live-status">
                {`${getObservatoryCopy(locale).liveObs.pinnedPrefix} ${formatUtcClock(displayedFrame?.ts, true)} UTC · ${getObservatoryCopy(locale).liveObs.liveBgPrefix} ${formatUtcClock(latestFrame?.ts, true)} UTC${queuedWhilePaused > 0 ? ` (+${queuedWhilePaused} ${getObservatoryCopy(locale).liveObs.framesSuffix})` : ''}`}
              </span>
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() => {
                  setReplayOffset(0);
                  setQueuedWhilePaused(0);
                  setPaused(false);
                  dirtyRef.current = true;
                }}
              >
                <RotateCcw className="w-3 h-3" aria-hidden="true" />
                <span>{t('viz.heatmap.jumpToLive')}</span>
              </button>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-[11.5px]">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-2.5 h-2 bg-up/70" aria-hidden="true" />
            {t('viz.heatmap.legendBid')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-2.5 h-2 bg-down/70" aria-hidden="true" />
            {t('viz.heatmap.legendAsk')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-2.5 h-0.5 bg-tide" aria-hidden="true" />
            {t('viz.heatmap.legendMid')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-2.5 h-2 bg-warn/30 border border-warn" aria-hidden="true" />
            {t('viz.heatmap.legendGap')}
          </span>
          <span className={mono}>
            {frameCount}/{MAX_LOCAL_FRAMES}s · {priceZoom}x
          </span>
          {embedded && (
            <button
              type="button"
              onClick={() => setReduceMotion(v => !v)}
              aria-pressed={reduceMotion}
              className={`text-xs hover:underline whitespace-nowrap ${reduceMotion ? 'text-tide font-semibold' : 'text-ink-3'}`}
            >
              {t('viz.heatmap.lowMotion')}
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowDiagnostics(v => !v)}
            aria-expanded={showDiagnostics}
            className="text-xs text-tide hover:underline whitespace-nowrap"
          >
            {showDiagnostics ? t('workbench.orderbookDiag.hide') : t('workbench.orderbookDiag.show')}
          </button>
        </div>
      </div>

      {showDiagnostics && (
        <div className={`${embedded ? 'px-4 py-3' : 'mt-3 px-4 py-3'} border-t border-line bg-canvas text-xs`}>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span className="font-semibold text-ink">
              {t('workbench.orderbookDiag.title')}
            </span>
            <span className={`${mono} text-[11px] text-ink-4`}>
              {cleanSymbol} · lastUpdateId {displayedFrame?.quality.lastUpdateId ?? '--'}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.depthRate')}</div>
              <div className={`${mono} text-ink`}>{displayedFrame?.quality.depthMsgRate != null ? `${displayedFrame.quality.depthMsgRate.toFixed(1)}/s` : '--'}</div>
            </div>
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.tradeStreamLabel')}</div>
              <div className={`${mono} text-ink`}>
                {displayedFrame?.quality.tradeMsgRate != null ? `${displayedFrame.quality.tradeMsgRate.toFixed(1)}/s` : '--'}
                {displayedFrame?.quality.tradesTruncatedInFrame ? ` (-${displayedFrame.quality.tradesTruncatedInFrame} ui)` : ''}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.depthP95')}</div>
              <div className={`${mono} text-ink`}>{displayedFrame?.quality.depthP95Ms != null ? `${Math.round(displayedFrame.quality.depthP95Ms)} ms` : '--'}</div>
            </div>
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.snapshotSync')}</div>
              <div className={`${mono} text-ink`}>{displayedFrame?.quality.lastSnapshotMs != null ? `${Math.round(displayedFrame.quality.lastSnapshotMs)} ms` : '--'}</div>
            </div>
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.gapsResyncs')}</div>
              <div className={`${mono} ${displayedFrame?.quality.gapCount ? 'text-warn' : 'text-up'}`}>
                {displayedFrame ? `${displayedFrame.quality.gapCount} / ${displayedFrame.quality.resyncCount}` : '--'}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-ink-4">{t('workbench.orderbookDiag.buySell1s')}</div>
              <div className={`${mono} text-ink`}>
                {displayedFrame?.frameBuyNotional != null && displayedFrame?.frameSellNotional != null
                  ? `${formatNotionalShort(displayedFrame.frameBuyNotional)} / ${formatNotionalShort(displayedFrame.frameSellNotional)}`
                  : '--'}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );

  if (embedded) {
    return (
      <section className="bg-surface border border-line min-w-0" aria-label={t('viz.heatmap.title')}>
        {/* Compact single-row L2 micro-readout & toolbar */}
        <div className="px-4 py-2 border-b border-line flex flex-wrap items-center justify-between gap-x-4 gap-y-2 bg-canvas/40">
          <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-xs min-w-0">
            <span className="font-semibold text-ink whitespace-nowrap">{t('viz.cockpit.tabHeatmap')}</span>
            <VizStatusTag state={effectiveState} locale={locale} />
            <span className={`${mono} text-ink-2 whitespace-nowrap`}>
              <span className="text-ink-4 mr-1">{t('viz.heatmap.midSpreadShort')}</span>
              <strong className="text-ink">{formatPriceAdaptive(displayedFrame?.midPrice)}</strong>
              <span className="text-ink-4 ml-1.5">
                {displayedFrame?.spreadBps != null ? `${displayedFrame.spreadBps.toFixed(2)} bps` : '--'}
              </span>
            </span>
            <span className="inline-flex items-center gap-1.5 whitespace-nowrap" title={t('viz.heatmap.imbalance')}>
              <span className="text-ink-4">{t('viz.heatmap.imbalanceShort')}</span>
              <span className="inline-flex w-14 h-1.5 bg-inset overflow-hidden align-middle" aria-hidden="true">
                <span className="bg-up h-full" style={{ width: `${Math.max(4, Math.min(96, bidSharePct))}%` }} />
                <span className="bg-down h-full flex-1" />
              </span>
              <span
                className={`${mono} font-semibold ${
                  imbalancePct == null ? 'text-ink-4' : imbalancePct > 8 ? 'text-up' : imbalancePct < -8 ? 'text-down' : 'text-ink-2'
                }`}
              >
                {imbalancePct != null ? `${imbalancePct > 0 ? '+' : ''}${imbalancePct.toFixed(1)}%` : '--'}
              </span>
            </span>
            <span className={`${mono} whitespace-nowrap`}>
              <span className="text-ink-4 mr-1">CVD</span>
              <span
                className={
                  displayedFrame?.quality.cvdDiscontinuous
                    ? 'text-warn'
                    : displayedFrame?.cvdNotional == null
                      ? 'text-ink-4'
                      : displayedFrame.cvdNotional > 0
                        ? 'text-up font-semibold'
                        : displayedFrame.cvdNotional < 0
                          ? 'text-down font-semibold'
                          : 'text-ink-2'
                }
              >
                {displayedFrame?.cvdNotional != null
                  ? `${displayedFrame.cvdNotional >= 0 ? '+' : '-'}${formatNotionalShort(Math.abs(displayedFrame.cvdNotional))}`
                  : '--'}
              </span>
            </span>
            <span className={`${mono} text-[11px] whitespace-nowrap ${displayedFrame?.quality.gapCount ? 'text-warn' : 'text-up'}`}>
              {displayedFrame?.quality.gapCount ? `${displayedFrame.quality.gapCount} gap` : 'SEQ OK'}
            </span>
          </div>
          {controlsBar}
        </div>

        {canvasAndFooter}
      </section>
    );
  }

  return (
    <Panel
      title={t('viz.heatmap.title')}
      meta={t('viz.heatmap.meta')}
      badge={<VizStatusTag state={effectiveState} locale={locale} />}
      actions={controlsBar}
      actionsBelow
    >
      <Readout label={t('viz.heatmap.readoutLabel')}>
        <ReadoutItem
          lead
          label={t('viz.heatmap.midSpread')}
          value={formatPriceAdaptive(displayedFrame?.midPrice)}
          note={
            displayedFrame?.spreadBps != null
              ? `${displayedFrame.spreadBps.toFixed(2)} bps · bin ${displayedFrame.binSize}`
              : '--'
          }
          tone={displayedFrame?.status === 'LIVE' ? 'tide' : 'warn'}
        />
        <ReadoutItem
          label={t('viz.heatmap.bestBidAsk')}
          value={
            displayedFrame?.bestBid != null && displayedFrame?.bestAsk != null
              ? `${formatPriceAdaptive(displayedFrame.bestBid)} / ${formatPriceAdaptive(displayedFrame.bestAsk)}`
              : '--'
          }
        />
        <ReadoutItem
          label={t('viz.heatmap.bidDepth')}
          value={formatNotionalShort(displayedFrame?.totalBidNotional)}
          tone="up"
        />
        <ReadoutItem
          label={t('viz.heatmap.askDepth')}
          value={formatNotionalShort(displayedFrame?.totalAskNotional)}
          tone="down"
        />
        <ReadoutItem
          label={t('viz.heatmap.imbalance')}
          value={displayedFrame?.imbalance != null ? `${(displayedFrame.imbalance * 100).toFixed(1)}%` : '--'}
          note={
            displayedFrame?.top5Imbalance != null
              ? `Top5 ${(displayedFrame.top5Imbalance * 100).toFixed(1)}%`
              : undefined
          }
          tone={
            displayedFrame?.imbalance == null
              ? 'muted'
              : displayedFrame.imbalance > 0.08
                ? 'up'
                : displayedFrame.imbalance < -0.08
                  ? 'down'
                  : undefined
          }
        />
        <ReadoutItem
          label="CVD"
          value={
            displayedFrame?.cvdNotional != null
              ? `${displayedFrame.cvdNotional >= 0 ? '+' : '-'}${formatNotionalShort(Math.abs(displayedFrame.cvdNotional))}`
              : '--'
          }
          note={
            displayedFrame?.quality.cvdDiscontinuous
              ? t('workbench.orderbookDiag.cvdDiscontinuous')
              : displayedFrame?.frameDeltaNotional != null
                ? `1s Δ ${displayedFrame.frameDeltaNotional >= 0 ? '+' : '-'}${formatNotionalShort(Math.abs(displayedFrame.frameDeltaNotional))}`
                : undefined
          }
          tone={
            displayedFrame?.quality.cvdDiscontinuous
              ? 'warn'
              : displayedFrame?.cvdNotional == null
                ? 'muted'
                : displayedFrame.cvdNotional > 0
                  ? 'up'
                  : displayedFrame.cvdNotional < 0
                    ? 'down'
                    : undefined
          }
        />
        <ReadoutItem
          label={t('viz.heatmap.seqIntegrity')}
          value={displayedFrame?.quality.gapCount ? `${displayedFrame.quality.gapCount} gap` : 'OK'}
          note={
            displayedFrame?.quality.lastUpdateId
              ? `#${displayedFrame.quality.lastUpdateId} · resync ${displayedFrame.quality.resyncCount}`
              : '--'
          }
          tone={displayedFrame?.quality.gapCount ? 'warn' : 'up'}
        />
      </Readout>

      {canvasAndFooter}
    </Panel>
  );
};
