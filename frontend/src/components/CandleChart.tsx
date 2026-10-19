import React, { useState, useMemo, useRef, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { TimeFrame, KlineBar } from '../types';
import { formatUsdt, formatPercent, formatCompactUsd, formatBps, calculateRSI, calculateMACD } from '../utils/math';
import { Clock, ZoomIn, ZoomOut, RotateCcw, ArrowRightToLine, Activity } from 'lucide-react';

export const CandleChart: React.FC = () => {
  const { currentSnapshot, selectedTimeframe, setSelectedTimeframe } = useSigForge();
  const [hoveredBar, setHoveredBar] = useState<KlineBar | null>(null);

  const klines = currentSnapshot.klines || [];
  const isDoge = currentSnapshot.symbol === 'DOGE/USDT';
  const isXrp = currentSnapshot.symbol === 'XRP/USDT';
  const decimals = isDoge ? 4 : isXrp ? 3 : 1;

  // Zoom and Pan States
  // zoomBars: how many bars visible in the viewport (between 12 and klines.length)
  const [zoomBars, setZoomBars] = useState<number>(45);
  // panOffset: how many bars back from the newest bar (0 = latest bars)
  const [panOffset, setPanOffset] = useState<number>(0);
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [dragStartX, setDragStartX] = useState<number>(0);
  // Adjustable indicator params
  const [rsiPeriod, setRsiPeriod] = useState<number>(14);
  const [macdVisible, setMacdVisible] = useState<boolean>(true);
  const [macdFast, setMacdFast] = useState<number>(12);
  const [macdSlow, setMacdSlow] = useState<number>(26);
  const [macdSignal, setMacdSignal] = useState<number>(9);

  const containerRef = useRef<HTMLDivElement>(null);

  // When timeframe or symbol changes, reset pan to latest
  useEffect(() => {
    setPanOffset(0);
  }, [selectedTimeframe, currentSnapshot.symbol]);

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

  // RSI path on visible bars
  const rsiPath = useMemo(() => {
    const rsis = calculateRSI(visibleKlines.map(k => k.close), rsiPeriod);
    let path = '';
    const step = chartWidth / (rsis.length - 1 || 1);
    rsis.forEach((r, idx) => {
      if (r === undefined) return;
      const x = idx * step;
      const y = rsiHeight - (r / 100) * rsiHeight;
      if (!path) path = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
      else path += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
    });
    return path;
  }, [visibleKlines, rsiPeriod]);

  const macdData = useMemo(() => {
    if (!macdVisible) return null;
    return calculateMACD(visibleKlines.map(k => k.close), macdFast, macdSlow, macdSignal);
  }, [visibleKlines, macdVisible, macdFast, macdSlow, macdSignal]);

  const macdBounds = useMemo(() => {
    if (!macdData) return { min: -1, max: 1 };
    let min = 0;
    let max = 0;
    (['macd', 'signal', 'hist'] as const).forEach(key => {
      macdData[key].forEach(v => {
        if (v !== undefined) {
          if (v < min) min = v;
          if (v > max) max = v;
        }
      });
    });
    const pad = (max - min) * 0.1 || 1;
    return { min: min - pad, max: max + pad };
  }, [macdData]);

  const macdZeroY = (v: number) =>
    ((macdBounds.max - v) / (macdBounds.max - macdBounds.min || 1)) * 60;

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

  const activeBar = hoveredBar || visibleKlines[visibleKlines.length - 1] || klines[klines.length - 1];

  return (
    <div className="bg-[#0f172a]/90 border border-slate-800/80 rounded-xl overflow-hidden shadow-xl">
      {/* Chart Top Metrics Header */}
      <div className="p-4 border-b border-slate-800/60 bg-slate-900/60 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center space-x-4">
          <div>
            <div className="flex items-baseline space-x-2">
              <span className="text-2xl font-black font-mono tracking-tight text-slate-100">
                {formatUsdt(currentSnapshot.lastPrice, decimals)}
              </span>
              <span
                className={`text-sm font-bold font-mono ${
                  currentSnapshot.change24hPct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {formatPercent(currentSnapshot.change24hPct)}
              </span>
            </div>
            <div className="flex items-center space-x-3 text-[11px] text-slate-400 font-mono mt-0.5">
              <span>Mark: {formatUsdt(currentSnapshot.markPrice, decimals)}</span>
              <span className="text-slate-600">|</span>
              <span>Index: {formatUsdt(currentSnapshot.indexPrice, decimals)}</span>
              <span className="text-slate-600">|</span>
              <span>
                24h H: <span className="text-slate-300">{formatUsdt(currentSnapshot.high24h, decimals)}</span>
              </span>
              <span>
                24h L: <span className="text-slate-300">{formatUsdt(currentSnapshot.low24h, decimals)}</span>
              </span>
            </div>
          </div>
        </div>

        {/* Derivatives Hub Indicators */}
        <div className="flex flex-wrap items-center gap-3 text-xs">
          {/* Funding Rate */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[10px] text-slate-400 flex items-center justify-between gap-2">
              <span>8h Funding Rate</span>
              <span className="text-cyan-400 flex items-center gap-1">
                <Clock className="w-2.5 h-2.5" />
                {currentSnapshot.nextFundingCountdown}
              </span>
            </div>
            <div className="font-bold text-slate-100 mt-0.5">
              {(currentSnapshot.fundingRate8h * 100).toFixed(4)}%
              <span className="text-[10px] text-slate-400 font-normal ml-1.5">
                ({currentSnapshot.fundingRate8h >= 0 ? 'Long pays' : 'Short pays'})
              </span>
            </div>
          </div>

          {/* Open Interest */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[10px] text-slate-400">Open Interest (OI)</div>
            <div className="font-bold text-slate-100 mt-0.5 flex items-center gap-1.5">
              <span>{formatCompactUsd(currentSnapshot.openInterestUsd)}</span>
              <span
                className={`text-[10px] ${
                  currentSnapshot.openInterestDelta24h >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {formatPercent(currentSnapshot.openInterestDelta24h)}
              </span>
            </div>
          </div>

          {/* Basis Spread */}
          <div className="bg-slate-950/80 px-3 py-1.5 rounded-lg border border-slate-800/80 font-mono">
            <div className="text-[10px] text-slate-400">Perp-Spot Basis</div>
            <div className="font-bold text-cyan-300 mt-0.5">{formatBps(currentSnapshot.basisBps)}</div>
          </div>

          {/* Binance Live Feed Badge */}
          <div className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-emerald-950/60 border border-emerald-800/60 text-emerald-400 text-xs font-mono">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="font-bold">Binance Live Feed ({selectedTimeframe})</span>
          </div>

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
              { tf: '1M' as TimeFrame, label: '1 month' },
              { tf: '6M' as TimeFrame, label: '6 month' },
              { tf: '12M' as TimeFrame, label: '12 month' },
            ].map(({ tf, label }) => (
              <button
                key={tf}
                onClick={() => setSelectedTimeframe(tf)}
                className={`px-2 py-0.5 text-[11px] font-mono font-bold rounded transition-all whitespace-nowrap ${
                  selectedTimeframe === tf
                    ? 'bg-cyan-500 text-slate-950 shadow-sm shadow-cyan-500/20'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                }`}
                title={`Switch to ${label} interval`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Floating Crosshair Indicator Bar & Zoom Controls Toolbar */}
      <div className="px-4 py-2 bg-slate-950/70 border-b border-slate-800/50 flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-slate-300">
        <div className="flex items-center space-x-3 overflow-x-auto">
          {activeBar && (
            <>
              <span className="text-slate-400 font-bold">
                {['1s', '1m', '5m', '15m'].includes(selectedTimeframe)
                  ? new Date(activeBar.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
                  : ['1h', '4h'].includes(selectedTimeframe)
                  ? `${new Date(activeBar.timestamp).getMonth() + 1}/${new Date(activeBar.timestamp).getDate()} ${new Date(activeBar.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
                  : new Date(activeBar.timestamp).toISOString().split('T')[0]}
              </span>
              <span>O: <span className="text-slate-100">{formatUsdt(activeBar.open, decimals)}</span></span>
              <span>H: <span className="text-slate-100">{formatUsdt(activeBar.high, decimals)}</span></span>
              <span>L: <span className="text-slate-100">{formatUsdt(activeBar.low, decimals)}</span></span>
              <span>C: <span className={activeBar.close >= activeBar.open ? 'text-emerald-400' : 'text-rose-400'}>
                {formatUsdt(activeBar.close, decimals)}
              </span></span>
              <span>Vol: <span className="text-slate-200">{formatCompactUsd(activeBar.volume)}</span></span>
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
                <span className="text-violet-400 font-semibold">
                RSI({rsiPeriod}): {calculateRSI(klines.map(c => c.close), rsiPeriod)[klines.indexOf(activeBar)]?.toFixed(1) ?? '--'}
                </span>
              )}
            </>
          )}
        </div>

        {/* Interactive Mouse Zoom & Pan Controls */}
        <div className="flex items-center space-x-2 text-[11px]">
          <span className="text-slate-400 hidden md:inline">
            缩放: <strong className="text-cyan-400">{visibleKlines.length}</strong> / {klines.length} 根
            <span className="text-slate-400 ml-1.5">(滚轮缩放 / 拖拽平移)</span>
          </span>

          <div className="flex items-center bg-slate-900 border border-slate-800 rounded-lg p-0.5 space-x-0.5">
            <button
              onClick={handleZoomIn}
              className="p-1 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded transition-colors"
              title="放大 K 线 (Zoom In / 鼠标滚轮向上)"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleZoomOut}
              className="p-1 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded transition-colors"
              title="缩小 K 线 (Zoom Out / 鼠标滚轮向下)"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleResetZoom}
              className="px-1.5 py-0.5 hover:bg-slate-800 text-slate-300 hover:text-cyan-400 rounded text-[10px] font-bold transition-colors flex items-center gap-1"
              title="重置缩放比例"
            >
              <RotateCcw className="w-2.5 h-2.5" />
              <span>重置</span>
            </button>
            {panOffset > 0 && (
              <button
                onClick={() => setPanOffset(0)}
                className="px-1.5 py-0.5 bg-cyan-950/80 border border-cyan-800 hover:bg-cyan-900 text-cyan-300 rounded text-[10px] font-bold transition-colors flex items-center gap-0.5"
                title="回到最新 K 线"
              >
                <ArrowRightToLine className="w-2.5 h-2.5" />
                <span>最新</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main SVG Candlestick Canvas with Wheel Zoom & Drag Pan */}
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
        className={`relative p-2 bg-[#0a0f1d] select-none ${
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
                  stroke="#1e293b"
                  strokeDasharray="4 4"
                  strokeWidth="1"
                />
                <text
                  x={chartWidth - 8}
                  y={y - 4}
                  fill="#64748b"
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
                fill={isGreen ? '#10b981' : '#f43f5e'}
                opacity={0.25}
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
            const color = isGreen ? '#10b981' : '#f43f5e';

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
          {ma20Path && <path d={ma20Path} fill="none" stroke="#f59e0b" strokeWidth="1.8" opacity={0.9} />}
          {ma50Path && <path d={ma50Path} fill="none" stroke="#06b6d4" strokeWidth="1.8" opacity={0.8} />}
        </svg>

        {/* Indicator legend bottom */}
        <div className="mt-1 flex items-center justify-between text-[11px] px-2 font-mono text-slate-400 border-t border-slate-900 pt-1">
          <div className="flex items-center space-x-4">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-amber-500 rounded"></span> MA20 Trend
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-cyan-500 rounded"></span> MA50 Baseline
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2 h-2 bg-emerald-500/40 rounded-sm"></span> Volume Profile
            </span>
          </div>
          <div className="flex items-center space-x-2 text-[10px]">
            <span>当前视野: {visibleKlines.length} 根</span>
            <span>•</span>
            <span className="text-cyan-400">总计加载: {klines.length} 根</span>
          </div>
        </div>
      </div>

      {/* RSI Sub-Panel */}
      <div className="p-3 bg-[#0c1222] border-t border-slate-800/80">
        <div className="flex items-center justify-between text-xs font-mono mb-1 text-slate-400">
          <span className="flex items-center gap-1.5 text-violet-300 font-semibold">
            <Activity className="w-3 h-3 text-violet-400" /> RSI Oscillator
          </span>
          <label className="flex items-center gap-1 text-[11px]">
            Period:
            <input
              type="number"
              min={2}
              max={50}
              value={rsiPeriod}
              onChange={e => {
                const v = parseInt(e.target.value, 10);
                if (!isNaN(v) && v >= 2 && v <= 50) setRsiPeriod(v);
              }}
              className="w-12 px-1 py-0.5 bg-slate-950 border border-slate-700 rounded text-center text-violet-300"
            />
          </label>
          <span className="text-slate-400 text-[11px]">
            Current:{' '}
            <span className="font-bold text-violet-400">
              {activeBar?.rsi !== undefined ? activeBar.rsi.toFixed(1) : '--'}
            </span>{' '}
            (Overbought: 70 / Oversold: 30)
          </span>
        </div>
        <svg viewBox={`0 0 ${chartWidth} ${rsiHeight}`} className="w-full h-16 block overflow-visible">
          {/* Overbought line 70 */}
          <line
            x1="0"
            y1={rsiHeight * 0.3}
            x2={chartWidth}
            y2={rsiHeight * 0.3}
            stroke="#475569"
            strokeDasharray="3 3"
            strokeWidth="1"
          />
          {/* Oversold line 30 */}
          <line
            x1="0"
            y1={rsiHeight * 0.7}
            x2={chartWidth}
            y2={rsiHeight * 0.7}
            stroke="#475569"
            strokeDasharray="3 3"
            strokeWidth="1"
          />
          {/* Neutral 50 */}
          <line
            x1="0"
            y1={rsiHeight * 0.5}
            x2={chartWidth}
            y2={rsiHeight * 0.5}
            stroke="#334155"
            strokeWidth="0.8"
          />
          {/* RSI Path */}
          {rsiPath && <path d={rsiPath} fill="none" stroke="#a855f7" strokeWidth="1.8" />}
        </svg>
      </div>

      {/* MACD Sub-Panel (adjustable) */}
      <div className="p-3 bg-[#0c1222] border-t border-slate-800/80">
        <div className="flex items-center justify-between text-xs font-mono mb-1 text-slate-400">
          <label className="flex items-center gap-2 text-emerald-300 font-semibold cursor-pointer">
            <input
              type="checkbox"
              checked={macdVisible}
              onChange={e => setMacdVisible(e.target.checked)}
              className="rounded bg-slate-950 border-slate-700 text-cyan-500 focus:ring-0 cursor-pointer"
            />
            MACD
          </label>
          {macdVisible && (
            <div className="flex items-center gap-1 text-[11px]">
              {[
                { label: 'Fast', value: macdFast, set: setMacdFast, min: 2, max: 50 },
                { label: 'Slow', value: macdSlow, set: setMacdSlow, min: 3, max: 100 },
                { label: 'Signal', value: macdSignal, set: setMacdSignal, min: 2, max: 50 },
              ].map(p => (
                <label key={p.label} className="flex items-center gap-0.5">
                  {p.label}:
                  <input
                    type="number"
                    min={p.min}
                    max={p.max}
                    value={p.value}
                    onChange={e => {
                      const v = parseInt(e.target.value, 10);
                      if (!isNaN(v) && v >= p.min && v <= p.max) p.set(v);
                    }}
                    className="w-12 px-1 py-0.5 bg-slate-950 border border-slate-700 rounded text-center text-emerald-300"
                  />
                </label>
              ))}
            </div>
          )}
        </div>
        {macdVisible && macdData && (
          <svg viewBox={`0 0 ${chartWidth} 60`} className="w-full h-14 block overflow-visible">
            <line x1="0" y1={macdZeroY(0)} x2={chartWidth} y2={macdZeroY(0)} stroke="#334155" strokeWidth="0.8" />
            {macdData.hist.map((v, idx) => {
              if (v === undefined) return null;
              const zero = macdZeroY(0);
              const y = macdZeroY(v);
              const barWidth = Math.max(1.5, chartWidth / macdData.hist.length * 0.6);
              return (
                <rect
                  key={`hist-${idx}`}
                  x={idx * (chartWidth / macdData.hist.length) + barWidth * 0.25}
                  y={Math.min(zero, y)}
                  width={barWidth}
                  height={Math.max(Math.abs(zero - y), 0.5)}
                  fill={v >= 0 ? '#10b981' : '#f43f5e'}
                  opacity={0.55}
                />
              );
            })}
            {(() => {
              const line = (arr: (number | undefined)[], color: string, dash?: string) => {
                let path = '';
                const step = chartWidth / (arr.length - 1 || 1);
                arr.forEach((v, idx) => {
                  if (v === undefined) return;
                  const x = idx * step;
                  const y = macdZeroY(v);
                  if (!path) path = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
                  else path += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
                });
                return path ? <path d={path} fill="none" stroke={color} strokeWidth="1.6" strokeDasharray={dash} /> : null;
              };
              return (
                <>
                  {line(macdData.macd, '#06b6d4')}
                  {line(macdData.signal, '#f59e0b', '3 2')}
                </>
              );
            })()}
          </svg>
        )}
      </div>
    </div>
  );
};
