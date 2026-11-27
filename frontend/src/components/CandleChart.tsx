import React, { useLayoutEffect, useRef, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { TimeFrame, KlineBar, type MarketSymbol } from '../types';
import { formatUsdt, formatPercent, formatCompactUsd, formatBps, formatCountdown, isNum } from '../utils/math';
import { fullHistoryAvailable } from '../utils/klineHistory';
import { Clock, Activity, Sliders, ChevronDown, ChevronUp, History, PenTool, Sparkles } from 'lucide-react';
import { TradingViewChartWidget } from './TradingViewChartWidget';
import { LightweightKlineChart } from './charts/LightweightKlineChart';
import { useI18n } from '../i18n';
import { CHART } from '../theme/chartPalette';
import { Readout, ReadoutItem } from './ui/Readout';
import { CrosshairCorners } from './ui/CrosshairCorners';
import { Tag } from './ui/Tag';
import { klineFreshness } from '../utils/klineFreshness';
import { councilSymbolOptions } from '../utils/councilSymbols';

// Indicators use the shared industry-standard implementations in utils/math (computed in
// LightweightKlineChart): RSI = Wilder smoothing; MACD: DIF = EMA(fast) - EMA(slow), DEA = EMA(signal)
// of DIF, histogram = DIF - DEA (not x2); EMAs are SMA-seeded and warm-up bars are undefined.
type ChartEngine = 'lw' | 'tradingview';

export const CandleChart: React.FC = () => {
  const {
    currentSnapshot,
    selectedSymbol,
    setSelectedSymbol,
    availableSymbols,
    selectedTimeframe,
    setSelectedTimeframe,
    klineError,
    klineHistory,
    loadOlderKlines,
    loadFullKlineHistory,
  } = useSigForge();
  const { t, formatTime } = useI18n();
  const [hoveredBar, setHoveredBar] = useState<KlineBar | null>(null);
  // The contracts the chart can switch to (the backend's symbol list); the funding widget that used to switch it went
  // with the cockpit's funding block on 2026-11-11.
  const symbolOptions = councilSymbolOptions(null, availableSymbols).listed;
  // Switching symbol or timeframe clears the bars until the new ones arrive (the feed never shows the
  // previous symbol's bars under the new one). The placeholder keeps the chart block's last height so
  // nothing below it moves while the new bars load: the switch is seamless.
  const chartBlockRef = useRef<HTMLDivElement>(null);
  const chartBlockHeight = useRef(0);
  useLayoutEffect(() => {
    if (chartBlockRef.current) chartBlockHeight.current = chartBlockRef.current.offsetHeight;
  });

  // Chart engines: 'lw' (lightweight-charts on the backend's bars, default) and 'tradingview'
  // (TradingView widget, its own data). A persisted 'tradingview' choice is honoured; the removed
  // in-house SVG engine ('quant') falls back to 'lw'.
  const [chartEngine, setChartEngine] = useState<ChartEngine>(() => {
    try {
      if (localStorage.getItem('sigforge_chart_engine') === 'tradingview') return 'tradingview';
    } catch {}
    return 'lw';
  });

  const handleSwitchEngine = (engine: ChartEngine) => {
    setChartEngine(engine);
    setHoveredBar(null);
    try {
      localStorage.setItem('sigforge_chart_engine', engine);
    } catch {}
  };

  // No snapshot yet means no real market data: render a loading state, never seeded bars.
  const klines = currentSnapshot?.klines || [];
  const feedFreshness = klineFreshness(klines[klines.length - 1]?.timestamp, selectedTimeframe, Date.now());
  const chartSymbol = currentSnapshot?.symbol ?? selectedSymbol;
  const isDoge = chartSymbol === 'DOGE/USDT';
  const isXrp = chartSymbol === 'XRP/USDT';
  const decimals = isDoge ? 4 : isXrp ? 3 : 1;

  // Sub-panel Indicators Mode & Adjustable Parameters
  const [subIndicatorMode, setSubIndicatorMode] = useState<'rsi' | 'macd' | 'both'>('both');
  const [maMode, setMaMode] = useState<'sma' | 'ema'>('sma');
  const [showBB, setShowBB] = useState<boolean>(false);
  const [showIndicatorSettings, setShowIndicatorSettings] = useState<boolean>(false);

  // Adjustable RSI Parameters
  const [rsiPeriod, setRsiPeriod] = useState<number>(14);
  const [rsiOverbought, setRsiOverbought] = useState<number>(70);
  const [rsiOversold, setRsiOversold] = useState<number>(30);

  // Adjustable MACD Parameters
  const [macdFast, setMacdFast] = useState<number>(12);
  const [macdSlow, setMacdSlow] = useState<number>(26);
  const [macdSignal, setMacdSignal] = useState<number>(9);

  const activeBar = hoveredBar || klines[klines.length - 1];
  const showFullHistory = fullHistoryAvailable(selectedTimeframe) && !klineHistory.complete;
  const historyBusy = klineHistory.loadingOlder || klineHistory.loadingAll;

  return (
    <section className="sf-panel relative p-0" aria-label={chartSymbol}>
      <CrosshairCorners />
      <div className="overflow-hidden">
      {/* The price is what this panel is about: one readout rail, then the controls on one line */}
      <div className="px-6 pt-5 pb-4 space-y-4">
        <Readout label={chartSymbol}>
          <ReadoutItem
            lead
            label={chartSymbol}
            value={
              <>
                {formatUsdt(currentSnapshot?.lastPrice, decimals)}
                <span
                  className={`ml-2 text-[14px] font-semibold ${
                    !currentSnapshot || !isNum(currentSnapshot.change24hPct)
                      ? 'text-ink-4'
                      : currentSnapshot.change24hPct >= 0
                      ? 'text-up'
                      : 'text-down'
                  }`}
                >
                  {formatPercent(currentSnapshot?.change24hPct)}
                </span>
              </>
            }
            note={
              <span className="flex flex-wrap gap-x-4 gap-y-0.5 tabular-nums">
                <span>{t('chart.mark', { price: formatUsdt(currentSnapshot?.markPrice, decimals) })}</span>
                <span>{t('chart.index', { price: formatUsdt(currentSnapshot?.indexPrice, decimals) })}</span>
                <span>
                  {t('chart.high24h')}<span className="text-ink-2">{formatUsdt(currentSnapshot?.high24h, decimals)}</span>
                </span>
                <span>
                  {t('chart.low24h')}<span className="text-ink-2">{formatUsdt(currentSnapshot?.low24h, decimals)}</span>
                </span>
              </span>
            }
          />
          <ReadoutItem
            label={t('chart.funding')}
            value={currentSnapshot && isNum(currentSnapshot.fundingRate8h) ? `${(currentSnapshot.fundingRate8h * 100).toFixed(4)}%` : '--'}
            note={
              <span className="flex flex-wrap items-center gap-x-2">
                {currentSnapshot && isNum(currentSnapshot.fundingRate8h) && (
                  <span>({currentSnapshot.fundingRate8h >= 0 ? t('chart.longPays') : t('chart.shortPays')})</span>
                )}
                <span className="inline-flex items-center gap-1 tabular-nums">
                  <Clock className="w-3 h-3" aria-hidden="true" />
                  {formatCountdown(currentSnapshot?.nextFundingTime)}
                </span>
              </span>
            }
          />
          <ReadoutItem
            label={t('chart.oi')}
            value={formatCompactUsd(currentSnapshot?.openInterestUsd)}
            note={
              <span
                className={
                  !currentSnapshot || !isNum(currentSnapshot.openInterestDelta24h)
                    ? 'text-ink-4'
                    : currentSnapshot.openInterestDelta24h >= 0
                    ? 'text-up'
                    : 'text-down'
                }
              >
                {formatPercent(currentSnapshot?.openInterestDelta24h)}
              </span>
            }
          />
          <ReadoutItem label={t('chart.basis')} value={formatBps(currentSnapshot?.basisBps)} />
        </Readout>

        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Binance feed state: "live" only while the newest bar is fresh (DESIGN.md: The Bound-Indicator Rule) */}
          <span role="status" className="flex flex-wrap items-center gap-2">
            {klines.length > 0 && feedFreshness === 'fresh' ? (
              <Tag tone="up">{t('chart.liveFeed', { tf: selectedTimeframe })}</Tag>
            ) : klines.length > 0 ? (
              <Tag tone="warn">
                {feedFreshness === 'stale' ? t('chart.staleFeed', { tf: selectedTimeframe }) : t('chart.unknownFeed', { tf: selectedTimeframe })}
              </Tag>
            ) : (
              <Tag>{t('chart.waiting', { tf: selectedTimeframe })}</Tag>
            )}
            {/* A failed refresh keeps the bars already shown and says so */}
            {klines.length > 0 && klineError && chartEngine === 'lw' && (
              <Tag tone="warn">{t('chart.history.refreshFailed', { error: klineError })}</Tag>
            )}
          </span>

          <div className="flex flex-wrap items-center gap-2 min-w-0">
          {/* Contract of the chart and the readings above it */}
          <label className="inline-flex items-center gap-2 text-[13px] text-ink-3" title={t('chart.symbolPickTitle')}>
            <span>{t('chart.symbolPick')}</span>
            <select
              value={selectedSymbol}
              onChange={e => e.target.value && setSelectedSymbol(e.target.value as MarketSymbol)}
              disabled={symbolOptions.length === 0}
              className="sf-field min-w-[8.5rem]"
            >
              {!symbolOptions.includes(selectedSymbol) && <option value={selectedSymbol}>{selectedSymbol}</option>}
              {symbolOptions.map(sym => (
                <option key={sym} value={sym}>{sym}</option>
              ))}
            </select>
          </label>

          {/* Timeframe selector (1s, 1m, 5m, 15m, 1h, 4h, 1d, 1w, 1M, 6M, 12M) */}
          <div className="sf-seg">
            {[
              { tf: '1s' as TimeFrame, label: '1s' },
              { tf: '1m' as TimeFrame, label: '1m' },
              { tf: '5m' as TimeFrame, label: '5m' },
              { tf: '15m' as TimeFrame, label: '15m' },
              { tf: '1h' as TimeFrame, label: '1h' },
              { tf: '4h' as TimeFrame, label: '4h' },
              { tf: '1d' as TimeFrame, label: '1d' },
              { tf: '1w' as TimeFrame, label: '1w' },
              { tf: '1M' as TimeFrame, label: t('chart.tf.1M') },
              { tf: '6M' as TimeFrame, label: t('chart.tf.6M') },
              { tf: '12M' as TimeFrame, label: t('chart.tf.12M') },
            ].map(({ tf, label }) => (
              <button
                type="button"
                key={tf}
                onClick={() => setSelectedTimeframe(tf)}
                aria-pressed={selectedTimeframe === tf}
                className="tabular-nums"
                title={t('chart.tf.switch', { tf: label })}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Chart engine: lightweight-charts on the backend's bars (default), the TradingView widget */}
          <div className="sf-seg">
            <button
              type="button"
              onClick={() => handleSwitchEngine('lw')}
              aria-pressed={chartEngine === 'lw'}
              className="inline-flex items-center gap-1.5"
              title={t('chart.engine.lwTitle')}
            >
              <Sparkles className="w-3 h-3" aria-hidden="true" />
              <span>{t('chart.engine.lw')}</span>
            </button>
            <button
              type="button"
              onClick={() => handleSwitchEngine('tradingview')}
              aria-pressed={chartEngine === 'tradingview'}
              className="inline-flex items-center gap-1.5"
              title={t('chart.engine.tvTitle')}
            >
              <PenTool className="w-3 h-3" aria-hidden="true" />
              <span>{t('chart.engine.tv')}</span>
            </button>
          </div>
          </div>
        </div>
      </div>

      {chartEngine === 'tradingview' ? (
        <div className="border-t border-line">
          <TradingViewChartWidget
            symbol={chartSymbol}
            timeframe={selectedTimeframe}
            height={620}
          />
        </div>
      ) : klines.length === 0 ? (
        <div
          className="min-h-72 px-6 flex flex-col items-center justify-center text-center text-xs text-ink-3 sf-chart-ground border-t border-line gap-1.5"
          style={chartBlockHeight.current ? { minHeight: chartBlockHeight.current } : undefined}
        >
          <Activity className={`w-5 h-5 ${klineError ? 'text-warn' : 'text-ink-4'}`} aria-hidden="true" />
          {klineError ? (
            <>
              <span className="text-[14px] font-semibold text-warn">{t('chart.noCandles', { symbol: chartSymbol, tf: selectedTimeframe })}</span>
              <span>{t('chart.pickAnother')}</span>
              <span className="mt-1 max-w-[72ch] font-code text-[12px] text-ink-4 break-all">{klineError}</span>
            </>
          ) : (
            <>
              <span>{t('chart.loading', { symbol: chartSymbol, tf: selectedTimeframe })}</span>
              <span className="text-[13px] text-ink-4">{t('chart.noChartYet')}</span>
            </>
          )}
        </div>
      ) : (
        <div ref={chartBlockRef}>
          {/* Crosshair readout and the loaded history */}
          <div className="px-6 py-2 border-t border-line flex flex-wrap items-center justify-between gap-2 text-xs text-ink-3 tabular-nums">
        <div className="flex items-center gap-x-4 overflow-x-auto min-w-0">
          {activeBar && (
            <>
              <span className="text-ink-2 font-semibold whitespace-nowrap">
                {['1s', '1m', '5m', '15m'].includes(selectedTimeframe)
                  ? formatTime(activeBar.timestamp)
                  : ['1h', '4h'].includes(selectedTimeframe)
                  ? `${new Date(activeBar.timestamp).getMonth() + 1}/${new Date(activeBar.timestamp).getDate()} ${formatTime(activeBar.timestamp, false)}`
                  : new Date(activeBar.timestamp).toISOString().split('T')[0]}
              </span>
              <span className="whitespace-nowrap">{t('chart.readout.o')}<span className="text-ink">{formatUsdt(activeBar.open, decimals)}</span></span>
              <span className="whitespace-nowrap">{t('chart.readout.h')}<span className="text-ink">{formatUsdt(activeBar.high, decimals)}</span></span>
              <span className="whitespace-nowrap">{t('chart.readout.l')}<span className="text-ink">{formatUsdt(activeBar.low, decimals)}</span></span>
              <span className="whitespace-nowrap">{t('chart.readout.c')}<span className={activeBar.close >= activeBar.open ? 'text-up' : 'text-down'}>
                {formatUsdt(activeBar.close, decimals)}
              </span></span>
              <span className="whitespace-nowrap">{t('chart.readout.vol')}<span className="text-ink">{formatCompactUsd(activeBar.volume)}</span></span>
              {/* Series legend in the series' own chart colours (theme/chartPalette.ts) */}
              {activeBar.ma20 && (
                <span className="inline-flex items-center gap-1.5 font-semibold text-ink-2 whitespace-nowrap">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.ma20 }} aria-hidden="true" />
                  {maMode === 'ema' ? 'EMA20' : 'MA20'}: {formatUsdt(activeBar.ma20, decimals)}
                </span>
              )}
              {activeBar.ma50 && (
                <span className="inline-flex items-center gap-1.5 font-semibold text-ink-2 whitespace-nowrap">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.ma50 }} aria-hidden="true" />
                  {maMode === 'ema' ? 'EMA50' : 'MA50'}: {formatUsdt(activeBar.ma50, decimals)}
                </span>
              )}
              {activeBar.rsi !== undefined && (
                <span className="inline-flex items-center gap-1.5 font-semibold text-ink-2 whitespace-nowrap">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.rsi }} aria-hidden="true" />
                  RSI(14): {activeBar.rsi.toFixed(1)}
                </span>
              )}
            </>
          )}
        </div>

        {/* History: how far back the loaded bars go, and the way back to the listing day */}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]">
          <span className="text-ink-4">
            {t('chart.history.loaded', {
              n: klines.length,
              date: new Date(klines[0].timestamp).toISOString().slice(0, 10),
            })}
          </span>
          <span className={klineHistory.error ? 'text-warn' : 'text-ink-4'} role="status">
            {klineHistory.error
              ? t('chart.history.failed', { error: klineHistory.error })
              : historyBusy
              ? t('chart.history.loading')
              : klineHistory.complete
              ? t('chart.history.complete')
              : t('chart.history.more')}
          </span>
          {showFullHistory && (
            <button
              type="button"
              onClick={loadFullKlineHistory}
              disabled={historyBusy}
              className="sf-btn sf-btn-secondary sf-btn-sm"
              title={t('chart.history.allTitle', { symbol: chartSymbol, tf: selectedTimeframe })}
            >
              <History className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{t('chart.history.all')}</span>
            </button>
          )}
        </div>
      </div>

      <div className="p-2 sf-chart-ground">
        <LightweightKlineChart
          bars={klines}
          decimals={decimals}
          subMode={subIndicatorMode}
          rsiPeriod={rsiPeriod}
          rsiBands={[rsiOversold, rsiOverbought]}
          macd={[macdFast, macdSlow, macdSignal]}
          maMode={maMode}
          showBB={showBB}
          onHoverBar={setHoveredBar}
          onReachStart={loadOlderKlines}
          fitAllToken={klineHistory.fitAllToken}
        />
      </div>

      {/* Sub-Panel Indicator Header & Switcher */}
      <div className="border-t border-line px-6 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-ink-4 text-[13px]">
            {t('chart.sub.label')}
          </span>
          <div className="sf-seg">
            <button
              type="button"
              onClick={() => setSubIndicatorMode('both')}
              aria-pressed={subIndicatorMode === 'both'}
            >
              {t('chart.sub.both')}
            </button>
            <button
              type="button"
              onClick={() => setSubIndicatorMode('macd')}
              aria-pressed={subIndicatorMode === 'macd'}
            >
              {t('chart.sub.macd')}
            </button>
            <button
              type="button"
              onClick={() => setSubIndicatorMode('rsi')}
              aria-pressed={subIndicatorMode === 'rsi'}
            >
              {t('chart.sub.rsi')}
            </button>
          </div>

          <div className="sf-seg">
            <button
              type="button"
              onClick={() => setMaMode('sma')}
              aria-pressed={maMode === 'sma'}
            >
              SMA 20/50
            </button>
            <button
              type="button"
              onClick={() => setMaMode('ema')}
              aria-pressed={maMode === 'ema'}
            >
              EMA 20/50
            </button>
            <button
              type="button"
              onClick={() => setShowBB(v => !v)}
              aria-pressed={showBB}
            >
              BB(20,2)
            </button>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowIndicatorSettings(!showIndicatorSettings)}
          aria-expanded={showIndicatorSettings}
          className="sf-btn sf-btn-secondary sf-btn-sm"
          title={t('chart.sub.tuneTitle')}
        >
          <Sliders className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{t('chart.sub.tune')}</span>
          {showIndicatorSettings ? <ChevronUp className="w-3 h-3" aria-hidden="true" /> : <ChevronDown className="w-3 h-3" aria-hidden="true" />}
        </button>
      </div>

      {/* Indicator settings: two groups side by side, ruled apart, no inner boxes */}
      {showIndicatorSettings && (
        <div className="px-6 py-4 bg-inset border-t border-line grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-5 text-xs">
          {/* RSI Settings */}
          <div role="group" aria-label={t('chart.sub.rsiTitle')} className="min-w-0 space-y-3">
            <div className="flex items-baseline justify-between gap-3">
              <h4 className="sf-subhead">
                {t('chart.sub.rsiTitle')}
              </h4>
              <button
                type="button"
                onClick={() => {
                  setRsiPeriod(14);
                  setRsiOverbought(70);
                  setRsiOversold(30);
                }}
                className="text-[13px] text-ink-3 hover:text-ink underline"
              >
                {t('chart.sub.resetDefaults')}
              </button>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.period')}</span>
                <input
                  type="number"
                  min="2"
                  max="50"
                  value={rsiPeriod}
                  onChange={e => setRsiPeriod(Math.max(2, Math.min(50, parseInt(e.target.value) || 14)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.overbought')}</span>
                <input
                  type="number"
                  min="50"
                  max="95"
                  value={rsiOverbought}
                  onChange={e => setRsiOverbought(Math.max(50, Math.min(95, parseInt(e.target.value) || 70)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.oversold')}</span>
                <input
                  type="number"
                  min="5"
                  max="50"
                  value={rsiOversold}
                  onChange={e => setRsiOversold(Math.max(5, Math.min(50, parseInt(e.target.value) || 30)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
            </div>
          </div>

          {/* MACD Settings */}
          <div role="group" aria-label={t('chart.sub.macdTitle')} className="min-w-0 space-y-3 md:pl-8 md:border-l border-line">
            <div className="flex items-baseline justify-between gap-3">
              <h4 className="sf-subhead">
                {t('chart.sub.macdTitle')}
              </h4>
              <button
                type="button"
                onClick={() => {
                  setMacdFast(12);
                  setMacdSlow(26);
                  setMacdSignal(9);
                }}
                className="text-[13px] text-ink-3 hover:text-ink underline"
              >
                {t('chart.sub.resetDefaults')}
              </button>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.fast')}</span>
                <input
                  type="number"
                  min="3"
                  max="50"
                  value={macdFast}
                  onChange={e => setMacdFast(Math.max(3, Math.min(50, parseInt(e.target.value) || 12)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.slow')}</span>
                <input
                  type="number"
                  min="5"
                  max="100"
                  value={macdSlow}
                  onChange={e => setMacdSlow(Math.max(5, Math.min(100, parseInt(e.target.value) || 26)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
              <label className="min-w-0">
                <span className="sf-label">{t('chart.sub.signal')}</span>
                <input
                  type="number"
                  min="2"
                  max="30"
                  value={macdSignal}
                  onChange={e => setMacdSignal(Math.max(2, Math.min(30, parseInt(e.target.value) || 9)))}
                  className="sf-field tabular-nums font-semibold"
                />
              </label>
            </div>
          </div>
        </div>
      )}

        </div>
      )}
      </div>
    </section>
  );
};
