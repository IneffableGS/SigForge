import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, Pause, Play, RefreshCw, X, ZoomIn, ZoomOut } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { useI18n } from '../../i18n';
import type { MarketSymbol } from '../../types';
import { apiFetch } from '../../utils/api';
import { handoffToResearch } from '../../utils/marketWorkbench';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import {
  formatNotionalShort,
  formatPriceAdaptive,
  formatUtcClock,
  usePageVisible,
  useSystemReducedMotion,
  VizStatusTag,
} from './vizUtils';

type ObservationMode = 'correlation' | 'covariance' | 'clustering' | 'cointegration' | 'stat_arb' | 'lead_lag';
type CorrelationMethod = 'pearson' | 'spearman';
type SizeMetric = 'volume24h' | 'volatility' | 'absReturn' | 'centrality';
type NetworkRegimeKind = 'LOW_CORR' | 'NORMAL' | 'HIGH_CORR' | 'RISK_RESONANCE';

interface NetworkNode {
  id: string;
  label: string;
  lastPrice: number;
  periodReturn: number;
  change24hPct: number;
  annualizedVolatility: number;
  volume24hUsdt: number;
  fundingRate8h: number | null;
  clusterId: number;
  avgCorrelation: number;
  centrality: number;
  degree: number;
  anchorX: number;
  anchorY: number;
  regime: 'up' | 'down' | 'flat';
}

interface NetworkEdge {
  id: string;
  source: string;
  target: string;
  correlation: number;
  spearmanCorrelation: number;
  corrShift: number;
  corrShiftZScore?: number | null;
  correlationBreakdown: boolean;
  covariance: number;
  distance: number;
  sameCluster: boolean;
  leadLagDiff: number;
  leadLagZScore?: number | null;
  leadLagSignificant?: boolean;
  leaderSymbol: string | null;
  hedgeRatio: number | null;
  adfTStat: number | null;
  adfTStatReverse?: number | null;
  adfCritical5?: number | null;
  adfLagUsed?: number | null;
  cointegrationState?: string;
  cointegrated: boolean;
  fdrAdjustedQValue?: number | null;
  halfLifeBars: number | null;
  halfLifeStatus?: string;
  spreadZScore: number | null;
  statArbScore: number;
}

interface ClusterSummary {
  clusterId: number;
  members: string[];
  meanIntraCorr: number;
  avgReturn: number;
  totalVolumeUsdt: number;
}

interface StatArbCandidate {
  pair: string;
  source: string;
  target: string;
  hedgeRatio: number;
  adfTStat: number;
  adfCritical5: number;
  fdrAdjustedQValue: number | null;
  cointegrationState: string;
  halfLifeBars: number | null;
  halfLifeStatus: string;
  spreadZScore: number;
  correlation: number;
  corrShift: number;
  signal: 'SPREAD_BELOW_MEAN' | 'SPREAD_ABOVE_MEAN' | 'WITHIN_BAND';
}

interface AssetNetworkSnapshot {
  ts: number;
  status: 'LIVE' | 'STALE' | 'UNAVAILABLE';
  method: CorrelationMethod;
  interval: string;
  windowBars: number;
  alignedBars: number;
  firstBarTime: number | null;
  lastBarTime: number | null;
  symbols: string[];
  nodes: NetworkNode[];
  edges: NetworkEdge[];
  clusters: ClusterSummary[];
  marketAvgCorr: number;
  networkRegime: NetworkRegimeKind;
  breakdownCount: number;
  cointegratedCount: number;
  topHubSymbol: string | null;
  statisticalCaveat: string;
  statArbCandidates: StatArbCandidate[];
  history: Array<{ ts: number; marketAvgCorr: number; cointegratedCount: number; topPair: string | null }>;
}

interface PairDetailResponse {
  ts: number;
  status: 'LIVE' | 'UNAVAILABLE';
  source: string;
  target: string;
  interval: string;
  windowBars: number;
  alignedBars: number;
  firstBarTime: number | null;
  lastBarTime: number | null;
  pearsonCorr: number | null;
  spearmanCorr: number | null;
  corrShift: number | null;
  leadLagDiff: number | null;
  leaderSymbol: string | null;
  hedgeRatio: number | null;
  adfTStat: number | null;
  adfTStatReverse?: number | null;
  adfCritical5?: number | null;
  adfLagUsed?: number | null;
  cointegrationState?: string;
  cointegrated: boolean;
  halfLifeBars: number | null;
  halfLifeStatus?: string;
  spreadZScore: number | null;
  scatter: Array<{ ts: number; x: number; y: number }>;
  spreadSeries: Array<{ ts: number; spread: number; zScore: number }>;
  rollingCorr: Array<{ ts: number; corr: number }>;
  sourceHistogram: { bins: number[]; extent: number; count: number };
  targetHistogram: { bins: number[]; extent: number; count: number };
  caveat: string;
}

const ALL_SYMBOLS = [
  'BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT', 'DOGEUSDT', 'ADAUSDT', 'AVAXUSDT',
  'LINKUSDT', 'SUIUSDT', 'LTCUSDT', 'DOTUSDT', 'NEARUSDT', 'ARBUSDT', 'OPUSDT', 'UNIUSDT',
];
const INTERVALS = ['15m', '1h', '4h', '1d'] as const;
const WINDOWS = [24, 48, 72, 168] as const;
const CLUSTER_PALETTE = ['#0462d3', '#0d7a50', '#9a5c0a', '#4e41bb', '#c22c44'];
const mono = 'font-code tabular-nums';

/** Deterministic iterative separation on MDS anchors so nodes never overlap and never jitter randomly. */
function computeStableLayout(
  nodes: NetworkNode[],
  width: number,
  height: number,
  zoom: number,
): Map<string, { x: number; y: number }> {
  const cx = width / 2;
  const cy = height / 2;
  const rx = (width * 0.37) * zoom;
  const ry = (height * 0.37) * zoom;

  const pts = nodes.map(n => ({
    id: n.id,
    x: cx + n.anchorX * rx,
    y: cy + n.anchorY * ry,
    ax: cx + n.anchorX * rx,
    ay: cy + n.anchorY * ry,
  }));

  const minDist = 54 * Math.min(1.2, Math.max(0.75, zoom));
  for (let iter = 0; iter < 28; iter++) {
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[j].x - pts[i].x;
        const dy = pts[j].y - pts[i].y;
        const d = Math.hypot(dx, dy) || 0.01;
        if (d < minDist) {
          const push = (minDist - d) * 0.42;
          const ux = dx / d;
          const uy = dy / d;
          pts[i].x -= ux * push;
          pts[i].y -= uy * push;
          pts[j].x += ux * push;
          pts[j].y += uy * push;
        }
      }
      pts[i].x += (pts[i].ax - pts[i].x) * 0.08;
      pts[i].y += (pts[i].ay - pts[i].y) * 0.08;
      pts[i].x = Math.max(38, Math.min(width - 38, pts[i].x));
      pts[i].y = Math.max(34, Math.min(height - 34, pts[i].y));
    }
  }

  const out = new Map<string, { x: number; y: number }>();
  for (const p of pts) out.set(p.id, { x: p.x, y: p.y });
  return out;
}

/** Point-to-segment distance for clicking network edges directly. */
function pointToSegmentDist(px: number, py: number, x1: number, y1: number, x2: number, y2: number): number {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < 1e-6) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function regimeTone(regime: NetworkRegimeKind): { key: 'regimeResonance' | 'regimeHighCorr' | 'regimeDispersed' | 'regimeNormal'; tone: 'up' | 'down' | 'warn' | 'neutral' } {
  switch (regime) {
    case 'RISK_RESONANCE':
      return { key: 'regimeResonance', tone: 'down' };
    case 'HIGH_CORR':
      return { key: 'regimeHighCorr', tone: 'warn' };
    case 'LOW_CORR':
      return { key: 'regimeDispersed', tone: 'up' };
    default:
      return { key: 'regimeNormal', tone: 'neutral' };
  }
}

export const AssetRelationshipNetworkPanel: React.FC = () => {
  const { selectedSymbol, setSelectedSymbol, marketSnapshots } = useSigForge();
  const { locale, t } = useI18n();
  const sysReduced = useSystemReducedMotion();
  const pageVisible = usePageVisible();

  const [mode, setMode] = useState<ObservationMode>('correlation');
  const [method, setMethod] = useState<CorrelationMethod>('pearson');
  const [sizeMetric, setSizeMetric] = useState<SizeMetric>('volume24h');
  const [interval, setInterval] = useState<string>('1h');
  const [windowBars, setWindowBars] = useState<number>(72);
  const [threshold, setThreshold] = useState<number>(0.45);
  const [universeCount, setUniverseCount] = useState<number>(16);
  const [zoom, setZoom] = useState<number>(1);
  const [paused, setPaused] = useState<boolean>(false);
  const [reduceMotion, setReduceMotion] = useState<boolean>(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(() => selectedSymbol.replace('/', '').toUpperCase());
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  // Pairwise statistical drilldown (replaces old standalone compare view)
  const [activePair, setActivePair] = useState<{ source: string; target: string } | null>(null);
  const [pairDetail, setPairDetail] = useState<PairDetailResponse | null>(null);
  const [pairLoading, setPairLoading] = useState<boolean>(false);
  const [pairError, setPairError] = useState<string | null>(null);

  const [snapshot, setSnapshot] = useState<AssetNetworkSnapshot | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const animPositionsRef = useRef<Map<string, { x: number; y: number }>>(new Map());
  const targetPositionsRef = useRef<Map<string, { x: number; y: number }>>(new Map());
  const nodeRadiiRef = useRef<Map<string, number>>(new Map());
  const canvasSizeRef = useRef<{ w: number; h: number }>({ w: 720, h: 430 });

  const activeSymbols = useMemo(() => ALL_SYMBOLS.slice(0, universeCount), [universeCount]);
  const effectiveReduced = sysReduced || reduceMotion;

  // Decoupled live quote overlay: merges real-time ticker prices onto low-frequency statistical nodes without recomputing MDS/correlation
  const liveQuoteOverlay = useMemo(() => {
    const map = new Map<string, { price: number; change24hPct: number | null; quotedAt: number | null }>();
    for (const snap of Object.values(marketSnapshots ?? {})) {
      if (snap && typeof snap.tickerPrice === 'number' && Number.isFinite(snap.tickerPrice)) {
        map.set(snap.symbol.replace('/', '').toUpperCase(), {
          price: snap.tickerPrice,
          change24hPct: typeof snap.change24hPct === 'number' ? snap.change24hPct : null,
          quotedAt: snap.quotedAt ?? null,
        });
      }
    }
    return map;
  }, [marketSnapshots]);

  const fetchNetwork = useCallback(async () => {
    try {
      const qs = new URLSearchParams({
        interval,
        window: String(windowBars),
        method,
        symbols: activeSymbols.join(','),
      });
      const res = await apiFetch(`/api/market/asset-network?${qs.toString()}`, {
        signal: AbortSignal.timeout(12_000),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as AssetNetworkSnapshot;
      setSnapshot(data);
      setError(null);
      setLoading(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  }, [interval, windowBars, method, activeSymbols]);

  useEffect(() => {
    void fetchNetwork();
  }, [fetchNetwork]);

  useEffect(() => {
    if (paused || !pageVisible) return;
    const id = window.setInterval(() => {
      void fetchNetwork();
    }, 15_000);
    return () => window.clearInterval(id);
  }, [fetchNetwork, paused, pageVisible]);

  // Fetch Pair Statistical Drilldown whenever activePair / interval / windowBars changes
  useEffect(() => {
    if (!activePair || activePair.source === activePair.target) {
      setPairDetail(null);
      setPairError(null);
      return;
    }
    let cancelled = false;
    setPairLoading(true);
    setPairError(null);
    const qs = new URLSearchParams({
      source: activePair.source,
      target: activePair.target,
      interval,
      window: String(Math.max(72, windowBars)),
    });
    apiFetch(`/api/market/pair-detail?${qs.toString()}`, { signal: AbortSignal.timeout(12_000) })
      .then(async res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as PairDetailResponse;
      })
      .then(payload => {
        if (!cancelled) {
          setPairDetail(payload);
          setPairLoading(false);
        }
      })
      .catch(err => {
        if (!cancelled) {
          setPairError(err instanceof Error ? err.message : String(err));
          setPairLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activePair, interval, windowBars]);

  // Filter edges according to selected financial observation mode and threshold
  const visibleEdges = useMemo(() => {
    if (!snapshot) return [];
    const maxCov = Math.max(1e-6, ...snapshot.edges.map(e => Math.abs(e.covariance)));
    return snapshot.edges.filter(e => {
      const corrVal = method === 'spearman' ? e.spearmanCorrelation : e.correlation;
      if (mode === 'correlation') return Math.abs(corrVal) >= threshold;
      if (mode === 'covariance') return Math.abs(e.covariance) / maxCov >= threshold;
      if (mode === 'clustering') return e.sameCluster && Math.abs(corrVal) >= Math.max(0.2, threshold * 0.7);
      if (mode === 'cointegration') return e.cointegrated || (e.adfTStat !== null && e.adfCritical5 != null && e.adfTStat <= e.adfCritical5 * 0.9);
      if (mode === 'lead_lag') return Boolean(e.leadLagSignificant) || Math.abs(e.leadLagDiff) >= Math.max(0.12, threshold * 0.4);
      return e.cointegrated && e.spreadZScore !== null && Math.abs(e.spreadZScore) >= Math.max(0.8, threshold * 2.2);
    });
  }, [snapshot, mode, method, threshold]);

  // Compute node radii strictly from selected financial metric
  const computeNodeRadii = useCallback(
    (nodes: NetworkNode[]) => {
      const vals = nodes.map(n => {
        if (sizeMetric === 'volume24h') return Math.log10(Math.max(1e5, n.volume24hUsdt));
        if (sizeMetric === 'volatility') return n.annualizedVolatility;
        if (sizeMetric === 'centrality') return n.centrality ?? n.avgCorrelation;
        return Math.abs(n.periodReturn);
      });
      const minV = Math.min(...vals, 0);
      const maxV = Math.max(...vals, minV + 1e-6);
      const map = new Map<string, number>();
      nodes.forEach((n, idx) => {
        const norm = (vals[idx] - minV) / Math.max(1e-6, maxV - minV);
        map.set(n.id, 11 + norm * 14);
      });
      return map;
    },
    [sizeMetric],
  );

  const updateTargets = useCallback(() => {
    if (!snapshot || snapshot.nodes.length === 0) return;
    const { w, h } = canvasSizeRef.current;
    const targets = computeStableLayout(snapshot.nodes, w, h, zoom);
    targetPositionsRef.current = targets;
    nodeRadiiRef.current = computeNodeRadii(snapshot.nodes);

    for (const [id, pos] of targets.entries()) {
      if (!animPositionsRef.current.has(id) || effectiveReduced) {
        animPositionsRef.current.set(id, { ...pos });
      }
    }
  }, [snapshot, zoom, computeNodeRadii, effectiveReduced]);

  useEffect(() => {
    updateTargets();
  }, [updateTargets]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    let rafId = 0;
    const drawFrame = () => {
      const canvas = canvasRef.current;
      const wrap = wrapRef.current;
      if (!canvas || !wrap) return;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(320, Math.floor(wrap.clientWidth));
      const height = 430;
      if (canvasSizeRef.current.w !== width || canvasSizeRef.current.h !== height) {
        canvasSizeRef.current = { w: width, h: height };
        updateTargets();
      }
      if (canvas.width !== Math.floor(width * dpr) || canvas.height !== Math.floor(height * dpr)) {
        canvas.width = Math.floor(width * dpr);
        canvas.height = Math.floor(height * dpr);
        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;
      }

      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      let stillMoving = false;
      const damping = effectiveReduced ? 1 : 0.14;
      for (const [id, target] of targetPositionsRef.current.entries()) {
        const cur = animPositionsRef.current.get(id) ?? { ...target };
        const dx = target.x - cur.x;
        const dy = target.y - cur.y;
        if (Math.hypot(dx, dy) > 0.35) {
          cur.x += dx * damping;
          cur.y += dy * damping;
          stillMoving = true;
        } else {
          cur.x = target.x;
          cur.y = target.y;
        }
        animPositionsRef.current.set(id, cur);
      }

      ctx.save();
      ctx.scale(dpr, dpr);

      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, width, height);
      ctx.strokeStyle = '#f3f4f6';
      ctx.lineWidth = 1;
      for (let gx = 40; gx < width; gx += 48) {
        ctx.beginPath();
        ctx.moveTo(gx + 0.5, 0);
        ctx.lineTo(gx + 0.5, height);
        ctx.stroke();
      }
      for (let gy = 40; gy < height; gy += 48) {
        ctx.beginPath();
        ctx.moveTo(0, gy + 0.5);
        ctx.lineTo(width, gy + 0.5);
        ctx.stroke();
      }

      if (!snapshot || snapshot.nodes.length === 0) {
        ctx.fillStyle = '#6b6b6b';
        ctx.font = '13px "Source Serif 4 Variable", "Noto Serif SC Variable", Georgia, serif';
        ctx.textAlign = 'center';
        ctx.fillText(
          loading ? t('viz.network.loading') : t('viz.network.unavailable'),
          width / 2,
          height / 2,
        );
        ctx.restore();
        return;
      }

      const focusId = hoveredNodeId ?? selectedNodeId;
      const maxCov = Math.max(1e-6, ...snapshot.edges.map(e => Math.abs(e.covariance)));

      if (mode === 'clustering') {
        for (const cl of snapshot.clusters) {
          const pts = cl.members
            .map(m => animPositionsRef.current.get(m))
            .filter((p): p is { x: number; y: number } => Boolean(p));
          if (pts.length === 0) continue;
          const mx = pts.reduce((s, p) => s + p.x, 0) / pts.length;
          const my = pts.reduce((s, p) => s + p.y, 0) / pts.length;
          const rad = Math.max(44, ...pts.map(p => Math.hypot(p.x - mx, p.y - my) + 28));
          const col = CLUSTER_PALETTE[cl.clusterId % CLUSTER_PALETTE.length];
          ctx.save();
          ctx.beginPath();
          ctx.arc(mx, my, rad, 0, Math.PI * 2);
          ctx.fillStyle = `${col}0d`;
          ctx.fill();
          ctx.strokeStyle = `${col}55`;
          ctx.setLineDash([4, 4]);
          ctx.lineWidth = 1.2;
          ctx.stroke();
          ctx.fillStyle = col;
          ctx.font = '10.5px "JetBrains Mono Variable", monospace';
          ctx.textAlign = 'center';
          ctx.fillText(`C${cl.clusterId + 1} · ρ̄=${cl.meanIntraCorr.toFixed(2)}`, mx, my - rad + 13);
          ctx.restore();
        }
      }

      // 2. Render Edges
      for (const e of visibleEdges) {
        const p1 = animPositionsRef.current.get(e.source);
        const p2 = animPositionsRef.current.get(e.target);
        if (!p1 || !p2) continue;

        const isSelectedPair =
          activePair !== null &&
          ((e.source === activePair.source && e.target === activePair.target) ||
            (e.source === activePair.target && e.target === activePair.source));
        const touchesFocus = isSelectedPair || !focusId || e.source === focusId || e.target === focusId;
        const alpha = isSelectedPair ? 1 : touchesFocus ? 0.8 : 0.14;
        const corrVal = method === 'spearman' ? e.spearmanCorrelation : e.correlation;

        let strength = Math.abs(corrVal);
        let strokeColor = e.correlationBreakdown
          ? `rgba(154, 92, 10, ${alpha})`
          : corrVal >= 0
            ? `rgba(4, 98, 211, ${alpha})`
            : `rgba(194, 44, 68, ${alpha})`;
        let dashed = corrVal < 0;

        if (mode === 'covariance') {
          strength = Math.abs(e.covariance) / maxCov;
          strokeColor = e.covariance >= 0 ? `rgba(4, 98, 211, ${alpha})` : `rgba(194, 44, 68, ${alpha})`;
        } else if (mode === 'cointegration') {
          strength = Math.min(1, Math.max(0.25, Math.abs(e.adfTStat ?? 0) / 5));
          strokeColor = e.cointegrated ? `rgba(13, 122, 80, ${alpha})` : `rgba(154, 92, 10, ${alpha * 0.7})`;
          dashed = !e.cointegrated;
        } else if (mode === 'stat_arb') {
          const z = e.spreadZScore ?? 0;
          strength = Math.min(1, Math.abs(z) / 3);
          strokeColor =
            z <= -1.5
              ? `rgba(13, 122, 80, ${alpha})`
              : z >= 1.5
                ? `rgba(194, 44, 68, ${alpha})`
                : `rgba(78, 65, 187, ${alpha * 0.75})`;
          dashed = false;
        } else if (mode === 'lead_lag') {
          strength = Math.min(1, Math.abs(e.leadLagDiff) * 3.5);
          strokeColor = `rgba(78, 65, 187, ${alpha})`;
          dashed = false;
        }

        ctx.save();
        ctx.strokeStyle = isSelectedPair ? '#141414' : strokeColor;
        ctx.lineWidth = isSelectedPair ? 3.2 : 0.8 + strength * 3.4;
        if (dashed) ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.stroke();

        // Directional arrowhead in Lead-Lag mode pointing from leader -> follower
        if (mode === 'lead_lag' && e.leaderSymbol && touchesFocus) {
          const from = e.leaderSymbol === e.source ? p1 : p2;
          const to = e.leaderSymbol === e.source ? p2 : p1;
          const ang = Math.atan2(to.y - from.y, to.x - from.x);
          const mx = (from.x + to.x) / 2;
          const my = (from.y + to.y) / 2;
          ctx.fillStyle = '#4e41bb';
          ctx.beginPath();
          ctx.moveTo(mx + Math.cos(ang) * 6, my + Math.sin(ang) * 6);
          ctx.lineTo(mx + Math.cos(ang + 2.5) * 5, my + Math.sin(ang + 2.5) * 5);
          ctx.lineTo(mx + Math.cos(ang - 2.5) * 5, my + Math.sin(ang - 2.5) * 5);
          ctx.closePath();
          ctx.fill();
        }

        if ((focusId && touchesFocus && visibleEdges.length <= 45) || isSelectedPair) {
          const mx = (p1.x + p2.x) / 2;
          const my = (p1.y + p2.y) / 2;
          const lbl =
            mode === 'cointegration'
              ? e.adfTStat !== null ? `t=${e.adfTStat.toFixed(1)}` : 't=--'
              : mode === 'stat_arb'
                ? e.spreadZScore !== null ? `z=${e.spreadZScore.toFixed(1)}` : 'z=--'
                : mode === 'covariance'
                  ? e.covariance.toFixed(2)
                  : mode === 'lead_lag'
                    ? `L1=${e.leadLagDiff >= 0 ? '+' : ''}${e.leadLagDiff.toFixed(2)}`
                    : corrVal.toFixed(2);
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(mx - 20, my - 7, 40, 13);
          ctx.fillStyle = isSelectedPair ? '#0462d3' : '#3a3a3a';
          ctx.font = '9.5px "JetBrains Mono Variable", monospace';
          ctx.textAlign = 'center';
          ctx.fillText(lbl, mx, my + 3);
        }
        ctx.restore();
      }

      // 3. Render Asset Nodes
      for (const n of snapshot.nodes) {
        const pos = animPositionsRef.current.get(n.id);
        if (!pos) continue;
        const r = nodeRadiiRef.current.get(n.id) ?? 15;
        const isSelected = n.id === selectedNodeId || activePair?.source === n.id || activePair?.target === n.id;
        const isHovered = n.id === hoveredNodeId;

        const baseColor =
          mode === 'clustering'
            ? CLUSTER_PALETTE[n.clusterId % CLUSTER_PALETTE.length]
            : n.regime === 'up'
              ? '#0d7a50'
              : n.regime === 'down'
                ? '#c22c44'
                : '#5c5c5c';

        ctx.save();
        if (isSelected || isHovered) {
          ctx.beginPath();
          ctx.arc(pos.x, pos.y, r + 5, 0, Math.PI * 2);
          ctx.fillStyle = 'rgba(4, 98, 211, 0.12)';
          ctx.fill();
        }

        ctx.beginPath();
        ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2);
        ctx.fillStyle = '#ffffff';
        ctx.fill();
        ctx.lineWidth = isSelected ? 2.6 : 1.8;
        ctx.strokeStyle = isSelected ? '#0462d3' : baseColor;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(pos.x, pos.y, Math.max(4, r - 3), 0, Math.PI * 2);
        ctx.fillStyle = `${baseColor}22`;
        ctx.fill();

        ctx.fillStyle = '#141414';
        ctx.font = `600 ${r >= 16 ? 11 : 10}px "JetBrains Mono Variable", monospace`;
        ctx.textAlign = 'center';
        ctx.fillText(n.label, pos.x, pos.y + 3.5);

        ctx.fillStyle = n.periodReturn >= 0 ? '#0d7a50' : '#c22c44';
        ctx.font = '9.5px "JetBrains Mono Variable", monospace';
        const pct = `${n.periodReturn >= 0 ? '+' : ''}${(n.periodReturn * 100).toFixed(1)}%`;
        ctx.fillText(pct, pos.x, pos.y + r + 12);
        ctx.restore();
      }

      ctx.strokeStyle = '#e5e7eb';
      ctx.lineWidth = 1;
      ctx.strokeRect(0.5, 0.5, width - 1, height - 1);
      ctx.restore();

      if (stillMoving && pageVisible) {
        rafId = window.requestAnimationFrame(drawFrame);
      }
    };

    rafId = window.requestAnimationFrame(drawFrame);
    const ro = new ResizeObserver(() => {
      window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(drawFrame);
    });
    if (wrapRef.current) ro.observe(wrapRef.current);

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, [snapshot, visibleEdges, mode, method, selectedNodeId, hoveredNodeId, activePair, loading, effectiveReduced, pageVisible, t, updateTargets]);

  const hitTestNode = (ev: React.MouseEvent<HTMLCanvasElement>): string | null => {
    const canvas = canvasRef.current;
    if (!canvas || !snapshot) return null;
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    for (const n of snapshot.nodes) {
      const pos = animPositionsRef.current.get(n.id);
      const r = nodeRadiiRef.current.get(n.id) ?? 15;
      if (pos && Math.hypot(mx - pos.x, my - pos.y) <= r + 6) return n.id;
    }
    return null;
  };

  const hitTestEdge = (ev: React.MouseEvent<HTMLCanvasElement>): NetworkEdge | null => {
    const canvas = canvasRef.current;
    if (!canvas || !snapshot) return null;
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    let best: NetworkEdge | null = null;
    let bestDist = 9;
    for (const e of visibleEdges) {
      const p1 = animPositionsRef.current.get(e.source);
      const p2 = animPositionsRef.current.get(e.target);
      if (!p1 || !p2) continue;
      const dist = pointToSegmentDist(mx, my, p1.x, p1.y, p2.x, p2.y);
      if (dist < bestDist) {
        bestDist = dist;
        best = e;
      }
    }
    return best;
  };

  const selectedNode = useMemo(
    () => snapshot?.nodes.find(n => n.id === selectedNodeId) ?? snapshot?.nodes[0] ?? null,
    [snapshot, selectedNodeId],
  );

  const selectedNeighbors = useMemo(() => {
    if (!snapshot || !selectedNode) return [];
    return snapshot.edges
      .filter(e => e.source === selectedNode.id || e.target === selectedNode.id)
      .sort((a, b) => Math.abs(b.correlation) - Math.abs(a.correlation))
      .slice(0, 6);
  }, [snapshot, selectedNode]);

  const modeTabs: Array<{ id: ObservationMode; label: string }> = [
    { id: 'correlation', label: t('viz.network.modeCorrelation') },
    { id: 'covariance', label: t('viz.network.modeCovariance') },
    { id: 'clustering', label: t('viz.network.modeClustering') },
    { id: 'cointegration', label: t('viz.network.modeCointegration') },
    { id: 'stat_arb', label: t('viz.network.modeStatArb') },
    { id: 'lead_lag', label: t('workbench.networkExt.modeLeadLag') },
  ];

  const reg = snapshot ? regimeTone(snapshot.networkRegime) : null;

  return (
    <div className="space-y-4">
      <Panel
        title={t('viz.network.title')}
        meta={t('viz.network.meta')}
        badge={
          <div className="flex flex-wrap items-center gap-1.5">
            <VizStatusTag state={paused ? 'REPLAY' : (snapshot?.status ?? 'IDLE')} locale={locale} />
            {reg && <Tag tone={reg.tone}>{t(`workbench.networkExt.${reg.key}`)}</Tag>}
          </div>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label={t('viz.network.modeGroup')} className="flex flex-wrap items-center border border-line bg-canvas">
              {modeTabs.map(tab => (
                <button
                  key={tab.id}
                  type="button"
                  aria-pressed={mode === tab.id}
                  onClick={() => setMode(tab.id)}
                  className="px-2.5 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div role="group" aria-label={t('workbench.networkExt.corrMethodAria')} className="flex items-center border border-line bg-canvas">
              {(['pearson', 'spearman'] as const).map(m => (
                <button
                  key={m}
                  type="button"
                  aria-pressed={method === m}
                  onClick={() => setMethod(m)}
                  className="px-2 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
                >
                  {m === 'pearson' ? 'Pearson' : 'Spearman'}
                </button>
              ))}
            </div>

            <div role="group" aria-label={t('viz.network.intervalGroup')} className="flex items-center border border-line bg-canvas">
              {INTERVALS.map(tf => (
                <button
                  key={tf}
                  type="button"
                  aria-pressed={interval === tf}
                  onClick={() => setInterval(tf)}
                  className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover"
                >
                  {tf}
                </button>
              ))}
            </div>

            <div role="group" aria-label={t('viz.network.windowGroup')} className="flex items-center border border-line bg-canvas">
              {WINDOWS.map(w => (
                <button
                  key={w}
                  type="button"
                  aria-pressed={windowBars === w}
                  onClick={() => setWindowBars(w)}
                  className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover"
                >
                  {w}B
                </button>
              ))}
            </div>

            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => void fetchNetwork()} disabled={loading}>
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('viz.network.recompute')}</span>
            </button>
            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" aria-pressed={paused} onClick={() => setPaused(p => !p)}>
              {paused ? <Play className="w-3.5 h-3.5" aria-hidden="true" /> : <Pause className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{paused ? t('viz.network.resume') : t('viz.network.pause')}</span>
            </button>
            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" aria-pressed={reduceMotion} onClick={() => setReduceMotion(v => !v)}>
              {t('viz.network.lowMotion')}
            </button>
          </div>
        }
        actionsBelow
      >
        {error && (
          <div className="sf-notice mb-4" data-tone="down" role="alert">
            {t('viz.network.fetchFailed', { error })}
          </div>
        )}

        <Readout label={t('viz.network.readoutLabel')}>
          <ReadoutItem
            lead
            label={t('viz.network.meanCorr')}
            value={snapshot ? snapshot.marketAvgCorr.toFixed(3) : '--'}
            note={snapshot ? t('viz.network.assetsAlignedNote', { assets: snapshot.nodes.length, bars: snapshot.alignedBars }) : '--'}
            tone="tide"
          />
          <ReadoutItem
            label={t('viz.network.visibleEdges')}
            value={snapshot ? visibleEdges.length : '--'}
            note={t('viz.network.ofTotal', { n: snapshot?.edges.length ?? '--' })}
          />
          <ReadoutItem
            label={t('workbench.networkExt.breakdowns')}
            value={snapshot ? snapshot.breakdownCount : '--'}
            note={snapshot?.topHubSymbol ? `Hub ${snapshot.topHubSymbol.replace('USDT', '')}` : undefined}
            tone={snapshot && snapshot.breakdownCount > 0 ? 'warn' : 'muted'}
          />
          <ReadoutItem
            label={t('viz.network.cointPairs')}
            value={snapshot ? snapshot.cointegratedCount : '--'}
            note={snapshot ? `${snapshot.clusters.length} ${t('viz.network.clusters')}` : undefined}
            tone={snapshot && snapshot.cointegratedCount > 0 ? 'up' : 'muted'}
          />
          <ReadoutItem
            label={t('viz.network.lastClosedBar')}
            value={formatUtcClock(snapshot?.lastBarTime, false)}
            note="UTC"
          />
        </Readout>

        {/* Filter & Metric Controls Bar */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-y border-line py-2.5 text-xs text-ink-3">
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2">
              <span>{t('viz.network.nodeSize')}</span>
              <select
                value={sizeMetric}
                onChange={e => setSizeMetric(e.target.value as SizeMetric)}
                className="border border-line-strong bg-surface px-2 py-1 text-xs text-ink"
              >
                <option value="volume24h">{t('viz.network.metricVolume')}</option>
                <option value="volatility">{t('viz.network.metricVol')}</option>
                <option value="absReturn">{t('viz.network.metricAbsRet')}</option>
                <option value="centrality">{t('workbench.networkExt.metricCentrality')}</option>
              </select>
            </label>

            <label className="flex items-center gap-2">
              <span>{t('viz.network.universe')}</span>
              <select
                value={universeCount}
                onChange={e => setUniverseCount(Number(e.target.value))}
                className="border border-line-strong bg-surface px-2 py-1 text-xs text-ink font-code"
              >
                <option value={8}>Top 8</option>
                <option value={12}>Top 12</option>
                <option value={16}>Top 16</option>
              </select>
            </label>

            <label className="flex items-center gap-2">
              <span>{t('viz.network.threshold')}</span>
              <input
                type="range"
                min={0.1}
                max={0.9}
                step={0.05}
                value={threshold}
                onChange={e => setThreshold(Number(e.target.value))}
                className="w-28 accent-tide"
              />
              <span className={mono}>{threshold.toFixed(2)}</span>
            </label>

            {/* Quick Pair Statistical Drilldown Trigger */}
            {selectedNode && (
              <label className="flex items-center gap-1.5">
                <span>{t('workbench.networkExt.pairDrilldown')}</span>
                <select
                  value={activePair?.source === selectedNode.id ? activePair.target : ''}
                  onChange={e => {
                    if (e.target.value) setActivePair({ source: selectedNode.id, target: e.target.value });
                  }}
                  className="border border-line-strong bg-surface px-2 py-1 text-xs text-ink font-code"
                >
                  <option value="">{t('workbench.networkExt.selectPeer', { symbol: selectedNode.label })}</option>
                  {activeSymbols
                    .filter(s => s !== selectedNode.id)
                    .map(s => (
                      <option key={s} value={s}>
                        {selectedNode.label} / {s.replace('USDT', '')}
                      </option>
                    ))}
                </select>
              </label>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={() => setZoom(z => Number(Math.min(1.8, z * 1.15).toFixed(2)))}
              aria-label={t('viz.network.zoomIn')}
            >
              <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={() => setZoom(z => Number(Math.max(0.65, z / 1.15).toFixed(2)))}
              aria-label={t('viz.network.zoomOut')}
            >
              <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <span className={mono}>{zoom}x</span>
          </div>
        </div>

        {/* Main 2-Column Split: Network Canvas + Node/Stat-Arb Statistical Inspector */}
        <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_350px]">
          <div className="min-w-0" ref={wrapRef}>
            <canvas
              ref={canvasRef}
              onMouseMove={ev => setHoveredNodeId(hitTestNode(ev))}
              onMouseLeave={() => setHoveredNodeId(null)}
              onClick={ev => {
                const hitNode = hitTestNode(ev);
                if (hitNode) {
                  setSelectedNodeId(hitNode);
                  return;
                }
                const hitEdge = hitTestEdge(ev);
                if (hitEdge) {
                  setActivePair({ source: hitEdge.source, target: hitEdge.target });
                }
              }}
              className="block w-full cursor-pointer select-none"
              role="img"
              aria-label={t('viz.network.canvasAria')}
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-3">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <span><span className="inline-block w-3 h-0.5 bg-tide align-middle mr-1" />{t('viz.network.legendPos')}</span>
                <span><span className="inline-block w-3 h-0.5 bg-down align-middle mr-1" />{t('viz.network.legendNeg')}</span>
                <span><span className="inline-block w-3 h-0.5 bg-warn align-middle mr-1" />{t('workbench.networkExt.legendShift')}</span>
                <span><span className="inline-block w-3 h-0.5 bg-up align-middle mr-1" />{t('viz.network.legendCoint')}</span>
              </div>
              <span className={mono}>
                {t('workbench.networkExt.clickHintExt')}
              </span>
            </div>
          </div>

          {/* Right Side Inspector: Selected Node + Stat-Arb Candidates */}
          <div className="min-w-0 flex flex-col gap-5 border-t border-line pt-4 lg:border-t-0 lg:border-l lg:pl-5 lg:pt-0">
            {selectedNode ? (
              <div>
                <div className="flex items-baseline justify-between gap-2">
                  <h4 className="m-0 font-display text-base font-semibold text-ink">
                    {selectedNode.label}/USDT
                  </h4>
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary sf-btn-sm"
                    onClick={() => setSelectedSymbol(`${selectedNode.label}/USDT` as MarketSymbol)}
                  >
                    {t('viz.network.focusSymbol')}
                  </button>
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs border-b border-line pb-3">
                  <div>
                    <dt className="text-ink-4">{t('viz.network.lastPrice')}</dt>
                    <dd className={`${mono} m-0 text-ink`}>
                      {formatPriceAdaptive(liveQuoteOverlay.get(selectedNode.id)?.price ?? selectedNode.lastPrice)}
                      {liveQuoteOverlay.has(selectedNode.id) && (
                        <span className="ml-1 text-[10px] text-tide" title="Live ticker overlay (decoupled from low-freq statistical network)">
                          LIVE
                        </span>
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-4">{t('viz.network.windowReturn')}</dt>
                    <dd className={`${mono} m-0 ${selectedNode.periodReturn >= 0 ? 'text-up' : 'text-down'}`}>
                      {selectedNode.periodReturn >= 0 ? '+' : ''}{(selectedNode.periodReturn * 100).toFixed(2)}%
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-4">{t('viz.network.annVol')}</dt>
                    <dd className={`${mono} m-0 text-ink`}>{(selectedNode.annualizedVolatility * 100).toFixed(1)}%</dd>
                  </div>
                  <div>
                    <dt className="text-ink-4">{t('viz.network.turnover24h')}</dt>
                    <dd className={`${mono} m-0 text-ink`}>{formatNotionalShort(selectedNode.volume24hUsdt)}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-4">{t('viz.network.avgCorr')}</dt>
                    <dd className={`${mono} m-0 text-tide`}>{selectedNode.avgCorrelation.toFixed(3)}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-4">{t('workbench.networkExt.centralityCluster')}</dt>
                    <dd className={`${mono} m-0 text-ink`}>
                      {selectedNode.centrality != null ? selectedNode.centrality.toFixed(2) : '--'} · C#{selectedNode.clusterId + 1}
                    </dd>
                  </div>
                </dl>

                <div className="mt-3">
                  <div className="text-xs font-semibold text-ink mb-2">
                    {t('viz.network.strongestLinks')}
                  </div>
                  <div className="divide-y divide-line text-xs">
                    {selectedNeighbors.map(e => {
                      const peer = e.source === selectedNode.id ? e.target : e.source;
                      const corrVal = method === 'spearman' ? e.spearmanCorrelation : e.correlation;
                      return (
                        <button
                          key={e.id}
                          type="button"
                          onClick={() => setActivePair({ source: selectedNode.id, target: peer })}
                          className="w-full flex items-center justify-between py-1.5 gap-2 text-left hover:bg-hover"
                          title={t('workbench.networkExt.openPairTitle')}
                        >
                          <span className="font-code text-ink">{peer.replace('USDT', '')}</span>
                          <span className={`${mono} ${corrVal >= 0 ? 'text-tide' : 'text-down'}`}>
                            ρ={corrVal.toFixed(2)}
                          </span>
                          <span className={`${mono} ${e.correlationBreakdown ? 'text-warn font-semibold' : 'text-ink-4'}`}>
                            Δ{e.corrShift >= 0 ? '+' : ''}{e.corrShift.toFixed(2)}
                          </span>
                          <span className={`${mono} ${e.spreadZScore !== null && Math.abs(e.spreadZScore) >= 1.5 ? 'text-warn font-semibold' : 'text-ink-3'}`}>
                            {e.spreadZScore !== null ? `z=${e.spreadZScore.toFixed(1)}` : 'z=--'}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : (
              <p className="sf-empty">{t('viz.network.waitingData')}</p>
            )}

            {/* Stat-Arb / Cointegration Candidate Table */}
            <div className="border-t border-line pt-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-ink">
                  {t('viz.network.candidatesTitle')}
                </span>
                <span className={`${mono} text-[11px] text-ink-4`}>EG-2Step + BH-FDR</span>
              </div>
              {snapshot && snapshot.statArbCandidates.length > 0 ? (
                <div className="max-h-44 overflow-auto divide-y divide-line text-xs">
                  {snapshot.statArbCandidates.slice(0, 6).map(c => (
                    <button
                      key={c.pair}
                      type="button"
                      onClick={() => setActivePair({ source: c.source, target: c.target })}
                      className="w-full flex items-center justify-between py-1.5 text-left hover:bg-hover gap-2"
                    >
                      <span className="font-code text-ink">{c.pair}</span>
                      <span className={`${mono} text-ink-3`}>
                        t={c.adfTStat.toFixed(2)}
                        {c.fdrAdjustedQValue !== null ? ` · q=${c.fdrAdjustedQValue.toFixed(2)}` : ''}
                      </span>
                      <span className={`${mono} text-ink-3`}>{c.halfLifeBars !== null ? `hl=${c.halfLifeBars}B` : '--'}</span>
                      <Tag tone={c.signal === 'SPREAD_BELOW_MEAN' ? 'up' : c.signal === 'SPREAD_ABOVE_MEAN' ? 'down' : 'neutral'}>
                        z={c.spreadZScore.toFixed(2)}
                      </Tag>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-ink-4 m-0">
                  {t('viz.network.noCandidates')}
                </p>
              )}
            </div>
          </div>
        </div>

        {snapshot?.statisticalCaveat && (
          <div className="mt-4 border-t border-line pt-2.5 text-[11.5px] text-ink-4">
            {snapshot.statisticalCaveat}
          </div>
        )}
      </Panel>

      {/* Integrated Pairwise Statistical Drilldown (replaces old standalone compare view) */}
      {activePair && (
        <Panel
          title={`${activePair.source.replace('USDT', '')} / ${activePair.target.replace('USDT', '')} · ${t('workbench.networkExt.pairTitleSuffix')}`}
          meta={
            pairDetail
              ? `${interval} · ${pairDetail.alignedBars} ${t('workbench.networkExt.alignedClosedBars')} · ${formatUtcClock(pairDetail.firstBarTime, false)} → ${formatUtcClock(pairDetail.lastBarTime, false)} UTC`
              : t('workbench.networkExt.pairLoadingMeta')
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() =>
                  handoffToResearch({
                    originView: 'network',
                    symbol: `${activePair.source.replace('USDT', '')}/USDT`,
                    secondarySymbol: `${activePair.target.replace('USDT', '')}/USDT`,
                    interval,
                    targetRoute: '#/research/validation',
                    reason: `${activePair.source}/${activePair.target} (${interval}) cointegration / pair handoff`,
                  })
                }
              >
                <span>{t('workbench.networkExt.handoffBtn')}</span>
                <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() =>
                  handoffToResearch({
                    originView: 'network',
                    symbol: `${activePair.source.replace('USDT', '')}/USDT`,
                    secondarySymbol: `${activePair.target.replace('USDT', '')}/USDT`,
                    interval,
                    targetRoute: '#/models/backtests',
                    reason: `${activePair.source}/${activePair.target} (${interval}) pair mean-reversion observation`,
                  })
                }
              >
                <span>{t('workbench.networkExt.draftPairStrategy')}</span>
                <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-quiet sf-btn-sm"
                onClick={() => setActivePair(null)}
                aria-label={t('workbench.networkExt.closePairAria')}
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          }
        >
          {pairError && (
            <div className="sf-notice mb-4" data-tone="down" role="alert">
              {pairError}
            </div>
          )}

          {pairLoading && !pairDetail ? (
            <p className="sf-empty">{t('workbench.networkExt.loadingPair')}</p>
          ) : pairDetail ? (
            <div className="space-y-4">
              <Readout label={t('workbench.networkExt.pairSummary')}>
                <ReadoutItem
                  lead
                  label="Pearson / Spearman ρ"
                  value={pairDetail.pearsonCorr != null ? pairDetail.pearsonCorr.toFixed(3) : '--'}
                  note={
                    pairDetail.spearmanCorr != null
                      ? `Spearman ${pairDetail.spearmanCorr.toFixed(3)} · Δ ${pairDetail.corrShift != null ? `${pairDetail.corrShift >= 0 ? '+' : ''}${pairDetail.corrShift.toFixed(2)}` : '--'}`
                      : undefined
                  }
                  tone="tide"
                />
                <ReadoutItem
                  label="Engle-Granger ADF"
                  value={pairDetail.adfTStat != null ? pairDetail.adfTStat.toFixed(2) : '--'}
                  note={
                    pairDetail.cointegrationState === 'INSUFFICIENT_SAMPLE'
                      ? t('workbench.networkExt.cointInsufficient')
                      : pairDetail.cointegrationState === 'STATIONARY_INPUTS'
                        ? t('workbench.networkExt.cointStationary')
                        : pairDetail.cointegrated
                          ? `${t('workbench.networkExt.cointSig')} (crit ${pairDetail.adfCritical5?.toFixed(2) ?? '-3.42'})`
                          : `${t('workbench.networkExt.cointNotSig')} (crit ${pairDetail.adfCritical5?.toFixed(2) ?? '-3.42'})`
                  }
                  tone={pairDetail.cointegrated ? 'up' : 'muted'}
                />
                <ReadoutItem
                  label={t('workbench.networkExt.spreadZScore')}
                  value={pairDetail.spreadZScore != null ? `${pairDetail.spreadZScore >= 0 ? '+' : ''}${pairDetail.spreadZScore.toFixed(2)}σ` : '--'}
                  note={pairDetail.hedgeRatio != null ? `β = ${pairDetail.hedgeRatio.toFixed(3)}` : undefined}
                  tone={
                    pairDetail.spreadZScore == null
                      ? 'muted'
                      : Math.abs(pairDetail.spreadZScore) >= 2
                        ? 'warn'
                        : undefined
                  }
                />
                <ReadoutItem
                  label={t('workbench.networkExt.halfLife')}
                  value={pairDetail.halfLifeBars != null ? `${pairDetail.halfLifeBars}B` : '--'}
                  note={
                    pairDetail.halfLifeBars == null
                      ? t('workbench.networkExt.halfLifeUnavailable')
                      : pairDetail.leaderSymbol
                        ? `${t('workbench.networkExt.leader')}: ${pairDetail.leaderSymbol.replace('USDT', '')}`
                        : undefined
                  }
                />
              </Readout>

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                {/* 1. Synchronized Return Scatter */}
                <div className="border border-line bg-canvas p-3">
                  <div className="flex items-center justify-between text-xs mb-2">
                    <span className="font-semibold text-ink">{t('workbench.networkExt.scatterTitle')}</span>
                    <span className={`${mono} text-[11px] text-ink-4`}>n={pairDetail.scatter.length}</span>
                  </div>
                  {pairDetail.scatter.length > 0 ? (() => {
                    const ext = Math.max(0.0001, ...pairDetail.scatter.flatMap(p => [Math.abs(p.x), Math.abs(p.y)]));
                    return (
                      <svg viewBox="-106 -106 212 212" className="w-full max-w-[220px] mx-auto block" role="img" aria-label="Return scatter">
                        <path d="M-100 0H100 M0 -100V100" stroke="#d4d4d4" strokeWidth={1} />
                        <rect x={-100} y={-100} width={200} height={200} fill="none" stroke="#e5e7eb" />
                        {pairDetail.scatter.map((p, idx) => (
                          <circle
                            key={p.ts}
                            cx={(p.x / ext) * 94}
                            cy={-(p.y / ext) * 94}
                            r={idx === pairDetail.scatter.length - 1 ? 3.8 : 2.4}
                            fill={idx === pairDetail.scatter.length - 1 ? '#141414' : '#0462d3'}
                            opacity={idx === pairDetail.scatter.length - 1 ? 1 : 0.6}
                          />
                        ))}
                      </svg>
                    );
                  })() : (
                    <p className="sf-empty">--</p>
                  )}
                  <div className={`${mono} mt-1.5 flex justify-between text-[10.5px] text-ink-4`}>
                    <span>X: {activePair.source.replace('USDT', '')}</span>
                    <span>Y: {activePair.target.replace('USDT', '')}</span>
                  </div>
                </div>

                {/* 2. Spread Z-Score Evolution */}
                <div className="border border-line bg-canvas p-3">
                  <div className="flex items-center justify-between text-xs mb-2">
                    <span className="font-semibold text-ink">{t('workbench.networkExt.spreadChartTitle')}</span>
                    <span className={`${mono} text-[11px] text-ink-4`}>±2σ bands</span>
                  </div>
                  {pairDetail.spreadSeries.length > 1 ? (() => {
                    const pts = pairDetail.spreadSeries;
                    const maxAbs = Math.max(2.6, ...pts.map(p => Math.abs(p.zScore)));
                    const yOf = (z: number) => 12 + ((maxAbs - z) / (2 * maxAbs)) * 126;
                    const xOf = (i: number) => 10 + (i / Math.max(1, pts.length - 1)) * 240;
                    const path = pts.map((p, i) => `${xOf(i).toFixed(1)},${yOf(p.zScore).toFixed(1)}`).join(' ');
                    return (
                      <svg viewBox="0 0 260 150" className="w-full h-36" role="img" aria-label="Spread Z-Score">
                        <line x1={10} x2={250} y1={yOf(2)} y2={yOf(2)} stroke="#c22c44" strokeDasharray="3 3" strokeWidth={0.9} opacity={0.6} />
                        <line x1={10} x2={250} y1={yOf(0)} y2={yOf(0)} stroke="#a3a3a3" strokeWidth={0.9} />
                        <line x1={10} x2={250} y1={yOf(-2)} y2={yOf(-2)} stroke="#0d7a50" strokeDasharray="3 3" strokeWidth={0.9} opacity={0.6} />
                        <polyline points={path} fill="none" stroke="#0462d3" strokeWidth={1.6} />
                      </svg>
                    );
                  })() : (
                    <p className="sf-empty">--</p>
                  )}
                  <div className={`${mono} mt-1.5 flex justify-between text-[10.5px] text-ink-4`}>
                    <span>+2σ Above Mean</span>
                    <span>-2σ Below Mean</span>
                  </div>
                </div>

                {/* 3. 13-bin Closed Return Distribution Histogram */}
                <div className="border border-line bg-canvas p-3">
                  <div className="flex items-center justify-between text-xs mb-2">
                    <span className="font-semibold text-ink">
                      {activePair.source.replace('USDT', '')} {t('workbench.networkExt.retDistTitle')}
                    </span>
                    <span className={`${mono} text-[11px] text-ink-4`}>n={pairDetail.sourceHistogram.count}</span>
                  </div>
                  {pairDetail.sourceHistogram.bins.length > 0 ? (() => {
                    const bins = pairDetail.sourceHistogram.bins;
                    const peak = Math.max(1, ...bins);
                    const mid = Math.floor(bins.length / 2);
                    return (
                      <>
                        <div className="flex h-32 items-end gap-1 border-b border-line pt-2">
                          {bins.map((count, i) => (
                            <div key={i} className="flex h-full min-w-0 flex-1 flex-col justify-end text-center">
                              <span className={`${mono} text-[9.5px] text-ink-4`}>{count || ''}</span>
                              <div
                                className={i === mid ? 'bg-ink-4' : i < mid ? 'bg-down' : 'bg-up'}
                                style={{ height: `${(count / peak) * 82}%` }}
                              />
                            </div>
                          ))}
                        </div>
                        <div className={`${mono} mt-1.5 flex justify-between text-[10.5px] text-ink-4`}>
                          <span>-{(pairDetail.sourceHistogram.extent * 100).toFixed(2)}%</span>
                          <span>0</span>
                          <span>+{(pairDetail.sourceHistogram.extent * 100).toFixed(2)}%</span>
                        </div>
                      </>
                    );
                  })() : (
                    <p className="sf-empty">--</p>
                  )}
                </div>
              </div>

              <div className="text-[11.5px] text-ink-4 border-t border-line pt-2.5">
                {pairDetail.caveat}
              </div>
            </div>
          ) : null}
        </Panel>
      )}
    </div>
  );
};
