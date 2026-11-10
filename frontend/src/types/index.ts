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

/** Where the sizing capital came from: the last authenticated wallet balance read, or the operator. */
export interface EquityOrigin {
  kind: 'account' | 'manual';
  /** epoch ms of the read or the entry */
  at: number;
}

export interface BinanceAccountInfo {
  connected: boolean;
  authenticated: boolean;
  // Balances are null when the account is not authenticated (never a placeholder 0).
  totalWalletBalance: number | null;
  availableBalance: number | null;
  totalMarginBalance: number | null;
  totalUnrealizedProfit: number | null;
  canTrade: boolean;
  /** Why the account could not be read (e.g. credentials missing). */
  reason?: string;
  /** Set while Binance limits this IP: the backend sends nothing before this time (ISO UTC). */
  rateLimitedUntil?: string;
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
  outboundIp?: string | null;
  exactRejectedIp?: string | null;
  allDetectedIps?: string[];
  apiKeyMasked?: string;
  hasApiKey?: boolean;
  /** null when the backend could not read it (positionModeError says why); never assumed. */
  positionMode?: 'HEDGE' | 'ONE_WAY' | null;
  positionModeError?: string | null;
  dualSidePosition?: boolean | null;
  authError?: {
    code: number;
    message: string;
    diagnosticHelp: string;
    exactRejectedIp?: string | null;
  };
}

export type RegimeType = 'trending' | 'ranging' | 'high_volatility' | 'event_risk';

export type StanceType = 'STRONG_LONG' | 'LEAN_LONG' | 'NEUTRAL' | 'LEAN_SHORT' | 'STRONG_SHORT';

export type ExecutionEnvironment = 'paper' | 'demo' | 'mainnet';

export type SafetyState = 'NORMAL' | 'DEGRADED' | 'HALTED' | 'UNKNOWN';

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

/**
 * Live market snapshot. A snapshot only exists once real backend data arrived
 * (tickers or klines); every field the backend did not supply is `null` and
 * the UI renders "--" for it. Nothing here is ever seeded or simulated.
 */
export interface MarketSnapshot {
  symbol: MarketSymbol;
  lastPrice: number;
  /** premiumIndex mark; null when the backend returned none (never the last trade). */
  markPrice: number | null;
  indexPrice: number | null;
  high24h: number | null;
  low24h: number | null;
  volume24h: number | null;
  change24hPct: number | null; // fraction, e.g. 0.012 = +1.2%
  fundingRate8h: number | null; // e.g., 0.0001 (0.01%)
  nextFundingTime: number | null; // epoch ms
  openInterestUsd: number | null;
  openInterestDelta24h: number | null;
  longShortRatio: number | null;
  liquidation24h: {
    longsUsd: number;
    shortsUsd: number;
    totalUsd: number;
  } | null;
  basisBps: number | null; // (mark - index) / index premium, in bps
  /** Epoch ms of the last ticker update for this symbol; null before the first one. */
  quotedAt: number | null;
  klines: KlineBar[];
}

/** One council seat as the backend analysis returned it (`analysis.seats[]`); nothing is added locally. */
export interface AgentSeat {
  /** Backend agent id, e.g. technical, flow, macro, sentiment, trend_follower, funding_carry, onchain_flow. */
  id: string;
  name: string;
  role: string;
  /** Normalised regime weight; NaN when the backend sent none. */
  weight: number;
  stance: StanceType;
  score: number; // -1.0 to 1.0 (bias x confidence)
  confidence: number; // 0.0 to 1.0, a heuristic score, not a calibrated probability
  signals: string[];
  /** The seat's own evidence lines, verbatim from the backend. */
  evidence: string[];
  reasoning: string;
}

/** The backend forecast attached to an analysis (`analysis.forecast`): one horizon, in bars of the analysis timeframe. */
export interface CouncilForecast {
  trend: string | null;
  /** Expected return over the horizon, in bps; null when the backend sent none. */
  returnBps: number | null;
  /** P(up) when the model reports one; null otherwise. */
  directionProb: number | null;
  /** Model confidence: a heuristic score, not a calibrated probability. */
  confidence: number | null;
  horizonBars: number | null;
  timeframe: string | null;
}

/**
 * Outcome of the last universe scan job (POST /api/jobs/universe-scan), as the backend reported it:
 * how many symbols were requested and analysed, and why each failed one failed (verbatim).
 */
export interface UniverseScanReport {
  requested: number | null;
  scanned: number | null;
  errors: { symbol: string; error: string }[];
  timedOut: boolean;
  timeframe: string | null;
  /** The whole scan could not run or finish (submit / poll / backend error), verbatim; null when it ran. */
  failure: string | null;
}

export interface CouncilConsensus {
  /** 'backend' = from a decision pipeline analysis; 'none' = no analysis for this symbol yet (show "--"). */
  source: 'backend' | 'none';
  /** The council's own regime (backend `nativeRegime`); 'unknown' when it is missing or not one of the four. */
  regime: RegimeType | 'unknown';
  overallStance: 'LONG' | 'SHORT' | 'NEUTRAL' | 'OBSERVE_ONLY';
  compositeScore: number; // -1.0 to +1.0
  convictionPct: number; // 0 to 100
  summaryRationale: string;
  /** The backend forecast for this analysis; null when it sent none (the UI shows "--"). */
  forecast: CouncilForecast | null;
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
  positionSizePct: number; // Margin share of USDT equity (e.g. 0.05 for 5%)
  leverage: number; // Isolated leverage of the draft
  /** Only from a backend execution intent; null for a manual draft (never derived from the mark). */
  stopLossPrice: number | null;
  takeProfitPrice: number | null;
  /** |mark - stop| x quantity when a backend stop exists, else null. */
  estimatedRiskUsdt: number | null;
  /** Sized from a backend (advisory) execution intent, or by hand in the execution desk. */
  origin: 'backend_intent' | 'manual';
  /** Quantity snapped to the exchange stepSize from exchangeInfo; false when no filter was known. */
  venueFiltersApplied: boolean;
  status: 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'EXECUTING' | 'FILLED' | 'CANCELLED' | 'EXPIRED';
  environment: ExecutionEnvironment;
  createdAt: number;
  strategySource: string;
  rationale: string;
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
  /** null when the source has no such order/level (never invented). */
  stopLoss: number | null;
  takeProfit: number | null;
  liquidationPrice: number | null;
  environment: ExecutionEnvironment;
  openTime: number;
  strategySource: string;
  /** Contracts (base units), absolute; null when the source does not carry it. */
  quantity?: number | null;
  /** ISOLATED / CROSS from Binance; null for the unleveraged paper account. */
  marginType?: string | null;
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

/** A hypothesis from the Alpha Lifecycle Ledger (GET /api/research/pre-registered); null = not recorded there. */
/** One Alpha Lifecycle Ledger transition (append-only). */
export interface HypothesisEvent {
  from: string | null;
  to: string;
  reason: string | null;
  evidence: string | null;
  timestamp: string | null;
}

/** The latest `sf alpha validate` record (EvaluationLedger kind=alpha_validation), verbatim. */
export interface HypothesisValidation {
  timestamp: string | null;
  verdictStatus: string | null;
  judgment: string | null;
  failedChecks: string[];
  icMean: number | null;
  icIr: number | null;
  normalizedIcMean: number | null;
  normalizedIcIr: number | null;
  sampleN: number | null;
  falsifiableIcRange: [number, number] | null;
  icMethod: string | null;
  factorId: string | null;
  signalSpec: string | null;
  horizon: string | null;
  declaredRegime: string | null;
  measuredRegime: string | null;
  measurementSource: string | null;
  windowReturnsSource: string | null;
  icSeriesN: number;
}

export interface AlphaHypothesis {
  id: string;
  name: string;
  author: string | null;
  targetSymbol: MarketSymbol | null;
  timeframe: string | null;
  description: string;
  status: 'backlog' | 'validating' | 'passed' | 'shadow' | 'small_capital' | 'production' | 'killed';
  /** Ledger regime labels, e.g. "all" (the global baseline). */
  regimeTarget: string[];
  /** The pre-registration elements (null where the ledger holds none). */
  source: string | null;
  direction: string | null;
  falsifiableIcRange: [number, number] | null;
  invalidation: string | null;
  registeredAt: string | null;
  events: HypothesisEvent[];
  /** null = never validated (no metric is ever a placeholder number). */
  validation: HypothesisValidation | null;
  validationCount: number;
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
export * from '../server/contracts/researchCredibility.js';
export * from '../server/contracts/economicLedger.js';
export * from '../server/contracts/strategyLifecycle.js';
export * from '../server/contracts/computeInfra.js';

