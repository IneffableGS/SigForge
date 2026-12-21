import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { useI18n } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { handoffToResearch, toUiSymbol } from '../../utils/marketWorkbench';
import { fetchMultiFactorScreener, type LiveMultiFactorScreenerResponse } from '../../utils/multifactorApi';
import { Panel } from '../ui/Panel';

interface RegimeDimension {
  id: string;
  labelZh: string;
  labelEn: string;
  state: string;
  stateLabelZh: string;
  stateLabelEn: string;
  tone: 'up' | 'down' | 'warn' | 'neutral';
  method: 'RULE_STATISTICAL_BASELINE';
  metricValue: string;
  evidenceZh: string;
  evidenceEn: string;
}

interface FactorMonitorItem {
  id: string;
  nameZh: string;
  nameEn: string;
  category: 'RAW_INDICATOR' | 'RESEARCH_FACTOR' | 'OBSERVATION_ONLY';
  coverageCount: number;
  totalPool: number;
  medianValue: string;
  dispersion: string;
  top3: Array<{ symbol: string; value: string; rank: number }>;
  bottom3: Array<{ symbol: string; value: string; rank: number }>;
  definitionZh: string;
  definitionEn: string;
}

interface RegimeHistoryEntry {
  ts: number;
  trend: string;
  volatility: string;
  liquidity: string;
  breadth: string;
  correlation: string;
  derivatives: string;
  medianRvAnnPct: number | null;
  marketAvgCorr: number | null;
  breadthRatio: number;
}

interface MarketRegimeResponse {
  ts: number;
  status: 'LIVE' | 'DEGRADED';
  methodologyNotice: string;
  dimensions: RegimeDimension[];
  factors: FactorMonitorItem[];
  history: RegimeHistoryEntry[];
  transitions: Array<{ ts: number; dimension: string; from: string; to: string }>;
  persistence?: {
    enabled: boolean;
    storagePath: string;
    ruleVersion: string;
    restoredOnBoot: boolean;
    restoredCounts: { regimeHistory: number; regimeTransitions: number; anomalies: number };
    currentCounts: { regimeHistory: number; regimeTransitions: number; anomalies: number };
  };
}

interface MarketAnomalyEvent {
  id: string;
  detectedAt: number;
  lastSeenAt: number;
  status: 'ACTIVE' | 'RESOLVED';
  severity: 'HIGH' | 'MEDIUM' | 'INFO';
  category: string;
  symbol: string;
  titleZh: string;
  titleEn: string;
  rule: string;
  referenceWindow: string;
  observedValue: string;
  threshold: string;
  evidenceZh: string;
}

interface AnomalyResponse {
  ts: number;
  activeCount: number;
  resolvedCount: number;
  events: MarketAnomalyEvent[];
}

interface Props {
  onSelectSymbol: (uiSymbol: string, openChart?: boolean) => void;
}

const mono = 'font-code tabular-nums';

function toneClass(tone: 'up' | 'down' | 'warn' | 'neutral'): string {
  if (tone === 'up') return 'text-up';
  if (tone === 'down') return 'text-down';
  if (tone === 'warn') return 'text-warn';
  return 'text-ink-2';
}

function fmtClock(ms: number): string {
  const d = new Date(ms);
  return `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}:${String(d.getUTCSeconds()).padStart(2, '0')} UTC`;
}

export const MarketRegimePanel: React.FC<Props> = ({ onSelectSymbol }) => {
  const { locale, t } = useI18n();
  const isEn = locale === 'en';
  const [regime, setRegime] = useState<MarketRegimeResponse | null>(null);
  const [anomalies, setAnomalies] = useState<AnomalyResponse | null>(null);
  const [mfRegime, setMfRegime] = useState<LiveMultiFactorScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [anomalyFilter, setAnomalyFilter] = useState<'ACTIVE' | 'ALL'>('ACTIVE');
  const [categoryFilter, setCategoryFilter] = useState<string>('ALL');

  const fetchAll = useCallback(async () => {
    setLoading(true);
    try {
      const [regRes, anoRes, mfRes] = await Promise.all([
        apiFetch('/api/market/regime', { signal: AbortSignal.timeout(14_000) }),
        apiFetch('/api/market/anomalies', { signal: AbortSignal.timeout(14_000) }),
        fetchMultiFactorScreener('CRYPTO_NATIVE_RISK_MGD').catch(() => null),
      ]);
      if (!regRes.ok) throw new Error(`Regime HTTP ${regRes.status}`);
      setRegime((await regRes.json()) as MarketRegimeResponse);
      if (anoRes.ok) {
        setAnomalies((await anoRes.json()) as AnomalyResponse);
      }
      if (mfRes) setMfRegime(mfRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchAll();
    const timer = window.setInterval(() => void fetchAll(), 25_000);
    return () => window.clearInterval(timer);
  }, [fetchAll]);

  const filteredAnomalies = useMemo(() => {
    const list = anomalies?.events ?? [];
    return list.filter(ev => {
      if (anomalyFilter === 'ACTIVE' && ev.status !== 'ACTIVE') return false;
      if (categoryFilter !== 'ALL' && ev.category !== categoryFilter) return false;
      return true;
    });
  }, [anomalies, anomalyFilter, categoryFilter]);

  // SVG evolution series for Breadth%, Median RV%, and Mean Correlation
  const evoGeo = useMemo(() => {
    const hist = regime?.history ?? [];
    if (hist.length < 2) return null;
    const W = 560;
    const H = 140;
    const padL = 36;
    const padR = 14;
    const padT = 14;
    const padB = 22;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const xAt = (i: number) => padL + (i / Math.max(1, hist.length - 1)) * plotW;
    const yPct = (v: number) => padT + (1 - Math.max(0, Math.min(100, v)) / 100) * plotH;
    const breadthPath = hist.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yPct(p.breadthRatio).toFixed(1)}`).join(' ');
    const corrPoints = hist
      .map((p, i) => (p.marketAvgCorr !== null ? { x: xAt(i), y: yPct(((p.marketAvgCorr + 1) / 2) * 100) } : null))
      .filter((x): x is { x: number; y: number } => x !== null);
    const corrPath = corrPoints.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const rvPoints = hist
      .map((p, i) => (p.medianRvAnnPct !== null ? { x: xAt(i), y: yPct(Math.min(100, (p.medianRvAnnPct / 150) * 100)) } : null))
      .filter((x): x is { x: number; y: number } => x !== null);
    const rvPath = rvPoints.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    return { W, H, padL, padT, plotW, plotH, breadthPath, corrPath, rvPath, firstTs: hist[0].ts, lastTs: hist[hist.length - 1].ts };
  }, [regime]);

  return (
    <div className="space-y-5">
      {/* 1. Six-Dimension Market Regime Matrix */}
      <Panel
        title={t('workbench.regime.title')}
        meta={regime?.methodologyNotice ?? t('workbench.regime.loadingMeta')}
        actions={
          <button type="button" onClick={() => void fetchAll()} disabled={loading} className="sf-btn sf-btn-secondary sf-btn-sm">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('workbench.regime.recompute')}</span>
          </button>
        }
      >
        {error && <div className="sf-notice mb-3" data-tone="down">{error}</div>}
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-px bg-line border border-line">
          {(regime?.dimensions ?? []).map(dim => (
            <div key={dim.id} className="bg-surface p-4 flex flex-col justify-between gap-2">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs text-ink-3 font-medium">{isEn ? dim.labelEn : dim.labelZh}</span>
                <span className={`text-xs ${mono} text-ink-4`}>RULE_BASELINE</span>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <strong className={`text-base font-semibold ${toneClass(dim.tone)}`}>
                  {isEn ? dim.stateLabelEn : dim.stateLabelZh}
                </strong>
                <span className={`text-sm font-semibold text-ink ${mono}`}>{dim.metricValue}</span>
              </div>
              <p className="text-xs text-ink-3 leading-relaxed">
                {isEn ? dim.evidenceEn : dim.evidenceZh}
              </p>
            </div>
          ))}
          {(!regime || regime.dimensions.length === 0) && !loading && (
            <div className="bg-surface p-6 col-span-full sf-empty">
              {t('workbench.regime.empty')}
            </div>
          )}
        </div>

        {/* Regime Session Evolution & Transitions */}
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 mt-5 pt-4 border-t border-line">
          <div className="lg:col-span-3 min-w-0">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-3 mb-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-ink">
                  {t('workbench.regime.trajectoryTitle')}
                </span>
                {regime?.persistence && (
                  <span className={`${mono} text-[11px] text-ink-4`}>
                    {t('workbench.regime.persistedStatus', {
                      count: regime.persistence.currentCounts.regimeHistory,
                      rule: regime.persistence.ruleVersion,
                    })}
                    {regime.persistence.restoredOnBoot
                      ? ` · ${t('workbench.regime.persistedRestored', { count: regime.persistence.restoredCounts.regimeHistory })}`
                      : ''}
                  </span>
                )}
              </div>
              <span className={mono}>
                <span className="text-up mr-3">■ {t('workbench.regime.legendBreadth')}</span>
                <span className="text-tide mr-3">■ {t('workbench.regime.legendCorr')}</span>
                <span className="text-warn">■ {t('workbench.regime.legendRv')}</span>
              </span>
            </div>
            {evoGeo ? (
              <svg viewBox={`0 0 ${evoGeo.W} ${evoGeo.H}`} className="w-full h-36 border border-line bg-canvas" role="img" aria-label="Regime evolution chart">
                {[0, 50, 100].map(v => {
                  const y = evoGeo.padT + (1 - v / 100) * evoGeo.plotH;
                  return (
                    <g key={v}>
                      <line x1={evoGeo.padL} x2={evoGeo.W - 14} y1={y} y2={y} stroke="var(--color-line)" strokeDasharray="2 3" />
                      <text x={evoGeo.padL - 6} y={y + 3} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{v}</text>
                    </g>
                  );
                })}
                <path d={evoGeo.breadthPath} fill="none" stroke="var(--color-up)" strokeWidth="1.6" />
                {evoGeo.corrPath && <path d={evoGeo.corrPath} fill="none" stroke="var(--color-tide)" strokeWidth="1.6" />}
                {evoGeo.rvPath && <path d={evoGeo.rvPath} fill="none" stroke="var(--color-warn)" strokeWidth="1.4" strokeDasharray="4 2" />}
                <text x={evoGeo.padL} y={evoGeo.H - 5} fontSize="10" fill="var(--color-ink-4)" className={mono}>{fmtClock(evoGeo.firstTs)}</text>
                <text x={evoGeo.W - 14} y={evoGeo.H - 5} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{fmtClock(evoGeo.lastTs)}</text>
              </svg>
            ) : (
              <div className="border border-line bg-canvas h-36 flex items-center justify-center text-xs text-ink-4">
                {t('workbench.regime.trajectoryPending')}
              </div>
            )}
          </div>

          <div className="lg:col-span-2 min-w-0">
            <div className="text-xs font-medium text-ink mb-2">
              {t('workbench.regime.transitionsTitle')}
            </div>
            <div className="border border-line bg-canvas h-36 overflow-auto divide-y divide-line text-xs">
              {(regime?.transitions ?? []).length > 0 ? (
                regime!.transitions.map((tr, idx) => (
                  <div key={`${tr.ts}-${idx}`} className="px-3 py-2 flex items-center justify-between gap-2">
                    <span className="text-ink-2 font-medium">{tr.dimension}</span>
                    <span className={mono}>
                      <span className="text-ink-4">{tr.from}</span> → <span className="text-tide font-medium">{tr.to}</span>
                    </span>
                    <span className={`text-ink-4 ${mono}`}>{fmtClock(tr.ts)}</span>
                  </div>
                ))
              ) : (
                <div className="p-4 text-ink-4 text-center">
                  {t('workbench.regime.noTransitions')}
                </div>
              )}
            </div>
          </div>
        </div>
      </Panel>

      {/* 1B. CS-MF-CRYPTO Cross-Sectional Factor Regime & Sector Rotation */}
      {mfRegime && (
        <Panel
          title={t('multifactor.regime.panelTitle')}
          meta={t('multifactor.regime.panelMeta')}
          actions={
            <span className={`text-[11px] ${mono} text-ink-4`}>
              {mfRegime.dataFreshnessSeparation.factorScoreSource} · {mfRegime.dataFreshnessSeparation.factorScoreBarCloseUtc?.slice(0, 10) ?? '--'}
            </span>
          }
        >
          <div className="grid grid-cols-2 lg:grid-cols-6 gap-px bg-line border border-line mb-4 text-xs">
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiBtcRegime')}</div>
              <div className={`${mono} text-sm font-semibold text-ink mt-0.5`}>{mfRegime.regimeSummary.btcRegime}</div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiDispersion')}</div>
              <div className={`${mono} text-sm font-semibold text-ink mt-0.5`}>
                {mfRegime.regimeSummary.crossSectionDispersion !== null ? mfRegime.regimeSummary.crossSectionDispersion.toFixed(3) : '--'}
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiFlowBreadth')}</div>
              <div className={`${mono} text-sm font-semibold text-ink mt-0.5`}>
                {mfRegime.regimeSummary.flowBreadthPositivePct !== null ? `${mfRegime.regimeSummary.flowBreadthPositivePct.toFixed(1)}%` : '--'}
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiCrowding')}</div>
              <div className={`${mono} text-sm font-semibold text-ink mt-0.5`}>
                {mfRegime.regimeSummary.crowdingMeanFunding7dBps !== null ? `${mfRegime.regimeSummary.crowdingMeanFunding7dBps.toFixed(2)}bp` : '--'}
                <span className="text-ink-4 font-normal"> / {mfRegime.regimeSummary.crowdingExtremeSharePct?.toFixed(0) ?? '--'}%</span>
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiVolStress')}</div>
              <div className={`${mono} text-sm font-semibold text-warn mt-0.5`}>
                {mfRegime.regimeSummary.volStressSharePct !== null ? `${mfRegime.regimeSummary.volStressSharePct.toFixed(1)}%` : '--'}
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.regime.kpiTrendBreadth')}</div>
              <div className={`${mono} text-sm font-semibold text-ink mt-0.5`}>
                {mfRegime.regimeSummary.trendBreadthAbove20dPct !== null ? `${mfRegime.regimeSummary.trendBreadthAbove20dPct.toFixed(1)}%` : '--'}
              </div>
            </div>
          </div>

          <div className="sf-table-scroll">
            <table className="sf-table text-[12px]">
              <thead>
                <tr>
                  <th>{t('multifactor.regime.sectorColSector')}</th>
                  <th className="num">{t('multifactor.regime.sectorColCount')}</th>
                  <th className="num">{t('multifactor.regime.sectorColScore')}</th>
                  <th className="num">{t('multifactor.regime.sectorColBreadth')}</th>
                  <th className="num">{t('multifactor.regime.sectorColFunding')}</th>
                  <th className="num">{t('multifactor.regime.sectorColLeader')}</th>
                </tr>
              </thead>
              <tbody>
                {mfRegime.sectorBreadth.map(sec => (
                  <tr key={sec.sector}>
                    <td className="font-medium text-ink">{sec.sector}</td>
                    <td className={`num ${mono} text-ink-3`}>{sec.count}</td>
                    <td className={`num ${mono} font-semibold ${sec.meanCompositeScore > 0 ? 'text-up' : sec.meanCompositeScore < 0 ? 'text-down' : 'text-ink-3'}`}>
                      {sec.meanCompositeScore > 0 ? '+' : ''}{sec.meanCompositeScore.toFixed(3)}
                    </td>
                    <td className={`num ${mono} text-ink-2`}>{sec.breadthAbove20dEmaPct.toFixed(1)}%</td>
                    <td className={`num ${mono} text-ink-3`}>
                      {sec.meanFundingBps !== null ? `${sec.meanFundingBps > 0 ? '+' : ''}${sec.meanFundingBps.toFixed(2)}bp` : '--'}
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        onClick={() => onSelectSymbol(toUiSymbol(sec.topSymbol), true)}
                        className={`text-tide hover:underline cursor-pointer ${mono}`}
                      >
                        {sec.topSymbol.replace(/USDT$/, '')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {/* 2. Dynamic Cross-Sectional Factor Monitor */}
      <Panel
        title={t('workbench.regime.factorsTitle')}
        meta={t('workbench.regime.factorsMeta')}
      >
        <div className="sf-table-scroll">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('workbench.regime.colFactor')}</th>
                <th>{t('workbench.regime.colTier')}</th>
                <th className="num">{t('workbench.regime.colCoverage')}</th>
                <th className="num">{t('workbench.regime.colMedian')}</th>
                <th className="num">{t('workbench.regime.colSpread')}</th>
                <th>{t('workbench.regime.colTop3')}</th>
                <th>{t('workbench.regime.colBottom3')}</th>
                <th className="num">{t('workbench.regime.colBridge')}</th>
              </tr>
            </thead>
            <tbody>
              {(regime?.factors ?? []).map(f => (
                <tr key={f.id}>
                  <td>
                    <div className="font-medium text-ink">{isEn ? f.nameEn : f.nameZh}</div>
                    <div className="text-[11px] text-ink-4">{isEn ? f.definitionEn : f.definitionZh}</div>
                  </td>
                  <td className={`text-[11px] ${mono} text-ink-3`}>{f.category}</td>
                  <td className={`num ${mono} text-ink-3`}>{f.coverageCount}/{f.totalPool}</td>
                  <td className={`num ${mono} text-ink`}>{f.medianValue}</td>
                  <td className={`num ${mono} text-ink-3`}>{f.dispersion}</td>
                  <td>
                    <div className="flex flex-wrap gap-x-2.5 gap-y-1">
                      {f.top3.map(item => (
                        <button
                          key={item.symbol}
                          type="button"
                          onClick={() => onSelectSymbol(toUiSymbol(item.symbol), true)}
                          className={`text-xs ${mono} text-up hover:underline cursor-pointer`}
                        >
                          {item.symbol.replace(/USDT$/, '')} {item.value}
                        </button>
                      ))}
                    </div>
                  </td>
                  <td>
                    <div className="flex flex-wrap gap-x-2.5 gap-y-1">
                      {f.bottom3.map(item => (
                        <button
                          key={item.symbol}
                          type="button"
                          onClick={() => onSelectSymbol(toUiSymbol(item.symbol), true)}
                          className={`text-xs ${mono} text-down hover:underline cursor-pointer`}
                        >
                          {item.symbol.replace(/USDT$/, '')} {item.value}
                        </button>
                      ))}
                    </div>
                  </td>
                  <td className="num whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() =>
                        handoffToResearch({
                          originView: 'regime',
                          targetRoute: '#/research/factors',
                          symbol: f.top3[0] ? toUiSymbol(f.top3[0].symbol) : 'BTC/USDT',
                          reason: `Factor Monitor inspection: ${f.id}`,
                          metrics: { median: f.medianValue, dispersion: f.dispersion },
                        })
                      }
                      className="inline-flex items-center gap-1 text-tide hover:underline cursor-pointer"
                    >
                      <span>{t('workbench.regime.factorsBtn')}</span>
                      <ExternalLink className="w-3 h-3" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* 3. Real-Time Market Anomaly Event Timeline */}
      <Panel
        title={t('workbench.regime.anomaliesTitle')}
        meta={
          anomalies
            ? t('workbench.regime.anomaliesMeta', {
                active: anomalies.activeCount,
                resolved: anomalies.resolvedCount,
              })
            : undefined
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="sf-seg">
              <button type="button" onClick={() => setAnomalyFilter('ACTIVE')} aria-pressed={anomalyFilter === 'ACTIVE'}>
                {t('workbench.regime.filterActive')}
              </button>
              <button type="button" onClick={() => setAnomalyFilter('ALL')} aria-pressed={anomalyFilter === 'ALL'}>
                {t('workbench.regime.filterAll')}
              </button>
            </div>
            <select
              value={categoryFilter}
              onChange={e => setCategoryFilter(e.target.value)}
              aria-label={t('workbench.regime.categoryAria')}
              className="sf-field text-xs py-1"
            >
              <option value="ALL">{t('workbench.regime.catAll')}</option>
              <option value="price">{t('workbench.regime.catPrice')}</option>
              <option value="volume">{t('workbench.regime.catVolume')}</option>
              <option value="funding">{t('workbench.regime.catFunding')}</option>
              <option value="basis">{t('workbench.regime.catBasis')}</option>
              <option value="volatility">{t('workbench.regime.catVolatility')}</option>
              <option value="correlation">{t('workbench.regime.catCorrelation')}</option>
              <option value="orderbook">{t('workbench.regime.catOrderbook')}</option>
              <option value="data_feed">{t('workbench.regime.catFeed')}</option>
            </select>
          </div>
        }
      >
        <div className="sf-table-scroll">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('workbench.regime.colTime')}</th>
                <th>{t('workbench.regime.colStatusSev')}</th>
                <th>{t('workbench.regime.colAsset')}</th>
                <th>{t('workbench.regime.colEvidence')}</th>
                <th>{t('workbench.regime.colRule')}</th>
                <th className="num">{t('workbench.regime.colObsThresh')}</th>
                <th className="num">{t('workbench.regime.colInspect')}</th>
              </tr>
            </thead>
            <tbody>
              {filteredAnomalies.map(ev => (
                <tr key={ev.id}>
                  <td className={`${mono} text-ink-3 whitespace-nowrap`}>{fmtClock(ev.detectedAt)}</td>
                  <td className={`${mono} whitespace-nowrap`}>
                    <span className={ev.status === 'ACTIVE' ? (ev.severity === 'HIGH' ? 'text-down font-semibold' : 'text-warn font-medium') : 'text-ink-4'}>
                      {ev.status} · {ev.severity}
                    </span>
                  </td>
                  <td className={`${mono} font-medium text-ink whitespace-nowrap`}>
                    {ev.symbol === 'MARKET' ? (
                      'MARKET'
                    ) : (
                      <button
                        type="button"
                        onClick={() => onSelectSymbol(toUiSymbol(ev.symbol), true)}
                        className="text-tide hover:underline cursor-pointer"
                      >
                        {ev.symbol.replace(/USDT$/, '')}
                      </button>
                    )}
                  </td>
                  <td>
                    <div className="font-medium text-ink">{isEn ? ev.titleEn : ev.titleZh}</div>
                    <div className="text-[11px] text-ink-3">{ev.evidenceZh}</div>
                  </td>
                  <td className="text-[11px] text-ink-3">
                    <div>{ev.rule}</div>
                    <div className="text-ink-4">{ev.referenceWindow}</div>
                  </td>
                  <td className={`num ${mono} whitespace-nowrap`}>
                    <div className="text-ink font-medium">{ev.observedValue}</div>
                    <div className="text-[11px] text-ink-4">{t('workbench.regime.threshPrefix')} {ev.threshold}</div>
                  </td>
                  <td className="num whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() =>
                        handoffToResearch({
                          originView: 'regime',
                          targetRoute: '#/research/validation',
                          symbol: ev.symbol === 'MARKET' ? 'BTC/USDT' : toUiSymbol(ev.symbol),
                          reason: `Anomaly forensic check: ${ev.titleEn} (${ev.observedValue})`,
                          metrics: { rule: ev.rule, observed: ev.observedValue, threshold: ev.threshold },
                        })
                      }
                      className="inline-flex items-center gap-0.5 text-ink-3 hover:text-ink mr-2 cursor-pointer"
                    >
                      <span>{t('workbench.regime.verify')}</span>
                      <ExternalLink className="w-3 h-3" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        handoffToResearch({
                          originView: 'regime',
                          targetRoute: '#/models/backtests',
                          symbol: ev.symbol === 'MARKET' ? 'BTC/USDT' : toUiSymbol(ev.symbol),
                          interval: '1h',
                          reason: `Regime/Anomaly observation: ${ev.titleEn} (${ev.observedValue})`,
                          metrics: { rule: ev.rule, observed: ev.observedValue, threshold: ev.threshold },
                        })
                      }
                      className="inline-flex items-center gap-0.5 text-tide hover:underline cursor-pointer"
                    >
                      <span>{t('workbench.regime.draftStrategy')}</span>
                    </button>
                  </td>
                </tr>
              ))}
              {filteredAnomalies.length === 0 && !loading && (
                <tr>
                  <td colSpan={7} className="sf-empty">
                    {t('workbench.regime.noAnomalies')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
