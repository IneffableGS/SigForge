import React, { useState, useMemo, useRef, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { TimeFrame, KlineBar } from '../types';
import { formatUsdt, formatPercent, formatCompactUsd, formatBps, calculateRSI, calculateMACD, formatCountdown, isNum } from '../utils/math';
import { Clock, ZoomIn, ZoomOut, RotateCcw, ArrowRightToLine, Activity, Sliders, Settings, ChevronDown, ChevronUp, BarChart2, Zap, PenTool, Sparkles } from 'lucide-react';
import { TradingViewChartWidget } from './TradingViewChartWidget';
import { LightweightKlineChart } from './charts/LightweightKlineChart';
import { useI18n } from '../i18n';
import { CHART } from '../theme/chartPalette';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { klineFreshness } from '../utils/klineFreshness';

// Indicators use the shared industry-standard implementations in utils/math:
// RSI = Wilder smoothing; MACD: DIF = EMA(fast) - EMA(slow), DEA = EMA(signal) of DIF,
// histogram = DIF - DEA (not x2); EMAs are SMA-seeded and warm-up bars are undefined.
type Series = (number | undefined)[];

function lastDefined(values: Series): number | undefined {
  for (let i = values.length - 1; i >= 0; i--) {
    const v = values[i];
    if (v !== undefined && Number.isFinite(v)) return v;
  }
  return undefined;
}

type ChartEngine = 'lw' | 'quant' | 'tradingview';

export const CandleChart: React.FC = () => {
  const { currentSnapshot, selectedSymbol, selectedTimeframe, setSelectedTimeframe, klineError } = useSigForge();
  const { t, formatTime } = useI18n();
  const [hoveredBar, setHoveredBar] = useState<KlineBar | null>(null);

  // Chart engines: 'lw' (lightweight-charts, default), 'quant' (hand-drawn SVG),
  // 'tradingview' (TradingView widget). A persisted 'quant'/'tradingview' choice is honoured.
  const [chartEngine, setChartEngine] = useState<ChartEngine>(() => {
    try {
      const saved = localStorage.getItem('sigforge_chart_engine');
      if (saved === 'lw' || saved === 'tradingview' || saved === 'quant') return saved;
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

  // Zoom and Pan States
  // zoomBars: how many bars visible in the viewport (between 12 and klines.length)
  const [zoomBars, setZoomBars] = useState<number>(45);
  // panOffset: how many bars back from the newest bar (0 = latest bars)
  const [panOffset, setPanOffset] = useState<number>(0);
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [dragStartX, setDragStartX] = useState<number>(0);

  // Sub-panel Indicators Mode & Adjustable Parameters
  const [subIndicatorMode, setSubIndicatorMode] = useState<'rsi' | 'macd' | 'both'>('both');
  const [showIndicatorSettings, setShowIndicatorSettings] = useState<boolean>(false);

  // Adjustable RSI Parameters
  const [rsiPeriod, setRsiPeriod] = useState<number>(14);
  const [rsiOverbought, setRsiOverbought] = useState<number>(70);
  const [rsiOversold, setRsiOversold] = useState<number>(30);

  // Adjustable MACD Parameters
  const [macdFast, setMacdFast] = useState<number>(12);
  const [macdSlow, setMacdSlow] = useState<number>(26);
  const [macdSignal, setMacdSignal] = useState<number>(9);

  const containerRef = useRef<HTMLDivElement>(null);

  // When timeframe or symbol changes, reset pan to latest
  useEffect(() => {
    setPanOffset(0);
  }, [selectedTimeframe, chartSymbol]);

  // Compute the visible window of bars
  const visibleKlines = useMemo(() => {
    if (!klines || klines.length === 0) return [];
    const total = klines.length;
    const count = Math.max(10, Math.min(zoomBars, total));
    // panOffset 0 means showing the latest `count` bars
    const endIndex = Math.max(count, total - panOffset);
    const startIndex = Math.max(0, endIndex - count);
    return klines.slice(startIndex, endIndex);
  }, [klines, zoomBars, panOffset]);

  // Compute price & volume boundaries for currently visible bars
  const { minPrice, maxPrice, priceRange, maxVol } = useMemo(() => {
    if (!visibleKlines || visibleKlines.length === 0) {
      return { minPrice: 0, maxPrice: 100, priceRange: 100, maxVol: 100 };
    }
    let min = Infinity;
    let max = -Infinity;
    let maxV = 0;

    visibleKlines.forEach(bar => {
      if (bar.low < min) min = bar.low;
      if (bar.high > max) max = bar.high;
      if (bar.ma20 && bar.ma20 < min) min = bar.ma20;
      if (bar.ma20 && bar.ma20 > max) max = bar.ma20;
      if (bar.ma50 && bar.ma50 < min) min = bar.ma50;
      if (bar.ma50 && bar.ma50 > max) max = bar.ma50;
      if (bar.volume > maxV) maxV = bar.volume;
    });

    const padding = (max - min) * 0.06 || 1;
    return {
      minPrice: min - padding,
      maxPrice: max + padding,
      priceRange: max - min + padding * 2 || 1,
      maxVol: maxV || 1,
    };
  }, [visibleKlines]);

  const chartWidth = 900;
  const chartHeight = 340;
  const volHeight = 70;
  const rsiHeight = 80;

  // Generate SVG path for MA lines on visible bars
  const getLinePath = (values: (number | undefined)[]) => {
    let path = '';
    const step = chartWidth / (values.length - 1 || 1);

    values.forEach((val, idx) => {
      if (val === undefined) return;
      const x = idx * step;
      const y = chartHeight - ((val - minPrice) / priceRange) * chartHeight;
      if (!path) path = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
      else path += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
    });
    return path;
  };

  const ma20Path = useMemo(
    () => getLinePath(visibleKlines.map(k => k.ma20)),
    [visibleKlines, minPrice, priceRange]
  );
  const ma50Path = useMemo(
    () => getLinePath(visibleKlines.map(k => k.ma50)),
    [visibleKlines, minPrice, priceRange]
  );

  const macdHeight = 85;

  // Compute full series for dynamic indicators
  const fullRsiSeries: Series = useMemo(() => {
    return calculateRSI(klines.map(b => b.close), rsiPeriod);
  }, [klines, rsiPeriod]);

  const fullMacdSeries = useMemo(() => {
    const { macd, signal, hist } = calculateMACD(klines.map(b => b.close), macdFast, macdSlow, macdSignal);
    return { macd, signal, histogram: hist };
  }, [klines, macdFast, macdSlow, macdSignal]);

  const visibleRsi = useMemo(() => {
    if (!klines || klines.length === 0) return [];
    const total = klines.length;
    const count = Math.max(10, Math.min(zoomBars, total));
    const endIndex = Math.max(count, total - panOffset);
    const startIndex = Math.max(0, endIndex - count);
    return fullRsiSeries.slice(startIndex, endIndex);
  }, [fullRsiSeries, klines.length, zoomBars, panOffset]);

  const visibleMacd = useMemo((): { macd: Series; signal: Series; histogram: Series } => {
    if (!klines || klines.length === 0) return { macd: [], signal: [], histogram: [] };
    const total = klines.length;
    const count = Math.max(10, Math.min(zoomBars, total));
    const endIndex = Math.max(count, total - panOffset);
    const startIndex = Math.max(0, endIndex - count);
    return {
      macd: fullMacdSeries.macd.slice(startIndex, endIndex),
      signal: fullMacdSeries.signal.slice(startIndex, endIndex),
      histogram: fullMacdSeries.histogram.slice(startIndex, endIndex),
    };
  }, [fullMacdSeries, klines.length, zoomBars, panOffset]);

  // Dynamic RSI path on visible bars
  const rsiPath = useMemo(() => {
    let path = '';
    const step = chartWidth / (visibleRsi.length - 1 || 1);
    visibleRsi.forEach((r, idx) => {
      if (r === undefined || isNaN(r)) return;
      const x = idx * step;
      const y = rsiHeight - (r / 100) * rsiHeight;
      if (!path) path = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
      else path += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
    });
    return path;
  }, [visibleRsi]);

  // MACD scaling and paths
  const { absMaxMacd } = useMemo(() => {
    const allVals = [
      ...visibleMacd.macd,
      ...visibleMacd.signal,
      ...visibleMacd.histogram,
    ].filter((v): v is number => typeof v === 'number' && !isNaN(v));
    if (allVals.length === 0) return { absMaxMacd: 1 };
    const maxVal = Math.max(...allVals.map(Math.abs));
    return { absMaxMacd: Math.max(maxVal * 1.15, 0.001) };
  }, [visibleMacd]);

  const getMacdLinePath = (values: Series) => {
    let path = '';
    const step = chartWidth / (values.length - 1 || 1);
    const zeroY = macdHeight / 2;
    values.forEach((v, idx) => {
      if (v === undefined || isNaN(v)) return;
      const x = idx * step;
      const y = zeroY - (v / absMaxMacd) * (zeroY * 0.88);
      if (!path) path = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
      else path += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
    });
    return path;
  };

  const macdLinePath = useMemo(
    () => getMacdLinePath(visibleMacd.macd),
    [visibleMacd.macd, absMaxMacd]
  );

  const macdSignalPath = useMemo(
    () => getMacdLinePath(visibleMacd.signal),
    [visibleMacd.signal, absMaxMacd]
  );

  // Mouse wheel zoom handler
  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const zoomStep = 4;
    if (e.deltaY < 0) {
      // Zoom IN (fewer visible bars)
      setZoomBars(prev => Math.max(12, prev - zoomStep));
    } else {
      // Zoom OUT (more visible bars)
      setZoomBars(prev => Math.min(klines.length || 100, prev + zoomStep));
    }
  };

  // Drag to pan handlers
  const handleMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return; // left click only
    setIsDragging(true);
    setDragStartX(e.clientX);
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDragging) return;
    const dx = e.clientX - dragStartX;
    const totalBars = klines.length || 100;
    const containerWidth = containerRef.current?.clientWidth || chartWidth;
    const barWidthPx = containerWidth / Math.max(zoomBars, 1);
    const barsShift = Math.round(dx / barWidthPx);

    if (barsShift !== 0) {
      setPanOffset(prev => {
        const next = prev + barsShift;
        return Math.max(0, Math.min(totalBars - zoomBars, next));
      });
      setDragStartX(e.clientX);
    }
  };

  const handleMouseUp = () => {
    setIsDragging(false);
  };

  const handleZoomIn = () => {
    setZoomBars(prev => Math.max(12, prev - 8));
  };

  const handleZoomOut = () => {
    setZoomBars(prev => Math.min(klines.length || 100, prev + 8));
  };

  const handleResetZoom = () => {
    setZoomBars(45);
    setPanOffset(0);
  };

  const activeBar =
    hoveredBar ||
    (chartEngine === 'quant' ? visibleKlines[visibleKlines.length - 1] : undefined) ||
    klines[klines.length - 1];

  return (
    <section className="sf-panel p-0 overflow-hidden" aria-label={chartSymbol}>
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
          <span role="status">
            {klines.length > 0 && feedFreshness === 'fresh' ? (
              <Tag tone="up">{t('chart.liveFeed', { tf: selectedTimeframe })}</Tag>
            ) : klines.length > 0 ? (
              <Tag tone="warn">
                {feedFreshness === 'stale' ? t('chart.staleFeed', { tf: selectedTimeframe }) : t('chart.unknownFeed', { tf: selectedTimeframe })}
              </Tag>
            ) : (
              <Tag>{t('chart.waiting', { tf: selectedTimeframe })}</Tag>
            )}
          </span>

          <div className="flex flex-wrap items-center gap-2 min-w-0">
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

          {/* Chart engine: lightweight-charts (default), the in-house SVG engine, the TradingView widget */}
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
              onClick={() => handleSwitchEngine('quant')}
              aria-pressed={chartEngine === 'quant'}
              className="inline-flex items-center gap-1.5"
              title={t('chart.engine.quantTitle')}
            >
              <Zap className="w-3 h-3" aria-hidden="true" />
              <span>{t('chart.engine.quant')}</span>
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
        <div className="h-72 px-6 flex flex-col items-center justify-center text-center text-xs text-ink-3 bg-inset border-t border-line gap-1.5">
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
        <>
          {/* Floating Crosshair Indicator Bar & Zoom Controls Toolbar */}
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
                  MA20: {formatUsdt(activeBar.ma20, decimals)}
                </span>
              )}
              {activeBar.ma50 && (
                <span className="inline-flex items-center gap-1.5 font-semibold text-ink-2 whitespace-nowrap">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.ma50 }} aria-hidden="true" />
                  MA50: {formatUsdt(activeBar.ma50, decimals)}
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

        {/* Interactive Mouse Zoom & Pan Controls (quant engine; lightweight-charts has its own) */}
        {chartEngine === 'quant' && (
        <div className="flex items-center gap-2 text-[13px]">
          <span className="text-ink-4 hidden md:inline">
            {t('chart.zoom.label')}<strong className="text-ink font-semibold">{visibleKlines.length}</strong> / {klines.length}{t('chart.zoom.bars')}
            <span className="ml-1.5">{t('chart.zoom.hint')}</span>
          </span>

          <div className="sf-seg">
            <button
              type="button"
              onClick={handleZoomIn}
              className="inline-flex items-center"
              title={t('chart.zoom.in')}
              aria-label={t('chart.zoom.in')}
            >
              <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={handleZoomOut}
              className="inline-flex items-center"
              title={t('chart.zoom.out')}
              aria-label={t('chart.zoom.out')}
            >
              <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={handleResetZoom}
              className="inline-flex items-center gap-1"
              title={t('chart.zoom.resetTitle')}
            >
              <RotateCcw className="w-3 h-3" aria-hidden="true" />
              <span>{t('chart.zoom.reset')}</span>
            </button>
            {panOffset > 0 && (
              <button
                type="button"
                onClick={() => setPanOffset(0)}
                data-active=""
                className="inline-flex items-center gap-1"
                title={t('chart.zoom.latestTitle')}
              >
                <ArrowRightToLine className="w-3 h-3" aria-hidden="true" />
                <span>{t('chart.zoom.latest')}</span>
              </button>
            )}
          </div>
        </div>
        )}
      </div>

      {chartEngine === 'lw' && (
        <div className="p-2 bg-inset">
          <LightweightKlineChart
            bars={klines}
            decimals={decimals}
            subMode={subIndicatorMode}
            rsiPeriod={rsiPeriod}
            rsiBands={[rsiOversold, rsiOverbought]}
            macd={[macdFast, macdSlow, macdSignal]}
            onHoverBar={setHoveredBar}
          />
        </div>
      )}

      {/* Main SVG Candlestick Canvas with Wheel Zoom & Drag Pan */}
      {chartEngine === 'quant' && (
      <div
        ref={containerRef}
        onWheel={handleWheel}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={() => {
          setHoveredBar(null);
          setIsDragging(false);
        }}
        className={`relative p-2 bg-inset select-none ${
          isDragging ? 'cursor-grabbing' : 'cursor-crosshair'
        }`}
      >
        <svg
          role="img"
          aria-label={`${chartSymbol} ${selectedTimeframe}`}
          viewBox={`0 0 ${chartWidth} ${chartHeight}`}
          className="w-full h-72 block overflow-visible"
        >
          {/* Grid lines (horizontal) */}
          {[0.2, 0.4, 0.6, 0.8].map(ratio => {
            const y = chartHeight * ratio;
            const price = maxPrice - ratio * priceRange;
            return (
              <g key={ratio}>
                <line
                  x1="0"
                  y1={y}
                  x2={chartWidth}
                  y2={y}
                  stroke={CHART.grid}
                  strokeDasharray="4 4"
                  strokeWidth="1"
                />
                <text
                  x={chartWidth - 8}
                  y={y - 4}
                  fill={CHART.label}
                  fontSize="11"
                  fontFamily={CHART.font}
                  textAnchor="end"
                >
                  {formatUsdt(price, decimals)}
                </text>
              </g>
            );
          })}

          {/* Volume sub-layer in background of bottom section */}
          {visibleKlines.map((bar, idx) => {
            const step = chartWidth / (visibleKlines.length || 1);
            const x = idx * step + step * 0.12;
            const barWidth = Math.max(step * 0.76, 2);
            const vHeight = (bar.volume / maxVol) * volHeight;
            const y = chartHeight - vHeight;
            const isGreen = bar.close >= bar.open;

            return (
              <rect
                key={`vol-${idx}`}
                x={x}
                y={y}
                width={barWidth}
                height={vHeight}
                fill={isGreen ? CHART.up : CHART.down}
                opacity={0.22}
              />
            );
          })}

          {/* Candlesticks & Wicks */}
          {visibleKlines.map((bar, idx) => {
            const step = chartWidth / (visibleKlines.length || 1);
            const x = idx * step + step * 0.12;
            const centerX = idx * step + step * 0.5;
            const barWidth = Math.max(step * 0.76, 2);

            const openY = chartHeight - ((bar.open - minPrice) / priceRange) * chartHeight;
            const closeY = chartHeight - ((bar.close - minPrice) / priceRange) * chartHeight;
            const highY = chartHeight - ((bar.high - minPrice) / priceRange) * chartHeight;
            const lowY = chartHeight - ((bar.low - minPrice) / priceRange) * chartHeight;

            const isGreen = bar.close >= bar.open;
            const candleTop = Math.min(openY, closeY);
            const candleHeight = Math.max(Math.abs(closeY - openY), 1.5);
            const color = isGreen ? CHART.up : CHART.down;

            return (
              <g
                key={`bar-${idx}`}
                onMouseEnter={() => setHoveredBar(bar)}
                className="hover:opacity-80 transition-opacity"
              >
                {/* Wick */}
                <line
                  x1={centerX}
                  y1={highY}
                  x2={centerX}
                  y2={lowY}
                  stroke={color}
                  strokeWidth={Math.max(1.2, barWidth * 0.18)}
                />
                {/* Body */}
                <rect
                  x={x}
                  y={candleTop}
                  width={barWidth}
                  height={candleHeight}
                  fill={color}
                  rx="0.5"
                />
              </g>
            );
          })}

          {/* Overlay Lines: MA20 & MA50 */}
          {ma20Path && <path d={ma20Path} fill="none" stroke={CHART.ma20} strokeWidth="1.6" opacity={0.95} />}
          {ma50Path && <path d={ma50Path} fill="none" stroke={CHART.ma50} strokeWidth="1.6" opacity={0.9} />}
        </svg>

        {/* Indicator legend bottom */}
        <div className="mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-[13px] px-2 text-ink-4 border-t border-line pt-1 tabular-nums">
          <div className="flex flex-wrap items-center gap-x-4">
            {/* Swatches in the series' own chart colours (theme/chartPalette.ts) */}
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.ma20 }} aria-hidden="true"></span> {t('chart.legend.ma20')}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.ma50 }} aria-hidden="true"></span> {t('chart.legend.ma50')}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-sm" style={{ background: CHART.upVolume }} aria-hidden="true"></span> {t('chart.legend.volume')}
            </span>
          </div>
          <div className="flex items-center gap-x-3">
            <span>{t('chart.legend.visible', { n: visibleKlines.length })}</span>
            <span className="text-ink-2">{t('chart.legend.total', { n: klines.length })}</span>
          </div>
        </div>
      </div>
      )}

      {/* Sub-Panel Indicator Header & Switcher */}
      <div className="bg-surface border-t border-line px-6 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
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

      {/* MACD Sub-Panel */}
      {chartEngine === 'quant' && (subIndicatorMode === 'macd' || subIndicatorMode === 'both') && (
        <div className="px-6 py-3 bg-surface border-t border-line">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-xs mb-1 text-ink-3 tabular-nums">
            <span className="text-ink font-semibold">
              MACD ({macdFast}, {macdSlow}, {macdSignal})
            </span>
            <div className="flex flex-wrap items-baseline gap-x-3 text-[13px]">
              <span>
                {t('chart.sub.dif')}
                <span className="inline-flex items-center gap-1 font-semibold text-ink-2">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.dif }} aria-hidden="true" />
                  {lastDefined(visibleMacd.macd)?.toFixed(2) ?? '--'}
                </span>
              </span>
              <span>
                {t('chart.sub.dea')}
                <span className="inline-flex items-center gap-1 font-semibold text-ink-2">
                  <span className="w-2.5 h-0.5 rounded" style={{ background: CHART.dea }} aria-hidden="true" />
                  {lastDefined(visibleMacd.signal)?.toFixed(2) ?? '--'}
                </span>
              </span>
              <span>
                {t('chart.sub.hist')}
                <span
                  className={`font-semibold ${
                    lastDefined(visibleMacd.histogram) === undefined
                      ? 'text-ink-4'
                      : (lastDefined(visibleMacd.histogram) as number) >= 0
                      ? 'text-up'
                      : 'text-down'
                  }`}
                >
                  {lastDefined(visibleMacd.histogram)?.toFixed(2) ?? '--'}
                </span>
              </span>
            </div>
          </div>

          <svg role="img" aria-label={`MACD (${macdFast}, ${macdSlow}, ${macdSignal})`} viewBox={`0 0 ${chartWidth} ${macdHeight}`} className="w-full h-18 block overflow-visible">
            {/* Zero Baseline */}
            <line
              x1="0"
              y1={macdHeight / 2}
              x2={chartWidth}
              y2={macdHeight / 2}
              stroke={CHART.midline}
              strokeDasharray="2 2"
              strokeWidth="0.8"
            />

            {/* Histogram Bars */}
            {visibleMacd.histogram.map((hist, idx) => {
              if (hist === undefined || !Number.isFinite(hist)) return null;
              const step = chartWidth / (visibleMacd.histogram.length || 1);
              const x = idx * step + step * 0.15;
              const barW = Math.max(step * 0.7, 1.5);
              const zeroY = macdHeight / 2;
              const barH = (Math.abs(hist) / absMaxMacd) * (zeroY * 0.88);
              const isPositive = hist >= 0;
              const barY = isPositive ? zeroY - barH : zeroY;
              const color = isPositive ? CHART.up : CHART.down;

              return (
                <rect
                  key={`hist-${idx}`}
                  x={x}
                  y={barY}
                  width={barW}
                  height={Math.max(barH, 1)}
                  fill={color}
                  opacity={0.85}
                  rx="0.5"
                />
              );
            })}

            {/* DIF Line (Cyan) */}
            {macdLinePath && <path d={macdLinePath} fill="none" stroke={CHART.dif} strokeWidth="1.6" />}

            {/* DEA Signal Line (Amber) */}
            {macdSignalPath && <path d={macdSignalPath} fill="none" stroke={CHART.dea} strokeWidth="1.4" />}
          </svg>
        </div>
      )}

      {/* RSI Sub-Panel */}
      {chartEngine === 'quant' && (subIndicatorMode === 'rsi' || subIndicatorMode === 'both') && (
        <div className="px-6 py-3 bg-surface border-t border-line">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-xs mb-1 text-ink-3 tabular-nums">
            <span className="text-ink font-semibold">
              {t('chart.sub.rsiPanel', { n: rsiPeriod })}
            </span>
            <span className="text-[13px]">
              {t('chart.sub.current')}
              <span className="font-semibold" style={{ color: CHART.rsi }}>
                {lastDefined(visibleRsi)?.toFixed(1) ?? '--'}
              </span>{' '}
              ({t('chart.sub.obLabel')}<span className="text-down font-semibold">{rsiOverbought}</span> / {t('chart.sub.osLabel')}<span className="text-up font-semibold">{rsiOversold}</span>)
            </span>
          </div>
          <svg role="img" aria-label={t('chart.sub.rsiPanel', { n: rsiPeriod })} viewBox={`0 0 ${chartWidth} ${rsiHeight}`} className="w-full h-16 block overflow-visible">
            {/* Overbought line */}
            <line
              x1="0"
              y1={rsiHeight * (1 - rsiOverbought / 100)}
              x2={chartWidth}
              y2={rsiHeight * (1 - rsiOverbought / 100)}
              stroke={CHART.overbought}
              strokeDasharray="3 3"
              strokeWidth="0.9"
              opacity={0.6}
            />
            {/* Oversold line */}
            <line
              x1="0"
              y1={rsiHeight * (1 - rsiOversold / 100)}
              x2={chartWidth}
              y2={rsiHeight * (1 - rsiOversold / 100)}
              stroke={CHART.oversold}
              strokeDasharray="3 3"
              strokeWidth="0.9"
              opacity={0.6}
            />
            {/* Neutral 50 */}
            <line
              x1="0"
              y1={rsiHeight * 0.5}
              x2={chartWidth}
              y2={rsiHeight * 0.5}
              stroke={CHART.midline}
              strokeWidth="0.8"
            />
            {/* RSI Path */}
            {rsiPath && <path d={rsiPath} fill="none" stroke={CHART.rsi} strokeWidth="1.8" />}
          </svg>
        </div>
      )}
        </>
      )}
    </section>
  );
};
