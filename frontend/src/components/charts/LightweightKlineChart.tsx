import React, { useEffect, useMemo, useRef } from 'react';
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  LineStyle,
  ColorType,
  CrosshairMode,
  type IChartApi,
  type ISeriesApi,
  type IPriceLine,
  type MouseEventParams,
  type Time,
} from 'lightweight-charts';
import type { KlineBar } from '../../types';
import { calculateMACD, calculateRSI } from '../../utils/math';
import { normalizeBars, toCandles, toLine, toVolume, type NormalizedBar } from './klineAdapter';
import { formatLocalCrosshairTime, formatLocalTickMark } from './chartTime';

export interface LightweightKlineChartProps {
  bars: KlineBar[];
  decimals: number;
  subMode: 'rsi' | 'macd' | 'both';
  rsiPeriod: number;
  /** [oversold, overbought] */
  rsiBands: [number, number];
  /** [fast, slow, signal] */
  macd: [number, number, number];
  /** Optional crosshair readout: the bar under the cursor, or null when the cursor leaves. */
  onHoverBar?: (bar: KlineBar | null) => void;
}

const UP = '#10b981';
const DOWN = '#f43f5e';
const UP_VOL = 'rgba(16, 185, 129, 0.35)';
const DOWN_VOL = 'rgba(244, 63, 94, 0.35)';
const MAIN_HEIGHT = 380;
const SUB_HEIGHT = 120;

interface SeriesRefs {
  candles: ISeriesApi<'Candlestick'>;
  volume: ISeriesApi<'Histogram'>;
  ma20: ISeriesApi<'Line'>;
  ma50: ISeriesApi<'Line'>;
  rsi: ISeriesApi<'Line'> | null;
  dif: ISeriesApi<'Line'> | null;
  dea: ISeriesApi<'Line'> | null;
  hist: ISeriesApi<'Histogram'> | null;
}

/**
 * K-line chart on TradingView lightweight-charts (Apache-2.0).
 * Pane 0: candles + volume (overlay scale) + MA20/MA50; then RSI and/or MACD panes
 * in that order depending on `subMode`. Indicators come from utils/math on the
 * normalized (sorted, de-duplicated) bar sequence so they align with the candles.
 */
export const LightweightKlineChart: React.FC<LightweightKlineChartProps> = ({
  bars,
  decimals,
  subMode,
  rsiPeriod,
  rsiBands,
  macd,
  onHoverBar,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<SeriesRefs | null>(null);
  const barsByTimeRef = useRef<Map<number, NormalizedBar>>(new Map());
  const hoverRef = useRef(onHoverBar);
  hoverRef.current = onHoverBar;

  const showRsi = subMode === 'rsi' || subMode === 'both';
  const showMacd = subMode === 'macd' || subMode === 'both';
  const height = MAIN_HEIGHT + SUB_HEIGHT * ((showRsi ? 1 : 0) + (showMacd ? 1 : 0));

  const normalized = useMemo(() => normalizeBars(bars), [bars]);

  // (Re)build the chart whenever the pane layout changes; dispose on unmount.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      width: container.clientWidth || 900,
      height,
      layout: {
        background: { type: ColorType.Solid, color: '#0a0f1d' },
        textColor: '#94a3b8',
        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
        fontSize: 11,
        panes: { separatorColor: '#1e293b', separatorHoverColor: '#334155' },
      },
      grid: {
        vertLines: { color: '#111827' },
        horzLines: { color: '#1e293b' },
      },
      rightPriceScale: { borderColor: '#1e293b' },
      // Axis and crosshair in local time, matching the CandleChart readout (library default is UTC).
      localization: { timeFormatter: formatLocalCrosshairTime },
      timeScale: {
        borderColor: '#1e293b',
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: formatLocalTickMark,
      },
      crosshair: { mode: CrosshairMode.Normal },
    });
    chartRef.current = chart;

    const candles = chart.addSeries(
      CandlestickSeries,
      {
        upColor: UP,
        downColor: DOWN,
        borderUpColor: UP,
        borderDownColor: DOWN,
        wickUpColor: UP,
        wickDownColor: DOWN,
      },
      0,
    );
    const volume = chart.addSeries(
      HistogramSeries,
      { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false },
      0,
    );
    chart.priceScale('vol', 0).applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    candles.priceScale().applyOptions({ scaleMargins: { top: 0.06, bottom: 0.22 } });
    const lineOpts = { lineWidth: 1 as const, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false };
    const ma20 = chart.addSeries(LineSeries, { ...lineOpts, color: '#f59e0b' }, 0);
    const ma50 = chart.addSeries(LineSeries, { ...lineOpts, color: '#06b6d4' }, 0);

    let paneIndex = 0;
    let rsi: ISeriesApi<'Line'> | null = null;
    if (showRsi) {
      paneIndex += 1;
      rsi = chart.addSeries(
        LineSeries,
        {
          color: '#a855f7',
          lineWidth: 2,
          priceLineVisible: false,
          autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
          priceFormat: { type: 'price', precision: 1, minMove: 0.1 },
        },
        paneIndex,
      );
    }
    let dif: ISeriesApi<'Line'> | null = null;
    let dea: ISeriesApi<'Line'> | null = null;
    let hist: ISeriesApi<'Histogram'> | null = null;
    if (showMacd) {
      paneIndex += 1;
      hist = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, paneIndex);
      dif = chart.addSeries(LineSeries, { color: '#06b6d4', lineWidth: 2, priceLineVisible: false }, paneIndex);
      dea = chart.addSeries(LineSeries, { color: '#f59e0b', lineWidth: 1, priceLineVisible: false }, paneIndex);
    }

    const panes = chart.panes();
    panes.forEach((pane, i) => pane.setStretchFactor(i === 0 ? MAIN_HEIGHT : SUB_HEIGHT));

    seriesRef.current = { candles, volume, ma20, ma50, rsi, dif, dea, hist };

    const onCrosshair = (param: MouseEventParams<Time>) => {
      const cb = hoverRef.current;
      if (!cb) return;
      if (param.time === undefined || typeof param.time !== 'number') {
        cb(null);
        return;
      }
      cb(barsByTimeRef.current.get(param.time) ?? null);
    };
    chart.subscribeCrosshairMove(onCrosshair);

    const ro = new ResizeObserver(entries => {
      const w = Math.floor(entries[0]?.contentRect.width ?? 0);
      if (w > 0) chart.applyOptions({ width: w });
    });
    ro.observe(container);

    return () => {
      ro.disconnect();
      chart.unsubscribeCrosshairMove(onCrosshair);
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [height, showRsi, showMacd]);

  // Candle price precision follows the symbol's display decimals.
  useEffect(() => {
    const s = seriesRef.current;
    if (!s) return;
    const minMove = Math.pow(10, -decimals);
    const fmt = { type: 'price' as const, precision: decimals, minMove };
    s.candles.applyOptions({ priceFormat: fmt });
    s.ma20.applyOptions({ priceFormat: fmt });
    s.ma50.applyOptions({ priceFormat: fmt });
    const macdPrecision = decimals + 2;
    const macdFmt = { type: 'price' as const, precision: macdPrecision, minMove: Math.pow(10, -macdPrecision) };
    s.dif?.applyOptions({ priceFormat: macdFmt });
    s.dea?.applyOptions({ priceFormat: macdFmt });
    s.hist?.applyOptions({ priceFormat: macdFmt });
  }, [decimals, showRsi, showMacd]);

  // Series data.
  const [macdFast, macdSlow, macdSignal] = macd;
  useEffect(() => {
    const s = seriesRef.current;
    if (!s) return;
    barsByTimeRef.current = new Map(normalized.map(b => [b.time as number, b]));
    const times = normalized.map(b => b.time);
    s.candles.setData(toCandles(normalized));
    s.volume.setData(toVolume(normalized, UP_VOL, DOWN_VOL));
    s.ma20.setData(toLine(times, normalized.map(b => b.ma20)));
    s.ma50.setData(toLine(times, normalized.map(b => b.ma50)));

    const closes = normalized.map(b => b.close);
    if (s.rsi) s.rsi.setData(toLine(times, calculateRSI(closes, rsiPeriod)));
    if (s.dif && s.dea && s.hist) {
      const m = calculateMACD(closes, macdFast, macdSlow, macdSignal);
      s.dif.setData(toLine(times, m.macd));
      s.dea.setData(toLine(times, m.signal));
      s.hist.setData(
        toLine(times, m.hist).map(p => ({ ...p, color: p.value >= 0 ? UP : DOWN })),
      );
    }
  }, [normalized, rsiPeriod, macdFast, macdSlow, macdSignal, showRsi, showMacd]);

  // RSI band price lines (oversold / overbought) plus the neutral 50 line.
  const [rsiLow, rsiHigh] = rsiBands;
  useEffect(() => {
    const rsi = seriesRef.current?.rsi;
    if (!rsi) return;
    const lines: IPriceLine[] = [
      rsi.createPriceLine({ price: rsiHigh, color: '#ef4444', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: '' }),
      rsi.createPriceLine({ price: rsiLow, color: '#10b981', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: '' }),
      rsi.createPriceLine({ price: 50, color: '#334155', lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: '' }),
    ];
    return () => {
      // The chart may already be disposed if the layout changed in the same commit.
      if (seriesRef.current?.rsi === rsi) lines.forEach(l => rsi.removePriceLine(l));
    };
  }, [rsiLow, rsiHigh, showRsi, showMacd]);

  return <div ref={containerRef} className="w-full bg-[#0a0f1d]" style={{ height }} />;
};
