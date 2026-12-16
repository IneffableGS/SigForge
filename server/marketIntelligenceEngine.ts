import {
  DEFAULT_UNIVERSE_SYMBOLS,
  fetchAllBinanceTickers,
  fetchBinanceKlines,
  fetchOpenInterest,
  getActiveContractFilterMeta,
  loadUniverseCatalog,
  type BinanceTickerSummary,
  type FundingPaymentDirection,
  type RawBinanceKline,
} from './binanceMarketData';
import { orderBookManager } from './binanceOrderBook';
import { computeAssetNetwork, type NetworkRegimeKind } from './assetNetworkEngine';
import {
  defaultObservationStore,
  type ObservationPersistenceMeta,
  type PersistedAnomalyEvent,
  type PersistedRegimeHistoryEntry,
} from './observationStore';
import { barsPerYearForInterval } from './researchContracts';
import { telemetryBus } from './telemetry';

export interface ScreenerRow {
  symbol: string;
  baseAsset: string;
  lastPrice: number;
  change24hPct: number;
  volume24hUsdt: number;
  volumeRank: number;
  range24hPct: number;
  markPrice: number | null;
  indexPrice: number | null;
  basisBps: number | null;
  spreadBps: number | null;
  fundingRate: number | null;
  fundingRateType: 'ESTIMATED_NEXT_SETTLEMENT';
  fundingDirection: FundingPaymentDirection;
  fundingIntervalHours: number;
  fundingIntervalSource: 'binance_funding_info' | 'binance_default_8h';
  fundingAnnualizedPct: number | null;
  fundingCompoundAnnualizedPct: number | null;
  nextFundingTime: number | null;
  volumeTier: 'TIER_5_50M' | 'TIER_4_10M' | 'OTHER';
  inObservePool: boolean;
  inIndex20: boolean;
  strategyTags: string[];
  /** Explicit coverage boundary: FULL_QUANT includes closed-kline multi-period momentum/vol/OI; TICKER_ONLY has full-market real ticker/spread/funding/basis only. */
  coverage: 'FULL_QUANT' | 'TICKER_ONLY';
  ret1h: number | null;
  ret4h: number | null;
  ret24h: number | null;
  ret7d: number | null;
  trendStrengthZ: number | null;
  rvAnnPct: number | null;
  atr14Pct: number | null;
  volRatio20: number | null;
  oiUsd: number | null;
  /** Primary 24h OI delta (pure base contract quantity change, unaffected by price moves). */
  oiDelta24h: number | null;
  oiQtyDelta24h: number | null;
  oiUsdDelta24h: number | null;
  /** Uniform full-market 24h change percentile rank (0..100). */
  momentumRank: number | null;
  /** Core FULL_QUANT pool closed-bar 24h return percentile rank (0..100, null for TICKER_ONLY). */
  coreMomentum24hRank: number | null;
  /** Core FULL_QUANT pool ascending RV rank (0..100, null for TICKER_ONLY). */
  lowVolRank: number | null;
  carryRank: number | null;
  liquidityRank: number | null;
  basisRank: number | null;
  anomalyFlags: string[];
}

export interface ScreenerResponse {
  ts: number;
  status: 'LIVE' | 'STALE';
  totalContracts: number;
  fullQuantCount: number;
  activeContractFilter: ReturnType<typeof getActiveContractFilterMeta>;
  rankScopes: {
    momentumRank: 'FULL_MARKET_24H_CHANGE_UNIFORM';
    coreMomentum24hRank: 'FULL_QUANT_CLOSED_24H_RETURN_ONLY';
    lowVolRank: 'FULL_QUANT_24H_RV_ONLY';
    carryRank: 'FULL_MARKET_ESTIMATED_FUNDING_ANN';
    liquidityRank: 'FULL_MARKET_LOG_VOL_AND_SPREAD';
    basisRank: 'FULL_MARKET_MARK_VS_INDEX_BPS';
  };
  breadth: {
    advances: number;
    declines: number;
    flat: number;
    medianChange24hPct: number;
    top5TurnoverSharePct: number;
    extremeFundingCount: number;
  };
  universeCatalog: ReturnType<typeof loadUniverseCatalog>;
  coverageNote: string;
  rows: ScreenerRow[];
}

export interface RegimeDimension {
  id: 'trend' | 'volatility' | 'liquidity' | 'breadth' | 'correlation' | 'derivatives';
  labelZh: string;
  labelEn: string;
  state: string;
  stateLabelZh: string;
  stateLabelEn: string;
  tone: 'up' | 'down' | 'warn' | 'neutral';
  method: 'RULE_STATISTICAL_BASELINE';
  metricValue: string;
  evidenceZh: string;
  evidenceEn: string;
}

export interface FactorMonitorItem {
  id: string;
  nameZh: string;
  nameEn: string;
  category: 'RAW_INDICATOR' | 'RESEARCH_FACTOR' | 'OBSERVATION_ONLY';
  coverageCount: number;
  totalPool: number;
  medianValue: string;
  dispersion: string;
  top3: Array<{ symbol: string; value: string; rank: number }>;
  bottom3: Array<{ symbol: string; value: string; rank: number }>;
  definitionZh: string;
  definitionEn: string;
}

export type RegimeHistoryEntry = PersistedRegimeHistoryEntry;

export interface MarketRegimeResponse {
  ts: number;
  status: 'LIVE' | 'DEGRADED';
  methodologyNotice: string;
  dimensions: RegimeDimension[];
  factors: FactorMonitorItem[];
  history: RegimeHistoryEntry[];
  transitions: Array<{ ts: number; dimension: string; from: string; to: string }>;
  persistence: ObservationPersistenceMeta;
}

export type MarketAnomalyEvent = PersistedAnomalyEvent;

export interface HistoricalSnapshotResponse {
  ts: number;
  requestedTs: number;
  asOfBarTime: number | null;
  interval: string;
  /** Separated service vs observation mode semantics (NEVER labels historical reconstruction as 'LIVE'). */
  serviceStatus: 'OK' | 'UNAVAILABLE';
  observationMode: 'HISTORICAL_RECONSTRUCTED';
  coverageStatus: 'PARTIAL_CLOSED_BARS_ONLY' | 'UNAVAILABLE';
  /** Backward-compatible status token — explicitly 'HISTORICAL_RECONSTRUCTED' or 'UNAVAILABLE'. */
  status: 'HISTORICAL_RECONSTRUCTED' | 'UNAVAILABLE';
  universePolicy: 'FIXED_OBSERVE_SUBSET_NON_PIT';
  pitUniverseWarning: string;
  alignedSymbolCount: number;
  droppedSymbols: string[];
  reconstructedFromClosedKlines: true;
  noLookaheadGuarantee: string;
  unavailableLiveFields: string[];
  breadth: { advances: number; declines: number; medianReturnPct: number };
  marketAvgCorr: number | null;
  medianRvAnnPct: number | null;
  rows: Array<{
    symbol: string;
    barCloseTime: number;
    close: number;
    ret1BarPct: number | null;
    ret24BarPct: number | null;
    rvAnnPct: number | null;
    momentumRank: number | null;
    lowVolRank: number | null;
  }>;
}

interface QuantMetrics {
  ret1h: number | null;
  ret4h: number | null;
  ret24h: number | null;
  ret7d: number | null;
  trendStrengthZ: number | null;
  rvAnnPct: number | null;
  atr14Pct: number | null;
  volRatio20: number | null;
  oiUsd: number | null;
  oiDelta24h: number | null;
  oiQtyDelta24h: number | null;
  oiUsdDelta24h: number | null;
}

const quantPoolCache = new Map<string, { ts: number; data: QuantMetrics }>();
let screenerCache: { ts: number; data: ScreenerResponse } | null = null;
let regimeCache: { ts: number; data: MarketRegimeResponse } | null = null;

function median(xs: number[]): number {
  if (xs.length === 0) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 === 0 ? (s[m - 1] + s[m]) / 2 : s[m];
}

function assignPercentileRanks<T>(
  items: T[],
  getValue: (item: T) => number | null,
  higherIsBetter: boolean,
  setRank: (item: T, rank: number | null) => void,
): void {
  const valid = items
    .map(item => ({ item, v: getValue(item) }))
    .filter((x): x is { item: T; v: number } => x.v !== null && Number.isFinite(x.v));
  for (const item of items) setRank(item, null);
  if (valid.length < 2) return;
  valid.sort((a, b) => (higherIsBetter ? a.v - b.v : b.v - a.v));
  const denom = valid.length - 1;
  valid.forEach((entry, idx) => {
    setRank(entry.item, Number(((idx / denom) * 100).toFixed(1)));
  });
}

async function fetchCoreSymbolQuant(symbol: string): Promise<QuantMetrics> {
  const cached = quantPoolCache.get(symbol);
  if (cached && Date.now() - cached.ts < 45_000) {
    return cached.data;
  }

  const now = Date.now();
  const [bars, oiRes] = await Promise.all([
    fetchBinanceKlines(symbol, '1h', 175).catch(() => [] as RawBinanceKline[]),
    fetchOpenInterest(symbol).catch(() => null),
  ]);

  const closed = bars.filter(b => b.closeTime <= now);
  let ret1h: number | null = null;
  let ret4h: number | null = null;
  let ret24h: number | null = null;
  let ret7d: number | null = null;
  let trendStrengthZ: number | null = null;
  let rvAnnPct: number | null = null;
  let atr14Pct: number | null = null;
  let volRatio20: number | null = null;

  const n = closed.length;
  if (n >= 25) {
    const lastClose = closed[n - 1].close;
    const pctRet = (lookback: number) => {
      if (n <= lookback) return null;
      const prev = closed[n - 1 - lookback].close;
      return prev > 0 ? Number((((lastClose - prev) / prev) * 100).toFixed(2)) : null;
    };
    ret1h = pctRet(1);
    ret4h = pctRet(4);
    ret24h = pctRet(24);
    ret7d = pctRet(168);

    const logRets: number[] = [];
    const startRv = Math.max(1, n - 24);
    for (let i = startRv; i < n; i++) {
      logRets.push(Math.log(closed[i].close / closed[i - 1].close));
    }
    if (logRets.length >= 12) {
      const mu = logRets.reduce((s, r) => s + r, 0) / logRets.length;
      const variance = logRets.reduce((s, r) => s + (r - mu) * (r - mu), 0) / Math.max(1, logRets.length - 1);
      rvAnnPct = Number((Math.sqrt(variance * 8760) * 100).toFixed(1));
    }

    const trs: number[] = [];
    for (let i = Math.max(1, n - 14); i < n; i++) {
      const hi = closed[i].high;
      const lo = closed[i].low;
      const prevC = closed[i - 1].close;
      trs.push(Math.max(hi - lo, Math.abs(hi - prevC), Math.abs(lo - prevC)));
    }
    if (trs.length > 0 && lastClose > 0) {
      const atr = trs.reduce((s, x) => s + x, 0) / trs.length;
      atr14Pct = Number(((atr / lastClose) * 100).toFixed(2));
    }

    const win20 = closed.slice(-20).map(b => b.close);
    const sma20 = win20.reduce((s, c) => s + c, 0) / win20.length;
    const std20 = Math.sqrt(win20.reduce((s, c) => s + (c - sma20) * (c - sma20), 0) / Math.max(1, win20.length - 1));
    trendStrengthZ = std20 > 1e-12 ? Number(((lastClose - sma20) / std20).toFixed(2)) : 0;

    const qVols = closed.slice(-21).map(b => b.quoteVolume);
    if (qVols.length >= 2) {
      const prevAvg = qVols.slice(0, -1).reduce((s, v) => s + v, 0) / (qVols.length - 1);
      const curVol = qVols[qVols.length - 1];
      volRatio20 = prevAvg > 0 ? Number((curVol / prevAvg).toFixed(2)) : null;
    }
  }

  const metrics: QuantMetrics = {
    ret1h,
    ret4h,
    ret24h,
    ret7d,
    trendStrengthZ,
    rvAnnPct,
    atr14Pct,
    volRatio20,
    oiUsd: oiRes?.openInterestUsd ?? null,
    oiDelta24h: oiRes?.openInterestQtyDelta24h ?? null,
    oiQtyDelta24h: oiRes?.openInterestQtyDelta24h ?? null,
    oiUsdDelta24h: oiRes?.openInterestUsdDelta24h ?? null,
  };
  quantPoolCache.set(symbol, { ts: now, data: metrics });
  return metrics;
}

export async function computeMarketScreener(): Promise<ScreenerResponse> {
  if (screenerCache && Date.now() - screenerCache.ts < 8_000) {
    return screenerCache.data;
  }

  const t0 = Date.now();
  const [tickers, catalog] = await Promise.all([fetchAllBinanceTickers(), Promise.resolve(loadUniverseCatalog())]);
  const allList = Object.values(tickers).sort((a, b) => b.volume24hUsdt - a.volume24hUsdt);

  const observeSet = new Set<string>(catalog.observeDefaultPool);
  const index20Set = new Set<string>(catalog.index20Members);
  const quantSymbols = Array.from(
    new Set([...DEFAULT_UNIVERSE_SYMBOLS, ...allList.slice(0, 20).map(t => t.symbol)]),
  ).slice(0, 20);

  const quantEntries = await Promise.all(
    quantSymbols.map(async sym => [sym, await fetchCoreSymbolQuant(sym)] as const),
  );
  const quantMap = new Map<string, QuantMetrics>(quantEntries);

  const totalTurnover = allList.reduce((s, t) => s + t.volume24hUsdt, 0);
  const top5Turnover = allList.slice(0, 5).reduce((s, t) => s + t.volume24hUsdt, 0);
  let advances = 0;
  let declines = 0;
  let flat = 0;
  let extremeFundingCount = 0;
  const changes: number[] = [];

  const rows: ScreenerRow[] = allList.map((t: BinanceTickerSummary, idx) => {
    if (t.change24hPct > 0.05) advances++;
    else if (t.change24hPct < -0.05) declines++;
    else flat++;
    changes.push(t.change24hPct);
    if (t.fundingRateAnnualizedPct !== null && Math.abs(t.fundingRateAnnualizedPct) >= 50) {
      extremeFundingCount++;
    }

    const q = quantMap.get(t.symbol);
    const range24hPct = t.low24h > 0 ? Number((((t.high24h - t.low24h) / t.low24h) * 100).toFixed(2)) : 0;
    const volumeTier: ScreenerRow['volumeTier'] =
      t.volume24hUsdt >= catalog.strategyMonitoredMinQuoteVolUsdt
        ? 'TIER_5_50M'
        : t.volume24hUsdt >= catalog.liquidityScreenedMinQuoteVolUsdt
          ? 'TIER_4_10M'
          : 'OTHER';

    const strategyTags: string[] = [];
    for (const [sid, members] of Object.entries(catalog.strategyMembers)) {
      if (members.includes(t.symbol)) strategyTags.push(sid);
    }

    const anomalyFlags: string[] = [];
    if (Math.abs(t.change24hPct) >= 12) anomalyFlags.push('PRICE_SHOCK');
    if (t.fundingRateAnnualizedPct !== null && Math.abs(t.fundingRateAnnualizedPct) >= 60) anomalyFlags.push('FUNDING_EXTREME');
    if (t.basisBps !== null && Math.abs(t.basisBps) >= 25) anomalyFlags.push('BASIS_DISLOCATION');
    if (q?.volRatio20 !== null && q?.volRatio20 !== undefined && q.volRatio20 >= 3.0) anomalyFlags.push('VOLUME_SPIKE');
    if (q?.rvAnnPct !== null && q?.rvAnnPct !== undefined && q.rvAnnPct >= 110) anomalyFlags.push('VOL_SURGE');

    return {
      symbol: t.symbol,
      baseAsset: t.symbol.replace(/USDT$/, ''),
      lastPrice: t.lastPrice,
      change24hPct: Number(t.change24hPct.toFixed(2)),
      volume24hUsdt: Number(t.volume24hUsdt.toFixed(0)),
      volumeRank: idx + 1,
      range24hPct,
      markPrice: t.markPrice,
      indexPrice: t.indexPrice,
      basisBps: t.basisBps,
      spreadBps: t.spreadBps,
      fundingRate: t.fundingRate8h,
      fundingRateType: t.fundingRateType,
      fundingDirection: t.fundingDirection,
      fundingIntervalHours: t.fundingIntervalHours,
      fundingIntervalSource: t.fundingIntervalSource,
      fundingAnnualizedPct: t.fundingRateAnnualizedPct,
      fundingCompoundAnnualizedPct: t.fundingRateCompoundAnnualizedPct,
      nextFundingTime: t.nextFundingTime,
      volumeTier,
      inObservePool: observeSet.has(t.symbol),
      inIndex20: index20Set.has(t.symbol),
      strategyTags,
      coverage: q ? 'FULL_QUANT' : 'TICKER_ONLY',
      ret1h: q?.ret1h ?? null,
      ret4h: q?.ret4h ?? null,
      ret24h: q?.ret24h ?? null,
      ret7d: q?.ret7d ?? null,
      trendStrengthZ: q?.trendStrengthZ ?? null,
      rvAnnPct: q?.rvAnnPct ?? null,
      atr14Pct: q?.atr14Pct ?? null,
      volRatio20: q?.volRatio20 ?? null,
      oiUsd: q?.oiUsd ?? null,
      oiDelta24h: q?.oiDelta24h ?? null,
      oiQtyDelta24h: q?.oiQtyDelta24h ?? null,
      oiUsdDelta24h: q?.oiUsdDelta24h ?? null,
      momentumRank: null,
      coreMomentum24hRank: null,
      lowVolRank: null,
      carryRank: null,
      liquidityRank: null,
      basisRank: null,
      anomalyFlags,
    };
  });

  // Strict uniform ranking basis: NEVER mix closed ret24h with rolling change24hPct in the same rank
  assignPercentileRanks(rows, r => r.change24hPct, true, (r, v) => { r.momentumRank = v; });
  assignPercentileRanks(rows, r => r.ret24h, true, (r, v) => { r.coreMomentum24hRank = v; });
  assignPercentileRanks(rows, r => r.rvAnnPct, false, (r, v) => { r.lowVolRank = v; });
  assignPercentileRanks(rows, r => r.fundingAnnualizedPct, true, (r, v) => { r.carryRank = v; });
  assignPercentileRanks(rows, r => (r.volume24hUsdt > 0 ? Math.log10(r.volume24hUsdt) - (r.spreadBps ?? 2) * 0.15 : null), true, (r, v) => { r.liquidityRank = v; });
  assignPercentileRanks(rows, r => r.basisBps, true, (r, v) => { r.basisRank = v; });

  const filterMeta = getActiveContractFilterMeta();
  const response: ScreenerResponse = {
    ts: Date.now(),
    status: rows.length > 0 ? 'LIVE' : 'STALE',
    totalContracts: rows.length,
    fullQuantCount: quantMap.size,
    activeContractFilter: filterMeta,
    rankScopes: {
      momentumRank: 'FULL_MARKET_24H_CHANGE_UNIFORM',
      coreMomentum24hRank: 'FULL_QUANT_CLOSED_24H_RETURN_ONLY',
      lowVolRank: 'FULL_QUANT_24H_RV_ONLY',
      carryRank: 'FULL_MARKET_ESTIMATED_FUNDING_ANN',
      liquidityRank: 'FULL_MARKET_LOG_VOL_AND_SPREAD',
      basisRank: 'FULL_MARKET_MARK_VS_INDEX_BPS',
    },
    breadth: {
      advances,
      declines,
      flat,
      medianChange24hPct: Number(median(changes).toFixed(2)),
      top5TurnoverSharePct: totalTurnover > 0 ? Number(((top5Turnover / totalTurnover) * 100).toFixed(1)) : 0,
      extremeFundingCount,
    },
    universeCatalog: catalog,
    coverageNote: `全市场已按 exchangeInfo 过滤 ${rows.length} 个有效 TRADING USDT-M 永续（剔除 ${filterMeta.filteredOutCount} 个非交易/非永续合约）；动量百分位统一基于全市场 24h 涨跌幅，低波与闭合 24h 动量仅在 ${quantMap.size} 个核心池内排序。`,
    rows,
  };

  screenerCache = { ts: response.ts, data: response };
  telemetryBus.recordFlow({
    edgeId: 'e_quality_feature',
    kind: 'screener_compute',
    count: rows.length,
    latencyMs: Date.now() - t0,
    ok: true,
    detail: `全市场横截面筛选计算 (${rows.length} 有效合约, ${quantMap.size} 深度量化因子)`,
  });
  return response;
}

export async function computeMarketAnomalies(): Promise<{
  ts: number;
  activeCount: number;
  resolvedCount: number;
  events: MarketAnomalyEvent[];
  persistence: ObservationPersistenceMeta;
}> {
  const now = Date.now();
  const [screener, net] = await Promise.all([
    computeMarketScreener(),
    computeAssetNetwork({ interval: '1h', windowBars: 72 }).catch(() => null),
  ]);

  const seenIds = new Set<string>();

  for (const row of screener.rows.slice(0, 60)) {
    if (Math.abs(row.change24hPct) >= 12) {
      const id = `price_24h_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: Math.abs(row.change24hPct) >= 20 ? 'HIGH' : 'MEDIUM',
          category: 'price',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 24h 剧烈波动`,
          titleEn: `${row.baseAsset} 24h Price Shock`,
          rule: '|24h涨跌幅| ≥ 12%',
          referenceWindow: '24h 滚动窗口',
          observedValue: `${row.change24hPct > 0 ? '+' : ''}${row.change24hPct}%`,
          threshold: '±12.0%',
          evidenceZh: `${row.symbol} 24h 涨跌 ${row.change24hPct}% ，24h 成交额 $${(row.volume24hUsdt / 1e6).toFixed(1)}M。`,
        },
        now,
      );
    }

    if (row.ret1h !== null && Math.abs(row.ret1h) >= 3.5) {
      const id = `price_1h_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: Math.abs(row.ret1h) >= 6 ? 'HIGH' : 'MEDIUM',
          category: 'price',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 1h 快速冲击`,
          titleEn: `${row.baseAsset} 1h Return Shock`,
          rule: '|1h已收盘收益| ≥ 3.5%',
          referenceWindow: '1h 已收盘 K 线',
          observedValue: `${row.ret1h > 0 ? '+' : ''}${row.ret1h}%`,
          threshold: '±3.5%',
          evidenceZh: `${row.symbol} 最近 1 根已收盘 1h K 线变动 ${row.ret1h}%。`,
        },
        now,
      );
    }

    if (row.volRatio20 !== null && row.volRatio20 >= 3.0) {
      const id = `vol_spike_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: row.volRatio20 >= 5 ? 'HIGH' : 'MEDIUM',
          category: 'volume',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 成交额突增`,
          titleEn: `${row.baseAsset} Turnover Spike`,
          rule: '当前1h成交额 / 近20h均值 ≥ 3.0x',
          referenceWindow: '20 bars (1h)',
          observedValue: `${row.volRatio20.toFixed(2)}x`,
          threshold: '3.0x',
          evidenceZh: `${row.symbol} 最近已收盘 1h 成交额达到 20 期均值的 ${row.volRatio20.toFixed(2)} 倍。`,
        },
        now,
      );
    }

    if (row.fundingAnnualizedPct !== null && Math.abs(row.fundingAnnualizedPct) >= 60) {
      const id = `funding_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: Math.abs(row.fundingAnnualizedPct) >= 120 ? 'HIGH' : 'MEDIUM',
          category: 'funding',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 资金费率极端偏离`,
          titleEn: `${row.baseAsset} Extreme Funding`,
          rule: '|年化资金费率| ≥ 60% (下期预计费率按实际结算周期外推)',
          referenceWindow: `${row.fundingIntervalHours}h 实际结算周期`,
          observedValue: `${row.fundingAnnualizedPct > 0 ? '+' : ''}${row.fundingAnnualizedPct.toFixed(1)}% 年化`,
          threshold: '±60% 年化',
          evidenceZh: `${row.symbol} 下期预计单期费率 ${((row.fundingRate ?? 0) * 100).toFixed(4)}%，结算周期 ${row.fundingIntervalHours}h。`,
        },
        now,
      );
    }

    if (row.basisBps !== null && Math.abs(row.basisBps) >= 25) {
      const id = `basis_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: Math.abs(row.basisBps) >= 50 ? 'HIGH' : 'MEDIUM',
          category: 'basis',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 永续基差偏离`,
          titleEn: `${row.baseAsset} Basis Dislocation`,
          rule: '|(标记价-指数价)/指数价| ≥ 25 bps',
          referenceWindow: '实时标记/指数对齐',
          observedValue: `${row.basisBps > 0 ? '+' : ''}${row.basisBps} bps`,
          threshold: '±25 bps',
          evidenceZh: `${row.symbol} 标记价相对指数价偏离 ${row.basisBps} bps。`,
        },
        now,
      );
    }

    if (row.rvAnnPct !== null && row.rvAnnPct >= 110) {
      const id = `rv_surge_${row.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: row.rvAnnPct >= 150 ? 'HIGH' : 'MEDIUM',
          category: 'volatility',
          symbol: row.symbol,
          titleZh: `${row.baseAsset} 已实现波动率跃升`,
          titleEn: `${row.baseAsset} Realized Volatility Surge`,
          rule: '24h 已实现年化波动率 ≥ 110%',
          referenceWindow: '24 × 1h 已收盘收益',
          observedValue: `${row.rvAnnPct.toFixed(1)}%`,
          threshold: '110%',
          evidenceZh: `${row.symbol} 24h 年化已实现波动率升至 ${row.rvAnnPct.toFixed(1)}%。`,
        },
        now,
      );
    }
  }

  if (net && net.status === 'LIVE') {
    if (net.marketAvgCorr >= 0.78) {
      const id = 'market_corr_resonance';
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: net.marketAvgCorr >= 0.85 ? 'HIGH' : 'MEDIUM',
          category: 'correlation',
          symbol: 'MARKET',
          titleZh: '跨资产高相关风险共振',
          titleEn: 'Cross-Asset Correlation Resonance',
          rule: '全市场平均相关性 ≥ 0.78',
          referenceWindow: `${net.alignedBars} × ${net.interval}`,
          observedValue: `avg ρ = ${net.marketAvgCorr.toFixed(3)}`,
          threshold: '0.780',
          evidenceZh: `${net.symbols.length} 个主流永续合约平均相关性达 ${net.marketAvgCorr.toFixed(3)}，分散化效应显著下降。`,
        },
        now,
      );
    }

    const worstBreak = [...net.edges]
      .filter(e => e.correlationBreakdown)
      .sort((a, b) => Math.abs(b.corrShift) - Math.abs(a.corrShift))[0];
    if (worstBreak) {
      const id = `corr_break_${worstBreak.id}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: 'MEDIUM',
          category: 'correlation',
          symbol: worstBreak.source,
          titleZh: `${worstBreak.source.replace(/USDT$/, '')}/${worstBreak.target.replace(/USDT$/, '')} 相关性结构突变`,
          titleEn: `${worstBreak.source.replace(/USDT$/, '')}/${worstBreak.target.replace(/USDT$/, '')} Correlation Shift`,
          rule: 'Fisher-z 显著性 |z|≥1.96 且 |Δρ| ≥ 0.35',
          referenceWindow: `${net.alignedBars} × ${net.interval}`,
          observedValue: `Δρ = ${worstBreak.corrShift > 0 ? '+' : ''}${worstBreak.corrShift.toFixed(2)}`,
          threshold: '±0.35 & |z|≥1.96',
          evidenceZh: `当前相关性 ${worstBreak.correlation.toFixed(2)}，较前半窗口漂移 ${worstBreak.corrShift.toFixed(2)} (Fisher z=${worstBreak.corrShiftZScore ?? '--'})。`,
        },
        now,
      );
    }
  }

  for (const frame of orderBookManager.getActiveLatestFrames()) {
    if (frame.imbalance !== null && Math.abs(frame.imbalance) >= 0.55) {
      const id = `l2_imb_${frame.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: 'MEDIUM',
          category: 'orderbook',
          symbol: frame.symbol,
          titleZh: `${frame.symbol.replace(/USDT$/, '')} L2 盘口显著失衡`,
          titleEn: `${frame.symbol.replace(/USDT$/, '')} L2 Depth Imbalance`,
          rule: '|可见盘口失衡| ≥ 55%',
          referenceWindow: '实时 L2 深度快照',
          observedValue: `${(frame.imbalance * 100).toFixed(1)}%`,
          threshold: '±55%',
          evidenceZh: `可见买盘 $${(frame.totalBidNotional / 1e6).toFixed(2)}M vs 卖盘 $${(frame.totalAskNotional / 1e6).toFixed(2)}M。`,
        },
        now,
      );
    }
    if (frame.status === 'STALE' || frame.quality.sequenceGap) {
      const id = `l2_gap_${frame.symbol}`;
      seenIds.add(id);
      defaultObservationStore.upsertAnomaly(
        {
          id,
          severity: 'HIGH',
          category: 'data_feed',
          symbol: frame.symbol,
          titleZh: `${frame.symbol.replace(/USDT$/, '')} L2 深度流缺号/过期`,
          titleEn: `${frame.symbol.replace(/USDT$/, '')} L2 Feed Gap/Stale`,
          rule: '序列缺号或帧超时 > 6s',
          referenceWindow: '实时 WebSocket 校验',
          observedValue: `${frame.status} (gaps=${frame.quality.gapCount})`,
          threshold: '0 gaps / < 6s',
          evidenceZh: `序列连续性检查触发重同步（累计重同步 ${frame.quality.resyncCount} 次）。`,
        },
        now,
      );
    }
  }

  const events = defaultObservationStore.reconcileAnomalies(seenIds, now, 30_000);
  return {
    ts: now,
    activeCount: events.filter(e => e.status === 'ACTIVE').length,
    resolvedCount: events.filter(e => e.status === 'RESOLVED').length,
    events: events.slice(0, 60),
    persistence: defaultObservationStore.getPersistenceMeta(),
  };
}

export async function computeMarketRegimeAndFactors(): Promise<MarketRegimeResponse> {
  if (regimeCache && Date.now() - regimeCache.ts < 12_000) {
    return regimeCache.data;
  }

  const now = Date.now();
  const [screener, net] = await Promise.all([
    computeMarketScreener(),
    computeAssetNetwork({ interval: '1h', windowBars: 72 }).catch(() => null),
  ]);

  const quantRows = screener.rows.filter(r => r.coverage === 'FULL_QUANT');
  const allRows = screener.rows;

  const zVals = quantRows.map(r => r.trendStrengthZ).filter((v): v is number => v !== null);
  const medZ = zVals.length ? median(zVals) : 0;
  const advShare = allRows.length > 0 ? screener.breadth.advances / allRows.length : 0.5;
  const trendState =
    medZ >= 0.65 && advShare >= 0.58
      ? { s: 'UPTREND', zh: '偏多趋势', en: 'Uptrend', tone: 'up' as const }
      : medZ <= -0.65 && advShare <= 0.42
        ? { s: 'DOWNTREND', zh: '偏空趋势', en: 'Downtrend', tone: 'down' as const }
        : Math.abs(medZ) >= 0.4
          ? { s: 'TRANSITION', zh: '趋势切换期', en: 'Transition', tone: 'warn' as const }
          : { s: 'RANGE', zh: '区间震荡', en: 'Range-Bound', tone: 'neutral' as const };

  const rvVals = quantRows.map(r => r.rvAnnPct).filter((v): v is number => v !== null);
  const medRv = rvVals.length ? median(rvVals) : null;
  const volState =
    medRv === null
      ? { s: 'UNKNOWN', zh: '样本不足', en: 'Unknown', tone: 'neutral' as const }
      : medRv >= 100
        ? { s: 'EXTREME_VOL', zh: '异常高波', en: 'Extreme Vol', tone: 'down' as const }
        : medRv >= 65
          ? { s: 'HIGH_VOL', zh: '高波动', en: 'High Vol', tone: 'warn' as const }
          : medRv <= 32
            ? { s: 'LOW_VOL', zh: '低波动收敛', en: 'Low Vol', tone: 'up' as const }
            : { s: 'NORMAL_VOL', zh: '正常波动', en: 'Normal Vol', tone: 'neutral' as const };

  const spreads = allRows.slice(0, 40).map(r => r.spreadBps).filter((v): v is number => v !== null);
  const medSpread = spreads.length ? median(spreads) : null;
  const liqState =
    medSpread === null
      ? { s: 'UNKNOWN', zh: '盘口未达', en: 'Unknown', tone: 'neutral' as const }
      : medSpread >= 8
        ? { s: 'STRESSED', zh: '流动性紧张', en: 'Stressed', tone: 'down' as const }
        : medSpread >= 3.5
          ? { s: 'TIGHTENING', zh: '价差走阔', en: 'Tightening', tone: 'warn' as const }
          : { s: 'AMPLE', zh: '流动性充裕', en: 'Ample', tone: 'up' as const };

  const breadthState =
    advShare >= 0.7
      ? { s: 'BROAD_ADVANCE', zh: '全市场普涨', en: 'Broad Advance', tone: 'up' as const }
      : advShare <= 0.3
        ? { s: 'BROAD_DECLINE', zh: '全市场普跌', en: 'Broad Decline', tone: 'down' as const }
        : screener.breadth.top5TurnoverSharePct >= 62
          ? { s: 'CONCENTRATED', zh: '头部集中分化', en: 'Top-Heavy', tone: 'warn' as const }
          : { s: 'DIVERGENT', zh: '结构分化', en: 'Divergent', tone: 'neutral' as const };

  const avgCorr = net && net.status === 'LIVE' ? net.marketAvgCorr : null;
  const netReg: NetworkRegimeKind | 'UNKNOWN' = net && net.status === 'LIVE' ? net.networkRegime : 'UNKNOWN';
  const corrState =
    netReg === 'RISK_RESONANCE'
      ? { s: 'RISK_RESONANCE', zh: '系统风险共振', en: 'Risk Resonance', tone: 'down' as const }
      : netReg === 'HIGH_CORR'
        ? { s: 'HIGH_CORR', zh: '高相关性', en: 'High Correlation', tone: 'warn' as const }
        : netReg === 'LOW_CORR'
          ? { s: 'LOW_CORR', zh: '低关联分化', en: 'Low Correlation', tone: 'up' as const }
          : netReg === 'NORMAL'
            ? { s: 'NORMAL', zh: '常态关联', en: 'Normal Correlation', tone: 'neutral' as const }
            : { s: 'UNKNOWN', zh: '网络未就绪', en: 'Unavailable', tone: 'neutral' as const };

  const fundings = allRows.slice(0, 60).map(r => r.fundingAnnualizedPct).filter((v): v is number => v !== null);
  const medFunding = fundings.length ? median(fundings) : null;
  const derivState =
    medFunding === null
      ? { s: 'UNKNOWN', zh: '费率未知', en: 'Unknown', tone: 'neutral' as const }
      : medFunding >= 25
        ? { s: 'CROWDED_LONG', zh: '多头杠杆拥挤', en: 'Crowded Long', tone: 'warn' as const }
        : medFunding <= -15
          ? { s: 'CROWDED_SHORT', zh: '空头负费拥挤', en: 'Crowded Short', tone: 'warn' as const }
          : { s: 'NEUTRAL', zh: '杠杆中性均衡', en: 'Balanced', tone: 'up' as const };

  const dimensions: RegimeDimension[] = [
    {
      id: 'trend',
      labelZh: '趋势状态',
      labelEn: 'Trend Regime',
      state: trendState.s,
      stateLabelZh: trendState.zh,
      stateLabelEn: trendState.en,
      tone: trendState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: `Z = ${medZ.toFixed(2)}`,
      evidenceZh: `核心池 20h 均线偏离中位 Z=${medZ.toFixed(2)}，全市场上涨占比 ${(advShare * 100).toFixed(0)}%。`,
      evidenceEn: `Core median 20h SMA Z=${medZ.toFixed(2)}, advance breadth ${(advShare * 100).toFixed(0)}%.`,
    },
    {
      id: 'volatility',
      labelZh: '波动率状态',
      labelEn: 'Volatility Regime',
      state: volState.s,
      stateLabelZh: volState.zh,
      stateLabelEn: volState.en,
      tone: volState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: medRv !== null ? `${medRv.toFixed(1)}% 年化` : '--',
      evidenceZh: `核心 ${rvVals.length} 标的 24h 已实现年化波动率中位数为 ${medRv !== null ? `${medRv.toFixed(1)}%` : '--'}。`,
      evidenceEn: `Median 24h realized annualized vol across ${rvVals.length} core assets: ${medRv !== null ? `${medRv.toFixed(1)}%` : '--'}.`,
    },
    {
      id: 'liquidity',
      labelZh: '流动性状态',
      labelEn: 'Liquidity Regime',
      state: liqState.s,
      stateLabelZh: liqState.zh,
      stateLabelEn: liqState.en,
      tone: liqState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: medSpread !== null ? `${medSpread.toFixed(2)} bps` : '--',
      evidenceZh: `Top 40 永续实时盘口价差中位数 ${medSpread !== null ? `${medSpread.toFixed(2)} bps` : '--'}。`,
      evidenceEn: `Top-40 median live bookTicker spread: ${medSpread !== null ? `${medSpread.toFixed(2)} bps` : '--'}.`,
    },
    {
      id: 'breadth',
      labelZh: '市场广度状态',
      labelEn: 'Market Breadth',
      state: breadthState.s,
      stateLabelZh: breadthState.zh,
      stateLabelEn: breadthState.en,
      tone: breadthState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: `${screener.breadth.advances}涨 / ${screener.breadth.declines}跌`,
      evidenceZh: `中位 24h 涨跌 ${screener.breadth.medianChange24hPct}% ，Top 5 成交集中度 ${screener.breadth.top5TurnoverSharePct}%。`,
      evidenceEn: `Median 24h move ${screener.breadth.medianChange24hPct}%, top-5 volume share ${screener.breadth.top5TurnoverSharePct}%.`,
    },
    {
      id: 'correlation',
      labelZh: '资产关系状态',
      labelEn: 'Correlation Regime',
      state: corrState.s,
      stateLabelZh: corrState.zh,
      stateLabelEn: corrState.en,
      tone: corrState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: avgCorr !== null ? `ρ = ${avgCorr.toFixed(3)}` : '--',
      evidenceZh: net ? `${net.symbols.length} 资产滚动平均相关性 ${net.marketAvgCorr.toFixed(3)}，结构突变边 ${net.breakdownCount} 条。` : '资产网络暂未就绪。',
      evidenceEn: net ? `Rolling mean correlation ${net.marketAvgCorr.toFixed(3)} across ${net.symbols.length} assets (${net.breakdownCount} shift edges).` : 'Asset network unavailable.',
    },
    {
      id: 'derivatives',
      labelZh: '衍生品拥挤状态',
      labelEn: 'Derivatives Crowding',
      state: derivState.s,
      stateLabelZh: derivState.zh,
      stateLabelEn: derivState.en,
      tone: derivState.tone,
      method: 'RULE_STATISTICAL_BASELINE',
      metricValue: medFunding !== null ? `${medFunding > 0 ? '+' : ''}${medFunding.toFixed(1)}%` : '--',
      evidenceZh: `Top 60 下期预计年化资金费中位数 ${medFunding !== null ? `${medFunding.toFixed(1)}%` : '--'}，极端费率标的 ${screener.breadth.extremeFundingCount} 个。`,
      evidenceEn: `Top-60 median estimated annualized funding ${medFunding !== null ? `${medFunding.toFixed(1)}%` : '--'} (${screener.breadth.extremeFundingCount} extreme).`,
    },
  ];

  const buildFactor = (
    id: string,
    nameZh: string,
    nameEn: string,
    category: FactorMonitorItem['category'],
    pool: ScreenerRow[],
    getVal: (r: ScreenerRow) => number | null,
    fmt: (v: number) => string,
    higherIsBetter: boolean,
    definitionZh: string,
    definitionEn: string,
  ): FactorMonitorItem => {
    const valid = pool
      .map(r => ({ r, v: getVal(r) }))
      .filter((x): x is { r: ScreenerRow; v: number } => x.v !== null && Number.isFinite(x.v))
      .sort((a, b) => (higherIsBetter ? b.v - a.v : a.v - b.v));
    const vals = valid.map(x => x.v);
    const medVal = vals.length ? median(vals) : null;
    const spreadVal = vals.length >= 4 ? vals[0] - vals[vals.length - 1] : null;
    return {
      id,
      nameZh,
      nameEn,
      category,
      coverageCount: valid.length,
      totalPool: pool.length,
      medianValue: medVal !== null ? fmt(medVal) : '--',
      dispersion: spreadVal !== null ? fmt(Math.abs(spreadVal)) : '--',
      top3: valid.slice(0, 3).map((x, idx) => ({ symbol: x.r.symbol, value: fmt(x.v), rank: idx + 1 })),
      bottom3: valid.slice(-3).reverse().map((x, idx) => ({ symbol: x.r.symbol, value: fmt(x.v), rank: valid.length - idx })),
      definitionZh,
      definitionEn,
    };
  };

  const factors: FactorMonitorItem[] = [
    buildFactor(
      'momentum_24h',
      'Trend & Momentum (24h 动量)',
      'Trend & Momentum (24h)',
      'RESEARCH_FACTOR',
      quantRows,
      r => r.ret24h,
      v => `${v > 0 ? '+' : ''}${v.toFixed(2)}%`,
      true,
      '核心池 24h 已收盘收益率横截面排序（关联 S2 TSMOM 研究方向，仅观测）。',
      '24h closed-bar return cross-sectional rank across core pool (observation only).',
    ),
    buildFactor(
      'low_volatility',
      'Low Volatility (低波因子)',
      'Low Volatility (24h RV)',
      'RESEARCH_FACTOR',
      quantRows,
      r => r.rvAnnPct,
      v => `${v.toFixed(1)}%`,
      false,
      '24h 年化已实现波动率升序排名，波动率越低排名越靠前（关联 S1 低波研究，仅观测）。',
      'Ascending 24h annualized realized volatility rank (lower vol ranks higher; observation only).',
    ),
    buildFactor(
      'funding_carry',
      'Funding / Carry (下期年化资金费)',
      'Funding / Carry (Est. Ann.)',
      'RESEARCH_FACTOR',
      allRows.slice(0, 60),
      r => r.fundingAnnualizedPct,
      v => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`,
      true,
      'Top 60 合约按实际结算周期恒定外推的下期预计年化资金费率横截面分布（非历史已实现收益）。',
      'Estimated next-settlement annualized funding across top-60 perpetuals using exact settlement intervals.',
    ),
    buildFactor(
      'basis_premium',
      'Basis (标记-指数基差)',
      'Basis (Mark vs Index)',
      'RAW_INDICATOR',
      allRows.slice(0, 60),
      r => r.basisBps,
      v => `${v > 0 ? '+' : ''}${v.toFixed(1)} bp`,
      true,
      '标记价格相对现货指数价格基差（bps），反映永续合约溢价/折价结构。',
      'Mark-vs-index basis in bps measuring perpetual premium/discount.',
    ),
    buildFactor(
      'liquidity_spread',
      'Liquidity (盘口紧密流动性)',
      'Liquidity (Tight Spread)',
      'RAW_INDICATOR',
      allRows.slice(0, 60),
      r => r.spreadBps,
      v => `${v.toFixed(2)} bp`,
      false,
      '实时最优买卖价差升序排名（越窄代表即期执行摩擦越低）。',
      'Ascending live best bid/ask spread in bps (tighter spread ranks higher).',
    ),
  ];

  // Persist regime snapshot & transitions atomically across restarts
  defaultObservationStore.appendRegimeSnapshot(
    {
      ts: now,
      trend: trendState.s,
      volatility: volState.s,
      liquidity: liqState.s,
      breadth: breadthState.s,
      correlation: corrState.s,
      derivatives: derivState.s,
      medianRvAnnPct: medRv !== null ? Number(medRv.toFixed(1)) : null,
      marketAvgCorr: avgCorr,
      breadthRatio: Number((advShare * 100).toFixed(1)),
    },
    30_000,
  );

  const response: MarketRegimeResponse = {
    ts: now,
    status: 'LIVE',
    methodologyNotice:
      '市场状态识别当前采用可解释统计规则基线（RULE_STATISTICAL_BASELINE），不冒充未验证的隐马尔可夫概率模型；因子与异常仅作研究观测，不授予策略或交易权限。',
    dimensions,
    factors,
    history: defaultObservationStore.getRegimeHistory().slice(-96),
    transitions: defaultObservationStore.getRegimeTransitions().slice(0, 40),
    persistence: defaultObservationStore.getPersistenceMeta(),
  };

  regimeCache = { ts: now, data: response };
  return response;
}

/**
 * Point-in-time historical snapshot strictly using closed klines with closeTime <= requestedTs (ZERO look-ahead leakage).
 * Strictly aligns all returned symbols to a common closed bar closeTime and NEVER reports historical replay as 'LIVE'.
 */
export async function computeHistoricalSnapshot(params: {
  timestamp: number;
  interval?: string;
}): Promise<HistoricalSnapshotResponse> {
  const now = Date.now();
  const requestedTs = Math.min(now, Math.max(now - 90 * 24 * 3_600_000, Math.floor(params.timestamp)));
  const interval = params.interval === '4h' || params.interval === '1d' ? params.interval : '1h';
  const barsPerYear = barsPerYearForInterval(interval);
  const lookback24 = interval === '1d' ? 7 : interval === '4h' ? 6 : 24;
  const pitUniverseWarning =
    '当前历史回溯基于固定 12 标的观察子集重建，非 Point-in-Time 历史成分池（data/universe/binance_index20_v1.json 缺失并按 fail-closed 阻断）。不可用于幸存者无偏回测。';

  const symbols = [...DEFAULT_UNIVERSE_SYMBOLS].slice(0, 12);
  const results = await Promise.all(
    symbols.map(async sym => {
      try {
        const bars = await fetchBinanceKlines(sym, interval, 64, requestedTs);
        const closed = bars.filter(b => b.closeTime <= requestedTs);
        return { sym, closed };
      } catch {
        return { sym, closed: [] as RawBinanceKline[] };
      }
    }),
  );

  const valid = results.filter(r => r.closed.length >= 16);
  const droppedSymbols = results.filter(r => r.closed.length < 16).map(r => r.sym);

  if (valid.length === 0) {
    return {
      ts: now,
      requestedTs,
      asOfBarTime: null,
      interval,
      serviceStatus: 'UNAVAILABLE',
      observationMode: 'HISTORICAL_RECONSTRUCTED',
      coverageStatus: 'UNAVAILABLE',
      status: 'UNAVAILABLE',
      universePolicy: 'FIXED_OBSERVE_SUBSET_NON_PIT',
      pitUniverseWarning,
      alignedSymbolCount: 0,
      droppedSymbols: [...symbols],
      reconstructedFromClosedKlines: true,
      noLookaheadGuarantee: '严格限定 closeTime <= 目标回溯时间戳，未找到足够历史已收盘 K 线。',
      unavailableLiveFields: ['实时 L2 订单簿深度', 'BookTicker 买卖价差', '历史实时资金费率/多空比快照'],
      breadth: { advances: 0, declines: 0, medianReturnPct: 0 },
      marketAvgCorr: null,
      medianRvAnnPct: null,
      rows: [],
    };
  }

  // Determine the common closed bar closeTime across all valid symbols so every cross-sectional row aligns to the exact same bar
  const latestCloseTimes = valid.map(v => v.closed[v.closed.length - 1].closeTime);
  const commonAsOfBarTime = Math.min(...latestCloseTimes);

  const rows: HistoricalSnapshotResponse['rows'] = [];
  const alignedBarMaps: Array<Map<number, number>> = [];

  for (const { sym, closed } of valid) {
    const aligned = closed.filter(b => b.closeTime <= commonAsOfBarTime);
    if (aligned.length < 16 || aligned[aligned.length - 1].closeTime !== commonAsOfBarTime) {
      droppedSymbols.push(sym);
      continue;
    }
    const last = aligned[aligned.length - 1];
    const prev1 = aligned[aligned.length - 2]?.close;
    const prev24 = aligned.length > lookback24 ? aligned[aligned.length - 1 - lookback24].close : null;
    const ret1BarPct = prev1 > 0 ? Number((((last.close - prev1) / prev1) * 100).toFixed(2)) : null;
    const ret24BarPct = prev24 && prev24 > 0 ? Number((((last.close - prev24) / prev24) * 100).toFixed(2)) : null;

    const lrs: number[] = [];
    const retByTime = new Map<number, number>();
    for (let i = Math.max(1, aligned.length - 24); i < aligned.length; i++) {
      const r = Math.log(aligned[i].close / aligned[i - 1].close);
      lrs.push(r);
      retByTime.set(aligned[i].closeTime, r);
    }
    alignedBarMaps.push(retByTime);

    const mu = lrs.reduce((s, x) => s + x, 0) / Math.max(1, lrs.length);
    const v = lrs.reduce((s, x) => s + (x - mu) * (x - mu), 0) / Math.max(1, lrs.length - 1);
    const rvAnnPct = Number((Math.sqrt(v * barsPerYear) * 100).toFixed(1));

    rows.push({
      symbol: sym,
      barCloseTime: last.closeTime,
      close: last.close,
      ret1BarPct,
      ret24BarPct,
      rvAnnPct,
      momentumRank: null,
      lowVolRank: null,
    });
  }

  assignPercentileRanks(rows, r => r.ret24BarPct, true, (r, v) => { r.momentumRank = v; });
  assignPercentileRanks(rows, r => r.rvAnnPct, false, (r, v) => { r.lowVolRank = v; });

  // Timestamp-aligned pairwise average correlation across the historical closed returns
  let corrSum = 0;
  let corrCnt = 0;
  for (let i = 0; i < alignedBarMaps.length; i++) {
    for (let j = i + 1; j < alignedBarMaps.length; j++) {
      const a: number[] = [];
      const b: number[] = [];
      for (const [tsKey, valA] of alignedBarMaps[i].entries()) {
        const valB = alignedBarMaps[j].get(tsKey);
        if (valB !== undefined) {
          a.push(valA);
          b.push(valB);
        }
      }
      if (a.length < 10) continue;
      const ma = a.reduce((s, x) => s + x, 0) / a.length;
      const mb = b.reduce((s, x) => s + x, 0) / b.length;
      let cov = 0;
      let va = 0;
      let vb = 0;
      for (let k = 0; k < a.length; k++) {
        const da = a[k] - ma;
        const db = b[k] - mb;
        cov += da * db;
        va += da * da;
        vb += db * db;
      }
      const denom = Math.sqrt(va * vb);
      if (denom > 1e-12) {
        corrSum += cov / denom;
        corrCnt++;
      }
    }
  }

  const rets24 = rows.map(r => r.ret24BarPct).filter((x): x is number => x !== null);
  const rvs = rows.map(r => r.rvAnnPct).filter((x): x is number => x !== null);

  return {
    ts: now,
    requestedTs,
    asOfBarTime: rows.length > 0 ? commonAsOfBarTime : null,
    interval,
    serviceStatus: rows.length > 0 ? 'OK' : 'UNAVAILABLE',
    observationMode: 'HISTORICAL_RECONSTRUCTED',
    coverageStatus: rows.length > 0 ? 'PARTIAL_CLOSED_BARS_ONLY' : 'UNAVAILABLE',
    status: rows.length > 0 ? 'HISTORICAL_RECONSTRUCTED' : 'UNAVAILABLE',
    universePolicy: 'FIXED_OBSERVE_SUBSET_NON_PIT',
    pitUniverseWarning,
    alignedSymbolCount: rows.length,
    droppedSymbols,
    reconstructedFromClosedKlines: true,
    noLookaheadGuarantee: `严格使用 closeTime ≤ ${new Date(commonAsOfBarTime).toISOString()} 的统一对齐已收盘 ${interval} K 线重建历史时点截面，零未来数据泄漏。`,
    unavailableLiveFields: [
      '历史时刻 L2 订单簿深度快照（离线取证请使用 .jsonl 盘口回放）',
      '历史时刻实时买卖价差',
      '历史时刻 OI 与多空比截面',
    ],
    breadth: {
      advances: rets24.filter(x => x > 0).length,
      declines: rets24.filter(x => x < 0).length,
      medianReturnPct: rets24.length ? Number(median(rets24).toFixed(2)) : 0,
    },
    marketAvgCorr: corrCnt > 0 ? Number((corrSum / corrCnt).toFixed(3)) : null,
    medianRvAnnPct: rvs.length ? Number(median(rvs).toFixed(1)) : null,
    rows,
  };
}
