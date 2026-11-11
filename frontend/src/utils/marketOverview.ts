// Market overview page: parsers for the /api/market/* bodies and the pure geometry/colour helpers.
// Values are copied as the backend sends them; a missing value stays null ("--" on screen).

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const list = (v: unknown): any[] => (Array.isArray(v) ? v : []);

// --- heatmap ------------------------------------------------------------------------------------

export interface HeatTile {
  symbol: string;
  base: string;
  lastPrice: number | null;
  changePct: number | null;
  quoteVolume: number;
}

export function parseHeatmap(body: any): HeatTile[] {
  return list(body?.tiles)
    .filter(t => typeof t?.symbol === 'string' && num(t?.quote_volume) !== null && t.quote_volume > 0)
    .map(t => ({
      symbol: t.symbol,
      base: str(t.base) ?? t.symbol,
      lastPrice: num(t.last_price),
      changePct: num(t.change_pct),
      quoteVolume: t.quote_volume,
    }));
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * Squarified treemap (Bruls, Huizing, van Wijk): areas proportional to `values`, laid out in
 * `width` x `height`, aspect ratios kept near 1. Returns one rect per value, in input order.
 */
export function squarify(values: number[], width: number, height: number): Rect[] {
  const out: Rect[] = values.map(() => ({ x: 0, y: 0, w: 0, h: 0 }));
  const total = values.reduce((a, v) => a + Math.max(0, v), 0);
  if (total <= 0 || width <= 0 || height <= 0) return out;
  const scale = (width * height) / total;
  const order = values.map((v, i) => ({ i, a: Math.max(0, v) * scale })).filter(e => e.a > 0).sort((p, q) => q.a - p.a);
  let x = 0;
  let y = 0;
  let w = width;
  let h = height;
  let row: { i: number; a: number }[] = [];
  const worst = (r: { a: number }[], side: number) => {
    const s = r.reduce((acc, e) => acc + e.a, 0);
    const max = Math.max(...r.map(e => e.a));
    const min = Math.min(...r.map(e => e.a));
    return Math.max((side * side * max) / (s * s), (s * s) / (side * side * min));
  };
  const layout = (r: { i: number; a: number }[]) => {
    const s = r.reduce((acc, e) => acc + e.a, 0);
    if (w >= h) {
      const colW = s / h;
      let cy = y;
      for (const e of r) {
        const eh = e.a / colW;
        out[e.i] = { x, y: cy, w: colW, h: eh };
        cy += eh;
      }
      x += colW;
      w -= colW;
    } else {
      const rowH = s / w;
      let cx = x;
      for (const e of r) {
        const ew = e.a / rowH;
        out[e.i] = { x: cx, y, w: ew, h: rowH };
        cx += ew;
      }
      y += rowH;
      h -= rowH;
    }
  };
  for (const e of order) {
    const side = Math.min(w, h);
    if (!row.length || worst([...row, e], side) <= worst(row, side)) {
      row.push(e);
    } else {
      layout(row);
      row = [e];
    }
  }
  if (row.length) layout(row);
  return out;
}

/** Diverging steps for a 24h change (%): 4 down, a neutral band, 4 up. */
export const CHANGE_STEPS = [-8, -4, -2, -0.5, 0.5, 2, 4, 8] as const;
const DOWN_RAMP = ['#a8233c', '#d65a6f', '#eb9fab', '#f6d5db'];
const UP_RAMP = ['#cfe9dc', '#8ccbac', '#3f9e74', '#0b6e4b'];
const NEUTRAL = '#e6e6e6';

/** Fill and ink for a change: dark steps take white ink, light steps near-black (DESIGN: text on a fill). */
export function changeFill(changePct: number | null): { fill: string; ink: string } {
  if (changePct === null) return { fill: NEUTRAL, ink: '#3a3a3a' };
  if (changePct <= CHANGE_STEPS[0]) return { fill: DOWN_RAMP[0], ink: '#ffffff' };
  if (changePct <= CHANGE_STEPS[1]) return { fill: DOWN_RAMP[1], ink: '#ffffff' };
  if (changePct <= CHANGE_STEPS[2]) return { fill: DOWN_RAMP[2], ink: '#141414' };
  if (changePct < CHANGE_STEPS[3]) return { fill: DOWN_RAMP[3], ink: '#141414' };
  if (changePct <= CHANGE_STEPS[4]) return { fill: NEUTRAL, ink: '#141414' };
  if (changePct < CHANGE_STEPS[5]) return { fill: UP_RAMP[0], ink: '#141414' };
  if (changePct < CHANGE_STEPS[6]) return { fill: UP_RAMP[1], ink: '#141414' };
  if (changePct < CHANGE_STEPS[7]) return { fill: UP_RAMP[2], ink: '#ffffff' };
  return { fill: UP_RAMP[3], ink: '#ffffff' };
}

/** Legend swatches for the heatmap, low to high. */
export const CHANGE_LEGEND: { label: string; fill: string }[] = [
  { label: '≤ -8%', fill: DOWN_RAMP[0] },
  { label: '-4%', fill: DOWN_RAMP[1] },
  { label: '-2%', fill: DOWN_RAMP[2] },
  { label: '-0.5%', fill: DOWN_RAMP[3] },
  { label: '0', fill: NEUTRAL },
  { label: '+0.5%', fill: UP_RAMP[0] },
  { label: '+2%', fill: UP_RAMP[1] },
  { label: '+4%', fill: UP_RAMP[2] },
  { label: '≥ +8%', fill: UP_RAMP[3] },
];

// --- funding ------------------------------------------------------------------------------------

export interface FundingRow {
  symbol: string;
  rate: number;
  annualizedPct: number | null;
  intervalHours: number | null;
  nextFundingTime: number | null;
  markPrice: number | null;
}

export function parseFunding(body: any): FundingRow[] {
  return list(body?.rates)
    .filter(r => typeof r?.symbol === 'string' && num(r?.fundingRate8h) !== null)
    .map(r => ({
      symbol: r.symbol,
      rate: r.fundingRate8h,
      annualizedPct: num(r.fundingRateAnnualizedPct),
      intervalHours: num(r.fundingIntervalHours),
      nextFundingTime: num(r.nextFundingTime),
      markPrice: num(r.markPrice),
    }));
}

export type FundingSort = 'high' | 'low' | 'abs';

export function sortFunding(rows: FundingRow[], sort: FundingSort, query: string): FundingRow[] {
  const q = query.trim().toUpperCase();
  const kept = q ? rows.filter(r => r.symbol.includes(q)) : [...rows];
  const key = (r: FundingRow) => (sort === 'abs' ? -Math.abs(r.rate) : sort === 'high' ? -r.rate : r.rate);
  return kept.sort((a, b) => key(a) - key(b) || a.symbol.localeCompare(b.symbol));
}

// --- liquidations -------------------------------------------------------------------------------

export interface LiquidationVenue {
  venue: string;
  available: boolean;
  longUsd: number | null;
  shortUsd: number | null;
  events: number | null;
  /** Covered contracts on this venue; `events` is how many of them reported in the window. */
  marketsCovered: number | null;
  /** When this venue's hours were fetched (each venue is cached on its own). */
  fetchedAtMs: number | null;
  coverage: string | null;
}

export interface Liquidations {
  hours: number;
  longUsd: number | null;
  shortUsd: number | null;
  venues: LiquidationVenue[];
  hourly: { t: number; longUsd: number; shortUsd: number; events: number | null }[];
  /** Whole hours with no liquidation from any venue: probable collector gaps (missing, not zero). */
  gapHours: number[];
  top: { symbol: string; longUsd: number; shortUsd: number }[];
  /** The coins covered (Crypto 20 members). */
  coins: string[];
}

export function parseLiquidations(body: any): Liquidations {
  return {
    hours: num(body?.hours) ?? 24,
    longUsd: num(body?.long_usd),
    shortUsd: num(body?.short_usd),
    venues: list(body?.venues).map(v => ({
      venue: String(v?.venue ?? ''),
      available: v?.available === true,
      longUsd: num(v?.long_usd),
      shortUsd: num(v?.short_usd),
      events: num(v?.events),
      marketsCovered: num(v?.markets_covered),
      fetchedAtMs: num(v?.fetched_at_ms),
      coverage: str(v?.coverage),
    })),
    hourly: list(body?.hourly)
      .filter(h => num(h?.t) !== null)
      .map(h => ({ t: h.t, longUsd: num(h.long_usd) ?? 0, shortUsd: num(h.short_usd) ?? 0, events: num(h.events) })),
    gapHours: list(body?.gap_hours).filter((t): t is number => num(t) !== null),
    coins: list(body?.coins).filter((c): c is string => typeof c === 'string'),
    top: list(body?.top_symbols)
      .filter(s => typeof s?.symbol === 'string')
      .map(s => ({ symbol: s.symbol, longUsd: num(s.long_usd) ?? 0, shortUsd: num(s.short_usd) ?? 0 })),
  };
}

/** Consecutive hour starts folded into [start, end) ranges (end = last hour + 1h). */
export function hourRanges(hours: number[]): [number, number][] {
  const H = 3_600_000;
  const out: [number, number][] = [];
  for (const t of [...hours].sort((a, b) => a - b)) {
    const last = out[out.length - 1];
    if (last && last[1] === t) last[1] = t + H;
    else out.push([t, t + H]);
  }
  return out;
}

// --- long / short -------------------------------------------------------------------------------

export const RATIO_KEYS = ['global_account', 'top_account', 'top_position', 'taker_volume'] as const;
export type RatioKey = (typeof RATIO_KEYS)[number];
export interface RatioPoint {
  t: number;
  value: number;
  longShare: number | null;
}
export interface SymbolRatios {
  series: Record<RatioKey, RatioPoint[]>;
  errors: Partial<Record<RatioKey, string>>;
}

export function parseLongShort(body: any): Record<string, SymbolRatios> {
  const out: Record<string, SymbolRatios> = {};
  const symbols = body?.symbols && typeof body.symbols === 'object' ? body.symbols : {};
  for (const [symbol, raw] of Object.entries<any>(symbols)) {
    const series = {} as Record<RatioKey, RatioPoint[]>;
    const errors: Partial<Record<RatioKey, string>> = {};
    for (const key of RATIO_KEYS) {
      series[key] = list(raw?.series?.[key])
        .filter(p => num(p?.t) !== null && num(p?.value) !== null)
        .map(p => ({ t: p.t, value: p.value, longShare: num(p.long_share) }));
      const err = str(raw?.errors?.[key]);
      if (err) errors[key] = err;
    }
    out[symbol] = { series, errors };
  }
  return out;
}

export const latest = <T,>(xs: T[]): T | null => (xs.length ? xs[xs.length - 1] : null);

// --- options ------------------------------------------------------------------------------------

export interface StrikeOi {
  strike: number;
  callOi: number;
  putOi: number;
}
export interface ExpiryOi {
  expiry: string;
  daysToExpiry: number | null;
  callOi: number;
  putOi: number;
  oiUsd: number | null;
  putCallRatio: number | null;
  maxPain: number | null;
  strikes: StrikeOi[];
}
export interface FuturesVenue {
  venue: string;
  contract: string | null;
  oiUsd: number | null;
  error: string | null;
}
export interface OptionsData {
  currency: string;
  indexPrice: number | null;
  callOi: number | null;
  putOi: number | null;
  oiUsd: number | null;
  putCallOiRatio: number | null;
  putCallVolumeRatio: number | null;
  expiries: ExpiryOi[];
  ratio: { optionsUsd: number | null; futuresUsd: number | null; ratio: number | null; venues: FuturesVenue[] };
}

export function parseOptions(body: any): OptionsData | null {
  const s = body?.summary;
  const r = body?.ratio;
  if (!s && !r) return null;
  return {
    currency: str(body?.currency) ?? '',
    indexPrice: num(s?.index_price),
    callOi: num(s?.call_oi),
    putOi: num(s?.put_oi),
    oiUsd: num(s?.oi_usd),
    putCallOiRatio: num(s?.put_call_oi_ratio),
    putCallVolumeRatio: num(s?.put_call_volume_ratio),
    expiries: list(s?.expiries)
      .filter(e => typeof e?.expiry === 'string')
      .map(e => ({
        expiry: e.expiry,
        daysToExpiry: num(e.days_to_expiry),
        callOi: num(e.call_oi) ?? 0,
        putOi: num(e.put_oi) ?? 0,
        oiUsd: num(e.oi_usd),
        putCallRatio: num(e.put_call_ratio),
        maxPain: num(e.max_pain),
        strikes: list(e.strikes)
          .filter(k => num(k?.strike) !== null)
          .map(k => ({ strike: k.strike, callOi: num(k.call_oi) ?? 0, putOi: num(k.put_oi) ?? 0 })),
      })),
    ratio: {
      optionsUsd: num(r?.options_oi_usd),
      futuresUsd: num(r?.futures_oi_usd),
      ratio: num(r?.ratio),
      venues: list(r?.venues).map(v => ({
        venue: String(v?.venue ?? ''),
        contract: str(v?.contract),
        oiUsd: num(v?.oi_usd),
        error: str(v?.error),
      })),
    },
  };
}

/** Strikes of one expiry, or summed across all expiries ("all"). */
export function strikesFor(data: OptionsData, expiry: string): StrikeOi[] {
  if (expiry !== 'all') return data.expiries.find(e => e.expiry === expiry)?.strikes ?? [];
  const sum = new Map<number, StrikeOi>();
  for (const e of data.expiries) {
    for (const k of e.strikes) {
      const slot = sum.get(k.strike) ?? { strike: k.strike, callOi: 0, putOi: 0 };
      slot.callOi += k.callOi;
      slot.putOi += k.putOi;
      sum.set(k.strike, slot);
    }
  }
  return [...sum.values()].sort((a, b) => a.strike - b.strike);
}

/**
 * The strikes drawn: those within `band` of the index (0.5 = 50%-150%), then the `max` with the most OI,
 * kept in strike order. Without an index, the `max` largest.
 */
export function visibleStrikes(strikes: StrikeOi[], index: number | null, band = 0.5, max = 40): StrikeOi[] {
  const near = index ? strikes.filter(k => k.strike >= index * (1 - band) && k.strike <= index * (1 + band)) : strikes;
  const top = [...near].sort((a, b) => b.callOi + b.putOi - (a.callOi + a.putOi)).slice(0, max);
  return top.sort((a, b) => a.strike - b.strike);
}

// --- fear & greed -------------------------------------------------------------------------------

export interface FearGreedPoint {
  t: number;
  value: number;
  classification: string | null;
}

export function parseFearGreed(body: any): FearGreedPoint[] {
  return list(body?.series)
    .filter(p => num(p?.t) !== null && num(p?.value) !== null)
    .map(p => ({ t: p.t, value: p.value, classification: str(p.classification) }));
}

const pad2 = (n: number) => String(n).padStart(2, '0');

/** A block's "updated" stamp with the year, local time: '2026-11-11 10:51:12' (null without a time). */
export function stampDateTime(ms: number | null | undefined): string | null {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return null;
  const d = new Date(ms);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
}

/** The UTC day an alternative.me reading belongs to (the index is published once a day at 00:00 UTC). */
export function fearGreedDay(t: number | null | undefined): string | null {
  if (typeof t !== 'number' || !Number.isFinite(t)) return null;
  return new Date(t).toISOString().slice(0, 10);
}

/** alternative.me bands: 0-24 extreme fear, 25-44 fear, 45-55 neutral, 56-75 greed, 76-100 extreme greed. */
export function fearGreedBand(value: number): 'extremeFear' | 'fear' | 'neutral' | 'greed' | 'extremeGreed' {
  if (value <= 24) return 'extremeFear';
  if (value <= 44) return 'fear';
  if (value <= 55) return 'neutral';
  if (value <= 75) return 'greed';
  return 'extremeGreed';
}

/** Compact amount without a currency sign: 1.23B / 4.56M / 7.8K / 12. */
export function compact(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const a = Math.abs(v);
  if (a >= 1e9) return `${(v / 1e9).toFixed(digits)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(digits)}M`;
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return v.toFixed(a >= 100 ? 0 : 2);
}
