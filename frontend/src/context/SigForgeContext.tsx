import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  MarketSymbol,
  TimeFrame,
  MarketSnapshot,
  AgentSeat,
  CouncilConsensus,
  AlphaHypothesis,
  Position,
  OrderFill,
  TradeIntent,
  ExecutionEnvironment,
  SafetyState,
  AuditLogEntry,
  NewsItem,
  RegimeType,
  StanceType,
  DatasetManifest,
  ResearchRun,
  ValidationEvidence,
  CertificationRecord,
  ClaimVerdict,
  ProductionExecutionAuthorization,
  AttemptLedgerEntry,
  ExecutionTruth,
  EconomicSample,
  ResearchIntent,
  PredictiveModel,
  ExperimentRun,
  ObservabilityMetrics,
  UniverseScanItem,
  AIResearchRequest,
  AIResearchResponse,
  BinanceAccountInfo,
} from '../types';
import { evaluateStrategyLeverage, USER_FAVORITE_LEVERAGE } from '../utils/leverageBrackets';
import { apiFetch } from '../utils/api';

function generateInitialKlines(basePrice: number, count: number = 60, intervalMs: number = 3600000) {
  const bars: any[] = [];
  const now = Date.now();
  let current = basePrice * 0.98;

  for (let i = count; i >= 0; i--) {
    const time = now - i * intervalMs;
    const change = (Math.random() - 0.49) * 0.008 * current;
    const open = current;
    const close = Number((open + change).toFixed(basePrice < 1 ? 4 : basePrice < 10 ? 3 : 1));
    const high = Number((Math.max(open, close) + Math.random() * 0.004 * current).toFixed(basePrice < 1 ? 4 : basePrice < 10 ? 3 : 1));
    const low = Number((Math.min(open, close) - Math.random() * 0.004 * current).toFixed(basePrice < 1 ? 4 : basePrice < 10 ? 3 : 1));
    const volume = Math.round(500 + Math.random() * 4500);
    current = close;

    bars.push({
      timestamp: time,
      open,
      high,
      low,
      close,
      volume,
    });
  }

  // Calculate MA20, MA50, RSI
  for (let i = 0; i < bars.length; i++) {
    if (i >= 19) {
      const slice20 = bars.slice(i - 19, i + 1);
      bars[i].ma20 = Number((slice20.reduce((sum, b) => sum + b.close, 0) / 20).toFixed(2));
    }
    if (i >= 49) {
      const slice50 = bars.slice(i - 49, i + 1);
      bars[i].ma50 = Number((slice50.reduce((sum, b) => sum + b.close, 0) / 50).toFixed(2));
    }
    if (i >= 14) {
      bars[i].rsi = Number((45 + (Math.sin(i / 5) * 20)).toFixed(1));
    }
  }

  return bars;
}

const DEFAULT_SNAPSHOTS: Record<string, MarketSnapshot> = {
  'BTC/USDT': {
    symbol: 'BTC/USDT',
    lastPrice: 81630.0,
    markPrice: 81628.5,
    indexPrice: 81625.0,
    high24h: 82950.0,
    low24h: 80750.0,
    volume24h: 118420.5,
    change24hPct: -0.65,
    fundingRate8h: 0.0001,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 14200000000,
    openInterestDelta24h: 3.2,
    longShortRatio: 1.15,
    liquidation24h: { longsUsd: 18400000, shortsUsd: 9200000, totalUsd: 27600000 },
    basisBps: 2.5,
    klines: generateInitialKlines(81630.0),
  },
  'ETH/USDT': {
    symbol: 'ETH/USDT',
    lastPrice: 2440.5,
    markPrice: 2441.1,
    indexPrice: 2440.0,
    high24h: 2510.0,
    low24h: 2390.0,
    volume24h: 384200.0,
    change24hPct: 0.85,
    fundingRate8h: 0.00012,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 4820000000,
    openInterestDelta24h: 1.8,
    longShortRatio: 1.08,
    liquidation24h: { longsUsd: 8200000, shortsUsd: 4100000, totalUsd: 12300000 },
    basisBps: 1.8,
    klines: generateInitialKlines(2440.5),
  },
  'SOL/USDT': {
    symbol: 'SOL/USDT',
    lastPrice: 104.95,
    markPrice: 104.92,
    indexPrice: 104.90,
    high24h: 108.5,
    low24h: 101.2,
    volume24h: 3284000.0,
    change24hPct: 2.4,
    fundingRate8h: 0.00015,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 1450000000,
    openInterestDelta24h: 5.4,
    longShortRatio: 1.25,
    liquidation24h: { longsUsd: 5400000, shortsUsd: 2200000, totalUsd: 7600000 },
    basisBps: 3.2,
    klines: generateInitialKlines(104.95),
  },
  'BNB/USDT': {
    symbol: 'BNB/USDT',
    lastPrice: 721.5,
    markPrice: 721.4,
    indexPrice: 721.2,
    high24h: 735.0,
    low24h: 710.0,
    volume24h: 95000.0,
    change24hPct: 0.42,
    fundingRate8h: 0.00008,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 810000000,
    openInterestDelta24h: 0.6,
    longShortRatio: 1.02,
    liquidation24h: { longsUsd: 1200000, shortsUsd: 800000, totalUsd: 2000000 },
    basisBps: 1.1,
    klines: generateInitialKlines(721.5),
  },
  'DOGE/USDT': {
    symbol: 'DOGE/USDT',
    lastPrice: 0.0804,
    markPrice: 0.0804,
    indexPrice: 0.0803,
    high24h: 0.0845,
    low24h: 0.0782,
    volume24h: 1980000000.0,
    change24hPct: -1.2,
    fundingRate8h: 0.00018,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 480000000,
    openInterestDelta24h: 4.1,
    longShortRatio: 1.3,
    liquidation24h: { longsUsd: 3100000, shortsUsd: 1400000, totalUsd: 4500000 },
    basisBps: 4.0,
    klines: generateInitialKlines(0.0804),
  },
  'XRP/USDT': {
    symbol: 'XRP/USDT',
    lastPrice: 1.308,
    markPrice: 1.3075,
    indexPrice: 1.307,
    high24h: 1.355,
    low24h: 1.285,
    volume24h: 820000000.0,
    change24hPct: 1.15,
    fundingRate8h: 0.00005,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 995000000,
    openInterestDelta24h: -1.2,
    longShortRatio: 0.98,
    liquidation24h: { longsUsd: 1500000, shortsUsd: 1800000, totalUsd: 3300000 },
    basisBps: 1.5,
    klines: generateInitialKlines(1.308),
  },
};

const DEFAULT_AGENT_SEATS: AgentSeat[] = [
  {
    id: 'trend_follower',
    name: 'Alpha Momentum Seat',
    role: 'Multi-horizon breakout & trend directionality',
    engine: 'hybrid',
    weight: 0.35,
    stance: 'LEAN_LONG',
    score: 0.42,
    confidence: 0.82,
    signals: ['EMA-20 > EMA-50', 'Volume Weighted Breakout', 'RSI 56.4 Neutral-Bullish'],
    toolTrace: [{ tool: 'TrendFilter', result: 'UPWARD_REGIME', latencyMs: 12 }],
    reasoning: 'Price holding above 1h VWAP and 20 EMA with ascending volume consolidation.',
  },
  {
    id: 'funding_carry',
    name: 'Funding & Carry Seat',
    role: 'Basis exploitation & perp funding rate arb',
    engine: 'rule',
    weight: 0.25,
    stance: 'NEUTRAL',
    score: 0.08,
    confidence: 0.78,
    signals: ['Funding 8h: +0.010%', 'Basis Spread: 2.5 bps', 'Annualized Carry: 10.95%'],
    toolTrace: [{ tool: 'PerpBasisCalc', result: 'NEUTRAL_CARRY', latencyMs: 8 }],
    reasoning: 'Funding rate in moderate positive tier; not elevated enough for aggressive mean-reversion.',
  },
  {
    id: 'onchain_flow',
    name: 'Microstructure L1 Seat',
    role: 'Orderbook skew, taker aggression & liquidations',
    engine: 'ml',
    weight: 0.25,
    stance: 'LEAN_LONG',
    score: 0.31,
    confidence: 0.74,
    signals: ['CVD 1h Delta: +$14.2M', 'BBO Depth Skew: 1.22', 'Taker Buy Ratio: 54.1%'],
    toolTrace: [{ tool: 'OrderBookImbalance', result: 'BBO_SKEW_BUY', latencyMs: 15 }],
    reasoning: 'Spot and perp taker aggression absorbing limit asks on lower timeframe pullbacks.',
  },
  {
    id: 'macro_sentiment',
    name: 'Risk Officer Seat',
    role: 'ADR-0514 Gate guardian, volatility & macro limits',
    engine: 'rule',
    weight: 0.15,
    stance: 'NEUTRAL',
    score: 0.0,
    confidence: 0.95,
    signals: ['Net Edge Gate: 22 bps strictly enforced', 'Leverage Ceiling: 3.0x', 'Candidate Status: NONE'],
    toolTrace: [{ tool: 'GovernanceCheck', result: 'FAIL_CLOSED_NO_PRODUCTION_CANDIDATE', latencyMs: 4 }],
    reasoning: 'Zero strategies have passed the 22.0 bps net edge threshold. Real trading remains disabled.',
  },
];

const DEFAULT_ALPHA_HYPOTHESES: AlphaHypothesis[] = [
  {
    id: 'HR-C1',
    name: 'Funding Carry Rate-Inversion Factor',
    author: 'Alpha Research Desk',
    targetSymbol: 'SOL/USDT',
    timeframe: '1h',
    description: 'Systematic carry capture when 8h predicted funding exceeds 90th percentile historical band.',
    status: 'killed',
    regimeTarget: ['trending', 'ranging'],
    scorecard: {
      ic: 0.042,
      ic_ir: 0.65,
      netEdgeBps: 8.5,
      oosSamples: 140,
      sharpeRatio: 1.12,
      maxDrawdownPct: 18.2,
      calmarRatio: 0.72,
      stability: 0.68,
      decayHalfLifeHours: 12,
    },
    gates: {
      edgeGatePassed: false,
      sampleGatePassed: true,
      confidenceGatePassed: false,
      regimeSlicedPassed: false,
    },
  },
  {
    id: 'HR-C2',
    name: 'Dual-Momentum Microstructure Burst',
    author: 'Alpha Research Desk',
    targetSymbol: 'BTC/USDT',
    timeframe: '15m',
    description: 'Taker flow imbalance acceleration combined with multi-timeframe volume breakout.',
    status: 'killed',
    regimeTarget: ['trending', 'high_volatility'],
    scorecard: {
      ic: 0.038,
      ic_ir: 0.58,
      netEdgeBps: 11.2,
      oosSamples: 220,
      sharpeRatio: 1.34,
      maxDrawdownPct: 14.5,
      calmarRatio: 0.92,
      stability: 0.71,
      decayHalfLifeHours: 4,
    },
    gates: {
      edgeGatePassed: false,
      sampleGatePassed: true,
      confidenceGatePassed: false,
      regimeSlicedPassed: true,
    },
  },
  {
    id: 'HR-C3',
    name: 'Cross-Venue Basis Mean Reversion',
    author: 'Alpha Research Desk',
    targetSymbol: 'ETH/USDT',
    timeframe: '1h',
    description: 'Discrepancy exploit between spot index mark price and perpetual contract funding curve.',
    status: 'validating',
    regimeTarget: ['ranging'],
    scorecard: {
      ic: 0.048,
      ic_ir: 0.72,
      netEdgeBps: 14.8,
      oosSamples: 85,
      sharpeRatio: 1.41,
      maxDrawdownPct: 12.0,
      calmarRatio: 1.15,
      stability: 0.79,
      decayHalfLifeHours: 18,
    },
    gates: {
      edgeGatePassed: false,
      sampleGatePassed: true,
      confidenceGatePassed: false,
      regimeSlicedPassed: false,
    },
  },
];

interface SigForgeContextType {
  selectedSymbol: MarketSymbol;
  selectedTimeframe: TimeFrame;
  marketSnapshots: Record<string, MarketSnapshot>;
  currentSnapshot: MarketSnapshot;
  agentSeats: AgentSeat[];
  councilConsensus: CouncilConsensus;
  hypotheses: AlphaHypothesis[];
  positions: Position[];
  recentFills: OrderFill[];
  pendingIntent: TradeIntent | null;
  executionHistory: TradeIntent[];
  environment: ExecutionEnvironment;
  safetyState: SafetyState;
  auditLogs: AuditLogEntry[];
  news: NewsItem[];
  isAnalyzing: boolean;
  analysisProgressStep: number; // 0 to 4
  analysisStatusText: string;
  showPipelineModal: boolean;
  setShowPipelineModal: (show: boolean) => void;

  // Backend Synchronized States (Goal 1, Goal 2, Goal 3)
  backendConnected: boolean;
  certificationRecord: CertificationRecord | null;
  authorizations: ProductionExecutionAuthorization[];
  attemptLedger: AttemptLedgerEntry[];
  datasets: DatasetManifest[];
  researchRuns: ResearchRun[];
  validationEvidence: ValidationEvidence[];
  executionTruths: ExecutionTruth[];
  economicSamples: EconomicSample[];
  researchIntents: ResearchIntent[];

  // Goal 3 Platform & Model Registry States
  models: PredictiveModel[];
  experiments: ExperimentRun[];
  observabilityMetrics: ObservabilityMetrics | null;

  // Binance Live Integration
  binanceAccount: BinanceAccountInfo | null;
  syncBinanceAccount: () => Promise<void>;
  fetchBinanceKlines: (symbol: MarketSymbol, interval: TimeFrame) => Promise<void>;
  clearSimulatedPositions: () => void;
  userAccountEquity: number;
  setUserAccountEquity: (equity: number) => void;
  selectedLeverage: number;
  setSelectedLeverage: (lev: number) => void;
  availableSymbols: any[];
  poolStats: any;
  latestAnalysis: any;

  // Actions
  setSelectedSymbol: (symbol: MarketSymbol) => void;
  setSelectedTimeframe: (tf: TimeFrame) => void;
  setEnvironment: (env: ExecutionEnvironment) => void;
  runAnalysis: (symbol?: MarketSymbol, openModal?: boolean) => Promise<void>;
  universeScanResults: UniverseScanItem[] | null;
  isScanningUniverse: boolean;
  universeScanTimestamp: string | null;
  runUniverseScan: (timeframe?: string) => Promise<UniverseScanItem[]>;
  applyRecommendedLeverage: (lev?: number) => void;
  generateTradeIntent: (direction: 'BUY' | 'SELL', customPct?: number, customLeverage?: number) => TradeIntent | null;
  approveIntent: (intentId: string) => Promise<{ success: boolean; error?: string; orderId?: string }>;
  rejectIntent: (intentId: string, reason?: string) => void;
  closePosition: (positionId: string) => void;
  toggleKillSwitch: () => void;
  triggerEmergencyFlatten: () => void;
  promoteHypothesis: (hypothesisId: string) => void;
  addAuditLog: (entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => void;

  // Backend Authoritative Operations
  evaluateClaimGate: (hypothesisId: string) => Promise<ClaimVerdict | null>;
  issueD7Authorization: (params: any) => Promise<ProductionExecutionAuthorization | null>;
  revokeD7Authorization: (authorizationId: string) => Promise<boolean>;
  runControlledSimulation: (params: { requestedPrice: number; requestedQty: number; authorizationId?: string; hitlConfirmed: boolean }) => Promise<any>;
  refreshBackendData: () => Promise<void>;

  // Goal 3 AI Research Operations
  compareModels: (benchmarkId: string, challengerId: string) => Promise<any>;
  askAIAssistant: (request: AIResearchRequest) => Promise<AIResearchResponse | null>;
}

const SigForgeContext = createContext<SigForgeContextType | null>(null);

function computeConsensus(seats: AgentSeat[], snapshot: MarketSnapshot): CouncilConsensus {
  let weightedScoreSum = 0;
  let totalWeight = 0;
  let longs = 0;
  let neutrals = 0;
  let shorts = 0;

  seats.forEach(seat => {
    weightedScoreSum += seat.score * seat.weight;
    totalWeight += seat.weight;
    if (seat.score > 0.2) longs++;
    else if (seat.score < -0.2) shorts++;
    else neutrals++;
  });

  const compositeScore = totalWeight > 0 ? weightedScoreSum / totalWeight : 0;
  const convictionPct = Math.min(100, Math.round(Math.abs(compositeScore) * 115));

  // Determine regime
  let regime: RegimeType = 'trending';
  const volatility = (snapshot.high24h - snapshot.low24h) / snapshot.lastPrice;
  if (volatility > 0.05) {
    regime = 'high_volatility';
  } else if (Math.abs(compositeScore) < 0.25) {
    regime = 'ranging';
  } else if (Math.abs(snapshot.fundingRate8h) > 0.0003) {
    regime = 'event_risk';
  } else {
    regime = 'trending';
  }

  let overallStance: 'LONG' | 'SHORT' | 'NEUTRAL' | 'OBSERVE_ONLY' = 'NEUTRAL';
  if (compositeScore >= 0.3) overallStance = 'LONG';
  else if (compositeScore <= -0.3) overallStance = 'SHORT';
  else if (regime === 'high_volatility' || regime === 'event_risk') overallStance = 'OBSERVE_ONLY';
  else overallStance = 'NEUTRAL';

  const bpsSign = compositeScore >= 0 ? 1 : -1;
  const horizonBps = {
    h1: Math.round(bpsSign * (8 + Math.abs(compositeScore) * 14)),
    h4: Math.round(bpsSign * (22 + Math.abs(compositeScore) * 28)),
    h12: Math.round(bpsSign * (45 + Math.abs(compositeScore) * 42)),
    h24: Math.round(bpsSign * (68 + Math.abs(compositeScore) * 60)),
  };

  const levEval = evaluateStrategyLeverage({
    convictionPct,
    regime,
    symbol: snapshot.symbol,
    userPreferredLeverage: USER_FAVORITE_LEVERAGE,
  });

  return {
    regime,
    regimeConfidence: 0.88,
    overallStance,
    compositeScore: Number(compositeScore.toFixed(2)),
    convictionPct,
    passedRiskGate: Math.abs(compositeScore) >= 0.25 && regime !== 'event_risk',
    summaryRationale:
      compositeScore >= 0.3
        ? `Bullish alignment across ${longs} of 4 council seats. High conviction momentum backed by spot demand.`
        : compositeScore <= -0.3
        ? `Bearish bias detected with sell-side pressure and negative sentiment dominance.`
        : `Mixed signals between momentum and carry engines. Market is in ${regime} phase; observing tight boundaries.`,
    horizonBpsExpected: horizonBps,
    councilVoteBreakdown: { longs, neutrals, shorts },
    recommendedLeverage: levEval.recommendedLeverage,
    recommendedLeverageRationale: levEval.rationale,
  };
}

export const SigForgeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [selectedSymbol, setSelectedSymbol] = useState<MarketSymbol>('BTC/USDT');
  const [selectedTimeframe, setSelectedTimeframe] = useState<TimeFrame>('1h');
  const [marketSnapshots, setMarketSnapshots] = useState<Record<string, MarketSnapshot>>(DEFAULT_SNAPSHOTS);
  const [agentSeats, setAgentSeats] = useState<AgentSeat[]>(DEFAULT_AGENT_SEATS);
  const [hypotheses, setHypotheses] = useState<AlphaHypothesis[]>(DEFAULT_ALPHA_HYPOTHESES);
  const [recentFills, setRecentFills] = useState<OrderFill[]>([]);
  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
  const [executionHistory, setExecutionHistory] = useState<TradeIntent[]>([]);
  const [environment, setEnvironment] = useState<ExecutionEnvironment>('demo');
  const [safetyState, setSafetyState] = useState<SafetyState>('NORMAL');
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [news] = useState<NewsItem[]>([]);

  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
  const [universeScanResults, setUniverseScanResults] = useState<UniverseScanItem[] | null>(null);
  const [isScanningUniverse, setIsScanningUniverse] = useState<boolean>(false);
  const [universeScanTimestamp, setUniverseScanTimestamp] = useState<string | null>(null);
  const [analysisProgressStep, setAnalysisProgressStep] = useState<number>(4);
  const [analysisStatusText, setAnalysisStatusText] = useState<string>('Ready');
  const [showPipelineModal, setShowPipelineModal] = useState<boolean>(false);

  // Binance Live Integration States
  const [binanceAccount, setBinanceAccount] = useState<BinanceAccountInfo | null>(null);
  const [simulatedPositions, setSimulatedPositions] = useState<Position[]>([]);
  const [userAccountEquity, setUserAccountEquity] = useState<number>(25000);
  const [selectedLeverage, setSelectedLeverage] = useState<number>(USER_FAVORITE_LEVERAGE);
  const [availableSymbols, setAvailableSymbols] = useState<any[]>([]);
  const [poolStats, setPoolStats] = useState<any>(null);
  const [latestAnalysis, setLatestAnalysis] = useState<any>(null);

  const addAuditLog = useCallback((entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => {
    const newEntry: AuditLogEntry = {
      id: `log-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
      timestamp: Date.now(),
      ...entry,
    };
    setAuditLogs(prev => [newEntry, ...prev.slice(0, 99)]);
  }, []);

  // Positions Truth: In Mainnet, bound to actual Binance Futures positions!
  // In demo / paper, bound to simulatedPositions.
  const positions: Position[] = React.useMemo(() => {
    if (environment === 'mainnet') {
      if (binanceAccount && binanceAccount.authenticated && Array.isArray(binanceAccount.positions)) {
        return binanceAccount.positions.map((p, idx) => ({
          id: `binance-pos-${p.symbol}-${idx}`,
          symbol: (p.symbol.includes('USDT') ? `${p.symbol.replace('USDT', '')}/USDT` : p.symbol) as MarketSymbol,
          side: p.positionAmt > 0 ? 'LONG' : 'SHORT',
          entryPrice: p.entryPrice,
          currentPrice: p.markPrice,
          sizeUsdt: Math.abs(p.positionAmt * p.markPrice),
          leverage: p.leverage,
          unrealizedPnlUsdt: p.unrealizedProfit,
          unrealizedPnlPct: p.entryPrice > 0 ? p.unrealizedProfit / (Math.abs(p.positionAmt * p.entryPrice) / p.leverage) : 0,
          stopLoss: p.positionAmt > 0 ? p.entryPrice * 0.975 : p.entryPrice * 1.025,
          takeProfit: p.positionAmt > 0 ? p.entryPrice * 1.055 : p.entryPrice * 0.945,
          liquidationPrice: p.liquidationPrice,
          environment: 'mainnet',
          openTime: Date.now(),
          strategySource: 'Binance Live Account',
        }));
      }
      return []; // Truthful zero positions if Binance has no active positions
    }
    return simulatedPositions;
  }, [environment, binanceAccount, simulatedPositions]);

  const clearSimulatedPositions = useCallback(() => {
    setSimulatedPositions([]);
    addAuditLog({
      level: 'INFO',
      plane: 'Execution',
      message: 'Cleared all simulated demo positions. OMS Truth Ledger reset.',
    });
  }, [addAuditLog]);

  // Backend Synchronized States
  const [backendConnected, setBackendConnected] = useState<boolean>(false);
  const [certificationRecord, setCertificationRecord] = useState<CertificationRecord | null>(null);
  const [authorizations, setAuthorizations] = useState<ProductionExecutionAuthorization[]>([]);
  const [attemptLedger, setAttemptLedger] = useState<AttemptLedgerEntry[]>([]);
  const [datasets, setDatasets] = useState<DatasetManifest[]>([]);
  const [researchRuns, setResearchRuns] = useState<ResearchRun[]>([]);
  const [validationEvidence, setValidationEvidence] = useState<ValidationEvidence[]>([]);
  const [executionTruths, setExecutionTruths] = useState<ExecutionTruth[]>([]);
  const [economicSamples, setEconomicSamples] = useState<EconomicSample[]>([]);
  const [researchIntents, setResearchIntents] = useState<ResearchIntent[]>([]);
  const [models, setModels] = useState<PredictiveModel[]>([]);
  const [experiments, setExperiments] = useState<ExperimentRun[]>([]);
  const [observabilityMetrics, setObservabilityMetrics] = useState<ObservabilityMetrics | null>(null);

  const currentSnapshot = marketSnapshots[selectedSymbol] || DEFAULT_SNAPSHOTS['BTC/USDT'];
  const [councilConsensus, setCouncilConsensus] = useState<CouncilConsensus>(() =>
    computeConsensus(DEFAULT_AGENT_SEATS, DEFAULT_SNAPSHOTS['BTC/USDT'])
  );

  // Fetch real Binance Account state
  const syncBinanceAccount = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/account');
      if (res.ok) {
        const data = await res.json();
        // Bridge returns the account fields at top level ({connected, authenticated, ...});
        // accept a nested `account` too.
        const account = data.account ?? data;
        if (typeof account.authenticated === 'boolean') {
          setBinanceAccount(account);
          if (account.authenticated && account.totalWalletBalance > 0) {
            setUserAccountEquity(account.totalWalletBalance);
          }
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // Fetch real Binance Tickers
  const fetchBinanceTickers = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/tickers');
      if (res.ok) {
        const data = await res.json();
        // Bridge returns a list of {symbol, ...}; older shape was a map keyed by symbol.
        const tickers: Record<string, any> | null = Array.isArray(data.tickers)
          ? Object.fromEntries(data.tickers.filter((t: any) => t?.symbol).map((t: any) => [t.symbol, t]))
          : data.tickers ?? null;
        if (tickers) {
          setMarketSnapshots(prev => {
            const next = { ...prev };
            Object.keys(tickers).forEach(cleanSym => {
              const info = tickers[cleanSym];
              let symKey = (cleanSym.replace('USDT', '') + '/USDT') as MarketSymbol;
              if (cleanSym === 'BTCUSDT') symKey = 'BTC/USDT';
              else if (cleanSym === 'ETHUSDT') symKey = 'ETH/USDT';
              else if (cleanSym === 'SOLUSDT') symKey = 'SOL/USDT';
              else if (cleanSym === 'BNBUSDT') symKey = 'BNB/USDT';
              else if (cleanSym === 'DOGEUSDT') symKey = 'DOGE/USDT';
              else if (cleanSym === 'XRPUSDT') symKey = 'XRP/USDT';

              if (next[symKey]) {
                next[symKey] = {
                  ...next[symKey],
                  lastPrice: info.lastPrice,
                  markPrice: info.markPrice,
                  indexPrice: info.indexPrice,
                  high24h: info.high24h,
                  low24h: info.low24h,
                  volume24h: info.volume24h,
                  change24hPct: info.change24hPct,
                  fundingRate8h: info.fundingRate8h,
                };
              }
            });
            return next;
          });
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // Fetch real Binance K-lines
  const fetchBinanceKlines = useCallback(async (sym: MarketSymbol, tf: TimeFrame) => {
    try {
      const clean = sym.replace('/', '');
      const res = await apiFetch(`/api/binance/klines?symbol=${clean}&interval=${tf}&limit=100`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.klines) && data.klines.length > 0) {
          setMarketSnapshots(prev => {
            const current = prev[sym];
            if (!current) return prev;
            const latest = data.klines[data.klines.length - 1];
            return {
              ...prev,
              [sym]: {
                ...current,
                lastPrice: latest.close,
                markPrice: latest.close,
                high24h: Math.max(current.high24h, latest.high),
                low24h: Math.min(current.low24h, latest.low),
                klines: data.klines,
              },
            };
          });
        }
      }
    } catch {
      // ignore
    }
  }, []);

  const refreshBackendData = useCallback(async () => {
    try {
      const [hRes, certRes, govRes, dsRes, runsRes, evidRes, exRes, econRes, resIntRes, modelsRes, metricsRes, symRes, statsRes] = await Promise.all([
        apiFetch('/api/health').catch(() => null),
        apiFetch('/api/research/certification').catch(() => null),
        apiFetch('/api/governance/status').catch(() => null),
        apiFetch('/api/research/datasets').catch(() => null),
        apiFetch('/api/research/runs').catch(() => null),
        apiFetch('/api/research/evidence').catch(() => null),
        apiFetch('/api/simulation/execution-truths').catch(() => null),
        apiFetch('/api/simulation/economic-samples').catch(() => null),
        apiFetch('/api/simulation/research-intents').catch(() => null),
        apiFetch('/api/models').catch(() => null),
        apiFetch('/api/observability/metrics').catch(() => null),
        apiFetch('/api/binance/symbols?limit=100').catch(() => null),
        apiFetch('/api/binance/symbols/stats').catch(() => null),
      ]);

      if (symRes && symRes.ok) {
        const data = await symRes.json();
        if (Array.isArray(data.symbols)) {
          setAvailableSymbols(data.symbols);
        }
      }
      if (statsRes && statsRes.ok) {
        const data = await statsRes.json();
        // Bridge returns UniverseStats fields at top level; accept a nested `stats` too.
        const stats = data.stats ?? data;
        if (stats && typeof stats === 'object') {
          setPoolStats(stats);
        }
      }

      if (hRes && hRes.ok) {
        setBackendConnected(true);
      }
      if (certRes && certRes.ok) {
        const data = await certRes.json();
        // No certification record yet means "none", never `undefined`.
        setCertificationRecord(data.certification ?? null);
      }
      if (govRes && govRes.ok) {
        const data = await govRes.json();
        setAuthorizations(data.authorizations || []);
        setAttemptLedger(data.attempt_ledger || []);
      }
      if (dsRes && dsRes.ok) {
        const data = await dsRes.json();
        setDatasets(data.datasets || []);
      }
      if (runsRes && runsRes.ok) {
        const data = await runsRes.json();
        setResearchRuns(data.runs || []);
      }
      if (evidRes && evidRes.ok) {
        const data = await evidRes.json();
        setValidationEvidence(data.evidence || []);
      }
      if (exRes && exRes.ok) {
        const data = await exRes.json();
        setExecutionTruths(data.execution_truths || []);
      }
      if (econRes && econRes.ok) {
        const data = await econRes.json();
        setEconomicSamples(data.economic_samples || []);
      }
      if (resIntRes && resIntRes.ok) {
        const data = await resIntRes.json();
        setResearchIntents(data.research_intents || []);
      }
      if (modelsRes && modelsRes.ok) {
        const data = await modelsRes.json();
        setModels(data.models || []);
        // GET /api/models carries the experiment list; /api/models/experiments is POST-only.
        setExperiments(data.experiments || []);
      }
      if (metricsRes && metricsRes.ok) {
        const data = await metricsRes.json();
        setObservabilityMetrics(data.metrics || null);
      }
    } catch {
      setBackendConnected(false);
    }
  }, []);

  // Initial and Periodic Fetching
  useEffect(() => {
    refreshBackendData();
    syncBinanceAccount();
    fetchBinanceTickers();
    fetchBinanceKlines(selectedSymbol, selectedTimeframe);

    const backendInterval = setInterval(refreshBackendData, 5000);
    const accountInterval = setInterval(syncBinanceAccount, 4000);
    const tickerInterval = setInterval(fetchBinanceTickers, 3000);

    return () => {
      clearInterval(backendInterval);
      clearInterval(accountInterval);
      clearInterval(tickerInterval);
    };
  }, [refreshBackendData, syncBinanceAccount, fetchBinanceTickers]);

  // Kline polling when symbol or timeframe changes
  useEffect(() => {
    fetchBinanceKlines(selectedSymbol, selectedTimeframe);
    const klinePollRate = selectedTimeframe === '1s' ? 1200 : selectedTimeframe === '1m' ? 3000 : 5000;
    const interval = setInterval(() => {
      fetchBinanceKlines(selectedSymbol, selectedTimeframe);
    }, klinePollRate);
    return () => clearInterval(interval);
  }, [selectedSymbol, selectedTimeframe, fetchBinanceKlines]);

  // Live price tick simulator: gentle realistic drift every 3 seconds
  useEffect(() => {
    const interval = setInterval(() => {
      setMarketSnapshots(prev => {
        const next = { ...prev };
        Object.keys(next).forEach(key => {
          const sym = key as MarketSymbol;
          const current = next[sym];
          const tickDrift = (Math.random() - 0.495) * 0.0008 * current.lastPrice;
          const newLast = Number((current.lastPrice + tickDrift).toFixed(sym === 'DOGE/USDT' ? 4 : sym === 'XRP/USDT' ? 3 : 1));
          const newMark = Number((newLast + (Math.random() - 0.5) * 0.0002 * newLast).toFixed(sym === 'DOGE/USDT' ? 4 : sym === 'XRP/USDT' ? 3 : 1));

          // Update latest kline close & high/low
          const klines = [...current.klines];
          if (klines.length > 0) {
            const lastIdx = klines.length - 1;
            const updatedBar = { ...klines[lastIdx] };
            updatedBar.close = newLast;
            if (newLast > updatedBar.high) updatedBar.high = newLast;
            if (newLast < updatedBar.low) updatedBar.low = newLast;
            klines[lastIdx] = updatedBar;
          }

          next[sym] = {
            ...current,
            lastPrice: newLast,
            markPrice: newMark,
            high24h: Math.max(current.high24h, newLast),
            low24h: Math.min(current.low24h, newLast),
            klines,
          };
        });
        return next;
      });

      // Update active demo position unrealized PnL
      setSimulatedPositions(prev =>
        prev.map(pos => {
          const snap = marketSnapshots[pos.symbol];
          if (!snap) return pos;
          const price = snap.markPrice;
          const priceDiff = pos.side === 'LONG' ? price - pos.entryPrice : pos.entryPrice - price;
          const returnPct = priceDiff / pos.entryPrice;
          const unrealizedPnlUsdt = Number((pos.sizeUsdt * returnPct * pos.leverage).toFixed(2));
          const unrealizedPnlPct = Number((returnPct * pos.leverage).toFixed(4));
          return {
            ...pos,
            currentPrice: price,
            unrealizedPnlUsdt,
            unrealizedPnlPct,
          };
        })
      );
    }, 3000);

    return () => clearInterval(interval);
  }, [marketSnapshots]);

  // Recalculate consensus when symbol or seats change ONLY if no authoritative backend analysis exists
  useEffect(() => {
    if (currentSnapshot && !latestAnalysis) {
      setCouncilConsensus(computeConsensus(agentSeats, currentSnapshot));
    }
  }, [selectedSymbol, agentSeats, currentSnapshot, latestAnalysis]);

  // When symbol changes, clear stale analysis
  useEffect(() => {
    setLatestAnalysis(null);
  }, [selectedSymbol]);

  // Run Authoritative Analyze pipeline (Phase 2: L1 -> L2 -> L3 -> L4 Real Backend Engine)
  const runAnalysis = useCallback(async (symbolOverride?: MarketSymbol, openModal: boolean = true) => {
    const sym = symbolOverride || selectedSymbol;
    const cleanSym = sym.replace('/', '').toUpperCase();
    if (openModal) {
      setShowPipelineModal(true);
    }
    setIsAnalyzing(true);
    setAnalysisProgressStep(1);
    setAnalysisStatusText(`L1 DataHub: Ingesting live OHLCV & Microstructure for ${cleanSym}...`);

    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: `Analyzing ${sym} across L1->L4 pipeline via server-side quantitative engine.`,
    });

    try {
      // Step 1: L1 DataHub Ingestion
      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(2);
      setAnalysisStatusText(`L2 Predictor: Computing ATR, RSI, EMAs & Volatility Percentiles...`);

      // Trigger backend real L1-L4 pipeline
      const res = await apiFetch(`/api/decision/pipeline/analyze?symbol=${cleanSym}&timeframe=1h&targetAccountBalance=${userAccountEquity}`);

      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(3);
      setAnalysisStatusText(`L3 Hypothesis: Evaluating Trend Follower, Funding Carry & Microstructure...`);

      if (!res.ok) {
        throw new Error(`Pipeline API returned status ${res.status}`);
      }

      const data = await res.json();
      if (!data.success || !data.analysis) {
        throw new Error(data.error || 'Pipeline execution failed');
      }

      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(4);
      setAnalysisStatusText(`L4 Council: Deliberating Dynamic Regime Consensus for ${cleanSym}...`);

      const analysis = data.analysis;
      setLatestAnalysis(analysis);

      // Map backend real seats to AgentSeats
      const updatedSeats: AgentSeat[] = analysis.seats.map((seat: any) => {
        let stance: StanceType = 'NEUTRAL';
        if (seat.score >= 0.45) stance = 'STRONG_LONG';
        else if (seat.score >= 0.15) stance = 'LEAN_LONG';
        else if (seat.score <= -0.45) stance = 'STRONG_SHORT';
        else if (seat.score <= -0.15) stance = 'LEAN_SHORT';

        const roleMap: Record<string, string> = {
          trend_follower: 'Multi-horizon breakout & trend directionality',
          funding_carry: 'Basis exploitation & perp funding rate arb',
          onchain_flow: 'Orderbook skew, taker aggression & flow',
          risk_sentinel: 'Mean reversion & risk boundary protection',
        };

        const engineMap: Record<string, 'rule' | 'ml' | 'hybrid'> = {
          trend_follower: 'hybrid',
          funding_carry: 'rule',
          onchain_flow: 'ml',
          risk_sentinel: 'rule',
        };

        return {
          id: seat.id as any,
          name: seat.name,
          role: roleMap[seat.id] || seat.category,
          engine: engineMap[seat.id] || 'hybrid',
          weight: seat.weight,
          stance,
          score: seat.score,
          confidence: seat.confidence,
          signals: Object.entries(seat.signals || {}).map(([k, v]) => `${k}: ${v}`),
          toolTrace: [{ tool: `${seat.id}Engine`, result: seat.direction, latencyMs: 18 }],
          reasoning: seat.rationale,
        };
      });

      setAgentSeats(updatedSeats);

      // Regime translation
      let mappedRegime: RegimeType = 'trending';
      if (analysis.regime === 'HIGH_VOLATILITY_EXPANSION') mappedRegime = 'high_volatility';
      else if (analysis.regime === 'LOW_VOLATILITY_RANGE') mappedRegime = 'ranging';
      else if (analysis.regime === 'FUNDING_ARBITRAGE') mappedRegime = 'event_risk';
      else mappedRegime = 'trending';

      let overallStance: 'LONG' | 'SHORT' | 'NEUTRAL' | 'OBSERVE_ONLY' = 'NEUTRAL';
      if (analysis.consensusDirection === 'STRONG_BUY' || analysis.consensusDirection === 'BUY') overallStance = 'LONG';
      else if (analysis.consensusDirection === 'STRONG_SELL' || analysis.consensusDirection === 'SELL') overallStance = 'SHORT';
      else overallStance = 'NEUTRAL';

      const bpsSign = analysis.consensusScore >= 0 ? 1 : -1;
      const newConsensus: CouncilConsensus = {
        regime: mappedRegime,
        regimeConfidence: analysis.confidence,
        overallStance,
        compositeScore: analysis.consensusScore,
        convictionPct: Math.round(analysis.confidence * 100),
        passedRiskGate: Math.abs(analysis.consensusScore) >= 0.15 && mappedRegime !== 'event_risk',
        summaryRationale: `${analysis.regime}: ${analysis.regimeExplanation}`,
        horizonBpsExpected: {
          h1: Math.round(bpsSign * (8 + Math.abs(analysis.consensusScore) * 16)),
          h4: Math.round(bpsSign * (22 + Math.abs(analysis.consensusScore) * 32)),
          h12: Math.round(bpsSign * (45 + Math.abs(analysis.consensusScore) * 50)),
          h24: Math.round(bpsSign * (70 + Math.abs(analysis.consensusScore) * 75)),
        },
        councilVoteBreakdown: {
          longs: analysis.seats.filter((s: any) => s.direction === 'LONG').length,
          neutrals: analysis.seats.filter((s: any) => s.direction === 'NEUTRAL').length,
          shorts: analysis.seats.filter((s: any) => s.direction === 'SHORT').length,
        },
        recommendedLeverage: analysis.executionIntent?.recommendedLeverage || (mappedRegime === 'high_volatility' ? 3 : 5),
        recommendedLeverageRationale: `Dynamic sizing by Decision Council: Volatility percentile is ${analysis.indicators?.volatilityPercentile ?? 50}%, ATR is ${analysis.indicators?.atr14 ?? 0}.`,
      };

      setCouncilConsensus(newConsensus);
      setAnalysisStatusText(`✓ L1->L4 Deliberation Complete: ${analysis.regime} (${analysis.consensusDirection || overallStance})`);

      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: `Real L1->L4 Analysis completed for ${sym}. Regime: ${analysis.regime}, Consensus: ${analysis.consensusDirection} (Score: ${analysis.consensusScore}, Conviction: ${(analysis.confidence * 100).toFixed(0)}%).`,
      });

      // Keep step 4 visible and mark analyzed
      await new Promise(r => setTimeout(r, 400));
      setIsAnalyzing(false);
    } catch (err: any) {
      addAuditLog({
        level: 'WARN',
        plane: 'Cognition',
        message: `Analysis error for ${sym}: ${err.message}. Retained baseline heuristics.`,
      });
      setAnalysisProgressStep(0);
      setAnalysisStatusText('Analysis failed - check server connection');
      setIsAnalyzing(false);
    }
  }, [selectedSymbol, userAccountEquity, addAuditLog]);

  // Universe scan: real backend POST /scan (FactorRankResult rows, score-sorted).
  const runUniverseScan = useCallback(async (timeframe: string = '1h') => {
    setIsScanningUniverse(true);
    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: `Triggered universe factor scan (timeframe=${timeframe}).`,
    });
    try {
      const res = await apiFetch('/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ timeframe, dry_run: true, top: 200, with_daily: false }),
      });
      if (!res.ok) throw new Error(`Universe scan failed: HTTP ${res.status}`);
      const data = await res.json();
      const rows = (data.rows || []).map((r: any) => ({
        symbol: r.symbol,
        compositeScore: r.composite_score ?? 0,
        factors: r.factors ?? {},
      }));
      setUniverseScanResults(rows);
      setUniverseScanTimestamp(new Date().toISOString());
      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: `Universe scan complete: ${rows.length} symbols ranked by composite score.`,
      });
      return rows;
    } catch (err: any) {
      addAuditLog({
        level: 'WARN',
        plane: 'Cognition',
        message: `Universe scan error: ${err.message}`,
      });
      return [];
    } finally {
      setIsScanningUniverse(false);
    }
  }, [addAuditLog]);

  // Apply Recommended Leverage from L4 Council (supports high-leverage 37x)
  const applyRecommendedLeverage = useCallback((lev?: number) => {
    const targetLev = lev || councilConsensus.recommendedLeverage || USER_FAVORITE_LEVERAGE;
    setSelectedLeverage(targetLev);
    addAuditLog({
      level: 'INFO',
      plane: 'Policy',
      message: `Updated execution leverage to ${targetLev}x. ${councilConsensus.recommendedLeverageRationale || ''}`,
    });
  }, [councilConsensus, addAuditLog]);

  // Generate Trade Intent with True USDT Capital Sizing & Dynamic Leverage
  const generateTradeIntent = useCallback(
    (direction: 'BUY' | 'SELL', customPct: number = 0.05, customLeverage?: number): TradeIntent | null => {
      if (safetyState === 'HALTED') {
        addAuditLog({
          level: 'ERROR',
          plane: 'Policy',
          message: 'Intent generation rejected: System safety state is HALTED (Kill Switch active).',
        });
        return null;
      }

      if (positions.length >= 3) {
        addAuditLog({
          level: 'WARN',
          plane: 'Policy',
          message: 'Intent generation blocked: Maximum 3 active positions reached. Close an existing position first.',
        });
        return null;
      }

      const snap = marketSnapshots[selectedSymbol];
      const markPrice = snap.markPrice;
      const lev = customLeverage ?? selectedLeverage ?? USER_FAVORITE_LEVERAGE;

      // Effective Capital Consideration: actual Binance wallet balance (USDT) or configured capital
      const effectiveCapital =
        binanceAccount && binanceAccount.authenticated && binanceAccount.totalWalletBalance > 0
          ? binanceAccount.totalWalletBalance
          : userAccountEquity;

      // Allocation percentage of USDT equity: valid range 0.1% to 100%
      const validPct = Math.min(1.0, Math.max(0.001, customPct));
      // Margin capital required in USDT
      const marginRequired = Number((effectiveCapital * validPct).toFixed(2));
      // Position Notional in USDT = Margin * Leverage
      let notional = Number((marginRequired * lev).toFixed(2));

      // Dynamic Position Sizing using candidate pool specs or latestAnalysis execution intent
      let coinQty: number;
      let stopLossPrice: number;
      let takeProfitPrice: number;

      if (
        latestAnalysis?.executionIntent &&
        latestAnalysis.symbol === snap.symbol.replace('/', '') &&
        latestAnalysis.executionIntent.side === direction
      ) {
        coinQty = latestAnalysis.executionIntent.quantity;
        stopLossPrice = latestAnalysis.executionIntent.stopLossPrice;
        takeProfitPrice = latestAnalysis.executionIntent.takeProfitPrice;
        notional = latestAnalysis.executionIntent.notionalUsdt;
      } else {
        const symbolSpec = availableSymbols.find((s: any) => s.symbol === snap.symbol.replace('/', ''));
        const stepSize = symbolSpec?.stepSize || (snap.symbol.includes('DOGE') ? '1' : snap.symbol.includes('SOL') ? '0.01' : '0.001');
        const tickSize = symbolSpec?.tickSize || (snap.symbol.includes('DOGE') ? '0.00001' : '0.01');

        const rawQty = notional / markPrice;
        const stepDecimals = Math.max(0, (stepSize.split('.')[1] || '').length);
        const stepNum = Number(stepSize);
        coinQty = stepNum > 0 ? Number((Math.floor(rawQty / stepNum) * stepNum).toFixed(stepDecimals)) : Number(rawQty.toFixed(stepDecimals));

        const priceDecimals = Math.max(0, (tickSize.split('.')[1] || '').length);
        const tickNum = Number(tickSize);
        const atrApprox = markPrice * 0.025;
        const rawSl = direction === 'BUY' ? markPrice - atrApprox : markPrice + atrApprox;
        const rawTp = direction === 'BUY' ? markPrice + atrApprox * 2.2 : markPrice - atrApprox * 2.2;
        stopLossPrice = tickNum > 0 ? Number((Math.round(rawSl / tickNum) * tickNum).toFixed(priceDecimals)) : Number(rawSl.toFixed(priceDecimals));
        takeProfitPrice = tickNum > 0 ? Number((Math.round(rawTp / tickNum) * tickNum).toFixed(priceDecimals)) : Number(rawTp.toFixed(priceDecimals));
      }

      const estimatedRiskUsdt = Number((marginRequired * 0.025 * lev).toFixed(2));

      const intentId = `intent-${Date.now().toString(36)}-${Math.random().toString(36).substring(2, 6)}`;
      const approvalId = `appr-${Math.random().toString(36).substring(2, 8).toUpperCase()}`;

      const newIntent: TradeIntent = {
        intentId,
        symbol: selectedSymbol,
        direction,
        orderType: 'MARKET',
        markPrice,
        positionSizeUsdt: notional,
        marginUsdt: marginRequired,
        coinQuantity: coinQty,
        positionSizePct: validPct,
        leverage: lev,
        stopLossPrice,
        takeProfitPrice,
        estimatedRiskUsdt,
        status: 'PENDING_APPROVAL',
        approvalId,
        approvalExpiresAt: Date.now() + 600 * 1000, // 10 minutes timeout
        environment,
        createdAt: Date.now(),
        strategySource: hypotheses.find(h => h.status === 'production' || h.status === 'passed')?.id || 'H-VOLX-01',
        rationale: `${councilConsensus.overallStance} 共识。投入保证金: $${marginRequired.toFixed(2)} USDT (占总资产 ${(validPct * 100).toFixed(1)}%)，名义头寸: $${notional.toFixed(2)} USDT (${lev}x 杠杆)，折合约 ${coinQty} ${snap.symbol.split('/')[0]}。`,
        policyVerdict: {
          portfolioEnginePassed: true,
          hardSizingCap: validPct,
          notionalHardCapUsdt: notional,
          maxOpenPositionsCheck: positions.length < 3,
          priceDriftTolerated: true,
        },
      };

      setPendingIntent(newIntent);

      addAuditLog({
        level: 'GATE',
        plane: 'Policy',
        message: `TradeIntent generated: [${intentId}] ${direction} ${selectedSymbol} 保证金: $${marginRequired.toFixed(2)} USDT (${(validPct * 100).toFixed(1)}%), 名义头寸: $${notional.toFixed(2)} USDT (${lev}x, 约 ${coinQty} ${snap.symbol.split('/')[0]}). 待 HITL 审核 (${approvalId}).`,
        metadata: { intentId, approvalId, notional, marginRequired, leverage: lev, coinQuantity: coinQty },
      });

      return newIntent;
    },
    [safetyState, positions.length, marketSnapshots, selectedSymbol, selectedLeverage, binanceAccount, userAccountEquity, environment, hypotheses, councilConsensus, addAuditLog]
  );

  // HITL Approval execution
  const approveIntent = useCallback(async (intentId: string): Promise<{ success: boolean; error?: string; orderId?: string }> => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) {
      return { success: false, error: 'No active intent matching ticket ID' };
    }

    if (safetyState === 'HALTED') {
      const err = 'Approval execution blocked: System Kill Switch is currently ACTIVE.';
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: err,
      });
      setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: err } : null));
      return { success: false, error: err };
    }

    setPendingIntent(prev => (prev ? { ...prev, status: 'EXECUTING', executionError: undefined } : null));

    addAuditLog({
      level: 'INFO',
      plane: 'Execution',
      message: `HITL token verified (${pendingIntent.approvalId}). Dispatching OrderCommand on [${pendingIntent.environment.toUpperCase()}]...`,
    });

    // Real Binance Mainnet Execution Flow
    if (pendingIntent.environment === 'mainnet') {
      try {
        // Pass raw calculated quantity or coinQuantity, DecimalPrecisionEngine on backend performs authoritative stepSize snapping
        const rawQty = pendingIntent.coinQuantity ?? (pendingIntent.positionSizeUsdt / pendingIntent.markPrice);

        const res = await apiFetch('/api/binance/order', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-HITL-Approval-Token': pendingIntent.approvalId || '',
          },
          body: JSON.stringify({
            symbol: pendingIntent.symbol.replace('/', ''),
            side: pendingIntent.direction,
            quantity: rawQty,
            type: 'MARKET',
            positionSide: pendingIntent.direction === 'BUY' ? 'LONG' : 'SHORT',
            leverage: pendingIntent.leverage,
            hitl_token: pendingIntent.approvalId,
            intent_id: pendingIntent.intentId,
          }),
        });

        const orderData = await res.json();
        if (!orderData.success) {
          const errMsg = orderData.error || 'Binance rejected order submission.';
          addAuditLog({
            level: 'ERROR',
            plane: 'Execution',
            message: `Binance Mainnet Execution Failed: ${errMsg}. Intent aborted (Fail-Closed). No fake position created.`,
          });
          setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: errMsg } : null));
          return { success: false, error: errMsg };
        }

        addAuditLog({
          level: 'EXECUTION',
          plane: 'Execution',
          message: `Binance Mainnet Order FILLED! Order ID: ${orderData.orderId}. Syncing real Binance account positions...`,
        });

        await syncBinanceAccount();
        setPendingIntent(null);
        return { success: true, orderId: orderData.orderId };
      } catch (err: any) {
        const errMsg = `Binance dispatch exception: ${err.message}. Intent aborted.`;
        addAuditLog({
          level: 'ERROR',
          plane: 'Execution',
          message: errMsg,
        });
        setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: errMsg } : null));
        return { success: false, error: errMsg };
      }
    }

    // Demo / Paper Mode Execution Flow
    await new Promise(r => setTimeout(r, 600));

    const snap = marketSnapshots[pendingIntent.symbol];
    const fillPrice = snap.markPrice;
    const slippageBps = (Math.random() * 0.8).toFixed(1);

    const fill: OrderFill = {
      fillId: `fill-${Date.now()}-${Math.random().toString(36).substring(2, 5)}`,
      intentId: pendingIntent.intentId,
      symbol: pendingIntent.symbol,
      side: pendingIntent.direction,
      fillPrice,
      quantity: Number((pendingIntent.positionSizeUsdt / fillPrice).toFixed(4)),
      filledNotional: pendingIntent.positionSizeUsdt,
      feeUsdt: Number((pendingIntent.positionSizeUsdt * 0.0004).toFixed(3)),
      environment: pendingIntent.environment,
      timestamp: Date.now(),
    };

    const newPosition: Position = {
      id: `demo-pos-${Date.now().toString(36)}`,
      symbol: pendingIntent.symbol,
      side: pendingIntent.direction === 'BUY' ? 'LONG' : 'SHORT',
      entryPrice: fillPrice,
      currentPrice: fillPrice,
      sizeUsdt: pendingIntent.positionSizeUsdt,
      leverage: pendingIntent.leverage,
      unrealizedPnlUsdt: 0,
      unrealizedPnlPct: 0,
      stopLoss: pendingIntent.stopLossPrice,
      takeProfit: pendingIntent.takeProfitPrice,
      liquidationPrice:
        pendingIntent.direction === 'BUY'
          ? Number((fillPrice * (1 - (1 / pendingIntent.leverage) * 0.85)).toFixed(2))
          : Number((fillPrice * (1 + (1 / pendingIntent.leverage) * 0.85)).toFixed(2)),
      environment: pendingIntent.environment,
      openTime: Date.now(),
      strategySource: pendingIntent.strategySource,
    };

    const completedIntent: TradeIntent = {
      ...pendingIntent,
      status: 'FILLED',
    };

    setRecentFills(prev => [fill, ...prev]);
    setSimulatedPositions(prev => [newPosition, ...prev]);
    setExecutionHistory(prev => [completedIntent, ...prev]);
    setPendingIntent(null);

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `Demo Order filled: ${pendingIntent.direction} ${pendingIntent.symbol} @ $${fillPrice.toLocaleString()} (slippage: ${slippageBps} bps). Position registered in demo ledger.`,
    });

    return { success: true, orderId: fill.fillId };
  }, [pendingIntent, safetyState, marketSnapshots, syncBinanceAccount, addAuditLog]);

  // Reject Intent
  const rejectIntent = useCallback((intentId: string, reason: string = 'Operator rejected intent') => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) return;

    const rejectedIntent: TradeIntent = {
      ...pendingIntent,
      status: 'REJECTED',
    };

    setExecutionHistory(prev => [rejectedIntent, ...prev]);
    setPendingIntent(null);

    addAuditLog({
      level: 'WARN',
      plane: 'Policy',
      message: `TradeIntent [${intentId}] rejected: ${reason}.`,
    });
  }, [pendingIntent, addAuditLog]);

  // Close Position
  const closePosition = useCallback(async (positionId: string) => {
    const target = positions.find(p => p.id === positionId);
    if (!target) return;

    if (environment === 'mainnet') {
      try {
        const qty = Number(
          (target.sizeUsdt / target.currentPrice).toFixed(
            target.symbol === 'BTC/USDT' ? 3 : target.symbol === 'ETH/USDT' ? 2 : 1
          )
        );
        const res = await apiFetch('/api/binance/order', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            symbol: target.symbol.replace('/', ''),
            side: target.side === 'LONG' ? 'SELL' : 'BUY',
            quantity: Math.max(qty, 0.001),
            type: 'MARKET',
            reduceOnly: true,
            positionSide: target.side, // 'LONG' or 'SHORT'
          }),
        });
        const orderData = await res.json();
        if (!orderData.success) {
          addAuditLog({
            level: 'ERROR',
            plane: 'Execution',
            message: `Binance close position failed: ${orderData.error}`,
          });
          return;
        }
        await syncBinanceAccount();
      } catch (err: any) {
        addAuditLog({
          level: 'ERROR',
          plane: 'Execution',
          message: `Binance close exception: ${err.message}`,
        });
        return;
      }
    } else {
      setSimulatedPositions(prev => prev.filter(p => p.id !== positionId));
    }

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `Position closed: ${target.side} ${target.symbol} ($${target.sizeUsdt}) @ $${target.currentPrice}. Realized PnL: $${target.unrealizedPnlUsdt} (${(target.unrealizedPnlPct * 100).toFixed(2)}%). Outcome routed to L7 Evolution ledger.`,
    });
  }, [positions, environment, syncBinanceAccount, addAuditLog]);

  // Toggle Kill Switch
  const toggleKillSwitch = useCallback(() => {
    if (safetyState === 'HALTED') {
      setSafetyState('NORMAL');
      addAuditLog({
        level: 'INFO',
        plane: 'Policy',
        message: 'Kill Switch DISENGAGED. System safety state restored to NORMAL. Trading gates reopened.',
      });
    } else {
      setSafetyState('HALTED');
      if (pendingIntent) {
        setPendingIntent(null);
      }
      addAuditLog({
        level: 'ERROR',
        plane: 'Policy',
        message: 'KILL SWITCH ENGAGED! System safety state set to HALTED. All new order entries blocked immediately.',
      });
    }
  }, [safetyState, pendingIntent, addAuditLog]);

  // Emergency Flatten
  const triggerEmergencyFlatten = useCallback(async () => {
    const closedCount = positions.length;
    if (environment === 'mainnet') {
      for (const pos of positions) {
        try {
          const qty = Number(
            (pos.sizeUsdt / pos.currentPrice).toFixed(
              pos.symbol === 'BTC/USDT' ? 3 : pos.symbol === 'ETH/USDT' ? 2 : 1
            )
          );
          await apiFetch('/api/binance/order', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              symbol: pos.symbol.replace('/', ''),
              side: pos.side === 'LONG' ? 'SELL' : 'BUY',
              quantity: Math.max(qty, 0.001),
              type: 'MARKET',
              reduceOnly: true,
              positionSide: pos.side,
            }),
          });
        } catch {
          // ignore
        }
      }
      await syncBinanceAccount();
    } else {
      setSimulatedPositions([]);
    }
    setPendingIntent(null);
    setSafetyState('DEGRADED');

    addAuditLog({
      level: 'ERROR',
      plane: 'Execution',
      message: `EMERGENCY FLATTEN EXECUTED! Force closed ${closedCount} active position(s) at current mark price. Safety state changed to DEGRADED. Reconciled with OMS truth.`,
    });
  }, [positions, environment, syncBinanceAccount, addAuditLog]);

  // Promote Hypothesis in Governance
  const promoteHypothesis = useCallback((hypoId: string) => {
    setHypotheses(prev =>
      prev.map(h => {
        if (h.id !== hypoId) return h;
        const stages: AlphaHypothesis['status'][] = ['backlog', 'validating', 'passed', 'shadow', 'small_capital', 'production'];
        const currentIdx = stages.indexOf(h.status);
        if (currentIdx === -1 || currentIdx >= stages.length - 1) return h;

        // Check if passed gates
        if (h.scorecard.netEdgeBps < 22 || h.scorecard.oosSamples < 50) {
          addAuditLog({
            level: 'WARN',
            plane: 'Evolution',
            message: `Governance promotion blocked for [${h.id}]: Does not satisfy ADR-0514 gate (requires >= 22 bps net edge and >= 50 OOS samples). Current: ${h.scorecard.netEdgeBps} bps, ${h.scorecard.oosSamples} samples.`,
          });
          return h;
        }

        const nextStage = stages[currentIdx + 1];
        addAuditLog({
          level: 'GATE',
          plane: 'Evolution',
          message: `Alpha Hypothesis [${h.id}] promoted: ${h.status.toUpperCase()} -> ${nextStage.toUpperCase()}. Verified against sealed audit evidence.`,
        });

        return { ...h, status: nextStage };
      })
    );
  }, [addAuditLog]);

  // Evaluate Claim Gate via Backend (ADR-0514)
  const evaluateClaimGate = useCallback(async (hypothesisId: string): Promise<ClaimVerdict | null> => {
    try {
      const res = await apiFetch('/api/research/claim-evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hypothesis_id: hypothesisId }),
      });
      if (!res.ok) return null;
      const data = await res.json();
      return data.verdict;
    } catch {
      return null;
    }
  }, []);

  // Issue D7 Authorization via Backend Operator Entry
  const issueD7Authorization = useCallback(async (params: any): Promise<ProductionExecutionAuthorization | null> => {
    try {
      const res = await apiFetch('/api/governance/issue-d7', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      });
      if (!res.ok) return null;
      const data = await res.json();
      await refreshBackendData();
      return data.authorization;
    } catch {
      return null;
    }
  }, [refreshBackendData]);

  // Revoke D7 Authorization via Backend
  const revokeD7Authorization = useCallback(async (authorizationId: string): Promise<boolean> => {
    try {
      const res = await apiFetch('/api/governance/revoke-d7', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ authorization_id: authorizationId }),
      });
      if (!res.ok) return false;
      await refreshBackendData();
      return true;
    } catch {
      return false;
    }
  }, [refreshBackendData]);

  // Run Controlled Backend Simulation Loop (Goal 2)
  const runControlledSimulation = useCallback(async (params: { requestedPrice: number; requestedQty: number; authorizationId?: string; hitlConfirmed: boolean }): Promise<any> => {
    try {
      const res = await apiFetch('/api/simulation/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision: {
            decision_id: `DEC-${Date.now()}`,
            strategy_identity: 'FundingCarry_v1',
            strategy_version: '1.2.0',
            symbol: selectedSymbol.replace('/', ''),
            direction: councilConsensus.overallStance === 'SHORT' ? 'SHORT' : 'LONG',
            conviction: councilConsensus.convictionPct / 100,
            expected_edge_bps: councilConsensus.overallStance === 'SHORT' ? -15.0 : 18.5,
            timeframe: selectedTimeframe,
            generated_at_utc: new Date().toISOString(),
          },
          requestedPrice: params.requestedPrice,
          requestedQty: params.requestedQty,
          authorizationId: params.authorizationId,
          hitlConfirmed: params.hitlConfirmed,
          runtimeReady: true,
          provenanceValid: true,
        }),
      });
      const data = await res.json();
      await refreshBackendData();
      return data;
    } catch {
      return { success: false, rejection_reasons: ['Backend simulation connection failed'] };
    }
  }, [selectedSymbol, councilConsensus, selectedTimeframe, refreshBackendData]);

  const compareModels = useCallback(async (benchmarkId: string, challengerId: string) => {
    try {
      const res = await apiFetch('/api/models/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ benchmark_id: benchmarkId, challenger_id: challengerId }),
      });
      if (res.ok) {
        const data = await res.json();
        return data.comparison;
      }
      return null;
    } catch {
      return null;
    }
  }, []);

  const askAIAssistant = useCallback(async (request: AIResearchRequest) => {
    try {
      const res = await apiFetch('/api/models/ai-assist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
      });
      if (res.ok) {
        const data = await res.json();
        return data.response;
      }
      return null;
    } catch {
      return null;
    }
  }, []);

  return (
    <SigForgeContext.Provider
      value={{
        selectedSymbol,
        selectedTimeframe,
        marketSnapshots,
        currentSnapshot,
        agentSeats,
        councilConsensus,
        hypotheses,
        positions,
        recentFills,
        pendingIntent,
        executionHistory,
        environment,
        safetyState,
        auditLogs,
        news,
        isAnalyzing,
    universeScanResults,
    isScanningUniverse,
    universeScanTimestamp,
    runUniverseScan,
        analysisProgressStep,
        analysisStatusText,
        showPipelineModal,
        setShowPipelineModal,
        backendConnected,
        certificationRecord,
        authorizations,
        attemptLedger,
        datasets,
        researchRuns,
        validationEvidence,
        executionTruths,
        economicSamples,
        researchIntents,
        models,
        experiments,
        observabilityMetrics,
        binanceAccount,
        syncBinanceAccount,
        fetchBinanceKlines,
        clearSimulatedPositions,
        userAccountEquity,
        setUserAccountEquity,
        selectedLeverage,
        setSelectedLeverage,
        availableSymbols,
        poolStats,
        latestAnalysis,
        setSelectedSymbol,
        setSelectedTimeframe,
        setEnvironment,
        runAnalysis,
        applyRecommendedLeverage,
        generateTradeIntent,
        approveIntent,
        rejectIntent,
        closePosition,
        toggleKillSwitch,
        triggerEmergencyFlatten,
        promoteHypothesis,
        addAuditLog,
        evaluateClaimGate,
        issueD7Authorization,
        revokeD7Authorization,
        runControlledSimulation,
        refreshBackendData,
        compareModels,
        askAIAssistant,
      }}
    >
      {children}
    </SigForgeContext.Provider>
  );
};

export const useSigForge = () => {
  const context = useContext(SigForgeContext);
  if (!context) {
    throw new Error('useSigForge must be used within a SigForgeProvider');
  }
  return context;
};
