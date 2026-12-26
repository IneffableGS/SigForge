import React, { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  GitBranch,
  Pause,
  Play,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';

import {
  fetchPitEvolution,
  fetchPitLifecycle,
  fetchPitQualityMatrix,
  fetchPitSummary,
  type PitEvolutionResponse,
  type PitLifecycleResponse,
  type PitQualityCell,
  type PitQualityMatrixResponse,
  type PitSummaryResponse,
  type PitViewMode,
} from '../../api/pitObservatory';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import { Panel, ScreenHead } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import { usePageVisible, useSystemReducedMotion } from '../visualizations/vizUtils';

type PitSection = 'evolution' | 'bump' | 'lifecycle' | 'quality' | 'readiness';

const CONFIDENCE_TONE: Record<string, 'up' | 'tide' | 'warn' | 'down' | 'neutral'> = {
  AUTHORITATIVE_OBSERVED: 'up',
  ARCHIVE_EVIDENCE_RECONSTRUCTED: 'tide',
  INFERRED: 'warn',
  UNVERIFIABLE: 'down',
  RETROSPECTIVE_ACTIVE_ONLY: 'warn',
};

const LIFECYCLE_TONE: Record<string, 'up' | 'down' | 'warn' | 'sim' | 'neutral'> = {
  ACTIVE_TRADING: 'up',
  DELISTED_IN_EXCHANGEINFO: 'down',
  DELISTED_GONE_FROM_EXCHANGEINFO: 'down',
  MIGRATED_OR_REBRANDED: 'sim',
  DELIVERY_CONTRACT: 'neutral',
  PRE_MARKET_OR_NON_STANDARD: 'warn',
};

/**
 * 3-Tier Ranked Polar Star Map layout (mathematically zero node/label overlap across 20+ symbols):
 *   - Tier 1 (#1–#4): Inner precision circle
 *   - Tier 2 (#5–#12): Middle orbital ring
 *   - Tier 3 (#13+): Outer orbital ring
 */
function rankedStarPos(rank: number, total: number, width: number, height: number) {
  const cx = width / 2;
  const cy = height / 2;
  if (rank <= 4) {
    const idx = rank - 1;
    const count = Math.min(4, total);
    const angle = (idx / Math.max(1, count)) * Math.PI * 2 - Math.PI / 4;
    return { x: cx + Math.cos(angle) * 108, y: cy + Math.sin(angle) * 66 };
  }
  if (rank <= 12) {
    const idx = rank - 5;
    const count = Math.min(8, Math.max(1, total - 4));
    const angle = ((idx + 0.5) / count) * Math.PI * 2 - Math.PI / 2;
    return { x: cx + Math.cos(angle) * 228, y: cy + Math.sin(angle) * 126 };
  }
  const idx = rank - 13;
  const count = Math.max(1, total - 12);
  const angle = ((idx + 0.5) / count) * Math.PI * 2 - Math.PI / 2;
  return { x: cx + Math.cos(angle) * 352, y: cy + Math.sin(angle) * 182 };
}

export const PitObservatoryView: React.FC<{
  initialSummary?: PitSummaryResponse | null;
  initialEvolution?: PitEvolutionResponse | null;
  initialLifecycle?: PitLifecycleResponse | null;
  initialQuality?: PitQualityMatrixResponse | null;
}> = ({
  initialSummary = null,
  initialEvolution = null,
  initialLifecycle = null,
  initialQuality = null,
}) => {
  const { locale } = useI18n();
  const isEn = locale === 'en';
  const allCopy = getObservatoryCopy(locale);
  const copy = allCopy.pit;
  const vCopy = allCopy.visuals;
  const pageVisible = usePageVisible();
  const reducedMotion = useSystemReducedMotion();

  const [section, setSection] = useState<PitSection>('evolution');
  const [viewMode, setViewMode] = useState<PitViewMode>('AS_OF');
  const [summary, setSummary] = useState<PitSummaryResponse | null>(initialSummary);
  const [evolution, setEvolution] = useState<PitEvolutionResponse | null>(initialEvolution);
  const [lifecycle, setLifecycle] = useState<PitLifecycleResponse | null>(initialLifecycle);
  const [quality, setQuality] = useState<PitQualityMatrixResponse | null>(initialQuality);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [snapIdx, setSnapIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speedMs, setSpeedMs] = useState<number>(750);
  const [rangeStart, setRangeStart] = useState<number>(0);
  const [rangeEnd, setRangeEnd] = useState<number>(0);
  const [selectedSymbol, setSelectedSymbol] = useState<string>('BTCUSDT');
  const [lifecycleFilter, setLifecycleFilter] = useState<string>('');
  const [selectedQualityCell, setSelectedQualityCell] = useState<PitQualityCell | null>(null);

  const loadAll = async (signal?: AbortSignal, modeOverride?: PitViewMode) => {
    const activeViewMode = modeOverride ?? viewMode;
    setLoading(true);
    setError(null);
    try {
      const [sumRes, evoRes, lifeRes, qualRes] = await Promise.all([
        fetchPitSummary(signal),
        fetchPitEvolution({ viewMode: activeViewMode }, signal),
        fetchPitLifecycle({ limit: 180 }, signal),
        fetchPitQualityMatrix(signal),
      ]);
      if (signal?.aborted) return;
      setSummary(sumRes);
      setEvolution(evoRes);
      setLifecycle(lifeRes);
      setQuality(qualRes);
      const n = evoRes.snapshots.length;
      if (n > 0) {
        setRangeStart(0);
        setRangeEnd(n - 1);
        setSnapIdx(prev => (prev > 0 && prev < n ? prev : n - 1));
      }
    } catch (err) {
      if (signal?.aborted) return;
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  const switchViewMode = async (nextMode: PitViewMode) => {
    if (nextMode === viewMode) return;
    setViewMode(nextMode);
    if (initialEvolution) return;
    setLoading(true);
    try {
      const evoRes = await fetchPitEvolution({ viewMode: nextMode });
      setEvolution(evoRes);
      const n = evoRes.snapshots.length;
      if (n > 0) {
        setRangeStart(0);
        setRangeEnd(n - 1);
        setSnapIdx(prev => Math.min(prev, n - 1));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialSummary || initialEvolution || initialLifecycle || initialQuality) {
      const n = initialEvolution?.snapshots.length ?? 0;
      if (n > 0) {
        setRangeStart(0);
        setRangeEnd(n - 1);
        setSnapIdx(n - 1);
      }
      return;
    }
    const ctrl = new AbortController();
    void loadAll(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  const snapshots = evolution?.snapshots ?? [];
  const safeRangeStart = Math.max(0, Math.min(rangeStart, Math.max(0, snapshots.length - 1)));
  const safeRangeEnd = Math.max(safeRangeStart, Math.min(rangeEnd, Math.max(0, snapshots.length - 1)));
  const currentSnap = snapshots[Math.min(snapIdx, Math.max(0, snapshots.length - 1))] ?? null;

  useEffect(() => {
    if (!playing || !pageVisible || snapshots.length < 2) return;
    const id = window.setInterval(() => {
      setSnapIdx(prev => {
        if (prev >= safeRangeEnd) {
          setPlaying(false);
          return safeRangeEnd;
        }
        return prev + 1;
      });
    }, speedMs);
    return () => window.clearInterval(id);
  }, [playing, pageVisible, speedMs, snapshots.length, safeRangeEnd]);

  const symbolHistory = useMemo(() => {
    if (!selectedSymbol || snapshots.length === 0) return [];
    return snapshots.map(s => {
      const hit = s.members.find(m => m.symbol === selectedSymbol);
      return {
        date: s.date,
        inPool: Boolean(hit),
        rank: hit?.rank ?? null,
        lifecycle: hit?.lifecycle_status ?? null,
      };
    });
  }, [snapshots, selectedSymbol]);

  const bumpSeries = useMemo(() => {
    const slice = snapshots.slice(safeRangeStart, safeRangeEnd + 1);
    if (slice.length === 0) {
      return {
        dates: [] as string[],
        lines: [] as { symbol: string; color: string; points: { xIdx: number; rank: number | null }[] }[],
      };
    }
    const counts = new Map<string, number>();
    for (const s of slice) {
      for (const m of s.members) {
        counts.set(m.symbol, (counts.get(m.symbol) ?? 0) + 1);
      }
    }
    const topSyms = Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .slice(0, 9)
      .map(([sym]) => sym);
    if (selectedSymbol && !topSyms.includes(selectedSymbol) && counts.has(selectedSymbol)) {
      topSyms.push(selectedSymbol);
    }
    const palette = ['#0462d3', '#0d7a50', '#c22c44', '#9a5c0a', '#4e41bb', '#0f766e', '#7c2d12', '#1d4ed8', '#6b7280', '#141414'];
    const lines = topSyms.map((sym, idx) => ({
      symbol: sym,
      color: sym === selectedSymbol ? '#0462d3' : palette[idx % palette.length],
      points: slice.map((s, xIdx) => {
        const hit = s.members.find(m => m.symbol === sym);
        return { xIdx, rank: hit?.rank ?? null };
      }),
    }));
    return { dates: slice.map(s => s.date), lines };
  }, [snapshots, safeRangeStart, safeRangeEnd, selectedSymbol]);

  const filteredContracts = useMemo(() => {
    const all = lifecycle?.contracts ?? [];
    if (!lifecycleFilter) return all;
    return all.filter(c => c.lifecycle_status === lifecycleFilter || c.asset_class === lifecycleFilter);
  }, [lifecycle, lifecycleFilter]);

  const effectiveViewMode: PitViewMode = evolution?.view_mode ?? viewMode;

  const activeEdgesForCurrentSnap = useMemo(() => {
    if (!currentSnap || !evolution) return [];
    const curSet = new Set(currentSnap.members.map(m => m.symbol));
    return evolution.defined_edges
      .filter(e => {
        if (!curSet.has(e.source) || !curSet.has(e.target)) return false;
        if (effectiveViewMode === 'AS_OF' && e.effective_ts_ms && e.effective_ts_ms > currentSnap.as_of_ts_ms) {
          return false;
        }
        return true;
      })
      .slice(0, 36);
  }, [currentSnap, evolution, effectiveViewMode]);

  const posMap = useMemo(() => {
    const m = new Map<string, { x: number; y: number }>();
    if (!currentSnap) return m;
    const total = currentSnap.members.length;
    currentSnap.members.forEach(mem => {
      m.set(mem.symbol, rankedStarPos(mem.rank, total, 860, 440));
    });
    return m;
  }, [currentSnap]);

  const conciseHostMode =
    summary?.active_mode === 'LIVE_PIT_UM_SQLITE'
      ? vCopy.hostModePitSqlite
      : summary?.active_mode === 'LOCAL_MONTHLY_PIT_JSON'
        ? vCopy.hostModeMonthlyJson
        : summary?.active_mode
          ? vCopy.hostModeArchiveMeta
          : '--';
  const wiringStatusRaw = summary?.readiness.layers[2]?.status ?? '--';
  const conciseWiring =
    wiringStatusRaw === 'READY' ? vCopy.wiringReadyShort : wiringStatusRaw === '--' ? '--' : vCopy.wiringGapShort;
  const fullSnapUnverified =
    (summary?.full_snapshot_verification_status ?? evolution?.full_snapshot_verification_status) ===
    'FULL_SNAPSHOT_NOT_VERIFIED';

  return (
    <div className="space-y-5" data-testid="pit-observatory-view">
      <ScreenHead
        title={copy.title}
        lede={copy.lede}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tag tone="sim">{copy.readOnlyBadge}</Tag>
            <Tag tone="warn">{copy.l2NeqL3Badge}</Tag>
            {fullSnapUnverified && <Tag tone="warn">FULL_SNAPSHOT_NOT_VERIFIED</Tag>}
            <button
              type="button"
              className="sf-btn sf-btn-ghost sf-btn-sm"
              onClick={() => void loadAll()}
              disabled={loading}
              aria-label="Refresh PIT Observatory"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            </button>
          </div>
        }
      >
        {error && (
          <div className="sf-notice" data-tone="down" role="alert">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="text-[12.5px]">
              {copy.loadError}
              {error}
            </span>
          </div>
        )}

        <Readout label="PIT Observatory Summary">
          <ReadoutItem
            lead
            label={copy.hostMode}
            value={conciseHostMode}
            note={summary?.active_mode ? `${summary.active_mode} · ${evolution?.granularity ?? '--'}` : '--'}
          />
          <ReadoutItem
            label={copy.snapshots}
            value={evolution ? String(evolution.summary.n_snapshots) : '--'}
            note={
              evolution?.summary.first_as_of_utc
                ? `${evolution.summary.first_as_of_utc.slice(0, 10)} → ${evolution.summary.last_as_of_utc?.slice(0, 10) ?? '--'}`
                : '--'
            }
          />
          <ReadoutItem
            label={copy.distinctDelisted}
            value={
              evolution?.summary.distinct_symbols_ever_selected != null
                ? effectiveViewMode === 'AS_OF'
                  ? String(evolution.summary.distinct_symbols_ever_selected)
                  : `${evolution.summary.distinct_symbols_ever_selected} / ${evolution.summary.delisted_symbol_count ?? 0}`
                : '--'
            }
            note={
              effectiveViewMode === 'AS_OF'
                ? vCopy.starCausalHidden
                : evolution?.summary.mean_overlap_with_static_pool != null
                  ? `${copy.meanFixed20Overlap} ${(evolution.summary.mean_overlap_with_static_pool * 100).toFixed(1)}%`
                  : '--'
            }
          />
          <ReadoutItem label={copy.sealedSnapshot} value="267 / 309w" note={copy.sealedSnapshotNote} />
          <ReadoutItem
            label={copy.wbPitChain}
            value={conciseWiring}
            tone={wiringStatusRaw === 'READY' ? 'up' : 'warn'}
            note={`${wiringStatusRaw} · ${copy.wbPitChainNote}`}
          />
        </Readout>
      </ScreenHead>

      <div className="border-y border-line bg-surface px-4 py-2 flex flex-wrap items-center gap-1.5" role="tablist">
        {(
          [
            ['evolution', copy.tabEvolution],
            ['bump', copy.tabBump],
            ['lifecycle', copy.tabLifecycle],
            ['quality', copy.tabQuality],
            ['readiness', copy.tabReadiness],
          ] as [PitSection, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={section === id}
            data-testid={`pit-tab-${id}`}
            onClick={() => setSection(id)}
            className={`px-3 py-1.5 text-xs font-medium border transition-colors cursor-pointer ${
              section === id
                ? 'bg-tide-soft text-tide border-tide-border'
                : 'text-ink-3 border-transparent hover:text-ink hover:bg-hover'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {section === 'evolution' && (
        <div className="space-y-4" data-testid="pit-section-evolution">
          <Panel
            title={copy.evoTitle}
            meta={evolution?.edge_semantics_zh ?? copy.evoMetaFallback}
            badge={
              <div className="flex flex-wrap items-center gap-1.5">
                <div className="inline-flex border border-line bg-canvas text-[11px]" role="group" aria-label="PIT causality mode">
                  <button
                    type="button"
                    data-testid="pit-mode-as-of"
                    onClick={() => void switchViewMode('AS_OF')}
                    className={`px-2 py-0.5 font-code cursor-pointer ${
                      effectiveViewMode === 'AS_OF' ? 'bg-tide text-on-accent font-semibold' : 'text-ink-2 hover:bg-hover'
                    }`}
                  >
                    {vCopy.asOfBtn}
                  </button>
                  <button
                    type="button"
                    data-testid="pit-mode-retro"
                    onClick={() => void switchViewMode('RETROSPECTIVE')}
                    className={`px-2 py-0.5 font-code cursor-pointer ${
                      effectiveViewMode === 'RETROSPECTIVE' ? 'bg-warn text-white font-semibold' : 'text-ink-2 hover:bg-hover'
                    }`}
                  >
                    {vCopy.retroBtn}
                  </button>
                </div>
                <Tag tone="sim">HISTORICAL REPLAY</Tag>
                {currentSnap && <Tag tone="tide">{currentSnap.date}</Tag>}
              </div>
            }
            marks
          >
            <div className="sf-notice mb-3" data-tone={effectiveViewMode === 'AS_OF' ? 'tide' : 'warn'} data-testid="pit-causality-banner">
              <span className="text-xs">
                {effectiveViewMode === 'AS_OF' ? vCopy.asOfBanner : vCopy.retroBanner}
                {fullSnapUnverified ? ` · ${vCopy.fullSnapNotVerified}` : ''}
              </span>
            </div>
            {snapshots.length === 0 ? (
              <p className="sf-empty">{evolution?.unavailable_reason_zh ?? copy.noSnapshots}</p>
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3 border border-line bg-canvas px-3 py-2 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      className="sf-btn sf-btn-secondary sf-btn-sm"
                      aria-label="Previous period"
                      disabled={snapIdx <= safeRangeStart}
                      onClick={() => {
                        setPlaying(false);
                        setSnapIdx(i => Math.max(safeRangeStart, i - 1));
                      }}
                    >
                      <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      data-testid="pit-play-toggle"
                      className="sf-btn sf-btn-action sf-btn-sm"
                      onClick={() => {
                        if (snapIdx >= safeRangeEnd) setSnapIdx(safeRangeStart);
                        setPlaying(p => !p);
                      }}
                    >
                      {playing ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                      <span>{playing ? copy.pause : copy.playHistory}</span>
                    </button>
                    <button
                      type="button"
                      className="sf-btn sf-btn-secondary sf-btn-sm"
                      aria-label="Next period"
                      disabled={snapIdx >= safeRangeEnd}
                      onClick={() => {
                        setPlaying(false);
                        setSnapIdx(i => Math.min(safeRangeEnd, i + 1));
                      }}
                    >
                      <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    <select
                      aria-label="Playback speed"
                      className="sf-input text-xs py-0.5 font-code"
                      value={speedMs}
                      onChange={e => setSpeedMs(Number(e.target.value))}
                    >
                      <option value={1400}>0.5×</option>
                      <option value={750}>1.0×</option>
                      <option value={350}>2.0×</option>
                    </select>
                  </div>

                  <div className="flex flex-1 min-w-[200px] items-center gap-2">
                    <span className="font-code text-ink-3">{snapshots[safeRangeStart]?.date}</span>
                    <input
                      type="range"
                      aria-label="Historical date slider"
                      className="flex-1 accent-tide"
                      min={safeRangeStart}
                      max={safeRangeEnd}
                      value={Math.min(snapIdx, safeRangeEnd)}
                      onChange={e => {
                        setPlaying(false);
                        setSnapIdx(Number(e.target.value));
                      }}
                    />
                    <span className="font-code text-ink-3">{snapshots[safeRangeEnd]?.date}</span>
                  </div>

                  <div className="font-code text-ink-2">
                    {currentSnap && (
                      <>
                        {effectiveViewMode === 'RETROSPECTIVE' && currentSnap.overlap_with_fixed20 != null ? (
                          <>
                            {copy.overlapFixed20}: <strong>{(currentSnap.overlap_with_fixed20 * 100).toFixed(1)}%</strong> ·{' '}
                          </>
                        ) : (
                          <>
                            <span className="text-tide font-semibold">AS_OF</span> ·{' '}
                          </>
                        )}
                        {copy.entered} <span className="text-up">+{currentSnap.entered.length}</span> · {copy.exited}{' '}
                        <span className="text-down">-{currentSnap.exited.length}</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_350px]">
                  <div className="border border-line bg-surface p-2 overflow-x-auto">
                    <svg
                      viewBox="0 0 860 440"
                      className="w-full min-w-[640px] h-auto block"
                      role="img"
                      aria-label="PIT dynamic pool star map"
                      data-testid="pit-evolution-svg"
                    >
                      {/* Crosshair axes & 3 ranked concentric precision orbits */}
                      <line x1="430" y1="24" x2="430" y2="416" stroke="#f0f0f0" strokeWidth="1" />
                      <line x1="44" y1="220" x2="816" y2="220" stroke="#f0f0f0" strokeWidth="1" />
                      <ellipse cx="430" cy="220" rx="108" ry="66" fill="none" stroke="#d9e5f7" strokeDasharray="3 3" />
                      <ellipse cx="430" cy="220" rx="228" ry="126" fill="none" stroke="#e6e6e6" strokeDasharray="4 4" />
                      <ellipse cx="430" cy="220" rx="352" ry="182" fill="none" stroke="#ececec" strokeDasharray="2 4" />
                      <text x="430" y="148" textAnchor="middle" fontSize="9.5" fill="#0462d3" fontFamily="var(--font-code)">
                        {vCopy.starTier1}
                      </text>
                      <text x="430" y="88" textAnchor="middle" fontSize="9.5" fill="#5c5c5c" fontFamily="var(--font-code)">
                        {vCopy.starTier2}
                      </text>
                      <text x="430" y="30" textAnchor="middle" fontSize="9.5" fill="#6b6b6b" fontFamily="var(--font-code)">
                        {vCopy.starTier3}
                      </text>

                      {activeEdgesForCurrentSnap.map((e, idx) => {
                        const p1 = posMap.get(e.source);
                        const p2 = posMap.get(e.target);
                        if (!p1 || !p2) return null;
                        const isMig = e.relation_type.startsWith('MIGRATION');
                        const touchesSel = e.source === selectedSymbol || e.target === selectedSymbol;
                        return (
                          <line
                            key={`${e.source}-${e.target}-${idx}`}
                            x1={p1.x}
                            y1={p1.y}
                            x2={p2.x}
                            y2={p2.y}
                            stroke={isMig ? '#4e41bb' : touchesSel ? '#0462d3' : '#d4d4d4'}
                            strokeWidth={isMig ? 1.8 : touchesSel ? 1.4 : 0.75}
                            strokeDasharray={isMig ? '5 3' : undefined}
                            opacity={touchesSel || isMig ? 0.85 : 0.32}
                          />
                        );
                      })}

                      {currentSnap?.members.map(mem => {
                        const pos = posMap.get(mem.symbol);
                        if (!pos) return null;
                        const isSel = mem.symbol === selectedSymbol;
                        const isEntered = mem.status_change === 'ENTERED';
                        const isDelisted =
                          effectiveViewMode === 'RETROSPECTIVE' &&
                          mem.lifecycle_status !== 'ACTIVE_TRADING' &&
                          mem.lifecycle_status !== 'ACTIVE_AS_OF';
                        const isFixedRetro = effectiveViewMode === 'RETROSPECTIVE' && mem.in_fixed_20 === true;
                        const r = mem.rank <= 4 ? 21 : mem.rank <= 12 ? 17 : 14;
                        const fill = isDelisted
                          ? 'rgba(194, 44, 68, 0.14)'
                          : isEntered
                            ? 'rgba(13, 122, 80, 0.14)'
                            : mem.rank <= 4
                              ? 'rgba(4, 98, 211, 0.10)'
                              : '#ffffff';
                        const stroke = isSel
                          ? '#0462d3'
                          : isDelisted
                            ? '#c22c44'
                            : isEntered
                              ? '#0d7a50'
                              : mem.rank <= 4
                                ? '#0462d3'
                                : '#5c5c5c';
                        return (
                          <g
                            key={mem.symbol}
                            transform={`translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})`}
                            style={{
                              transition: reducedMotion ? undefined : 'transform 280ms cubic-bezier(0.22, 1, 0.36, 1)',
                            }}
                            className="cursor-pointer"
                            onClick={() => setSelectedSymbol(mem.symbol)}
                          >
                            {isFixedRetro && (
                              <circle r={r + 4} fill="none" stroke="#0462d3" strokeWidth="0.9" strokeDasharray="2 2" opacity="0.7" />
                            )}
                            <circle r={r} fill={fill} stroke={stroke} strokeWidth={isSel ? 2.4 : 1.3} />
                            <text
                              y="3"
                              textAnchor="middle"
                              fontSize="9.5"
                              fontWeight={isSel ? '700' : '600'}
                              fill="#141414"
                              fontFamily="var(--font-code)"
                            >
                              {mem.symbol.replace('USDT', '')}
                            </text>
                            <text
                              y={r + 12}
                              textAnchor="middle"
                              fontSize="8.5"
                              fill={mem.rank_delta && mem.rank_delta > 0 ? '#0d7a50' : mem.rank_delta && mem.rank_delta < 0 ? '#c22c44' : '#6b6b6b'}
                              fontFamily="var(--font-code)"
                            >
                              #{mem.rank}
                              {mem.rank_delta != null && mem.rank_delta !== 0
                                ? mem.rank_delta > 0
                                  ? ` ▲${mem.rank_delta}`
                                  : ` ▼${Math.abs(mem.rank_delta)}`
                                : ''}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  </div>

                  <div className="border border-line bg-surface p-3 space-y-3 text-xs">
                    <div className="flex items-center justify-between border-b border-line-soft pb-2">
                      <span className="font-semibold text-ink">
                        {copy.snapshotAt} {currentSnap?.date}
                      </span>
                      <span className="font-code text-ink-3">
                        {effectiveViewMode === 'AS_OF'
                          ? `Top-${currentSnap?.members.length ?? 0} AS_OF`
                          : `${copy.delistedInPool}: ${currentSnap?.delisted_member_count ?? 0}`}
                      </span>
                    </div>

                    <div className="space-y-1">
                      <div className="text-ink-3">{copy.enteredThisPeriod}</div>
                      <div className="flex flex-wrap gap-1">
                        {currentSnap && currentSnap.entered.length > 0 ? (
                          currentSnap.entered.map(s => (
                            <button
                              key={s}
                              type="button"
                              onClick={() => setSelectedSymbol(s)}
                              className="border border-up/50 bg-up-soft px-1.5 py-0.5 font-code text-[11px] text-up cursor-pointer"
                            >
                              +{s}
                            </button>
                          ))
                        ) : (
                          <span className="text-ink-4">--</span>
                        )}
                      </div>
                    </div>

                    <div className="space-y-1">
                      <div className="text-ink-3">{copy.exitedThisPeriod}</div>
                      <div className="flex flex-wrap gap-1">
                        {currentSnap && currentSnap.exited.length > 0 ? (
                          currentSnap.exited.map(s => (
                            <button
                              key={s}
                              type="button"
                              onClick={() => setSelectedSymbol(s)}
                              className="border border-down/50 bg-down-soft px-1.5 py-0.5 font-code text-[11px] text-down cursor-pointer"
                            >
                              -{s}
                            </button>
                          ))
                        ) : (
                          <span className="text-ink-4">--</span>
                        )}
                      </div>
                    </div>

                    <div className="border-t border-line-soft pt-2 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-ink">
                          {copy.selectedAssetTrack}: <span className="font-code text-tide">{selectedSymbol}</span>
                        </span>
                        <span className="font-code text-ink-3">
                          {symbolHistory.filter(x => x.inPool).length} / {symbolHistory.length}
                        </span>
                      </div>
                      <div className="flex h-6 items-end gap-[1px] border border-line-soft bg-canvas p-0.5">
                        {symbolHistory.map((pt, i) => (
                          <div
                            key={`${pt.date}-${i}`}
                            className={pt.inPool ? 'bg-tide' : 'bg-line'}
                            style={{
                              flex: 1,
                              height: pt.inPool && pt.rank ? `${Math.max(20, 100 - (pt.rank - 1) * 4)}%` : '12%',
                            }}
                            title={`${pt.date}: ${pt.inPool ? `#${pt.rank}` : 'OUT'}`}
                          />
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </Panel>
        </div>
      )}

      {section === 'bump' && (
        <Panel
          title={copy.bumpTitle}
          meta={copy.bumpMeta}
          badge={<Tag tone="sim">{copy.bumpBadge}</Tag>}
          marks
          className="min-w-0"
        >
          {bumpSeries.dates.length < 2 ? (
            <p className="sf-empty">{copy.bumpEmpty}</p>
          ) : (
            <div className="space-y-3" data-testid="pit-section-bump">
              <div className="flex flex-wrap gap-1.5">
                {bumpSeries.lines.map(l => (
                  <button
                    key={l.symbol}
                    type="button"
                    onClick={() => setSelectedSymbol(l.symbol)}
                    className={`px-2 py-0.5 text-xs font-code border cursor-pointer ${
                      l.symbol === selectedSymbol
                        ? 'border-tide bg-tide-soft text-tide font-semibold'
                        : 'border-line bg-surface text-ink-2 hover:bg-hover'
                    }`}
                  >
                    <span className="inline-block w-2 h-2 mr-1.5" style={{ backgroundColor: l.color }} />
                    {l.symbol}
                  </button>
                ))}
              </div>
              <div className="overflow-x-auto border border-line bg-surface p-2">
                <svg viewBox="0 0 820 320" className="w-full min-w-[640px] h-auto block" role="img" aria-label="Historical ranking bump chart">
                  {[1, 5, 10, 15, 20].map(rk => {
                    const y = 20 + ((rk - 1) / 19) * 260;
                    return (
                      <g key={rk}>
                        <line x1="48" y1={y} x2="796" y2={y} stroke="#efefef" />
                        <text x="40" y={y + 4} textAnchor="end" fontSize="10" fill="#6b6b6b" fontFamily="var(--font-code)">
                          #{rk}
                        </text>
                      </g>
                    );
                  })}
                  {bumpSeries.lines.map(line => {
                    const isSel = line.symbol === selectedSymbol;
                    const segments: string[] = [];
                    let curSeg: string[] = [];
                    line.points.forEach(pt => {
                      if (pt.rank === null) {
                        if (curSeg.length > 0) {
                          segments.push(`M${curSeg.join(' L')}`);
                          curSeg = [];
                        }
                        return;
                      }
                      const x = 52 + (pt.xIdx / Math.max(1, bumpSeries.dates.length - 1)) * 740;
                      const y = 20 + ((Math.min(20, pt.rank) - 1) / 19) * 260;
                      curSeg.push(`${x.toFixed(1)},${y.toFixed(1)}`);
                    });
                    if (curSeg.length > 0) segments.push(`M${curSeg.join(' L')}`);
                    return (
                      <g key={line.symbol} opacity={isSel ? 1 : 0.42}>
                        {segments.map((d, si) => (
                          <path key={si} d={d} fill="none" stroke={line.color} strokeWidth={isSel ? 2.6 : 1.3} />
                        ))}
                      </g>
                    );
                  })}
                  <text x="52" y="305" fontSize="10" fill="#6b6b6b" fontFamily="var(--font-code)">
                    {bumpSeries.dates[0]}
                  </text>
                  <text x="792" y="305" textAnchor="end" fontSize="10" fill="#6b6b6b" fontFamily="var(--font-code)">
                    {bumpSeries.dates[bumpSeries.dates.length - 1]}
                  </text>
                </svg>
              </div>
            </div>
          )}
        </Panel>
      )}

      {section === 'lifecycle' && (
        <div className="space-y-4" data-testid="pit-section-lifecycle">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel title={copy.reuseTitle} meta={copy.reuseMeta} badge={<Tag tone="sim">{lifecycle?.ticker_reuse_splits.length ?? 0}</Tag>}>
              <div className="space-y-2 text-xs">
                {(lifecycle?.ticker_reuse_splits ?? []).map(item => (
                  <div key={item.symbol} className="border border-line p-2.5 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-code font-semibold text-ink">{item.symbol}</span>
                      <Tag tone={CONFIDENCE_TONE[item.confidence] ?? 'neutral'}>{item.confidence}</Tag>
                    </div>
                    <div className="text-ink-2">
                      {item.old_asset} ({item.old_window_utc}) → <strong>{item.new_asset}</strong>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title={copy.gapsTitle} meta={copy.gapsMeta} badge={<Tag tone="warn">{lifecycle?.archive_gaps_vs_delistings.length ?? 0}</Tag>}>
              <div className="space-y-2 text-xs">
                {(lifecycle?.archive_gaps_vs_delistings ?? []).map(ev => (
                  <div key={ev.event_id} className="border border-line p-2.5 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="font-code font-semibold text-ink">{ev.event_id}</span>
                      <div className="flex gap-1">
                        <Tag tone={ev.category === 'TRUE_INTRAPERIOD_DELISTING' ? 'down' : 'warn'}>{ev.category}</Tag>
                        <Tag tone={CONFIDENCE_TONE[ev.confidence] ?? 'neutral'}>{ev.confidence}</Tag>
                      </div>
                    </div>
                    <div className="font-code text-[11px] text-ink-3">
                      {ev.window_utc} · {ev.symbols.join(', ')}
                    </div>
                    <div className="text-ink-2">{ev.note_zh}</div>
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          <Panel
            title={copy.lifeTableTitle}
            meta={`${copy.sourcePrefix}: ${lifecycle?.source_kind ?? '--'} · ${lifecycle?.total_contracts_matched ?? 0} contracts`}
            actions={
              <select
                aria-label="Filter lifecycle status"
                className="sf-input text-xs py-1"
                value={lifecycleFilter}
                onChange={e => setLifecycleFilter(e.target.value)}
              >
                <option value="">{copy.allLifecycleStates}</option>
                {Object.keys(lifecycle?.lifecycle_counts ?? {}).map(st => (
                  <option key={st} value={st}>
                    {st} ({lifecycle?.lifecycle_counts[st]})
                  </option>
                ))}
              </select>
            }
          >
            <div className="overflow-x-auto max-h-96">
              <table className="sf-table text-xs">
                <thead>
                  <tr>
                    <th>{copy.colSymbol}</th>
                    <th>{copy.colAssetClass}</th>
                    <th>{copy.colLifecycle}</th>
                    <th>{copy.colConfidence}</th>
                    <th>{copy.colFirstLast}</th>
                    <th>{copy.colMigration}</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredContracts.slice(0, 80).map(c => (
                    <tr key={c.symbol}>
                      <td className="font-code font-semibold text-ink">{c.symbol}</td>
                      <td className="font-code text-ink-2">{c.asset_class}</td>
                      <td>
                        <Tag tone={LIFECYCLE_TONE[c.lifecycle_status] ?? 'neutral'}>{c.lifecycle_status}</Tag>
                      </td>
                      <td>
                        <Tag tone={CONFIDENCE_TONE[c.evidence_confidence] ?? 'neutral'}>{c.evidence_confidence}</Tag>
                      </td>
                      <td className="font-code text-ink-3">
                        {c.first_archive_utc ?? '--'} → {c.last_archive_utc ?? '--'}
                      </td>
                      <td className="font-code text-sim">{c.migration_target ?? '--'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>
      )}

      {section === 'quality' && (
        <div className="space-y-4" data-testid="pit-section-quality">
          {quality?.governance_guards && (
            <div className="sf-notice" data-tone="warn" data-testid="pit-l2-l3-guard">
              <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
              <div className="text-[12.5px]">{quality.governance_guards.statement_zh}</div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel title={copy.markTitle} meta={quality?.mark_tier_summary.source ?? '--'}>
              {quality && (
                <div className="space-y-2.5 text-xs">
                  <div className="flex h-4 w-full overflow-hidden border border-line">
                    <div className="bg-up" style={{ width: `${quality.mark_tier_summary.observed_pct}%` }} />
                    <div className="bg-tide" style={{ width: `${quality.mark_tier_summary.causal_proxy_pct}%` }} />
                    <div className="bg-down" style={{ width: `${Math.max(1, quality.mark_tier_summary.unresolved_pct)}%` }} />
                  </div>
                  <div className="grid grid-cols-3 gap-2 font-code">
                    <div className="border border-line-soft p-2">
                      <div className="text-ink-3">OBSERVED_MARK</div>
                      <div className="text-up font-semibold">
                        {quality.mark_tier_summary.observed_settlement_mark.toLocaleString()} ({quality.mark_tier_summary.observed_pct}%)
                      </div>
                    </div>
                    <div className="border border-line-soft p-2">
                      <div className="text-ink-3">1H_CAUSAL_PROXY</div>
                      <div className="text-tide font-semibold">
                        {quality.mark_tier_summary.mark_kline_1h_causal_proxy.toLocaleString()} ({quality.mark_tier_summary.causal_proxy_pct}%)
                      </div>
                    </div>
                    <div className="border border-line-soft p-2">
                      <div className="text-ink-3">UNRESOLVED</div>
                      <div className="text-down font-semibold">
                        {quality.mark_tier_summary.unresolved.toLocaleString()} ({quality.mark_tier_summary.unresolved_pct}%)
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </Panel>

            <Panel title={copy.versionTitle} meta={copy.versionMeta}>
              <div className="space-y-2 text-xs">
                {(quality?.version_index ?? summary?.version_index ?? []).map(v => (
                  <div key={v.version_id} className="border border-line p-2 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span className="font-code font-semibold text-ink">{v.version_id}</span>
                      <Tag tone={v.status === 'SEALED_CURRENT' ? 'up' : 'warn'}>{v.status}</Tag>
                    </div>
                    <div className="text-ink-2">{v.universe_scope}</div>
                    <div className="font-code text-[11px] text-ink-3 break-all">SHA256: {v.sha256}</div>
                    {v.rule_fingerprint_sha256 && (
                      <div className="font-code text-[11px] text-ink-3 break-all">Rule FP: {v.rule_fingerprint_sha256}</div>
                    )}
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          <Panel title={copy.matrixTitle} meta={copy.matrixMeta}>
            <div className="overflow-x-auto">
              <table className="sf-table text-xs">
                <thead>
                  <tr>
                    <th>{copy.colSymbol}</th>
                    <th>{copy.colCohort}</th>
                    <th>{copy.colKlineCov}</th>
                    <th>{copy.colFundingCov}</th>
                    <th>{copy.colMarkTier}</th>
                    <th>{copy.colL3Rules}</th>
                    <th className="text-right">{copy.colGaps}</th>
                  </tr>
                </thead>
                <tbody>
                  {(quality?.symbol_matrix ?? []).map(cell => (
                    <tr
                      key={cell.symbol}
                      className={`cursor-pointer ${selectedQualityCell?.symbol === cell.symbol ? 'bg-tide-soft/50' : 'hover:bg-hover'}`}
                      onClick={() => setSelectedQualityCell(cell)}
                    >
                      <td className="font-code font-semibold text-ink">{cell.symbol}</td>
                      <td>
                        <Tag tone={cell.in_fixed_20 ? 'tide' : 'sim'}>
                          {cell.in_fixed_20 ? 'fixed_20' : 'PIT_DELIST/REUSE'}
                        </Tag>
                      </td>
                      <td>
                        <Tag tone={cell.kline_coverage_status === 'COVERED' ? 'up' : 'warn'}>
                          {cell.kline_coverage_status}
                          {cell.daily_bars_count != null ? ` (${cell.daily_bars_count}d)` : ''}
                        </Tag>
                      </td>
                      <td>
                        <Tag tone={cell.funding_coverage_status === 'COVERED' ? 'up' : 'warn'}>
                          {cell.funding_coverage_status}
                          {cell.funding_events_count != null ? ` (${cell.funding_events_count})` : ''}
                        </Tag>
                      </td>
                      <td className="font-code text-ink-2">{cell.mark_price_tier}</td>
                      <td>
                        <Tag tone="down">{cell.l3_exchange_rules_status}</Tag>
                      </td>
                      <td className="font-code text-right">
                        <span className={cell.archive_gap_count > 0 ? 'text-warn font-semibold' : 'text-ink-3'}>
                          {cell.archive_gap_count}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {selectedQualityCell && (
              <div className="mt-3 border border-tide-border bg-tide-soft/30 p-3 text-xs space-y-1.5" data-testid="pit-quality-drilldown">
                <div className="flex items-center justify-between">
                  <strong className="font-code text-ink">
                    {copy.drilldownPrefix} {selectedQualityCell.symbol}
                  </strong>
                  <span className="font-code text-ink-3">
                    {selectedQualityCell.first_day_utc ?? '--'} → {selectedQualityCell.last_day_utc ?? '--'}
                  </span>
                </div>
                {selectedQualityCell.drilldown_records.length === 0 ? (
                  <p className="text-ink-2 m-0">{copy.drilldownEmpty}</p>
                ) : (
                  selectedQualityCell.drilldown_records.map(rec => (
                    <div key={rec.event_id} className="border-t border-line-soft pt-1.5">
                      <div className="font-code text-ink">
                        {rec.event_id} · {rec.category} · {rec.treatment}
                      </div>
                      <div className="text-ink-2">{rec.note_zh}</div>
                    </div>
                  ))
                )}
              </div>
            )}
          </Panel>
        </div>
      )}

      {section === 'readiness' && (
        <div className="space-y-4" data-testid="pit-section-readiness">
          <Panel
            title={copy.readinessTitle}
            meta={summary?.readiness.governance_notice_zh ?? ''}
            badge={<Tag tone="sim">{copy.readinessBadge}</Tag>}
            marks
          >
            <div className="space-y-2.5">
              {(summary?.readiness.layers ?? []).map(layer => {
                const tone =
                  layer.status === 'READY' || layer.status === 'READY_ON_HOST' || layer.status === 'PRODUCED'
                    ? 'up'
                    : layer.status.includes('FROZEN') || layer.status.includes('BLOCKED')
                      ? 'down'
                      : 'warn';
                return (
                  <div key={layer.id} className="border border-line p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="space-y-0.5">
                      <div className="font-semibold text-ink">{isEn ? layer.label_en : layer.label_zh}</div>
                      <div className="font-code text-[11px] text-ink-3">
                        {Object.entries(layer.details)
                          .map(([k, v]) => `${k}=${String(v)}`)
                          .join(' · ')}
                      </div>
                    </div>
                    <Tag tone={tone}>{layer.status}</Tag>
                  </div>
                );
              })}
            </div>
          </Panel>

          {(summary?.readiness.wiring_gaps.length ?? 0) > 0 && (
            <Panel
              title={copy.gapsPanelTitle}
              meta={copy.gapsPanelMeta}
              badge={
                <Tag tone="warn">
                  <GitBranch className="h-3 w-3 inline mr-1" />
                  {summary?.readiness.wiring_gaps.length} Gaps
                </Tag>
              }
            >
              <div className="space-y-2.5 text-xs">
                {summary?.readiness.wiring_gaps.map((g, i) => (
                  <div key={i} className="border border-warn-border bg-warn-soft/30 p-3 space-y-1">
                    <div className="font-code font-semibold text-ink">{g.location}</div>
                    <div className="text-ink-2">{g.gap}</div>
                    <div className="font-code text-[11px] text-warn">Gate: {g.required_gate}</div>
                  </div>
                ))}
              </div>
            </Panel>
          )}
        </div>
      )}
    </div>
  );
};
