/**
 * Static copy of Binance USDT-M maximum leverage for a few listed perpetuals
 * (mirrors the backend's BINANCE_OFFICIAL_MAX_LEVERAGE; no signed leverageBracket call).
 * A symbol outside this table has an unknown maximum (null), never an assumed default.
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

/** Leverage a draft starts with: 1x, below the live risk limit (config sigforge_risk.yaml max_leverage). */
export const DEFAULT_DRAFT_LEVERAGE = 1;

/** Venue maximum leverage for the symbol, or null when it is not in the static table. */
export function getMaxBinanceLeverage(symbol: string): number | null {
  const clean = symbol.replace('/', '').toUpperCase();
  return BINANCE_OFFICIAL_LEVERAGE[clean]?.maxLeverage ?? BINANCE_OFFICIAL_LEVERAGE[symbol]?.maxLeverage ?? null;
}
