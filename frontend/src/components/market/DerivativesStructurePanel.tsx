import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, ExternalLink, RefreshCw } from 'lucide-react';
import { useI18n } from '../../i18n';
import { useMarketResource } from '../../hooks/useMarketData';
import { apiFetch } from '../../utils/api';
import {
  compact,
  parseFunding,
  parseLiquidations,
  parseLongShort,
  parseOptions,
} from '../../utils/marketOverview';
import { handoffToResearch, toCleanSymbol, toUiSymbol } from '../../utils/marketWorkbench';
import { SourceHealthPanel } from '../SourceHealthPanel';
import { Panel } from '../ui/Panel';
import { FundingPanel } from './FundingPanel';
import { LiquidationPanel } from './LiquidationPanel';
import { LongShortPanel } from './LongShortPanel';
import { OptionsPanel } from './OptionsPanel';

interface FundingHistoryPoint {
  fundingTime: number;
  fundingRate: number;
  inferredIntervalHours?: number;
  annualizedPct: number;
  compoundAnnualizedPct?: number;
  markPrice: number | null;
}

interface FundingHistorySummary {
  periodCount: number;
  spanHours: number;
  cumulativeSimplePct: number;
  cumulativeCompoundedPct: number;
  meanPerPeriodBps: number;
  intervalChangedInHistory: boolean;
  observedIntervalsHours: number[];
}

interface OiHistoryResponse {
  symbol: string;
  openInterest: number | null;
  openInterestUsd: number | null;
  openInterestQtyDelta24h?: number | null;
  openInterestUsdDelta24h?: number | null;
  openInterestDelta24h: number | null;
  history?: Array<{ t: number; oiQty: number; oiUsd: number }>;
}

interface Props {
  selectedSymbol: string;
  onSelectSymbol: (uiSymbol: string, openChart?: boolean) => void;
}

const mono = 'font-code tabular-nums';

function fmtShortDate(ms: number): string {
  const d = new Date(ms);
  return `${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')} ${String(d.getUTCHours()).padStart(2, '0')}:00`;
}

export const DerivativesStructurePanel: React.FC<Props> = ({ selectedSymbol, onSelectSymbol }) => {
  const { t } = useI18n();
  const cleanSym = toCleanSymbol(selectedSymbol);

  const [lsPeriod, setLsPeriod] = useState('1h');
  const [liqHours, setLiqHours] = useState(24);
  const [optCurrency, setOptCurrency] = useState('BTC');
  const [showExternalExt, setShowExternalExt] = useState(false);

  const [fundingHist, setFundingHist] = useState<FundingHistoryPoint[]>([]);
  const [fundingSummary, setFundingSummary] = useState<FundingHistorySummary | null>(null);
  const [oiData, setOiData] = useState<OiHistoryResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const lsSymbolsQuery = useMemo(() => {
    const set = new Set(['BTCUSDT', 'ETHUSDT', cleanSym]);
    return Array.from(set).join(',');
  }, [cleanSym]);

  const funding = useMarketResource(() => apiFetch('/api/market/funding'), parseFunding, [], 60_000);
  const longShort = useMarketResource(
    () => apiFetch(`/api/market/long-short?period=${lsPeriod}&limit=48&symbols=${encodeURIComponent(lsSymbolsQuery)}`),
    parseLongShort,
    [lsPeriod, lsSymbolsQuery],
    120_000,
  );
  const liquidations = useMarketResource(
    () => apiFetch(`/api/market/liquidations?hours=${liqHours}`),
    parseLiquidations,
    [liqHours],
    300_000,
  );
  const options = useMarketResource(
    () => apiFetch(`/api/market/options?currency=${optCurrency}`),
    parseOptions,
    [optCurrency],
    300_000,
  );

  const fetchSelectedDerivatives = useCallback(async () => {
    setDetailLoading(true);
    try {
      const [fhRes, oiRes] = await Promise.all([
        apiFetch(`/api/market/funding-history?symbol=${encodeURIComponent(cleanSym)}&limit=48`),
        apiFetch(`/api/binance/open-interest?symbol=${encodeURIComponent(cleanSym)}&period=1h&limit=48&include_history=true`),
      ]);
      if (fhRes.ok) {
        const body = (await fhRes.json()) as { history?: FundingHistoryPoint[]; summary?: FundingHistorySummary | null };
        setFundingHist(Array.isArray(body.history) ? body.history : []);
        setFundingSummary(body.summary ?? null);
      }
      if (oiRes.ok) {
        setOiData((await oiRes.json()) as OiHistoryResponse);
      }
    } catch {
      // keep previous valid state
    } finally {
      setDetailLoading(false);
    }
  }, [cleanSym]);

  useEffect(() => {
    void fetchSelectedDerivatives();
  }, [fetchSelectedDerivatives]);

  const extUnavailable = Boolean(liquidations.error || options.error);

  // Funding History SVG bar chart
  const fundingChart = useMemo(() => {
    if (fundingHist.length < 2) return null;
    const W = 540;
    const H = 156;
    const padL = 44;
    const padR = 12;
    const padT = 14;
    const padB = 22;
    const maxAbs = Math.max(0.0001, ...fundingHist.map(p => Math.abs(p.fundingRate)));
    const midY = padT + (H - padT - padB) / 2;
    const halfH = (H - padT - padB) / 2;
    const barW = Math.max(2, (W - padL - padR) / fundingHist.length - 2);
    return { W, H, padL, padR, padT, padB, maxAbs, midY, halfH, barW };
  }, [fundingHist]);

  // OI History SVG line chart
  const oiChart = useMemo(() => {
    const pts = oiData?.history ?? [];
    if (pts.length < 2) return null;
    const W = 540;
    const H = 156;
    const padL = 52;
    const padR = 12;
    const padT = 14;
    const padB = 22;
    const vals = pts.map(p => p.oiUsd);
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const span = Math.max(1, maxV - minV);
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const path = pts
      .map((p, i) => {
        const x = padL + (i / (pts.length - 1)) * plotW;
        const y = padT + (1 - (p.oiUsd - minV) / span) * plotH;
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
    return { W, H, padL, padT, plotH, minV, maxV, path, firstT: pts[0].t, lastT: pts[pts.length - 1].t };
  }, [oiData]);

  return (
    <div className="space-y-5">
      {/* 1. Selected Symbol Funding History & Open Interest Joint Analysis */}
      <Panel
        title={t('workbench.derivatives.title', { symbol: selectedSymbol })}
        meta={t('workbench.derivatives.meta')}
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() =>
                handoffToResearch({
                  originView: 'derivatives',
                  targetRoute: '#/research/factors',
                  symbol: selectedSymbol,
                  reason: 'Derivatives Carry / OI Crowding observation',
                  metrics: {
                    oiUsd: oiData?.openInterestUsd ?? null,
                    oiDelta24h: oiData?.openInterestDelta24h ?? null,
                  },
                })
              }
              className="sf-btn sf-btn-quiet sf-btn-sm"
            >
              <span>{t('workbench.derivatives.carryResearch')}</span>
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() =>
                handoffToResearch({
                  originView: 'derivatives',
                  targetRoute: '#/models/backtests',
                  symbol: selectedSymbol,
                  interval: '4h',
                  reason: 'Derivatives Funding / OI Crowding observation',
                  metrics: {
                    oiUsd: oiData?.openInterestUsd ?? null,
                    oiDelta24h: oiData?.openInterestDelta24h ?? null,
                  },
                })
              }
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <span>{t('workbench.derivatives.draftStrategy')}</span>
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => {
                void fetchSelectedDerivatives();
                void funding.reload();
                void longShort.reload();
              }}
              disabled={detailLoading}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${detailLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('workbench.derivatives.refresh')}</span>
            </button>
          </div>
        }
      >
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          {/* Funding Rate History */}
          <div className="min-w-0">
            <div className="flex items-baseline justify-between mb-2 text-xs">
              <span className="font-medium text-ink">
                {t('workbench.derivatives.fundingHistTitle')}
              </span>
              <span className={`${mono} text-ink-3`}>
                {fundingHist.length > 0
                  ? `${t('workbench.derivatives.latest')}: ${(fundingHist[fundingHist.length - 1].fundingRate * 100).toFixed(4)}%`
                  : '--'}
                {fundingSummary && (
                  <>
                    {' · '}
                    {t('workbench.derivatives.cumFundingSimple')}: {fundingSummary.cumulativeSimplePct > 0 ? '+' : ''}{fundingSummary.cumulativeSimplePct.toFixed(3)}%
                    {' ('}
                    {t('workbench.derivatives.cumFundingCompound')} {fundingSummary.cumulativeCompoundedPct > 0 ? '+' : ''}{fundingSummary.cumulativeCompoundedPct.toFixed(3)}%
                    {')'}
                    {fundingSummary.intervalChangedInHistory ? ` · ${t('workbench.derivatives.intervalShifted')}` : ''}
                  </>
                )}
              </span>
            </div>
            {fundingChart ? (
              <svg viewBox={`0 0 ${fundingChart.W} ${fundingChart.H}`} className="w-full h-40 border border-line bg-canvas" role="img" aria-label="Funding rate history">
                <line x1={fundingChart.padL} x2={fundingChart.W - fundingChart.padR} y1={fundingChart.midY} y2={fundingChart.midY} stroke="var(--color-line-strong)" />
                <text x={fundingChart.padL - 5} y={fundingChart.padT + 8} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  +{(fundingChart.maxAbs * 100).toFixed(3)}%
                </text>
                <text x={fundingChart.padL - 5} y={fundingChart.midY + 3} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  0
                </text>
                <text x={fundingChart.padL - 5} y={fundingChart.H - fundingChart.padB} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  -{(fundingChart.maxAbs * 100).toFixed(3)}%
                </text>
                {fundingHist.map((pt, i) => {
                  const x = fundingChart.padL + i * ((fundingChart.W - fundingChart.padL - fundingChart.padR) / fundingHist.length) + 1;
                  const h = (Math.abs(pt.fundingRate) / fundingChart.maxAbs) * (fundingChart.halfH - 4);
                  const y = pt.fundingRate >= 0 ? fundingChart.midY - h : fundingChart.midY;
                  return (
                    <rect
                      key={pt.fundingTime}
                      x={x}
                      y={y}
                      width={fundingChart.barW}
                      height={Math.max(1, h)}
                      fill={pt.fundingRate >= 0 ? 'var(--color-up)' : 'var(--color-down)'}
                      opacity={0.82}
                    >
                      <title>{`${fmtShortDate(pt.fundingTime)} UTC: ${(pt.fundingRate * 100).toFixed(4)}% (${pt.annualizedPct}% ann.)`}</title>
                    </rect>
                  );
                })}
                <text x={fundingChart.padL} y={fundingChart.H - 5} fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  {fmtShortDate(fundingHist[0].fundingTime)}
                </text>
                <text x={fundingChart.W - fundingChart.padR} y={fundingChart.H - 5} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  {fmtShortDate(fundingHist[fundingHist.length - 1].fundingTime)} UTC
                </text>
              </svg>
            ) : (
              <div className="h-40 border border-line bg-canvas flex items-center justify-center text-xs text-ink-4">
                {detailLoading ? t('workbench.derivatives.loadingFunding') : t('workbench.derivatives.noFunding')}
              </div>
            )}
          </div>

          {/* Open Interest USD & Base Quantity */}
          <div className="min-w-0">
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2 text-xs">
              <span className="font-medium text-ink">
                {t('workbench.derivatives.oiHistTitle')}
              </span>
              <span className={`${mono} text-ink-3`}>
                {oiData?.openInterestUsd !== null && oiData?.openInterestUsd !== undefined ? `$${compact(oiData.openInterestUsd)}` : '--'}
                {' · '}
                {oiData?.openInterest !== null && oiData?.openInterest !== undefined ? `${compact(oiData.openInterest)} ${cleanSym.replace(/USDT$/, '')}` : '--'}
                {(oiData?.openInterestQtyDelta24h ?? oiData?.openInterestDelta24h) != null && (
                  <span className={(oiData?.openInterestQtyDelta24h ?? oiData?.openInterestDelta24h ?? 0) >= 0 ? ' text-up' : ' text-down'}>
                    {' '}({t('workbench.derivatives.oiQtyDeltaLabel')} {(oiData?.openInterestQtyDelta24h ?? oiData?.openInterestDelta24h ?? 0) > 0 ? '+' : ''}{((oiData?.openInterestQtyDelta24h ?? oiData?.openInterestDelta24h ?? 0) * 100).toFixed(2)}%)
                  </span>
                )}
                {oiData?.openInterestUsdDelta24h != null && (
                  <span className="text-ink-4">
                    {' '}· {t('workbench.derivatives.oiUsdDeltaLabel')} {oiData.openInterestUsdDelta24h > 0 ? '+' : ''}{(oiData.openInterestUsdDelta24h * 100).toFixed(2)}%
                  </span>
                )}
              </span>
            </div>
            {oiChart ? (
              <svg viewBox={`0 0 ${oiChart.W} ${oiChart.H}`} className="w-full h-40 border border-line bg-canvas" role="img" aria-label="Open interest history">
                <line x1={oiChart.padL} x2={oiChart.W - 12} y1={oiChart.padT} y2={oiChart.padT} stroke="var(--color-line)" strokeDasharray="2 3" />
                <line x1={oiChart.padL} x2={oiChart.W - 12} y1={oiChart.padT + oiChart.plotH} y2={oiChart.padT + oiChart.plotH} stroke="var(--color-line)" strokeDasharray="2 3" />
                <text x={oiChart.padL - 5} y={oiChart.padT + 8} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  ${compact(oiChart.maxV)}
                </text>
                <text x={oiChart.padL - 5} y={oiChart.padT + oiChart.plotH} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  ${compact(oiChart.minV)}
                </text>
                <path d={oiChart.path} fill="none" stroke="var(--color-tide)" strokeWidth="1.8" />
                <text x={oiChart.padL} y={oiChart.H - 5} fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  {fmtShortDate(oiChart.firstT)}
                </text>
                <text x={oiChart.W - 12} y={oiChart.H - 5} textAnchor="end" fontSize="9" fill="var(--color-ink-4)" className={mono}>
                  {fmtShortDate(oiChart.lastT)} UTC
                </text>
              </svg>
            ) : (
              <div className="h-40 border border-line bg-canvas flex items-center justify-center text-xs text-ink-4">
                {detailLoading ? t('workbench.derivatives.loadingOi') : t('workbench.derivatives.noOi')}
              </div>
            )}
          </div>
        </div>
      </Panel>

      {/* 2. All-Market Funding Table (Clickable) + Real Binance Long/Short Ratios */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <FundingPanel
          res={funding}
          onSelectSymbol={sym => onSelectSymbol(toUiSymbol(sym), true)}
        />
        <LongShortPanel res={longShort} period={lsPeriod} onPeriod={setLsPeriod} />
      </div>

      {/* 3. Live Data Source Health (Unified Probe Matrix) */}
      <SourceHealthPanel />

      {/* 4. Optional External Collectors (Liquidations / Deribit Options) — Auto-collapsed when unattached */}
      <div className="border border-line bg-surface">
        <button
          type="button"
          onClick={() => setShowExternalExt(v => !v)}
          aria-expanded={showExternalExt}
          className="w-full px-5 py-3 flex items-center justify-between gap-3 text-left hover:bg-hover cursor-pointer"
        >
          <div className="flex items-center gap-2 text-xs">
            {showExternalExt ? <ChevronDown className="w-4 h-4 text-ink-3" /> : <ChevronRight className="w-4 h-4 text-ink-3" />}
            <span className="font-semibold text-ink">
              {t('workbench.derivatives.externalTitle')}
            </span>
            <span className="text-ink-4">
              {extUnavailable
                ? t('workbench.derivatives.externalUnattached')
                : t('workbench.derivatives.externalAttached')}
            </span>
          </div>
          <span className="text-xs text-tide">{showExternalExt ? t('workbench.derivatives.hide') : t('workbench.derivatives.expand')}</span>
        </button>

        {showExternalExt && (
          <div className="p-5 pt-2 border-t border-line space-y-5">
            <LiquidationPanel res={liquidations} hours={liqHours} onHours={setLiqHours} />
            <OptionsPanel res={options} currency={optCurrency} onCurrency={setOptCurrency} />
          </div>
        )}
      </div>
    </div>
  );
};
