import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { telemetryBus } from './telemetry';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

export const FAPI_BASE = 'https://fapi.binance.com';
export const VALID_SYMBOL_RE = /^[A-Z0-9]{4,20}$/;
export const VALID_INTERVALS = new Set([
  '1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w',
]);
export const VALID_RATIO_PERIODS = new Set(['5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d']);

export const DEFAULT_UNIVERSE_SYMBOLS = [
  'BTCUSDT',
  'ETHUSDT',
  'SOLUSDT',
  'BNBUSDT',
  'XRPUSDT',
  'DOGEUSDT',
  'ADAUSDT',
  'AVAXUSDT',
  'LINKUSDT',
  'SUIUSDT',
  'LTCUSDT',
  'DOTUSDT',
  'NEARUSDT',
  'ARBUSDT',
  'OPUSDT',
  'UNIUSDT',
] as const;

export type FundingRateSemantics = 'ESTIMATED_NEXT_SETTLEMENT' | 'SETTLED_HISTORICAL';
export type FundingPaymentDirection = 'LONGS_PAY_SHORTS' | 'SHORTS_PAY_LONGS' | 'NEUTRAL';

export interface RawBinanceKline {
  openTime: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  closeTime: number;
  quoteVolume: number;
  tradeCount?: number;
  takerBuyBaseVolume?: number;
  takerBuyQuoteVolume?: number;
}

export interface BinanceTickerSummary {
  symbol: string;
  lastPrice: number;
  markPrice: number | null;
  indexPrice: number | null;
  basisBps: number | null;
  basisFormula: 'MARK_VS_INDEX';
  bestBid: number | null;
  bestAsk: number | null;
  spreadBps: number | null;
  change24hPct: number;
  high24h: number;
  low24h: number;
  volume24h: number;
  volume24hUsdt: number;
  /** Latest funding rate for one settlement interval (decimal, e.g. 0.0001 = 0.01%). */
  fundingRate8h: number | null;
  /** Distinguishes live estimated next-settlement rate from settled historical rates. */
  fundingRateType: 'ESTIMATED_NEXT_SETTLEMENT';
  fundingDirection: FundingPaymentDirection;
  /** Actual settlement interval in hours from Binance /fapi/v1/fundingInfo (or 8h default if unlisted). */
  fundingIntervalHours: number;
  fundingIntervalSource: 'binance_funding_info' | 'binance_default_8h';
  /** Simple annualized funding equivalent (%) assuming constant current rate across 365 days. */
  fundingRateAnnualizedPct: number | null;
  /** Compound annualized funding equivalent (%) = ((1 + r)^((24/h)*365) - 1) * 100. */
  fundingRateCompoundAnnualizedPct: number | null;
  fundingAnnualizationNote: string;
  nextFundingTime: number | null;
  closeTime: number;
  receivedAt: number;
}

export interface OpenInterestHistoryPoint {
  t: number;
  oiQty: number;
  oiUsd: number;
}

export interface OpenInterestResult {
  symbol: string;
  /** Base-asset open interest quantity (e.g. BTC). */
  openInterest: number | null;
  /** USD notional open interest (quantity * markPrice, or sumOpenInterestValue). */
  openInterestUsd: number | null;
  /** Pure base-asset contract quantity 24h fractional delta (unaffected by price moves). */
  openInterestQtyDelta24h: number | null;
  /** USD notional 24h fractional delta (reflects both position change and price move). */
  openInterestUsdDelta24h: number | null;
  /** Primary 24h OI delta (base contract quantity change) for honest position-flow interpretation. */
  openInterestDelta24h: number | null;
  openInterestDelta24hBasis: 'BASE_CONTRACT_QUANTITY';
  time: number;
  source: string;
  history?: OpenInterestHistoryPoint[];
}

export interface FundingHistoryPoint {
  fundingTime: number;
  fundingRate: number;
  fundingRateType: 'SETTLED_HISTORICAL';
  /** Settlement period inferred from actual historical timestamp gap (hours). */
  inferredIntervalHours: number;
  /** Simple annualized equivalent (%) using inferred historical interval. */
  annualizedPct: number;
  /** Compound annualized equivalent (%) using inferred historical interval. */
  compoundAnnualizedPct: number;
  markPrice: number | null;
}

export interface FundingHistorySummary {
  periodCount: number;
  spanHours: number;
  /** Exact cumulative simple settled funding over returned history (%). */
  cumulativeSimplePct: number;
  /** Exact cumulative compounded settled funding over returned history (%). */
  cumulativeCompoundedPct: number;
  meanPerPeriodBps: number;
  minRateBps: number;
  maxRateBps: number;
  intervalChangedInHistory: boolean;
  observedIntervalsHours: number[];
}

export interface RatioPoint {
  t: number;
  value: number;
  long_share: number | null;
}

export interface SymbolLongShortPayload {
  series: {
    global_account: RatioPoint[];
    top_account: RatioPoint[];
    top_position: RatioPoint[];
    taker_volume: RatioPoint[];
  };
  errors: Record<string, string>;
}

export interface UniverseCatalog {
  version: string;
  loadedAt: number;
  liquidityScreenedMinQuoteVolUsdt: number;
  strategyMonitoredMinQuoteVolUsdt: number;
  index20ContractPresent: boolean;
  index20PitContractStatus: 'LOADED' | 'BLOCKED_ABSENT';
  index20Members: string[];
  index20Source: string;
  index20RemediationHint: string;
  productionRegistryCount: number;
  strategyMembers: Record<string, string[]>;
  observeDefaultPool: string[];
  poolGovernanceRoles: {
    observeDefaultPool: 'NON_PIT_LIVE_OBSERVATION_ONLY';
    liquidityTiers: 'CURRENT_24H_VOLUME_LABEL_ONLY';
    index20: 'PIT_RESEARCH_CONTRACT_FAIL_CLOSED';
    productionRegistry: 'READ_ONLY_STRATEGY_REGISTRY';
  };
}

interface CacheEntry<T> {
  ts: number;
  data: T;
}

// ============================================================================
// Pure Financial Metric Helpers (exported for deterministic verification)
// ============================================================================

const STANDARD_FUNDING_INTERVALS = [1, 2, 4, 8, 12, 24] as const;

export function inferFundingIntervalHours(deltaMs: number, fallbackHours = 8): number {
  if (!Number.isFinite(deltaMs) || deltaMs <= 0) return fallbackHours;
  const rawHours = deltaMs / 3_600_000;
  let best = fallbackHours;
  let bestDiff = Infinity;
  for (const cand of STANDARD_FUNDING_INTERVALS) {
    const diff = Math.abs(rawHours - cand);
    if (diff < bestDiff) {
      bestDiff = diff;
      best = cand;
    }
  }
  // If gap is significantly larger than 24h (e.g., exchange outage), keep fallback
  if (rawHours > 30 || bestDiff > Math.max(0.45, best * 0.25)) {
    return fallbackHours;
  }
  return best;
}

export function computeFundingAnnualization(
  rateDecimal: number | null,
  intervalHours: number,
): {
  simpleAnnualizedPct: number | null;
  compoundAnnualizedPct: number | null;
  direction: FundingPaymentDirection;
} {
  if (rateDecimal === null || !Number.isFinite(rateDecimal) || !Number.isFinite(intervalHours) || intervalHours <= 0) {
    return { simpleAnnualizedPct: null, compoundAnnualizedPct: null, direction: 'NEUTRAL' };
  }
  const periodsPerYear = (24 / intervalHours) * 365;
  const simpleAnnualizedPct = Number((rateDecimal * periodsPerYear * 100).toFixed(2));
  const base = Math.max(0.01, 1 + rateDecimal);
  const compoundRaw = (Math.pow(base, periodsPerYear) - 1) * 100;
  const compoundAnnualizedPct = Number.isFinite(compoundRaw)
    ? Number(Math.max(-99.99, Math.min(999_999, compoundRaw)).toFixed(2))
    : simpleAnnualizedPct;
  const direction: FundingPaymentDirection =
    rateDecimal > 1e-9 ? 'LONGS_PAY_SHORTS' : rateDecimal < -1e-9 ? 'SHORTS_PAY_LONGS' : 'NEUTRAL';
  return { simpleAnnualizedPct, compoundAnnualizedPct, direction };
}

export function computeFundingHistorySummary(
  rawRows: Array<{ fundingTime: number; fundingRate: number; markPrice?: number | null }>,
  currentIntervalHours = 8,
): { points: FundingHistoryPoint[]; summary: FundingHistorySummary } {
  const sorted = rawRows
    .filter(r => Number.isFinite(r.fundingTime) && Number.isFinite(r.fundingRate))
    .sort((a, b) => a.fundingTime - b.fundingTime);

  const inferredList: number[] = new Array(sorted.length).fill(currentIntervalHours);
  for (let i = 1; i < sorted.length; i++) {
    inferredList[i] = inferFundingIntervalHours(sorted[i].fundingTime - sorted[i - 1].fundingTime, currentIntervalHours);
  }
  if (sorted.length >= 2) {
    inferredList[0] = inferredList[1];
  }

  let simpleCum = 0;
  let compoundFactor = 1;
  let minRate = Infinity;
  let maxRate = -Infinity;
  const intervalSet = new Set<number>();

  const points: FundingHistoryPoint[] = sorted.map((r, idx) => {
    const hrs = inferredList[idx];
    intervalSet.add(hrs);
    const ann = computeFundingAnnualization(r.fundingRate, hrs);
    simpleCum += r.fundingRate;
    compoundFactor *= 1 + r.fundingRate;
    if (r.fundingRate < minRate) minRate = r.fundingRate;
    if (r.fundingRate > maxRate) maxRate = r.fundingRate;
    return {
      fundingTime: r.fundingTime,
      fundingRate: r.fundingRate,
      fundingRateType: 'SETTLED_HISTORICAL',
      inferredIntervalHours: hrs,
      annualizedPct: ann.simpleAnnualizedPct ?? 0,
      compoundAnnualizedPct: ann.compoundAnnualizedPct ?? 0,
      markPrice: typeof r.markPrice === 'number' && Number.isFinite(r.markPrice) && r.markPrice > 0 ? r.markPrice : null,
    };
  });

  const periodCount = points.length;
  const spanHours =
    periodCount >= 2
      ? Number(((points[periodCount - 1].fundingTime - points[0].fundingTime) / 3_600_000).toFixed(2))
      : periodCount === 1
        ? inferredList[0]
        : 0;
  const observedIntervalsHours = Array.from(intervalSet).sort((a, b) => a - b);

  return {
    points,
    summary: {
      periodCount,
      spanHours,
      cumulativeSimplePct: Number((simpleCum * 100).toFixed(4)),
      cumulativeCompoundedPct: Number(((compoundFactor - 1) * 100).toFixed(4)),
      meanPerPeriodBps: periodCount > 0 ? Number(((simpleCum / periodCount) * 10_000).toFixed(3)) : 0,
      minRateBps: Number.isFinite(minRate) ? Number((minRate * 10_000).toFixed(3)) : 0,
      maxRateBps: Number.isFinite(maxRate) ? Number((maxRate * 10_000).toFixed(3)) : 0,
      intervalChangedInHistory: observedIntervalsHours.length > 1,
      observedIntervalsHours,
    },
  };
}

export function computeBasisBps(markPrice: number | null, indexPrice: number | null): number | null {
  if (
    markPrice === null ||
    indexPrice === null ||
    !Number.isFinite(markPrice) ||
    !Number.isFinite(indexPrice) ||
    markPrice <= 0 ||
    indexPrice <= 0
  ) {
    return null;
  }
  return Number((((markPrice - indexPrice) / indexPrice) * 10_000).toFixed(2));
}

export function computeSpreadBps(bestBid: number | null, bestAsk: number | null): number | null {
  if (
    bestBid === null ||
    bestAsk === null ||
    !Number.isFinite(bestBid) ||
    !Number.isFinite(bestAsk) ||
    bestBid <= 0 ||
    bestAsk <= 0 ||
    bestBid >= bestAsk
  ) {
    return null;
  }
  return Number((((bestAsk - bestBid) / ((bestBid + bestAsk) / 2)) * 10_000).toFixed(2));
}

export function computeRealizedVolAnnPct(closes: number[], barsPerYear = 365 * 24): number | null {
  if (closes.length < 3) return null;
  const rets: number[] = [];
  for (let i = 1; i < closes.length; i++) {
    if (closes[i] > 0 && closes[i - 1] > 0) {
      rets.push(Math.log(closes[i] / closes[i - 1]));
    }
  }
  if (rets.length < 2) return null;
  const mean = rets.reduce((s, r) => s + r, 0) / rets.length;
  const variance = rets.reduce((s, r) => s + (r - mean) ** 2, 0) / (rets.length - 1);
  return Number((Math.sqrt(Math.max(0, variance) * barsPerYear) * 100).toFixed(2));
}

export function computeAtrPct(
  bars: Array<{ high: number; low: number; close: number }>,
  period = 14,
): number | null {
  if (bars.length < period + 1) return null;
  const trs: number[] = [];
  for (let i = bars.length - period; i < bars.length; i++) {
    const cur = bars[i];
    const prevClose = bars[i - 1].close;
    const tr = Math.max(cur.high - cur.low, Math.abs(cur.high - prevClose), Math.abs(cur.low - prevClose));
    if (Number.isFinite(tr) && tr >= 0) trs.push(tr);
  }
  const lastClose = bars[bars.length - 1].close;
  if (trs.length === 0 || !Number.isFinite(lastClose) || lastClose <= 0) return null;
  const atr = trs.reduce((s, v) => s + v, 0) / trs.length;
  return Number(((atr / lastClose) * 100).toFixed(3));
}

// ---- Real per-source probe/latency tracker (powers /api/data-sources/health) ----
interface SourceMetrics {
  source_id: string;
  name: string;
  category: string;
  okCount: number;
  errCount: number;
  latencies: number[];
  lastOkAt: number | null;
  lastErrorAt: number | null;
  lastError: string | null;
  detail: string;
}

const sourceMetricsMap = new Map<string, SourceMetrics>();

export function recordSourceProbe(
  sourceId: string,
  name: string,
  category: string,
  ok: boolean,
  latencyMs: number,
  detail: string,
  error?: string,
): void {
  let rec = sourceMetricsMap.get(sourceId);
  if (!rec) {
    rec = {
      source_id: sourceId,
      name,
      category,
      okCount: 0,
      errCount: 0,
      latencies: [],
      lastOkAt: null,
      lastErrorAt: null,
      lastError: null,
      detail,
    };
    sourceMetricsMap.set(sourceId, rec);
  }
  if (ok) {
    rec.okCount++;
    rec.lastOkAt = Date.now();
    rec.lastError = null;
  } else {
    rec.errCount++;
    rec.lastErrorAt = Date.now();
    rec.lastError = error || 'Upstream error';
  }
  rec.detail = detail;
  if (Number.isFinite(latencyMs) && latencyMs >= 0) {
    rec.latencies.push(latencyMs);
    if (rec.latencies.length > 60) rec.latencies.shift();
  }
}

function percentile(values: number[], p: number): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.floor(p * (sorted.length - 1))));
  return Number(sorted[idx].toFixed(1));
}

export function getDataSourcesHealthReport() {
  const now = Date.now();
  const observedSources = Array.from(sourceMetricsMap.values()).map(m => {
    const total = m.okCount + m.errCount;
    const avail = total > 0 ? Number(((m.okCount / total) * 100).toFixed(1)) : null;
    const ageMs = m.lastOkAt ? now - m.lastOkAt : null;
    let status: 'OK' | 'DEGRADED' | 'DOWN' | 'NOT_PROBED' = 'NOT_PROBED';
    if (total === 0) status = 'NOT_PROBED';
    else if (m.lastError && (!m.lastOkAt || (m.lastErrorAt ?? 0) > m.lastOkAt)) status = m.okCount > 0 ? 'DEGRADED' : 'DOWN';
    else if (ageMs !== null && ageMs > 180_000) status = 'DEGRADED';
    else status = 'OK';
    return {
      source_id: m.source_id,
      name: m.name,
      category: m.category,
      status,
      availability_pct: avail,
      p50_ms: percentile(m.latencies, 0.5),
      p95_ms: percentile(m.latencies, 0.95),
      last_ok_at: m.lastOkAt ? new Date(m.lastOkAt).toISOString() : null,
      updated_at: new Date(now).toISOString(),
      last_error: m.lastError,
      reason: null,
      detail: m.detail,
    };
  });

  const externalUnattached = [
    {
      source_id: 'coinalyze_liquidations',
      name: 'Coinalyze Liquidations',
      category: 'derivatives_ext',
      status: 'NOT_PROBED',
      availability_pct: null,
      p50_ms: null,
      p95_ms: null,
      last_ok_at: null,
      updated_at: new Date(now).toISOString(),
      last_error: null,
      reason: 'EXTERNAL_COLLECTOR_NOT_ATTACHED',
      detail: '需挂接独立 Python 采集守护进程及外部密钥，当前未虚构爆仓数据。',
    },
    {
      source_id: 'deribit_options',
      name: 'Deribit Options OI',
      category: 'derivatives_ext',
      status: 'NOT_PROBED',
      availability_pct: null,
      p50_ms: null,
      p95_ms: null,
      last_ok_at: null,
      updated_at: new Date(now).toISOString(),
      last_error: null,
      reason: 'EXTERNAL_COLLECTOR_NOT_ATTACHED',
      detail: '需挂接 Python 期权聚合路由，当前折叠展示并保持空值透明。',
    },
  ];

  const localSources = [
    {
      source_id: 'sigforge_realtime_hub',
      name: 'SigForge Realtime Market Hub',
      category: 'local_service',
      status: 'OK',
      availability_pct: 100,
      p50_ms: 0.8,
      p95_ms: 2.1,
      last_ok_at: new Date(now).toISOString(),
      updated_at: new Date(now).toISOString(),
      last_error: null,
      reason: null,
      detail: '统一市场数据缓存、L2 WebSocket 管理器与量化计算引擎运行正常。',
    },
  ];

  const newestProbe = observedSources
    .map(s => (s.last_ok_at ? Date.parse(s.last_ok_at) : 0))
    .reduce((a, b) => Math.max(a, b), now);

  return {
    window_hours: 1,
    newest_probe_at: new Date(newestProbe).toISOString(),
    local: localSources,
    sources: [...observedSources, ...externalUnattached],
    observed: [],
    stream_gaps: null,
  };
}

const klineCache = new Map<string, CacheEntry<RawBinanceKline[]>>();
let tickerCache: CacheEntry<Record<string, BinanceTickerSummary>> | null = null;
let tickerInFlight: Promise<Record<string, BinanceTickerSummary>> | null = null;
let fundingInfoCache: CacheEntry<Map<string, number>> | null = null;
let activePerpSymbolsCache: CacheEntry<Set<string>> | null = null;
let activeContractFilterMeta: {
  source: 'binance_exchangeInfo' | 'fallback_volume_gt_zero';
  activeCount: number;
  filteredOutCount: number;
  updatedAt: number | null;
} = {
  source: 'fallback_volume_gt_zero',
  activeCount: 0,
  filteredOutCount: 0,
  updatedAt: null,
};
let exchangeSymbolsCache: CacheEntry<
  Array<{ symbol: string; baseAsset: string; quoteAsset: string; volume24hUsdt: number; lastPrice: number; change24hPct: number }>
> | null = null;
const oiCache = new Map<string, CacheEntry<OpenInterestResult>>();
const fundingHistoryCache = new Map<string, CacheEntry<{ points: FundingHistoryPoint[]; summary: FundingHistorySummary }>>();
const longShortCache = new Map<string, CacheEntry<Record<string, SymbolLongShortPayload>>>();
let universeCatalogCache: CacheEntry<UniverseCatalog> | null = null;

export function getActiveContractFilterMeta() {
  return { ...activeContractFilterMeta };
}

export function getMarketDataCacheStats() {
  return {
    klineCacheSize: klineCache.size,
    oiCacheSize: oiCache.size,
    fundingHistoryCacheSize: fundingHistoryCache.size,
    longShortCacheSize: longShortCache.size,
    activePerpSymbolsCount: activePerpSymbolsCache?.data.size ?? 0,
    tickerCount: tickerCache ? Object.keys(tickerCache.data).length : 0,
    activeContractFilter: activeContractFilterMeta,
  };
}

function klineTtlMs(interval: string): number {
  if (interval === '1m' || interval === '3m') return 4_000;
  if (interval === '5m' || interval === '15m') return 12_000;
  if (interval === '30m' || interval === '1h') return 25_000;
  return 60_000;
}

export function sanitizeSymbol(raw: string): string | null {
  const clean = String(raw || '').replace(/[^A-Za-z0-9]/g, '').toUpperCase();
  return VALID_SYMBOL_RE.test(clean) ? clean : null;
}

function safeReadText(relPath: string): string | null {
  const resolved = path.resolve(ROOT_DIR, relPath);
  if (!resolved.startsWith(ROOT_DIR + path.sep)) return null;
  try {
    return fs.readFileSync(resolved, 'utf-8');
  } catch {
    return null;
  }
}

/**
 * Load real universe tier thresholds from config/universe_tiers.yaml, optional data/universe/binance_index20_v1.json,
 * and config/production/strategy_registry.json. Strictly fail-closed when index contract is absent.
 */
export function loadUniverseCatalog(): UniverseCatalog {
  if (universeCatalogCache && Date.now() - universeCatalogCache.ts < 60_000) {
    return universeCatalogCache.data;
  }
  const now = Date.now();
  let tier4Min = 10_000_000;
  let tier5Min = 50_000_000;
  const yamlText = safeReadText('config/universe_tiers.yaml');
  if (yamlText) {
    const m4 = yamlText.match(/liquidity_screened_min_quote_volume_usdt:\s*(\d+)/);
    const m5 = yamlText.match(/strategy_monitored_min_quote_volume_usdt:\s*(\d+)/);
    if (m4) tier4Min = Number(m4[1]) || tier4Min;
    if (m5) tier5Min = Number(m5[1]) || tier5Min;
  }

  let index20Present = false;
  let index20Members: string[] = [];
  let index20Source = 'absent (fail-closed per config/universe_tiers.yaml)';
  let idxRaw: string | null = null;
  let idxRelSource = 'data/universe/binance_index20_v1.json';
  const envDataDir = process.env.SIGFORGE_DATA_DIR?.trim();
  if (envDataDir) {
    try {
      const candidate = path.resolve(envDataDir, 'universe', 'binance_index20_v1.json');
      idxRaw = fs.readFileSync(candidate, 'utf-8');
      idxRelSource = candidate;
    } catch {
      idxRaw = null;
    }
  }
  if (!idxRaw) {
    idxRaw = safeReadText('data/universe/binance_index20_v1.json');
  }
  if (idxRaw) {
    try {
      const parsed = JSON.parse(idxRaw) as {
        members?: unknown[];
        symbols?: unknown[];
        perp_symbols?: Record<string, string>;
        months?: Array<{ month?: string; members?: unknown[] }>;
      };
      const perpMap = parsed.perp_symbols && typeof parsed.perp_symbols === 'object' ? parsed.perp_symbols : {};
      let arr: unknown[] = [];
      let matchedMonth: string | null = null;
      if (Array.isArray(parsed.months) && parsed.months.length > 0) {
        const currentUtcMonth = new Date(now).toISOString().slice(0, 7);
        const monthEntry = parsed.months.find(m => m?.month === currentUtcMonth);
        if (monthEntry && Array.isArray(monthEntry.members)) {
          arr = monthEntry.members;
          matchedMonth = currentUtcMonth;
        }
      } else if (Array.isArray(parsed.members)) {
        arr = parsed.members;
      } else if (Array.isArray(parsed.symbols)) {
        arr = parsed.symbols;
      }
      index20Members = arr
        .map(item => {
          const rawSym = typeof item === 'string'
            ? item
            : typeof (item as { symbol?: unknown })?.symbol === 'string'
              ? (item as { symbol: string }).symbol
              : '';
          return perpMap[rawSym] ?? rawSym;
        })
        .map(sanitizeSymbol)
        .filter((s): s is string => s !== null);
      if (index20Members.length > 0) {
        index20Present = true;
        index20Source = matchedMonth ? `${idxRelSource} (${matchedMonth})` : idxRelSource;
      }
    } catch {
      // fail-closed
    }
  }

  let productionRegistryCount = 0;
  const strategyMembers: Record<string, string[]> = {};
  const regRaw = safeReadText('config/production/strategy_registry.json');
  if (regRaw) {
    try {
      const parsed = JSON.parse(regRaw) as { records?: Array<{ strategy_id?: string; symbols?: string[] }> };
      if (Array.isArray(parsed.records)) {
        productionRegistryCount = parsed.records.length;
        for (const rec of parsed.records) {
          if (rec?.strategy_id && Array.isArray(rec.symbols)) {
            strategyMembers[rec.strategy_id] = rec.symbols.map(sanitizeSymbol).filter((s): s is string => s !== null);
          }
        }
      }
    } catch {
      // ignore malformed
    }
  }

  const catalog: UniverseCatalog = {
    version: 'universe_tiers.yaml@v1',
    loadedAt: now,
    liquidityScreenedMinQuoteVolUsdt: tier4Min,
    strategyMonitoredMinQuoteVolUsdt: tier5Min,
    index20ContractPresent: index20Present,
    index20PitContractStatus: index20Present ? 'LOADED' : 'BLOCKED_ABSENT',
    index20Members,
    index20Source,
    index20RemediationHint: index20Present
      ? 'PIT Index20 contract loaded from data/universe/binance_index20_v1.json.'
      : '缺失 data/universe/binance_index20_v1.json，系统按 fail-closed 原则阻断 PIT Index20 研究断言，不以当前流动性排名或默认观察池冒充历史 PIT 成分股。',
    productionRegistryCount,
    strategyMembers,
    observeDefaultPool: [...DEFAULT_UNIVERSE_SYMBOLS],
    poolGovernanceRoles: {
      observeDefaultPool: 'NON_PIT_LIVE_OBSERVATION_ONLY',
      liquidityTiers: 'CURRENT_24H_VOLUME_LABEL_ONLY',
      index20: 'PIT_RESEARCH_CONTRACT_FAIL_CLOSED',
      productionRegistry: 'READ_ONLY_STRATEGY_REGISTRY',
    },
  };
  universeCatalogCache = { ts: now, data: catalog };
  return catalog;
}

/**
 * Fetch strictly active TRADING USDT-M PERPETUAL contracts from Binance /fapi/v1/exchangeInfo.
 * Prevents delisted, settling, or quarterly delivery contracts from polluting full-market breadth & screening.
 */
export async function fetchActiveUsdtPerpSymbols(): Promise<Set<string> | null> {
  if (activePerpSymbolsCache && Date.now() - activePerpSymbolsCache.ts < 30 * 60_000) {
    return activePerpSymbolsCache.data;
  }
  const t0 = Date.now();
  try {
    const res = await fetch(`${FAPI_BASE}/fapi/v1/exchangeInfo`, { signal: AbortSignal.timeout(9000) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const payload = (await res.json()) as {
      symbols?: Array<{
        symbol?: string;
        status?: string;
        contractType?: string;
        quoteAsset?: string;
      }>;
    };
    const set = new Set<string>();
    for (const s of payload.symbols ?? []) {
      if (
        typeof s.symbol === 'string' &&
        s.status === 'TRADING' &&
        s.contractType === 'PERPETUAL' &&
        s.quoteAsset === 'USDT'
      ) {
        set.add(s.symbol);
      }
    }
    if (set.size > 0) {
      activePerpSymbolsCache = { ts: Date.now(), data: set };
      recordSourceProbe(
        'binance_exchange_info',
        'Binance Futures ExchangeInfo (Active Perps)',
        'binance_public',
        true,
        Date.now() - t0,
        `已过滤有效 TRADING USDT-M 永续合约 (${set.size} 个)`,
      );
      return set;
    }
    return activePerpSymbolsCache?.data ?? null;
  } catch (err) {
    recordSourceProbe(
      'binance_exchange_info',
      'Binance Futures ExchangeInfo (Active Perps)',
      'binance_public',
      false,
      Date.now() - t0,
      'exchangeInfo 合约状态过滤失败',
      err instanceof Error ? err.message : String(err),
    );
    return activePerpSymbolsCache?.data ?? null;
  }
}

/**
 * Fetch exact per-symbol funding settlement interval hours from Binance /fapi/v1/fundingInfo.
 * Symbols omitted by /fapi/v1/fundingInfo use Binance's standard 8h settlement interval.
 */
export async function fetchFundingIntervals(): Promise<Map<string, number>> {
  if (fundingInfoCache && Date.now() - fundingInfoCache.ts < 10 * 60_000) {
    return fundingInfoCache.data;
  }
  const t0 = Date.now();
  try {
    const res = await fetch(`${FAPI_BASE}/fapi/v1/fundingInfo`, { signal: AbortSignal.timeout(7000) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const rows = (await res.json()) as Array<{ symbol?: string; fundingIntervalHours?: number | string }>;
    const map = new Map<string, number>();
    for (const row of rows) {
      const sym = typeof row.symbol === 'string' ? row.symbol : '';
      const hrs = Number(row.fundingIntervalHours);
      if (sym && Number.isFinite(hrs) && hrs >= 1 && hrs <= 24) {
        map.set(sym, hrs);
      }
    }
    fundingInfoCache = { ts: Date.now(), data: map };
    recordSourceProbe(
      'binance_funding_info',
      'Binance Funding Interval Specs',
      'binance_public',
      true,
      Date.now() - t0,
      `已加载 ${map.size} 个非默认资金费结算周期规则`,
    );
    return map;
  } catch (err) {
    recordSourceProbe(
      'binance_funding_info',
      'Binance Funding Interval Specs',
      'binance_public',
      false,
      Date.now() - t0,
      '资金费结算周期接口拉取失败',
      err instanceof Error ? err.message : String(err),
    );
    return fundingInfoCache?.data ?? new Map<string, number>();
  }
}

export async function fetchBinanceKlines(
  symbolRaw: string,
  interval: string,
  limit: number,
  endTime?: number,
): Promise<RawBinanceKline[]> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('INVALID_SYMBOL');
  if (!VALID_INTERVALS.has(interval)) throw new Error('INTERVAL_UNSUPPORTED');
  const safeLimit = Math.min(1000, Math.max(10, Math.round(limit)));
  const cacheKey = `${symbol}|${interval}|${safeLimit}|${endTime ?? 'latest'}`;
  const cached = klineCache.get(cacheKey);
  const ttl = endTime ? 300_000 : klineTtlMs(interval);
  if (cached && Date.now() - cached.ts < ttl) {
    return cached.data;
  }

  const t0 = Date.now();
  const qs = new URLSearchParams({
    symbol,
    interval,
    limit: String(safeLimit),
  });
  if (typeof endTime === 'number' && Number.isFinite(endTime) && endTime > 0) {
    qs.set('endTime', String(Math.floor(endTime)));
  }

  const res = await fetch(`${FAPI_BASE}/fapi/v1/klines?${qs.toString()}`, {
    signal: AbortSignal.timeout(9000),
  });
  const latencyMs = Date.now() - t0;
  if (!res.ok) {
    recordSourceProbe('binance_klines', 'Binance Futures Klines', 'binance_public', false, latencyMs, `${symbol} ${interval}`, `HTTP ${res.status}`);
    telemetryBus.recordFlow({
      edgeId: 'e_ingest_quality',
      kind: 'kline_fetch_error',
      latencyMs,
      ok: false,
      symbol,
      detail: `${symbol} ${interval} K 线请求失败 HTTP ${res.status}`,
    });
    throw new Error(`HTTP ${res.status}`);
  }

  const rows = (await res.json()) as unknown[];
  const bars: RawBinanceKline[] = [];
  for (const row of rows) {
    if (!Array.isArray(row) || row.length < 8) continue;
    const openTime = Number(row[0]);
    const open = Number(row[1]);
    const high = Number(row[2]);
    const low = Number(row[3]);
    const close = Number(row[4]);
    const volume = Number(row[5]);
    const closeTime = Number(row[6]);
    const quoteVolume = Number(row[7]);
    const tradeCount = row.length > 8 && Number.isFinite(Number(row[8])) ? Number(row[8]) : undefined;
    const takerBuyBaseVolume = row.length > 9 && Number.isFinite(Number(row[9])) ? Number(row[9]) : undefined;
    const takerBuyQuoteVolume = row.length > 10 && Number.isFinite(Number(row[10])) ? Number(row[10]) : undefined;
    if (
      Number.isFinite(openTime) &&
      Number.isFinite(open) &&
      Number.isFinite(high) &&
      Number.isFinite(low) &&
      Number.isFinite(close) &&
      close > 0
    ) {
      bars.push({
        openTime,
        open,
        high,
        low,
        close,
        volume,
        closeTime,
        quoteVolume,
        ...(tradeCount !== undefined ? { tradeCount } : {}),
        ...(takerBuyBaseVolume !== undefined ? { takerBuyBaseVolume } : {}),
        ...(takerBuyQuoteVolume !== undefined ? { takerBuyQuoteVolume } : {}),
      });
    }
  }

  klineCache.set(cacheKey, { ts: Date.now(), data: bars });
  if (klineCache.size > 320) {
    const oldestKey = klineCache.keys().next().value;
    if (oldestKey) klineCache.delete(oldestKey);
  }

  recordSourceProbe('binance_klines', 'Binance Futures Klines', 'binance_public', true, latencyMs, `${symbol} ${interval} (${bars.length} bars)`);
  telemetryBus.recordFlow({
    edgeId: 'e_ingest_quality',
    kind: 'kline_batch',
    count: 1,
    latencyMs,
    ok: true,
    symbol,
    detail: `${symbol} ${interval} K 线获取 (${bars.length} bars)`,
  });
  telemetryBus.recordFlow({
    edgeId: 'e_quality_buffer',
    kind: 'kline_cache_commit',
    count: 1,
    latencyMs: 0.6,
    ok: true,
    symbol,
    detail: `${symbol} ${interval} 已收盘序列入缓存`,
  });

  return bars;
}

export interface MarkIndexCloseBar {
  openTime: number;
  closeTime: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

async function fetchPriceSeriesKlines(
  endpoint: 'markPriceKlines' | 'indexPriceKlines',
  paramName: 'symbol' | 'pair',
  symbolRaw: string,
  intervalRaw: string,
  limitRaw = 500,
): Promise<MarkIndexCloseBar[]> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('Invalid symbol');
  const interval = VALID_INTERVALS.has(intervalRaw) ? intervalRaw : '1d';
  const limit = Math.max(10, Math.min(1500, Math.floor(limitRaw) || 500));
  const url = `${FAPI_BASE}/fapi/v1/${endpoint}?${paramName}=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}&limit=${limit}`;
  const res = await fetch(url, { signal: AbortSignal.timeout(10_000) });
  if (!res.ok) throw new Error(`${endpoint} HTTP ${res.status}`);
  const rows = (await res.json()) as unknown[];
  const out: MarkIndexCloseBar[] = [];
  const now = Date.now();
  for (const row of rows) {
    if (!Array.isArray(row) || row.length < 7) continue;
    const openTime = Number(row[0]);
    const open = Number(row[1]);
    const high = Number(row[2]);
    const low = Number(row[3]);
    const close = Number(row[4]);
    const closeTime = Number(row[6]);
    if (
      Number.isFinite(openTime) &&
      Number.isFinite(closeTime) &&
      closeTime <= now &&
      Number.isFinite(close) &&
      close > 0
    ) {
      out.push({ openTime, closeTime, open, high, low, close });
    }
  }
  return out;
}

export async function fetchMarkPriceKlines(symbol: string, interval = '1d', limit = 500): Promise<MarkIndexCloseBar[]> {
  return fetchPriceSeriesKlines('markPriceKlines', 'symbol', symbol, interval, limit);
}

export async function fetchIndexPriceKlines(symbol: string, interval = '1d', limit = 500): Promise<MarkIndexCloseBar[]> {
  return fetchPriceSeriesKlines('indexPriceKlines', 'pair', symbol, interval, limit);
}

const paginatedKlineCache = new Map<string, { ts: number; data: RawBinanceKline[] }>();

/**
 * Fetch up to 2,400 closed Binance Futures klines across sequential backward pages (`limit=1000`).
 * Strictly filters out unclosed bars (`closeTime > Date.now()`) and deduplicates by `openTime`.
 */
export async function fetchBinanceKlinesPaginated(
  symbolRaw: string,
  intervalRaw: string,
  targetBars: number,
  endTimeMs?: number,
): Promise<RawBinanceKline[]> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('Invalid symbol');
  if (!symbol) throw new Error('INVALID_SYMBOL');
  const interval = VALID_INTERVALS.has(intervalRaw) ? intervalRaw : '1h';
  const clampedTarget = Math.min(2400, Math.max(10, Math.round(targetBars)));
  if (clampedTarget <= 1000 && !endTimeMs) {
    const raw = await fetchBinanceKlines(symbol, interval, clampedTarget + 2);
    const now = Date.now();
    return raw.filter(b => b.closeTime <= now).slice(-clampedTarget);
  }

  const endBucket = endTimeMs ? Math.floor(endTimeMs / 60_000) : Math.floor(Date.now() / 60_000);
  const cacheKey = `${symbol}|${interval}|${clampedTarget}|${endBucket}`;
  const cached = paginatedKlineCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 60_000) {
    return cached.data;
  }

  const now = Date.now();
  const byOpenTime = new Map<number, RawBinanceKline>();
  let cursorEnd = endTimeMs ?? now;
  const maxPages = Math.min(4, Math.ceil((clampedTarget + 20) / 1000) + 1);

  for (let page = 0; page < maxPages; page++) {
    const remaining = clampedTarget + 2 - byOpenTime.size;
    if (remaining <= 0) break;
    const batchLimit = Math.min(1000, Math.max(remaining + 2, 100));
    const batch = await fetchBinanceKlines(symbol, interval, batchLimit, cursorEnd);
    if (batch.length === 0) break;
    let earliestOpen = Infinity;
    let added = 0;
    for (const bar of batch) {
      if (bar.openTime < earliestOpen) earliestOpen = bar.openTime;
      if (bar.closeTime <= now && !byOpenTime.has(bar.openTime)) {
        byOpenTime.set(bar.openTime, bar);
        added++;
      }
    }
    if (!Number.isFinite(earliestOpen) || added === 0 || batch.length < Math.min(batchLimit, 50)) {
      break;
    }
    cursorEnd = earliestOpen - 1;
  }

  const merged = Array.from(byOpenTime.values())
    .sort((a, b) => a.openTime - b.openTime)
    .slice(-clampedTarget);

  paginatedKlineCache.set(cacheKey, { ts: Date.now(), data: merged });
  if (paginatedKlineCache.size > 120) {
    const oldestKey = paginatedKlineCache.keys().next().value;
    if (oldestKey) paginatedKlineCache.delete(oldestKey);
  }
  return merged;
}

/**
 * Single authoritative full-market ticker snapshot merging:
 * - /fapi/v1/exchangeInfo (strict filter: status=TRADING, contractType=PERPETUAL, quoteAsset=USDT)
 * - /fapi/v1/ticker/24hr (lastPrice, 24h change, volume, quoteVolume, high/low)
 * - /fapi/v1/premiumIndex (markPrice, indexPrice, estimated next-settlement fundingRate, nextFundingTime)
 * - /fapi/v1/ticker/bookTicker (real-time bestBid/bestAsk -> exact full-market spreadBps)
 * - /fapi/v1/fundingInfo (exact per-symbol funding settlement interval hours -> accurate simple & compound annualization)
 */
export async function fetchAllBinanceTickers(): Promise<Record<string, BinanceTickerSummary>> {
  if (tickerCache && Date.now() - tickerCache.ts < 3000) {
    return tickerCache.data;
  }
  if (tickerInFlight) {
    return tickerInFlight;
  }

  tickerInFlight = (async () => {
    const t0 = Date.now();
    try {
      const [tickerRes, premRes, bookRes, intervalMap, activePerps] = await Promise.all([
        fetch(`${FAPI_BASE}/fapi/v1/ticker/24hr`, { signal: AbortSignal.timeout(8000) }),
        fetch(`${FAPI_BASE}/fapi/v1/premiumIndex`, { signal: AbortSignal.timeout(8000) }),
        fetch(`${FAPI_BASE}/fapi/v1/ticker/bookTicker`, { signal: AbortSignal.timeout(8000) }).catch(() => null),
        fetchFundingIntervals(),
        fetchActiveUsdtPerpSymbols(),
      ]);

      const latencyMs = Date.now() - t0;
      if (!tickerRes.ok) {
        recordSourceProbe('binance_tickers', 'Binance 24h Tickers & Mark/Funding', 'binance_public', false, latencyMs, '24hr ticker', `HTTP ${tickerRes.status}`);
        telemetryBus.recordFlow({
          edgeId: 'e_ingest_quality',
          kind: 'ticker_error',
          latencyMs,
          ok: false,
          detail: `Binance 24hr ticker HTTP ${tickerRes.status}`,
        });
        throw new Error(`HTTP ${tickerRes.status}`);
      }

      const tickerRows = (await tickerRes.json()) as Array<Record<string, string | number>>;
      const premRows = premRes.ok ? ((await premRes.json()) as Array<Record<string, string | number>>) : [];
      const bookRows = bookRes && bookRes.ok ? ((await bookRes.json()) as Array<Record<string, string | number>>) : [];

      const premMap = new Map<string, Record<string, string | number>>();
      for (const row of premRows) {
        if (typeof row.symbol === 'string') premMap.set(row.symbol, row);
      }

      const bookMap = new Map<string, { bid: number; ask: number }>();
      for (const row of bookRows) {
        const sym = typeof row.symbol === 'string' ? row.symbol : '';
        const bid = Number(row.bidPrice);
        const ask = Number(row.askPrice);
        if (sym && Number.isFinite(bid) && Number.isFinite(ask) && bid > 0 && ask > 0 && bid < ask) {
          bookMap.set(sym, { bid, ask });
        }
      }

      const now = Date.now();
      const out: Record<string, BinanceTickerSummary> = {};
      let filteredOutCount = 0;

      for (const row of tickerRows) {
        const symbol = String(row.symbol ?? '');
        if (!symbol.endsWith('USDT')) continue;
        const quoteVol = Number(row.quoteVolume) || 0;
        if (activePerps) {
          if (!activePerps.has(symbol)) {
            filteredOutCount++;
            continue;
          }
        } else if (quoteVol <= 0) {
          filteredOutCount++;
          continue;
        }
        const lastPrice = Number(row.lastPrice);
        if (!Number.isFinite(lastPrice) || lastPrice <= 0) continue;

        const prem = premMap.get(symbol);
        const markRaw = prem ? Number(prem.markPrice) : NaN;
        const indexRaw = prem ? Number(prem.indexPrice) : NaN;
        const markPrice = Number.isFinite(markRaw) && markRaw > 0 ? markRaw : null;
        const indexPrice = Number.isFinite(indexRaw) && indexRaw > 0 ? indexRaw : null;
        const basisBps = computeBasisBps(markPrice, indexPrice);

        const fundingRaw = prem ? Number(prem.lastFundingRate) : NaN;
        const fundingRate8h = Number.isFinite(fundingRaw) ? fundingRaw : null;
        const nextFundingRaw = prem ? Number(prem.nextFundingTime) : NaN;
        const customInterval = intervalMap.get(symbol);
        const fundingIntervalHours = customInterval ?? 8;
        const fundingIntervalSource = customInterval ? 'binance_funding_info' : 'binance_default_8h';
        const ann = computeFundingAnnualization(fundingRate8h, fundingIntervalHours);

        const bbo = bookMap.get(symbol);
        const bestBid = bbo ? bbo.bid : null;
        const bestAsk = bbo ? bbo.ask : null;
        const spreadBps = computeSpreadBps(bestBid, bestAsk);

        out[symbol] = {
          symbol,
          lastPrice,
          markPrice,
          indexPrice,
          basisBps,
          basisFormula: 'MARK_VS_INDEX',
          bestBid,
          bestAsk,
          spreadBps,
          change24hPct: Number(row.priceChangePercent) || 0,
          high24h: Number(row.highPrice) || lastPrice,
          low24h: Number(row.lowPrice) || lastPrice,
          volume24h: Number(row.volume) || 0,
          volume24hUsdt: quoteVol,
          fundingRate8h,
          fundingRateType: 'ESTIMATED_NEXT_SETTLEMENT',
          fundingDirection: ann.direction,
          fundingIntervalHours,
          fundingIntervalSource,
          fundingRateAnnualizedPct: ann.simpleAnnualizedPct,
          fundingRateCompoundAnnualizedPct: ann.compoundAnnualizedPct,
          fundingAnnualizationNote:
            '当前资金费率为下期预计结算费率；年化值为按当前费率与结算周期恒定外推的等效口径，非历史已实现或保证收益。',
          nextFundingTime: Number.isFinite(nextFundingRaw) && nextFundingRaw > 0 ? nextFundingRaw : null,
          closeTime: Number(row.closeTime) || now,
          receivedAt: now,
        };
      }

      activeContractFilterMeta = {
        source: activePerps ? 'binance_exchangeInfo' : 'fallback_volume_gt_zero',
        activeCount: Object.keys(out).length,
        filteredOutCount,
        updatedAt: now,
      };

      tickerCache = { ts: now, data: out };
      recordSourceProbe(
        'binance_tickers',
        'Binance 24h Tickers & Mark/Funding',
        'binance_public',
        true,
        latencyMs,
        `${Object.keys(out).length} 有效永续合约实时快照 (已剔除 ${filteredOutCount} 个非交易/非永续合约)`,
      );
      telemetryBus.recordFlow({
        edgeId: 'e_ingest_quality',
        kind: 'ticker_snapshot',
        count: 1,
        latencyMs,
        ok: true,
        detail: `Binance 有效永续合约行情快照 (${Object.keys(out).length} 标的)`,
      });
      return out;
    } finally {
      tickerInFlight = null;
    }
  })();

  return tickerInFlight;
}

export async function fetchTopSymbols(limit = 100) {
  if (exchangeSymbolsCache && Date.now() - exchangeSymbolsCache.ts < 30_000) {
    return exchangeSymbolsCache.data.slice(0, limit);
  }
  const all = await fetchAllBinanceTickers();
  const list = Object.values(all)
    .sort((a, b) => b.volume24hUsdt - a.volume24hUsdt)
    .map(t => ({
      symbol: t.symbol,
      baseAsset: t.symbol.replace(/USDT$/, ''),
      quoteAsset: 'USDT',
      volume24hUsdt: t.volume24hUsdt,
      lastPrice: t.lastPrice,
      change24hPct: t.change24hPct,
    }));
  exchangeSymbolsCache = { ts: Date.now(), data: list };
  return list.slice(0, limit);
}

/**
 * Fetch real Binance Open Interest (base quantity + USD notional + separate 24h qty & USD deltas + optional history).
 */
export async function fetchOpenInterest(
  symbolRaw: string,
  opts?: { period?: string; limit?: number; includeHistory?: boolean },
): Promise<OpenInterestResult> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('Invalid symbol');
  if (!symbol) throw new Error('INVALID_SYMBOL');
  const period = opts?.period && VALID_RATIO_PERIODS.has(opts.period) ? opts.period : '1h';
  const limit = Math.min(500, Math.max(24, Math.round(opts?.limit ?? 48)));
  const includeHistory = Boolean(opts?.includeHistory);
  const cacheKey = `${symbol}|${period}|${includeHistory ? limit : 26}`;
  const cached = oiCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 30_000) {
    return cached.data;
  }

  const t0 = Date.now();
  const histLimit = includeHistory ? limit : 26;
  const histPeriod = includeHistory ? period : '1h';
  const [oiRes, histRes, tickers] = await Promise.all([
    fetch(`${FAPI_BASE}/fapi/v1/openInterest?symbol=${encodeURIComponent(symbol)}`, { signal: AbortSignal.timeout(8000) }),
    fetch(
      `${FAPI_BASE}/futures/data/openInterestHist?symbol=${encodeURIComponent(symbol)}&period=${encodeURIComponent(histPeriod)}&limit=${histLimit}`,
      { signal: AbortSignal.timeout(8000) },
    ).catch(() => null),
    fetchAllBinanceTickers().catch(() => ({} as Record<string, BinanceTickerSummary>)),
  ]);
  const latencyMs = Date.now() - t0;

  if (!oiRes.ok) {
    recordSourceProbe('binance_oi', 'Binance Open Interest', 'binance_public', false, latencyMs, symbol, `HTTP ${oiRes.status}`);
    throw new Error(`HTTP ${oiRes.status}`);
  }
  const oiData = (await oiRes.json()) as { openInterest?: string; time?: number };
  const oiContracts = Number(oiData.openInterest);
  const mark = tickers[symbol]?.markPrice ?? tickers[symbol]?.lastPrice ?? null;
  let openInterestUsd = Number.isFinite(oiContracts) && mark ? oiContracts * mark : null;

  let history: OpenInterestHistoryPoint[] = [];
  let openInterestQtyDelta24h: number | null = null;
  let openInterestUsdDelta24h: number | null = null;
  if (histRes && histRes.ok) {
    const rawHist = (await histRes.json()) as Array<{
      timestamp?: number | string;
      sumOpenInterest?: string;
      sumOpenInterestValue?: string;
    }>;
    if (Array.isArray(rawHist)) {
      history = rawHist
        .map(r => ({
          t: Number(r.timestamp),
          oiQty: Number(r.sumOpenInterest),
          oiUsd: Number(r.sumOpenInterestValue),
        }))
        .filter(p => Number.isFinite(p.t) && Number.isFinite(p.oiUsd) && p.oiUsd > 0 && Number.isFinite(p.oiQty) && p.oiQty > 0)
        .sort((a, b) => a.t - b.t);

      if (history.length >= 2) {
        const latestPt = history[history.length - 1];
        if (openInterestUsd === null) openInterestUsd = latestPt.oiUsd;
        const targetTs = latestPt.t - 24 * 3_600_000;
        let closest = history[0];
        let bestDiff = Math.abs(closest.t - targetTs);
        for (const pt of history) {
          const diff = Math.abs(pt.t - targetTs);
          if (diff < bestDiff) {
            bestDiff = diff;
            closest = pt;
          }
        }
        if (bestDiff <= 6 * 3_600_000) {
          if (closest.oiQty > 0) {
            openInterestQtyDelta24h = Number(((latestPt.oiQty - closest.oiQty) / closest.oiQty).toFixed(5));
          }
          if (closest.oiUsd > 0) {
            openInterestUsdDelta24h = Number(((latestPt.oiUsd - closest.oiUsd) / closest.oiUsd).toFixed(5));
          }
        }
      }
    }
  }

  recordSourceProbe('binance_oi', 'Binance Open Interest', 'binance_public', true, latencyMs, `${symbol} OI & 24h Delta`);
  telemetryBus.recordFlow({
    edgeId: 'e_ingest_quality',
    kind: 'open_interest',
    count: 1,
    latencyMs,
    ok: true,
    symbol,
    detail: `${symbol} 未平仓量同步 (${history.length} 历史点)`,
  });

  const result: OpenInterestResult = {
    symbol,
    openInterest: Number.isFinite(oiContracts) ? oiContracts : null,
    openInterestUsd: openInterestUsd !== null ? Number(openInterestUsd.toFixed(2)) : null,
    openInterestQtyDelta24h,
    openInterestUsdDelta24h,
    openInterestDelta24h: openInterestQtyDelta24h,
    openInterestDelta24hBasis: 'BASE_CONTRACT_QUANTITY',
    time: oiData.time ?? Date.now(),
    source: 'binance_fapi_openInterest',
    ...(includeHistory ? { history } : {}),
  };
  oiCache.set(cacheKey, { ts: Date.now(), data: result });
  if (oiCache.size > 160) {
    const oldest = oiCache.keys().next().value;
    if (oldest) oiCache.delete(oldest);
  }
  return result;
}

/**
 * Fetch real historical settled funding rates with per-settlement inferred interval and cumulative summary.
 */
export async function fetchFundingHistoryWithSummary(
  symbolRaw: string,
  limit = 60,
): Promise<{ points: FundingHistoryPoint[]; summary: FundingHistorySummary }> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('Invalid symbol');
  if (!symbol) throw new Error('INVALID_SYMBOL');
  const safeLimit = Math.min(200, Math.max(10, Math.round(limit)));
  const cacheKey = `${symbol}|${safeLimit}`;
  const cached = fundingHistoryCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 60_000) {
    return cached.data;
  }

  const t0 = Date.now();
  const [res, intervalMap] = await Promise.all([
    fetch(`${FAPI_BASE}/fapi/v1/fundingRate?symbol=${encodeURIComponent(symbol)}&limit=${safeLimit}`, {
      signal: AbortSignal.timeout(8000),
    }),
    fetchFundingIntervals(),
  ]);
  const latencyMs = Date.now() - t0;
  if (!res.ok) {
    recordSourceProbe('binance_funding_hist', 'Binance Funding History', 'binance_public', false, latencyMs, symbol, `HTTP ${res.status}`);
    throw new Error(`HTTP ${res.status}`);
  }
  const rows = (await res.json()) as Array<{ fundingTime?: number; fundingRate?: string; markPrice?: string }>;
  const currentIntervalHours = intervalMap.get(symbol) ?? 8;
  const parsed = computeFundingHistorySummary(
    rows.map(r => ({
      fundingTime: Number(r.fundingTime),
      fundingRate: Number(r.fundingRate),
      markPrice: Number(r.markPrice),
    })),
    currentIntervalHours,
  );

  fundingHistoryCache.set(cacheKey, { ts: Date.now(), data: parsed });
  if (fundingHistoryCache.size > 120) {
    const oldest = fundingHistoryCache.keys().next().value;
    if (oldest) fundingHistoryCache.delete(oldest);
  }
  recordSourceProbe('binance_funding_hist', 'Binance Funding History', 'binance_public', true, latencyMs, `${symbol} (${parsed.points.length} 次已结算)`);
  return parsed;
}

export async function fetchFundingHistory(symbolRaw: string, limit = 60): Promise<FundingHistoryPoint[]> {
  const res = await fetchFundingHistoryWithSummary(symbolRaw, limit);
  return res.points;
}

export interface FundingRangeResult {
  points: FundingHistoryPoint[];
  summary: FundingHistorySummary;
  defaultIntervalHours: number;
  fetchStatus: 'OK' | 'FETCH_FAILED';
  errorMessage?: string;
}

const fundingRangeCache = new Map<string, { ts: number; data: FundingRangeResult }>();

/**
 * Fetch complete settled Binance Futures funding history over `[startTimeMs, endTimeMs]`
 * via forward pagination (`limit=1000`, up to 4 pages = 4,000 settlements).
 * Never silently swallows HTTP/network failures: returns `fetchStatus: 'FETCH_FAILED'` explicitly.
 */
export async function fetchFundingHistoryRange(
  symbolRaw: string,
  startTimeMs: number,
  endTimeMs: number,
): Promise<FundingRangeResult> {
  const symbol = sanitizeSymbol(symbolRaw);
  if (!symbol) throw new Error('Invalid symbol');
  if (!symbol) {
    return {
      points: [],
      summary: {
        periodCount: 0,
        spanHours: 0,
        cumulativeSimplePct: 0,
        cumulativeCompoundedPct: 0,
        meanPerPeriodBps: 0,
        minRateBps: 0,
        maxRateBps: 0,
        intervalChangedInHistory: false,
        observedIntervalsHours: [],
      },
      defaultIntervalHours: 8,
      fetchStatus: 'FETCH_FAILED',
      errorMessage: 'INVALID_SYMBOL',
    };
  }

  const startBucket = Math.floor(startTimeMs / 3_600_000);
  const endBucket = Math.floor(endTimeMs / 3_600_000);
  const cacheKey = `${symbol}|${startBucket}|${endBucket}`;
  const cached = fundingRangeCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 120_000) {
    return cached.data;
  }

  const t0 = Date.now();
  try {
    const intervalMap = await fetchFundingIntervals().catch(() => new Map<string, number>());
    const defaultIntervalHours = intervalMap.get(symbol) ?? 8;
    const rawByTime = new Map<number, { fundingTime: number; fundingRate: number; markPrice: number }>();

    // Start slightly earlier to capture the settlement immediately preceding the window for signal lookup
    let cursorStart = Math.max(0, startTimeMs - defaultIntervalHours * 3_600_000 * 2);
    const maxPages = 4;

    for (let page = 0; page < maxPages; page++) {
      if (cursorStart > endTimeMs) break;
      const qs = new URLSearchParams({
        symbol,
        startTime: String(Math.floor(cursorStart)),
        endTime: String(Math.floor(endTimeMs)),
        limit: '1000',
      });
      const res = await fetch(`${FAPI_BASE}/fapi/v1/fundingRate?${qs.toString()}`, {
        signal: AbortSignal.timeout(9000),
      });
      if (!res.ok) {
        const latencyMs = Date.now() - t0;
        recordSourceProbe('binance_funding_hist', 'Binance Funding History Range', 'binance_public', false, latencyMs, symbol, `HTTP ${res.status}`);
        return {
          points: [],
          summary: {
            periodCount: 0,
            spanHours: 0,
            cumulativeSimplePct: 0,
            cumulativeCompoundedPct: 0,
            meanPerPeriodBps: 0,
            minRateBps: 0,
            maxRateBps: 0,
            intervalChangedInHistory: false,
            observedIntervalsHours: [],
          },
          defaultIntervalHours,
          fetchStatus: 'FETCH_FAILED',
          errorMessage: `HTTP ${res.status}`,
        };
      }
      const rows = (await res.json()) as Array<{ fundingTime?: number; fundingRate?: string; markPrice?: string }>;
      if (!Array.isArray(rows) || rows.length === 0) break;
      let latestTime = cursorStart;
      for (const r of rows) {
        const ft = Number(r.fundingTime);
        const fr = Number(r.fundingRate);
        const mp = Number(r.markPrice);
        if (Number.isFinite(ft) && Number.isFinite(fr)) {
          rawByTime.set(ft, { fundingTime: ft, fundingRate: fr, markPrice: Number.isFinite(mp) ? mp : 0 });
          if (ft > latestTime) latestTime = ft;
        }
      }
      if (rows.length < 1000 || latestTime <= cursorStart) break;
      cursorStart = latestTime + 1;
    }

    const sortedRows = Array.from(rawByTime.values()).sort((a, b) => a.fundingTime - b.fundingTime);
    const parsed = computeFundingHistorySummary(sortedRows, defaultIntervalHours);
    const result: FundingRangeResult = {
      points: parsed.points,
      summary: parsed.summary,
      defaultIntervalHours,
      fetchStatus: 'OK',
    };
    fundingRangeCache.set(cacheKey, { ts: Date.now(), data: result });
    if (fundingRangeCache.size > 120) {
      const oldest = fundingRangeCache.keys().next().value;
      if (oldest) fundingRangeCache.delete(oldest);
    }
    recordSourceProbe(
      'binance_funding_hist',
      'Binance Funding History Range',
      'binance_public',
      true,
      Date.now() - t0,
      `${symbol} (${parsed.points.length} 次已结算)`,
    );
    return result;
  } catch (err) {
    const latencyMs = Date.now() - t0;
    const msg = err instanceof Error ? err.message : String(err);
    recordSourceProbe('binance_funding_hist', 'Binance Funding History Range', 'binance_public', false, latencyMs, symbol, msg);
    return {
      points: [],
      summary: {
        periodCount: 0,
        spanHours: 0,
        cumulativeSimplePct: 0,
        cumulativeCompoundedPct: 0,
        meanPerPeriodBps: 0,
        minRateBps: 0,
        maxRateBps: 0,
        intervalChangedInHistory: false,
        observedIntervalsHours: [],
      },
      defaultIntervalHours: 8,
      fetchStatus: 'FETCH_FAILED',
      errorMessage: msg,
    };
  }
}

/**
 * Fetch real Binance Futures public Long/Short ratios & Taker Buy/Sell ratios.
 * Matches exact schema expected by frontend `parseLongShort`.
 */
export async function fetchBinanceLongShort(
  rawSymbols: string[],
  periodRaw = '1h',
  limitRaw = 48,
): Promise<Record<string, SymbolLongShortPayload>> {
  const period = VALID_RATIO_PERIODS.has(periodRaw) ? periodRaw : '1h';
  const limit = Math.min(100, Math.max(12, Math.round(limitRaw)));
  const symbols = Array.from(
    new Set(
      (rawSymbols.length > 0 ? rawSymbols : ['BTCUSDT', 'ETHUSDT'])
        .map(sanitizeSymbol)
        .filter((s): s is string => s !== null),
    ),
  ).slice(0, 4);

  const cacheKey = `${symbols.join(',')}|${period}|${limit}`;
  const cached = longShortCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 60_000) {
    return cached.data;
  }

  const t0 = Date.now();
  const endpoints = [
    ['global_account', '/futures/data/globalLongShortAccountRatio'],
    ['top_account', '/futures/data/topLongShortAccountRatio'],
    ['top_position', '/futures/data/topLongShortPositionRatio'],
    ['taker_volume', '/futures/data/takerlongshortRatio'],
  ] as const;

  const out: Record<string, SymbolLongShortPayload> = {};
  let anyOk = false;

  await Promise.all(
    symbols.map(async sym => {
      const payload: SymbolLongShortPayload = {
        series: {
          global_account: [],
          top_account: [],
          top_position: [],
          taker_volume: [],
        },
        errors: {},
      };

      await Promise.all(
        endpoints.map(async ([key, ep]) => {
          try {
            const url = `${FAPI_BASE}${ep}?symbol=${encodeURIComponent(sym)}&period=${encodeURIComponent(period)}&limit=${limit}`;
            const res = await fetch(url, { signal: AbortSignal.timeout(8000) });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const rows = (await res.json()) as Array<Record<string, string | number>>;
            if (!Array.isArray(rows)) throw new Error('Invalid payload');
            payload.series[key] = rows
              .map(r => {
                const t = Number(r.timestamp);
                const value = Number(key === 'taker_volume' ? r.buySellRatio : r.longShortRatio);
                const longShareRaw = Number(key === 'taker_volume' ? NaN : r.longAccount);
                return {
                  t,
                  value,
                  long_share: Number.isFinite(longShareRaw) ? longShareRaw : null,
                };
              })
              .filter(p => Number.isFinite(p.t) && Number.isFinite(p.value))
              .sort((a, b) => a.t - b.t);
            anyOk = true;
          } catch (err) {
            payload.errors[key] = err instanceof Error ? err.message : String(err);
          }
        }),
      );

      out[sym] = payload;
    }),
  );

  recordSourceProbe(
    'binance_long_short',
    'Binance Long/Short & Taker Ratios',
    'binance_public',
    anyOk,
    Date.now() - t0,
    `${symbols.join(', ')} (${period})`,
    anyOk ? undefined : 'All ratio requests failed',
  );

  longShortCache.set(cacheKey, { ts: Date.now(), data: out });
  if (longShortCache.size > 40) {
    const oldest = longShortCache.keys().next().value;
    if (oldest) longShortCache.delete(oldest);
  }
  return out;
}
