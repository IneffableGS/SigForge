/**
 * SigForge Binance Real-Time Market & Account Integration Service
 * Connects to Binance Futures (fapi) & Spot API for real market data, account balances, positions, and live execution.
 */

import crypto from 'crypto';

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
  authError?: {
    code: number;
    message: string;
    diagnosticHelp: string;
  };
}

export class BinanceService {
  private apiKey: string;
  private apiSecret: string;
  private outboundIp: string = '34.34.226.135';

  constructor() {
    this.apiKey = process.env.BINANCE_MAINNET_API_KEY || process.env.BINANCE_API_KEY || '';
    this.apiSecret = process.env.BINANCE_MAINNET_API_SECRET || process.env.BINANCE_API_SECRET || '';
  }

  public getCleanSymbol(symbol: string): string {
    return symbol.replace('/', '').toUpperCase();
  }

  /**
   * Fetch Live Tickers & Market Derivatives Data from Binance Futures
   */
  public async getLiveTickers(): Promise<Record<string, any>> {
    const symbols = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'DOGEUSDT', 'XRPUSDT'];
    try {
      const [tickerRes, premiumRes] = await Promise.all([
        fetch('https://fapi.binance.com/fapi/v1/ticker/24hr'),
        fetch('https://fapi.binance.com/fapi/v1/premiumIndex'),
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
        const validFapiInterval = ['1m', '5m', '15m', '1h', '4h', '1d', '1w', '1M'].includes(interval)
          ? interval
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
        authError: {
          code: 400,
          message: 'Binance API credentials missing in environment variables.',
          diagnosticHelp: 'Please set BINANCE_API_KEY and BINANCE_API_SECRET in .env.',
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
          outboundIp: this.outboundIp,
          authError: {
            code: data.code || res.status,
            message: data.msg || 'Binance authentication failed',
            diagnosticHelp: isIpOrPermission
              ? `Binance rejected with -2015 (Invalid API-key, IP, or permissions). In Binance API Management, please enable 'Enable Futures' permission and whitelist server IP: ${this.outboundIp} (or enable Unrestricted IP).`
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

      return {
        connected: true,
        authenticated: true,
        totalWalletBalance: parseFloat(data.totalWalletBalance || '0'),
        availableBalance: parseFloat(data.availableBalance || '0'),
        totalMarginBalance: parseFloat(data.totalMarginBalance || '0'),
        totalUnrealizedProfit: parseFloat(data.totalUnrealizedProfit || '0'),
        canTrade: data.canTrade ?? true,
        positions: realPositions,
        serverTime: Date.now(),
        outboundIp: this.outboundIp,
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
        authError: {
          code: 500,
          message: err.message || 'Network error connecting to Binance',
          diagnosticHelp: 'Please verify network connection and API endpoint reachability.',
        },
      };
    }
  }

  /**
   * Submit Real Order to Binance Futures
   */
  public async submitOrder(params: {
    symbol: string;
    side: 'BUY' | 'SELL';
    quantity: number;
    type?: 'MARKET' | 'LIMIT';
    price?: number;
    reduceOnly?: boolean;
  }): Promise<{ success: boolean; orderId?: string; error?: string; raw?: any }> {
    if (!this.apiKey || !this.apiSecret) {
      return {
        success: false,
        error: 'Missing Binance API credentials. Real execution blocked (Fail-Closed).',
      };
    }

    try {
      const cleanSym = this.getCleanSymbol(params.symbol);
      const ts = Date.now();
      const orderType = params.type || 'MARKET';

      const queryParams: Record<string, string> = {
        symbol: cleanSym,
        side: params.side,
        type: orderType,
        quantity: params.quantity.toString(),
        timestamp: ts.toString(),
        recvWindow: '60000',
      };

      if (orderType === 'LIMIT' && params.price) {
        queryParams.price = params.price.toString();
        queryParams.timeInForce = 'GTC';
      }

      if (params.reduceOnly) {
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
      if (!res.ok) {
        return {
          success: false,
          error: `Binance Execution Rejected (Code ${data.code}): ${data.msg}`,
          raw: data,
        };
      }

      return {
        success: true,
        orderId: data.orderId?.toString(),
        raw: data,
      };
    } catch (err: any) {
      return {
        success: false,
        error: err.message || 'Failed to dispatch order to Binance Futures API',
      };
    }
  }
}
