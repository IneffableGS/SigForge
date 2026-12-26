import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Activity, Pause, Play } from 'lucide-react';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import { apiFetch } from '../../utils/api';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import {
  formatUtcClock,
  usePageVisible,
  useSystemReducedMotion,
  VizStatusTag,
  type DataFeedState,
} from './vizUtils';

interface TopologyNodeMetrics {
  id: string;
  labelZh: string;
  labelEn: string;
  layer: string;
  col: number;
  row: number;
  sourceRef: string;
  descriptionZh: string;
  descriptionEn: string;
  governanceNote?: string;
  status: DataFeedState;
  eventsPerSec: number;
  avgLatencyMs: number | null;
  p95LatencyMs: number | null;
  queueDepth: number;
  lastActiveAt: number | null;
  successCount: number;
  errorCount: number;
  lastDetail: string | null;
}

interface TopologyEdgeMetrics {
  id: string;
  from: string;
  to: string;
  labelZh: string;
  labelEn: string;
  protocol: string;
  isolated: boolean;
  status: DataFeedState;
  eventsPerSec: number;
  avgLatencyMs: number | null;
  lastActiveAt: number | null;
  totalEvents: number;
  errorCount: number;
}

interface TelemetryEventBatch {
  seq: number;
  ts: number;
  edgeId: string;
  from: string;
  to: string;
  kind: string;
  count: number;
  latencyMs: number | null;
  ok: boolean;
  symbol?: string;
  detail?: string;
}

interface TopologySnapshot {
  ts: number;
  runtimeMode: string;
  externalBackendConfigured: boolean;
  nodes: TopologyNodeMetrics[];
  edges: TopologyEdgeMetrics[];
  recentEvents: TelemetryEventBatch[];
}

interface FlowParticle {
  edgeId: string;
  progress: number; // 0..1 along bezier path
  speed: number;
  ok: boolean;
  radius: number;
}

const mono = 'font-code tabular-nums';

const STATUS_STROKE: Record<string, string> = {
  LIVE: '#0d7a50',
  IDLE: '#8a8a8a',
  STALE: '#9a5c0a',
  DEGRADED: '#c22c44',
  UNAVAILABLE: '#9a5c0a',
  FROZEN: '#c22c44',
};

const STATUS_TINT: Record<string, string> = {
  LIVE: 'rgba(13, 122, 80, 0.06)',
  IDLE: 'rgba(20, 20, 20, 0.02)',
  STALE: 'rgba(154, 92, 10, 0.06)',
  DEGRADED: 'rgba(194, 44, 68, 0.08)',
  UNAVAILABLE: 'rgba(154, 92, 10, 0.05)',
  FROZEN: 'rgba(194, 44, 68, 0.06)',
};

function cubicPoint(
  x0: number,
  y0: number,
  cx1: number,
  cy1: number,
  cx2: number,
  cy2: number,
  x1: number,
  y1: number,
  t: number,
): { x: number; y: number } {
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  const uuu = uu * u;
  const ttt = tt * t;
  return {
    x: uuu * x0 + 3 * uu * t * cx1 + 3 * u * tt * cx2 + ttt * x1,
    y: uuu * y0 + 3 * uu * t * cy1 + 3 * u * tt * cy2 + ttt * y1,
  };
}

export const SystemDataFlowTopologyPanel: React.FC = () => {
  const { locale, t } = useI18n();
  const isEn = locale === 'en';
  const sysReduced = useSystemReducedMotion();
  const pageVisible = usePageVisible();

  const [snapshot, setSnapshot] = useState<TopologySnapshot | null>(null);
  const [events, setEvents] = useState<TelemetryEventBatch[]>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string>('binance_ingest');
  const [paused, setPaused] = useState<boolean>(false);
  const [reduceMotion, setReduceMotion] = useState<boolean>(false);
  const [streamStatus, setStreamStatus] = useState<DataFeedState>('IDLE');
  const [probing, setProbing] = useState<boolean>(false);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const snapshotRef = useRef<TopologySnapshot | null>(null);
  const latestLiveSnapshotRef = useRef<TopologySnapshot | null>(null);
  const particlesRef = useRef<FlowParticle[]>([]);
  const pulseRef = useRef<Map<string, number>>(new Map());
  const nodeBoxesRef = useRef<Map<string, { x: number; y: number; w: number; h: number }>>(new Map());
  const pausedRef = useRef<boolean>(paused);
  pausedRef.current = paused;

  const effectiveReduced = sysReduced || reduceMotion;
  const effectiveReducedRef = useRef<boolean>(effectiveReduced);
  effectiveReducedRef.current = effectiveReduced;
  const scheduleRenderRef = useRef<() => void>(() => {});

  // Subscribe to real SSE system telemetry stream (never reconnects on reduced-motion toggle)
  useEffect(() => {
    if (typeof window === 'undefined' || typeof EventSource === 'undefined') return;
    const es = new EventSource('/api/stream/topology');

    es.addEventListener('snapshot', (ev: MessageEvent) => {
      try {
        const snap = JSON.parse(ev.data) as TopologySnapshot;
        latestLiveSnapshotRef.current = snap;
        if (!pausedRef.current) {
          snapshotRef.current = snap;
          setSnapshot(snap);
          setEvents(prev => (prev.length === 0 ? snap.recentEvents : prev));
          scheduleRenderRef.current();
        }
        setStreamStatus('LIVE');
      } catch {
        // ignore
      }
    });

    es.addEventListener('events', (ev: MessageEvent) => {
      try {
        const payload = JSON.parse(ev.data) as { batches?: TelemetryEventBatch[] };
        const batches = payload.batches ?? [];
        if (batches.length === 0) return;
        if (!pausedRef.current) {
          setEvents(prev => [...batches.slice().reverse(), ...prev].slice(0, 45));
        }
        if (!pausedRef.current && !effectiveReducedRef.current) {
          const now = performance.now();
          for (const b of batches) {
            // Spawn particle strictly for this authentic observed event batch
            particlesRef.current.push({
              edgeId: b.edgeId,
              progress: 0,
              speed: Math.min(1.45, Math.max(0.55, 0.72 + Math.log10(b.count + 1) * 0.25)),
              ok: b.ok,
              radius: Math.min(5.2, 2.8 + Math.log10(b.count + 1) * 1.1),
            });
            pulseRef.current.set(b.from, now);
            pulseRef.current.set(b.to, now);
          }
          if (particlesRef.current.length > 90) {
            particlesRef.current.splice(0, particlesRef.current.length - 90);
          }
          scheduleRenderRef.current();
        }
      } catch {
        // ignore
      }
    });

    es.onerror = () => {
      setStreamStatus('UNAVAILABLE');
    };

    return () => {
      es.close();
    };
  }, []);

  // Read-only observation endpoint probe (NEVER triggers research trials or strategy execution)
  const triggerRealCycle = useCallback(async () => {
    setProbing(true);
    try {
      await Promise.all([
        apiFetch('/api/market/asset-network?interval=1h&window=48').catch(() => null),
        apiFetch('/api/forecast/probabilistic?symbol=BTCUSDT&interval=1h&model=har_rv_v1&horizon=12').catch(() => null),
        apiFetch('/api/topology/snapshot').catch(() => null),
      ]);
    } finally {
      setProbing(false);
    }
  }, []);

  // Demand-driven Canvas renderer: zero idle requestAnimationFrame loops when no particles/pulses are active
  useEffect(() => {
    let rafId = 0;
    let lastTs = performance.now();

    const hasActiveAnimation = (now: number): boolean => {
      if (pausedRef.current || effectiveReduced || !pageVisible) return false;
      if (particlesRef.current.length > 0) return true;
      for (const started of pulseRef.current.values()) {
        if (now - started < 460) return true;
      }
      return false;
    };

    const draw = (now: number) => {
      rafId = 0;
      const dt = Math.min(0.08, (now - lastTs) / 1000);
      lastTs = now;

      const canvas = canvasRef.current;
      const wrap = wrapRef.current;
      const snap = snapshotRef.current;

      if (canvas && wrap && pageVisible) {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const width = Math.max(620, Math.floor(wrap.clientWidth));
        const height = 400;
        if (canvas.width !== Math.floor(width * dpr) || canvas.height !== Math.floor(height * dpr)) {
          canvas.width = Math.floor(width * dpr);
          canvas.height = Math.floor(height * dpr);
          canvas.style.width = `${width}px`;
          canvas.style.height = `${height}px`;
        }

        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.save();
          ctx.scale(dpr, dpr);

          // Crisp Light Grid background
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, width, height);
          ctx.strokeStyle = '#f3f4f6';
          ctx.lineWidth = 1;
          for (let gx = 32; gx < width; gx += 40) {
            ctx.beginPath();
            ctx.moveTo(gx + 0.5, 0);
            ctx.lineTo(gx + 0.5, height);
            ctx.stroke();
          }
          for (let gy = 32; gy < height; gy += 40) {
            ctx.beginPath();
            ctx.moveTo(0, gy + 0.5);
            ctx.lineTo(width, gy + 0.5);
            ctx.stroke();
          }

          if (!snap) {
            ctx.fillStyle = '#6b6b6b';
            ctx.font = '13px "Source Serif 4 Variable", "Noto Serif SC Variable", Georgia, serif';
            ctx.textAlign = 'center';
            ctx.fillText(t('viz.topology.connecting'), width / 2, height / 2);
            ctx.restore();
          } else {
            const cols = 6;
            const padX = 16;
            const padY = 26;
            const colStep = (width - padX * 2) / cols;
            const nodeW = Math.max(96, Math.min(168, colStep - 22));
            const nodeH = 74;

            const boxes = new Map<string, { x: number; y: number; w: number; h: number }>();
            for (const n of snap.nodes) {
              const x = padX + n.col * colStep + (colStep - nodeW) / 2;
              const y = padY + n.row * 116;
              boxes.set(n.id, { x, y, w: nodeW, h: nodeH });
            }
            nodeBoxesRef.current = boxes;

            // Column architecture stage labels
            const colLabels = [
              t('viz.topology.col0'),
              t('viz.topology.col1'),
              t('viz.topology.col2'),
              t('viz.topology.col3'),
              t('viz.topology.col4'),
              t('viz.topology.col5'),
            ];
            ctx.fillStyle = '#6b6b6b';
            ctx.font = '9.5px "JetBrains Mono Variable", monospace';
            ctx.textAlign = 'center';
            for (let c = 0; c < cols; c++) {
              ctx.fillText(colLabels[c], padX + c * colStep + colStep / 2, 15);
            }

            // 1. Draw Directed Edges
            const edgeCurves = new Map<
              string,
              { x0: number; y0: number; cx1: number; cy1: number; cx2: number; cy2: number; x1: number; y1: number }
            >();

            for (const e of snap.edges) {
              const bFrom = boxes.get(e.from);
              const bTo = boxes.get(e.to);
              if (!bFrom || !bTo) continue;

              const sameCol = Math.abs(bFrom.x - bTo.x) < 10;
              const x0 = sameCol ? bFrom.x + bFrom.w / 2 : bFrom.x + bFrom.w;
              const y0 = sameCol ? bFrom.y + bFrom.h : bFrom.y + bFrom.h / 2;
              const x1 = sameCol ? bTo.x + bTo.w / 2 : bTo.x;
              const y1 = sameCol ? bTo.y : bTo.y + bTo.h / 2;
              const dx = Math.max(24, Math.abs(x1 - x0) * 0.45);
              const cx1 = sameCol ? x0 : x0 + dx;
              const cy1 = sameCol ? (y0 + y1) / 2 : y0;
              const cx2 = sameCol ? x1 : x1 - dx;
              const cy2 = sameCol ? (y0 + y1) / 2 : y1;

              edgeCurves.set(e.id, { x0, y0, cx1, cy1, cx2, cy2, x1, y1 });

              const touchesSelected = e.from === selectedNodeId || e.to === selectedNodeId;
              const active = e.status === 'LIVE' && e.eventsPerSec > 0;
              const baseStroke =
                e.isolated || e.status === 'UNAVAILABLE'
                  ? '#d4d4d4'
                  : e.status === 'DEGRADED'
                    ? '#c22c44'
                    : active
                      ? '#0462d3'
                      : '#cbd5e1';

              ctx.save();
              ctx.strokeStyle = baseStroke;
              ctx.globalAlpha = touchesSelected ? 0.95 : active ? 0.65 : 0.45;
              ctx.lineWidth = active ? Math.min(3.4, 1.3 + Math.log10(e.eventsPerSec + 1) * 1.4) : 1.1;
              if (e.isolated || e.status === 'IDLE' || e.status === 'UNAVAILABLE') {
                ctx.setLineDash([4, 4]);
              }
              ctx.beginPath();
              ctx.moveTo(x0, y0);
              ctx.bezierCurveTo(cx1, cy1, cx2, cy2, x1, y1);
              ctx.stroke();

              // Small arrowhead at target
              ctx.setLineDash([]);
              ctx.fillStyle = baseStroke;
              ctx.beginPath();
              ctx.arc(x1, y1, 2.5, 0, Math.PI * 2);
              ctx.fill();
              ctx.restore();
            }

            // 2. Advance & Render Real Event-Driven Particles (zero particles when no real events arrived)
            const nextParticles: FlowParticle[] = [];
            for (const p of particlesRef.current) {
              if (!pausedRef.current) {
                p.progress += p.speed * dt;
              }
              if (p.progress >= 1) continue;
              nextParticles.push(p);

              const curve = edgeCurves.get(p.edgeId);
              if (!curve) continue;
              const pt = cubicPoint(curve.x0, curve.y0, curve.cx1, curve.cy1, curve.cx2, curve.cy2, curve.x1, curve.y1, p.progress);

              ctx.save();
              ctx.beginPath();
              ctx.arc(pt.x, pt.y, p.radius + 2.2, 0, Math.PI * 2);
              ctx.fillStyle = p.ok ? 'rgba(4, 98, 211, 0.18)' : 'rgba(194, 44, 68, 0.22)';
              ctx.fill();

              ctx.beginPath();
              ctx.arc(pt.x, pt.y, p.radius, 0, Math.PI * 2);
              ctx.fillStyle = p.ok ? '#0462d3' : '#c22c44';
              ctx.fill();
              ctx.restore();
            }
            particlesRef.current = nextParticles;

            // 3. Draw System Nodes
            for (const n of snap.nodes) {
              const box = boxes.get(n.id);
              if (!box) continue;
              const isSelected = n.id === selectedNodeId;
              const stroke = STATUS_STROKE[n.status] ?? '#8a8a8a';
              const tint = STATUS_TINT[n.status] ?? '#ffffff';

              // Subtle real-event arrival pulse (decays over 450ms; never loops!)
              const pulseStart = pulseRef.current.get(n.id);
              const pulseAge = pulseStart !== undefined ? now - pulseStart : 9999;
              const pulseAlpha = !effectiveReduced && pulseAge < 450 ? (1 - pulseAge / 450) * 0.35 : 0;

              ctx.save();
              if (pulseAlpha > 0.01) {
                ctx.strokeStyle = `rgba(4, 98, 211, ${pulseAlpha.toFixed(2)})`;
                ctx.lineWidth = 4;
                ctx.strokeRect(box.x - 2, box.y - 2, box.w + 4, box.h + 4);
              }

              ctx.fillStyle = '#ffffff';
              ctx.fillRect(box.x, box.y, box.w, box.h);
              ctx.fillStyle = tint;
              ctx.fillRect(box.x, box.y, box.w, box.h);

              ctx.strokeStyle = isSelected ? '#0462d3' : stroke;
              ctx.lineWidth = isSelected ? 2 : 1.2;
              if (n.status === 'FROZEN' || n.status === 'UNAVAILABLE') {
                ctx.setLineDash([4, 3]);
              }
              ctx.strokeRect(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1);
              ctx.setLineDash([]);

              // Status bar on top edge
              ctx.fillStyle = stroke;
              ctx.fillRect(box.x, box.y, box.w, 3);

              // Node Title
              ctx.fillStyle = '#141414';
              ctx.font = '600 11px "Source Serif 4 Variable", "Noto Serif SC Variable", Georgia, serif';
              ctx.textAlign = 'left';
              const title = isEn ? n.labelEn : n.labelZh;
              const clippedTitle = title.length > 15 ? `${title.slice(0, 14)}…` : title;
              ctx.fillText(clippedTitle, box.x + 8, box.y + 20);

              // Explicit status text (never color-only)
              ctx.fillStyle = stroke;
              ctx.font = '600 9.5px "JetBrains Mono Variable", monospace';
              ctx.fillText(n.status, box.x + 8, box.y + 35);

              // Real rate & latency readout
              ctx.fillStyle = '#3a3a3a';
              ctx.font = '10px "JetBrains Mono Variable", monospace';
              const rateStr = n.status === 'FROZEN' || n.status === 'UNAVAILABLE' ? '--' : `${n.eventsPerSec.toFixed(1)} ev/s`;
              ctx.fillText(rateStr, box.x + 8, box.y + 52);

              ctx.fillStyle = '#6b6b6b';
              const latStr = n.avgLatencyMs !== null ? `${n.avgLatencyMs}ms` : 'lat --';
              ctx.fillText(`${latStr} · q:${n.queueDepth}`, box.x + 8, box.y + 65);

              ctx.restore();
            }

            // Outer frame
            ctx.strokeStyle = '#e5e7eb';
            ctx.lineWidth = 1;
            ctx.strokeRect(0.5, 0.5, width - 1, height - 1);
            ctx.restore();
          }
        }
      }

      if (hasActiveAnimation(now)) {
        rafId = window.requestAnimationFrame(draw);
      }
    };

    const scheduleRender = () => {
      if (rafId !== 0) return;
      lastTs = performance.now();
      rafId = window.requestAnimationFrame(draw);
    };
    scheduleRenderRef.current = scheduleRender;
    scheduleRender();

    const ro =
      typeof ResizeObserver !== 'undefined' && wrapRef.current
        ? new ResizeObserver(() => scheduleRender())
        : null;
    if (ro && wrapRef.current) ro.observe(wrapRef.current);

    return () => {
      if (rafId !== 0) window.cancelAnimationFrame(rafId);
      ro?.disconnect();
    };
  }, [selectedNodeId, pageVisible, effectiveReduced, paused, isEn, t]);

  const handleCanvasClick = (ev: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    for (const [id, box] of nodeBoxesRef.current.entries()) {
      if (mx >= box.x && mx <= box.x + box.w && my >= box.y && my <= box.y + box.h) {
        setSelectedNodeId(id);
        return;
      }
    }
  };

  const selectedNode = useMemo(
    () => snapshot?.nodes.find(n => n.id === selectedNodeId) ?? snapshot?.nodes[0] ?? null,
    [snapshot, selectedNodeId],
  );

  const filteredEvents = useMemo(() => {
    if (!selectedNode) return events.slice(0, 14);
    const matching = events.filter(e => e.from === selectedNode.id || e.to === selectedNode.id);
    return (matching.length > 0 ? matching : events).slice(0, 14);
  }, [events, selectedNode]);

  const liveNodeCount = snapshot?.nodes.filter(n => n.status === 'LIVE').length ?? 0;
  const totalRate = snapshot?.edges.reduce((acc, e) => acc + e.eventsPerSec, 0) ?? 0;
  const totalErrors = snapshot?.nodes.reduce((acc, n) => acc + n.errorCount, 0) ?? 0;

  return (
    <Panel
      title={t('viz.topology.title')}
      meta={t('viz.topology.meta')}
      badge={<VizStatusTag state={paused ? 'REPLAY' : streamStatus} locale={locale} />}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="sf-btn sf-btn-primary sf-btn-sm"
            onClick={() => void triggerRealCycle()}
            disabled={probing}
            title={getObservatoryCopy(locale).liveObs.probeTitle}
          >
            <Activity className="w-3.5 h-3.5" aria-hidden="true" />
            <span>
              {probing
                ? getObservatoryCopy(locale).liveObs.probingLabel
                : getObservatoryCopy(locale).liveObs.probeLabel}
            </span>
          </button>
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-pressed={paused}
            onClick={() => {
              setPaused(p => {
                const next = !p;
                if (!next && latestLiveSnapshotRef.current) {
                  snapshotRef.current = latestLiveSnapshotRef.current;
                  setSnapshot(latestLiveSnapshotRef.current);
                }
                return next;
              });
            }}
          >
            {paused ? <Play className="w-3.5 h-3.5" aria-hidden="true" /> : <Pause className="w-3.5 h-3.5" aria-hidden="true" />}
            <span>{paused ? t('viz.topology.resume') : t('viz.topology.pause')}</span>
          </button>
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-pressed={reduceMotion}
            onClick={() => setReduceMotion(v => !v)}
          >
            {t('viz.topology.lowMotion')}
          </button>
        </div>
      }
      actionsBelow
    >
      <Readout label={t('viz.topology.readoutLabel')}>
        <ReadoutItem
          lead
          label={t('viz.topology.throughput')}
          value={`${totalRate.toFixed(1)} ev/s`}
          note={t('viz.topology.nodesLiveNote', { live: liveNodeCount, total: snapshot?.nodes.length ?? '--' })}
          tone={liveNodeCount > 0 ? 'up' : 'muted'}
        />
        <ReadoutItem
          label={t('viz.topology.omsBoundary')}
          value={snapshot?.externalBackendConfigured ? 'EXTERNAL' : 'UNAVAILABLE'}
          note={t('viz.topology.omsIsolated')}
          tone="warn"
        />
        <ReadoutItem
          label={t('viz.topology.freezeZone')}
          value="FROZEN"
          note="FREEZE-2026-11-05"
          tone="down"
        />
        <ReadoutItem
          label={t('viz.topology.errorCount')}
          value={totalErrors}
          tone={totalErrors > 0 ? 'warn' : 'up'}
        />
        <ReadoutItem
          label={t('viz.topology.snapshotTime')}
          value={formatUtcClock(snapshot?.ts, true)}
          note="UTC"
        />
      </Readout>

      {/* Topology Canvas */}
      <div className="mt-4 overflow-x-auto" ref={wrapRef}>
        <canvas
          ref={canvasRef}
          onClick={handleCanvasClick}
          className="block w-full min-w-[620px] cursor-pointer select-none"
          role="img"
          aria-label={t('viz.topology.canvasAria')}
        />
      </div>

      {/* Node Detail Inspector + Real-Time Event Trace */}
      <div className="mt-4 grid grid-cols-1 gap-6 border-t border-line pt-4 lg:grid-cols-[340px_minmax(0,1fr)]">
        {/* Selected Module Details */}
        <div className="min-w-0">
          {selectedNode ? (
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="m-0 font-display text-base font-semibold text-ink">
                  {isEn ? selectedNode.labelEn : selectedNode.labelZh}
                </h4>
                <VizStatusTag state={selectedNode.status} locale={locale} />
              </div>
              <p className="m-0 text-xs text-ink-3 leading-relaxed">
                {isEn ? selectedNode.descriptionEn : selectedNode.descriptionZh}
              </p>
              <div className={`${mono} text-[11px] text-ink-4 break-all`}>
                {t('viz.topology.sourceLabel')}: {selectedNode.sourceRef}
              </div>
              {selectedNode.governanceNote && (
                <div className="sf-notice text-xs" data-tone="warn">
                  {selectedNode.governanceNote}
                </div>
              )}
              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 border-t border-line pt-2.5 text-xs">
                <div>
                  <dt className="text-ink-4">{t('viz.topology.eventRate')}</dt>
                  <dd className={`${mono} m-0 text-ink`}>{selectedNode.eventsPerSec.toFixed(2)} ev/s</dd>
                </div>
                <div>
                  <dt className="text-ink-4">{t('viz.topology.latency')}</dt>
                  <dd className={`${mono} m-0 text-ink`}>
                    {selectedNode.avgLatencyMs !== null ? `${selectedNode.avgLatencyMs}ms` : '--'} /{' '}
                    {selectedNode.p95LatencyMs !== null ? `${selectedNode.p95LatencyMs}ms` : '--'}
                  </dd>
                </div>
                <div>
                  <dt className="text-ink-4">{t('viz.topology.queueBuffer')}</dt>
                  <dd className={`${mono} m-0 text-ink`}>{selectedNode.queueDepth}</dd>
                </div>
                <div>
                  <dt className="text-ink-4">{t('viz.topology.successError')}</dt>
                  <dd className={`${mono} m-0 text-ink`}>
                    <span className="text-up">{selectedNode.successCount}</span> /{' '}
                    <span className={selectedNode.errorCount > 0 ? 'text-down' : 'text-ink-4'}>{selectedNode.errorCount}</span>
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-ink-4">{t('viz.topology.lastActivity')}</dt>
                  <dd className={`${mono} m-0 text-ink-2`}>
                    {formatUtcClock(selectedNode.lastActiveAt, true)} UTC
                    {selectedNode.lastDetail ? ` · ${selectedNode.lastDetail}` : ''}
                  </dd>
                </div>
              </dl>
            </div>
          ) : (
            <p className="sf-empty">--</p>
          )}
        </div>

        {/* Real Event Trace Stream */}
        <div className="min-w-0 border-t border-line pt-4 lg:border-t-0 lg:border-l lg:pl-5 lg:pt-0">
          <div className="flex items-center justify-between gap-2 mb-2">
            <h4 className="m-0 text-sm font-semibold text-ink">
              {t('viz.topology.traceTitle')}
            </h4>
            <span className={`${mono} text-[11px] text-ink-4`}>
              {selectedNode ? `${t('viz.topology.focusPrefix')}: ${isEn ? selectedNode.labelEn : selectedNode.labelZh}` : ''}
            </span>
          </div>
          {filteredEvents.length > 0 ? (
            <div className="max-h-56 overflow-auto divide-y divide-line text-xs">
              {filteredEvents.map(ev => (
                <div key={ev.seq} className="grid grid-cols-[64px_110px_minmax(0,1fr)_56px] items-baseline gap-2 py-1.5">
                  <span className={`${mono} text-ink-4`}>{formatUtcClock(ev.ts, true)}</span>
                  <span className={`${mono} truncate ${ev.ok ? 'text-tide' : 'text-down'}`} title={ev.kind}>
                    {ev.kind}
                  </span>
                  <span className="truncate text-ink-2" title={ev.detail || ev.edgeId}>
                    {ev.detail || `${ev.from} -> ${ev.to}`}
                  </span>
                  <span className={`${mono} text-right text-ink-3`}>
                    {ev.latencyMs !== null ? `${ev.latencyMs}ms` : `×${ev.count}`}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="sf-empty">
              {t('viz.topology.noModuleEvents')}
            </p>
          )}
        </div>
      </div>
    </Panel>
  );
};
