import { KlineBar } from '../types';

export function calculateSMA(data: number[], period: number): (number | undefined)[] {
  const result: (number | undefined)[] = [];
  for (let i = 0; i < data.length; i++) {
    if (i < period - 1) {
      result.push(undefined);
    } else {
      const slice = data.slice(i - period + 1, i + 1);
      const sum = slice.reduce((acc, val) => acc + val, 0);
      result.push(sum / period);
    }
  }
  return result;
}

export function calculateRSI(closes: number[], period: number = 14): (number | undefined)[] {
  const result: (number | undefined)[] = [];
  if (closes.length <= period) {
    return closes.map(() => undefined);
  }

  let gains = 0;
  let losses = 0;

  for (let i = 1; i <= period; i++) {
    const diff = closes[i] - closes[i - 1];
    if (diff >= 0) gains += diff;
    else losses += Math.abs(diff);
  }

  let avgGain = gains / period;
  let avgLoss = losses / period;

  for (let i = 0; i < period; i++) {
    result.push(undefined);
  }

  // Wilder RSI; no losses in the window -> RSI 100 (TradingView/TA-Lib convention).
  const rsiOf = (g: number, l: number) => (l === 0 ? 100 : 100 - 100 / (1 + g / l));
  result.push(rsiOf(avgGain, avgLoss));

  for (let i = period + 1; i < closes.length; i++) {
    const diff = closes[i] - closes[i - 1];
    const currentGain = diff > 0 ? diff : 0;
    const currentLoss = diff < 0 ? Math.abs(diff) : 0;

    avgGain = (avgGain * (period - 1) + currentGain) / period;
    avgLoss = (avgLoss * (period - 1) + currentLoss) / period;

    result.push(rsiOf(avgGain, avgLoss));
  }

  return result;
}

export function enrichKlinesWithIndicators(rawKlines: KlineBar[]): KlineBar[] {
  const closes = rawKlines.map(k => k.close);
  const ma20s = calculateSMA(closes, 20);
  const ma50s = calculateSMA(closes, 50);
  const rsis = calculateRSI(closes, 14);

  return rawKlines.map((bar, idx) => ({
    ...bar,
    ma20: ma20s[idx],
    ma50: ma50s[idx],
    rsi: rsis[idx],
  }));
}

export function calculateMACD(
  data: number[],
  fast: number = 12,
  slow: number = 26,
  signalPeriod: number = 9,
): { macd: (number | undefined)[]; signal: (number | undefined)[]; hist: (number | undefined)[] } {
  const ema = (period: number): (number | undefined)[] => {
    const out: (number | undefined)[] = [];
    const k = 2 / (period + 1);
    let prev: number | undefined;
    data.forEach((v, i) => {
      if (i < period - 1) {
        out.push(undefined);
        return;
      }
      if (prev === undefined) {
        prev = data.slice(0, period).reduce((a, b) => a + b, 0) / period;
      } else {
        prev = v * k + prev * (1 - k);
      }
      out.push(prev);
    });
    return out;
  };

  const emaFast = ema(fast);
  const emaSlow = ema(slow);
  const macd = data.map((_, i) =>
    emaFast[i] !== undefined && emaSlow[i] !== undefined
      ? (emaFast[i] as number) - (emaSlow[i] as number)
      : undefined,
  );

  const firstIdx = macd.findIndex(v => v !== undefined);
  const signal: (number | undefined)[] = data.map(() => undefined);
  if (firstIdx >= 0) {
    const valid = macd.slice(firstIdx) as number[];
    const k = 2 / (signalPeriod + 1);
    let prev: number | undefined;
    valid.forEach((v, i) => {
      if (i < signalPeriod - 1) {
        signal[firstIdx + i] = undefined;
        return;
      }
      if (prev === undefined) {
        prev = valid.slice(0, signalPeriod).reduce((a, b) => a + b, 0) / signalPeriod;
      } else {
        prev = v * k + prev * (1 - k);
      }
      signal[firstIdx + i] = prev;
    });
  }
  const hist = macd.map((v, i) =>
    v !== undefined && signal[i] !== undefined ? v - (signal[i] as number) : undefined,
  );
  return { macd, signal, hist };
}

/** Placeholder rendered for any value the backend has not (yet) supplied. */
export const NO_DATA = '--';

export function isNum(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}

export function formatUsdt(amount: number | null | undefined, decimals: number = 2): string {
  if (!isNum(amount)) return NO_DATA;
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

export function formatCompactUsd(amount: number | null | undefined): string {
  if (!isNum(amount)) return NO_DATA;
  if (Math.abs(amount) >= 1_000_000_000) {
    return `$${(amount / 1_000_000_000).toFixed(2)}B`;
  }
  if (Math.abs(amount) >= 1_000_000) {
    return `$${(amount / 1_000_000).toFixed(2)}M`;
  }
  if (Math.abs(amount) >= 1_000) {
    return `$${(amount / 1_000).toFixed(1)}k`;
  }
  return `$${amount.toFixed(2)}`;
}

export function formatBps(bps: number | null | undefined): string {
  if (!isNum(bps)) return NO_DATA;
  const sign = bps > 0 ? '+' : '';
  return `${sign}${bps.toFixed(1)} bps`;
}

/** `pct` is a fraction (0.012 -> "+1.20%"). */
export function formatPercent(pct: number | null | undefined): string {
  if (!isNum(pct)) return NO_DATA;
  const sign = pct > 0 ? '+' : '';
  return `${sign}${(pct * 100).toFixed(2)}%`;
}

/** Fixed-decimal number or "--" when missing. */
export function formatNum(v: number | null | undefined, decimals: number = 2, suffix: string = ''): string {
  return isNum(v) ? `${v.toFixed(decimals)}${suffix}` : NO_DATA;
}

/** "HH:MM:SS" until `targetMs`, or "--" when unknown. */
export function formatCountdown(targetMs: number | null | undefined, nowMs: number = Date.now()): string {
  if (!isNum(targetMs) || targetMs <= 0) return NO_DATA;
  const total = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const sec = total % 60;
  return [h, m, sec].map(x => String(x).padStart(2, '0')).join(':');
}

/** TradingView SMA-seeded Exponential Moving Average (`ta.ema`). */
export function calculateEMA(data: number[], period: number): (number | undefined)[] {
  if (period <= 0) return data.map(() => undefined);
  const out: (number | undefined)[] = [];
  const k = 2 / (period + 1);
  let prev: number | undefined;
  for (let i = 0; i < data.length; i++) {
    if (i < period - 1) {
      out.push(undefined);
    } else if (prev === undefined) {
      prev = data.slice(0, period).reduce((acc, v) => acc + v, 0) / period;
      out.push(prev);
    } else {
      prev = data[i] * k + prev * (1 - k);
      out.push(prev);
    }
  }
  return out;
}

/** TradingView Bollinger Bands (`ta.bb`, population stdev ddof=0). */
export function calculateBB(
  data: number[],
  period: number = 20,
  mult: number = 2.0,
): { basis: (number | undefined)[]; upper: (number | undefined)[]; lower: (number | undefined)[] } {
  const basis = calculateSMA(data, period);
  const upper: (number | undefined)[] = [];
  const lower: (number | undefined)[] = [];
  for (let i = 0; i < data.length; i++) {
    const mid = basis[i];
    if (mid === undefined) {
      upper.push(undefined);
      lower.push(undefined);
      continue;
    }
    const slice = data.slice(i - period + 1, i + 1);
    const variance = slice.reduce((acc, v) => acc + (v - mid) * (v - mid), 0) / period;
    const sd = Math.sqrt(variance);
    upper.push(mid + mult * sd);
    lower.push(mid - mult * sd);
  }
  return { basis, upper, lower };
}
