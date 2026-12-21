import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ExternalLink, Play, RefreshCw } from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  fetchPortfolioSuite,
  runCustomPortfolioBacktest,
  type M3PortfolioSuiteReport,
  type PortfolioBacktestResult,
} from '../../utils/multifactorApi';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';

const mono = 'font-code tabular-nums';

function fmtSigned(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}`;
}

function fmtUsd(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const sign = v > 0 ? '+' : v < 0 ? '-' : '';
  return `${sign}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
}

function toneOf(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return 'text-ink-3';
  return v > 0 ? 'text-up' : 'text-down';
}

function verdictTone(v: PortfolioBacktestResult['verdict']): 'up' | 'warn' | 'down' | 'neutral' {
  if (v === 'CANDIDATE_PASS_EXPLORATORY') return 'up';
  if (v === 'MARGINAL_EXPLORATORY') return 'warn';
  if (v === 'CANDIDATE_FAIL') return 'down';
  return 'neutral';
}

const EquityAndFundingSvg: React.FC<{ result: PortfolioBacktestResult }> = ({ result }) => {
  const pts = result.equityCurve ?? [];
  if (pts.length < 2) return null;
  const W = 760;
  const H = 220;
  const padL = 58;
  const padR = 54;
  const padT = 16;
  const padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const eqMin = Math.min(80_000, ...pts.map(p => p.equity));
  const eqMax = Math.max(115_000, ...pts.map(p => p.equity));
  const eqSpan = Math.max(1000, eqMax - eqMin);

  const fMin = Math.min(0, ...pts.map(p => p.cumFundingUsd));
  const fMax = Math.max(5_000, ...pts.map(p => p.cumFundingUsd));
  const fSpan = Math.max(500, fMax - fMin);

  const xAt = (i: number) => padL + (i / (pts.length - 1)) * plotW;
  const yEq = (v: number) => padT + (1 - (v - eqMin) / eqSpan) * plotH;
  const yFund = (v: number) => padT + (1 - (v - fMin) / fSpan) * plotH;

  const eqPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yEq(p.equity).toFixed(1)}`).join(' ');
  const fundPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yFund(p.cumFundingUsd).toFixed(1)}`).join(' ');
  const base100Y = yEq(100_000);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[220px] border border-line bg-canvas" role="img" aria-label="Portfolio equity and cumulative funding chart">
      <line x1={padL} x2={W - padR} y1={base100Y} y2={base100Y} stroke="var(--color-line-strong, #cbd5e1)" strokeDasharray="3 3" />
      <text x={padL - 6} y={padT + 4} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>
        ${Math.round(eqMax / 1000)}k
      </text>
      <text x={padL - 6} y={base100Y + 3} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>
        $100k
      </text>
      <text x={padL - 6} y={H - padB + 3} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>
        ${Math.round(eqMin / 1000)}k
      </text>
      <text x={W - padR + 6} y={padT + 4} textAnchor="start" fontSize="10" fill="var(--color-up, #16a34a)" className={mono}>
        +${Math.round(fMax / 1000)}k
      </text>
      <text x={W - padR + 6} y={H - padB + 3} textAnchor="start" fontSize="10" fill="var(--color-up, #16a34a)" className={mono}>
        ${Math.round(fMin / 1000)}k
      </text>
      <path d={fundPath} fill="none" stroke="var(--color-up, #16a34a)" strokeWidth="1.5" strokeDasharray="4 2" />
      <path d={eqPath} fill="none" stroke="var(--color-tide, #2563eb)" strokeWidth="2" />
      <text x={padL} y={H - 6} fontSize="10" fill="var(--color-ink-4)" className={mono}>{pts[0].ts.slice(0, 10)}</text>
      <text x={W - padR} y={H - 6} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{pts[pts.length - 1].ts.slice(0, 10)}</text>
    </svg>
  );
};

const MODEL_OPTIONS = [
  'CRYPTO_NATIVE_RISK_MGD',
  'CRYPTO_NATIVE_3F',
  'CAUSAL_ICIR_SHRINKAGE',
  'LOWDIN_ORTHO_BLEND',
  'DUAL_FLOW_CROWD',
  'SINGLE_CROWD_E02',
  'SINGLE_FLOW_E01',
  'ORIG_8F_APPROX',
];

export const PortfolioSuiteSection: React.FC = () => {
  const { t } = useI18n();
  const [suite, setSuite] = useState<M3PortfolioSuiteReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [familyFilter, setFamilyFilter] = useState<string>('ALL');
  const [selectedId, setSelectedId] = useState<string>('CAND_CS_MF_RMGD_BN_7D_IV');

  // Custom runner form state
  const [cModel, setCModel] = useState('CRYPTO_NATIVE_RISK_MGD');
  const [cInterval, setCInterval] = useState<'1d' | '4h'>('1d');
  const [cRebal, setCRebal] = useState(7);
  const [cConstruct, setCConstruct] = useState<'LONG_ONLY' | 'LONG_SHORT' | 'BETA_NEUTRAL' | 'VOL_TARGET'>('BETA_NEUTRAL');
  const [cWeight, setCWeight] = useState<'EQUAL_WEIGHT' | 'INVERSE_VOL' | 'RISK_BUDGET_F08'>('INVERSE_VOL');
  const [cCost, setCCost] = useState(24);
  const [cDelay, setCDelay] = useState(1);
  const [cBuffer, setCBuffer] = useState(0.06);
  const [runningCustom, setRunningCustom] = useState(false);
  const [customResult, setCustomResult] = useState<PortfolioBacktestResult | null>(null);

  const loadSuite = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchPortfolioSuite();
      setSuite(res.suite);
      if (res.suite && res.suite.results.length > 0 && !res.suite.results.some(r => r.strategyId === selectedId)) {
        setSelectedId(res.suite.topCandidateIds[0] ?? res.suite.results[0].strategyId);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadSuite();
  }, [loadSuite]);

  const allResults = useMemo(() => {
    const base = suite?.results ?? [];
    return customResult ? [customResult, ...base] : base;
  }, [suite, customResult]);

  const filteredResults = useMemo(() => {
    const list = familyFilter === 'ALL' ? allResults : allResults.filter(r => r.familyId === familyFilter);
    return [...list].sort((a, b) => (b.annualizedSharpe ?? -99) - (a.annualizedSharpe ?? -99));
  }, [allResults, familyFilter]);

  const selectedResult = useMemo(
    () => allResults.find(r => r.strategyId === selectedId) ?? filteredResults[0] ?? null,
    [allResults, filteredResults, selectedId],
  );

  const maxResidual = useMemo(() => {
    if (!suite || suite.results.length === 0) return null;
    return Math.max(...suite.results.map(r => Math.abs(r.attribution.accountingResidualUsd)));
  }, [suite]);

  const passedCount = useMemo(
    () => (suite?.results ?? []).filter(r => r.verdict === 'CANDIDATE_PASS_EXPLORATORY').length,
    [suite],
  );

  const handleRunCustom = async () => {
    setRunningCustom(true);
    setError(null);
    try {
      const res = await runCustomPortfolioBacktest({
        modelId: cModel,
        interval: cInterval,
        rebalanceDays: cRebal,
        construction: cConstruct,
        weighting: cWeight,
        costBpsRoundTrip: cCost,
        executionDelayBars: cDelay,
        turnoverBufferPct: cBuffer,
      });
      setCustomResult(res);
      setSelectedId(res.strategyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunningCustom(false);
    }
  };

  return (
    <div className="space-y-6">
      <Panel
        title={t('multifactor.m3.suiteTitle')}
        meta={t('multifactor.m3.suiteMeta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <a href="#/research/evidence" className="sf-btn sf-btn-secondary sf-btn-sm">
              <span>{t('multifactor.m3.openValidation')}</span>
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </a>
            <button type="button" onClick={() => void loadSuite()} disabled={loading} className="sf-btn sf-btn-secondary sf-btn-sm">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.research.reload')}</span>
            </button>
          </div>
        }
      >
        {error && <div className="sf-notice mb-3" data-tone="down">{error}</div>}

        <Readout label={t('multifactor.m3.suiteTitle')}>
          <ReadoutItem lead label={t('multifactor.m3.kpiTrials')} value={suite?.totalTrialsRecorded ?? '--'} />
          <ReadoutItem label={t('multifactor.m3.kpiPassed')} value={suite ? `${passedCount} / ${suite.results.length}` : '--'} tone="up" />
          <ReadoutItem
            label={t('multifactor.m3.kpiBtcBench')}
            value={suite ? `${fmtSigned(suite.benchmarks.btc.cagrPct, 1)}% / ${suite.benchmarks.btc.annualizedSharpe?.toFixed(2) ?? '--'}` : '--'}
            note={suite ? `MaxDD ${suite.benchmarks.btc.maxDrawdownPct.toFixed(1)}%` : undefined}
          />
          <ReadoutItem
            label={t('multifactor.m3.kpiEthBench')}
            value={suite ? `${fmtSigned(suite.benchmarks.eth.cagrPct, 1)}% / ${suite.benchmarks.eth.annualizedSharpe?.toFixed(2) ?? '--'}` : '--'}
            note={suite ? `MaxDD ${suite.benchmarks.eth.maxDrawdownPct.toFixed(1)}%` : undefined}
          />
          <ReadoutItem
            label={t('multifactor.m3.kpiResidual')}
            value={maxResidual !== null ? `$${maxResidual.toFixed(4)}` : '--'}
            tone={maxResidual !== null && maxResidual < 0.01 ? 'up' : 'warn'}
          />
        </Readout>

        {/* Family summary cards */}
        {suite && suite.familySummary.length > 0 && (
          <div className="grid grid-cols-2 lg:grid-cols-6 gap-px bg-line border border-line my-4">
            {suite.familySummary.map(fam => {
              const active = familyFilter === fam.familyId;
              return (
                <button
                  key={fam.familyId}
                  type="button"
                  onClick={() => setFamilyFilter(active ? 'ALL' : fam.familyId)}
                  className={`p-3 text-left transition-colors cursor-pointer ${active ? 'bg-tide-soft' : 'bg-surface hover:bg-hover'}`}
                >
                  <div className="font-code text-[11px] font-semibold text-ink truncate">{fam.familyId}</div>
                  <div className={`text-sm font-semibold mt-1 ${mono} ${toneOf(fam.bestCagrPct)}`}>
                    {fmtSigned(fam.bestCagrPct, 1)}%
                  </div>
                  <div className={`text-[11px] text-ink-3 ${mono}`}>
                    SR {fam.bestSharpe !== null ? fam.bestSharpe.toFixed(2) : '--'} · {fam.passedCount}/{fam.variantsTested}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* Filter reset chip */}
        {familyFilter !== 'ALL' && (
          <div className="mb-3">
            <button type="button" onClick={() => setFamilyFilter('ALL')} className="sf-btn sf-btn-secondary sf-btn-sm">
              {t('multifactor.m3.familyFilterAll', { n: allResults.length })}
            </button>
          </div>
        )}

        {/* Full 30-strategy ledger table */}
        <div className="sf-table-scroll max-h-[420px] overflow-y-auto">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('multifactor.m3.colStrategy')}</th>
                <th>{t('multifactor.m3.colConfig')}</th>
                <th className="num">{t('multifactor.m3.colCagr')}</th>
                <th className="num">{t('multifactor.m3.colSharpe')}</th>
                <th className="num">{t('multifactor.m3.colMdd')}</th>
                <th className="num">{t('multifactor.m3.colPriceFund')}</th>
                <th className="num">{t('multifactor.m3.colCosts')}</th>
                <th className="num">{t('multifactor.m3.colDelist')}</th>
                <th>{t('multifactor.m3.colVerdict')}</th>
              </tr>
            </thead>
            <tbody>
              {filteredResults.map(r => {
                const isSel = selectedResult?.strategyId === r.strategyId;
                return (
                  <tr
                    key={r.strategyId}
                    data-current={isSel ? '' : undefined}
                    className="cursor-pointer hover:bg-hover"
                    onClick={() => setSelectedId(r.strategyId)}
                  >
                    <td>
                      <div className="font-code font-semibold text-ink">{r.strategyId}</div>
                      <div className="text-[11px] text-ink-4">{r.familyId} · {r.modelId}</div>
                    </td>
                    <td className="font-code text-[11px] text-ink-3 whitespace-nowrap">
                      {r.config.interval.toUpperCase()} · {r.config.construction} · {r.config.weighting} · {r.config.rebalanceDays}d
                      {r.config.costBpsRoundTrip !== 24 ? ` · ${r.config.costBpsRoundTrip}bp` : ''}
                      {r.config.executionDelayBars > 1 ? ` · +${r.config.executionDelayBars - 1}b` : ''}
                    </td>
                    <td className={`num ${mono} font-semibold ${toneOf(r.cagrPct)}`}>{fmtSigned(r.cagrPct, 2)}%</td>
                    <td className={`num ${mono} whitespace-nowrap`}>
                      <span className={toneOf(r.annualizedSharpe)}>{r.annualizedSharpe !== null ? r.annualizedSharpe.toFixed(3) : '--'}</span>
                      <span className="text-ink-4"> ({r.internalOosSplit.annualizedSharpe !== null ? r.internalOosSplit.annualizedSharpe.toFixed(2) : '--'})</span>
                    </td>
                    <td className={`num ${mono} text-down`}>-{r.maxDrawdownPct.toFixed(1)}%</td>
                    <td className={`num ${mono} whitespace-nowrap`}>
                      <span className={toneOf(r.attribution.pricePnlUsd)}>{fmtUsd(r.attribution.pricePnlUsd)}</span>
                      <span className="text-ink-4"> / </span>
                      <span className={toneOf(r.attribution.fundingPnlUsd)}>{fmtUsd(r.attribution.fundingPnlUsd)}</span>
                    </td>
                    <td className={`num ${mono} text-ink-3 whitespace-nowrap`}>
                      -${Math.round(r.attribution.feeSlippagePnlUsd).toLocaleString()} / -${Math.round(r.attribution.marketImpactPnlUsd).toLocaleString()}
                    </td>
                    <td className={`num ${mono} text-ink-3 whitespace-nowrap`}>
                      {r.delistedExitsCount} / ${Math.abs(r.attribution.accountingResidualUsd).toFixed(4)}
                    </td>
                    <td>
                      <Tag tone={verdictTone(r.verdict)}>{r.verdict}</Tag>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Selected strategy visualization & yearly/regime attribution */}
        {selectedResult && (
          <div className="mt-5 pt-4 border-t border-line space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="sf-subhead">
                  {t('multifactor.m3.chartTitle')} · <span className="font-code">{selectedResult.strategyId}</span>
                </p>
                <div className={`text-xs text-ink-3 mt-0.5 ${mono}`}>
                  Net: {fmtUsd(selectedResult.attribution.netPnlUsd)} = Price {fmtUsd(selectedResult.attribution.pricePnlUsd)} + Funding {fmtUsd(selectedResult.attribution.fundingPnlUsd)} − Fee/Slip ${Math.round(selectedResult.attribution.feeSlippagePnlUsd).toLocaleString()} − Impact ${Math.round(selectedResult.attribution.marketImpactPnlUsd).toLocaleString()} (Residual ${selectedResult.attribution.accountingResidualUsd.toFixed(4)})
                </div>
              </div>
              <div className={`text-xs ${mono} flex items-center gap-3`}>
                <span className="text-tide">■ {t('multifactor.m3.chartEquity')}</span>
                <span className="text-up">■ {t('multifactor.m3.chartCumFunding')}</span>
              </div>
            </div>

            <EquityAndFundingSvg result={selectedResult} />

            {/* M4-R Independent Double-Entry Ledger, Missing-Funding & Tail Audit */}
            {(selectedResult.tailAndBetaAudit || selectedResult.attribution.missingFundingAudit || suite?.simpleVsComplexComparison) && (
              <div className="border border-line bg-canvas p-3 space-y-2.5 text-xs">
                <div className="font-semibold text-ink">{t('multifactor.m3.auditLedgerTitle')}</div>
                <div className="grid grid-cols-2 lg:grid-cols-5 gap-px bg-line border border-line">
                  <div className="bg-surface p-2.5">
                    <div className="text-ink-4">{t('multifactor.m3.auditCashLedger')}</div>
                    <div className={`${mono} font-semibold text-up mt-0.5`}>
                      ${Math.abs(selectedResult.attribution.independentLedgerResidualUsd ?? selectedResult.attribution.accountingResidualUsd).toFixed(4)}
                    </div>
                  </div>
                  <div className="bg-surface p-2.5">
                    <div className="text-ink-4">{t('multifactor.m3.auditMarginLiq')}</div>
                    <div className={`${mono} font-semibold text-ink mt-0.5`}>
                      {selectedResult.attribution.maxMarginUtilizationPct !== undefined
                        ? `${selectedResult.attribution.maxMarginUtilizationPct.toFixed(1)}%`
                        : '--'}
                      {' / '}
                      {selectedResult.attribution.liquidationEventsCount ?? 0}
                    </div>
                  </div>
                  <div className="bg-surface p-2.5">
                    <div className="text-ink-4">{t('multifactor.m3.auditMissingFund')}</div>
                    <div className={`${mono} font-semibold text-ink mt-0.5`}>
                      {selectedResult.attribution.missingFundingAudit
                        ? `${selectedResult.attribution.missingFundingAudit.missingFundingPosBarSharePct.toFixed(2)}% / ${fmtUsd(-selectedResult.attribution.missingFundingAudit.conservativeStress5bpsPerDayUsd)}`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-surface p-2.5">
                    <div className="text-ink-4">{t('multifactor.m3.auditTop1Tail')}</div>
                    <div className={`${mono} font-semibold text-ink mt-0.5`}>
                      {selectedResult.tailAndBetaAudit?.top1DayReturnPct !== null && selectedResult.tailAndBetaAudit?.top1DayReturnPct !== undefined
                        ? `${fmtSigned(selectedResult.tailAndBetaAudit.top1DayReturnPct, 1)}% (${selectedResult.tailAndBetaAudit.top1DayDate ?? '--'})`
                        : '--'}
                      {' · ex '}
                      {selectedResult.tailAndBetaAudit?.exTop1DaySharpe?.toFixed(2) ?? '--'}
                    </div>
                  </div>
                  <div className="bg-surface p-2.5">
                    <div className="text-ink-4">{t('multifactor.m3.auditBetaDyn')}</div>
                    <div className={`${mono} font-semibold text-ink mt-0.5`}>
                      {selectedResult.tailAndBetaAudit?.maxAbsRolling60dBtcBeta !== null && selectedResult.tailAndBetaAudit?.maxAbsRolling60dBtcBeta !== undefined
                        ? selectedResult.tailAndBetaAudit.maxAbsRolling60dBtcBeta.toFixed(2)
                        : '--'}
                    </div>
                  </div>
                </div>
                {suite?.simpleVsComplexComparison && (
                  <div className="text-[11px] text-ink-3 font-code">
                    <span className="font-semibold text-ink mr-1.5">{t('multifactor.m3.simpleVsComplexTitle')}:</span>
                    {suite.simpleVsComplexComparison.simpleBaselineId} (SR {suite.simpleVsComplexComparison.simpleSharpe?.toFixed(2) ?? '--'} / MaxDD -{suite.simpleVsComplexComparison.simpleMaxDdPct.toFixed(1)}%)
                    {' · '}
                    {(
                      suite.simpleVsComplexComparison.comparisons.find(c => c.complexStrategyId === selectedResult.strategyId) ??
                      suite.simpleVsComplexComparison.comparisons[0]
                    )?.note ?? ''}
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div>
                <p className="sf-subhead mb-2">{t('multifactor.m3.yearlyTitle')}</p>
                <div className="sf-table-scroll">
                  <table className="sf-table text-[12px]">
                    <thead>
                      <tr>
                        <th>Year</th>
                        <th className="num">Return</th>
                        <th className="num">Sharpe</th>
                        <th className="num">MaxDD</th>
                        <th className="num">Funding</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedResult.byYear.map(y => (
                        <tr key={y.year}>
                          <td className={mono}>{y.year}</td>
                          <td className={`num ${mono} ${toneOf(y.returnPct)}`}>{fmtSigned(y.returnPct, 1)}%</td>
                          <td className={`num ${mono} ${toneOf(y.annualizedSharpe)}`}>{y.annualizedSharpe !== null ? y.annualizedSharpe.toFixed(2) : '--'}</td>
                          <td className={`num ${mono} text-down`}>-{y.maxDrawdownPct.toFixed(1)}%</td>
                          <td className={`num ${mono} ${toneOf(y.fundingPnlUsd)}`}>{fmtUsd(y.fundingPnlUsd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div>
                <p className="sf-subhead mb-2">{t('multifactor.m3.regimeTitle')}</p>
                <div className="sf-table-scroll">
                  <table className="sf-table text-[12px]">
                    <thead>
                      <tr>
                        <th>Regime</th>
                        <th className="num">Bars</th>
                        <th className="num">Return</th>
                        <th className="num">Sharpe</th>
                        <th className="num">Net PnL</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedResult.byRegime.map(rg => (
                        <tr key={rg.regime}>
                          <td className={mono}>{rg.regime}</td>
                          <td className={`num ${mono}`}>{rg.bars}</td>
                          <td className={`num ${mono} ${toneOf(rg.totalReturnPct)}`}>{fmtSigned(rg.totalReturnPct, 1)}%</td>
                          <td className={`num ${mono} ${toneOf(rg.annualizedSharpe)}`}>{rg.annualizedSharpe !== null ? rg.annualizedSharpe.toFixed(2) : '--'}</td>
                          <td className={`num ${mono} ${toneOf(rg.netPnlUsd)}`}>{fmtUsd(rg.netPnlUsd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        )}
      </Panel>

      {/* Interactive Custom Portfolio Runner */}
      <Panel
        title={t('multifactor.m3.customRunnerTitle')}
        meta={t('multifactor.m3.customRunnerMeta')}
        badge={customResult ? <Tag tone="tide">{t('multifactor.m3.customResultBadge')}</Tag> : undefined}
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldModel')}</span>
            <select value={cModel} onChange={e => setCModel(e.target.value)} className="sf-field w-full text-xs">
              {MODEL_OPTIONS.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldInterval')}</span>
            <select value={cInterval} onChange={e => setCInterval(e.target.value as '1d' | '4h')} className="sf-field w-full text-xs">
              <option value="1d">1D</option>
              <option value="4h">4H</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldConstruction')}</span>
            <select value={cConstruct} onChange={e => setCConstruct(e.target.value as typeof cConstruct)} className="sf-field w-full text-xs">
              <option value="BETA_NEUTRAL">BETA_NEUTRAL</option>
              <option value="LONG_SHORT">LONG_SHORT</option>
              <option value="VOL_TARGET">VOL_TARGET</option>
              <option value="LONG_ONLY">LONG_ONLY</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldWeighting')}</span>
            <select value={cWeight} onChange={e => setCWeight(e.target.value as typeof cWeight)} className="sf-field w-full text-xs">
              <option value="INVERSE_VOL">INVERSE_VOL</option>
              <option value="EQUAL_WEIGHT">EQUAL_WEIGHT</option>
              <option value="RISK_BUDGET_F08">RISK_BUDGET_F08</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldRebalance')}</span>
            <input type="number" min={1} max={30} value={cRebal} onChange={e => setCRebal(Number(e.target.value) || 7)} className={`sf-field w-full text-xs ${mono}`} />
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldCostBps')}</span>
            <input type="number" min={0} max={120} step={4} value={cCost} onChange={e => setCCost(Number(e.target.value) || 24)} className={`sf-field w-full text-xs ${mono}`} />
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldDelayBars')}</span>
            <input type="number" min={1} max={5} value={cDelay} onChange={e => setCDelay(Number(e.target.value) || 1)} className={`sf-field w-full text-xs ${mono}`} />
          </label>
          <label className="space-y-1">
            <span className="text-ink-3 block">{t('multifactor.m3.fieldBufferPct')}</span>
            <input type="number" min={0} max={0.25} step={0.02} value={cBuffer} onChange={e => setCBuffer(Number(e.target.value) || 0)} className={`sf-field w-full text-xs ${mono}`} />
          </label>
        </div>
        <div className="mt-3 flex items-center gap-3">
          <button type="button" onClick={() => void handleRunCustom()} disabled={runningCustom} className="sf-btn sf-btn-primary sf-btn-sm">
            <Play className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{runningCustom ? t('multifactor.m3.runningCustomBtn') : t('multifactor.m3.runCustomBtn')}</span>
          </button>
          {customResult && (
            <span className={`text-xs ${mono} text-ink-2`}>
              {customResult.strategyId}: CAGR {fmtSigned(customResult.cagrPct, 2)}% · Sharpe {customResult.annualizedSharpe?.toFixed(3) ?? '--'} · MaxDD -{customResult.maxDrawdownPct.toFixed(1)}% · Residual ${customResult.attribution.accountingResidualUsd.toFixed(4)}
            </span>
          )}
        </div>
      </Panel>
    </div>
  );
};
