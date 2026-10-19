export type MarketSymbol = 
  | 'BTC/USDT' 
  | 'ETH/USDT' 
  | 'SOL/USDT' 
  | 'BNB/USDT' 
  | 'DOGE/USDT' 
  | 'XRP/USDT' 
  | 'ADA/USDT'
  | 'AVAX/USDT'
  | 'LINK/USDT'
  | 'SUI/USDT'
  | 'NEAR/USDT'
  | 'APT/USDT'
  | (string & {});

export type TimeFrame =
  | '1s'
  | '1m'
  | '5m'
  | '15m'
  | '1h'
  | '4h'
  | '1d'
  | '1w'
  | '1M'
  | '6M'
  | '12M';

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

export type RegimeType = 'trending' | 'ranging' | 'high_volatility' | 'event_risk';

export type StanceType = 'STRONG_LONG' | 'LEAN_LONG' | 'NEUTRAL' | 'LEAN_SHORT' | 'STRONG_SHORT';

export type ExecutionEnvironment = 'paper' | 'demo' | 'mainnet';

export type SafetyState = 'NORMAL' | 'DEGRADED' | 'HALTED';

/** Universe scan row from POST /scan (FactorRankResult rows). */
export interface UniverseScanItem {
  symbol: string;
  compositeScore: number;
  factors: Record<string, number>;
}

export interface KlineBar {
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

export interface MarketSnapshot {
  symbol: MarketSymbol;
  lastPrice: number;
  markPrice: number;
  indexPrice: number;
  high24h: number;
  low24h: number;
  volume24h: number;
  change24hPct: number;
  fundingRate8h: number; // e.g., 0.0001 (0.01%)
  nextFundingCountdown: string;
  openInterestUsd: number;
  openInterestDelta24h: number;
  longShortRatio: number;
  liquidation24h: {
    longsUsd: number;
    shortsUsd: number;
    totalUsd: number;
  };
  basisBps: number; // Spot vs Perp basis spread
  klines: KlineBar[];
}

export interface AgentSeat {
  id: 'trend_follower' | 'funding_carry' | 'onchain_flow' | 'macro_sentiment';
  name: string;
  role: string;
  engine: 'rule' | 'ml' | 'hybrid';
  weight: number;
  stance: StanceType;
  score: number; // -1.0 to 1.0
  confidence: number; // 0.0 to 1.0
  signals: string[];
  toolTrace: {
    tool: string;
    result: string;
    latencyMs: number;
  }[];
  reasoning: string;
}

export interface CouncilConsensus {
  regime: RegimeType;
  regimeConfidence: number;
  overallStance: 'LONG' | 'SHORT' | 'NEUTRAL' | 'OBSERVE_ONLY';
  compositeScore: number; // -1.0 to +1.0
  convictionPct: number; // 0 to 100
  passedRiskGate: boolean;
  summaryRationale: string;
  horizonBpsExpected: {
    h1: number;
    h4: number;
    h12: number;
    h24: number;
  };
  councilVoteBreakdown: {
    longs: number;
    neutrals: number;
    shorts: number;
  };
  recommendedLeverage?: number;
  recommendedLeverageRationale?: string;
}

export interface TradeIntent {
  intentId: string;
  symbol: MarketSymbol;
  direction: 'BUY' | 'SELL';
  orderType: 'MARKET' | 'LIMIT';
  limitPrice?: number;
  markPrice: number;
  positionSizeUsdt: number;
  marginUsdt?: number;
  coinQuantity?: number;
  positionSizePct: number; // Allocation percentage of USDT equity (e.g. 0.05 for 5%)
  leverage: number; // Selected isolated leverage (e.g. 2x, 37x, 100x)
  stopLossPrice: number;
  takeProfitPrice: number;
  estimatedRiskUsdt: number;
  status: 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'EXECUTING' | 'FILLED' | 'CANCELLED' | 'EXPIRED';
  approvalId?: string;
  approvalExpiresAt?: number;
  environment: ExecutionEnvironment;
  createdAt: number;
  strategySource: string;
  rationale: string;
  policyVerdict: {
    portfolioEnginePassed: boolean;
    hardSizingCap: number; // 8% cap
    notionalHardCapUsdt: number; // 5000 max
    maxOpenPositionsCheck: boolean;
    priceDriftTolerated: boolean;
  };
  executionError?: string;
}

export interface Position {
  id: string;
  symbol: MarketSymbol;
  side: 'LONG' | 'SHORT';
  entryPrice: number;
  currentPrice: number;
  sizeUsdt: number;
  leverage: number;
  unrealizedPnlUsdt: number;
  unrealizedPnlPct: number;
  stopLoss: number;
  takeProfit: number;
  liquidationPrice: number;
  environment: ExecutionEnvironment;
  openTime: number;
  strategySource: string;
}

export interface OrderFill {
  fillId: string;
  intentId: string;
  symbol: MarketSymbol;
  side: 'BUY' | 'SELL';
  fillPrice: number;
  quantity: number;
  filledNotional: number;
  feeUsdt: number;
  environment: ExecutionEnvironment;
  timestamp: number;
}

export interface AlphaHypothesis {
  id: string;
  name: string;
  author: string;
  targetSymbol: MarketSymbol;
  timeframe: string;
  description: string;
  status: 'backlog' | 'validating' | 'passed' | 'shadow' | 'small_capital' | 'production' | 'killed';
  regimeTarget: RegimeType[];
  scorecard: {
    ic: number;
    ic_ir: number;
    netEdgeBps: number;
    oosSamples: number;
    sharpeRatio: number;
    maxDrawdownPct: number;
    calmarRatio: number;
    stability: number;
    decayHalfLifeHours: number;
  };
  gates: {
    edgeGatePassed: boolean; // >= 22 bps net
    sampleGatePassed: boolean; // >= 50 samples
    confidenceGatePassed: boolean;
    regimeSlicedPassed: boolean;
  };
}

export interface NewsItem {
  id: string;
  title: string;
  source: string;
  timeAgo: string;
  sentiment: 'BULLISH' | 'BEARISH' | 'NEUTRAL';
  score: number;
  url: string;
  category: 'crypto_fast' | 'macro_fed' | 'regulatory' | 'etf';
}

export interface AuditLogEntry {
  id: string;
  timestamp: number;
  level: 'INFO' | 'WARN' | 'ERROR' | 'GATE' | 'EXECUTION';
  plane: 'Cognition' | 'Policy' | 'Execution' | 'Evolution' | 'Control';
  message: string;
  metadata?: Record<string, any>;
}

// Re-export Canonical Contracts for Unified Full-Stack Platform
export * from '../server/contracts/research.js';
export * from '../server/contracts/governance.js';
export * from '../server/contracts/simulation.js';
export * from '../server/contracts/modelRegistry.js';
export * from '../server/contracts/baseline.js';
export * from '../server/contracts/researchP1.js';
export * from '../server/contracts/economicLedger.js';
export * from '../server/contracts/lifecycleP3.js';
export * from '../server/contracts/infraP4.js';

