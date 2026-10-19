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

export const DEFAULT_LEVERAGE_CONFIG = { maxLeverage: 50, minLeverage: 1, defaultLeverage: 37, name: 'Perpetual Contract' };

export const USER_FAVORITE_LEVERAGE = 37;
export const COMMON_LEVERAGE_PRESETS = [2, 5, 10, 20, 37, 50, 75, 100];

export function getMaxBinanceLeverage(symbol: string): number {
  const clean = symbol.replace('/', '').toUpperCase();
  return BINANCE_OFFICIAL_LEVERAGE[clean]?.maxLeverage || BINANCE_OFFICIAL_LEVERAGE[symbol]?.maxLeverage || DEFAULT_LEVERAGE_CONFIG.maxLeverage;
}

export function getLeverageConfig(symbol: string) {
  const clean = symbol.replace('/', '').toUpperCase();
  return BINANCE_OFFICIAL_LEVERAGE[clean] || BINANCE_OFFICIAL_LEVERAGE[symbol] || DEFAULT_LEVERAGE_CONFIG;
}

/**
 * Evaluates whether high leverage (e.g. 37x) can be recommended based on
 * Council Conviction, market regime, and ATR volatility.
 */
export function evaluateStrategyLeverage(params: {
  convictionPct: number;
  regime: string;
  symbol: string;
  userPreferredLeverage?: number;
}): {
  recommendedLeverage: number;
  rationale: string;
  canSupportHighLeverage: boolean;
  liquidationDistancePct: number;
} {
  const preferred = params.userPreferredLeverage || USER_FAVORITE_LEVERAGE;
  const maxAllowed = getMaxBinanceLeverage(params.symbol);
  const targetHigh = Math.min(preferred, maxAllowed);

  // If high conviction (>= 75%) and regime is not extreme risk
  if (params.convictionPct >= 75 && params.regime !== 'event_risk') {
    return {
      recommendedLeverage: targetHigh,
      rationale: `L4 委员会达成高置信度共识 (${params.convictionPct}%)，当前非极端事件风险期，推荐使用激进动量杠杆 ${targetHigh}x（建议配合 ≤ 2% 严格单笔保证金，强平缓冲距离约 ${(100 / targetHigh).toFixed(1)}%）。`,
      canSupportHighLeverage: true,
      liquidationDistancePct: Number((100 / targetHigh).toFixed(1)),
    };
  }

  if (params.regime === 'high_volatility' || params.regime === 'event_risk') {
    return {
      recommendedLeverage: 3,
      rationale: `市场处于高波动/突发风险状态 (${params.regime})，防御性降级推荐机构级稳健杠杆 3x（防范瞬时插针穿仓）。`,
      canSupportHighLeverage: false,
      liquidationDistancePct: 33.3,
    };
  }

  // Moderate conviction: balanced 10x-20x or user preferred
  if (params.convictionPct >= 50) {
    const balanced = Math.min(20, targetHigh);
    return {
      recommendedLeverage: balanced,
      rationale: `中等置信度 (${params.convictionPct}%)，推荐平衡型杠杆 ${balanced}x。如需追求高收益可一键切换为专属 ${targetHigh}x。`,
      canSupportHighLeverage: true,
      liquidationDistancePct: Number((100 / balanced).toFixed(1)),
    };
  }

  return {
    recommendedLeverage: 3,
    rationale: `置信度较低 (${params.convictionPct}%)，建议保持 2x-3x 谨慎观察。`,
    canSupportHighLeverage: false,
    liquidationDistancePct: 33.3,
  };
}
