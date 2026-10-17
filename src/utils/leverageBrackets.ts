/**
 * Binance Futures Official Leverage Rules & Brackets
 * Matches Binance official exchange tiers and maximum leverage per contract.
 */

export const BINANCE_OFFICIAL_LEVERAGE: Record<string, { maxLeverage: number; minLeverage: number; defaultLeverage: number; name: string }> = {
  'BTC/USDT': { maxLeverage: 125, minLeverage: 1, defaultLeverage: 2, name: 'Bitcoin Perp' },
  'BTCUSDT': { maxLeverage: 125, minLeverage: 1, defaultLeverage: 2, name: 'Bitcoin Perp' },
  'ETH/USDT': { maxLeverage: 100, minLeverage: 1, defaultLeverage: 2, name: 'Ethereum Perp' },
  'ETHUSDT': { maxLeverage: 100, minLeverage: 1, defaultLeverage: 2, name: 'Ethereum Perp' },
  'SOL/USDT': { maxLeverage: 100, minLeverage: 1, defaultLeverage: 2, name: 'Solana Perp' },
  'SOLUSDT': { maxLeverage: 100, minLeverage: 1, defaultLeverage: 2, name: 'Solana Perp' },
  'BNB/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'BNB Perp' },
  'BNBUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'BNB Perp' },
  'DOGE/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Dogecoin Perp' },
  'DOGEUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Dogecoin Perp' },
  'XRP/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'XRP Perp' },
  'XRPUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'XRP Perp' },
  'ADA/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Cardano Perp' },
  'ADAUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Cardano Perp' },
  'AVAX/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Avalanche Perp' },
  'AVAXUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Avalanche Perp' },
  'LINK/USDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Chainlink Perp' },
  'LINKUSDT': { maxLeverage: 75, minLeverage: 1, defaultLeverage: 2, name: 'Chainlink Perp' },
  'SUI/USDT': { maxLeverage: 50, minLeverage: 1, defaultLeverage: 2, name: 'Sui Perp' },
  'SUIUSDT': { maxLeverage: 50, minLeverage: 1, defaultLeverage: 2, name: 'Sui Perp' },
  'PEPE/USDT': { maxLeverage: 50, minLeverage: 1, defaultLeverage: 2, name: 'Pepe 1000 Perp' },
  'PEPEUSDT': { maxLeverage: 50, minLeverage: 1, defaultLeverage: 2, name: 'Pepe 1000 Perp' },
};

export const DEFAULT_LEVERAGE_CONFIG = { maxLeverage: 50, minLeverage: 1, defaultLeverage: 2, name: 'Perpetual Contract' };

export function getMaxBinanceLeverage(symbol: string): number {
  const clean = symbol.replace('/', '').toUpperCase();
  return BINANCE_OFFICIAL_LEVERAGE[clean]?.maxLeverage || BINANCE_OFFICIAL_LEVERAGE[symbol]?.maxLeverage || DEFAULT_LEVERAGE_CONFIG.maxLeverage;
}

export function getLeverageConfig(symbol: string) {
  const clean = symbol.replace('/', '').toUpperCase();
  return BINANCE_OFFICIAL_LEVERAGE[clean] || BINANCE_OFFICIAL_LEVERAGE[symbol] || DEFAULT_LEVERAGE_CONFIG;
}
