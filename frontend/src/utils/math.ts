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

  const rsFirst = avgLoss === 0 ? 100 : avgGain / avgLoss;
  result.push(100 - (100 / (1 + rsFirst)));

  for (let i = period + 1; i < closes.length; i++) {
    const diff = closes[i] - closes[i - 1];
    const currentGain = diff > 0 ? diff : 0;
    const currentLoss = diff < 0 ? Math.abs(diff) : 0;

    avgGain = (avgGain * (period - 1) + currentGain) / period;
    avgLoss = (avgLoss * (period - 1) + currentLoss) / period;

    const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
    result.push(100 - (100 / (1 + rs)));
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

export function formatUsdt(amount: number, decimals: number = 2): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount).replace('$', '$');
}

export function formatCompactUsd(amount: number): string {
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

export function formatBps(bps: number): string {
  const sign = bps > 0 ? '+' : '';
  return `${sign}${bps.toFixed(1)} bps`;
}

export function formatPercent(pct: number): string {
  const sign = pct > 0 ? '+' : '';
  return `${sign}${(pct * 100).toFixed(2)}%`;
}
