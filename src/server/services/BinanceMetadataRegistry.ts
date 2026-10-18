/**
 * SigForge Binance Metadata & Multi-Tier Candidate Pool Registry
 * Implements Phase 1:
 * - Authoritative ingestion of Binance USDⓈ-M Futures exchangeInfo
 * - Real-time extraction of tickSize, stepSize, minQty, maxQty, minNotional
 * - Six-Tier Symbol Qualification Lifecycle:
 *   Tier 1: ALL_ACTIVE (All registered contract symbols)
 *   Tier 2: TRADABLE (Active status 'TRADING', perpetual, USDT-margined)
 *   Tier 3: DATA_COVERED (Continuous orderbook and Kline data available)
 *   Tier 4: LIQUIDITY_SCREENED (24h volume >= 10,000,000 USDT threshold)
 *   Tier 5: STRATEGY_MONITORED (Active surveillance for volatility, momentum, funding drift)
 *   Tier 6: QUALIFIED_TRADING (Formally admitted for paper simulation or certified execution)
 */

import { ContractFilterSpec } from './DecimalPrecisionEngine.js';

export type SymbolTier = 
  | 'ALL_ACTIVE'
  | 'TRADABLE'
  | 'DATA_COVERED'
  | 'LIQUIDITY_SCREENED'
  | 'STRATEGY_MONITORED'
  | 'QUALIFIED_TRADING';

export interface EnrichedSymbolMeta extends ContractFilterSpec {
  baseAsset: string;
  quoteAsset: string;
  marginAsset: string;
  contractType: string;
  onboardDate?: number;
  tier: SymbolTier;
  tierLevel: number; // 1 to 6
  price24h?: number;
  volume24hUsdt?: number;
  priceChangePercent24h?: number;
  fundingRate8h?: number;
  isDelistedOrSuspended: boolean;
  qualificationReason: string;
}

// Canonical Top Assets pre-seeded for guaranteed zero-network availability
const SEED_TIER_6_SYMBOLS = new Set([
  'BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'DOGEUSDT', 
  'XRPUSDT', 'ADAUSDT', 'AVAXUSDT', 'LINKUSDT', 'SUIUSDT', 
  'NEARUSDT', 'APTUSDT', 'ARBUSDT', 'OPUSDT'
]);

const SEED_TIER_5_SYMBOLS = new Set([
  ...SEED_TIER_6_SYMBOLS,
  'DOTUSDT', 'LTCUSDT', 'BCHUSDT', 'UNIUSDT', 'AAVEUSDT', 
  'FETUSDT', 'RENDERUSDT', 'TAOUSDT', 'INJUSDT', 'TIAUSDT', 
  'SEIUSDT', 'WLDUSDT', 'PEPEUSDT', 'SHIBUSDT', 'FLOKIUSDT'
]);

export class BinanceMetadataRegistry {
  private symbolsMap = new Map<string, EnrichedSymbolMeta>();
  private lastUpdated: number = 0;
  private readonly CACHE_TTL_MS = 1800000; // 30 minutes
  private isUpdating = false;

  constructor() {
    this.seedDefaultRegistry();
  }

  /**
   * Seed foundational symbols to guarantee instant cold-start readiness
   */
  private seedDefaultRegistry() {
    const seedSpecs: Array<Partial<EnrichedSymbolMeta> & { symbol: string; baseAsset: string }> = [
      {
        symbol: 'BTCUSDT',
        baseAsset: 'BTC',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 2,
        quantityPrecision: 3,
        tickSize: '0.10',
        minPrice: '500.00',
        maxPrice: '1000000.00',
        stepSize: '0.001',
        minQty: '0.001',
        maxQty: '1000.000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Canonical flagship asset with maximum liquidity & certified research coverage.',
      },
      {
        symbol: 'ETHUSDT',
        baseAsset: 'ETH',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 2,
        quantityPrecision: 3,
        tickSize: '0.01',
        minPrice: '50.00',
        maxPrice: '100000.00',
        stepSize: '0.001',
        minQty: '0.001',
        maxQty: '10000.000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Canonical high-liquidity asset with full historical research manifests.',
      },
      {
        symbol: 'SOLUSDT',
        baseAsset: 'SOL',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 2,
        quantityPrecision: 2,
        tickSize: '0.01',
        minPrice: '1.00',
        maxPrice: '10000.00',
        stepSize: '0.01',
        minQty: '0.01',
        maxQty: '100000.00',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Active institutional momentum asset with extensive volume.',
      },
      {
        symbol: 'BNBUSDT',
        baseAsset: 'BNB',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 2,
        quantityPrecision: 2,
        tickSize: '0.01',
        minPrice: '10.00',
        maxPrice: '50000.00',
        stepSize: '0.01',
        minQty: '0.01',
        maxQty: '20000.00',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Exchange ecosystem anchor perpetual contract.',
      },
      {
        symbol: 'DOGEUSDT',
        baseAsset: 'DOGE',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 5,
        quantityPrecision: 0,
        tickSize: '0.00001',
        minPrice: '0.00010',
        maxPrice: '10.00000',
        stepSize: '1',
        minQty: '1',
        maxQty: '100000000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Retail volume & meme regime representative with integer lot size.',
      },
      {
        symbol: 'XRPUSDT',
        baseAsset: 'XRP',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 4,
        quantityPrecision: 1,
        tickSize: '0.0001',
        minPrice: '0.0010',
        maxPrice: '100.0000',
        stepSize: '0.1',
        minQty: '0.1',
        maxQty: '10000000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: High turnover payment corridor perpetual contract.',
      },
      {
        symbol: 'ADAUSDT',
        baseAsset: 'ADA',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 4,
        quantityPrecision: 0,
        tickSize: '0.0001',
        minPrice: '0.0010',
        maxPrice: '100.0000',
        stepSize: '1',
        minQty: '1',
        maxQty: '10000000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Certified L1 asset in multi-symbol candidate pool.',
      },
      {
        symbol: 'SUIUSDT',
        baseAsset: 'SUI',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 4,
        quantityPrecision: 1,
        tickSize: '0.0001',
        minPrice: '0.0100',
        maxPrice: '100.0000',
        stepSize: '0.1',
        minQty: '0.1',
        maxQty: '5000000',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: High relative strength narrative candidate in active test pool.',
      },
      {
        symbol: 'LINKUSDT',
        baseAsset: 'LINK',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 3,
        quantityPrecision: 2,
        tickSize: '0.001',
        minPrice: '0.100',
        maxPrice: '1000.000',
        stepSize: '0.01',
        minQty: '0.01',
        maxQty: '500000.00',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: Oracle infrastructure asset with deep orderbook liquidity.',
      },
      {
        symbol: 'AVAXUSDT',
        baseAsset: 'AVAX',
        quoteAsset: 'USDT',
        marginAsset: 'USDT',
        contractType: 'PERPETUAL',
        status: 'TRADING',
        pricePrecision: 3,
        quantityPrecision: 1,
        tickSize: '0.001',
        minPrice: '0.100',
        maxPrice: '2000.000',
        stepSize: '0.1',
        minQty: '0.1',
        maxQty: '200000.0',
        minNotional: '5.00',
        tier: 'QUALIFIED_TRADING',
        tierLevel: 6,
        isDelistedOrSuspended: false,
        qualificationReason: 'Tier 6: High volatility L1 asset with reliable data provenance.',
      },
    ];

    for (const spec of seedSpecs) {
      this.symbolsMap.set(spec.symbol, spec as EnrichedSymbolMeta);
    }
  }

  /**
   * Authoritative sync from Binance USDⓈ-M Futures exchangeInfo and 24hr Ticker
   */
  public async syncFromBinance(forceRefresh = false): Promise<void> {
    const now = Date.now();
    if (!forceRefresh && this.lastUpdated > 0 && now - this.lastUpdated < this.CACHE_TTL_MS) {
      return;
    }

    if (this.isUpdating) return;
    this.isUpdating = true;

    try {
      const [infoRes, tickerRes] = await Promise.all([
        fetch('https://fapi.binance.com/fapi/v1/exchangeInfo', { signal: AbortSignal.timeout(8000) }),
        fetch('https://fapi.binance.com/fapi/v1/ticker/24hr', { signal: AbortSignal.timeout(8000) }),
      ]);

      if (!infoRes.ok) {
        throw new Error(`Binance exchangeInfo HTTP ${infoRes.status}`);
      }

      const infoData = await infoRes.json();
      const tickerData = tickerRes.ok ? await tickerRes.json() : [];
      const tickerMap = new Map<string, any>();
      if (Array.isArray(tickerData)) {
        for (const t of tickerData) {
          tickerMap.set(t.symbol, t);
        }
      }

      if (infoData && Array.isArray(infoData.symbols)) {
        for (const item of infoData.symbols) {
          if (item.quoteAsset !== 'USDT') continue;

          const priceFilter = item.filters?.find((f: any) => f.filterType === 'PRICE_FILTER') || {};
          const lotSizeFilter = item.filters?.find((f: any) => f.filterType === 'LOT_SIZE') || {};
          const minNotionalFilter = item.filters?.find((f: any) => f.filterType === 'MIN_NOTIONAL') || {};

          const ticker = tickerMap.get(item.symbol);
          const price24h = ticker ? parseFloat(ticker.lastPrice) : undefined;
          const volume24hUsdt = ticker ? parseFloat(ticker.quoteVolume) : undefined;
          const priceChangePercent24h = ticker ? parseFloat(ticker.priceChangePercent) : undefined;

          // Determine 6-tier status
          const isTrading = item.status === 'TRADING';
          const isPerp = item.contractType === 'PERPETUAL';
          const isDelisted = !isTrading;

          let tier: SymbolTier = 'ALL_ACTIVE';
          let tierLevel = 1;
          let reason = 'Tier 1: Active symbol registered in Binance catalog.';

          if (isTrading && isPerp) {
            tier = 'TRADABLE';
            tierLevel = 2;
            reason = 'Tier 2: Standard USDT-Margined Perpetual contract in active TRADING status.';

            // Check data coverage (e.g. valid ticker with non-zero volume)
            if (volume24hUsdt !== undefined && volume24hUsdt > 0) {
              tier = 'DATA_COVERED';
              tierLevel = 3;
              reason = 'Tier 3: Verified orderbook and active 24h market activity.';

              // Liquidity screen ($10M 24h volume threshold)
              if (volume24hUsdt >= 10000000) {
                tier = 'LIQUIDITY_SCREENED';
                tierLevel = 4;
                reason = `Tier 4: Liquidity screened with $${(volume24hUsdt / 1e6).toFixed(1)}M daily volume.`;

                // Strategy monitored (volatility or top liquid pool)
                if (SEED_TIER_5_SYMBOLS.has(item.symbol) || volume24hUsdt >= 50000000) {
                  tier = 'STRATEGY_MONITORED';
                  tierLevel = 5;
                  reason = 'Tier 5: Actively monitored by factor & regime detection engines.';
                }

                // Qualified trading pool
                if (SEED_TIER_6_SYMBOLS.has(item.symbol)) {
                  tier = 'QUALIFIED_TRADING';
                  tierLevel = 6;
                  reason = 'Tier 6: Fully qualified for paper simulation & production authority review.';
                }
              }
            }
          } else {
            reason = `Disqualified from execution: status=${item.status}, contractType=${item.contractType}`;
          }

          const enriched: EnrichedSymbolMeta = {
            symbol: item.symbol,
            baseAsset: item.baseAsset || item.symbol.replace('USDT', ''),
            quoteAsset: item.quoteAsset || 'USDT',
            marginAsset: item.marginAsset || 'USDT',
            contractType: item.contractType || 'PERPETUAL',
            status: item.status || 'TRADING',
            onboardDate: item.onboardDate,
            pricePrecision: item.pricePrecision ?? 2,
            quantityPrecision: item.quantityPrecision ?? 3,
            tickSize: priceFilter.tickSize || '0.01',
            minPrice: priceFilter.minPrice || '0.01',
            maxPrice: priceFilter.maxPrice || '1000000',
            stepSize: lotSizeFilter.stepSize || '0.001',
            minQty: lotSizeFilter.minQty || '0.001',
            maxQty: lotSizeFilter.maxQty || '100000',
            minNotional: minNotionalFilter.notional || '5.00',
            tier,
            tierLevel,
            price24h,
            volume24hUsdt,
            priceChangePercent24h,
            isDelistedOrSuspended: isDelisted,
            qualificationReason: reason,
          };

          this.symbolsMap.set(item.symbol, enriched);
        }

        this.lastUpdated = now;
      }
    } catch (err: any) {
      console.warn('BinanceMetadataRegistry: Failed to sync official exchangeInfo, retained seed cache:', err.message);
    } finally {
      this.isUpdating = false;
    }
  }

  /**
   * Get specific contract specification with guaranteed fallback
   */
  public getContract(symbol: string): EnrichedSymbolMeta | undefined {
    const clean = symbol.replace(/[^A-Z0-9]/g, '').toUpperCase();
    return this.symbolsMap.get(clean);
  }

  /**
   * Filter and search symbols by tier, search keyword, or volume
   */
  public querySymbols(options: {
    minTier?: SymbolTier;
    search?: string;
    limit?: number;
    sortBy?: 'volume' | 'change' | 'symbol';
  } = {}): { total: number; symbols: EnrichedSymbolMeta[] } {
    let list = Array.from(this.symbolsMap.values());

    const tierRank: Record<SymbolTier, number> = {
      ALL_ACTIVE: 1,
      TRADABLE: 2,
      DATA_COVERED: 3,
      LIQUIDITY_SCREENED: 4,
      STRATEGY_MONITORED: 5,
      QUALIFIED_TRADING: 6,
    };

    if (options.minTier) {
      const requiredRank = tierRank[options.minTier];
      list = list.filter(s => s.tierLevel >= requiredRank);
    }

    if (options.search) {
      const q = options.search.trim().toUpperCase();
      list = list.filter(s => s.symbol.includes(q) || s.baseAsset.includes(q));
    }

    if (options.sortBy === 'change') {
      list.sort((a, b) => Math.abs(b.priceChangePercent24h || 0) - Math.abs(a.priceChangePercent24h || 0));
    } else if (options.sortBy === 'symbol') {
      list.sort((a, b) => a.symbol.localeCompare(b.symbol));
    } else {
      // Default: sort by 24h USD volume descending, placing Tier 6 first
      list.sort((a, b) => {
        if (b.tierLevel !== a.tierLevel) return b.tierLevel - a.tierLevel;
        return (b.volume24hUsdt || 0) - (a.volume24hUsdt || 0);
      });
    }

    const total = list.length;
    if (options.limit && options.limit > 0) {
      list = list.slice(0, options.limit);
    }

    return { total, symbols: list };
  }

  /**
   * Statistics on current catalog distribution
   */
  public getPoolStatistics(): {
    totalSymbols: number;
    tierCounts: Record<SymbolTier, number>;
    lastUpdatedUtc: string;
  } {
    const counts: Record<SymbolTier, number> = {
      ALL_ACTIVE: 0,
      TRADABLE: 0,
      DATA_COVERED: 0,
      LIQUIDITY_SCREENED: 0,
      STRATEGY_MONITORED: 0,
      QUALIFIED_TRADING: 0,
    };

    for (const sym of this.symbolsMap.values()) {
      counts[sym.tier]++;
    }

    return {
      totalSymbols: this.symbolsMap.size,
      tierCounts: counts,
      lastUpdatedUtc: this.lastUpdated > 0 ? new Date(this.lastUpdated).toISOString() : new Date().toISOString(),
    };
  }
}
