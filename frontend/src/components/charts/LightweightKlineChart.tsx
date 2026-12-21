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
  type ISeriesPrimitive,
  type ISeriesPrimitiveAxisView,
  type LogicalRange,
  type MouseEventParams,
  type Time,
} from 'lightweight-charts';
import type { KlineBar } from '../../types';
import type { PositionChartOverlay } from '../../types/cockpit';
import {
  calculateATR,
  calculateBB,
  calculateEMA,
  calculateKDJ,
  calculateMACD,
  calculateRSI,
  calculateSMA,
  calculateVWAP,
} from '../../utils/math';
import { normalizeBars, toCandles, toLine, toVolume, type NormalizedBar } from './klineAdapter';
import { formatLocalCrosshairTime, formatLocalTickMark } from './chartTime';
import { CHART } from '../../theme/chartPalette';

export type OiHistPoint = { t: number; oiUsd: number };

export interface LightweightKlineChartProps {
  bars: KlineBar[];
  decimals: number;
  showRsi?: boolean;
  showMacd?: boolean;
  showAtr?: boolean;
  showKdj?: boolean;
  showOi?: boolean;
  showVwap?: boolean;
  showBB?: boolean;
  rsiPeriod: number;
  /** [oversold, overbought] */
  rsiBands: [number, number];
  /** [fast, slow, signal] */
  macd: [number, number, number];
  maMode?: 'sma' | 'ema';
  bbPeriod?: number;
  bbMult?: number;
  atrPeriod?: number;
  kdjPeriod?: number;
  kdjSignal?: number;
  vwapAnchor?: 'day' | 'all';
  /** Open-interest hist aligned by unix seconds (from Binance openInterestHist). */
  oiHistory?: OiHistPoint[];
  /** Optional crosshair readout: the bar under the cursor, or null when the cursor leaves. */
  onHoverBar?: (bar: KlineBar | null) => void;
  /** Called while the view reaches the oldest loaded bars (the caller loads the page before them). */
  onReachStart?: () => void;
  /** Changing it fits the whole loaded history into the view (after "since listing"). */
  fitAllToken?: number;
  /** Main candlestick pane height in px (defaults to 380). */
  mainHeight?: number;
  /** Optional active position overlay lines for the currently charted contract. */
  positionOverlay?: PositionChartOverlay | null;
  /** Toggle rendering of Entry / Liq / SL / TP price lines on the main candlestick pane. */
  showPositionLines?: boolean;
}

const UP = CHART.up;
const DOWN = CHART.down;
const UP_VOL = CHART.upVolume;
const DOWN_VOL = CHART.downVolume;
const MAIN_HEIGHT = 380;
const SUB_HEIGHT = 110;
/** Bars shown when a new data set arrives; the rest of the loaded history is a scroll or zoom away. */
const INITIAL_VISIBLE_BARS = 200;
/** Within this many bars of the oldest loaded one, the view asks for the page before it. */
const START_EDGE_BARS = 10;

function lastSeriesPrice(series: ISeriesApi<'Line'>): number | null {
  const rows = series.data();
  for (let i = rows.length - 1; i >= 0; i -= 1) {
    const row = rows[i];
    if (row && 'value' in row && typeof row.value === 'number' && Number.isFinite(row.value)) return row.value;
  }
  return null;
}

/** Axis number in the series colour, with no filled chip behind it. */
function plainAxisLabel(series: ISeriesApi<'Line'>, color: string, fixedPrice?: () => number | null): ISeriesPrimitiveAxisView {
  const priceOf = () => {
    const fixed = fixedPrice?.();
    if (fixed != null) return fixed;
    return lastSeriesPrice(series);
  };
  return {
    coordinate() {
      const price = priceOf();
      if (price == null) return 0;
      return series.priceToCoordinate(price) ?? 0;
    },
    text() {
      const price = priceOf();
      return price == null ? '' : series.priceFormatter().format(price);
    },
    textColor() {
      return color;
    },
    backColor() {
      return 'transparent';
    },
    tickVisible() {
      return false;
    },
    visible() {
      const price = priceOf();
      return price != null && series.priceToCoordinate(price) != null;
    },
  };
}

function attachPlainLabels(series: ISeriesApi<'Line'>, color: string, extras: { color: string; price: () => number | null }[] = []): void {
  const views = [plainAxisLabel(series, color), ...extras.map(extra => plainAxisLabel(series, extra.color, extra.price))];
  const primitive: ISeriesPrimitive = { priceAxisViews: () => views };
  series.attachPrimitive(primitive);
}

interface SeriesRefs {
  candles: ISeriesApi<'Candlestick'>;
  volume: ISeriesApi<'Histogram'>;
  ma20: ISeriesApi<'Line'>;
  ma50: ISeriesApi<'Line'>;
  vwap: ISeriesApi<'Line'>;
  bbUpper: ISeriesApi<'Line'>;
  bbMid: ISeriesApi<'Line'>;
  bbLower: ISeriesApi<'Line'>;
  rsi: ISeriesApi<'Line'> | null;
  dif: ISeriesApi<'Line'> | null;
  dea: ISeriesApi<'Line'> | null;
  hist: ISeriesApi<'Histogram'> | null;
  atr: ISeriesApi<'Line'> | null;
  kLine: ISeriesApi<'Line'> | null;
  dLine: ISeriesApi<'Line'> | null;
  jLine: ISeriesApi<'Line'> | null;
  oi: ISeriesApi<'Line'> | null;
}

/**
 * K-line chart on TradingView lightweight-charts (Apache-2.0).
 * Pane 0: candles + volume + MA + optional VWAP/BOLL; then optional RSI / MACD / ATR / KDJ / OI panes.
 */
export const LightweightKlineChart: React.FC<LightweightKlineChartProps> = ({
  bars,
  decimals,
  showRsi = false,
  showMacd = false,
  showAtr = false,
  showKdj = false,
  showOi = false,
  showVwap = false,
  showBB = false,
  rsiPeriod,
  rsiBands,
  macd,
  maMode = 'sma',
  bbPeriod = 20,
  bbMult = 2,
  atrPeriod = 14,
  kdjPeriod = 9,
  kdjSignal = 3,
  vwapAnchor = 'day',
  oiHistory = [],
  onHoverBar,
  onReachStart,
  fitAllToken = 0,
  mainHeight = MAIN_HEIGHT,
  positionOverlay = null,
  showPositionLines = true,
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

  const rsiBandsRef = useRef(rsiBands);
  rsiBandsRef.current = rsiBands;
  const subCount = (showRsi ? 1 : 0) + (showMacd ? 1 : 0) + (showAtr ? 1 : 0) + (showKdj ? 1 : 0) + (showOi ? 1 : 0);
  const resolvedMainHeight = Math.max(240, mainHeight);
  const height = resolvedMainHeight + SUB_HEIGHT * Math.max(subCount, 0);

  const normalized = useMemo(() => normalizeBars(bars), [bars]);
  const layoutKey = `${showRsi}-${showMacd}-${showAtr}-${showKdj}-${showOi}-${resolvedMainHeight}`;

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
    const indicatorOpts = { ...lineOpts, lastValueVisible: false };
    const ma20 = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.ma20 }, 0);
    const ma50 = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.ma50 }, 0);
    const vwap = chart.addSeries(LineSeries, { ...lineOpts, color: '#7c3aed', lineWidth: 2 }, 0);
    const bbUpper = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.label, lineStyle: LineStyle.Dashed }, 0);
    const bbMid = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.midline, lineStyle: LineStyle.Dotted }, 0);
    const bbLower = chart.addSeries(LineSeries, { ...lineOpts, color: CHART.label, lineStyle: LineStyle.Dashed }, 0);

    let paneIndex = 0;
    let rsi: ISeriesApi<'Line'> | null = null;
    if (showRsi) {
      paneIndex += 1;
      rsi = chart.addSeries(
        LineSeries,
        {
          ...indicatorOpts,
          color: CHART.rsi,
          lineWidth: 2,
          autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
          priceFormat: { type: 'price', precision: 1, minMove: 0.1 },
        },
        paneIndex,
      );
      attachPlainLabels(rsi, CHART.rsi, [
        { color: CHART.overbought, price: () => rsiBandsRef.current[1] },
        { color: CHART.oversold, price: () => rsiBandsRef.current[0] },
      ]);
    }
    let dif: ISeriesApi<'Line'> | null = null;
    let dea: ISeriesApi<'Line'> | null = null;
    let hist: ISeriesApi<'Histogram'> | null = null;
    if (showMacd) {
      paneIndex += 1;
      hist = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, paneIndex);
      dif = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.dif, lineWidth: 2 }, paneIndex);
      dea = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.dea, lineWidth: 1 }, paneIndex);
      attachPlainLabels(dif, CHART.dif);
      attachPlainLabels(dea, CHART.dea);
    }
    let atr: ISeriesApi<'Line'> | null = null;
    if (showAtr) {
      paneIndex += 1;
      atr = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.ma20, lineWidth: 2 }, paneIndex);
      attachPlainLabels(atr, CHART.ma20);
    }
    let kLine: ISeriesApi<'Line'> | null = null;
    let dLine: ISeriesApi<'Line'> | null = null;
    let jLine: ISeriesApi<'Line'> | null = null;
    if (showKdj) {
      paneIndex += 1;
      kLine = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.dif, lineWidth: 2 }, paneIndex);
      dLine = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.dea, lineWidth: 1 }, paneIndex);
      jLine = chart.addSeries(LineSeries, { ...indicatorOpts, color: CHART.down, lineWidth: 1 }, paneIndex);
      attachPlainLabels(kLine, CHART.dif);
      attachPlainLabels(dLine, CHART.dea);
      attachPlainLabels(jLine, CHART.down);
    }
    let oi: ISeriesApi<'Line'> | null = null;
    if (showOi) {
      paneIndex += 1;
      oi = chart.addSeries(
        LineSeries,
        { ...indicatorOpts, color: '#0e7490', lineWidth: 2, priceFormat: { type: 'volume' } },
        paneIndex,
      );
      attachPlainLabels(oi, '#0e7490');
    }

    const panes = chart.panes();
    panes.forEach((pane, i) => pane.setStretchFactor(i === 0 ? resolvedMainHeight : SUB_HEIGHT));

    seriesRef.current = {
      candles, volume, ma20, ma50, vwap, bbUpper, bbMid, bbLower,
      rsi, dif, dea, hist, atr, kLine, dLine, jLine, oi,
    };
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
  }, [height, layoutKey, showRsi, showMacd, showAtr, showKdj, showOi]);

  useEffect(() => {
    const s = seriesRef.current;
    if (!s) return;
    const minMove = Math.pow(10, -decimals);
    const fmt = { type: 'price' as const, precision: decimals, minMove };
    s.candles.applyOptions({ priceFormat: fmt });
    s.ma20.applyOptions({ priceFormat: fmt });
    s.ma50.applyOptions({ priceFormat: fmt });
    s.vwap.applyOptions({ priceFormat: fmt });
    s.bbUpper.applyOptions({ priceFormat: fmt });
    s.bbMid.applyOptions({ priceFormat: fmt });
    s.bbLower.applyOptions({ priceFormat: fmt });
    const macdPrecision = decimals + 2;
    const macdFmt = { type: 'price' as const, precision: macdPrecision, minMove: Math.pow(10, -macdPrecision) };
    s.dif?.applyOptions({ priceFormat: macdFmt });
    s.dea?.applyOptions({ priceFormat: macdFmt });
    s.hist?.applyOptions({ priceFormat: macdFmt });
    s.atr?.applyOptions({ priceFormat: fmt });
  }, [decimals, layoutKey]);

  const [macdFast, macdSlow, macdSignal] = macd;
  useEffect(() => {
    const s = seriesRef.current;
    if (!s) return;
    const prevSet = fitKeyRef.current;
    barsByTimeRef.current = new Map(normalized.map(b => [b.time as number, b]));
    const times = normalized.map(b => b.time);
    const closes = normalized.map(b => b.close);
    const highs = normalized.map(b => b.high);
    const lows = normalized.map(b => b.low);
    const volumes = normalized.map(b => b.volume);
    const timesSec = normalized.map(b => b.time as number);
    const ma20Vals = maMode === 'ema' ? calculateEMA(closes, 20) : calculateSMA(closes, 20);
    const ma50Vals = maMode === 'ema' ? calculateEMA(closes, 50) : calculateSMA(closes, 50);
    s.candles.setData(toCandles(normalized));
    s.volume.setData(toVolume(normalized, UP_VOL, DOWN_VOL));
    s.ma20.setData(toLine(times, normalized.map((b, i) => (maMode === 'sma' ? b.ma20 ?? ma20Vals[i] : ma20Vals[i]))));
    s.ma50.setData(toLine(times, normalized.map((b, i) => (maMode === 'sma' ? b.ma50 ?? ma50Vals[i] : ma50Vals[i]))));

    if (showVwap) {
      s.vwap.setData(toLine(times, calculateVWAP(highs, lows, closes, volumes, timesSec, vwapAnchor)));
    } else {
      s.vwap.setData([]);
    }

    if (showBB) {
      const bands = calculateBB(closes, bbPeriod, bbMult);
      s.bbUpper.setData(toLine(times, bands.upper));
      s.bbMid.setData(toLine(times, bands.basis));
      s.bbLower.setData(toLine(times, bands.lower));
    } else {
      s.bbUpper.setData([]);
      s.bbMid.setData([]);
      s.bbLower.setData([]);
    }

    if (s.rsi) s.rsi.setData(toLine(times, calculateRSI(closes, rsiPeriod)));
    if (s.dif && s.dea && s.hist) {
      const m = calculateMACD(closes, macdFast, macdSlow, macdSignal);
      s.dif.setData(toLine(times, m.macd));
      s.dea.setData(toLine(times, m.signal));
      s.hist.setData(toLine(times, m.hist).map(p => ({ ...p, color: p.value >= 0 ? UP : DOWN })));
    }
    if (s.atr) s.atr.setData(toLine(times, calculateATR(highs, lows, closes, atrPeriod)));
    if (s.kLine && s.dLine && s.jLine) {
      const kdj = calculateKDJ(highs, lows, closes, kdjPeriod, kdjSignal);
      s.kLine.setData(toLine(times, kdj.k));
      s.dLine.setData(toLine(times, kdj.d));
      s.jLine.setData(toLine(times, kdj.j));
    }
    if (s.oi) {
      // Align OI hist onto the candle timeline by nearest earlier sample (step hold).
      if (oiHistory.length === 0 || normalized.length === 0) {
        s.oi.setData([]);
      } else {
        const sorted = [...oiHistory].sort((a, b) => a.t - b.t);
        let j = 0;
        const vals: (number | undefined)[] = [];
        for (const t of timesSec) {
          while (j + 1 < sorted.length && sorted[j + 1].t <= t) j += 1;
          vals.push(sorted[j].t <= t ? sorted[j].oiUsd : undefined);
        }
        s.oi.setData(toLine(times, vals));
      }
    }

    if (normalized.length > 1) {
      const first = normalized[0].time as number;
      const last = normalized[normalized.length - 1].time as number;
      const interval = (normalized[1].time as number) - first;
      const timeScale = chartRef.current?.timeScale();
      const isNewSet = !prevSet || prevSet.interval !== interval || prevSet.last < first;
      fitKeyRef.current = { interval, last };
      if (timeScale && isNewSet) {
        const n = normalized.length;
        if (n > INITIAL_VISIBLE_BARS) timeScale.setVisibleLogicalRange({ from: n - INITIAL_VISIBLE_BARS, to: n + 2 });
        else timeScale.fitContent();
      }
    }
  }, [
    normalized, rsiPeriod, macdFast, macdSlow, macdSignal, maMode,
    showVwap, showBB, bbPeriod, bbMult, atrPeriod, kdjPeriod, kdjSignal, vwapAnchor,
    oiHistory, layoutKey,
  ]);

  useEffect(() => {
    if (fitAllToken > 0) chartRef.current?.timeScale().fitContent();
  }, [fitAllToken]);

  const [rsiLow, rsiHigh] = rsiBands;
  useEffect(() => {
    const rsi = seriesRef.current?.rsi;
    if (!rsi) return;
    const lines: IPriceLine[] = [
      rsi.createPriceLine({ price: rsiHigh, color: CHART.overbought, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: '' }),
      rsi.createPriceLine({ price: rsiLow, color: CHART.oversold, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: '' }),
      rsi.createPriceLine({ price: 50, color: CHART.midline, lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: '' }),
    ];
    return () => {
      if (seriesRef.current?.rsi === rsi) lines.forEach(l => rsi.removePriceLine(l));
    };
  }, [rsiLow, rsiHigh, layoutKey]);

  useEffect(() => {
    const candles = seriesRef.current?.candles;
    if (!candles || !showPositionLines || !positionOverlay) return;
    const lines: IPriceLine[] = [];
    const addLine = (price: number | null | undefined, color: string, lineStyle: LineStyle, title: string) => {
      if (price === null || price === undefined || !Number.isFinite(price) || price <= 0) return;
      lines.push(
        candles.createPriceLine({
          price,
          color,
          lineWidth: 1,
          lineStyle,
          axisLabelVisible: true,
          title,
        }),
      );
    };

    const sideTag = positionOverlay.side === 'LONG' ? 'LONG' : 'SHORT';
    addLine(positionOverlay.entry, '#0462d3', LineStyle.Dashed, `ENTRY ${sideTag}`);
    addLine(positionOverlay.liq, '#c22c44', LineStyle.LargeDashed, 'LIQ');
    addLine(positionOverlay.stop, '#9a5c0a', LineStyle.Dotted, 'SL');
    addLine(positionOverlay.take, '#0d7a50', LineStyle.Dashed, 'TP');

    return () => {
      if (seriesRef.current?.candles === candles) {
        lines.forEach(l => candles.removePriceLine(l));
      }
    };
  }, [positionOverlay, showPositionLines, layoutKey]);

  return <div ref={containerRef} className="w-full sf-chart-ground" style={{ height: Math.max(height, resolvedMainHeight) }} />;
};
