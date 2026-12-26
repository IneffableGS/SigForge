import React, { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  GitBranch,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  ShieldAlert,
} from 'lucide-react';

import {
  fetchResearchEvidenceObservatory,
  type ArchivedLineageNode,
  type ResearchEvidenceObservatoryResponse,
} from '../../api/pitObservatory';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import { computeTrialBudget } from './cs-mapt/csMaptDomainMeta';
import { usePageVisible } from '../visualizations/vizUtils';

type EvidenceTab = 'lineage' | 'hypotheses' | 'replay' | 'credibility';

const HYP_STATUS_TONE: Record<string, 'up' | 'down' | 'warn' | 'sim' | 'tide' | 'neutral'> = {
  UNVERIFIED: 'neutral',
  ENGINEERING_READY: 'tide',
  POSITIVE_INDICATION: 'up',
  STATISTICALLY_INSUFFICIENT: 'warn',
  FALSIFIED: 'down',
  PAUSED: 'warn',
  FROZEN: 'down',
  EXTERNAL_EVIDENCE_BLOCKED: 'down',
};

const VERDICT_COLOR: Record<string, string> = {
  POSITIVE_SIGNAL_CANDIDATE: '#0d7a50',
  POSITIVE_INDICATION_INSUFFICIENT: '#0462d3',
  STATISTICALLY_INSUFFICIENT: '#9a5c0a',
  FALSIFIED_SPECIFIC_HYPOTHESIS: '#c22c44',
  FALSIFIED_OR_PAUSED: '#c22c44',
  FROZEN_AT_15_TRIALS: '#4e41bb',
};

export const ResearchEvidenceObservatoryPanel: React.FC<{
  initialData?: ResearchEvidenceObservatoryResponse | null;
}> = ({ initialData = null }) => {
  const { locale } = useI18n();
  const isEn = locale === 'en';
  const allCopy = getObservatoryCopy(locale);
  const copy = allCopy.evidence;
  const vCopy = allCopy.visuals;
  const pageVisible = usePageVisible();

  const [tab, setTab] = useState<EvidenceTab>('lineage');
  const [data, setData] = useState<ResearchEvidenceObservatoryResponse | null>(initialData);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string>('MC-20261225-11');
  const [growthStep, setGrowthStep] = useState<number>(99);
  const [growthPlaying, setGrowthPlaying] = useState<boolean>(false);

  const [selectedReplayId, setSelectedReplayId] = useState<string>('');
  const [replayIdx, setReplayIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [loopReplay, setLoopReplay] = useState<boolean>(false);
  const [speedMs, setSpeedMs] = useState<number>(450);

  const load = async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const resp = await fetchResearchEvidenceObservatory(signal);
      if (signal?.aborted) return;
      setData(resp);
      if (resp.replayable_runs.length > 0) {
        setSelectedReplayId(prev => prev || resp.replayable_runs[0].id);
        setReplayIdx(resp.replayable_runs[0].equity_curve.length - 1);
      }
    } catch (err) {
      if (signal?.aborted) return;
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    if (initialData) {
      if (initialData.replayable_runs.length > 0) {
        setSelectedReplayId(initialData.replayable_runs[0].id);
        setReplayIdx(initialData.replayable_runs[0].equity_curve.length - 1);
      }
      return;
    }
    const ctrl = new AbortController();
    void load(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  const lineageNodes = data?.archived_campaign_lineage ?? [];
  const effectiveGrowthStep = Math.max(1, Math.min(growthStep, Math.max(1, lineageNodes.length)));
  const visibleLineageNodes = useMemo(
    () => lineageNodes.slice(0, effectiveGrowthStep),
    [lineageNodes, effectiveGrowthStep],
  );
  const visibleNodeSet = useMemo(() => new Set(visibleLineageNodes.map(n => n.record_id)), [visibleLineageNodes]);
  const selectedNode: ArchivedLineageNode | null =
    visibleLineageNodes.find(n => n.record_id === selectedNodeId) ??
    visibleLineageNodes[visibleLineageNodes.length - 1] ??
    null;

  useEffect(() => {
    if (!growthPlaying || !pageVisible || lineageNodes.length < 2) return;
    const id = window.setInterval(() => {
      setGrowthStep(prev => {
        if (prev >= lineageNodes.length) {
          setGrowthPlaying(false);
          return lineageNodes.length;
        }
        const next = prev + 1;
        const nextNode = lineageNodes[next - 1];
        if (nextNode) setSelectedNodeId(nextNode.record_id);
        return next;
      });
    }, 850);
    return () => window.clearInterval(id);
  }, [growthPlaying, pageVisible, lineageNodes]);

  const activeReplay = useMemo(
    () => (data?.replayable_runs ?? []).find(r => r.id === selectedReplayId) ?? data?.replayable_runs[0] ?? null,
    [data, selectedReplayId],
  );
  const replayPoints = activeReplay?.equity_curve ?? [];
  const safeReplayIdx = Math.max(0, Math.min(replayIdx, Math.max(0, replayPoints.length - 1)));
  const currentPoint = replayPoints[safeReplayIdx] ?? null;

  useEffect(() => {
    if (!playing || !pageVisible || replayPoints.length < 2) return;
    const id = window.setInterval(() => {
      setReplayIdx(prev => {
        if (prev >= replayPoints.length - 1) {
          if (loopReplay) return 0;
          setPlaying(false);
          return replayPoints.length - 1;
        }
        return prev + 1;
      });
    }, speedMs);
    return () => window.clearInterval(id);
  }, [playing, pageVisible, replayPoints.length, loopReplay, speedMs]);

  const budget = computeTrialBudget(data?.authorization ?? null);

  const dagLayout = useMemo(() => {
    const pos = new Map<string, { x: number; y: number }>();
    const cols: string[][] = [
      ['L1-20261221-01', 'EV-20261221-01', 'MI-20261225-02'],
      ['MC-20261225-02'],
      ['MC-20261225-03'],
      ['MC-20261225-05'],
      ['MC-20261225-09'],
      ['MC-20261225-10', 'MC-20261225-11', 'MC-20261225-12'],
    ];
    cols.forEach((colIds, ci) => {
      const x = 84 + ci * 162;
      colIds.forEach((id, ri) => {
        const y = colIds.length === 1 ? 170 : 62 + ri * 108;
        pos.set(id, { x, y });
      });
    });
    return pos;
  }, []);

  const shortTier = (tier: string) =>
    tier === 'L1_RISK_CALIBRATION' ? 'EVT-1h' : tier;

  const shortVerdict = (v: string) => {
    if (v === 'POSITIVE_SIGNAL_CANDIDATE') return '1H CANDIDATE';
    if (v === 'POSITIVE_INDICATION_INSUFFICIENT') return 'POSITIVE · DSR<0.95';
    if (v === 'STATISTICALLY_INSUFFICIENT') return 'INSUFFICIENT';
    if (v === 'FALSIFIED_SPECIFIC_HYPOTHESIS') return 'FALSIFIED';
    if (v === 'FALSIFIED_OR_PAUSED') return 'PAUSED / STOP';
    if (v === 'FROZEN_AT_15_TRIALS') return 'FROZEN 15/30';
    return v.slice(0, 16);
  };

  const replaySvg = useMemo(() => {
    if (replayPoints.length < 2) return null;
    const W = 740;
    const H = 200;
    const DDH = 74;
    const padL = 56;
    const padR = 16;
    const padT = 14;
    const padB = 22;
    const eqVals = replayPoints.map(p => p.equity);
    const minEq = Math.min(...eqVals);
    const maxEq = Math.max(...eqVals);
    const span = Math.max(1e-6, maxEq - minEq);
    const maxDd = Math.max(0.01, ...replayPoints.map(p => Math.abs(p.drawdown ?? 0)));

    const xOf = (i: number) => padL + (i / Math.max(1, replayPoints.length - 1)) * (W - padL - padR);
    const yEq = (v: number) => padT + ((maxEq - v) / span) * (H - padT - padB);
    const yDd = (d: number) => 8 + (Math.abs(d) / maxDd) * (DDH - 18);

    const visibleSlice = replayPoints.slice(0, safeReplayIdx + 1);
    const fullEqPath = `M${replayPoints.map((p, i) => `${xOf(i).toFixed(1)},${yEq(p.equity).toFixed(1)}`).join(' L')}`;
    const activeEqPath = `M${visibleSlice.map((p, i) => `${xOf(i).toFixed(1)},${yEq(p.equity).toFixed(1)}`).join(' L')}`;
    const activeDdArea =
      visibleSlice.length > 1
        ? `M${xOf(0).toFixed(1)},8 L${visibleSlice
            .map((p, i) => `${xOf(i).toFixed(1)},${yDd(p.drawdown ?? 0).toFixed(1)}`)
            .join(' L')} L${xOf(visibleSlice.length - 1).toFixed(1)},8 Z`
        : '';

    return {
      W,
      H,
      DDH,
      padL,
      xOf,
      yEq,
      yDd,
      minEq,
      maxEq,
      maxDd,
      fullEqPath,
      activeEqPath,
      activeDdArea,
    };
  }, [replayPoints, safeReplayIdx]);

  const mc11Metrics = (lineageNodes.find(n => n.record_id === 'MC-20261225-11')?.metrics_detail ?? null) as Record<
    string,
    any
  > | null;

  return (
    <Panel
      title={copy.title}
      meta={copy.meta}
      badge={
        <div className="flex flex-wrap items-center gap-1.5">
          {budget.budgetFrozen && <Tag tone="down">BUDGET_FROZEN</Tag>}
          <Tag tone="sim">{copy.readOnlyBadge}</Tag>
        </div>
      }
      actions={
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['lineage', copy.tabLineage],
              ['hypotheses', copy.tabHypotheses],
              ['replay', copy.tabReplay],
              ['credibility', copy.tabCredibility],
            ] as [EvidenceTab, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              data-testid={`evidence-obs-tab-${id}`}
              onClick={() => setTab(id)}
              className={`px-2.5 py-1 text-xs border cursor-pointer ${
                tab === id
                  ? 'bg-tide-soft text-tide border-tide-border font-medium'
                  : 'border-line bg-surface text-ink-2 hover:bg-hover'
              }`}
            >
              {label}
            </button>
          ))}
          <button
            type="button"
            className="sf-btn sf-btn-ghost sf-btn-sm"
            onClick={() => void load()}
            disabled={loading}
            aria-label="Refresh research evidence observatory"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </div>
      }
      actionsBelow
      marks
      className="min-w-0"
    >
      {error && (
        <div className="sf-notice mb-3" data-tone="down" role="alert">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="text-xs">{error}</span>
        </div>
      )}

      {tab === 'lineage' && (
        <div className="space-y-3.5" data-testid="evidence-lineage-section">
          {/* Chronological Growth Playback Toolbar (Phase 3.4) */}
          <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-canvas px-3 py-2 text-xs">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                data-testid="evidence-growth-play"
                className="sf-btn sf-btn-action sf-btn-sm"
                onClick={() => {
                  if (effectiveGrowthStep >= lineageNodes.length) {
                    setGrowthStep(1);
                    if (lineageNodes[0]) setSelectedNodeId(lineageNodes[0].record_id);
                  }
                  setGrowthPlaying(p => !p);
                }}
              >
                {growthPlaying ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                <span>{growthPlaying ? vCopy.growthPause : vCopy.growthPlay}</span>
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() => {
                  setGrowthPlaying(false);
                  setGrowthStep(Math.max(1, lineageNodes.length));
                }}
              >
                {vCopy.growthAllBtn}
              </button>
            </div>
            <div className="flex flex-1 min-w-[200px] items-center gap-2">
              <span className="font-code text-ink-3">{vCopy.growthStepLabel}</span>
              <input
                type="range"
                aria-label="Experiment growth stage"
                className="flex-1 accent-tide"
                min={1}
                max={Math.max(1, lineageNodes.length)}
                value={effectiveGrowthStep}
                onChange={e => {
                  setGrowthPlaying(false);
                  const step = Number(e.target.value);
                  setGrowthStep(step);
                  const target = lineageNodes[step - 1];
                  if (target) setSelectedNodeId(target.record_id);
                }}
              />
              <span className="font-code text-ink font-semibold">
                {effectiveGrowthStep} / {lineageNodes.length}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
            <div className="border border-line bg-canvas p-2 overflow-x-auto">
              <svg viewBox="0 0 980 340" className="w-full min-w-[740px] h-auto block" role="img" aria-label="Experiment lineage DAG">
                {visibleLineageNodes.map(n => {
                  if (!visibleNodeSet.has(n.parent_id)) return null;
                  const pFrom = dagLayout.get(n.parent_id);
                  const pTo = dagLayout.get(n.record_id);
                  if (!pFrom || !pTo) return null;
                  const isLatest = n.record_id === visibleLineageNodes[visibleLineageNodes.length - 1]?.record_id;
                  return (
                    <path
                      key={`${n.parent_id}->${n.record_id}`}
                      d={`M${pFrom.x + 74},${pFrom.y} C${(pFrom.x + pTo.x) / 2},${pFrom.y} ${(pFrom.x + pTo.x) / 2},${pTo.y} ${pTo.x - 74},${pTo.y}`}
                      fill="none"
                      stroke={isLatest ? '#0462d3' : '#8a8a8a'}
                      strokeWidth={isLatest ? '2.0' : '1.4'}
                    />
                  );
                })}

                {visibleLineageNodes.map((n, idx) => {
                  const pt = dagLayout.get(n.record_id);
                  if (!pt) return null;
                  const isSel = selectedNode?.record_id === n.record_id;
                  const stroke = VERDICT_COLOR[n.verdict] ?? '#5c5c5c';
                  return (
                    <g
                      key={n.record_id}
                      transform={`translate(${pt.x - 74}, ${pt.y - 31})`}
                      className="cursor-pointer"
                      onClick={() => setSelectedNodeId(n.record_id)}
                    >
                      <rect
                        width="148"
                        height="62"
                        fill={isSel ? 'rgba(4, 98, 211, 0.08)' : '#ffffff'}
                        stroke={isSel ? '#0462d3' : stroke}
                        strokeWidth={isSel ? 2.2 : 1.2}
                      />
                      <rect width="148" height="3.5" fill={stroke} />
                      <text x="9" y="19" fontSize="10" fontWeight="700" fill="#141414" fontFamily="var(--font-code)">
                        {n.record_id}
                      </text>
                      <text x="139" y="19" textAnchor="end" fontSize="8.5" fill="#6b7280" fontFamily="var(--font-code)">
                        #{idx + 1}
                      </text>
                      <text x="9" y="36" fontSize="9" fill="#5c5c5c" fontFamily="var(--font-code)">
                        {n.strategy_id} · {shortTier(n.tier)}
                      </text>
                      <text x="9" y="52" fontSize="8.5" fontWeight="600" fill={stroke} fontFamily="var(--font-code)">
                        {shortVerdict(n.verdict)}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            <div className="border border-line bg-surface p-3 space-y-2.5 text-xs">
              {selectedNode ? (
                <>
                  <div className="flex items-center justify-between gap-2 border-b border-line-soft pb-2">
                    <span className="font-code font-semibold text-ink">{selectedNode.record_id}</span>
                    <Tag tone="sim">{selectedNode.data_origin}</Tag>
                  </div>
                  <div className="text-ink leading-relaxed">{selectedNode.headline}</div>
                  <dl className="space-y-1 text-[11.5px]">
                    <div className="flex justify-between gap-2">
                      <dt className="text-ink-3">{copy.parentLineage}</dt>
                      <dd className="font-code text-ink m-0">{selectedNode.parent_id}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-ink-3">{copy.universeVersion}</dt>
                      <dd className="font-code text-ink m-0 text-right">{selectedNode.universe}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-ink-3">{copy.window}</dt>
                      <dd className="font-code text-ink m-0">{selectedNode.window}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-ink-3">{copy.specSha}</dt>
                      <dd className="font-code text-ink-2 m-0 truncate max-w-[180px]" title={selectedNode.spec_sha256}>
                        {selectedNode.spec_sha256}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-ink-3">{copy.evidenceRef}</dt>
                      <dd className="font-code text-ink-3 m-0 truncate max-w-[180px]" title={selectedNode.evidence_ref}>
                        {selectedNode.evidence_ref}
                      </dd>
                    </div>
                  </dl>
                  <div className="pt-2 border-t border-line-soft">
                    <a
                      href={`#/models/backtests/${encodeURIComponent(selectedNode.strategy_id)}`}
                      className="sf-btn sf-btn-secondary sf-btn-sm w-full justify-center"
                    >
                      <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {copy.inspectPrefix}
                        {selectedNode.strategy_id}
                        {copy.inspectSuffix}
                      </span>
                    </a>
                  </div>
                </>
              ) : (
                <p className="sf-empty">--</p>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === 'hypotheses' && (
        <div className="space-y-3" data-testid="evidence-hypothesis-section">
          <div className="sf-notice" data-tone="warn">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-xs">{copy.hypGuard}</div>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {(data?.hypothesis_evidence_map ?? []).map(h => (
              <div key={h.id} className="border border-line bg-surface p-3 space-y-2 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-ink">{isEn ? h.title_en : h.title_zh}</span>
                  <Tag tone={HYP_STATUS_TONE[h.status] ?? 'neutral'}>{h.status}</Tag>
                </div>
                <div className="text-ink-2 leading-relaxed">{h.evidence}</div>
                <div className="flex flex-wrap items-center justify-between gap-1 pt-1 border-t border-line-soft font-code text-[11px] text-ink-3">
                  <span>{h.id}</span>
                  <span>{h.linked_runs.length > 0 ? h.linked_runs.join(', ') : copy.zeroRuns}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'replay' && (
        <div className="space-y-3.5" data-testid="evidence-replay-section">
          <div className="flex flex-wrap items-center justify-between gap-2 border border-sim-border bg-sim-soft/50 px-3 py-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Tag tone="sim" data-testid="historical-replay-badge">
                HISTORICAL REPLAY{loopReplay ? ' · LOOP' : ''}
              </Tag>
              <span className="text-ink-2">{copy.replayDesc}</span>
            </div>
            <select
              aria-label="Select replayable historical run"
              className="sf-input text-xs py-0.5 min-w-[260px]"
              value={activeReplay?.id ?? ''}
              onChange={e => {
                setPlaying(false);
                setSelectedReplayId(e.target.value);
                const hit = (data?.replayable_runs ?? []).find(r => r.id === e.target.value);
                setReplayIdx(hit ? Math.max(0, hit.equity_curve.length - 1) : 0);
              }}
            >
              {(data?.replayable_runs ?? []).map(r => (
                <option key={r.id} value={r.id}>
                  {r.label} ({r.points_count} pts)
                </option>
              ))}
            </select>
          </div>

          {!activeReplay || replayPoints.length < 2 ? (
            <p className="sf-empty">{copy.replayEmpty}</p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-canvas px-3 py-2 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary sf-btn-sm"
                    disabled={safeReplayIdx <= 0}
                    onClick={() => {
                      setPlaying(false);
                      setReplayIdx(i => Math.max(0, i - 1));
                    }}
                  >
                    <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    data-testid="evidence-replay-play-btn"
                    className="sf-btn sf-btn-action sf-btn-sm"
                    onClick={() => {
                      if (safeReplayIdx >= replayPoints.length - 1) setReplayIdx(0);
                      setPlaying(p => !p);
                    }}
                  >
                    {playing ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                    <span>{playing ? copy.pause : copy.replay}</span>
                  </button>
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary sf-btn-sm"
                    disabled={safeReplayIdx >= replayPoints.length - 1}
                    onClick={() => {
                      setPlaying(false);
                      setReplayIdx(i => Math.min(replayPoints.length - 1, i + 1));
                    }}
                  >
                    <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                  <select
                    aria-label="Replay speed"
                    className="sf-input text-xs py-0.5 font-code"
                    value={speedMs}
                    onChange={e => setSpeedMs(Number(e.target.value))}
                  >
                    <option value={900}>0.5×</option>
                    <option value={450}>1.0×</option>
                    <option value={180}>2.5×</option>
                  </select>
                  <button
                    type="button"
                    className={`sf-btn sf-btn-sm ${loopReplay ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                    aria-pressed={loopReplay}
                    onClick={() => setLoopReplay(v => !v)}
                    title={copy.loopTitle}
                  >
                    <Repeat className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{loopReplay ? copy.loopOn : copy.loopOff}</span>
                  </button>
                </div>

                <div className="flex flex-1 min-w-[180px] items-center gap-2">
                  <input
                    type="range"
                    aria-label="Replay timeline scrubber"
                    className="flex-1 accent-sim"
                    min={0}
                    max={replayPoints.length - 1}
                    value={safeReplayIdx}
                    onChange={e => {
                      setPlaying(false);
                      setReplayIdx(Number(e.target.value));
                    }}
                  />
                  <span className="font-code text-ink">
                    {currentPoint?.date ??
                      (currentPoint?.timestamp_ms
                        ? new Date(currentPoint.timestamp_ms).toISOString().slice(0, 10)
                        : `#${safeReplayIdx + 1}`)}{' '}
                    ({safeReplayIdx + 1}/{replayPoints.length})
                  </span>
                </div>
              </div>

              <Readout label="Historical Replay Cursor">
                <ReadoutItem
                  lead
                  label={copy.cursorEquity}
                  value={currentPoint ? `$${currentPoint.equity.toLocaleString(undefined, { maximumFractionDigits: 2 })}` : '--'}
                />
                <ReadoutItem
                  label={copy.underwaterDd}
                  value={currentPoint?.drawdown != null ? `-${(Math.abs(currentPoint.drawdown) * 100).toFixed(2)}%` : '--'}
                  tone={(currentPoint?.drawdown ?? 0) > 0.05 ? 'down' : undefined}
                />
                <ReadoutItem
                  label={copy.periodReturn}
                  value={
                    currentPoint?.period_return != null
                      ? `${currentPoint.period_return >= 0 ? '+' : ''}${(currentPoint.period_return * 100).toFixed(2)}%`
                      : '--'
                  }
                  tone={
                    currentPoint?.period_return != null
                      ? currentPoint.period_return >= 0
                        ? 'up'
                        : 'down'
                      : undefined
                  }
                />
                <ReadoutItem
                  label={copy.grossExposure}
                  value={currentPoint?.gross_exposure != null ? `${currentPoint.gross_exposure.toFixed(2)}×` : copy.notSaved}
                />
                <ReadoutItem
                  label={copy.fundingCost}
                  value={
                    currentPoint?.funding_return != null || currentPoint?.cost_return != null
                      ? `${currentPoint?.funding_return != null ? `${(currentPoint.funding_return * 100).toFixed(2)}%` : '--'} / ${
                          currentPoint?.cost_return != null ? `${(currentPoint.cost_return * 100).toFixed(2)}%` : '--'
                        }`
                      : copy.notSaved
                  }
                />
              </Readout>

              {replaySvg && (
                <div className="border border-line bg-surface p-2 overflow-x-auto space-y-1">
                  <svg viewBox={`0 0 ${replaySvg.W} ${replaySvg.H}`} className="w-full min-w-[600px] h-auto block" role="img" aria-label="Historical replay equity curve">
                    <path d={replaySvg.fullEqPath} fill="none" stroke="#e5e7eb" strokeWidth="1.2" />
                    <path d={replaySvg.activeEqPath} fill="none" stroke="#0462d3" strokeWidth="2" />
                    <line
                      x1={replaySvg.xOf(safeReplayIdx)}
                      y1="8"
                      x2={replaySvg.xOf(safeReplayIdx)}
                      y2={replaySvg.H - 18}
                      stroke="#4e41bb"
                      strokeDasharray="3 3"
                    />
                    <text x="50" y="18" textAnchor="end" fontSize="9.5" fill="#6b6b6b" fontFamily="var(--font-code)">
                      ${Math.round(replaySvg.maxEq).toLocaleString()}
                    </text>
                    <text x="50" y={replaySvg.H - 22} textAnchor="end" fontSize="9.5" fill="#6b6b6b" fontFamily="var(--font-code)">
                      ${Math.round(replaySvg.minEq).toLocaleString()}
                    </text>
                  </svg>
                  <svg viewBox={`0 0 ${replaySvg.W} ${replaySvg.DDH}`} className="w-full min-w-[600px] h-auto block" role="img" aria-label="Historical replay drawdown curve">
                    <line x1={replaySvg.padL} y1="8" x2={replaySvg.W - 16} y2="8" stroke="#e5e7eb" />
                    {replaySvg.activeDdArea && <path d={replaySvg.activeDdArea} fill="rgba(194, 44, 68, 0.2)" stroke="#c22c44" strokeWidth="1.2" />}
                    <text x="50" y={replaySvg.DDH - 8} textAnchor="end" fontSize="9" fill="#c22c44" fontFamily="var(--font-code)">
                      -{(replaySvg.maxDd * 100).toFixed(1)}%
                    </text>
                  </svg>
                </div>
              )}

              <div className="text-[11.5px] text-ink-3 space-y-0.5">
                {activeReplay.protocol_disclosures.map((d, i) => (
                  <div key={i}>• {d}</div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'credibility' && (
        <div className="space-y-4" data-testid="evidence-credibility-section">
          {mc11Metrics && (
            <div className="border border-line p-3 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-ink">{copy.credTitle}</strong>
                <Tag tone="down">DSR &lt; 0.95 → BUDGET_FROZEN</Tag>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 font-code">
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">Cumulative Trials</div>
                  <div className="text-ink font-semibold">{mc11Metrics.cumulative_trials} / 30</div>
                </div>
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">DSR (Strict Emp Var)</div>
                  <div className="text-down font-semibold">{mc11Metrics.dsr_strict_emp_var}</div>
                </div>
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">DSR (Null Var)</div>
                  <div className="text-warn font-semibold">{mc11Metrics.dsr_null_var}</div>
                </div>
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">DSR (N_eff=6)</div>
                  <div className="text-warn font-semibold">{mc11Metrics.dsr_neff_6}</div>
                </div>
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">95% Marginal HAC CI</div>
                  <div className="text-ink font-semibold">
                    [{mc11Metrics.hac_ci_95[0]}, {mc11Metrics.hac_ci_95[1]}]
                  </div>
                </div>
                <div className="border border-line-soft p-2">
                  <div className="text-ink-3">Positive Years</div>
                  <div className="text-ink font-semibold">{mc11Metrics.yearly_positive_count}</div>
                </div>
              </div>
            </div>
          )}

          <div className="space-y-1.5 text-xs text-ink-2">
            {(data?.contract_isolation_rules_zh ?? []).map((rule, i) => (
              <div key={i} className="border-l-2 border-warn pl-2.5">
                {rule}
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
};
