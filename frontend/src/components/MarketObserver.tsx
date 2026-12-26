import { useCallback, useEffect, useMemo, useState } from 'react';
import { Columns2, History, Maximize2, Minimize2, PanelRightClose, PanelRightOpen, Pause, Play, Rows2, ScrollText, X } from 'lucide-react';
import { useSigForge } from '../context/SigForgeContext';
import { usePolling } from '../hooks/usePolling';
import { useI18n } from '../i18n';
import { getObservatoryCopy } from '../i18n/observatoryCopy';
import observer from '../i18n/messages/observer';
import type { KlineBar, MarketSymbol, TimeFrame } from '../types';
import { closedReturns, histogram, receipt, utcTime } from '../utils/marketObserver';
import { formatBps, formatCompactUsd, formatNum, formatPercent, isNum, NO_DATA } from '../utils/math';
import {
  loadWorkbenchPreferences,
  saveWorkbenchPreferences,
  toUiSymbol,
  type ChartSplitLayout,
  type WorkbenchPreferences,
  type WorkbenchViewId,
} from '../utils/marketWorkbench';
import { CandleChart } from './CandleChart';
import MarketTapeReplay from './MarketTapeReplay';
import { DerivativesStructurePanel } from './market/DerivativesStructurePanel';
import { HistoricalReplayDrawer } from './market/HistoricalReplayDrawer';
import { MarketRegimePanel } from './market/MarketRegimePanel';
import { MarketScreenerPanel } from './market/MarketScreenerPanel';
import { freshQuote, Tick, WatchlistRail } from './market/WatchlistRail';
import { AssetRelationshipNetworkPanel } from './visualizations/AssetRelationshipNetworkPanel';
import { OrderBookHeatmapPanel } from './visualizations/OrderBookHeatmapPanel';
import { ProbabilisticForecastPanel } from './visualizations/ProbabilisticForecastPanel';
import { ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';

const useLabels = () => (useI18n().locale === 'en' ? observer.en : observer.zh);
const decimals = (v?: number | null) => (isNum(v) && v > 0 ? Math.min(8, Math.max(2, 5 - Math.floor(Math.log10(v)))) : 2);
const price = (v?: number | null) => formatNum(v, decimals(v));
const small = 'flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-ink-3';
const numeric = 'font-code tabular-nums';

function Stamp({
  at,
  now,
  ttl = 15000,
  error,
}: {
  at?: number | null;
  now: number;
  ttl?: number;
  error?: string | null;
}) {
  const d = useLabels();
  const status = receipt(at, now, ttl, error);
  return (
    <span className={status === 'stale' || error ? 'text-warn' : 'text-ink-3'}>
      {error ? d.failed : d[status]} <span className={numeric}>{utcTime(at)} UTC</span>
    </span>
  );
}

function ClosedDistribution({ bars, frame }: { bars?: KlineBar[]; frame: TimeFrame }) {
  const d = useLabels();
  const samples = useMemo(
    () => bars ? closedReturns(bars, frame).slice(-120).map(p => p.value) : [],
    [bars, frame],
  );
  const counts = histogram(samples);
  const peak = Math.max(1, ...counts);
  const extent = Math.max(0, ...samples.map(Math.abs));
  return (
    <section className="sf-panel mt-4 min-w-0 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink">{d.distribution} · {frame}</h3>
        {samples.length > 0 && <span className={numeric + ' text-xs text-ink-2'}>n = {samples.length}</span>}
      </div>
      {counts.length ? (
        <figure className={numeric + ' mt-2 text-xs'} aria-label={d.distribution}>
          <div className="flex h-28 items-end gap-1 border-b border-line">
            {counts.map((count, i) => (
              <div key={i} className="flex h-full min-w-0 flex-1 flex-col justify-end text-center">
                <span>{count || ''}</span>
                <div className={i === 6 ? 'bg-ink-4' : i < 6 ? 'bg-down' : 'bg-up'}
                  style={{ height: count / peak * 80 + '%' }} />
              </div>
            ))}
          </div>
          <figcaption className="mt-2 text-ink-3">
            <div className="flex justify-between">
              <span>{extent ? formatPercent(-extent) : null}</span><span>0</span>
              <span>{extent ? formatPercent(extent) : null}</span>
            </div>
            <p className="mt-1">{d.bins}</p>
          </figcaption>
        </figure>
      ) : <p className="mt-2 text-xs text-ink-3">{frame.endsWith('M') ? d.unsupported : d.pending}</p>}
    </section>
  );
}

const VIEW_TABS: Array<{ id: WorkbenchViewId; key: keyof typeof observer.zh }> = [
  { id: 'price_book', key: 'viewPriceBook' },
  { id: 'screener', key: 'viewScreener' },
  { id: 'network', key: 'viewNetwork' },
  { id: 'regime', key: 'viewRegime' },
  { id: 'probability', key: 'viewProbability' },
  { id: 'derivatives', key: 'viewDerivatives' },
];

export default function MarketObserver() {
  const d = useLabels();
  const {
    selectedSymbol,
    selectedTimeframe,
    klineError,
    setSelectedSymbol,
    currentSnapshot: snap,
    marketSnapshots,
    backendConnected,
    safetyState,
    environment,
    tickerFeed,
  } = useSigForge();

  const [prefs, setPrefs] = useState<WorkbenchPreferences>(() => loadWorkbenchPreferences());
  const [fullscreen, setFullscreen] = useState<boolean>(false);
  const [observatoryMode, setObservatoryMode] = useState<boolean>(false);
  // Opt-in view carousel strictly OFF by default so it never interrupts operator interaction
  const [autoCycle, setAutoCycle] = useState<boolean>(false);
  const [cycleSec, setCycleSec] = useState<number>(30);
  const [activeTool, setActiveTool] = useState<'none' | 'historical' | 'tape'>('none');
  const [mounted, setMounted] = useState<boolean>(false);
  const [, refresh] = useState(0);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!fullscreen && !observatoryMode) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setFullscreen(false);
        setObservatoryMode(false);
        setAutoCycle(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [fullscreen, observatoryMode]);

  // Opt-in carousel timer: only runs when user explicitly enables autoCycle and page is visible
  useEffect(() => {
    if (!autoCycle) return;
    const id = window.setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      setPrefs(prev => {
        const idx = VIEW_TABS.findIndex(tab => tab.id === prev.view);
        const nextView = VIEW_TABS[(idx + 1) % VIEW_TABS.length].id;
        const next = { ...prev, view: nextView };
        saveWorkbenchPreferences(next);
        return next;
      });
    }, cycleSec * 1000);
    return () => window.clearInterval(id);
  }, [autoCycle, cycleSec]);

  usePolling(useCallback(async () => refresh(x => x + 1), []), 1000);

  const updatePrefs = useCallback((patch: Partial<WorkbenchPreferences>) => {
    setPrefs(prev => {
      const next = { ...prev, ...patch };
      saveWorkbenchPreferences(next);
      return next;
    });
  }, []);

  const handleToggleFavorite = useCallback(
    (uiSymbol: string) => {
      const normalized = toUiSymbol(uiSymbol);
      setPrefs(prev => {
        const exists = prev.favorites.includes(normalized);
        const favorites = exists
          ? prev.favorites.filter(f => f !== normalized)
          : [...prev.favorites, normalized];
        const next = { ...prev, favorites };
        saveWorkbenchPreferences(next);
        return next;
      });
    },
    [],
  );

  const handleSelectSymbol = useCallback(
    (sym: string, openChart = false) => {
      const uiSym = toUiSymbol(sym) as MarketSymbol;
      if (typeof setSelectedSymbol === 'function') {
        setSelectedSymbol(uiSym);
      }
      if (openChart) {
        updatePrefs({ view: 'price_book' });
      }
    },
    [setSelectedSymbol, updatePrefs],
  );

  const now = Date.now();
  const rows = useMemo(
    () => Object.values(marketSnapshots ?? {}).filter(row => isNum(row.tickerPrice)),
    [marketSnapshots],
  );
  const symbolOptions = useMemo(() => {
    const set = new Set<string>([selectedSymbol, ...rows.map(r => r.symbol)]);
    return Array.from(set);
  }, [selectedSymbol, rows]);

  const { low24h: low, high24h: high, tickerPrice: last } = snap ?? {};
  const status = receipt(snap?.tickerCloseTime, now, 15000);
  const fresh = freshQuote(snap, now, tickerFeed?.error ?? null);
  const changeTone =
    !fresh || !isNum(snap?.change24hPct) || snap.change24hPct === 0
      ? undefined
      : snap.change24hPct > 0
        ? ('up' as const)
        : ('down' as const);

  const { locale } = useI18n();
  const obsCopy = getObservatoryCopy(locale).liveObs;
  const view = prefs.view;
  const splitLayout = prefs.chartLayout;
  const watchlistOpen = prefs.watchlistOpen;

  const setSplitLayout = (layout: ChartSplitLayout) => updatePrefs({ chartLayout: layout });

  return (
    <div
      className={
        observatoryMode
          ? 'fixed inset-0 z-40 bg-canvas overflow-auto p-4 grid min-w-0 gap-4 content-start'
          : 'grid min-w-0 gap-4'
      }
      data-testid="market-observer-root"
    >
      {/* 1. Slim Precision Instrument Header */}
      <ScreenHead
        title={`${d.title} · ${selectedSymbol}`}
        lede={d.lede}
        actions={
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <select
              aria-label={d.ticker}
              value={selectedSymbol}
              onChange={e => handleSelectSymbol(e.target.value, false)}
              className="border border-line-strong bg-surface px-2.5 py-1 text-xs font-code text-ink"
            >
              {symbolOptions.map(s => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>

            <div className={small}>
              <span className={numeric}>{environment}</span>
              <span className={!backendConnected ? 'text-warn' : ''}>
                {backendConnected ? d.backend : d.disconnected}
              </span>
              <span className={safetyState !== 'NORMAL' ? 'text-warn' : ''}>
                {d.safety} · {safetyState}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                data-testid="observatory-focus-toggle"
                className={`sf-btn sf-btn-sm ${observatoryMode ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                aria-pressed={observatoryMode}
                onClick={() => {
                  setObservatoryMode(v => {
                    const next = !v;
                    if (!next) setAutoCycle(false);
                    return next;
                  });
                }}
              >
                {observatoryMode ? <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" /> : <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />}
                <span>{observatoryMode ? obsCopy.exitObservatory : obsCopy.enterObservatory}</span>
              </button>
              <button
                type="button"
                data-testid="observatory-carousel-toggle"
                className={`sf-btn sf-btn-sm ${autoCycle ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                aria-pressed={autoCycle}
                onClick={() => setAutoCycle(v => !v)}
                title={obsCopy.carouselTitle}
              >
                {autoCycle ? <Pause className="w-3.5 h-3.5" aria-hidden="true" /> : <Play className="w-3.5 h-3.5" aria-hidden="true" />}
                <span>{autoCycle ? `${obsCopy.cyclingPrefix} (${cycleSec}s)` : obsCopy.carouselOff}</span>
              </button>
              {autoCycle && (
                <select
                  aria-label="Carousel interval"
                  className="sf-input text-xs py-0.5 font-code"
                  value={cycleSec}
                  onChange={e => setCycleSec(Number(e.target.value))}
                >
                  <option value={15}>15s</option>
                  <option value={30}>30s</option>
                  <option value={60}>60s</option>
                </select>
              )}
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                aria-pressed={activeTool === 'historical'}
                onClick={() => setActiveTool(cur => (cur === 'historical' ? 'none' : 'historical'))}
              >
                <History className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{d.historicalReplay}</span>
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                aria-pressed={activeTool === 'tape'}
                onClick={() => setActiveTool(cur => (cur === 'tape' ? 'none' : 'tape'))}
              >
                <ScrollText className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{d.tapeReplay}</span>
              </button>
            </div>
          </div>
        }
      >
        <Readout label={selectedSymbol}>
          <ReadoutItem
            lead
            label={d.ticker}
            value={<Tick key={selectedSymbol} value={last} fresh={fresh} />}
            note={`${formatPercent(snap?.change24hPct)} · 24h`}
            tone={changeTone}
          />
          <ReadoutItem
            label={d.mark}
            value={price(snap?.markPrice)}
            note={`${d.index} ${price(snap?.indexPrice)}`}
          />
          <ReadoutItem label={d.basis} value={formatBps(snap?.basisBps)} />
          <ReadoutItem
            label={d.funding}
            value={isNum(snap?.fundingRate8h) ? formatNum(snap.fundingRate8h * 100, 5, '%') : NO_DATA}
            note={`${d.next} ${utcTime(snap?.nextFundingTime, true)} UTC`}
          />
          <ReadoutItem
            label={d.oi}
            value={formatCompactUsd(snap?.openInterestUsd)}
            note={`${formatPercent(snap?.openInterestDelta24h)} · 24h`}
          />
          <ReadoutItem
            label={d.turnover}
            value={formatCompactUsd(snap?.quoteVolume24h).replace('$', '')}
            note="USDT"
          />
          <ReadoutItem
            label={d.range}
            value={isNum(low) && isNum(high) ? `${price(low)} – ${price(high)}` : NO_DATA}
          />
        </Readout>

        <div className={`${small} pt-3`}>
          <span>
            {d.ticker} · <Stamp at={snap?.quotedAt} now={now} error={tickerFeed?.error} />
          </span>
          <span className={status === 'stale' ? 'text-warn' : ''}>
            {d.source} · {utcTime(snap?.tickerCloseTime, true)} UTC {status === 'stale' && d.stale}
          </span>
          <span>
            {d.oi} · <Stamp at={snap?.oiReceivedAt} now={now} ttl={75_000} />
          </span>
        </div>
      </ScreenHead>

      {/* Optional Secondary Forensics Drawers (collapsed by default to preserve visual focus) */}
      {activeTool === 'historical' && (
        <HistoricalReplayDrawer
          onClose={() => setActiveTool('none')}
          onSelectSymbol={sym => handleSelectSymbol(sym, true)}
        />
      )}

      {activeTool === 'tape' && (
        <div className="border border-line bg-surface">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5 bg-canvas">
            <span className="text-xs font-semibold text-ink">{d.tapeReplay}</span>
            <button
              type="button"
              className="sf-btn sf-btn-quiet sf-btn-sm"
              onClick={() => setActiveTool('none')}
              aria-label={d.closeTool}
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
          <div className="p-2">
            <MarketTapeReplay />
          </div>
        </div>
      )}

      {/* 2. 6-View Primary Navigation Bar */}
      <div className="border-y border-line bg-surface px-5 py-3 flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label={d.tabs} className="flex flex-wrap items-center gap-1">
          {VIEW_TABS.map(tab => {
            const active = view === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setAutoCycle(false);
                  updatePrefs({ view: tab.id });
                }}
                className={`px-3 py-1.5 text-xs font-medium whitespace-nowrap border transition-colors ${
                  active
                    ? 'bg-tide-soft text-tide border-tide-border'
                    : 'text-ink-3 border-transparent hover:text-ink hover:bg-hover'
                }`}
              >
                {d[tab.key]}
              </button>
            );
          })}
        </div>

        {view === 'price_book' && (
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Chart layout" className="flex items-center border border-line bg-canvas">
              <button
                type="button"
                aria-pressed={splitLayout === 'split_v'}
                onClick={() => setSplitLayout('split_v')}
                className="px-2 py-1 text-xs inline-flex items-center gap-1 aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
              >
                <Rows2 className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{d.layoutVertical}</span>
              </button>
              <button
                type="button"
                aria-pressed={splitLayout === 'split_h'}
                onClick={() => setSplitLayout('split_h')}
                className="px-2 py-1 text-xs inline-flex items-center gap-1 aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
              >
                <Columns2 className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{d.layoutHorizontal}</span>
              </button>
              <button
                type="button"
                aria-pressed={splitLayout === 'candles'}
                onClick={() => setSplitLayout('candles')}
                className="px-2 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
              >
                {d.layoutCandlesOnly}
              </button>
              <button
                type="button"
                aria-pressed={splitLayout === 'l2'}
                onClick={() => setSplitLayout('l2')}
                className="px-2 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
              >
                {d.layoutHeatmapOnly}
              </button>
            </div>

            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              aria-pressed={fullscreen}
              onClick={() => setFullscreen(v => !v)}
            >
              {fullscreen ? <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" /> : <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{fullscreen ? d.exitFullscreen : d.fullscreen}</span>
            </button>

            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              aria-pressed={watchlistOpen}
              onClick={() => updatePrefs({ watchlistOpen: !watchlistOpen })}
            >
              {watchlistOpen ? <PanelRightClose className="w-3.5 h-3.5" aria-hidden="true" /> : <PanelRightOpen className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{watchlistOpen ? d.hideWatchlist : d.showWatchlist}</span>
            </button>
          </div>
        )}
      </div>

      {/* 3. Adaptive Main Workspace Per View */}
      {view === 'price_book' && (
        <div
          className={
            fullscreen
              ? 'fixed inset-0 z-40 bg-canvas overflow-auto p-4 space-y-3'
              : `grid min-w-0 gap-4 ${watchlistOpen ? 'xl:grid-cols-[minmax(0,1fr)_312px]' : 'grid-cols-1'}`
          }
        >
          {fullscreen && (
            <div className="flex items-center justify-between border-b border-line pb-2">
              <span className={`${numeric} text-sm font-semibold text-ink`}>
                {selectedSymbol} · {d.viewPriceBook}
              </span>
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() => setFullscreen(false)}
              >
                <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{d.exitFullscreen} (Esc)</span>
              </button>
            </div>
          )}

          <div
            className={
              splitLayout === 'split_h'
                ? 'grid min-w-0 gap-4 lg:grid-cols-2 items-start'
                : 'grid min-w-0 gap-4'
            }
          >
            {splitLayout !== 'l2' && (
              <div className="min-w-0">
                {mounted ? (
                  <CandleChart />
                ) : (
                  <div className="sf-panel p-6 text-xs text-ink-3">{d.waiting}</div>
                )}
                <ClosedDistribution
                  frame={selectedTimeframe}
                  bars={!klineError && snap?.symbol === selectedSymbol && snap.klineInterval === selectedTimeframe
                    && (snap.klines?.at(-1)?.timestamp ?? Infinity) <= now ? snap.klines : undefined}
                />
              </div>
            )}

            {splitLayout !== 'candles' && (
              <div className="min-w-0">
                <OrderBookHeatmapPanel
                  compact={splitLayout === 'split_h'}
                  canvasHeight={fullscreen ? 460 : splitLayout === 'split_v' ? 370 : 410}
                />
              </div>
            )}
          </div>

          {!fullscreen && watchlistOpen && (
            <aside className="min-w-0" aria-label={d.breadth}>
              <WatchlistRail
                rows={rows}
                now={now}
                selectedSymbol={selectedSymbol}
                onSelectSymbol={sym => handleSelectSymbol(sym, false)}
                tickerError={tickerFeed?.error ?? null}
                favorites={prefs.favorites}
                onToggleFavorite={handleToggleFavorite}
              />
            </aside>
          )}
        </div>
      )}

      {view === 'screener' && (
        <MarketScreenerPanel
          selectedSymbol={selectedSymbol}
          favorites={prefs.favorites}
          universeFilter={prefs.universeFilter}
          onUniverseFilterChange={f => updatePrefs({ universeFilter: f })}
          onToggleFavorite={handleToggleFavorite}
          onSelectSymbolAndView={(sym, openChart) => handleSelectSymbol(sym, openChart)}
        />
      )}

      {view === 'network' && <AssetRelationshipNetworkPanel />}

      {view === 'regime' && (
        <MarketRegimePanel onSelectSymbol={(sym, openChart) => handleSelectSymbol(sym, openChart)} />
      )}

      {view === 'probability' && <ProbabilisticForecastPanel />}

      {view === 'derivatives' && (
        <DerivativesStructurePanel
          selectedSymbol={selectedSymbol}
          onSelectSymbol={(sym, openChart) => handleSelectSymbol(sym, openChart)}
        />
      )}

      <p className="sf-panel-meta px-1 m-0">{d.viewNote}</p>
    </div>
  );
}
