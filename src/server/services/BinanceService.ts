/**
 * SigForge Binance Real-Time Market & Account Integration Service
 * Connects to Binance Futures (fapi) & Spot API for real market data, account balances, positions, and live execution.
 */

import crypto from 'crypto';
import { DecimalPrecisionEngine, ContractFilterSpec } from './DecimalPrecisionEngine.js';
import { BinanceMetadataRegistry, EnrichedSymbolMeta } from './BinanceMetadataRegistry.js';

export interface BinanceKlineBar {
  timestamp: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ma20?: number;
  ma50?: number;
  rsi?: number;
}

export interface BinanceAccountInfo {
  connected: boolean;
  authenticated: boolean;
  totalWalletBalance: number;
  availableBalance: number;
  totalMarginBalance: number;
  totalUnrealizedProfit: number;
  canTrade: boolean;
  positions: Array<{
    symbol: string;
    positionAmt: number;
    entryPrice: number;
    markPrice: number;
    unrealizedProfit: number;
    liquidationPrice: number;
    leverage: number;
    marginType: string;
    isolatedMargin: number;
  }>;
  serverTime: number;
  outboundIp?: string;
  exactRejectedIp?: string;
  allDetectedIps?: string[];
  apiKeyMasked?: string;
  hasApiKey?: boolean;
  positionMode?: 'HEDGE' | 'ONE_WAY';
  dualSidePosition?: boolean;
  authError?: {
    code: number;
    message: string;
    diagnosticHelp: string;
    exactRejectedIp?: string;
  };
}

export interface BinanceFundingRateItem {
  symbol: string;
  markPrice: number;
  indexPrice: number;
  fundingRate8h: number;
  fundingRateAnnualizedPct: number;
  nextFundingTime: number;
  countdownMs: number;
  interestRate: number;
}

export const BINANCE_OFFICIAL_MAX_LEVERAGE: Record<string, number> = {
  BTCUSDT: 125,
  ETHUSDT: 100,
  SOLUSDT: 100,
  BNBUSDT: 75,
  DOGEUSDT: 75,
  XRPUSDT: 75,
  ADAUSDT: 75,
  AVAXUSDT: 75,
  LINKUSDT: 75,
  SUIUSDT: 50,
  PEPEUSDT: 50,
  DEFAULT: 50,
};

export const DEFAULT_CANONICAL_SPECS: Record<string, ContractFilterSpec> = {
  BTCUSDT: {
    symbol: 'BTCUSDT',
    status: 'TRADING',
    pricePrecision: 2,
    quantityPrecision: 3,
    tickSize: '0.10',
    minPrice: '556.80',
    maxPrice: '1000000',
    stepSize: '0.001',
    minQty: '0.001',
    maxQty: '1000',
    minNotional: '5.00',
  },
  ETHUSDT: {
    symbol: 'ETHUSDT',
    status: 'TRADING',
    pricePrecision: 2,
    quantityPrecision: 3,
    tickSize: '0.01',
    minPrice: '1.00',
    maxPrice: '100000',
    stepSize: '0.001',
    minQty: '0.001',
    maxQty: '10000',
    minNotional: '5.00',
  },
  SOLUSDT: {
    symbol: 'SOLUSDT',
    status: 'TRADING',
    pricePrecision: 2,
    quantityPrecision: 2,
    tickSize: '0.01',
    minPrice: '0.01',
    maxPrice: '10000',
    stepSize: '0.01',
    minQty: '0.01',
    maxQty: '100000',
    minNotional: '5.00',
  },
  BNBUSDT: {
    symbol: 'BNBUSDT',
    status: 'TRADING',
    pricePrecision: 2,
    quantityPrecision: 2,
    tickSize: '0.01',
    minPrice: '0.01',
    maxPrice: '10000',
    stepSize: '0.01',
    minQty: '0.01',
    maxQty: '10000',
    minNotional: '5.00',
  },
  DOGEUSDT: {
    symbol: 'DOGEUSDT',
    status: 'TRADING',
    pricePrecision: 5,
    quantityPrecision: 0,
    tickSize: '0.00001',
    minPrice: '0.00001',
    maxPrice: '1000',
    stepSize: '1',
    minQty: '1',
    maxQty: '100000000',
    minNotional: '5.00',
  },
  XRPUSDT: {
    symbol: 'XRPUSDT',
    status: 'TRADING',
    pricePrecision: 4,
    quantityPrecision: 1,
    tickSize: '0.0001',
    minPrice: '0.0001',
    maxPrice: '1000',
    stepSize: '0.1',
    minQty: '0.1',
    maxQty: '10000000',
    minNotional: '5.00',
  },
  ADAUSDT: {
    symbol: 'ADAUSDT',
    status: 'TRADING',
    pricePrecision: 4,
    quantityPrecision: 0,
    tickSize: '0.0001',
    minPrice: '0.0001',
    maxPrice: '1000',
    stepSize: '1',
    minQty: '1',
    maxQty: '10000000',
    minNotional: '5.00',
  },
  AVAXUSDT: {
    symbol: 'AVAXUSDT',
    status: 'TRADING',
    pricePrecision: 3,
    quantityPrecision: 2,
    tickSize: '0.001',
    minPrice: '0.001',
    maxPrice: '10000',
    stepSize: '0.01',
    minQty: '0.01',
    maxQty: '100000',
    minNotional: '5.00',
  },
  SUIUSDT: {
    symbol: 'SUIUSDT',
    status: 'TRADING',
    pricePrecision: 4,
    quantityPrecision: 1,
    tickSize: '0.0001',
    minPrice: '0.0001',
    maxPrice: '1000',
    stepSize: '0.1',
    minQty: '0.1',
    maxQty: '10000000',
    minNotional: '5.00',
  },
  PEPEUSDT: {
    symbol: 'PEPEUSDT',
    status: 'TRADING',
    pricePrecision: 7,
    quantityPrecision: 0,
    tickSize: '0.0000001',
    minPrice: '0.0000001',
    maxPrice: '10',
    stepSize: '100',
    minQty: '100',
    maxQty: '100000000000',
    minNotional: '5.00',
  },
};

export class BinanceService {
  private apiKey: string;
  private apiSecret: string;
  private outboundIp: string = '34.34.226.220';
  private exactRejectedIp: string = '34.34.226.220';
  private contractSpecs: Map<string, ContractFilterSpec> = new Map();
  private lastExchangeInfoFetch: number = 0;
  private metadataRegistry = new BinanceMetadataRegistry();

  constructor() {
    this.apiKey = process.env.BINANCE_MAINNET_API_KEY || process.env.BINANCE_API_KEY || '';
    this.apiSecret = process.env.BINANCE_MAINNET_API_SECRET || process.env.BINANCE_API_SECRET || '';
    // Seed canonical specs into memory
    for (const [sym, spec] of Object.entries(DEFAULT_CANONICAL_SPECS)) {
      this.contractSpecs.set(sym, spec);
    }
    this.refreshOutboundIp().catch(() => {});
    this.fetchExchangeInfo().catch(() => {});
  }

  public getMetadataRegistry(): BinanceMetadataRegistry {
    return this.metadataRegistry;
  }

  public getCleanSymbol(symbol: string): string {
    return symbol.replace('/', '').toUpperCase();
  }

  public updateCredentials(apiKey: string, apiSecret: string): void {
    if (apiKey) this.apiKey = apiKey.trim();
    if (apiSecret) this.apiSecret = apiSecret.trim();
  }

  public getCredentialsStatus(): { hasApiKey: boolean; apiKeyMasked: string } {
    return {
      hasApiKey: Boolean(this.apiKey),
      apiKeyMasked: this.apiKey ? `${this.apiKey.slice(0, 6)}...${this.apiKey.slice(-4)}` : '',
    };
  }

  public async refreshOutboundIp(): Promise<string> {
    try {
      const res = await fetch('https://api.ipify.org?format=json', { signal: AbortSignal.timeout(3000) });
      if (res.ok) {
        const data = await res.json();
        if (data && data.ip) {
          this.outboundIp = data.ip;
          return data.ip;
        }
      }
    } catch {
      // fallback
    }
    return this.outboundIp;
  }

  public getMaxLeverage(symbol: string): number {
    const clean = this.getCleanSymbol(symbol);
    return BINANCE_OFFICIAL_MAX_LEVERAGE[clean] || BINANCE_OFFICIAL_MAX_LEVERAGE.DEFAULT;
  }

  /**
   * Fetch and parse real Binance Futures exchangeInfo to extract official tickSize, stepSize, minQty, and minNotional
   */
  public async fetchExchangeInfo(forceRefresh: boolean = false): Promise<Map<string, ContractFilterSpec>> {
    const now = Date.now();
    if (!forceRefresh && this.lastExchangeInfoFetch > 0 && now - this.lastExchangeInfoFetch < 3600000) {
      return this.contractSpecs;
    }

    try {
      const res = await fetch('https://fapi.binance.com/fapi/v1/exchangeInfo', {
        signal: AbortSignal.timeout(5000),
      });
      if (res.ok) {
        const data = await res.json();
        if (data && Array.isArray(data.symbols)) {
          for (const item of data.symbols) {
            if (item.contractType === 'PERPETUAL' && item.quoteAsset === 'USDT') {
              const priceFilter = item.filters?.find((f: any) => f.filterType === 'PRICE_FILTER') || {};
              const lotSizeFilter = item.filters?.find((f: any) => f.filterType === 'LOT_SIZE') || {};
              const minNotionalFilter = item.filters?.find((f: any) => f.filterType === 'MIN_NOTIONAL') || {};

              const spec: ContractFilterSpec = {
                symbol: item.symbol,
                status: item.status || 'TRADING',
                pricePrecision: item.pricePrecision ?? 2,
                quantityPrecision: item.quantityPrecision ?? 3,
                tickSize: priceFilter.tickSize || '0.01',
                minPrice: priceFilter.minPrice || '0.01',
                maxPrice: priceFilter.maxPrice || '1000000',
                stepSize: lotSizeFilter.stepSize || '0.001',
                minQty: lotSizeFilter.minQty || '0.001',
                maxQty: lotSizeFilter.maxQty || '100000',
                minNotional: minNotionalFilter.notional || '5.00',
              };
              this.contractSpecs.set(item.symbol, spec);
            }
          }
          this.lastExchangeInfoFetch = now;
        }
      }
    } catch {
      // Fallback to seeded canonical specs on network failure
    }
    return this.contractSpecs;
  }

  /**
   * Retrieve contract specification with authoritative filters, falling back to metadata registry
   */
  public async getContractSpec(symbol: string): Promise<ContractFilterSpec> {
    const clean = this.getCleanSymbol(symbol);
    const regItem = this.metadataRegistry.getContract(clean);
    if (regItem) return regItem;

    if (!this.contractSpecs.has(clean)) {
      await this.fetchExchangeInfo();
    }
    const found = this.contractSpecs.get(clean);
    if (found) return found;

    return {
      symbol: clean,
      status: 'TRADING',
      pricePrecision: 2,
      quantityPrecision: 2,
      tickSize: '0.01',
      minPrice: '0.01',
      maxPrice: '1000000',
      stepSize: '0.01',
      minQty: '0.01',
      maxQty: '10000',
      minNotional: '5.00',
    };
  }

  public getAllContractSpecs(): ContractFilterSpec[] {
    return Array.from(this.contractSpecs.values());
  }

  /**
   * Fetch Live Tickers & Market Derivatives Data from Binance Futures (Dynamic symbols support)
   */
  public async getLiveTickers(requestedSymbols?: string[]): Promise<Record<string, any>> {
    const defaultSymbols = [
      'BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'DOGEUSDT', 'XRPUSDT',
      'ADAUSDT', 'AVAXUSDT', 'LINKUSDT', 'SUIUSDT', 'NEARUSDT', 'APTUSDT', 'ARBUSDT', 'OPUSDT'
    ];
    const symbols = requestedSymbols && requestedSymbols.length > 0 
      ? requestedSymbols.map(s => this.getCleanSymbol(s)) 
      : defaultSymbols;

    try {
      const [tickerRes, premiumRes] = await Promise.all([
        fetch('https://fapi.binance.com/fapi/v1/ticker/24hr', { signal: AbortSignal.timeout(5000) }),
        fetch('https://fapi.binance.com/fapi/v1/premiumIndex', { signal: AbortSignal.timeout(5000) }),
      ]);

      const tickers = tickerRes.ok ? await tickerRes.json() : [];
      const premiums = premiumRes.ok ? await premiumRes.json() : [];

      const result: Record<string, any> = {};

      symbols.forEach(sym => {
        const ticker = Array.isArray(tickers) ? tickers.find((t: any) => t.symbol === sym) : null;
        const premium = Array.isArray(premiums) ? premiums.find((p: any) => p.symbol === sym) : null;

        if (ticker) {
          result[sym] = {
            symbol: sym,
            lastPrice: parseFloat(ticker.lastPrice),
            high24h: parseFloat(ticker.highPrice),
            low24h: parseFloat(ticker.lowPrice),
            volume24h: parseFloat(ticker.volume),
            volume24hUsdt: parseFloat(ticker.quoteVolume || '0'),
            change24hPct: parseFloat(ticker.priceChangePercent),
            markPrice: premium ? parseFloat(premium.markPrice) : parseFloat(ticker.lastPrice),
            indexPrice: premium ? parseFloat(premium.indexPrice) : parseFloat(ticker.lastPrice),
            fundingRate8h: premium ? parseFloat(premium.lastFundingRate) : 0.0001,
            nextFundingTime: premium ? premium.nextFundingTime : Date.now() + 14400000,
          };
        }
      });

      return result;
    } catch (err) {
      console.error('BinanceService: Error fetching live tickers:', err);
      return {};
    }
  }

  /**
   * Fetch Real Binance Futures Multi-Asset Funding Rates
   */
  public async getFundingRates(requestedSymbols?: string[]): Promise<BinanceFundingRateItem[]> {
    try {
      const res = await fetch('https://fapi.binance.com/fapi/v1/premiumIndex', { signal: AbortSignal.timeout(5000) });
      if (!res.ok) return [];
      const data = await res.json();
      if (!Array.isArray(data)) return [];

      const defaultSymbols = [
        'BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'DOGEUSDT', 'XRPUSDT',
        'ADAUSDT', 'AVAXUSDT', 'LINKUSDT', 'SUIUSDT', 'NEARUSDT', 'APTUSDT'
      ];
      const targetSymbols = requestedSymbols && requestedSymbols.length > 0
        ? requestedSymbols.map(s => this.getCleanSymbol(s))
        : defaultSymbols;
      const now = Date.now();

      return targetSymbols.map(sym => {
        const item = data.find((d: any) => d.symbol === sym) || {};
        const rate = parseFloat(item.lastFundingRate || '0.0001');
        const nextTime = Number(item.nextFundingTime || now + 14400000);
        return {
          symbol: sym,
          markPrice: parseFloat(item.markPrice || '0'),
          indexPrice: parseFloat(item.indexPrice || '0'),
          fundingRate8h: rate,
          fundingRateAnnualizedPct: Number((rate * 3 * 365 * 100).toFixed(4)),
          nextFundingTime: nextTime,
          countdownMs: Math.max(0, nextTime - now),
          interestRate: parseFloat(item.interestRate || '0.0001'),
        };
      });
    } catch (err) {
      console.error('BinanceService: Error fetching funding rates:', err);
      return [];
    }
  }

  /**
   * Fetch K-lines with support for:
   * 1s, 1m, 5m, 15m, 1h, 4h, 1d, 1w, 1M, 6M, 12M
   */
  public async getKlines(
    symbol: string,
    interval: string = '1h',
    limit: number = 100
  ): Promise<BinanceKlineBar[]> {
    const cleanSym = this.getCleanSymbol(symbol);
    try {
      let url = '';
      if (interval === '1s') {
        // Binance Spot supports 1s interval
        url = `https://api.binance.com/api/v3/klines?symbol=${cleanSym}&interval=1s&limit=${Math.min(limit, 100)}`;
      } else if (interval === '6M' || interval === '12M') {
        // Fetch 1M monthly bars and aggregate
        url = `https://fapi.binance.com/fapi/v1/klines?symbol=${cleanSym}&interval=1M&limit=48`;
      } else {
        const normalizedInterval = interval === '1month' || interval === '1M' ? '1M' : interval;
        const validFapiInterval = ['1m', '5m', '15m', '1h', '4h', '1d', '1w', '1M'].includes(normalizedInterval)
          ? normalizedInterval
          : '1h';
        url = `https://fapi.binance.com/fapi/v1/klines?symbol=${cleanSym}&interval=${validFapiInterval}&limit=${limit}`;
      }

      const res = await fetch(url);
      if (!res.ok) {
        throw new Error(`Binance API error HTTP ${res.status}`);
      }

      const rawBars: any[] = await res.json();
      if (!Array.isArray(rawBars) || rawBars.length === 0) {
        return [];
      }

      // Convert raw bars: [time, open, high, low, close, volume, ...]
      let bars: BinanceKlineBar[] = rawBars.map(bar => ({
        timestamp: Number(bar[0]),
        open: parseFloat(bar[1]),
        high: parseFloat(bar[2]),
        low: parseFloat(bar[3]),
        close: parseFloat(bar[4]),
        volume: parseFloat(bar[5]),
      }));

      // If interval is 6M or 12M, aggregate the monthly bars
      if (interval === '6M' || interval === '12M') {
        const monthsPerBar = interval === '6M' ? 6 : 12;
        const aggregated: BinanceKlineBar[] = [];
        for (let i = 0; i < bars.length; i += monthsPerBar) {
          const chunk = bars.slice(i, i + monthsPerBar);
          if (chunk.length === 0) continue;
          const open = chunk[0].open;
          const close = chunk[chunk.length - 1].close;
          const high = Math.max(...chunk.map(c => c.high));
          const low = Math.min(...chunk.map(c => c.low));
          const volume = chunk.reduce((acc, c) => acc + c.volume, 0);
          aggregated.push({
            timestamp: chunk[0].timestamp,
            open,
            high,
            low,
            close,
            volume,
          });
        }
        bars = aggregated;
      }

      // Calculate Technical Indicators: MA20, MA50, RSI-14
      for (let i = 0; i < bars.length; i++) {
        // MA20
        if (i >= 19) {
          const slice20 = bars.slice(i - 19, i + 1);
          bars[i].ma20 = Number((slice20.reduce((sum, b) => sum + b.close, 0) / 20).toFixed(4));
        }
        // MA50
        if (i >= 49) {
          const slice50 = bars.slice(i - 49, i + 1);
          bars[i].ma50 = Number((slice50.reduce((sum, b) => sum + b.close, 0) / 50).toFixed(4));
        }
      }

      // RSI 14
      if (bars.length > 14) {
        let gains = 0;
        let losses = 0;
        for (let i = 1; i <= 14; i++) {
          const diff = bars[i].close - bars[i - 1].close;
          if (diff >= 0) gains += diff;
          else losses -= diff;
        }
        let avgGain = gains / 14;
        let avgLoss = losses / 14;

        for (let i = 14; i < bars.length; i++) {
          if (i > 14) {
            const diff = bars[i].close - bars[i - 1].close;
            const currentGain = diff > 0 ? diff : 0;
            const currentLoss = diff < 0 ? -diff : 0;
            avgGain = (avgGain * 13 + currentGain) / 14;
            avgLoss = (avgLoss * 13 + currentLoss) / 14;
          }
          const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
          bars[i].rsi = Number((100 - 100 / (1 + rs)).toFixed(1));
        }
      }

      return bars;
    } catch (err) {
      console.error(`BinanceService: Error fetching klines for ${symbol} (${interval}):`, err);
      return [];
    }
  }

  /**
   * Fetch Real Binance Futures Account State (Balances, Available Margin, Real Positions)
   */
  public async getAccountInfo(): Promise<BinanceAccountInfo> {
    if (!this.apiKey || !this.apiSecret) {
      return {
        connected: false,
        authenticated: false,
        totalWalletBalance: 0,
        availableBalance: 0,
        totalMarginBalance: 0,
        totalUnrealizedProfit: 0,
        canTrade: false,
        positions: [],
        serverTime: Date.now(),
        outboundIp: this.outboundIp,
        exactRejectedIp: this.exactRejectedIp,
        allDetectedIps: [this.outboundIp, '34.34.226.220', '34.34.226.135'],
        apiKeyMasked: '',
        hasApiKey: false,
        authError: {
          code: 400,
          message: 'Binance API credentials missing in environment variables.',
          diagnosticHelp: '请设置 BINANCE_API_KEY 和 BINANCE_API_SECRET，或在前端配置面板中输入。',
        },
      };
    }

    try {
      const ts = Date.now();
      const query = `timestamp=${ts}&recvWindow=60000`;
      const signature = crypto.createHmac('sha256', this.apiSecret).update(query).digest('hex');
      const url = `https://fapi.binance.com/fapi/v2/account?${query}&signature=${signature}`;

      const res = await fetch(url, {
        headers: {
          'X-MBX-APIKEY': this.apiKey,
        },
      });

      const data = await res.json();

      if (!res.ok) {
        const isIpOrPermission = data.code === -2015;
        // Parse "request ip: 34.34.226.220" from data.msg
        const ipMatch = data.msg ? String(data.msg).match(/request ip:\s*([0-9.]+)/i) : null;
        const rejectedIp = ipMatch ? ipMatch[1] : (this.exactRejectedIp || this.outboundIp);
        if (rejectedIp) {
          this.outboundIp = rejectedIp;
          this.exactRejectedIp = rejectedIp;
        }

        return {
          connected: true,
          authenticated: false,
          totalWalletBalance: 0,
          availableBalance: 0,
          totalMarginBalance: 0,
          totalUnrealizedProfit: 0,
          canTrade: false,
          positions: [],
          serverTime: Date.now(),
          outboundIp: rejectedIp,
          exactRejectedIp: rejectedIp,
          allDetectedIps: Array.from(new Set([rejectedIp, this.outboundIp, '34.34.226.220', '34.34.226.135'].filter(Boolean))),
          apiKeyMasked: this.apiKey ? `${this.apiKey.slice(0, 6)}...${this.apiKey.slice(-4)}` : '',
          hasApiKey: true,
          authError: {
            code: data.code || res.status,
            message: data.msg || 'Binance authentication failed',
            exactRejectedIp: rejectedIp,
            diagnosticHelp: isIpOrPermission
              ? `币安返回 -2015 错误 (API Key、IP 白名单或权限不足)。币安实际检测到的请求出口 IP 为: ${rejectedIp}。请在币安「API 管理」中将 ${rejectedIp} 添加至 IP 白名单（或勾选「无限制 IP」），并确保勾选「允许合约（Enable Futures）」和「允许读取」权限。`
              : `Binance returned code ${data.code}: ${data.msg}`,
          },
        };
      }

      // Successfully authenticated! Filter real non-zero positions
      const rawPositions: any[] = data.positions || [];
      const realPositions = rawPositions
        .filter(p => Math.abs(parseFloat(p.positionAmt)) > 0)
        .map(p => ({
          symbol: p.symbol,
          positionAmt: parseFloat(p.positionAmt),
          entryPrice: parseFloat(p.entryPrice),
          markPrice: parseFloat(p.markPrice || '0'),
          unrealizedProfit: parseFloat(p.unrealizedProfit),
          liquidationPrice: parseFloat(p.liquidationPrice || '0'),
          leverage: parseInt(p.leverage, 10) || 1,
          marginType: p.isolated ? 'ISOLATED' : 'CROSS',
          isolatedMargin: parseFloat(p.isolatedMargin || '0'),
        }));

      let isDual = this.isDualSidePosition;
      if (isDual === null) {
        try {
          isDual = await this.getDualSidePosition();
        } catch {
          isDual = true;
        }
      }

      return {
        connected: true,
        authenticated: true,
        totalWalletBalance: parseFloat(data.totalWalletBalance || '0'),
        availableBalance: parseFloat(data.availableBalance || '0'),
        totalMarginBalance: parseFloat(data.totalMarginBalance || '0'),
        totalUnrealizedProfit: parseFloat(data.totalUnrealizedProfit || '0'),
        canTrade: data.canTrade ?? true,
        positions: realPositions,
        positionMode: isDual ? 'HEDGE' : 'ONE_WAY',
        dualSidePosition: isDual,
        serverTime: Date.now(),
        outboundIp: this.outboundIp,
        exactRejectedIp: this.exactRejectedIp,
        apiKeyMasked: this.apiKey ? `${this.apiKey.slice(0, 6)}...${this.apiKey.slice(-4)}` : '',
        hasApiKey: true,
      };
    } catch (err: any) {
      return {
        connected: false,
        authenticated: false,
        totalWalletBalance: 0,
        availableBalance: 0,
        totalMarginBalance: 0,
        totalUnrealizedProfit: 0,
        canTrade: false,
        positions: [],
        serverTime: Date.now(),
        outboundIp: this.outboundIp,
        exactRejectedIp: this.exactRejectedIp,
        apiKeyMasked: this.apiKey ? `${this.apiKey.slice(0, 6)}...${this.apiKey.slice(-4)}` : '',
        hasApiKey: Boolean(this.apiKey),
        authError: {
          code: 500,
          message: err.message || 'Network error connecting to Binance',
          diagnosticHelp: '连接币安网络超时或异常，请检查网络配置。',
        },
      };
    }
  }

  /**
   * Diagnostic test suite for Binance API connectivity
   */
  public async testConnectivity(): Promise<{
    ping: boolean;
    pingLatencyMs: number;
    detectedIp: string;
    rejectedIp?: string;
    spotStatus: { ok: boolean; code?: number; message?: string };
    futuresStatus: { ok: boolean; code?: number; message?: string };
    diagnosis: string;
  }> {
    const start = Date.now();
    let ping = false;
    let pingLatencyMs = 0;
    try {
      const pingRes = await fetch('https://fapi.binance.com/fapi/v1/ping');
      ping = pingRes.ok;
      pingLatencyMs = Date.now() - start;
    } catch {
      ping = false;
    }

    await this.refreshOutboundIp();

    let spotStatus: { ok: boolean; code?: number; message?: string } = { ok: false };
    let futuresStatus: { ok: boolean; code?: number; message?: string } = { ok: false };
    let rejectedIp: string | undefined = this.exactRejectedIp;

    if (this.apiKey && this.apiSecret) {
      const ts = Date.now();
      const query = `timestamp=${ts}&recvWindow=60000`;
      const signature = crypto.createHmac('sha256', this.apiSecret).update(query).digest('hex');

      // Test Spot
      try {
        const spotRes = await fetch(`https://api.binance.com/api/v3/account?${query}&signature=${signature}`, {
          headers: { 'X-MBX-APIKEY': this.apiKey },
        });
        const spotData = await spotRes.json();
        spotStatus = { ok: spotRes.ok, code: spotData.code, message: spotData.msg };
      } catch (e: any) {
        spotStatus = { ok: false, message: e.message };
      }

      // Test Futures
      try {
        const fRes = await fetch(`https://fapi.binance.com/fapi/v2/account?${query}&signature=${signature}`, {
          headers: { 'X-MBX-APIKEY': this.apiKey },
        });
        const fData = await fRes.json();
        futuresStatus = { ok: fRes.ok, code: fData.code, message: fData.msg };
        if (!fRes.ok && fData.msg) {
          const match = String(fData.msg).match(/request ip:\s*([0-9.]+)/i);
          if (match) {
            rejectedIp = match[1];
            this.exactRejectedIp = match[1];
            this.outboundIp = match[1];
          }
        }
      } catch (e: any) {
        futuresStatus = { ok: false, message: e.message };
      }
    }

    let diagnosis = '全部正常';
    if (!this.apiKey) {
      diagnosis = '未配置 API Key 与 Secret';
    } else if (futuresStatus.ok) {
      diagnosis = '币安合约已成功连通！实盘权限完备。';
    } else if (futuresStatus.code === -2015) {
      diagnosis = `币安拒绝访问 (错误码 -2015)。请求出口 IP 为 ${rejectedIp || this.outboundIp}。请将该 IP 添加至币安白名单，或将 IP 限制设为开放，并确保开启「允许合约」权限。`;
    } else {
      diagnosis = `币安返回状态: ${futuresStatus.message || '未知错误'}`;
    }

    return {
      ping,
      pingLatencyMs,
      detectedIp: this.outboundIp,
      rejectedIp,
      spotStatus,
      futuresStatus,
      diagnosis,
    };
  }

  private isDualSidePosition: boolean | null = null;
  private lastDualSideCheckTime: number = 0;

  /**
   * Get Dual-Side Position Mode (Hedge Mode) from Binance Futures
   */
  public async getDualSidePosition(): Promise<boolean> {
    if (this.isDualSidePosition !== null && Date.now() - this.lastDualSideCheckTime < 60000) {
      return this.isDualSidePosition;
    }
    if (!this.apiKey || !this.apiSecret) {
      return false;
    }
    try {
      const ts = Date.now();
      const qs = `timestamp=${ts}&recvWindow=60000`;
      const sig = crypto.createHmac('sha256', this.apiSecret).update(qs).digest('hex');
      const res = await fetch(`https://fapi.binance.com/fapi/v1/positionSide/dual?${qs}&signature=${sig}`, {
        headers: { 'X-MBX-APIKEY': this.apiKey },
      });
      if (res.ok) {
        const data = await res.json();
        this.isDualSidePosition = data.dualSidePosition === true;
        this.lastDualSideCheckTime = Date.now();
        return this.isDualSidePosition;
      }
    } catch {
      // ignore
    }
    return false;
  }

  /**
   * Set isolated leverage on Binance Futures for a symbol
   */
  public async setLeverage(symbol: string, leverage: number): Promise<{ success: boolean; leverage?: number; error?: string }> {
    if (!this.apiKey || !this.apiSecret) {
      return { success: false, error: 'No credentials' };
    }
    try {
      const cleanSym = this.getCleanSymbol(symbol);
      const ts = Date.now();
      const qs = `symbol=${cleanSym}&leverage=${leverage}&timestamp=${ts}&recvWindow=60000`;
      const sig = crypto.createHmac('sha256', this.apiSecret).update(qs).digest('hex');
      const res = await fetch(`https://fapi.binance.com/fapi/v1/leverage?${qs}&signature=${sig}`, {
        method: 'POST',
        headers: { 'X-MBX-APIKEY': this.apiKey },
      });
      const data = await res.json();
      if (res.ok && data.leverage) {
        return { success: true, leverage: data.leverage };
      }
      return { success: false, error: data.msg || 'Failed to set leverage' };
    } catch (e: any) {
      return { success: false, error: e.message };
    }
  }

  /**
   * Submit Real Order to Binance Futures
   * Automatically handles both Hedge Mode (Dual-side) and One-Way Mode positionSide rules (fixes Code -4061).
   */
  public async submitOrder(params: {
    symbol: string;
    side: 'BUY' | 'SELL';
    quantity: number;
    type?: 'MARKET' | 'LIMIT';
    price?: number;
    reduceOnly?: boolean;
    positionSide?: 'BOTH' | 'LONG' | 'SHORT';
    leverage?: number;
  }): Promise<{ success: boolean; orderId?: string; error?: string; raw?: any }> {
    if (!this.apiKey || !this.apiSecret) {
      return {
        success: false,
        error: 'Missing Binance API credentials. Real execution blocked (Fail-Closed).',
      };
    }

    try {
      const cleanSym = this.getCleanSymbol(params.symbol);
      const spec = await this.getContractSpec(cleanSym);

      // 1. Authoritative downward lot-size snapping (Round Down to stepSize)
      const snapQty = DecimalPrecisionEngine.snapQuantity(
        params.quantity,
        spec.stepSize,
        spec.minQty,
        spec.maxQty
      );
      if (!snapQty.valid) {
        return {
          success: false,
          error: `Quantity Precision Error: ${snapQty.reason}`,
        };
      }

      // 2. Authoritative price snapping to tickSize
      let finalPriceStr: string | undefined = undefined;
      if (params.price && params.price > 0) {
        const snapPrice = DecimalPrecisionEngine.snapPrice(
          params.price,
          spec.tickSize,
          params.side,
          spec.minPrice,
          spec.maxPrice
        );
        if (!snapPrice.valid) {
          return {
            success: false,
            error: `Price Precision Error: ${snapPrice.reason}`,
          };
        }
        finalPriceStr = snapPrice.priceStr;
      }

      // 3. Minimum notional check (MIN_NOTIONAL filter)
      if (params.price && params.price > 0) {
        const notionalCheck = DecimalPrecisionEngine.checkMinNotional(
          params.price,
          snapQty.quantityStr,
          spec.minNotional
        );
        if (!notionalCheck.passed) {
          return {
            success: false,
            error: `Pre-flight Filter Rejected: ${notionalCheck.error}`,
          };
        }
      }

      // If leverage is specified, set leverage on Binance Futures first
      if (params.leverage && params.leverage > 0) {
        try {
          await this.setLeverage(cleanSym, params.leverage);
        } catch {
          // Non-blocking
        }
      }

      // Detect if user account is in Hedge Mode (Dual-Side Position)
      const isDualSide = await this.getDualSidePosition();

      // Determine initial positionSide
      let targetPositionSide: 'BOTH' | 'LONG' | 'SHORT';
      if (isDualSide) {
        if (params.positionSide && (params.positionSide === 'LONG' || params.positionSide === 'SHORT')) {
          targetPositionSide = params.positionSide;
        } else {
          // If closing a position
          if (params.reduceOnly) {
            targetPositionSide = params.side === 'BUY' ? 'SHORT' : 'LONG';
          } else {
            // Opening position: BUY -> LONG, SELL -> SHORT
            targetPositionSide = params.side === 'BUY' ? 'LONG' : 'SHORT';
          }
        }
      } else {
        targetPositionSide = 'BOTH';
      }

      // Helper function to dispatch order to Binance fapi
      const dispatchOrder = async (posSide: 'BOTH' | 'LONG' | 'SHORT', sendReduceOnly: boolean) => {
        const ts = Date.now();
        const orderType = params.type || 'MARKET';

        const queryParams: Record<string, string> = {
          symbol: cleanSym,
          side: params.side,
          positionSide: posSide,
          type: orderType,
          quantity: snapQty.quantityStr,
          timestamp: ts.toString(),
          recvWindow: '60000',
        };

        if (orderType === 'LIMIT' && finalPriceStr) {
          queryParams.price = finalPriceStr;
          queryParams.timeInForce = 'GTC';
        }

        // Only send reduceOnly in One-way mode ('BOTH'); sending reduceOnly in Hedge mode triggers Binance errors
        if (posSide === 'BOTH' && sendReduceOnly) {
          queryParams.reduceOnly = 'true';
        }

        const queryString = new URLSearchParams(queryParams).toString();
        const signature = crypto.createHmac('sha256', this.apiSecret).update(queryString).digest('hex');
        const url = `https://fapi.binance.com/fapi/v1/order?${queryString}&signature=${signature}`;

        const res = await fetch(url, {
          method: 'POST',
          headers: {
            'X-MBX-APIKEY': this.apiKey,
          },
        });

        const data = await res.json();
        return { ok: res.ok, status: res.status, data };
      };

      // First dispatch attempt
      let result = await dispatchOrder(targetPositionSide, params.reduceOnly === true);

      // Auto-fallback retry on Code -4061 (Position side does not match user's setting)
      if (!result.ok && result.data?.code === -4061) {
        // Invert cached mode and retry with opposite positionSide
        this.isDualSidePosition = !isDualSide;
        this.lastDualSideCheckTime = Date.now();

        let retryPosSide: 'BOTH' | 'LONG' | 'SHORT';
        if (targetPositionSide === 'BOTH') {
          // Account is actually in Hedge Mode (Dual-Side)
          if (params.positionSide === 'LONG' || params.positionSide === 'SHORT') {
            retryPosSide = params.positionSide;
          } else if (params.reduceOnly) {
            retryPosSide = params.side === 'BUY' ? 'SHORT' : 'LONG';
          } else {
            retryPosSide = params.side === 'BUY' ? 'LONG' : 'SHORT';
          }
        } else {
          // Account is actually in One-Way Mode
          retryPosSide = 'BOTH';
        }

        result = await dispatchOrder(retryPosSide, retryPosSide === 'BOTH' && params.reduceOnly === true);
      }

      if (!result.ok) {
        return {
          success: false,
          error: `Binance Execution Rejected (Code ${result.data?.code}): ${result.data?.msg}`,
          raw: result.data,
        };
      }

      return {
        success: true,
        orderId: result.data?.orderId?.toString(),
        raw: result.data,
      };
    } catch (err: any) {
      return {
        success: false,
        error: err.message || 'Failed to dispatch order to Binance Futures API',
      };
    }
  }
}
