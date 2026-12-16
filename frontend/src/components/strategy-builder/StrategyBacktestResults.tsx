import React, { useState } from 'react';
import { CheckCircle2, RefreshCw, ShieldAlert, Sparkles, Wrench } from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  reproduceStrategyRun,
  type BacktestDiagnosisResponse,
  type BacktestRunResult,
  type QualificationStatus,
  type ReproduceRunResponse,
} from '../../utils/strategyBuilderApi';
import { StrategyEquityChart } from './StrategyEquityChart';

interface Props {
  sessionId?: string;
  runs: BacktestRunResult[];
  activeRunId: string | null;
  onSelectRun: (runId: string) => void;
  diagnosis: BacktestDiagnosisResponse | null;
  diagnosing: boolean;
  applyingSuggestionId: string | null;
  onRequestDiagnosis: (run: BacktestRunResult) => void;
  onApplySuggestion: (suggestionId: string, instruction: string) => void;
}

function fmtSignedPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const sign = v > 0 ? '+' : '';
  return `${sign}${v.toFixed(2)}%`;
}

function fmtMdd(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return v === 0 ? '0.00%' : `-${Math.abs(v).toFixed(2)}%`;
}

function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return v.toFixed(digits);
}

function fmtTsShort(ts: number): string {
  const d = new Date(ts);
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mi = String(d.getUTCMinutes()).padStart(2, '0');
  return `${mm}-${dd} ${hh}:${mi}`;
}

function qualBadgeClass(status?: QualificationStatus): string {
  switch (status) {
    case 'BLOCKED_FUNDING_UNAVAILABLE':
      return 'border-down/50 bg-down/10 text-down';
    case 'DEGRADED_FUNDING_COVERAGE':
    case 'LOW_SAMPLE_WARNING':
      return 'border-amber-600/40 bg-amber-500/10 text-amber-800';
    default:
      return 'border-up/40 bg-up/10 text-up';
  }
}

function heatCellClass(sharpe: number): string {
  if (sharpe >= 1.2) return 'bg-emerald-100/90 text-emerald-950';
  if (sharpe > 0.2) return 'bg-emerald-50 text-emerald-900';
  if (sharpe >= -0.2) return 'bg-slate-50 text-ink-2';
  if (sharpe >= -1.0) return 'bg-rose-50 text-rose-900';
  return 'bg-rose-100/90 text-rose-950';
}

export const StrategyBacktestResults: React.FC<Props> = ({
  sessionId,
  runs,
  activeRunId,
  onSelectRun,
  diagnosis,
  diagnosing,
  applyingSuggestionId,
  onRequestDiagnosis,
  onApplySuggestion,
}) => {
  const { t } = useI18n();
  const [tab, setTab] = useState<'overview' | 'robustness' | 'trades' | 'diagnosis'>('overview');
  const [reproducing, setReproducing] = useState(false);
  const [reproResult, setReproResult] = useState<Record<string, ReproduceRunResponse | { error: string }>>({});

  if (runs.length === 0) return null;
  const run = runs.find(r => r.runId === activeRunId) ?? runs[0];
  const m1 = run.metrics1x;
  const m15 = run.metrics15x ?? null;
  const m2 = run.metrics2x;
  const mDelay = run.delayStress1Bar ?? null;
  const activeRepro = reproResult[run.runId];

  const qualLabel = (() => {
    switch (run.qualificationStatus) {
      case 'BLOCKED_FUNDING_UNAVAILABLE':
        return t('strategyBuilder.results.qualBlockedFunding');
      case 'DEGRADED_FUNDING_COVERAGE':
        return t('strategyBuilder.results.qualDegradedFunding');
      case 'LOW_SAMPLE_WARNING':
        return t('strategyBuilder.results.qualLowSample');
      default:
        return t('strategyBuilder.results.qualQualified');
    }
  })();

  const handleReproduce = async () => {
    if (!sessionId) return;
    setReproducing(true);
    try {
      const res = await reproduceStrategyRun({ sessionId, runId: run.runId });
      setReproResult(prev => ({ ...prev, [run.runId]: res }));
    } catch (err) {
      setReproResult(prev => ({
        ...prev,
        [run.runId]: { error: err instanceof Error ? err.message : String(err) },
      }));
    } finally {
      setReproducing(false);
    }
  };

  return (
    <div className="border border-line bg-surface-2 p-3.5 space-y-3.5">
      {/* Header + Qualification Status + Reproducibility Verify + Run Selector */}
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-2.5">
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[13px] font-semibold text-ink">{t('strategyBuilder.results.title')}</h3>
            <span className="text-[11px] font-code text-ink-3">
              {run.runId} · v{run.versionNumber} · #{run.specHash.slice(0, 10)}
            </span>
            <span className={`px-1.5 py-0.5 border text-[10px] font-code font-medium ${qualBadgeClass(run.qualificationStatus)}`}>
              {qualLabel}
            </span>
          </div>
          <div className="text-[11px] font-code text-ink-3">
            {t('strategyBuilder.results.snapshotMeta', {
              source: run.dataSnapshot.source,
              symbols: run.dataSnapshot.symbols.map(s => s.replace('USDT', '')).join('/'),
              tf: run.dataSnapshot.timeframe,
              effective: run.dataSnapshot.effectiveBars,
              total: run.dataSnapshot.barCount,
              warmup: run.dataSnapshot.warmupBars,
              funding: run.dataSnapshot.fundingCoveragePct.toFixed(0),
              ms: run.elapsedMs.toFixed(0),
            })}
          </div>
          {run.engineVersion && (
            <div className="text-[10px] font-code text-ink-3">
              {t('strategyBuilder.results.auditModelMeta', {
                engine: run.engineVersion,
                tier: run.dataTier ?? 'OHLCV',
                margin: run.marginModel ?? 'CROSS_OHLC',
                fp: (run.dataSnapshot.dataFingerprintSha256 ?? '--').slice(0, 12),
              })}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sessionId && run.dataSnapshot.dataFingerprintSha256 && (
            <button
              type="button"
              disabled={reproducing}
              onClick={() => void handleReproduce()}
              className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
            >
              <RefreshCw className={`w-3 h-3 ${reproducing ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{reproducing ? t('strategyBuilder.results.reproducingBtn') : t('strategyBuilder.results.reproduceBtn')}</span>
            </button>
          )}

          {runs.length > 1 && (
            <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-3">
              <span>{t('strategyBuilder.results.runSelector')}</span>
              <select
                className="sf-input text-[11px] font-code py-1 px-2"
                value={run.runId}
                onChange={e => onSelectRun(e.target.value)}
              >
                {runs.map(r => (
                  <option key={r.runId} value={r.runId}>
                    v{r.versionNumber} · {r.runId} ({fmtSignedPct(r.metrics1x.totalReturnPct)})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </div>

      {/* Inline Reproducibility Verification Result or Qualification Warnings */}
      {activeRepro && (
        <div
          className={`px-3 py-2 border text-[11px] font-code flex items-center gap-2 ${
            'exactMatch' in activeRepro && activeRepro.exactMatch
              ? 'border-up/40 bg-up/10 text-up'
              : 'border-down/40 bg-down/10 text-down'
          }`}
        >
          {'exactMatch' in activeRepro ? (
            <>
              <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span>
                {activeRepro.exactMatch
                  ? `${t('strategyBuilder.results.reproduceExactMatch')} · spec #${activeRepro.specHash.slice(0, 10)} · data #${activeRepro.dataFingerprintSha256.slice(0, 12)}`
                  : `${t('strategyBuilder.results.reproduceMismatch')}: ${activeRepro.diffFields.join(', ')}`}
              </span>
            </>
          ) : (
            <>
              <ShieldAlert className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span>{activeRepro.error}</span>
            </>
          )}
        </div>
      )}

      {run.qualificationReasonsZh && run.qualificationReasonsZh.length > 0 && (
        <div className="border border-amber-600/35 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-900 space-y-0.5">
          {run.qualificationReasonsZh.map((reason, idx) => (
            <div key={idx} className="flex items-start gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{reason}</span>
            </div>
          ))}
        </div>
      )}

      {/* Sub-tabs */}
      <div className="flex flex-wrap items-center gap-1.5" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'overview'}
          onClick={() => setTab('overview')}
          className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'overview' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        >
          {t('strategyBuilder.results.tabOverview')}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'robustness'}
          onClick={() => setTab('robustness')}
          className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'robustness' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        >
          {t('strategyBuilder.results.tabRobustness')}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'trades'}
          onClick={() => setTab('trades')}
          className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'trades' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        >
          {t('strategyBuilder.results.tabTrades')} ({run.trades.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'diagnosis'}
          onClick={() => setTab('diagnosis')}
          className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'diagnosis' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        >
          {t('strategyBuilder.results.tabDiagnosis')}
        </button>
      </div>

      {/* TAB 1: Overview & Equity Curve */}
      {tab === 'overview' && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
            <div className="border border-line bg-surface p-2.5">
              <div className="text-[11px] text-ink-3">{t('strategyBuilder.results.kpiReturn')}</div>
              <div className={`text-[18px] font-code tabular-nums font-semibold ${m1.totalReturnPct >= 0 ? 'text-up' : 'text-down'}`}>
                {fmtSignedPct(m1.totalReturnPct)}
              </div>
              <div className="text-[11px] font-code tabular-nums text-ink-3">
                CAGR {fmtSignedPct(m1.cagrPct ?? m1.annualizedReturnPct)}
              </div>
            </div>
            <div className="border border-line bg-surface p-2.5">
              <div className="text-[11px] text-ink-3">{t('strategyBuilder.results.kpiExcess')}</div>
              <div className={`text-[18px] font-code tabular-nums font-semibold ${m1.excessReturnPct >= 0 ? 'text-up' : 'text-down'}`}>
                {fmtSignedPct(m1.excessReturnPct)}
              </div>
              <div className="text-[11px] font-code tabular-nums text-ink-3">
                B&H {fmtSignedPct(m1.benchmarkReturnPct)}
                {run.benchmarkMeta?.includesFunding && run.benchmarkMeta.fundingAdjustedBenchmarkReturnPct !== undefined && (
                  <span className="block text-[10px]">
                    {t('strategyBuilder.results.fundingBenchLabel')} {fmtSignedPct(run.benchmarkMeta.fundingAdjustedBenchmarkReturnPct)}
                  </span>
                )}
              </div>
            </div>
            <div className="border border-line bg-surface p-2.5">
              <div className="text-[11px] text-ink-3">{t('strategyBuilder.results.kpiSharpe')}</div>
              <div className={`text-[18px] font-code tabular-nums font-semibold ${m1.sharpe >= 0 ? 'text-ink' : 'text-down'}`}>
                {fmtNum(m1.sharpe)}
              </div>
              <div className="text-[11px] font-code tabular-nums text-ink-3">
                S {fmtNum(m1.sortino)} / C {fmtNum(m1.calmar)}
              </div>
            </div>
            <div className="border border-line bg-surface p-2.5">
              <div className="text-[11px] text-ink-3">{t('strategyBuilder.results.kpiMdd')}</div>
              <div className="text-[18px] font-code tabular-nums font-semibold text-down">
                {fmtMdd(m1.maxDrawdownPct)}
              </div>
              <div className="text-[11px] font-code tabular-nums text-ink-3">
                Vol {fmtNum(m1.annualizedVolPct, 1)}% · Lev {fmtNum(m1.maxLeverageUsed, 2)}x
              </div>
            </div>
            <div className="border border-line bg-surface p-2.5">
              <div className="text-[11px] text-ink-3">{t('strategyBuilder.results.kpiWinRate')}</div>
              <div className="text-[18px] font-code tabular-nums font-semibold text-ink">
                {fmtNum(m1.winRatePct, 1)}% / {m1.payoffRatio !== null ? fmtNum(m1.payoffRatio, 2) : '--'}
              </div>
              <div className="text-[11px] font-code tabular-nums text-ink-3">
                N={m1.tradeCount} · PF {m1.profitFactor !== null ? fmtNum(m1.profitFactor) : '--'}
              </div>
            </div>
          </div>

          {/* 5-Axis Research Qualification Separation Matrix */}
          {run.qualificationBreakdown && (
            <div className="border border-line bg-surface p-2.5 space-y-2" data-testid="qualification-matrix">
              <div className="text-[11px] font-semibold text-ink">
                {t('strategyBuilder.results.qualMatrixTitle')}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2 text-[11px]">
                <div className="border border-line/80 bg-paper p-2 space-y-0.5">
                  <div className="text-[10px] text-ink-3">{t('strategyBuilder.results.qualDimEng')}</div>
                  <div className={`font-code font-semibold ${run.qualificationBreakdown.engineeringValidity.status === 'PASS' ? 'text-up' : 'text-down'}`}>
                    {run.qualificationBreakdown.engineeringValidity.status}
                  </div>
                  <div className="text-[10px] text-ink-2 leading-snug">{run.qualificationBreakdown.engineeringValidity.reasonZh}</div>
                </div>
                <div className="border border-line/80 bg-paper p-2 space-y-0.5">
                  <div className="text-[10px] text-ink-3">{t('strategyBuilder.results.qualDimData')}</div>
                  <div
                    className={`font-code font-semibold ${
                      run.qualificationBreakdown.dataResearchQualification.status === 'QUALIFIED'
                        ? 'text-up'
                        : run.qualificationBreakdown.dataResearchQualification.status === 'BLOCKED'
                          ? 'text-down'
                          : 'text-amber-700'
                    }`}
                  >
                    {run.qualificationBreakdown.dataResearchQualification.status}
                  </div>
                  <div className="text-[10px] text-ink-2 leading-snug">{run.qualificationBreakdown.dataResearchQualification.reasonZh}</div>
                </div>
                <div className="border border-line/80 bg-paper p-2 space-y-0.5">
                  <div className="text-[10px] text-ink-3">{t('strategyBuilder.results.qualDimStat')}</div>
                  <div
                    className={`font-code font-semibold ${
                      run.qualificationBreakdown.statisticalSufficiency.status === 'SUFFICIENT'
                        ? 'text-up'
                        : run.qualificationBreakdown.statisticalSufficiency.status === 'INSUFFICIENT'
                          ? 'text-down'
                          : 'text-amber-700'
                    }`}
                  >
                    {run.qualificationBreakdown.statisticalSufficiency.status}
                  </div>
                  <div className="text-[10px] text-ink-2 leading-snug">{run.qualificationBreakdown.statisticalSufficiency.reasonZh}</div>
                </div>
                <div className="border border-line/80 bg-paper p-2 space-y-0.5">
                  <div className="text-[10px] text-ink-3">{t('strategyBuilder.results.qualDimEcon')}</div>
                  <div
                    className={`font-code font-semibold ${
                      run.qualificationBreakdown.economicFeasibilityAfterCosts.status === 'FEASIBLE'
                        ? 'text-up'
                        : run.qualificationBreakdown.economicFeasibilityAfterCosts.status === 'UNPROFITABLE'
                          ? 'text-down'
                          : 'text-amber-700'
                    }`}
                  >
                    {run.qualificationBreakdown.economicFeasibilityAfterCosts.status}
                  </div>
                  <div className="text-[10px] text-ink-2 leading-snug">{run.qualificationBreakdown.economicFeasibilityAfterCosts.reasonZh}</div>
                </div>
                <div className="border border-line/80 bg-paper p-2 space-y-0.5">
                  <div className="text-[10px] text-ink-3">{t('strategyBuilder.results.qualDimProd')}</div>
                  <div className="font-code font-semibold text-ink-2">
                    {run.qualificationBreakdown.productionAuthority.status}
                  </div>
                  <div className="text-[10px] text-ink-3 leading-snug">{run.qualificationBreakdown.productionAuthority.reasonZh}</div>
                </div>
              </div>
            </div>
          )}

          <StrategyEquityChart points={run.equityCurve} />

          {/* Cost & Funding Attribution Strip */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 border border-line bg-surface p-2.5 text-[12px] font-code tabular-nums">
            <div>
              <span className="text-ink-3 text-[11px] block">{t('strategyBuilder.results.kpiTrades')}</span>
              <span className="text-ink font-medium">{m1.tradeCount}</span>
              <span className="text-ink-3 text-[11px] ml-2">Hold {fmtNum(m1.avgHoldingBars, 1)} bars</span>
            </div>
            <div>
              <span className="text-ink-3 text-[11px] block">{t('strategyBuilder.results.rowFeesSlip')}</span>
              <span className="text-down font-medium">-{((m1.totalFeeUsdt ?? 0) + (m1.totalSlippageUsdt ?? 0)).toFixed(2)} USDT</span>
            </div>
            <div>
              <span className="text-ink-3 text-[11px] block">{t('strategyBuilder.results.kpiFunding')}</span>
              <span className={(m1.netFundingUsdt ?? 0) >= 0 ? 'text-up font-medium' : 'text-down font-medium'}>
                {(m1.netFundingUsdt ?? 0) >= 0 ? '+' : ''}
                {(m1.netFundingUsdt ?? 0).toFixed(2)} USDT
              </span>
              {run.fundingAudit && (
                <span className="text-ink-3 text-[10px] ml-1.5">
                  ({run.fundingAudit.matchedSettlements}/{run.fundingAudit.expectedSettlements})
                </span>
              )}
              {(run.fundingAudit?.intraBarFundingAmbiguityCount ?? 0) > 0 && (
                <span className="block text-[10px] font-sans text-amber-700">
                  {t('strategyBuilder.results.fundingAmbiguityNote', {
                    count: run.fundingAudit!.intraBarFundingAmbiguityCount!,
                  })}
                </span>
              )}
            </div>
            <div>
              <span className="text-ink-3 text-[11px] block">{t('strategyBuilder.results.kpiCostDrag')}</span>
              <span className="text-ink font-medium">
                {typeof m1.costDragPctOfGross === 'number' && Number.isFinite(m1.costDragPctOfGross)
                  ? `${m1.costDragPctOfGross.toFixed(1)}%`
                  : '--'}
              </span>
              <span className="text-ink-3 text-[11px] ml-2">Turn {fmtNum(m1.turnoverRatio, 2)}x</span>
            </div>
          </div>

          {run.benchmarkMeta?.noteZh && (
            <div className="text-[11px] text-ink-3 px-1">{run.benchmarkMeta.noteZh}</div>
          )}
        </div>
      )}

      {/* TAB 2: Robustness & Stress Tests */}
      {tab === 'robustness' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {/* 1x vs 1.5x vs 2x + 1-Bar Delay Stress Ladder */}
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.costTableTitle')}</div>
            <div className="overflow-x-auto">
              <table className="w-full text-[12px] border-collapse font-code tabular-nums">
                <thead>
                  <tr className="border-b border-line text-left text-[11px] text-ink-3">
                    <th className="py-1 pr-2 font-normal">{t('strategyBuilder.results.colMetric')}</th>
                    <th className="py-1 px-1.5 font-normal text-right">{t('strategyBuilder.results.colCost1x')}</th>
                    <th className="py-1 px-1.5 font-normal text-right">{t('strategyBuilder.results.colCost15x')}</th>
                    <th className="py-1 px-1.5 font-normal text-right">{t('strategyBuilder.results.colCost2x')}</th>
                    <th className="py-1 pl-1.5 font-normal text-right">{t('strategyBuilder.results.colDelay1Bar')}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b border-line/60">
                    <td className="py-1.5 pr-2 font-sans text-ink-2">{t('strategyBuilder.results.rowNetReturn')}</td>
                    <td className={`py-1.5 px-1.5 text-right ${m1.totalReturnPct >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(m1.totalReturnPct)}</td>
                    <td className={`py-1.5 px-1.5 text-right ${(m15?.totalReturnPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(m15?.totalReturnPct)}</td>
                    <td className={`py-1.5 px-1.5 text-right ${(m2?.totalReturnPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(m2?.totalReturnPct)}</td>
                    <td className={`py-1.5 pl-1.5 text-right ${(mDelay?.totalReturnPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(mDelay?.totalReturnPct)}</td>
                  </tr>
                  <tr className="border-b border-line/60">
                    <td className="py-1.5 pr-2 font-sans text-ink-2">{t('strategyBuilder.results.rowSharpe')}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink">{fmtNum(m1.sharpe)}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink">{fmtNum(m15?.sharpe)}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink">{fmtNum(m2?.sharpe)}</td>
                    <td className="py-1.5 pl-1.5 text-right text-ink">{fmtNum(mDelay?.sharpe)}</td>
                  </tr>
                  <tr className="border-b border-line/60">
                    <td className="py-1.5 pr-2 font-sans text-ink-2">{t('strategyBuilder.results.rowMdd')}</td>
                    <td className="py-1.5 px-1.5 text-right text-down">{fmtMdd(m1.maxDrawdownPct)}</td>
                    <td className="py-1.5 px-1.5 text-right text-down">{fmtMdd(m15?.maxDrawdownPct)}</td>
                    <td className="py-1.5 px-1.5 text-right text-down">{fmtMdd(m2?.maxDrawdownPct)}</td>
                    <td className="py-1.5 pl-1.5 text-right text-down">{fmtMdd(mDelay?.maxDrawdownPct)}</td>
                  </tr>
                  <tr className="border-b border-line/60">
                    <td className="py-1.5 pr-2 font-sans text-ink-2">{t('strategyBuilder.results.rowFeesSlip')}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">{(m1.totalFeeUsdt + m1.totalSlippageUsdt).toFixed(2)}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">{m15 ? (m15.totalFeeUsdt + m15.totalSlippageUsdt).toFixed(2) : '--'}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">{m2 ? (m2.totalFeeUsdt + m2.totalSlippageUsdt).toFixed(2) : '--'}</td>
                    <td className="py-1.5 pl-1.5 text-right text-ink-2">{mDelay ? (mDelay.totalFeeUsdt + mDelay.totalSlippageUsdt).toFixed(2) : '--'}</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-2 font-sans text-ink-2">{t('strategyBuilder.results.rowLiquidation')}</td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">
                      {m1.liquidationCount} / {m1.circuitBreakerTriggered ? '1' : '0'} / {m1.rejectedOrderCount ?? 0}
                    </td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">
                      {m15 ? `${m15.liquidationCount} / ${m15.circuitBreakerTriggered ? '1' : '0'} / ${m15.rejectedOrderCount ?? 0}` : '--'}
                    </td>
                    <td className="py-1.5 px-1.5 text-right text-ink-2">
                      {m2 ? `${m2.liquidationCount} / ${m2.circuitBreakerTriggered ? '1' : '0'} / ${m2.rejectedOrderCount ?? 0}` : '--'}
                    </td>
                    <td className="py-1.5 pl-1.5 text-right text-ink-2">
                      {mDelay ? `${mDelay.liquidationCount} / ${mDelay.circuitBreakerTriggered ? '1' : '0'} / ${mDelay.rejectedOrderCount ?? 0}` : '--'}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          {/* Purged IS / OOS + Walk-Forward + Robust HAC/Bootstrap/DSR */}
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[12px] font-medium text-ink">
                {t('strategyBuilder.results.isOosTitle')} · {t('strategyBuilder.results.wfTitle')}
              </div>
              {run.walkForwardMeta && (
                <span className="text-[10px] font-code px-1.5 py-0.5 border border-line bg-paper text-ink-2">
                  {run.walkForwardMeta.evaluationMode === 'PER_FOLD_OPTIMIZED_WFO'
                    ? t('strategyBuilder.results.wfReoptModeTag')
                    : t('strategyBuilder.results.wfFixedModeTag')}
                </span>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-[12px] border-collapse font-code tabular-nums">
                <thead>
                  <tr className="border-b border-line text-left text-[11px] text-ink-3">
                    <th className="py-1 pr-2 font-normal">{t('strategyBuilder.results.colPeriod')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colBars')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colTradeCount')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colStratRet')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colExcessRet')}</th>
                    <th className="py-1 pr-2 font-normal text-right">Sharpe</th>
                    <th className="py-1 font-normal text-right">MDD</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...(run.isOos ? [run.isOos.inSample, run.isOos.outOfSample] : []),
                    ...run.walkForward,
                  ].map((row, idx) => (
                    <tr key={idx} className="border-b border-line/60">
                      <td className="py-1.5 pr-2 font-sans text-ink">
                        {row.label}
                        {(row.purgedGapBars ?? 0) > 0 && (
                          <span className="text-[10px] font-code text-ink-3 ml-1">(gap {row.purgedGapBars})</span>
                        )}
                      </td>
                      <td className="py-1.5 pr-2 text-right text-ink-3">{row.bars}</td>
                      <td className="py-1.5 pr-2 text-right text-ink-3">{row.tradeCount ?? '--'}</td>
                      <td className={`py-1.5 pr-2 text-right ${row.returnPct >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(row.returnPct)}</td>
                      <td className={`py-1.5 pr-2 text-right ${(row.excessReturnPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>
                        {fmtSignedPct(row.excessReturnPct ?? row.returnPct - row.benchmarkReturnPct)}
                      </td>
                      <td className="py-1.5 pr-2 text-right text-ink">{fmtNum(row.sharpe)}</td>
                      <td className="py-1.5 text-right text-down">{fmtMdd(row.maxDrawdownPct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {run.isOos?.oosStats && (
              <div className="border-t border-line pt-2 text-[11px] space-y-1" data-testid="oos-robust-stats">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-ink">{t('strategyBuilder.results.oosStatsLabel')}</span>
                  {run.isOos.oosStats.significantRobustAt5Pct !== undefined && (
                    <span className={`font-code text-[10px] font-medium ${run.isOos.oosStats.significantRobustAt5Pct ? 'text-up' : 'text-amber-700'}`}>
                      {run.isOos.oosStats.significantRobustAt5Pct
                        ? t('strategyBuilder.results.oosRobustPass')
                        : t('strategyBuilder.results.oosRobustWeak')}
                    </span>
                  )}
                </div>
                {run.isOos.oosStats.hacTStat !== undefined && (
                  <div className="font-code text-ink-2">
                    {t('strategyBuilder.results.oosHacLine', {
                      lags: run.isOos.oosStats.hacLags ?? 0,
                      rho1: fmtNum(run.isOos.oosStats.lag1Autocorr ?? 0, 3),
                      t: fmtNum(run.isOos.oosStats.hacTStat, 2),
                      p: fmtNum(run.isOos.oosStats.hacPValueOneSided ?? 1, 4),
                    })}
                  </div>
                )}
                {run.isOos.oosStats.blockBootstrapPValue !== undefined && run.isOos.oosStats.blockBootstrapSharpeCi95 && (
                  <div className="font-code text-ink-2">
                    {t('strategyBuilder.results.oosBootLine', {
                      block: run.isOos.oosStats.blockLength ?? 0,
                      n: run.isOos.oosStats.bootstrapIterations ?? 0,
                      p: fmtNum(run.isOos.oosStats.blockBootstrapPValue, 4),
                      lo: fmtNum(run.isOos.oosStats.blockBootstrapSharpeCi95[0], 2),
                      hi: fmtNum(run.isOos.oosStats.blockBootstrapSharpeCi95[1], 2),
                    })}
                  </div>
                )}
                {run.isOos.oosStats.dsrProbability !== undefined && (
                  <div className="font-code text-ink-2">
                    {t('strategyBuilder.results.oosDsrLine', {
                      trials: run.isOos.oosStats.effectiveTrialsCount ?? 1,
                      dsr: fmtNum(run.isOos.oosStats.dsrProbability, 4),
                      sr0: fmtNum(run.isOos.oosStats.expectedMaxNullSharpe ?? 0, 2),
                    })}
                  </div>
                )}
                <div className="text-ink-3">{run.isOos.oosStats.holdoutGovernanceNoticeZh}</div>
              </div>
            )}
          </div>

          {/* Market Regime Breakdown */}
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.regimeTitle')}</div>
            <table className="w-full text-[12px] border-collapse font-code tabular-nums">
              <thead>
                <tr className="border-b border-line text-left text-[11px] text-ink-3">
                  <th className="py-1 font-normal">{t('strategyBuilder.results.colPeriod')}</th>
                  <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colBars')}</th>
                  <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colStratRet')}</th>
                  <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colBenchRet')}</th>
                  <th className="py-1 font-normal text-right">Sharpe</th>
                </tr>
              </thead>
              <tbody>
                {run.regimeBreakdown.map(reg => (
                  <tr key={reg.regime} className="border-b border-line/60">
                    <td className="py-1.5 font-sans text-ink">
                      {reg.labelZh} <span className="text-[10px] font-code text-ink-3">({reg.sharePct.toFixed(0)}%)</span>
                    </td>
                    <td className="py-1.5 text-right text-ink-3">{reg.bars}</td>
                    <td className={`py-1.5 text-right ${reg.returnPct >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(reg.returnPct)}</td>
                    <td className="py-1.5 text-right text-ink-2">{fmtSignedPct(reg.benchmarkReturnPct)}</td>
                    <td className="py-1.5 text-right text-ink">{fmtNum(reg.sharpe)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* 2D Parameter Sensitivity Heatmap (with 1D fallback) */}
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[12px] font-medium text-ink">
                {run.paramSensitivityGrid ? t('strategyBuilder.results.heatmapTitle') : t('strategyBuilder.results.paramSensTitle')}
              </div>
              {run.paramSensitivityGrid && (
                <span className="text-[11px] font-code text-ink-2">
                  {t('strategyBuilder.results.heatmapVerdict')}: <strong>{run.paramSensitivityGrid.stabilityVerdict}</strong> ({run.paramSensitivityGrid.positiveSharpeSharePct}% SR&gt;0)
                </span>
              )}
            </div>

            {run.paramSensitivityGrid ? (
              <div className="space-y-2">
                <div className="text-[10px] font-code text-ink-3">
                  X: {run.paramSensitivityGrid.xParamName} · Y: {run.paramSensitivityGrid.yParamName}
                </div>
                <table className="w-full text-[11px] border-collapse font-code tabular-nums">
                  <thead>
                    <tr className="border-b border-line text-ink-3">
                      <th className="py-1 pr-1.5 text-left font-normal">Y \ X</th>
                      {run.paramSensitivityGrid.xLabels.map((xl, xi) => (
                        <th key={xi} className="py-1 px-1 text-center font-normal">{xl}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {run.paramSensitivityGrid.yLabels.map((yl, yi) => (
                      <tr key={yi} className="border-b border-line/50">
                        <td className="py-1.5 pr-1.5 text-ink-2 whitespace-nowrap">{yl}</td>
                        {run.paramSensitivityGrid!.xLabels.map((_, xi) => {
                          const cell = run.paramSensitivityGrid!.cells.find(c => c.xIndex === xi && c.yIndex === yi);
                          if (!cell) return <td key={xi} className="p-1 text-center">--</td>;
                          return (
                            <td
                              key={xi}
                              className={`p-1.5 text-center border ${cell.isBase ? 'border-ink font-semibold' : 'border-line/60'} ${heatCellClass(cell.sharpe)}`}
                            >
                              <div>SR {cell.sharpe.toFixed(2)}</div>
                              <div className="text-[10px] opacity-85">{fmtSignedPct(cell.totalReturnPct)}</div>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {run.paramSensitivityGrid.failureConditionsZh.length > 0 && (
                  <ul className="text-[11px] text-amber-900 list-disc pl-4 space-y-0.5">
                    {run.paramSensitivityGrid.failureConditionsZh.map((fc, idx) => (
                      <li key={idx}>{fc}</li>
                    ))}
                  </ul>
                )}
              </div>
            ) : (
              <table className="w-full text-[12px] border-collapse font-code tabular-nums">
                <thead>
                  <tr className="border-b border-line text-left text-[11px] text-ink-3">
                    <th className="py-1 font-normal">{t('strategyBuilder.results.colPeriod')}</th>
                    <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colParamVal')}</th>
                    <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colStratRet')}</th>
                    <th className="py-1 font-normal text-right">Sharpe</th>
                    <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colTradeCount')}</th>
                  </tr>
                </thead>
                <tbody>
                  {run.paramSensitivity.map((pt, idx) => (
                    <tr key={idx} className="border-b border-line/60">
                      <td className="py-1.5 text-ink">
                        {pt.label} <span className="text-[10px] text-ink-3">({pt.paramName})</span>
                      </td>
                      <td className="py-1.5 text-right text-ink-2">{pt.paramValue}</td>
                      <td className={`py-1.5 text-right ${pt.totalReturnPct >= 0 ? 'text-up' : 'text-down'}`}>{fmtSignedPct(pt.totalReturnPct)}</td>
                      <td className="py-1.5 text-right text-ink">{fmtNum(pt.sharpe)}</td>
                      <td className="py-1.5 text-right text-ink-3">{pt.tradeCount}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Trade Ledger & Symbol Attribution */}
      {tab === 'trades' && (
        <div className="space-y-3">
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.symbolBreakTitle')}</div>
            <div className="overflow-x-auto">
              <table className="w-full text-[12px] border-collapse font-code tabular-nums">
                <thead>
                  <tr className="border-b border-line text-left text-[11px] text-ink-3">
                    <th className="py-1 pr-2 font-normal">{t('strategyBuilder.results.colSymbol')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colTradeCount')}</th>
                    <th className="py-1 pr-2 font-normal text-right">Win%</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colNetPnl')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colContrib')}</th>
                    <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.results.colFee')}</th>
                    <th className="py-1 font-normal text-right">{t('strategyBuilder.results.colFund')}</th>
                  </tr>
                </thead>
                <tbody>
                  {run.symbolBreakdown.map(sb => (
                    <tr key={sb.symbol} className="border-b border-line/60">
                      <td className="py-1.5 pr-2 font-medium text-ink">{sb.symbol}</td>
                      <td className="py-1.5 pr-2 text-right text-ink-2">{sb.tradeCount}</td>
                      <td className="py-1.5 pr-2 text-right text-ink-2">{sb.winRatePct.toFixed(1)}%</td>
                      <td className={`py-1.5 pr-2 text-right ${sb.netPnlUsdt >= 0 ? 'text-up' : 'text-down'}`}>
                        {sb.netPnlUsdt >= 0 ? '+' : ''}
                        {sb.netPnlUsdt.toFixed(2)}
                      </td>
                      <td className={`py-1.5 pr-2 text-right ${sb.returnContributionPct >= 0 ? 'text-up' : 'text-down'}`}>
                        {fmtSignedPct(sb.returnContributionPct)}
                      </td>
                      <td className="py-1.5 pr-2 text-right text-ink-3">{sb.feeUsdt.toFixed(2)}</td>
                      <td className="py-1.5 text-right text-ink-3">{sb.fundingUsdt.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.tradesTitle')}</div>
            {run.trades.length === 0 ? (
              <p className="text-[12px] text-ink-3">{t('strategyBuilder.results.noTrades')}</p>
            ) : (
              <div className="overflow-x-auto max-h-[340px]">
                <table className="w-full text-[11px] border-collapse font-code tabular-nums">
                  <thead className="sticky top-0 bg-surface">
                    <tr className="border-b border-line text-left text-ink-3">
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.results.colSymbol')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.results.colSide')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.results.colEntry')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.results.colExit')}</th>
                      <th className="py-1.5 pr-2 font-normal text-right">{t('strategyBuilder.results.colHold')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.results.colReason')}</th>
                      <th className="py-1.5 pr-2 font-normal text-right">{t('strategyBuilder.results.colFund')}</th>
                      <th className="py-1.5 pr-2 font-normal text-right">{t('strategyBuilder.results.colTradeRet')}</th>
                      <th className="py-1.5 font-normal text-right">{t('strategyBuilder.results.colNetPnl')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {run.trades.slice(0, 120).map(tr => (
                      <tr key={tr.id} className="border-b border-line/50">
                        <td className="py-1 pr-2 text-ink">{tr.symbol}</td>
                        <td className={`py-1 pr-2 font-medium ${tr.side === 'LONG' ? 'text-up' : 'text-down'}`}>{tr.side}</td>
                        <td className="py-1 pr-2 text-ink-2">
                          {fmtTsShort(tr.entryTime)} @ {tr.entryPrice.toFixed(tr.entryPrice > 100 ? 2 : 4)}
                        </td>
                        <td className="py-1 pr-2 text-ink-2">
                          {fmtTsShort(tr.exitTime)} @ {tr.exitPrice.toFixed(tr.exitPrice > 100 ? 2 : 4)}
                        </td>
                        <td className="py-1 pr-2 text-right text-ink-3">{tr.holdingBars}</td>
                        <td className="py-1 pr-2 text-ink-2">{tr.exitReason}</td>
                        <td className={`py-1 pr-2 text-right ${tr.fundingUsdt >= 0 ? 'text-up' : 'text-down'}`}>
                          {tr.fundingUsdt >= 0 ? '+' : ''}
                          {tr.fundingUsdt.toFixed(2)}
                        </td>
                        <td className={`py-1 pr-2 text-right ${tr.returnPct >= 0 ? 'text-up' : 'text-down'}`}>
                          {fmtSignedPct(tr.returnPct)}
                        </td>
                        <td className={`py-1 text-right ${tr.netPnlUsdt >= 0 ? 'text-up' : 'text-down'}`}>
                          {tr.netPnlUsdt >= 0 ? '+' : ''}
                          {tr.netPnlUsdt.toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: Evidence-Grounded Diagnosis & Targeted Iteration */}
      {tab === 'diagnosis' && (
        <div className="space-y-3">
          {!diagnosis ? (
            <div className="border border-line bg-surface p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="text-[12px] text-ink-2">
                {t('strategyBuilder.results.diagOverall')} — {run.runId}
              </div>
              <button
                type="button"
                disabled={diagnosing}
                onClick={() => onRequestDiagnosis(run)}
                className="sf-btn sf-btn-action whitespace-nowrap"
              >
                <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{diagnosing ? t('strategyBuilder.results.diagLoading') : t('strategyBuilder.results.diagBtn')}</span>
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="border border-line bg-surface p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-[12px] font-semibold text-ink">{t('strategyBuilder.results.diagOverall')}</div>
                  <span className="text-[11px] font-code text-ink-3">
                    {diagnosis.parserMode} {diagnosis.llmModel ? `(${diagnosis.llmModel})` : ''}
                  </span>
                </div>
                <p className="text-[13px] text-ink leading-relaxed">{diagnosis.overallAssessmentZh}</p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div className="border border-line bg-surface p-3 space-y-1.5">
                  <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.diagFindings')}</div>
                  <ul className="space-y-1 text-[12px] text-ink-2 list-disc pl-4">
                    {diagnosis.keyFindingsZh.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>

                <div className="border border-line bg-surface p-3 space-y-1.5">
                  <div className="text-[12px] font-medium text-down">{t('strategyBuilder.results.diagRisks')}</div>
                  <ul className="space-y-1 text-[12px] text-ink-2 list-disc pl-4">
                    {diagnosis.overfittingRisksZh.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="border border-line bg-surface p-3 space-y-2">
                <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.diagSuggestions')}</div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {diagnosis.suggestions.map(s => (
                    <div key={s.id} className="border border-line bg-paper p-2.5 flex flex-col justify-between gap-2">
                      <div className="space-y-1">
                        <div className="text-[12px] font-semibold text-ink">{s.titleZh}</div>
                        <p className="text-[11px] text-ink-2">{s.hypothesisZh}</p>
                        <p className="text-[11px] font-code text-ink-3">{s.evidenceZh}</p>
                      </div>
                      <button
                        type="button"
                        disabled={applyingSuggestionId !== null}
                        onClick={() => onApplySuggestion(s.id, s.instruction)}
                        className="sf-btn sf-btn-sm sf-btn-action self-start whitespace-nowrap"
                      >
                        <Wrench className="w-3 h-3" aria-hidden="true" />
                        <span>
                          {applyingSuggestionId === s.id
                            ? t('strategyBuilder.results.applyingSuggestion')
                            : t('strategyBuilder.results.applySuggestion')}
                        </span>
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="text-[11px] text-ink-3 border-t border-line pt-2">
                <strong>{t('strategyBuilder.results.diagCaveat')}:</strong> {diagnosis.caveatZh}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
