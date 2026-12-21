import React, { useCallback, useEffect, useState } from 'react';
import { Lock, RefreshCw } from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  fetchValidationSuite,
  type ValidationApiResponse,
  type WalkForwardFold,
} from '../../utils/multifactorApi';
import { correlationTint } from '../../utils/factorViews';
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

const LogitHistogramSvg: React.FC<{ bins: Array<{ binLabel: string; count: number }> }> = ({ bins }) => {
  if (!bins.length) return null;
  const maxC = Math.max(1, ...bins.map(b => b.count));
  const W = 460;
  const H = 148;
  const padL = 24;
  const padB = 28;
  const plotW = W - padL - 16;
  const plotH = H - padB - 18;
  const barW = Math.max(18, plotW / bins.length - 8);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[148px] border border-line bg-canvas" role="img" aria-label="CSCV-PBO logit distribution">
      {bins.map((b, i) => {
        const h = (b.count / maxC) * plotH;
        const x = padL + i * (plotW / bins.length) + 4;
        const y = 16 + (plotH - h);
        const isOverfit = b.binLabel.startsWith('<') || b.binLabel.startsWith('-');
        return (
          <g key={b.binLabel}>
            <rect
              x={x}
              y={y}
              width={barW}
              height={Math.max(1.5, h)}
              fill={isOverfit ? 'var(--color-down, #dc2626)' : 'var(--color-tide, #2563eb)'}
              opacity="0.82"
            />
            <text x={x + barW / 2} y={y - 3} textAnchor="middle" fontSize="10" fill="var(--color-ink-2)" className={mono}>
              {b.count}
            </text>
            <text x={x + barW / 2} y={H - 8} textAnchor="middle" fontSize="9.5" fill="var(--color-ink-4)" className={mono}>
              {b.binLabel}
            </text>
          </g>
        );
      })}
    </svg>
  );
};

const WalkForwardTable: React.FC<{ folds: WalkForwardFold[] }> = ({ folds }) => {
  const { t } = useI18n();
  return (
    <div className="sf-table-scroll">
      <table className="sf-table text-[12px]">
        <thead>
          <tr>
            <th>{t('multifactor.m4a.colFold')}</th>
            <th>{t('multifactor.m4a.colTrainWindow')}</th>
            <th>{t('multifactor.m4a.colTestWindow')}</th>
            <th>{t('multifactor.m4a.colSelected')}</th>
            <th className="num">{t('multifactor.m4a.colTrainSharpe')}</th>
            <th className="num">{t('multifactor.m4a.colTestSharpe')}</th>
            <th className="num">{t('multifactor.m4a.colTestRet')}</th>
          </tr>
        </thead>
        <tbody>
          {folds.map(f => (
            <tr key={f.foldIndex}>
              <td className={mono}>#{f.foldIndex}</td>
              <td className={`${mono} text-ink-3 whitespace-nowrap`}>{f.trainStart} → {f.trainEnd}</td>
              <td className={`${mono} text-ink-3 whitespace-nowrap`}>{f.testStart} → {f.testEnd}</td>
              <td className="font-code text-[11px] text-ink">{f.selectedStrategyId}</td>
              <td className={`num ${mono} ${toneOf(f.trainSharpe)}`}>{f.trainSharpe !== null ? f.trainSharpe.toFixed(2) : '--'}</td>
              <td className={`num ${mono} font-semibold ${toneOf(f.testSharpe)}`}>{f.testSharpe !== null ? f.testSharpe.toFixed(2) : '--'}</td>
              <td className={`num ${mono} whitespace-nowrap`}>
                <span className={toneOf(f.testReturnPct)}>{fmtSigned(f.testReturnPct, 1)}%</span>
                <span className="text-down"> / -{f.testMaxDrawdownPct.toFixed(1)}%</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export const ValidationSuiteSection: React.FC = () => {
  const { t } = useI18n();
  const [data, setData] = useState<ValidationApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchValidationSuite();
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const v = data?.validation;
  const draft = data?.preregistrationDraft;

  return (
    <Panel
      title={t('multifactor.m4a.suiteTitle')}
      meta={t('multifactor.m4a.suiteMeta')}
      badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
      actions={
        <button type="button" onClick={() => void loadData()} disabled={loading} className="sf-btn sf-btn-secondary sf-btn-sm">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          <span>{t('common.research.reload')}</span>
        </button>
      }
    >
      {error && <div className="sf-notice mb-4" data-tone="down">{error}</div>}
      {!v && !loading && <p className="sf-empty">M4-A validation artifact unavailable.</p>}

      {v && (
        <div className="space-y-6">
          <Readout label={t('multifactor.m4a.suiteTitle')}>
            <ReadoutItem
              lead
              label={t('multifactor.m4a.kpiVerdict')}
              value={v.overallM4aVerdict}
              tone={v.overallM4aVerdict === 'PASS_WITH_CONDITIONS_EXPLORATORY' ? 'warn' : 'down'}
            />
            <ReadoutItem
              label={t('multifactor.m4a.kpiPbo')}
              value={v.cscvPbo.pbo !== null ? `${(v.cscvPbo.pbo * 100).toFixed(1)}%` : '--'}
              tone={v.cscvPbo.pbo !== null && v.cscvPbo.pbo < 0.25 ? 'up' : 'warn'}
              note={t('multifactor.m4a.kpiPboNote', {
                m: v.cscvPbo.numStrategies,
                t: v.cscvPbo.commonDays,
                c: v.cscvPbo.numCombinations,
              })}
            />
            <ReadoutItem
              label={t('multifactor.m4a.kpiFixedWf')}
              value={v.walkForward.fixedParamRollingEvaluation.combinedOosSharpe?.toFixed(3) ?? '--'}
              tone="up"
              note={`${fmtSigned(v.walkForward.fixedParamRollingEvaluation.combinedOosReturnPct, 1)}% OOS`}
            />
            <ReadoutItem
              label={t('multifactor.m4a.kpiNestedWf')}
              value={v.walkForward.inFoldReestimatedWalkForward.combinedOosSharpe?.toFixed(3) ?? '--'}
              note={`Mean fold SR ${v.walkForward.inFoldReestimatedWalkForward.meanTestSharpe?.toFixed(2) ?? '--'}`}
            />
            <ReadoutItem
              label={t('multifactor.m4a.kpiHoldout', { date: v.holdoutIntegrity.prospectiveHoldoutLockUtc.slice(0, 10) })}
              value={t('multifactor.m4a.holdoutUntouched')}
              tone="up"
              note={`Max data: ${v.holdoutIntegrity.maxObservedDataDate ?? '--'}`}
            />
          </Readout>

          {/* Two Walk-Forward protocols strictly separated */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <div className="space-y-2 min-w-0">
              <p className="sf-subhead">{t('multifactor.m4a.wfFixedTitle')}</p>
              <p className="text-xs text-ink-3">{t('multifactor.m4a.wfFixedNote')}</p>
              <WalkForwardTable folds={v.walkForward.fixedParamRollingEvaluation.folds} />
            </div>
            <div className="space-y-2 min-w-0">
              <p className="sf-subhead">{t('multifactor.m4a.wfNestedTitle')}</p>
              <p className="text-xs text-ink-3">
                {t('multifactor.m4a.wfNestedNote', { purge: v.walkForward.purgeDays, embargo: v.walkForward.embargoDays })}
              </p>
              <WalkForwardTable folds={v.walkForward.inFoldReestimatedWalkForward.folds} />
            </div>
          </div>

          {/* M4-R Walk-Forward Discrepancy Diagnosis & Full 4.9y 1D Market-Neutral Audit */}
          {v.walkForwardDiagnostics && (
            <div className="border border-line bg-canvas p-3 space-y-2.5 text-xs">
              <p className="sf-subhead">{t('multifactor.m4a.wfDiagTitle')}</p>
              <p className="text-ink-3 leading-relaxed">{v.walkForwardDiagnostics.discrepancyDiagnosis}</p>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-px bg-line border border-line">
                {[
                  v.walkForwardDiagnostics.full49y1dFixedParam,
                  v.walkForwardDiagnostics.full49y1dInFold,
                  v.walkForwardDiagnostics.marketNeutralPool49y1dInFold,
                ].map(b => (
                  <div key={b.label} className="bg-surface p-2.5 space-y-1">
                    <div className="font-medium text-ink">{b.label}</div>
                    <div className={`${mono} text-[11px] text-ink-3`}>
                      {b.windowStart ?? '--'} → {b.windowEnd ?? '--'} ({b.commonDays}d · {b.folds.length} folds)
                    </div>
                    <div className={`${mono} font-semibold ${toneOf(b.postSwitchCombinedOosSharpe)}`}>
                      OOS SR {b.combinedOosSharpe?.toFixed(3) ?? '--'} · Post-Switch {b.postSwitchCombinedOosSharpe?.toFixed(3) ?? '--'}
                    </div>
                    <div className={`${mono} text-[11px] text-ink-4`}>
                      Ret {fmtSigned(b.postSwitchCombinedOosReturnPct, 1)}% · Switches {b.strategySwitchCount} (-{b.switchingCostTotalPct.toFixed(2)}%)
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Exact CSCV-PBO & DSR */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 pt-4 border-t border-line">
            <div className="space-y-2 min-w-0">
              <p className="sf-subhead">{t('multifactor.m4a.pboTitle')}</p>
              <p className={`text-xs text-ink-3 ${mono}`}>
                {t('multifactor.m4a.pboStats', {
                  pbo: v.cscvPbo.pbo !== null ? (v.cscvPbo.pbo * 100).toFixed(1) : '--',
                  rank: v.cscvPbo.meanOosRankPct !== null ? v.cscvPbo.meanOosRankPct.toFixed(1) : '--',
                  loss: v.cscvPbo.oosLossProb !== null ? (v.cscvPbo.oosLossProb * 100).toFixed(1) : '--',
                  corr: v.cscvPbo.isVsOosSharpeCorrelation !== null ? v.cscvPbo.isVsOosSharpeCorrelation.toFixed(2) : '--',
                })}
              </p>
              <LogitHistogramSvg bins={v.cscvPbo.logitBins} />
              {v.cscvPboDiagnostics && (
                <div className="border border-line bg-canvas p-2.5 space-y-2 text-[11px]">
                  <div className="font-semibold text-ink">{t('multifactor.m4a.pboDiagTitle')}</div>
                  <div className="grid grid-cols-2 gap-px bg-line border border-line">
                    {(
                      [
                        [t('multifactor.m4a.pboDiagPrimary'), v.cscvPbo],
                        [t('multifactor.m4a.pboDiagFull1d'), v.cscvPboDiagnostics.full1d49y],
                        [t('multifactor.m4a.pboDiagComp3y'), v.cscvPboDiagnostics.competitiveSubset3y],
                        [t('multifactor.m4a.pboDiagComp1d'), v.cscvPboDiagnostics.competitiveSubset1d49y],
                      ] as const
                    ).map(([lbl, item]) => (
                      <div key={lbl} className="bg-surface p-2">
                        <div className="text-ink-4">{lbl}</div>
                        <div className={`${mono} font-semibold text-ink mt-0.5`}>
                          PBO {item.pbo !== null ? `${(item.pbo * 100).toFixed(1)}%` : '--'}
                        </div>
                        <div className={`${mono} text-ink-4`}>
                          M={item.numStrategies} · T={item.commonDays}d · Loss {item.oosLossProb !== null ? `${(item.oosLossProb * 100).toFixed(1)}%` : '--'}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="space-y-2 min-w-0">
              <p className="sf-subhead">{t('multifactor.m4a.dsrTitle')}</p>
              <p className="text-xs text-ink-3">
                {v.strategyTrialAccounting ? v.strategyTrialAccounting.separationNote : t('multifactor.m4a.dsrMeta')}
              </p>
              <div className="sf-table-scroll">
                <table className="sf-table text-[12px]">
                  <thead>
                    <tr>
                      <th>{t('multifactor.m4a.colDsrStrategy')}</th>
                      <th className="num">{t('multifactor.m4a.colDsrObs')}</th>
                      <th className="num">{t('multifactor.m4a.colDsrNeff')}</th>
                      <th className="num">{t('multifactor.m4a.colDsrN30')}</th>
                      <th className="num">{t('multifactor.m4a.colDsrN60')}</th>
                      <th className="num">{t('multifactor.m4a.colDsrMulti')}</th>
                      <th>{t('multifactor.m4a.colDsrGate')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.dsrTable.slice(0, 7).map(d => (
                      <tr key={d.strategyId}>
                        <td className="font-code text-[11px] text-ink">{d.strategyId}</td>
                        <td className={`num ${mono} ${toneOf(d.observedSharpe)}`}>{d.observedSharpe?.toFixed(3) ?? '--'}</td>
                        <td className={`num ${mono}`}>{d.dsrAtNEffStrat?.toFixed(4) ?? '--'}</td>
                        <td className={`num ${mono}`}>{d.dsrAtRecordedTrials?.toFixed(4) ?? '--'}</td>
                        <td className={`num ${mono} text-ink-3`}>{d.dsrAtConservativeTrials?.toFixed(4) ?? '--'}</td>
                        <td className={`num ${mono} text-ink-4`}>{d.dsrAtMultiStageTrials?.toFixed(4) ?? '--'}</td>
                        <td>
                          <Tag tone={d.passesDsr95 ? 'up' : 'warn'}>{d.passesDsr95 ? 'PASS' : 'BELOW_0.95'}</Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Stress Matrices */}
          <div className="pt-4 border-t border-line space-y-3">
            <p className="sf-subhead">{t('multifactor.m4a.stressTitle')}</p>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="border border-line bg-canvas p-3">
                <div className="text-xs font-semibold text-ink mb-2">{t('multifactor.m4a.stressCost')}</div>
                <table className="sf-table text-[12px]">
                  <thead>
                    <tr>
                      <th>Cost</th>
                      <th className="num">CAGR</th>
                      <th className="num">Sharpe</th>
                      <th className="num">OOS SR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.stabilityAndStress.costStress.map(c => (
                      <tr key={c.strategyId}>
                        <td className={mono}>{c.costBpsRoundTrip} bps</td>
                        <td className={`num ${mono} ${toneOf(c.cagrPct)}`}>{fmtSigned(c.cagrPct, 1)}%</td>
                        <td className={`num ${mono}`}>{c.sharpe?.toFixed(3) ?? '--'}</td>
                        <td className={`num ${mono}`}>{c.internalOosSharpe?.toFixed(2) ?? '--'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="border border-line bg-canvas p-3">
                <div className="text-xs font-semibold text-ink mb-2">{t('multifactor.m4a.stressDelay')}</div>
                <table className="sf-table text-[12px]">
                  <thead>
                    <tr>
                      <th>Delay</th>
                      <th className="num">CAGR</th>
                      <th className="num">Sharpe</th>
                      <th className="num">OOS SR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.stabilityAndStress.executionDelayStress.map(d => (
                      <tr key={d.strategyId}>
                        <td className={mono}>+{d.executionDelayBars - 1} bar</td>
                        <td className={`num ${mono} ${toneOf(d.cagrPct)}`}>{fmtSigned(d.cagrPct, 1)}%</td>
                        <td className={`num ${mono}`}>{d.sharpe?.toFixed(3) ?? '--'}</td>
                        <td className={`num ${mono}`}>{d.internalOosSharpe?.toFixed(2) ?? '--'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="border border-line bg-canvas p-3">
                <div className="text-xs font-semibold text-ink mb-2">{t('multifactor.m4a.stressConstruction')}</div>
                <table className="sf-table text-[12px]">
                  <thead>
                    <tr>
                      <th>Mode</th>
                      <th className="num">CAGR</th>
                      <th className="num">Sharpe</th>
                      <th className="num">MaxDD</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.stabilityAndStress.constructionComparison.map(c => (
                      <tr key={c.strategyId}>
                        <td className="font-code text-[11px]">{c.construction}</td>
                        <td className={`num ${mono} ${toneOf(c.cagrPct)}`}>{fmtSigned(c.cagrPct, 1)}%</td>
                        <td className={`num ${mono}`}>{c.sharpe?.toFixed(2) ?? '--'}</td>
                        <td className={`num ${mono} text-down`}>-{c.maxDrawdownPct.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Correlation Matrix + S1/S2/S4 Deferred Adapter + Power Analysis */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 pt-4 border-t border-line">
            <div className="space-y-2 min-w-0">
              <p className="sf-subhead">{t('multifactor.m4a.corrTitle')}</p>
              <div className="sf-table-scroll">
                <table className="sf-table text-[11px]">
                  <thead>
                    <tr>
                      <th />
                      {v.correlationMatrix.labels.map(lbl => (
                        <th key={lbl} className="text-center font-code">{lbl}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {v.correlationMatrix.matrix.map((row, i) => (
                      <tr key={v.correlationMatrix.labels[i]}>
                        <th scope="row" className="text-left font-code text-ink-3 whitespace-nowrap">{v.correlationMatrix.labels[i]}</th>
                        {row.map((val, j) => (
                          <td
                            key={j}
                            className={`text-center ${mono} ${i === j ? 'bg-inset font-semibold' : ''}`}
                            style={i === j ? undefined : { background: correlationTint(val) ?? undefined }}
                          >
                            {val !== null ? val.toFixed(2) : '--'}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="space-y-4 min-w-0">
              <div className="border border-line bg-canvas p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="sf-subhead">{t('multifactor.m4a.s1s2s4Title')}</p>
                  <Tag tone="warn">{t('multifactor.m4a.s1s2s4Deferred')}</Tag>
                </div>
                <p className="text-xs text-ink-3">{v.incrementalityVsExistingStrategies.reason}</p>
                <div className="divide-y divide-line text-xs">
                  {v.incrementalityVsExistingStrategies.expectedHostStrategies.map(s => (
                    <div key={s.strategyCode} className="py-1.5 flex items-center justify-between gap-2">
                      <span className="font-code font-semibold text-ink">{s.strategyCode}</span>
                      <span className="font-code text-ink-4 text-[11px]">{s.status}</span>
                      <span className={mono}>corr: -- · ΔSR: --</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="border border-line bg-canvas p-3 space-y-2">
                <p className="sf-subhead">{t('multifactor.m4a.powerTitle')}</p>
                <table className="sf-table text-[12px]">
                  <thead>
                    <tr>
                      <th className="num">{t('multifactor.m4a.colTrueSharpe')}</th>
                      <th className="num">{t('multifactor.m4a.colReqYears')}</th>
                      <th className="num">{t('multifactor.m4a.colReqWeeks')}</th>
                      <th className="num">{t('multifactor.m4a.colPower12m')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.powerAnalysis.requiredYearsByTrueSharpe.map(p => (
                      <tr key={p.assumedTrueSharpe}>
                        <td className={`num ${mono}`}>{p.assumedTrueSharpe.toFixed(2)}</td>
                        <td className={`num ${mono}`}>{p.requiredYears.toFixed(1)}y</td>
                        <td className={`num ${mono}`}>{p.requiredWeeklyRebalances}</td>
                        <td className={`num ${mono}`}>{p.powerIn12MonthsPct.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Pre-Registration Holdout Draft Lock */}
          {draft && (
            <div className="border border-line bg-canvas p-3.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <Lock className="w-3.5 h-3.5 text-tide" aria-hidden="true" />
                  <span>{t('multifactor.m4a.preregTitle')}</span>
                </div>
                <Tag tone="tide">{t('multifactor.m4a.preregLockBadge')}</Tag>
              </div>
              <pre className="text-[11px] font-code text-ink-2 overflow-auto max-h-48 p-2.5 bg-surface border border-line">
                {JSON.stringify(draft, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
};
