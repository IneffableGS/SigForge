import React, { useState, useMemo, useRef, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { TimeFrame, KlineBar } from '../types';
import { formatUsdt, formatPercent, formatCompactUsd, formatBps, calculateRSI, calculateMACD, formatCountdown, isNum } from '../utils/math';
import { Clock, ZoomIn, ZoomOut, RotateCcw, ArrowRightToLine, Activity, Sliders, Settings, ChevronDown, ChevronUp, BarChart2, Zap, PenTool, Sparkles } from 'lucide-react';
import { TradingViewChartWidget } from './TradingViewChartWidget';
import { LightweightKlineChart } from './charts/LightweightKlineChart';
import { useI18n } from '../i18n';
import { CHART } from '../theme/chartPalette';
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
    <div className="bg-surface/90 border border-slate-800/80 rounded-xl overflow-hidden shadow-xl">
      {/* Chart Top Metrics Header */}
      <div className="p-4 border-b border-slate-800/60 bg-slate-900/60 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center space-x-4">
          <div>
            <div className="flex items-baseline space-x-2">
              <span className="text-2xl font-black font-mono tracking-tight text-slate-100">
                {formatUsdt(currentSnapshot?.lastPrice, decimals)}
              </span>
              <span
                className={`text-sm font-bold font-mono ${
                  !currentSnapshot || !isNum(currentSnapshot.change24hPct)
                    ? 'text-slate-400'
                    : currentSnapshot.change24hPct >= 0
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {formatPercent(currentSnapshot?.change24hPct)}
              </span>
            </div>
            <div className="flex items-center space-x-3 text-[11px] text-slate-400 font-mono mt-0.5">
              <span>{t('chart.mark', { price: formatUsdt(currentSnapshot?.markPrice, decimals) })}</span>
              <span className="text-slate-600">|</span>
              <span>{t('chart.index', { price: formatUsdt(currentSnapshot?.indexPrice, decimals) })}</span>
              <span className="text-slate-600">|</span>
              <span>
                {t('chart.high24h')}<span className="text-slate-300">{formatUsdt(currentSnapshot?.high24h, decimals)}</span>
              </span>
              <span>
                {t('chart.low24h')}<span className="text-slate-300">{formatUsdt(currentSnapshot?.low24h, decimals)}</span>
              </span>
            </div>
          </div>
        </div>

        {/* Derivatives Hub Indicators */}
        <div className="flex flex-wrap items-center gap-3 text-xs min-w-0 max-w-full">
          {/* Funding Rate */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[11px] text-slate-400 flex items-center justify-between gap-2">
              <span>{t('chart.funding')}</span>
              <span className="text-cyan-400 flex items-center gap-1">
                <Clock className="w-2.5 h-2.5" />
                {formatCountdown(currentSnapshot?.nextFundingTime)}
              </span>
            </div>
            <div className="font-bold text-slate-100 mt-0.5">
              {currentSnapshot && isNum(currentSnapshot.fundingRate8h) ? (
                <>
                  {(currentSnapshot.fundingRate8h * 100).toFixed(4)}%
                  <span className="text-[11px] text-slate-400 font-normal ml-1.5">
                    ({currentSnapshot.fundingRate8h >= 0 ? t('chart.longPays') : t('chart.shortPays')})
                  </span>
                </>
              ) : (
                '--'
              )}
            </div>
          </div>

          {/* Open Interest */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[11px] text-slate-400">{t('chart.oi')}</div>
            <div className="font-bold text-slate-100 mt-0.5 flex items-center gap-1.5">
              <span>{formatCompactUsd(currentSnapshot?.openInterestUsd)}</span>
              <span
                className={`text-[11px] ${
                  !currentSnapshot || !isNum(currentSnapshot.openInterestDelta24h)
                    ? 'text-slate-500'
                    : currentSnapshot.openInterestDelta24h >= 0
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {formatPercent(currentSnapshot?.openInterestDelta24h)}
              </span>
            </div>
          </div>

          {/* Basis Spread */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[11px] text-slate-400">{t('chart.basis')}</div>
            <div className="font-bold text-cyan-300 mt-0.5">{formatBps(currentSnapshot?.basisBps)}</div>
          </div>

          {/* Binance feed badge: "live" only while the newest bar is fresh (DESIGN.md: The Bound-Indicator Rule) */}
          {klines.length > 0 && feedFreshness === 'fresh' ? (
            <div className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-emerald-950/60 border border-emerald-800/60 text-emerald-400 text-xs font-mono">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-breathe" />
              <span className="font-bold">{t('chart.liveFeed', { tf: selectedTimeframe })}</span>
            </div>
          ) : klines.length > 0 ? (
            <div className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-amber-950 border border-amber-800 text-amber-400 text-xs font-mono">
              <span className="w-2 h-2 rounded-full bg-amber-500" />
              <span className="font-bold">
                {feedFreshness === 'stale' ? t('chart.staleFeed', { tf: selectedTimeframe }) : t('chart.unknownFeed', { tf: selectedTimeframe })}
              </span>
            </div>
          ) : (
            <div className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400 text-xs font-mono">
              <span className="w-2 h-2 rounded-full bg-slate-500" />
              <span className="font-bold">{t('chart.waiting', { tf: selectedTimeframe })}</span>
            </div>
          )}

          {/* Timeframe selector (1s, 1m, 5m, 15m, 1h, 4h, 1d, 1w, 1M, 6M, 12M) */}
          <div className="flex flex-wrap items-center bg-slate-950 p-1 rounded-lg border border-slate-800 gap-0.5">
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
                key={tf}
                onClick={() => setSelectedTimeframe(tf)}
                className={`px-2 py-0.5 text-[11px] font-mono font-bold rounded transition-all whitespace-nowrap ${
                  selectedTimeframe === tf
                    ? 'bg-cyan-500 text-slate-950 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                }`}
                title={t('chart.tf.switch', { tf: label })}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Dual-Engine Architecture Switcher */}
          <div className="flex items-center bg-slate-950 p-1 rounded-lg border border-slate-800 gap-1 max-w-full overflow-x-auto">
            <button
              onClick={() => handleSwitchEngine('lw')}
              className={`flex items-center space-x-1.5 px-2.5 py-1 text-[11px] font-mono font-bold rounded transition-all whitespace-nowrap ${
                chartEngine === 'lw'
                  ? 'bg-emerald-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
              title={t('chart.engine.lwTitle')}
            >
              <Sparkles className="w-3 h-3" />
              <span>{t('chart.engine.lw')}</span>
            </button>
            <button
              onClick={() => handleSwitchEngine('quant')}
              className={`flex items-center space-x-1.5 px-2.5 py-1 text-[11px] font-mono font-bold rounded transition-all whitespace-nowrap ${
                chartEngine === 'quant'
                  ? 'bg-cyan-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
              title={t('chart.engine.quantTitle')}
            >
              <Zap className="w-3 h-3" />
              <span>{t('chart.engine.quant')}</span>
            </button>
            <button
              onClick={() => handleSwitchEngine('tradingview')}
              className={`flex items-center space-x-1.5 px-2.5 py-1 text-[11px] font-mono font-bold rounded transition-all whitespace-nowrap ${
                chartEngine === 'tradingview'
                  ? 'bg-cyan-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
              }`}
              title={t('chart.engine.tvTitle')}
            >
              <PenTool className="w-3 h-3" />
              <span>{t('chart.engine.tv')}</span>
            </button>
          </div>
        </div>
      </div>

      {chartEngine === 'tradingview' ? (
        <div className="p-3">
          <TradingViewChartWidget
            symbol={chartSymbol}
            timeframe={selectedTimeframe}
            height={620}
          />
        </div>
      ) : klines.length === 0 ? (
        <div className="h-72 px-6 flex flex-col items-center justify-center text-center text-xs text-slate-400 bg-inset gap-1.5">
          <Activity className={`w-5 h-5 ${klineError ? 'text-amber-500' : 'text-slate-500 animate-pulse'}`} />
          {klineError ? (
            <>
              <span className="text-sm font-semibold text-amber-300">{t('chart.noCandles', { symbol: chartSymbol, tf: selectedTimeframe })}</span>
              <span className="text-slate-400">{t('chart.pickAnother')}</span>
              <span className="mt-1 max-w-[72ch] font-code text-[11px] text-slate-500 break-all">{klineError}</span>
            </>
          ) : (
            <>
              <span>{t('chart.loading', { symbol: chartSymbol, tf: selectedTimeframe })}</span>
              <span className="text-[11px] text-slate-500">{t('chart.noChartYet')}</span>
            </>
          )}
        </div>
      ) : (
        <>
          {/* Floating Crosshair Indicator Bar & Zoom Controls Toolbar */}
          <div className="px-4 py-2 bg-slate-950/70 border-b border-slate-800/50 flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-slate-300">
        <div className="flex items-center space-x-3 overflow-x-auto">
          {activeBar && (
            <>
              <span className="text-slate-400 font-bold">
                {['1s', '1m', '5m', '15m'].includes(selectedTimeframe)
                  ? formatTime(activeBar.timestamp)
                  : ['1h', '4h'].includes(selectedTimeframe)
                  ? `${new Date(activeBar.timestamp).getMonth() + 1}/${new Date(activeBar.timestamp).getDate()} ${formatTime(activeBar.timestamp, false)}`
                  : new Date(activeBar.timestamp).toISOString().split('T')[0]}
              </span>
              <span>{t('chart.readout.o')}<span className="text-slate-100">{formatUsdt(activeBar.open, decimals)}</span></span>
              <span>{t('chart.readout.h')}<span className="text-slate-100">{formatUsdt(activeBar.high, decimals)}</span></span>
              <span>{t('chart.readout.l')}<span className="text-slate-100">{formatUsdt(activeBar.low, decimals)}</span></span>
              <span>{t('chart.readout.c')}<span className={activeBar.close >= activeBar.open ? 'text-emerald-400' : 'text-rose-400'}>
                {formatUsdt(activeBar.close, decimals)}
              </span></span>
              <span>{t('chart.readout.vol')}<span className="text-slate-200">{formatCompactUsd(activeBar.volume)}</span></span>
              {activeBar.ma20 && (
                <span className="text-amber-400 font-semibold">
                  MA20: {formatUsdt(activeBar.ma20, decimals)}
                </span>
              )}
              {activeBar.ma50 && (
                <span className="text-cyan-400 font-semibold">
                  MA50: {formatUsdt(activeBar.ma50, decimals)}
                </span>
              )}
              {activeBar.rsi !== undefined && (
                <span className="text-cyan-400 font-semibold">
                  RSI(14): {activeBar.rsi.toFixed(1)}
                </span>
              )}
            </>
          )}
        </div>

        {/* Interactive Mouse Zoom & Pan Controls (quant engine; lightweight-charts has its own) */}
        {chartEngine === 'quant' && (
        <div className="flex items-center space-x-2 text-[11px]">
          <span className="text-slate-400 hidden md:inline">
            {t('chart.zoom.label')}<strong className="text-cyan-400">{visibleKlines.length}</strong> / {klines.length}{t('chart.zoom.bars')}
            <span className="text-slate-400 ml-1.5">{t('chart.zoom.hint')}</span>
          </span>

          <div className="flex items-center bg-slate-900 border border-slate-800 rounded-lg p-0.5 space-x-0.5">
            <button
              onClick={handleZoomIn}
              className="p-1 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded transition-colors"
              title={t('chart.zoom.in')}
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleZoomOut}
              className="p-1 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded transition-colors"
              title={t('chart.zoom.out')}
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleResetZoom}
              className="px-1.5 py-0.5 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded text-[11px] font-bold transition-colors flex items-center gap-1"
              title={t('chart.zoom.resetTitle')}
            >
              <RotateCcw className="w-2.5 h-2.5" />
              <span>{t('chart.zoom.reset')}</span>
            </button>
            {panOffset > 0 && (
              <button
                onClick={() => setPanOffset(0)}
                className="px-1.5 py-0.5 bg-cyan-950/80 border border-cyan-800 hover:bg-cyan-900 text-cyan-300 rounded text-[11px] font-bold transition-colors flex items-center gap-0.5"
                title={t('chart.zoom.latestTitle')}
              >
                <ArrowRightToLine className="w-2.5 h-2.5" />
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
                  fontSize="10"
                  fontFamily="monospace"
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
        <div className="mt-1 flex items-center justify-between text-[11px] px-2 font-mono text-slate-400 border-t border-slate-900 pt-1">
          <div className="flex items-center space-x-4">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-amber-500 rounded"></span> {t('chart.legend.ma20')}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-cyan-500 rounded"></span> {t('chart.legend.ma50')}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2 h-2 bg-emerald-500/40 rounded-sm"></span> {t('chart.legend.volume')}
            </span>
          </div>
          <div className="flex items-center space-x-2 text-[11px]">
            <span>{t('chart.legend.visible', { n: visibleKlines.length })}</span>
            <span>•</span>
            <span className="text-cyan-400">{t('chart.legend.total', { n: klines.length })}</span>
          </div>
        </div>
      </div>
      )}

      {/* Sub-Panel Indicator Header & Switcher */}
      <div className="bg-surface border-t border-slate-800/80 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs font-mono">
        <div className="flex items-center space-x-2">
          <span className="text-slate-400 font-bold text-[11px]">
            {t('chart.sub.label')}
          </span>
          <div className="flex items-center bg-slate-950 p-0.5 rounded-lg border border-slate-800">
            <button
              onClick={() => setSubIndicatorMode('both')}
              className={`px-2.5 py-1 rounded text-xs font-bold transition-all ${
                subIndicatorMode === 'both'
                  ? 'bg-cyan-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {t('chart.sub.both')}
            </button>
            <button
              onClick={() => setSubIndicatorMode('macd')}
              className={`px-2.5 py-1 rounded text-xs font-bold transition-all ${
                subIndicatorMode === 'macd'
                  ? 'bg-cyan-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {t('chart.sub.macd')}
            </button>
            <button
              onClick={() => setSubIndicatorMode('rsi')}
              className={`px-2.5 py-1 rounded text-xs font-bold transition-all ${
                subIndicatorMode === 'rsi'
                  ? 'bg-cyan-600 text-slate-950 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {t('chart.sub.rsi')}
            </button>
          </div>
        </div>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => setShowIndicatorSettings(!showIndicatorSettings)}
            className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md border text-xs font-bold transition-all ${
              showIndicatorSettings
                ? 'bg-cyan-950/80 border-cyan-700 text-cyan-300'
                : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700'
            }`}
            title={t('chart.sub.tuneTitle')}
          >
            <Sliders className="w-3.5 h-3.5 text-cyan-400" />
            <span>{t('chart.sub.tune')}</span>
            {showIndicatorSettings ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          </button>
        </div>
      </div>

      {/* Indicator Settings Drawer */}
      {showIndicatorSettings && (
        <div className="p-3 bg-slate-950/90 border-t border-slate-800/80 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono animate-fadeIn">
          {/* RSI Settings */}
          <div className="p-2.5 bg-slate-900/60 rounded-lg border border-slate-800 space-y-2">
            <div className="flex items-center justify-between text-slate-200 font-bold pb-1 border-b border-slate-800/60">
              <span className="flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5" /> {t('chart.sub.rsiTitle')}
              </span>
              <button
                onClick={() => {
                  setRsiPeriod(14);
                  setRsiOverbought(70);
                  setRsiOversold(30);
                }}
                className="text-[11px] text-slate-400 hover:text-slate-200 underline"
              >
                {t('chart.sub.resetDefaults')}
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.period')}</label>
                <input
                  type="number"
                  min="2"
                  max="50"
                  value={rsiPeriod}
                  onChange={e => setRsiPeriod(Math.max(2, Math.min(50, parseInt(e.target.value) || 14)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-bold"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.overbought')}</label>
                <input
                  type="number"
                  min="50"
                  max="95"
                  value={rsiOverbought}
                  onChange={e => setRsiOverbought(Math.max(50, Math.min(95, parseInt(e.target.value) || 70)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-rose-300 font-bold"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.oversold')}</label>
                <input
                  type="number"
                  min="5"
                  max="50"
                  value={rsiOversold}
                  onChange={e => setRsiOversold(Math.max(5, Math.min(50, parseInt(e.target.value) || 30)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-emerald-300 font-bold"
                />
              </div>
            </div>
          </div>

          {/* MACD Settings */}
          <div className="p-2.5 bg-slate-900/60 rounded-lg border border-slate-800 space-y-2">
            <div className="flex items-center justify-between text-cyan-400 font-bold pb-1 border-b border-slate-800/60">
              <span className="flex items-center gap-1.5">
                <BarChart2 className="w-3.5 h-3.5" /> {t('chart.sub.macdTitle')}
              </span>
              <button
                onClick={() => {
                  setMacdFast(12);
                  setMacdSlow(26);
                  setMacdSignal(9);
                }}
                className="text-[11px] text-slate-400 hover:text-slate-200 underline"
              >
                {t('chart.sub.resetDefaults')}
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.fast')}</label>
                <input
                  type="number"
                  min="3"
                  max="50"
                  value={macdFast}
                  onChange={e => setMacdFast(Math.max(3, Math.min(50, parseInt(e.target.value) || 12)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-cyan-300 font-bold"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.slow')}</label>
                <input
                  type="number"
                  min="5"
                  max="100"
                  value={macdSlow}
                  onChange={e => setMacdSlow(Math.max(5, Math.min(100, parseInt(e.target.value) || 26)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-bold"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block">{t('chart.sub.signal')}</label>
                <input
                  type="number"
                  min="2"
                  max="30"
                  value={macdSignal}
                  onChange={e => setMacdSignal(Math.max(2, Math.min(30, parseInt(e.target.value) || 9)))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2 py-1 text-amber-300 font-bold"
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* MACD Sub-Panel */}
      {chartEngine === 'quant' && (subIndicatorMode === 'macd' || subIndicatorMode === 'both') && (
        <div className="p-3 bg-surface border-t border-slate-800/80">
          <div className="flex items-center justify-between text-xs font-mono mb-1 text-slate-400">
            <span className="flex items-center gap-1.5 text-cyan-300 font-semibold">
              <BarChart2 className="w-3 h-3 text-cyan-400" /> MACD ({macdFast}, {macdSlow}, {macdSignal})
            </span>
            <div className="flex items-center space-x-3 text-[11px]">
              <span>
                {t('chart.sub.dif')}
                <span className="font-bold text-cyan-400">
                  {lastDefined(visibleMacd.macd)?.toFixed(2) ?? '--'}
                </span>
              </span>
              <span>
                {t('chart.sub.dea')}
                <span className="font-bold text-amber-400">
                  {lastDefined(visibleMacd.signal)?.toFixed(2) ?? '--'}
                </span>
              </span>
              <span>
                {t('chart.sub.hist')}
                <span
                  className={`font-bold ${
                    lastDefined(visibleMacd.histogram) === undefined
                      ? 'text-slate-400'
                      : (lastDefined(visibleMacd.histogram) as number) >= 0
                      ? 'text-emerald-400'
                      : 'text-rose-400'
                  }`}
                >
                  {lastDefined(visibleMacd.histogram)?.toFixed(2) ?? '--'}
                </span>
              </span>
            </div>
          </div>

          <svg viewBox={`0 0 ${chartWidth} ${macdHeight}`} className="w-full h-18 block overflow-visible">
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
        <div className="p-3 bg-surface border-t border-slate-800/80">
          <div className="flex items-center justify-between text-xs font-mono mb-1 text-slate-400">
            <span className="flex items-center gap-1.5 text-slate-200 font-semibold">
              <Activity className="w-3 h-3 text-cyan-400" /> {t('chart.sub.rsiPanel', { n: rsiPeriod })}
            </span>
            <span className="text-slate-400 text-[11px]">
              {t('chart.sub.current')}
              <span className="font-bold text-cyan-400">
                {lastDefined(visibleRsi)?.toFixed(1) ?? '--'}
              </span>{' '}
              ({t('chart.sub.obLabel')}<span className="text-rose-400 font-bold">{rsiOverbought}</span> / {t('chart.sub.osLabel')}<span className="text-emerald-400 font-bold">{rsiOversold}</span>)
            </span>
          </div>
          <svg viewBox={`0 0 ${chartWidth} ${rsiHeight}`} className="w-full h-16 block overflow-visible">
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
    </div>
  );
};
