import React, { useEffect, useMemo, useState } from 'react';
import { Pause, Play, RefreshCw, ShieldAlert } from 'lucide-react';

import {
  fetchPortfolioRiskObservatory,
  fetchResearchEvidenceObservatory,
  type PortfolioRiskObservatoryResponse,
  type ReplayableRunEntry,
} from '../../api/pitObservatory';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import { Panel, ScreenHead } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import { usePageVisible } from '../visualizations/vizUtils';

export const PortfolioRiskObservatoryView: React.FC<{
  initialData?: PortfolioRiskObservatoryResponse | null;
}> = ({ initialData = null }) => {
  const { locale } = useI18n();
  const allCopy = getObservatoryCopy(locale);
  const copy = allCopy.risk;
  const vCopy = allCopy.visuals;
  const pageVisible = usePageVisible();

  const [data, setData] = useState<PortfolioRiskObservatoryResponse | null>(initialData);
  const [replayRuns, setReplayRuns] = useState<ReplayableRunEntry[]>([]);
  const [cursorIdx, setCursorIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedPairIdx, setSelectedPairIdx] = useState<number>(1);

  const load = async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [resp, evResp] = await Promise.all([
        fetchPortfolioRiskObservatory(signal),
        fetchResearchEvidenceObservatory(signal).catch(() => null),
      ]);
      if (!signal?.aborted) {
        setData(resp);
        const runs = evResp?.replayable_runs ?? [];
        setReplayRuns(runs);
        if (runs[0]?.equity_curve.length) {
          setCursorIdx(runs[0].equity_curve.length - 1);
        }
      }
    } catch (err) {
      if (!signal?.aborted) setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    if (initialData) return;
    const ctrl = new AbortController();
    void load(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  const activeRun = replayRuns[0] ?? null;
  const evoPts = activeRun?.equity_curve ?? [];
  const safeCursor = Math.max(0, Math.min(cursorIdx, Math.max(0, evoPts.length - 1)));
  const activePt = evoPts[safeCursor] ?? null;

  useEffect(() => {
    if (!playing || !pageVisible || evoPts.length < 2) return;
    const id = window.setInterval(() => {
      setCursorIdx(prev => {
        if (prev >= evoPts.length - 1) {
          setPlaying(false);
          return evoPts.length - 1;
        }
        return prev + 1;
      });
    }, 360);
    return () => window.clearInterval(id);
  }, [playing, pageVisible, evoPts.length]);

  const evoSvg = useMemo(() => {
    if (evoPts.length < 2) return null;
    const W = 820;
    const H = 165;
    const DDH = 60;
    const padL = 56;
    const padR = 16;
    const eqs = evoPts.map(p => p.equity);
    const minEq = Math.min(...eqs);
    const maxEq = Math.max(...eqs);
    const span = Math.max(1e-6, maxEq - minEq);
    const maxDd = Math.max(0.01, ...evoPts.map(p => Math.abs(p.drawdown ?? 0)));
    const xOf = (i: number) => padL + (i / Math.max(1, evoPts.length - 1)) * (W - padL - padR);
    const yEq = (v: number) => 12 + ((maxEq - v) / span) * (H - 28);
    const yDd = (d: number) => 6 + (Math.abs(d) / maxDd) * (DDH - 14);
    const slice = evoPts.slice(0, safeCursor + 1);
    const fullPath = `M${evoPts.map((p, i) => `${xOf(i).toFixed(1)},${yEq(p.equity).toFixed(1)}`).join(' L')}`;
    const activePath = `M${slice.map((p, i) => `${xOf(i).toFixed(1)},${yEq(p.equity).toFixed(1)}`).join(' L')}`;
    const ddArea =
      slice.length > 1
        ? `M${xOf(0).toFixed(1)},6 L${slice
            .map((p, i) => `${xOf(i).toFixed(1)},${yDd(p.drawdown ?? 0).toFixed(1)}`)
            .join(' L')} L${xOf(slice.length - 1).toFixed(1)},6 Z`
        : '';
    return { W, H, DDH, padL, xOf, yEq, yDd, minEq, maxEq, maxDd, fullPath, activePath, ddArea };
  }, [evoPts, safeCursor]);

  const pairs = data?.strategy_correlation_pairs ?? [];
  const fsm = data?.risk_fsm_summary ?? null;
  const evt = data?.evt_calibration ?? null;

  const centerNode = { id: 'MC-11 (F3)', x: 260, y: 155 };
  const peerCoords = pairs.map((p, i) => {
    const angle = (i / Math.max(1, pairs.length)) * Math.PI * 2 - Math.PI / 2;
    return {
      ...p,
      idx: i,
      x: centerNode.x + Math.cos(angle) * 175,
      y: centerNode.y + Math.sin(angle) * 112,
    };
  });

  return (
    <div className="space-y-5" data-testid="portfolio-risk-observatory-view">
      <ScreenHead
        title={copy.title}
        lede={copy.lede}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tag tone="sim">{copy.zeroTrialBadge}</Tag>
            <Tag tone="warn">{copy.s124Badge}</Tag>
            <button
              type="button"
              className="sf-btn sf-btn-ghost sf-btn-sm"
              onClick={() => void load()}
              disabled={loading}
              aria-label="Refresh portfolio risk view"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            </button>
          </div>
        }
      >
        {data?.governance_isolation_zh && (
          <div className="sf-notice" data-tone="warn" data-testid="risk-governance-isolation">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="text-[12.5px]">{data.governance_isolation_zh}</span>
          </div>
        )}
        {error && (
          <div className="sf-notice" data-tone="down" role="alert">
            <span className="text-xs">{error}</span>
          </div>
        )}

        <Readout label="Portfolio Risk Summary">
          <ReadoutItem lead label={copy.tailCoLossLabel} value="2.06%" tone="down" note={copy.tailCoLossNote} />
          <ReadoutItem label={copy.f3S1CorrLabel} value="-0.091" tone="up" note={copy.f3S1CorrNote} />
          <ReadoutItem
            label={copy.softDeriskLabel}
            value={fsm ? `${fsm.states[1]?.share_pct ?? '--'}%` : '--'}
            tone="warn"
            note={copy.softDeriskNote}
          />
          <ReadoutItem label={copy.evtCalibLabel} value={evt ? '20 / 20' : '--'} tone="tide" note={copy.evtCalibNote} />
        </Readout>
      </ScreenHead>

      {/* Phase 3.5 Synchronized Equity, Underwater Drawdown & Exposure Evolution (Persisted Archive Only) */}
      <Panel
        title={vCopy.riskEvoTitle}
        meta={vCopy.riskEvoMeta}
        badge={
          <div className="flex items-center gap-1.5">
            <Tag tone="sim">HISTORICAL REPLAY</Tag>
            {activeRun && <Tag tone="tide">{activeRun.strategy_id}</Tag>}
          </div>
        }
        marks
      >
        {!evoSvg ? (
          <p className="sf-empty">{vCopy.riskEvoEmpty}</p>
        ) : (
          <div className="space-y-3" data-testid="risk-evolution-player">
            <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-canvas px-3 py-2 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  data-testid="risk-evo-play"
                  className="sf-btn sf-btn-action sf-btn-sm"
                  onClick={() => {
                    if (safeCursor >= evoPts.length - 1) setCursorIdx(0);
                    setPlaying(p => !p);
                  }}
                >
                  {playing ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                  <span>{playing ? allCopy.evidence.pause : allCopy.evidence.replay}</span>
                </button>
              </div>
              <div className="flex flex-1 min-w-[200px] items-center gap-2">
                <span className="font-code text-ink-3">{evoPts[0]?.date ?? 'T0'}</span>
                <input
                  type="range"
                  aria-label="Risk evolution cursor"
                  className="flex-1 accent-tide"
                  min={0}
                  max={Math.max(0, evoPts.length - 1)}
                  value={safeCursor}
                  onChange={e => {
                    setPlaying(false);
                    setCursorIdx(Number(e.target.value));
                  }}
                />
                <span className="font-code text-ink font-semibold">
                  {activePt?.date ?? '--'} ({safeCursor + 1}/{evoPts.length})
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 font-code">
                <span>
                  {vCopy.riskEvoExposure}:{' '}
                  <strong>{activePt?.gross_exposure != null ? `${activePt.gross_exposure.toFixed(2)}×` : '--'}</strong>
                </span>
                <span className="text-down">
                  DD: {activePt?.drawdown != null ? `-${(Math.abs(activePt.drawdown) * 100).toFixed(2)}%` : '--'}
                </span>
              </div>
            </div>

            <div className="border border-line bg-surface p-2 overflow-x-auto">
              <svg viewBox={`0 0 ${evoSvg.W} ${evoSvg.H + evoSvg.DDH + 34}`} className="w-full min-w-[600px] h-auto block">
                {/* Exposure regime bands (authentic persisted gross_exposure only) */}
                {evoPts.map((pt, i) => {
                  if (pt.gross_exposure == null) return null;
                  const x = evoSvg.xOf(i);
                  const stepW = Math.max(4, (evoSvg.W - evoSvg.padL - 16) / Math.max(1, evoPts.length - 1));
                  const isReduced = pt.gross_exposure <= 0.6;
                  return (
                    <rect
                      key={`band-${i}`}
                      x={x - stepW / 2}
                      y={12}
                      width={stepW}
                      height={evoSvg.H - 28}
                      fill={isReduced ? 'rgba(154, 92, 10, 0.09)' : 'rgba(4, 98, 211, 0.03)'}
                    />
                  );
                })}
                <path d={evoSvg.fullPath} fill="none" stroke="#d4d4d4" strokeWidth="1" strokeDasharray="3 3" />
                <path d={evoSvg.activePath} fill="none" stroke="#0462d3" strokeWidth="2.2" />
                {activePt && (
                  <>
                    <line
                      x1={evoSvg.xOf(safeCursor)}
                      y1={10}
                      x2={evoSvg.xOf(safeCursor)}
                      y2={evoSvg.H + evoSvg.DDH + 14}
                      stroke="#0462d3"
                      strokeWidth="1"
                      strokeDasharray="3 3"
                    />
                    <circle cx={evoSvg.xOf(safeCursor)} cy={evoSvg.yEq(activePt.equity)} r="4.5" fill="#0462d3" />
                  </>
                )}
                <text x="6" y="22" fontSize="9.5" fill="#5c5c5c" fontFamily="var(--font-code)">
                  ${evoSvg.maxEq.toFixed(0)}
                </text>
                <text x="6" y={evoSvg.H - 18} fontSize="9.5" fill="#5c5c5c" fontFamily="var(--font-code)">
                  ${evoSvg.minEq.toFixed(0)}
                </text>
                <g transform={`translate(0, ${evoSvg.H + 8})`}>
                  <line x1={evoSvg.padL} y1={6} x2={evoSvg.W - 16} y2={6} stroke="#e6e6e6" />
                  {evoSvg.ddArea && <path d={evoSvg.ddArea} fill="rgba(194, 44, 68, 0.16)" stroke="#c22c44" strokeWidth="1.2" />}
                  <text x="6" y="18" fontSize="9" fill="#c22c44" fontFamily="var(--font-code)">
                    -{(evoSvg.maxDd * 100).toFixed(1)}%
                  </text>
                </g>
              </svg>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-3">
              <span>{vCopy.riskEvoDisclosure}</span>
              <span className="font-code">
                <span className="inline-block w-2.5 h-2.5 bg-tide/20 border border-tide mr-1 align-middle" />
                {vCopy.riskEvoBandFull} ·{' '}
                <span className="inline-block w-2.5 h-2.5 bg-warn/25 border border-warn mx-1 align-middle" />
                {vCopy.riskEvoBandDerisk}
              </span>
            </div>
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title={copy.fsmTitle} meta={fsm?.reference_run_id ?? '--'} badge={<Tag tone="sim">EXPLORATORY ARCHIVE</Tag>} marks>
          {fsm && (
            <div className="space-y-3 text-xs">
              <div className="flex h-5 w-full overflow-hidden border border-line">
                <div className="bg-tide" style={{ width: `${fsm.states[0].share_pct}%` }} />
                <div className="bg-warn" style={{ width: `${fsm.states[1].share_pct}%` }} />
              </div>
              <div className="space-y-2">
                {fsm.states.map(st => (
                  <div key={st.state} className="border border-line-soft p-2.5 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span className="font-code font-semibold text-ink">{st.state}</span>
                      <span className="font-code text-ink-2">
                        {st.weeks}w ({st.share_pct}%) · Vol {st.annualized_vol_pct}% · Cond SR{' '}
                        {st.conditional_sharpe != null ? st.conditional_sharpe.toFixed(2) : 'N/A'}
                      </span>
                    </div>
                    <div className="text-ink-3">{st.caveat_zh}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Panel>

        <Panel title={copy.regimeTitle} meta={copy.regimeMeta} marks>
          {fsm && (
            <div className="space-y-3 text-xs">
              {fsm.exogenous_regime_attribution.map(reg => {
                const widthPct = Math.min(100, Math.abs(reg.sharpe) * 42);
                return (
                  <div key={reg.regime} className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink">
                        {reg.label_zh} <span className="font-code text-ink-3">({reg.regime})</span>
                      </span>
                      <span className={`font-code font-semibold ${reg.sharpe >= 0 ? 'text-up' : 'text-down'}`}>
                        Sharpe {reg.sharpe >= 0 ? '+' : ''}
                        {reg.sharpe.toFixed(2)}
                        {reg.net_return_pct != null ? ` (${reg.net_return_pct}%)` : ''}
                      </span>
                    </div>
                    <div className="h-3 w-full bg-inset border border-line-soft">
                      <div
                        className={reg.sharpe >= 0 ? (reg.tone === 'up' ? 'bg-up h-full' : 'bg-tide h-full') : 'bg-down h-full'}
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Panel>
      </div>

      <Panel title={copy.corrTitle} meta={copy.corrMeta} marks>
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[520px_minmax(0,1fr)]">
          <div className="border border-line bg-canvas p-2 overflow-x-auto">
            <svg viewBox="0 0 520 310" className="w-full min-w-[440px] h-auto block" role="img" aria-label="Multi-strategy correlation network">
              {peerCoords.map(p => {
                const isCluster = p.risk_cluster === 'MOMENTUM_REVERSAL_CLUSTER';
                const isSel = selectedPairIdx === p.idx;
                const stroke = isCluster ? '#c22c44' : (p.monthly_pearson ?? 0) < 0 ? '#0d7a50' : '#0462d3';
                const w = isCluster ? 2.6 : 1.5;
                return (
                  <g key={p.strategy_b} className="cursor-pointer" onClick={() => setSelectedPairIdx(p.idx)}>
                    <line
                      x1={centerNode.x}
                      y1={centerNode.y}
                      x2={p.x}
                      y2={p.y}
                      stroke={stroke}
                      strokeWidth={isSel ? w + 1.2 : w}
                      strokeDasharray={p.risk_cluster === 'EVENT_SPARSE_UNVERIFIED_BEAR' ? '4 3' : undefined}
                    />
                    <text
                      x={(centerNode.x + p.x) / 2}
                      y={(centerNode.y + p.y) / 2 - 4}
                      textAnchor="middle"
                      fontSize="9.5"
                      fontWeight="600"
                      fill={stroke}
                      fontFamily="var(--font-code)"
                    >
                      r={p.weekly_pearson != null ? (p.weekly_pearson >= 0 ? `+${p.weekly_pearson.toFixed(3)}` : p.weekly_pearson.toFixed(3)) : '--'}
                    </text>
                    <rect
                      x={p.x - 68}
                      y={p.y - 18}
                      width="136"
                      height="36"
                      fill={isSel ? 'rgba(4, 98, 211, 0.08)' : '#ffffff'}
                      stroke={isSel ? '#0462d3' : stroke}
                      strokeWidth={isSel ? 2 : 1.2}
                    />
                    <text x={p.x} y={p.y - 2} textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#141414" fontFamily="var(--font-code)">
                      {p.strategy_b.replace(' (NOT_ENTERED)', '')}
                    </text>
                    <text x={p.x} y={p.y + 11} textAnchor="middle" fontSize="8.5" fill={stroke} fontFamily="var(--font-code)">
                      tail {p.tail_10pct_cooccurrence_pct != null ? `${p.tail_10pct_cooccurrence_pct.toFixed(2)}%` : '--'}
                    </text>
                  </g>
                );
              })}

              <rect x={centerNode.x - 56} y={centerNode.y - 20} width="112" height="40" fill="#0462d3" />
              <text x={centerNode.x} y={centerNode.y - 2} textAnchor="middle" fontSize="10" fontWeight="700" fill="#ffffff" fontFamily="var(--font-code)">
                MC-11 (F3)
              </text>
              <text x={centerNode.x} y={centerNode.y + 12} textAnchor="middle" fontSize="8.5" fill="#e0ecff" fontFamily="var(--font-code)">
                5.74y CS Anchor
              </text>
            </svg>
          </div>

          <div className="overflow-x-auto">
            <table className="sf-table text-xs">
              <thead>
                <tr>
                  <th>{copy.colPeer}</th>
                  <th className="text-right">{copy.colWeeklyR}</th>
                  <th className="text-right">{copy.colMonthlyR}</th>
                  <th className="text-right">{copy.colDownsideR}</th>
                  <th className="text-right">{copy.colTail10}</th>
                  <th>{copy.colClusterNote}</th>
                </tr>
              </thead>
              <tbody>
                {pairs.map((p, idx) => (
                  <tr
                    key={p.strategy_b}
                    className={`cursor-pointer ${selectedPairIdx === idx ? 'bg-tide-soft/40' : 'hover:bg-hover'}`}
                    onClick={() => setSelectedPairIdx(idx)}
                  >
                    <td className="font-code font-semibold text-ink">{p.strategy_b}</td>
                    <td className="font-code text-right">
                      {p.weekly_pearson != null ? `${p.weekly_pearson >= 0 ? '+' : ''}${p.weekly_pearson.toFixed(3)}` : '--'}
                    </td>
                    <td className={`font-code text-right ${(p.monthly_pearson ?? 0) < 0 ? 'text-up font-semibold' : ''}`}>
                      {p.monthly_pearson != null ? `${p.monthly_pearson >= 0 ? '+' : ''}${p.monthly_pearson.toFixed(3)}` : '--'}
                    </td>
                    <td className={`font-code text-right ${(p.downside_corr_f3_neg ?? 0) >= 0.25 ? 'text-down font-semibold' : ''}`}>
                      {p.downside_corr_f3_neg != null ? `${p.downside_corr_f3_neg >= 0 ? '+' : ''}${p.downside_corr_f3_neg.toFixed(3)}` : '--'}
                    </td>
                    <td className={`font-code text-right ${(p.tail_10pct_cooccurrence_pct ?? 0) >= 2.0 ? 'text-down font-semibold' : ''}`}>
                      {p.tail_10pct_cooccurrence_pct != null ? `${p.tail_10pct_cooccurrence_pct.toFixed(2)}%` : '--'}
                    </td>
                    <td className="text-ink-2">{p.bear_regime_note_zh}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel
          title={copy.evtTitle}
          meta={evt ? `${evt.oos_hours.toLocaleString()}h OOS · ${evt.symbols} symbols · GPD fit ${(evt.gpd_fit_rate * 100).toFixed(1)}%` : '--'}
          badge={<Tag tone="tide">ARCHIVED_EVIDENCE</Tag>}
        >
          {evt && (
            <div className="space-y-3">
              <div className="overflow-x-auto">
                <table className="sf-table text-xs">
                  <thead>
                    <tr>
                      <th>Cell</th>
                      <th className="text-right">R02</th>
                      <th className="text-right">R03</th>
                      <th className="text-right">ΔFZ0</th>
                      <th className="text-right">Beats</th>
                      <th className="text-right">Christoffersen</th>
                    </tr>
                  </thead>
                  <tbody>
                    {evt.cells.map(c => (
                      <tr key={c.cell}>
                        <td className="font-code font-semibold">{c.cell}</td>
                        <td className="font-code text-right">{c.r02_fz0.toFixed(3)}</td>
                        <td className="font-code text-right">{c.r03_fz0.toFixed(3)}</td>
                        <td className="font-code text-right text-up font-semibold">{c.delta_fz0.toFixed(4)}</td>
                        <td className="font-code text-right text-up">{c.beats_r02}</td>
                        <td className={`font-code text-right ${c.christoffersen.includes('Clustered') ? 'text-warn' : ''}`}>
                          {c.christoffersen}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                {evt.horizon_limits.map(h => (
                  <div key={h.horizon} className="border border-line-soft px-2.5 py-1.5 flex-1 min-w-[140px]">
                    <div className="font-code font-semibold text-ink">
                      {h.horizon} · {h.status}
                    </div>
                    <div className="text-ink-3 text-[11px]">{h.note_zh}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Panel>

        <Panel title={copy.pendingTitle} meta={copy.pendingMeta} badge={<Tag tone="warn">PENDING_VERIFICATION</Tag>}>
          <div className="space-y-2.5 text-xs" data-testid="risk-pending-hypotheses">
            {(data?.pending_hypotheses ?? []).map(h => (
              <div key={h.id} className="border border-warn-border bg-warn-soft/30 p-3 space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-semibold text-ink">{h.title_zh}</span>
                  <Tag tone="warn">{h.status}</Tag>
                </div>
                <div className="text-ink-2">{h.warning_zh}</div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
};
