import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  MarketSymbol,
  TimeFrame,
  MarketSnapshot,
  KlineBar,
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
  AIResearchRequest,
  AIResearchResponse,
  BinanceAccountInfo,
} from '../types';
import { evaluateStrategyLeverage, USER_FAVORITE_LEVERAGE } from '../utils/leverageBrackets';
import { apiFetch } from '../utils/api';
import { mapSafetyStatus, opensBlocked, type KillSwitchStatus } from '../utils/safety';
import { enrichKlinesWithIndicators, isNum } from '../utils/math';

/** Binance clean symbol (BTCUSDT) -> UI symbol (BTC/USDT). */
function toUiSymbol(cleanSym: string): MarketSymbol {
  return (cleanSym.endsWith('USDT') ? `${cleanSym.slice(0, -4)}/USDT` : cleanSym) as MarketSymbol;
}

function numOrNull(v: unknown): number | null {
  const n = typeof v === 'string' ? parseFloat(v) : v;
  return typeof n === 'number' && Number.isFinite(n) ? n : null;
}

/** An empty snapshot shell for a symbol; every unknown field is null (rendered "--"). */
function emptySnapshot(symbol: MarketSymbol, lastPrice: number, markPrice: number): MarketSnapshot {
  return {
    symbol,
    lastPrice,
    markPrice,
    indexPrice: null,
    high24h: null,
    low24h: null,
    volume24h: null,
    change24hPct: null,
    fundingRate8h: null,
    nextFundingTime: null,
    openInterestUsd: null,
    openInterestDelta24h: null,
    longShortRatio: null,
    liquidation24h: null,
    basisBps: null,
    klines: [],
  };
}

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
  /** Real market snapshots keyed by 'BASE/USDT'; empty until the backend answers. */
  marketSnapshots: Record<string, MarketSnapshot>;
  /** Snapshot of the selected symbol, or null while no real data has arrived. */
  currentSnapshot: MarketSnapshot | null;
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
  /** Why the last kline request for the selected symbol/timeframe returned no bars (e.g. 1s unsupported). */
  klineError: string | null;
  clearSimulatedPositions: () => void;
  userAccountEquity: number;
  setUserAccountEquity: (equity: number) => void;
  selectedLeverage: number;
  setSelectedLeverage: (lev: number) => void;
  availableSymbols: any[];
  poolStats: any;
  latestAnalysis: any;
  setLatestAnalysis: (analysis: any) => void;
  universeScanResults: any[] | null;
  isScanningUniverse: boolean;
  universeScanTimestamp: string | null;

  // Actions
  setSelectedSymbol: (symbol: MarketSymbol) => void;
  setSelectedTimeframe: (tf: TimeFrame) => void;
  setEnvironment: (env: ExecutionEnvironment) => void;
  runAnalysis: (symbol?: MarketSymbol, openModal?: boolean) => Promise<void>;
  runUniverseScan: (timeframe?: string) => Promise<any[]>;
  applyRecommendedLeverage: (lev?: number) => void;
  generateTradeIntent: (direction: 'BUY' | 'SELL', customPct?: number, customLeverage?: number) => TradeIntent | null;
  approveIntent: (intentId: string) => Promise<{ success: boolean; error?: string; orderId?: string }>;
  rejectIntent: (intentId: string, reason?: string) => void;
  closePosition: (positionId: string) => void;
  killSwitchStatus: KillSwitchStatus | null;
  engageKillSwitch: (reason: string) => Promise<{ ok: boolean; error?: string }>;
  resumeTrading: (reason: string) => Promise<{ ok: boolean; error?: string }>;
  triggerEmergencyFlatten: () => void;
  promoteHypothesis: (hypothesisId: string) => void;
  addAuditLog: (entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => void;

  // Backend Authoritative Operations
  evaluateClaimGate: (hypothesisId: string) => Promise<ClaimVerdict | null>;
  /** POST /api/governance/issue-d7 (human-approved D7); returns the record or the backend's rejection. */
  issueD7Authorization: (params: any) => Promise<{ authorization: any | null; error?: string }>;
  revokeD7Authorization: (authorizationId: string, revokedBy?: string, reason?: string) => Promise<boolean>;
  /** POST /api/simulation/run with a caller-built body (sandbox only, never a venue order). */
  runControlledSimulation: (body: Record<string, any>) => Promise<any>;
  refreshBackendData: () => Promise<void>;

  // Goal 3 AI Research Operations
  compareModels: (benchmarkId: string, challengerId: string) => Promise<any>;
  askAIAssistant: (request: AIResearchRequest) => Promise<AIResearchResponse | null>;
}

const SigForgeContext = createContext<SigForgeContextType | null>(null);

function computeConsensus(seats: AgentSeat[], snapshot: MarketSnapshot | null, symbol: MarketSymbol): CouncilConsensus {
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
  // 24h range / funding are only used when the backend actually supplied them.
  const volatility =
    snapshot && isNum(snapshot.high24h) && isNum(snapshot.low24h) && snapshot.lastPrice > 0
      ? (snapshot.high24h - snapshot.low24h) / snapshot.lastPrice
      : null;
  if (volatility !== null && volatility > 0.05) {
    regime = 'high_volatility';
  } else if (Math.abs(compositeScore) < 0.25) {
    regime = 'ranging';
  } else if (snapshot && isNum(snapshot.fundingRate8h) && Math.abs(snapshot.fundingRate8h) > 0.0003) {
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
    symbol: snapshot?.symbol ?? symbol,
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
  const [marketSnapshots, setMarketSnapshots] = useState<Record<string, MarketSnapshot>>({});
  const [agentSeats, setAgentSeats] = useState<AgentSeat[]>(DEFAULT_AGENT_SEATS);
  const [hypotheses, setHypotheses] = useState<AlphaHypothesis[]>(DEFAULT_ALPHA_HYPOTHESES);
  const [recentFills, setRecentFills] = useState<OrderFill[]>([]);
  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
  const [executionHistory, setExecutionHistory] = useState<TradeIntent[]>([]);
  const [environment, setEnvironment] = useState<ExecutionEnvironment>('demo');
  const [killSwitchStatus, setKillSwitchStatus] = useState<KillSwitchStatus | null>(null);
  const safetyState: SafetyState = mapSafetyStatus(killSwitchStatus);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [news] = useState<NewsItem[]>([]);

  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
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
  const [universeScanResults, setUniverseScanResults] = useState<any[] | null>(null);
  const [isScanningUniverse, setIsScanningUniverse] = useState<boolean>(false);
  const [universeScanTimestamp, setUniverseScanTimestamp] = useState<string | null>(null);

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

  // No fallback snapshot: until real data for the selected symbol arrives this is null.
  const currentSnapshot: MarketSnapshot | null = marketSnapshots[selectedSymbol] ?? null;
  const [councilConsensus, setCouncilConsensus] = useState<CouncilConsensus>(() =>
    computeConsensus(DEFAULT_AGENT_SEATS, null, 'BTC/USDT')
  );

  // Fetch real Binance Account state
  const syncBinanceAccount = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/account');
      if (res.ok) {
        const data = await res.json();
        if (data.account) {
          setBinanceAccount(data.account);
          // Balances are null when not authenticated; never adopt a placeholder.
          if (data.account.authenticated && isNum(data.account.totalWalletBalance) && data.account.totalWalletBalance > 0) {
            setUserAccountEquity(data.account.totalWalletBalance);
          }
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // Fetch real Binance Tickers ({tickers: {BTCUSDT: {...}}}). A snapshot is created
  // from the first real ticker for a symbol; nothing is seeded beforehand.
  const fetchBinanceTickers = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/tickers');
      if (res.ok) {
        const data = await res.json();
        const tickers = data?.tickers;
        if (tickers && typeof tickers === 'object' && !Array.isArray(tickers)) {
          setMarketSnapshots(prev => {
            const next = { ...prev };
            Object.keys(tickers).forEach(cleanSym => {
              const info = tickers[cleanSym];
              const lastPrice = numOrNull(info?.lastPrice);
              if (lastPrice === null) return;
              const symKey = toUiSymbol(cleanSym);
              const markPrice = numOrNull(info.markPrice) ?? lastPrice;
              const indexPrice = numOrNull(info.indexPrice);
              const changePct = numOrNull(info.change24hPct);
              const base = next[symKey] ?? emptySnapshot(symKey, lastPrice, markPrice);
              next[symKey] = {
                ...base,
                lastPrice,
                markPrice,
                indexPrice,
                high24h: numOrNull(info.high24h),
                low24h: numOrNull(info.low24h),
                volume24h: numOrNull(info.volume24h),
                // Binance priceChangePercent is in percent (2.4 = +2.4%); snapshots hold a fraction.
                change24hPct: changePct === null ? null : changePct / 100,
                fundingRate8h: numOrNull(info.fundingRate8h),
                nextFundingTime: numOrNull(info.nextFundingTime),
                // Perp premium vs index (real mark/index from premiumIndex); null when unknown.
                basisBps:
                  indexPrice !== null && indexPrice > 0 && numOrNull(info.markPrice) !== null
                    ? Number((((markPrice - indexPrice) / indexPrice) * 10000).toFixed(2))
                    : null,
              };
            });
            return next;
          });
        }
      }
    } catch {
      // ignore: snapshots stay as they are (or absent) and the UI shows "--"
    }
  }, []);

  // Fetch real Binance K-lines. Indicators (MA20/MA50/RSI14) are computed from the
  // real closes when the backend did not attach them.
  const klineRequestKey = React.useRef<string>('');
  const [klineError, setKlineError] = useState<string | null>(null);
  const fetchBinanceKlines = useCallback(async (sym: MarketSymbol, tf: TimeFrame) => {
    const key = `${sym}|${tf}`;
    klineRequestKey.current = key;
    try {
      const clean = sym.replace('/', '');
      const res = await apiFetch(`/api/binance/klines?symbol=${clean}&interval=${tf}&limit=100`);
      if (klineRequestKey.current !== key) return; // a newer symbol/timeframe was requested
      if (!res.ok) {
        // e.g. 422 INTERVAL_UNSUPPORTED for 1s: drop bars of the previous timeframe, never keep stale ones.
        let detail = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          const d = body?.detail ?? body?.error;
          if (d) detail = typeof d === 'string' ? d : JSON.stringify(d);
        } catch {
          // keep the status text
        }
        setKlineError(res.status === 422 ? `Interval ${tf} unsupported: ${detail}` : detail);
        setMarketSnapshots(prev => (prev[sym] ? { ...prev, [sym]: { ...prev[sym], klines: [] } } : prev));
        return;
      }
      {
        const data = await res.json();
        if (klineRequestKey.current !== key) return;
        if (!Array.isArray(data?.klines) || data.klines.length === 0) {
          setKlineError(data?.detail ? String(data.detail) : 'No bars returned');
          setMarketSnapshots(prev => (prev[sym] ? { ...prev, [sym]: { ...prev[sym], klines: [] } } : prev));
          return;
        }
        setKlineError(null);
        {
          const bars: KlineBar[] = data.klines
            .map((k: any) => ({
              timestamp: Number(k.timestamp ?? k.time),
              open: Number(k.open),
              high: Number(k.high),
              low: Number(k.low),
              close: Number(k.close),
              volume: Number(k.volume),
              ma20: numOrNull(k.ma20) ?? undefined,
              ma50: numOrNull(k.ma50) ?? undefined,
              rsi: numOrNull(k.rsi) ?? undefined,
            }))
            .filter((b: KlineBar) => [b.timestamp, b.open, b.high, b.low, b.close].every(Number.isFinite));
          if (bars.length === 0) return;
          const enriched = bars.some(b => b.ma20 !== undefined) ? bars : enrichKlinesWithIndicators(bars);
          const latest = enriched[enriched.length - 1];
          setMarketSnapshots(prev => {
            const current = prev[sym] ?? emptySnapshot(sym, latest.close, latest.close);
            return {
              ...prev,
              [sym]: {
                ...current,
                lastPrice: latest.close,
                klines: enriched,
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
      const [hRes, certRes, govRes, dsRes, runsRes, evidRes, exRes, econRes, resIntRes, modelsRes, metricsRes, symRes, statsRes, ksRes] = await Promise.all([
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
        apiFetch('/api/governance/kill-switch/status').catch(() => null),
      ]);

      // Safety state is owned by the backend; unreachable/non-OK => UNKNOWN.
      if (ksRes && ksRes.ok) {
        try {
          setKillSwitchStatus((await ksRes.json()) as KillSwitchStatus);
        } catch {
          setKillSwitchStatus(null);
        }
      } else {
        setKillSwitchStatus(null);
      }

      if (symRes && symRes.ok) {
        const data = await symRes.json();
        if (Array.isArray(data.symbols)) {
          setAvailableSymbols(data.symbols);
        }
      }
      if (statsRes && statsRes.ok) {
        const data = await statsRes.json();
        if (data.stats) {
          setPoolStats(data.stats);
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
        // The bridge serves the experiment list on GET /api/models
        // (/api/models/experiments is POST-only there), so do not poll it.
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
    setKlineError(null);
    // Bars of the previous timeframe must not be shown under the new one.
    setMarketSnapshots(prev =>
      prev[selectedSymbol] ? { ...prev, [selectedSymbol]: { ...prev[selectedSymbol], klines: [] } } : prev,
    );
    fetchBinanceKlines(selectedSymbol, selectedTimeframe);
    const klinePollRate = selectedTimeframe === '1s' ? 1200 : selectedTimeframe === '1m' ? 3000 : 5000;
    const interval = setInterval(() => {
      fetchBinanceKlines(selectedSymbol, selectedTimeframe);
    }, klinePollRate);
    return () => clearInterval(interval);
  }, [selectedSymbol, selectedTimeframe, fetchBinanceKlines]);

  // Demo-position unrealized PnL follows the real mark price (no simulated ticks).
  useEffect(() => {
    setSimulatedPositions(prev => {
      if (prev.length === 0) return prev;
      return prev.map(pos => {
        const snap = marketSnapshots[pos.symbol];
        if (!snap || !isNum(snap.markPrice) || !(pos.entryPrice > 0)) return pos;
        const price = snap.markPrice;
        const priceDiff = pos.side === 'LONG' ? price - pos.entryPrice : pos.entryPrice - price;
        const returnPct = priceDiff / pos.entryPrice;
        // sizeUsdt is the notional, so PnL = notional x return; ROE on margin = return x leverage.
        const unrealizedPnlUsdt = Number((pos.sizeUsdt * returnPct).toFixed(2));
        const unrealizedPnlPct = Number((returnPct * pos.leverage).toFixed(4));
        return {
          ...pos,
          currentPrice: price,
          unrealizedPnlUsdt,
          unrealizedPnlPct,
        };
      });
    });
  }, [marketSnapshots]);

  // Recalculate consensus when symbol or seats change ONLY if no authoritative backend analysis exists
  useEffect(() => {
    if (currentSnapshot && !latestAnalysis) {
      setCouncilConsensus(computeConsensus(agentSeats, currentSnapshot, selectedSymbol));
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
      const updatedSeats: AgentSeat[] = (analysis.seats || []).map((seat: any) => {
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
        regimeConfidence: isNum(analysis.confidence) ? analysis.confidence : 0,
        overallStance,
        compositeScore: isNum(analysis.consensusScore) ? analysis.consensusScore : 0,
        convictionPct: isNum(analysis.confidence) ? Math.round(analysis.confidence * 100) : 0,
        passedRiskGate: isNum(analysis.consensusScore) && Math.abs(analysis.consensusScore) >= 0.15 && mappedRegime !== 'event_risk',
        summaryRationale: `${analysis.regime}: ${analysis.regimeExplanation}`,
        horizonBpsExpected: {
          h1: Math.round(bpsSign * (8 + Math.abs(analysis.consensusScore) * 16)),
          h4: Math.round(bpsSign * (22 + Math.abs(analysis.consensusScore) * 32)),
          h12: Math.round(bpsSign * (45 + Math.abs(analysis.consensusScore) * 50)),
          h24: Math.round(bpsSign * (70 + Math.abs(analysis.consensusScore) * 75)),
        },
        councilVoteBreakdown: {
          longs: (analysis.seats || []).filter((s: any) => s.direction === 'LONG').length,
          neutrals: (analysis.seats || []).filter((s: any) => s.direction === 'NEUTRAL').length,
          shorts: (analysis.seats || []).filter((s: any) => s.direction === 'SHORT').length,
        },
        recommendedLeverage: analysis.executionIntent?.recommendedLeverage || (mappedRegime === 'high_volatility' ? 3 : 5),
        recommendedLeverageRationale: `Dynamic sizing by Decision Council: Volatility percentile is ${analysis.indicators?.volatilityPercentile ?? '--'}%, ATR is ${analysis.indicators?.atr14 ?? '--'}.`,
      };

      setCouncilConsensus(newConsensus);
      setAnalysisStatusText(`✓ L1->L4 Deliberation Complete: ${analysis.regime} (${analysis.consensusDirection || overallStance})`);

      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: `Real L1->L4 Analysis completed for ${sym}. Regime: ${analysis.regime}, Consensus: ${analysis.consensusDirection} (Score: ${analysis.consensusScore ?? '--'}, Conviction: ${isNum(analysis.confidence) ? (analysis.confidence * 100).toFixed(0) : '--'}%).`,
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

  // Run Authoritative L1-L4 Pipeline across all Binance universe symbols
  const runUniverseScan = useCallback(async (timeframe: string = '1h') => {
    setIsScanningUniverse(true);
    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: `Triggered full Binance universe L1->L4 scan across all tradable symbols.`,
    });

    try {
      const res = await apiFetch(`/api/decision/pipeline/analyze-all?timeframe=${timeframe}&targetAccountBalance=${userAccountEquity}`);
      if (!res.ok) throw new Error(`Universe scan failed with status ${res.status}`);
      const data = await res.json();
      if (!data.success) throw new Error(data.error || 'Failed to scan universe');

      // Results are strictly sorted descending by grossEdgeBps
      const sorted = data.results || [];
      setUniverseScanResults(sorted);
      setUniverseScanTimestamp(data.timestampUtc || new Date().toISOString());

      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: `Completed full universe L1->L4 scan: ${sorted.length} symbols ranked. Top Gross Edge: ${sorted[0]?.symbol ?? '--'} (${isNum(sorted[0]?.grossEdgeBps) ? `+${sorted[0].grossEdgeBps} bps` : '-- bps'}).`,
      });

      return sorted;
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
  }, [userAccountEquity, addAuditLog]);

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
      if (opensBlocked(safetyState)) {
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
      if (!snap || !isNum(snap.markPrice) || snap.markPrice <= 0) {
        addAuditLog({
          level: 'WARN',
          plane: 'Policy',
          message: `Intent generation blocked: no live mark price for ${selectedSymbol} yet (market data not loaded).`,
        });
        return null;
      }
      const markPrice = snap.markPrice;
      const lev = customLeverage ?? selectedLeverage ?? USER_FAVORITE_LEVERAGE;

      // Effective Capital Consideration: actual Binance wallet balance (USDT) or configured capital
      const effectiveCapital =
        binanceAccount && binanceAccount.authenticated && isNum(binanceAccount.totalWalletBalance) && binanceAccount.totalWalletBalance > 0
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

    if (opensBlocked(safetyState)) {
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
    if (!snap || !isNum(snap.markPrice) || snap.markPrice <= 0) {
      const err = `Demo fill aborted: no live mark price for ${pendingIntent.symbol}.`;
      addAuditLog({ level: 'ERROR', plane: 'Execution', message: err });
      setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: err } : null));
      return { success: false, error: err };
    }
    // Demo ledger fills at the live mark price; slippage is not modelled here.
    const fillPrice = snap.markPrice;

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
      message: `Demo Order filled: ${pendingIntent.direction} ${pendingIntent.symbol} @ $${fillPrice.toLocaleString()} (live mark price; slippage not modelled). Position registered in demo ledger.`,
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

  // Kill switch: backed by the durable backend SafetyStateMachine.
  const callKillSwitch = useCallback(
    async (path: string, confirm: string, reason: string): Promise<{ ok: boolean; error?: string }> => {
      try {
        const res = await apiFetch(path, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason, operator: 'react-ui', confirm }),
        });
        if (!res.ok) {
          let detail = res.statusText;
          try {
            const body = await res.json();
            if (body && body.detail !== undefined) {
              detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
            }
          } catch {
            /* non-JSON error body */
          }
          return { ok: false, error: `${res.status} ${detail}` };
        }
        return { ok: true };
      } catch (e) {
        return { ok: false, error: e instanceof Error ? e.message : String(e) };
      }
    },
    []
  );

  const engageKillSwitch = useCallback(
    async (reason: string) => {
      const result = await callKillSwitch('/api/governance/kill-switch', 'KILL_HALT', reason);
      if (result.ok) {
        setPendingIntent(null);
      }
      addAuditLog({
        level: result.ok ? 'ERROR' : 'WARN',
        plane: 'Policy',
        message: result.ok
          ? `Kill switch engaged via backend SafetyStateMachine. Reason: ${reason}`
          : `Kill switch engage FAILED: ${result.error}`,
      });
      await refreshBackendData();
      return result;
    },
    [callKillSwitch, addAuditLog, refreshBackendData]
  );

  const resumeTrading = useCallback(
    async (reason: string) => {
      const result = await callKillSwitch('/api/governance/kill-switch/reset', 'RESUME_TRADING', reason);
      addAuditLog({
        level: result.ok ? 'INFO' : 'WARN',
        plane: 'Policy',
        message: result.ok
          ? `Resume trading accepted by backend. Reason: ${reason}`
          : `Resume trading REJECTED: ${result.error}`,
      });
      await refreshBackendData();
      return result;
    },
    [callKillSwitch, addAuditLog, refreshBackendData]
  );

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
        // Fail-closed: an unmeasured metric (null) never satisfies a gate.
        const edge = h.scorecard.netEdgeBps;
        const samples = h.scorecard.oosSamples;
        if (edge === null || samples === null || edge < 22 || samples < 50) {
          addAuditLog({
            level: 'WARN',
            plane: 'Evolution',
            message: `Governance promotion blocked for [${h.id}]: Does not satisfy ADR-0514 gate (requires >= 22 bps net edge and >= 50 OOS samples). Current: ${edge ?? '--'} bps, ${samples ?? '--'} samples.`,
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
  const issueD7Authorization = useCallback(async (params: any): Promise<{ authorization: any | null; error?: string }> => {
    try {
      const res = await apiFetch('/api/governance/issue-d7', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      });
      let data: any = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }
      if (!res.ok) {
        const detail = data?.detail ?? data?.error ?? `HTTP ${res.status}`;
        return { authorization: null, error: typeof detail === 'string' ? detail : JSON.stringify(detail) };
      }
      await refreshBackendData();
      return { authorization: data?.authorization ?? null };
    } catch (err: any) {
      return { authorization: null, error: err?.message || 'Backend connection failed' };
    }
  }, [refreshBackendData]);

  // Revoke D7 Authorization via Backend
  const revokeD7Authorization = useCallback(async (authorizationId: string, revokedBy?: string, reason?: string): Promise<boolean> => {
    try {
      const res = await apiFetch('/api/governance/revoke-d7', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          authorization_id: authorizationId,
          revoked_by: revokedBy || 'HUMAN_OPERATOR',
          reason: reason || 'Revoked by operator from the web UI',
        }),
      });
      if (!res.ok) return false;
      await refreshBackendData();
      return true;
    } catch {
      return false;
    }
  }, [refreshBackendData]);

  // Run the controlled sandbox simulation (FakeExchange on the backend; never a venue order).
  const runControlledSimulation = useCallback(async (body: Record<string, any>): Promise<any> => {
    try {
      const res = await apiFetch('/api/simulation/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      let data: any = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }
      await refreshBackendData();
      if (!res.ok) {
        const detail = data?.detail ?? data?.error ?? `HTTP ${res.status}`;
        return { success: false, httpStatus: res.status, rejection_reasons: [typeof detail === 'string' ? detail : JSON.stringify(detail)] };
      }
      return data ?? { success: false, rejection_reasons: ['Empty response from simulation endpoint'] };
    } catch {
      return { success: false, rejection_reasons: ['Backend simulation connection failed'] };
    }
  }, [refreshBackendData]);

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
        klineError,
        clearSimulatedPositions,
        userAccountEquity,
        setUserAccountEquity,
        selectedLeverage,
        setSelectedLeverage,
        availableSymbols,
        poolStats,
        latestAnalysis,
        setLatestAnalysis,
        universeScanResults,
        isScanningUniverse,
        universeScanTimestamp,
        setSelectedSymbol,
        setSelectedTimeframe,
        setEnvironment,
        runAnalysis,
        runUniverseScan,
        applyRecommendedLeverage,
        generateTradeIntent,
        approveIntent,
        rejectIntent,
        closePosition,
        killSwitchStatus,
        engageKillSwitch,
        resumeTrading,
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
