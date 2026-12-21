import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ExternalLink, RefreshCw, Search, Star } from 'lucide-react';
import { useI18n } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { compact, parseHeatmap } from '../../utils/marketOverview';
import { useMarketResource } from '../../hooks/useMarketData';
import { handoffToResearch, toUiSymbol, type WorkbenchPreferences } from '../../utils/marketWorkbench';
import { Panel } from '../ui/Panel';
import { Pager } from '../ui/Pager';
import { pageSlice, type PageSize } from '../../utils/paging';
import { HeatmapPanel } from './HeatmapPanel';
import { MultiFactorScreenerSection } from './MultiFactorScreenerSection';

export interface ScreenerRow {
  symbol: string;
  baseAsset: string;
  lastPrice: number;
  change24hPct: number;
  volume24hUsdt: number;
  volumeRank: number;
  range24hPct: number;
  markPrice: number | null;
  indexPrice: number | null;
  basisBps: number | null;
  spreadBps: number | null;
  fundingRate: number | null;
  fundingIntervalHours: number;
  fundingIntervalSource: 'binance_funding_info' | 'binance_default_8h';
  fundingAnnualizedPct: number | null;
  nextFundingTime: number | null;
  volumeTier: 'TIER_5_50M' | 'TIER_4_10M' | 'OTHER';
  inObservePool: boolean;
  inIndex20: boolean;
  strategyTags: string[];
  coverage: 'FULL_QUANT' | 'TICKER_ONLY';
  ret1h: number | null;
  ret4h: number | null;
  ret24h: number | null;
  ret7d: number | null;
  trendStrengthZ: number | null;
  rvAnnPct: number | null;
  atr14Pct: number | null;
  volRatio20: number | null;
  oiUsd: number | null;
  oiDelta24h: number | null;
  momentumRank: number | null;
  lowVolRank: number | null;
  carryRank: number | null;
  liquidityRank: number | null;
  basisRank: number | null;
  anomalyFlags: string[];
}

interface ScreenerResponse {
  ts: number;
  status: 'LIVE' | 'STALE';
  totalContracts: number;
  fullQuantCount: number;
  breadth: {
    advances: number;
    declines: number;
    flat: number;
    medianChange24hPct: number;
    top5TurnoverSharePct: number;
    extremeFundingCount: number;
  };
  coverageNote: string;
  rows: ScreenerRow[];
}

type SortKey =
  | 'volume24hUsdt'
  | 'change24hPct'
  | 'ret1h'
  | 'ret4h'
  | 'ret7d'
  | 'fundingAnnualizedPct'
  | 'basisBps'
  | 'spreadBps'
  | 'rvAnnPct'
  | 'oiUsd'
  | 'momentumRank'
  | 'lowVolRank';

interface Props {
  selectedSymbol: string;
  favorites: string[];
  universeFilter: WorkbenchPreferences['universeFilter'];
  onUniverseFilterChange: (f: WorkbenchPreferences['universeFilter']) => void;
  onToggleFavorite: (uiSymbol: string) => void;
  onSelectSymbolAndView: (uiSymbol: string, openChart?: boolean) => void;
}

const mono = 'font-code tabular-nums';

function fmtPct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`;
}

function fmtPrice(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  if (v >= 1000) return v.toLocaleString('en-US', { maximumFractionDigits: 1 });
  if (v >= 1) return v.toLocaleString('en-US', { maximumFractionDigits: 4 });
  return v.toPrecision(4);
}

function toneOf(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return 'text-ink-3';
  return v > 0 ? 'text-up' : 'text-down';
}

export const MarketScreenerPanel: React.FC<Props> = ({
  selectedSymbol,
  favorites,
  universeFilter,
  onUniverseFilterChange,
  onToggleFavorite,
  onSelectSymbolAndView,
}) => {
  const { t } = useI18n();
  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('volume24hUsdt');
  const [sortDesc, setSortDesc] = useState(true);
  const [showMarketMap, setShowMarketMap] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);
  const [screenerMode, setScreenerMode] = useState<'multifactor' | 'live'>('multifactor');

  const heatmapRes = useMarketResource(() => apiFetch('/api/market/heatmap?limit=60'), parseHeatmap, [], 60_000);

  const fetchScreener = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/api/market/screener', { signal: AbortSignal.timeout(14_000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = (await res.json()) as ScreenerResponse;
      setData(payload);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchScreener();
    const timer = window.setInterval(() => void fetchScreener(), 20_000);
    return () => window.clearInterval(timer);
  }, [fetchScreener]);

  useEffect(() => setPage(1), [query, universeFilter, sortKey, sortDesc]);

  const favSet = useMemo(() => new Set(favorites), [favorites]);

  const filteredRows = useMemo(() => {
    const rows = data?.rows ?? [];
    const q = query.trim().toUpperCase();
    return rows
      .filter(r => {
        if (q && !r.symbol.includes(q) && !r.baseAsset.includes(q)) return false;
        if (universeFilter === 'FULL_QUANT') return r.coverage === 'FULL_QUANT';
        if (universeFilter === 'TIER_5') return r.volumeTier === 'TIER_5_50M';
        if (universeFilter === 'TIER_4') return r.volumeTier === 'TIER_5_50M' || r.volumeTier === 'TIER_4_10M';
        if (universeFilter === 'EXTREME_FUNDING') return r.fundingAnnualizedPct !== null && Math.abs(r.fundingAnnualizedPct) >= 40;
        if (universeFilter === 'ANOMALY') return r.anomalyFlags.length > 0;
        if (universeFilter === 'FAVORITES') return favSet.has(toUiSymbol(r.symbol));
        return true;
      })
      .sort((a, b) => {
        const av = a[sortKey];
        const bv = b[sortKey];
        const aNull = av === null || av === undefined || !Number.isFinite(av);
        const bNull = bv === null || bv === undefined || !Number.isFinite(bv);
        if (aNull && bNull) return a.volumeRank - b.volumeRank;
        if (aNull) return 1;
        if (bNull) return -1;
        return sortDesc ? (bv as number) - (av as number) : (av as number) - (bv as number);
      });
  }, [data, query, universeFilter, favSet, sortKey, sortDesc]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) setSortDesc(d => !d);
    else {
      setSortKey(key);
      setSortDesc(key !== 'spreadBps');
    }
  };

  const renderSortHead = (key: SortKey, label: string) => (
    <th className="num whitespace-nowrap">
      <button
        type="button"
        onClick={() => handleSort(key)}
        className="inline-flex items-center gap-1 hover:text-ink cursor-pointer"
      >
        <span>{label}</span>
        {sortKey === key && (sortDesc ? <ArrowDown className="w-3 h-3 text-tide" /> : <ArrowUp className="w-3 h-3 text-tide" />)}
      </button>
    </th>
  );

  const filterChips: Array<{ id: WorkbenchPreferences['universeFilter']; label: string }> = [
    { id: 'ALL', label: t('workbench.screener.all', { n: data?.totalContracts ?? '--' }) },
    { id: 'FULL_QUANT', label: t('workbench.screener.coreQuant', { n: data?.fullQuantCount ?? '--' }) },
    { id: 'TIER_5', label: 'Tier 5 (≥$50M)' },
    { id: 'TIER_4', label: 'Tier 4+ (≥$10M)' },
    { id: 'EXTREME_FUNDING', label: t('workbench.screener.extremeFunding') },
    { id: 'ANOMALY', label: t('workbench.screener.anomalies') },
    { id: 'FAVORITES', label: t('workbench.screener.favorites', { n: favorites.length }) },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-surface px-4 py-2">
        <div className="inline-flex border border-line bg-canvas" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={screenerMode === 'multifactor'}
            onClick={() => setScreenerMode('multifactor')}
            className={`px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              screenerMode === 'multifactor' ? 'bg-tide text-white' : 'text-ink-3 hover:text-ink'
            }`}
          >
            {t('multifactor.screener.modeMultiFactor')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={screenerMode === 'live'}
            onClick={() => setScreenerMode('live')}
            className={`px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              screenerMode === 'live' ? 'bg-tide text-white' : 'text-ink-3 hover:text-ink'
            }`}
          >
            {t('multifactor.screener.modeLive')}
          </button>
        </div>
        <span className="text-[11px] font-code text-ink-4">
          {screenerMode === 'multifactor' ? 'LAST_CLOSED_BAR + UNCLOSED_OBSERVATION_ONLY' : 'LIVE_REST_TICKER_SNAPSHOT'}
        </span>
      </div>

      {screenerMode === 'multifactor' ? (
        <MultiFactorScreenerSection
          selectedSymbol={selectedSymbol}
          onSelectSymbolAndView={onSelectSymbolAndView}
        />
      ) : (
        <>
          {/* Collapsible clickable Market Map */}
          <div className="border-y border-line bg-surface">
        <div className="flex items-center justify-between px-5 py-2.5 border-b border-line">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-3">
            <span className="font-semibold text-ink">
              {t('workbench.screener.mapTitle')}
            </span>
            {data && (
              <>
                <span className={mono}>
                  {t('workbench.screener.breadth')} <span className="text-up">{data.breadth.advances}↑</span> / <span className="text-down">{data.breadth.declines}↓</span>
                </span>
                <span className={mono}>
                  {t('workbench.screener.median')} <span className={toneOf(data.breadth.medianChange24hPct)}>{fmtPct(data.breadth.medianChange24hPct)}</span>
                </span>
                <span className={mono}>
                  {t('workbench.screener.top5VolShare')} {data.breadth.top5TurnoverSharePct}%
                </span>
                <span className={mono}>
                  {t('workbench.screener.extremeFundingLabel')} {data.breadth.extremeFundingCount}
                </span>
              </>
            )}
          </div>
          <button
            type="button"
            onClick={() => setShowMarketMap(v => !v)}
            className="text-xs text-tide hover:underline whitespace-nowrap"
          >
            {showMarketMap ? t('workbench.screener.collapseMap') : t('workbench.screener.expandMap')}
          </button>
        </div>
        {showMarketMap && (
          <div className="p-2">
            <HeatmapPanel
              res={heatmapRes}
              onSelectSymbol={sym => onSelectSymbolAndView(toUiSymbol(sym), true)}
            />
          </div>
        )}
      </div>

      {/* Full-width Quant Cross-Sectional Screener Table */}
      <Panel
        title={t('workbench.screener.title')}
        meta={data?.coverageNote ?? t('workbench.screener.loadingMeta')}
        actions={
          <button
            type="button"
            onClick={() => void fetchScreener()}
            disabled={loading}
            className="sf-btn sf-btn-secondary sf-btn-sm"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('workbench.screener.refresh')}</span>
          </button>
        }
      >
        {error && <div className="sf-notice mb-3" data-tone="down">{error}</div>}

        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Universe filter">
            {filterChips.map(ch => (
              <button
                key={ch.id}
                type="button"
                onClick={() => onUniverseFilterChange(ch.id)}
                aria-pressed={universeFilter === ch.id}
                className={`px-2.5 py-1.5 text-xs whitespace-nowrap transition-colors border ${
                  universeFilter === ch.id
                    ? 'bg-tide-soft text-tide border-tide-border font-medium'
                    : 'bg-canvas text-ink-3 border-line hover:text-ink hover:bg-hover'
                }`}
              >
                {ch.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-ink-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
            <input
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={t('workbench.screener.searchPlaceholder')}
              aria-label={t('workbench.screener.searchAria')}
              className="sf-field w-full pl-9"
            />
          </div>
        </div>

        <div className="sf-table-scroll">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th className="w-8" aria-label="Favorite" />
                <th>{t('workbench.screener.colContract')}</th>
                <th className="num">{t('workbench.screener.colPrice')}</th>
                {renderSortHead('change24hPct', '24h %')}
                {renderSortHead('ret1h', '1h %')}
                {renderSortHead('ret7d', '7d %')}
                {renderSortHead('volume24hUsdt', t('workbench.screener.colVol24h'))}
                {renderSortHead('fundingAnnualizedPct', t('workbench.screener.colFundingAnn'))}
                {renderSortHead('basisBps', t('workbench.screener.colBasis'))}
                {renderSortHead('spreadBps', t('workbench.screener.colSpread'))}
                {renderSortHead('rvAnnPct', t('workbench.screener.colRv24h'))}
                {renderSortHead('oiUsd', t('workbench.screener.colOi'))}
                {renderSortHead('momentumRank', t('workbench.screener.colRanks'))}
                <th className="num">{t('workbench.screener.colAction')}</th>
              </tr>
            </thead>
            <tbody>
              {pageSlice(filteredRows, page, pageSize).map(r => {
                const uiSym = toUiSymbol(r.symbol);
                const isSelected = uiSym === selectedSymbol;
                const isFav = favSet.has(uiSym);
                return (
                  <tr
                    key={r.symbol}
                    className={`${isSelected ? 'bg-tide-soft/60' : 'hover:bg-hover'} transition-colors`}
                  >
                    <td>
                      <button
                        type="button"
                        onClick={() => onToggleFavorite(uiSym)}
                        aria-label={isFav ? 'Remove favorite' : 'Add favorite'}
                        className="p-1 text-ink-4 hover:text-warn cursor-pointer"
                      >
                        <Star className={`w-3.5 h-3.5 ${isFav ? 'fill-warn text-warn' : ''}`} />
                      </button>
                    </td>
                    <td>
                      <button
                        type="button"
                        onClick={() => onSelectSymbolAndView(uiSym, true)}
                        className="text-left group cursor-pointer"
                      >
                        <div className="font-code font-semibold text-ink group-hover:text-tide">
                          {r.baseAsset}
                          <span className="text-ink-4 font-normal">/USDT</span>
                        </div>
                        <div className="text-[11px] text-ink-4">
                          {r.coverage === 'FULL_QUANT' ? t('workbench.screener.covQuant') : t('workbench.screener.covTicker')}
                          {' · '}
                          {r.volumeTier === 'TIER_5_50M' ? 'T5' : r.volumeTier === 'TIER_4_10M' ? 'T4' : 'T0'}
                          {r.anomalyFlags.length > 0 && (
                            <span className="text-warn"> · {r.anomalyFlags.length} {t('workbench.screener.alertCount')}</span>
                          )}
                        </div>
                      </button>
                    </td>
                    <td className={`num ${mono} text-ink`}>{fmtPrice(r.lastPrice)}</td>
                    <td className={`num ${mono} ${toneOf(r.change24hPct)}`}>{fmtPct(r.change24hPct)}</td>
                    <td className={`num ${mono} ${toneOf(r.ret1h)}`}>{fmtPct(r.ret1h)}</td>
                    <td className={`num ${mono} ${toneOf(r.ret7d)}`}>{fmtPct(r.ret7d)}</td>
                    <td className={`num ${mono} text-ink-2`}>${compact(r.volume24hUsdt)}</td>
                    <td className={`num ${mono}`}>
                      <div className={toneOf(r.fundingAnnualizedPct)}>
                        {r.fundingAnnualizedPct !== null ? `${r.fundingAnnualizedPct > 0 ? '+' : ''}${r.fundingAnnualizedPct.toFixed(1)}%` : '--'}
                      </div>
                      <div className="text-[11px] text-ink-4">
                        {r.fundingRate !== null ? `${(r.fundingRate * 100).toFixed(4)}% / ${r.fundingIntervalHours}h` : '--'}
                      </div>
                    </td>
                    <td className={`num ${mono} ${toneOf(r.basisBps)}`}>
                      {r.basisBps !== null ? `${r.basisBps > 0 ? '+' : ''}${r.basisBps.toFixed(1)}bp` : '--'}
                    </td>
                    <td className={`num ${mono} text-ink-3`}>
                      {r.spreadBps !== null ? `${r.spreadBps.toFixed(2)}bp` : '--'}
                    </td>
                    <td className={`num ${mono} ${r.rvAnnPct !== null && r.rvAnnPct >= 100 ? 'text-warn font-medium' : 'text-ink-2'}`}>
                      {r.rvAnnPct !== null ? `${r.rvAnnPct.toFixed(1)}%` : '--'}
                    </td>
                    <td className={`num ${mono}`}>
                      <div className="text-ink-2">{r.oiUsd !== null ? `$${compact(r.oiUsd)}` : '--'}</div>
                      <div className={`text-[11px] ${toneOf(r.oiDelta24h)}`}>
                        {r.oiDelta24h !== null ? fmtPct(r.oiDelta24h * 100, 1) : '--'}
                      </div>
                    </td>
                    <td className={`num ${mono} text-ink-3`}>
                      {r.momentumRank !== null ? `P${Math.round(r.momentumRank)}` : '--'}
                      {' / '}
                      {r.lowVolRank !== null ? `P${Math.round(r.lowVolRank)}` : '--'}
                    </td>
                    <td className="num whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onSelectSymbolAndView(uiSym, true)}
                        className="text-tide hover:underline mr-2 cursor-pointer"
                      >
                        {t('workbench.screener.openChart')}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handoffToResearch({
                            originView: 'screener',
                            targetRoute: '#/research/discovery',
                            symbol: uiSym,
                            reason: `Screener observation (${r.anomalyFlags.join(', ') || 'cross-section'})`,
                            metrics: {
                              change24hPct: r.change24hPct,
                              fundingAnnualizedPct: r.fundingAnnualizedPct,
                              basisBps: r.basisBps,
                              rvAnnPct: r.rvAnnPct,
                            },
                          })
                        }
                        title={t('workbench.screener.handoffTitle')}
                        className="inline-flex items-center gap-0.5 text-ink-3 hover:text-ink mr-2 cursor-pointer"
                      >
                        <span>{t('workbench.screener.research')}</span>
                        <ExternalLink className="w-3 h-3" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handoffToResearch({
                            originView: 'screener',
                            targetRoute: '#/models/backtests',
                            symbol: uiSym,
                            interval: '1h',
                            reason: `Screener observation (${r.anomalyFlags.join(', ') || 'cross-section'})`,
                            metrics: {
                              change24hPct: r.change24hPct,
                              fundingAnnualizedPct: r.fundingAnnualizedPct,
                              basisBps: r.basisBps,
                              rvAnnPct: r.rvAnnPct,
                            },
                          })
                        }
                        title={t('workbench.screener.draftStrategyTitle')}
                        className="inline-flex items-center gap-0.5 text-tide hover:underline cursor-pointer"
                      >
                        <span>{t('workbench.screener.draftStrategy')}</span>
                      </button>
                    </td>
                  </tr>
                );
              })}
              {filteredRows.length === 0 && !loading && (
                <tr>
                  <td colSpan={14} className="sf-empty">
                    {t('workbench.screener.empty')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {filteredRows.length > 0 && (
          <Pager
            page={page}
            pageSize={pageSize}
            total={filteredRows.length}
            onPage={setPage}
            onPageSize={setPageSize}
          />
        )}
      </Panel>
        </>
      )}
    </div>
  );
};
