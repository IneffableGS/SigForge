import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Play, RefreshCw, Square } from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  cancelResearchJob,
  enqueueResearchJob,
  fetchMultiFactorModels,
  fetchResearchJobs,
  type MultiFactorModelEvalResult,
  type MultiFactorModelsApiResponse,
  type ResearchJobRecord,
} from '../../utils/multifactorApi';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';

const mono = 'font-code tabular-nums';

function fmtSigned(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}`;
}

function toneOf(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return 'text-ink-3';
  return v > 0 ? 'text-up' : 'text-down';
}

function verdictTone(v: MultiFactorModelEvalResult['verdict']): 'up' | 'warn' | 'down' | 'neutral' {
  if (v === 'OUTPERFORMS_BASELINE') return 'up';
  if (v === 'POSITIVE_NET_EXPLORATORY') return 'warn';
  if (v === 'NEGATIVE_NET_FAIL') return 'down';
  return 'neutral';
}

const QuintileMiniSvg: React.FC<{ buckets: Array<number | null> }> = ({ buckets }) => {
  const vals = buckets.map(b => (typeof b === 'number' && Number.isFinite(b) ? b : 0));
  const maxAbs = Math.max(10, ...vals.map(v => Math.abs(v)));
  const W = 340;
  const H = 128;
  const zeroY = 64;
  const barW = 46;
  const gap = 16;
  const startX = 24;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[128px] border border-line bg-canvas" role="img" aria-label="Quintile returns">
      <line x1={12} x2={W - 12} y1={zeroY} y2={zeroY} stroke="var(--color-line-strong, #cbd5e1)" strokeDasharray="2 2" />
      {vals.map((v, i) => {
        const h = (Math.abs(v) / maxAbs) * 44;
        const x = startX + i * (barW + gap);
        const y = v >= 0 ? zeroY - h : zeroY;
        return (
          <g key={i}>
            <rect
              x={x}
              y={y}
              width={barW}
              height={Math.max(1.5, h)}
              fill={v >= 0 ? 'var(--color-up, #16a34a)' : 'var(--color-down, #dc2626)'}
              opacity="0.82"
            />
            <text x={x + barW / 2} y={v >= 0 ? y - 4 : y + h + 11} textAnchor="middle" fontSize="10" fill="var(--color-ink-2)" className={mono}>
              {v.toFixed(0)}
            </text>
            <text x={x + barW / 2} y={H - 5} textAnchor="middle" fontSize="10" fill="var(--color-ink-4)" className={mono}>
              Q{i + 1}
            </text>
          </g>
        );
      })}
    </svg>
  );
};

export const MultiFactorFusionStudio: React.FC = () => {
  const { t } = useI18n();
  const [tf, setTf] = useState<'1d' | '4h'>('1d');
  const [data, setData] = useState<MultiFactorModelsApiResponse | null>(null);
  const [jobs, setJobs] = useState<ResearchJobRecord[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string>('CRYPTO_NATIVE_RISK_MGD');
  const [loading, setLoading] = useState(true);
  const [busyJobType, setBusyJobType] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [mRes, jRes] = await Promise.all([fetchMultiFactorModels(), fetchResearchJobs(15)]);
      setData(mRes);
      setJobs(jRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // Poll jobs automatically whenever any job is QUEUED or RUNNING
  useEffect(() => {
    const hasActive = jobs.some(j => j.status === 'QUEUED' || j.status === 'RUNNING');
    if (!hasActive) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await fetchResearchJobs(15);
        setJobs(next);
        if (!next.some(j => j.status === 'QUEUED' || j.status === 'RUNNING')) {
          const mRes = await fetchMultiFactorModels();
          setData(mRes);
        }
      } catch {
        // Non-fatal poll skip
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [jobs]);

  const rows = useMemo(() => {
    if (!data?.study) return [];
    const list = tf === '1d' ? data.study.results1d : data.study.results4h;
    return [...list].sort((a, b) => (b.netEconomicSpreadBps ?? -999) - (a.netEconomicSpreadBps ?? -999));
  }, [data, tf]);

  const selectedEval = useMemo(
    () => rows.find(r => r.modelId === selectedModelId) ?? rows[0] ?? null,
    [rows, selectedModelId],
  );
  const selectedSpec = useMemo(
    () => data?.catalog.find(c => c.modelId === selectedEval?.modelId) ?? null,
    [data, selectedEval],
  );

  const origRow = rows.find(r => r.modelId === 'ORIG_8F_APPROX');
  const dualRow = rows.find(r => r.modelId === 'DUAL_FLOW_CROWD');
  const bestRow = rows[0] ?? null;

  const handleEnqueue = async (type: ResearchJobRecord['type'], interval: '1d' | '4h' = '1d') => {
    setBusyJobType(type);
    setError(null);
    try {
      await enqueueResearchJob(type, interval);
      const next = await fetchResearchJobs(15);
      setJobs(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyJobType(null);
    }
  };

  const handleCancel = async (jobId: string) => {
    try {
      await cancelResearchJob(jobId);
      setJobs(await fetchResearchJobs(15));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="space-y-6">
      <Panel
        title={t('multifactor.m2.studioTitle')}
        meta={t('multifactor.m2.studioMeta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex border border-line bg-surface">
              <button
                type="button"
                onClick={() => setTf('1d')}
                className={`px-2.5 py-1 text-xs font-medium ${tf === '1d' ? 'bg-tide text-white' : 'text-ink-3 hover:text-ink'}`}
              >
                {t('multifactor.m2.tf1d')}
              </button>
              <button
                type="button"
                onClick={() => setTf('4h')}
                className={`px-2.5 py-1 text-xs font-medium ${tf === '4h' ? 'bg-tide text-white' : 'text-ink-3 hover:text-ink'}`}
              >
                {t('multifactor.m2.tf4h')}
              </button>
            </div>
            <button type="button" onClick={() => void loadAll()} disabled={loading} className="sf-btn sf-btn-secondary sf-btn-sm">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.research.reload')}</span>
            </button>
          </div>
        }
      >
        {error && <div className="sf-notice mb-3" data-tone="down">{error}</div>}

        <Readout label={t('multifactor.m2.studioTitle')}>
          <ReadoutItem
            lead
            label={t('multifactor.m2.bestModel')}
            value={bestRow?.modelId ?? '--'}
            note={bestRow ? `IC ${fmtSigned(bestRow.rankIcMean, 4)} · HAC t ${fmtSigned(bestRow.hacTStat, 2)}` : undefined}
          />
          <ReadoutItem
            label={t('multifactor.m2.bestNet')}
            value={bestRow?.netEconomicSpreadBps !== null && bestRow ? `${fmtSigned(bestRow.netEconomicSpreadBps, 2)} bps` : '--'}
            tone={bestRow && (bestRow.netEconomicSpreadBps ?? 0) > 0 ? 'up' : undefined}
            note={bestRow ? `Price ${fmtSigned(bestRow.priceSpreadBps, 1)} + Fund ${fmtSigned(bestRow.fundingSpreadBps, 1)}` : undefined}
          />
          <ReadoutItem
            label={t('multifactor.m2.origBaseline')}
            value={origRow?.netEconomicSpreadBps !== null && origRow ? `${fmtSigned(origRow.netEconomicSpreadBps, 2)} bps` : '--'}
            note="ORIG_8F_APPROX"
          />
          <ReadoutItem
            label={t('multifactor.m2.dualCore')}
            value={dualRow?.netEconomicSpreadBps !== null && dualRow ? `${fmtSigned(dualRow.netEconomicSpreadBps, 2)} bps` : '--'}
            note="DUAL_FLOW_CROWD"
          />
        </Readout>

        <div className="sf-table-scroll mt-4">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('multifactor.m2.colModel')}</th>
                <th>{t('multifactor.m2.colFamily')}</th>
                <th className="num">{t('multifactor.m2.colIc')}</th>
                <th className="num">{t('multifactor.m2.colFdr')}</th>
                <th className="num">{t('multifactor.m2.colPriceFund')}</th>
                <th className="num">{t('multifactor.m2.colNet')}</th>
                <th className="num">{t('multifactor.m2.colDeltaOrig')}</th>
                <th className="num">{t('multifactor.m2.colDeltaDual')}</th>
                <th className="num">{t('multifactor.m2.colPhase')}</th>
                <th className="num">{t('multifactor.m2.colOos')}</th>
                <th>{t('multifactor.m2.colVerdict')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => {
                const isSel = selectedEval?.modelId === r.modelId;
                return (
                  <tr
                    key={r.modelId}
                    data-current={isSel ? '' : undefined}
                    className="cursor-pointer hover:bg-hover"
                    onClick={() => setSelectedModelId(r.modelId)}
                  >
                    <td>
                      <div className="font-code font-semibold text-ink">{r.modelId}</div>
                      <div className="text-[11px] text-ink-4">
                        {r.scheme} · {r.usesCuratedStaticSector ? t('multifactor.m2.pitStaticWarning') : t('multifactor.m2.pitCausalClean')}
                      </div>
                    </td>
                    <td className="font-code text-[11px] text-ink-3">{r.family}</td>
                    <td className={`num ${mono}`}>
                      <span className={toneOf(r.rankIcMean)}>{fmtSigned(r.rankIcMean, 4)}</span>
                      <span className="text-ink-4"> ({fmtSigned(r.hacTStat, 2)})</span>
                    </td>
                    <td className={`num ${mono} text-ink-3`}>{r.bhFdrQValue !== null ? r.bhFdrQValue.toFixed(4) : '--'}</td>
                    <td className={`num ${mono} whitespace-nowrap`}>
                      <span className={toneOf(r.priceSpreadBps)}>{fmtSigned(r.priceSpreadBps, 1)}</span>
                      <span className="text-ink-4"> / </span>
                      <span className={toneOf(r.fundingSpreadBps)}>{fmtSigned(r.fundingSpreadBps, 1)}</span>
                    </td>
                    <td className={`num ${mono} font-semibold ${toneOf(r.netEconomicSpreadBps)}`}>
                      {fmtSigned(r.netEconomicSpreadBps, 2)}
                    </td>
                    <td className={`num ${mono} ${toneOf(r.deltaVsOrig8fNetBps)}`}>{fmtSigned(r.deltaVsOrig8fNetBps, 1)}</td>
                    <td className={`num ${mono} ${toneOf(r.deltaVsDualCoreNetBps)}`}>{fmtSigned(r.deltaVsDualCoreNetBps, 1)}</td>
                    <td className={`num ${mono} text-ink-2`}>
                      {r.positivePhaseShare !== null ? `${(r.positivePhaseShare * 100).toFixed(0)}%` : '--'}
                    </td>
                    <td className={`num ${mono} ${toneOf(r.internalOosNetBps)}`}>{fmtSigned(r.internalOosNetBps, 1)}</td>
                    <td>
                      <Tag tone={verdictTone(r.verdict)}>{r.verdict}</Tag>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Selected model detail: weights + quintile SVG */}
        {selectedEval && selectedSpec && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-5 pt-4 border-t border-line">
            <div>
              <p className="sf-subhead mb-2">
                {t('multifactor.m2.componentsTitle')} · <span className="font-code">{selectedSpec.modelId}</span>
              </p>
              <p className="text-xs text-ink-3 mb-3">{selectedSpec.description}</p>
              <div className="border border-line divide-y divide-line bg-canvas text-xs">
                {selectedSpec.components.map(c => (
                  <div key={c.factorId} className="px-3 py-1.5 flex items-center justify-between gap-2">
                    <span className="font-code text-ink">{c.factorId}</span>
                    <span className="text-ink-4 font-code">{c.role}</span>
                    <span className={`${mono} font-semibold ${c.sign > 0 ? 'text-up' : 'text-down'}`}>
                      {c.sign > 0 ? '+' : '-'}{(c.weight * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="sf-subhead mb-2">{t('multifactor.m2.quintileTitle')}</p>
              <QuintileMiniSvg buckets={selectedEval.quintileBucketsBps} />
              <div className={`mt-2 text-xs text-ink-3 ${mono}`}>
                Mono: {selectedEval.quantileMonotonicity !== null ? selectedEval.quantileMonotonicity.toFixed(2) : '--'}
                {' · '}
                Phase range: [{fmtSigned(selectedEval.minPhaseNetBps, 1)}, {fmtSigned(selectedEval.maxPhaseNetBps, 1)}] bps
              </div>
            </div>
          </div>
        )}
      </Panel>

      {/* Background Research Job Queue */}
      <Panel
        title={t('multifactor.m2.jobsTitle')}
        meta={t('multifactor.m2.jobsMeta')}
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              disabled={busyJobType !== null}
              onClick={() => void handleEnqueue('m1r_factor_study', '1d')}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <Play className="w-3 h-3" aria-hidden="true" />
              <span>{t('multifactor.m2.enqueueM1r1d')}</span>
            </button>
            <button
              type="button"
              disabled={busyJobType !== null}
              onClick={() => void handleEnqueue('m2_fusion_eval', '1d')}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <Play className="w-3 h-3" aria-hidden="true" />
              <span>{t('multifactor.m2.enqueueM2')}</span>
            </button>
            <button
              type="button"
              disabled={busyJobType !== null}
              onClick={() => void handleEnqueue('m3_portfolio_suite', '1d')}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <Play className="w-3 h-3" aria-hidden="true" />
              <span>{t('multifactor.m2.enqueueM3')}</span>
            </button>
            <button
              type="button"
              disabled={busyJobType !== null}
              onClick={() => void handleEnqueue('m4a_validation', '1d')}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <Play className="w-3 h-3" aria-hidden="true" />
              <span>{t('multifactor.m2.enqueueM4a')}</span>
            </button>
          </div>
        }
      >
        <div className="sf-table-scroll">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('multifactor.m2.colJobId')}</th>
                <th>{t('multifactor.m2.colJobStatus')}</th>
                <th>{t('multifactor.m2.colJobStage')}</th>
                <th className="num">{t('multifactor.m2.colJobElapsed')}</th>
                <th className="num">{t('multifactor.m2.colJobAction')}</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map(j => (
                <tr key={j.jobId}>
                  <td>
                    <div className="font-code text-ink font-medium">{j.label}</div>
                    <div className="text-[11px] text-ink-4 font-code">{j.jobId}</div>
                  </td>
                  <td className="whitespace-nowrap">
                    <Tag tone={j.status === 'SUCCEEDED' ? 'up' : j.status === 'FAILED' || j.status === 'TIMED_OUT' ? 'down' : j.status === 'RUNNING' ? 'tide' : 'warn'}>
                      {j.status} · {j.progressPct}%
                    </Tag>
                  </td>
                  <td className="text-ink-3 text-xs">{j.error ?? j.stage}</td>
                  <td className={`num ${mono} text-ink-3`}>
                    {j.elapsedMs !== null ? `${(j.elapsedMs / 1000).toFixed(1)}s` : '--'}
                  </td>
                  <td className="num whitespace-nowrap">
                    {(j.status === 'QUEUED' || j.status === 'RUNNING') ? (
                      <button type="button" onClick={() => void handleCancel(j.jobId)} className="sf-btn sf-btn-secondary sf-btn-sm">
                        <Square className="w-3 h-3" aria-hidden="true" />
                        <span>{t('multifactor.m2.cancelBtn')}</span>
                      </button>
                    ) : (
                      <span className="text-ink-4 font-code text-[11px]">{j.createdAtUtc.slice(11, 19)} UTC</span>
                    )}
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={5} className="sf-empty">{t('multifactor.m2.jobsEmpty')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
