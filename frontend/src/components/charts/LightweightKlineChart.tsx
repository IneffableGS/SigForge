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
  type LogicalRange,
  type MouseEventParams,
  type Time,
} from 'lightweight-charts';
import type { KlineBar } from '../../types';
import { calculateBB, calculateEMA, calculateMACD, calculateRSI, calculateSMA } from '../../utils/math';
import { normalizeBars, toCandles, toLine, toVolume, type NormalizedBar } from './klineAdapter';
import { formatLocalCrosshairTime, formatLocalTickMark } from './chartTime';
import { CHART } from '../../theme/chartPalette';

export interface LightweightKlineChartProps {
  bars: KlineBar[];
  decimals: number;
  subMode: 'rsi' | 'macd' | 'both';
  rsiPeriod: number;
  /** [oversold, overbought] */
  rsiBands: [number, number];
  /** [fast, slow, signal] */
  macd: [number, number, number];
  maMode?: 'sma' | 'ema';
  showBB?: boolean;
  /** Optional crosshair readout: the bar under the cursor, or null when the cursor leaves. */
  onHoverBar?: (bar: KlineBar | null) => void;
  /** Called while the view reaches the oldest loaded bars (the caller loads the page before them). */
  onReachStart?: () => void;
  /** Changing it fits the whole loaded history into the view (after "since listing"). */
  fitAllToken?: number;
}

const UP = CHART.up;
const DOWN = CHART.down;
const UP_VOL = CHART.upVolume;
const DOWN_VOL = CHART.downVolume;
const MAIN_HEIGHT = 380;
const SUB_HEIGHT = 120;
/** Bars shown when a new data set arrives; the rest of the loaded history is a scroll or zoom away. */
const INITIAL_VISIBLE_BARS = 200;
/** Within this many bars of the oldest loaded one, the view asks for the page before it. */
const START_EDGE_BARS = 10;

interface SeriesRefs {
  candles: ISeriesApi<'Candlestick'>;
  volume: ISeriesApi<'Histogram'>;
  ma20: ISeriesApi<'Line'>;
  ma50: ISeriesApi<'Line'>;
  bbUpper: ISeriesApi<'Line'>;
  bbLower: ISeriesApi<'Line'>;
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
  maMode = 'sma',
  showBB = false,
  onHoverBar,
  onReachStart,
  fitAllToken = 0,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const fitKeyRef = useRef<{ interval: number; last: number } | null>(null);
  const seriesRef = useRef<SeriesRefs | null>(null);
  const barsByTimeRef = useRef<Map<number, NormalizedBar>>(new Map());
  const hoverRef = useRef(onHoverBar);
  hoverRef.current = onHoverBar;
  const reachStartRef = useRef(onReachStart);
  reachStartRef.current = onReachStart;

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
        background: { type: ColorType.Solid, color: CHART.background },
        textColor: CHART.text,
        fontFamily: CHART.font,
        fontSize: 12,
        panes: { separatorColor: CHART.separator, separatorHoverColor: CHART.separatorHover },
      },
      grid: {
        vertLines: { color: CHART.grid },
        horzLines: { color: CHART.grid },
      },
      rightPriceScale: { borderColor: CHART.axis },
      // Axis and crosshair in local time, matching the CandleChart readout (library default is UTC).
      localization: { timeFormatter: formatLocalCrosshairTime },
      timeScale: {
        borderColor: CHART.axis,
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: formatLocalTickMark,
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: CHART.crosshair, labelBackgroundColor: CHART.dif },
        horzLine: { color: CHART.crosshair, labelBackgroundColor: CHART.dif },
      },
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
    const ma20 = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.ma20 }, 0);
    const ma50 = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.ma50 }, 0);
    const bbUpper = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.label, lineStyle: LineStyle.Dashed }, 0);
    const bbLower = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.label, lineStyle: LineStyle.Dashed }, 0);

    let paneIndex = 0;
    let rsi: ISeriesApi<'Line'> | null = null;
    if (showRsi) {
      paneIndex += 1;
      rsi = chart.addSeries(
        LineSeries,
        {
          color: CHART.rsi,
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
      dif = chart.addSeries(LineSeries, { color: CHART.dif, lineWidth: 2, priceLineVisible: false }, paneIndex);
      dea = chart.addSeries(LineSeries, { color: CHART.dea, lineWidth: 1, priceLineVisible: false }, paneIndex);
    }

    const panes = chart.panes();
    panes.forEach((pane, i) => pane.setStretchFactor(i === 0 ? MAIN_HEIGHT : SUB_HEIGHT));

    seriesRef.current = { candles, volume, ma20, ma50, bbUpper, bbLower, rsi, dif, dea, hist };
    fitKeyRef.current = null;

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

    // Scrolled or zoomed out to the oldest loaded bars: ask for the page before them.
    const onRange = (range: LogicalRange | null) => {
      if (range && range.from < START_EDGE_BARS) reachStartRef.current?.();
    };
    chart.timeScale().subscribeVisibleLogicalRangeChange(onRange);

    const ro = new ResizeObserver(entries => {
      const w = Math.floor(entries[0]?.contentRect.width ?? 0);
      if (w > 0) chart.applyOptions({ width: w });
    });
    ro.observe(container);

    return () => {
      ro.disconnect();
      chart.timeScale().unsubscribeVisibleLogicalRangeChange(onRange);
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
    s.bbUpper.applyOptions({ priceFormat: fmt });
    s.bbLower.applyOptions({ priceFormat: fmt });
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
    const prevSet = fitKeyRef.current;
    barsByTimeRef.current = new Map(normalized.map(b => [b.time as number, b]));
    const times = normalized.map(b => b.time);
    const closes = normalized.map(b => b.close);
    const ma20Vals = maMode === 'ema' ? calculateEMA(closes, 20) : calculateSMA(closes, 20);
    const ma50Vals = maMode === 'ema' ? calculateEMA(closes, 50) : calculateSMA(closes, 50);
    s.candles.setData(toCandles(normalized));
    s.volume.setData(toVolume(normalized, UP_VOL, DOWN_VOL));
    s.ma20.setData(toLine(times, normalized.map((b, i) => (maMode === 'sma' ? b.ma20 ?? ma20Vals[i] : ma20Vals[i]))));
    s.ma50.setData(toLine(times, normalized.map((b, i) => (maMode === 'sma' ? b.ma50 ?? ma50Vals[i] : ma50Vals[i]))));
    if (showBB) {
      const bands = calculateBB(closes, 20, 2.0);
      s.bbUpper.setData(toLine(times, bands.upper));
      s.bbLower.setData(toLine(times, bands.lower));
    } else {
      s.bbUpper.setData([]);
      s.bbLower.setData([]);
    }
    if (s.rsi) s.rsi.setData(toLine(times, calculateRSI(closes, rsiPeriod)));
    if (s.dif && s.dea && s.hist) {
      const m = calculateMACD(closes, macdFast, macdSlow, macdSignal);
      s.dif.setData(toLine(times, m.macd));
      s.dea.setData(toLine(times, m.signal));
      s.hist.setData(
        toLine(times, m.hist).map(p => ({ ...p, color: p.value >= 0 ? UP : DOWN })),
      );
    }
    // A new data set (first load, other symbol or timeframe) shows its newest INITIAL_VISIBLE_BARS; a live
    // update or an older page keeps the operator's own view.
    if (normalized.length > 1) {
      const first = normalized[0].time as number;
      const last = normalized[normalized.length - 1].time as number;
      const interval = (normalized[1].time as number) - first;
      const timeScale = chartRef.current?.timeScale();
      // A new data set: first load, another timeframe, or no overlap with what was shown.
      const isNewSet = !prevSet || prevSet.interval !== interval || prevSet.last < first;
      fitKeyRef.current = { interval, last };
      // (The time scale is anchored to the newest bar, so older bars put in front leave the view where it is.)
      if (timeScale && isNewSet) {
        const n = normalized.length;
        if (n > INITIAL_VISIBLE_BARS) timeScale.setVisibleLogicalRange({ from: n - INITIAL_VISIBLE_BARS, to: n + 2 });
        else timeScale.fitContent();
      }
    }
  }, [normalized, rsiPeriod, macdFast, macdSlow, macdSignal, showRsi, showMacd, maMode, showBB]);

  // "Since listing" finished: the whole loaded history in view.
  useEffect(() => {
    if (fitAllToken > 0) chartRef.current?.timeScale().fitContent();
  }, [fitAllToken]);

  // RSI band price lines (oversold / overbought) plus the neutral 50 line.
  const [rsiLow, rsiHigh] = rsiBands;
  useEffect(() => {
    const rsi = seriesRef.current?.rsi;
    if (!rsi) return;
    const lines: IPriceLine[] = [
      rsi.createPriceLine({ price: rsiHigh, color: CHART.overbought, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: '' }),
      rsi.createPriceLine({ price: rsiLow, color: CHART.oversold, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: '' }),
      rsi.createPriceLine({ price: 50, color: CHART.midline, lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: '' }),
    ];
    return () => {
      // The chart may already be disposed if the layout changed in the same commit.
      if (seriesRef.current?.rsi === rsi) lines.forEach(l => rsi.removePriceLine(l));
    };
  }, [rsiLow, rsiHigh, showRsi, showMacd]);

  return <div ref={containerRef} className="w-full sf-chart-ground" style={{ height }} />;
};
