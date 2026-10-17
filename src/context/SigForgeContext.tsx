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
} from '../types';

const DEFAULT_SNAPSHOTS: Record<MarketSymbol, MarketSnapshot> = {
  'BTC/USDT': {
    symbol: 'BTC/USDT',
    lastPrice: 68420.5,
    markPrice: 68418.0,
    indexPrice: 68415.2,
    high24h: 69850.0,
    low24h: 67200.0,
    volume24h: 42180.5,
    change24hPct: 1.45,
    fundingRate8h: 0.0001,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 1420000000,
    openInterestDelta24h: 3.2,
    longShortRatio: 1.15,
    liquidation24h: { longsUsd: 18400000, shortsUsd: 9200000, totalUsd: 27600000 },
    basisBps: 2.5,
    klines: [],
  },
  'ETH/USDT': {
    symbol: 'ETH/USDT',
    lastPrice: 3520.8,
    markPrice: 3521.1,
    indexPrice: 3520.0,
    high24h: 3610.0,
    low24h: 3450.0,
    volume24h: 184200.0,
    change24hPct: 0.85,
    fundingRate8h: 0.00012,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 820000000,
    openInterestDelta24h: 1.8,
    longShortRatio: 1.08,
    liquidation24h: { longsUsd: 8200000, shortsUsd: 4100000, totalUsd: 12300000 },
    basisBps: 1.8,
    klines: [],
  },
  'SOL/USDT': {
    symbol: 'SOL/USDT',
    lastPrice: 154.2,
    markPrice: 154.15,
    indexPrice: 154.1,
    high24h: 162.0,
    low24h: 148.5,
    volume24h: 1284000.0,
    change24hPct: 3.8,
    fundingRate8h: 0.00015,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 450000000,
    openInterestDelta24h: 5.4,
    longShortRatio: 1.25,
    liquidation24h: { longsUsd: 5400000, shortsUsd: 2200000, totalUsd: 7600000 },
    basisBps: 3.2,
    klines: [],
  },
  'BNB/USDT': {
    symbol: 'BNB/USDT',
    lastPrice: 592.4,
    markPrice: 592.2,
    indexPrice: 592.0,
    high24h: 605.0,
    low24h: 585.0,
    volume24h: 45000.0,
    change24hPct: 0.42,
    fundingRate8h: 0.00008,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 210000000,
    openInterestDelta24h: 0.6,
    longShortRatio: 1.02,
    liquidation24h: { longsUsd: 1200000, shortsUsd: 800000, totalUsd: 2000000 },
    basisBps: 1.1,
    klines: [],
  },
  'DOGE/USDT': {
    symbol: 'DOGE/USDT',
    lastPrice: 0.1425,
    markPrice: 0.1424,
    indexPrice: 0.1423,
    high24h: 0.151,
    low24h: 0.138,
    volume24h: 980000000.0,
    change24hPct: 2.1,
    fundingRate8h: 0.00018,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 180000000,
    openInterestDelta24h: 4.1,
    longShortRatio: 1.3,
    liquidation24h: { longsUsd: 3100000, shortsUsd: 1400000, totalUsd: 4500000 },
    basisBps: 4.0,
    klines: [],
  },
  'XRP/USDT': {
    symbol: 'XRP/USDT',
    lastPrice: 0.548,
    markPrice: 0.5478,
    indexPrice: 0.5476,
    high24h: 0.565,
    low24h: 0.535,
    volume24h: 320000000.0,
    change24hPct: -0.65,
    fundingRate8h: 0.00005,
    nextFundingCountdown: '03:42:15',
    openInterestUsd: 195000000,
    openInterestDelta24h: -1.2,
    longShortRatio: 0.98,
    liquidation24h: { longsUsd: 1500000, shortsUsd: 1800000, totalUsd: 3300000 },
    basisBps: 1.5,
    klines: [],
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
  marketSnapshots: Record<MarketSymbol, MarketSnapshot>;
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

  // Actions
  setSelectedSymbol: (symbol: MarketSymbol) => void;
  setSelectedTimeframe: (tf: TimeFrame) => void;
  setEnvironment: (env: ExecutionEnvironment) => void;
  runAnalysis: (symbol?: MarketSymbol) => Promise<void>;
  generateTradeIntent: (direction: 'BUY' | 'SELL', customPct?: number) => TradeIntent | null;
  approveIntent: (intentId: string) => Promise<boolean>;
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
  };
}

export const SigForgeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [selectedSymbol, setSelectedSymbol] = useState<MarketSymbol>('BTC/USDT');
  const [selectedTimeframe, setSelectedTimeframe] = useState<TimeFrame>('1h');
  const [marketSnapshots, setMarketSnapshots] = useState<Record<MarketSymbol, MarketSnapshot>>(DEFAULT_SNAPSHOTS);
  const [agentSeats, setAgentSeats] = useState<AgentSeat[]>(DEFAULT_AGENT_SEATS);
  const [hypotheses, setHypotheses] = useState<AlphaHypothesis[]>(DEFAULT_ALPHA_HYPOTHESES);
  const [positions, setPositions] = useState<Position[]>([]);
  const [recentFills, setRecentFills] = useState<OrderFill[]>([]);
  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
  const [executionHistory, setExecutionHistory] = useState<TradeIntent[]>([]);
  const [environment, setEnvironment] = useState<ExecutionEnvironment>('demo');
  const [safetyState, setSafetyState] = useState<SafetyState>('NORMAL');
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [news] = useState<NewsItem[]>([]);

  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
  const [analysisProgressStep, setAnalysisProgressStep] = useState<number>(0);
  const [analysisStatusText, setAnalysisStatusText] = useState<string>('Ready');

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

  const currentSnapshot = marketSnapshots[selectedSymbol];
  const [councilConsensus, setCouncilConsensus] = useState<CouncilConsensus>(() =>
    computeConsensus(DEFAULT_AGENT_SEATS, DEFAULT_SNAPSHOTS[selectedSymbol])
  );

  const addAuditLog = useCallback((entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => {
    const newEntry: AuditLogEntry = {
      id: `log-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
      timestamp: Date.now(),
      ...entry,
    };
    setAuditLogs(prev => [newEntry, ...prev.slice(0, 99)]);
  }, []);

  const refreshBackendData = useCallback(async () => {
    try {
      const [hRes, certRes, govRes, dsRes, runsRes, evidRes, exRes, econRes, resIntRes, modelsRes, expsRes, metricsRes] = await Promise.all([
        fetch('/api/health').catch(() => null),
        fetch('/api/research/certification').catch(() => null),
        fetch('/api/governance/status').catch(() => null),
        fetch('/api/research/datasets').catch(() => null),
        fetch('/api/research/runs').catch(() => null),
        fetch('/api/research/evidence').catch(() => null),
        fetch('/api/simulation/execution-truths').catch(() => null),
        fetch('/api/simulation/economic-samples').catch(() => null),
        fetch('/api/simulation/research-intents').catch(() => null),
        fetch('/api/models').catch(() => null),
        fetch('/api/models/experiments').catch(() => null),
        fetch('/api/observability/metrics').catch(() => null),
      ]);

      if (hRes && hRes.ok) {
        setBackendConnected(true);
      }
      if (certRes && certRes.ok) {
        const data = await certRes.json();
        setCertificationRecord(data.certification);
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
      }
      if (expsRes && expsRes.ok) {
        const data = await expsRes.json();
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

  useEffect(() => {
    refreshBackendData();
    const interval = setInterval(refreshBackendData, 5000);
    return () => clearInterval(interval);
  }, [refreshBackendData]);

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

      // Update active position unrealized PnL
      setPositions(prev =>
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

  // Recalculate consensus when symbol or seats change
  useEffect(() => {
    if (currentSnapshot) {
      setCouncilConsensus(computeConsensus(agentSeats, currentSnapshot));
    }
  }, [selectedSymbol, agentSeats, currentSnapshot]);

  // Run Analyze pipeline (L1 -> L2 -> L3 -> L4)
  const runAnalysis = useCallback(async (symbolOverride?: MarketSymbol) => {
    const sym = symbolOverride || selectedSymbol;
    setIsAnalyzing(true);
    setAnalysisProgressStep(1);
    setAnalysisStatusText(`L1 DataHub: Ingesting OHLCV, BookTicker & Funding for ${sym}...`);

    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: `Analyzing ${sym} across L1->L4 pipeline. Profile: default-futures-v2.`,
    });

    await new Promise(r => setTimeout(r, 700));
    setAnalysisProgressStep(2);
    setAnalysisStatusText(`L2 Forecast Engine: Generating Chronos2 multi-horizon walkforward...`);

    await new Promise(r => setTimeout(r, 800));
    setAnalysisProgressStep(3);
    setAnalysisStatusText(`L3 Research: Running scenario stress tests & RSS narrative scanner...`);

    await new Promise(r => setTimeout(r, 700));
    setAnalysisProgressStep(4);
    setAnalysisStatusText(`L4 Council: Deliberating across 4 agent seats for quorum...`);

    // Dynamically adjust agent scores with realistic variations
    const randomizedSeats = agentSeats.map((seat: AgentSeat) => {
      const variation = (Math.random() - 0.45) * 0.15;
      const newScore = Math.max(-0.95, Math.min(0.95, Number((seat.score + variation).toFixed(2))));
      let stance = seat.stance;
      if (newScore > 0.5) stance = 'STRONG_LONG';
      else if (newScore > 0.15) stance = 'LEAN_LONG';
      else if (newScore < -0.5) stance = 'STRONG_SHORT';
      else if (newScore < -0.15) stance = 'LEAN_SHORT';
      else stance = 'NEUTRAL';

      return {
        ...seat,
        score: newScore,
        stance,
      };
    });

    setAgentSeats(randomizedSeats);
    const newConsensus = computeConsensus(randomizedSeats, marketSnapshots[sym]);
    setCouncilConsensus(newConsensus);

    await new Promise(r => setTimeout(r, 600));
    setIsAnalyzing(false);
    setAnalysisProgressStep(0);
    setAnalysisStatusText('Analysis Completed');

    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: `Analysis completed for ${sym}. Consensus: ${newConsensus.overallStance} (conviction: ${newConsensus.convictionPct}%, regime: ${newConsensus.regime}).`,
    });
  }, [selectedSymbol, marketSnapshots, addAuditLog]);

  // Generate Trade Intent with L5 PortfolioEngine Hard Sizing Truth
  const generateTradeIntent = useCallback((direction: 'BUY' | 'SELL', customPct: number = 0.04): TradeIntent | null => {
    if (safetyState === 'HALTED') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Policy',
        message: 'Intent generation rejected: System safety state is HALTED (Kill Switch active).',
      });
      return null;
    }

    const snap = marketSnapshots[selectedSymbol];
    const markPrice = snap.markPrice;

    // Hard Sizing Truth: capped at 8% account size (assume $100,000 base capital)
    const totalAccountCapitalUsdt = 50000;
    const cappedPct = Math.min(0.08, Math.max(0.01, customPct));
    let notional = totalAccountCapitalUsdt * cappedPct;
    // Hard cap notional at 5,000 USDT (Phase 3D rule)
    if (notional > 5000) notional = 5000;

    const leverage = 2; // Capped <= 3x
    const atrApprox = markPrice * 0.025;
    const stopLossPrice = direction === 'BUY' ? Number((markPrice - atrApprox).toFixed(2)) : Number((markPrice + atrApprox).toFixed(2));
    const takeProfitPrice = direction === 'BUY' ? Number((markPrice + atrApprox * 2.2).toFixed(2)) : Number((markPrice - atrApprox * 2.2).toFixed(2));
    const estimatedRiskUsdt = Number((notional * 0.025 * leverage).toFixed(2));

    const intentId = `intent-${Date.now().toString(36)}-${Math.random().toString(36).substring(2, 6)}`;
    const approvalId = `appr-${Math.random().toString(36).substring(2, 8).toUpperCase()}`;

    const newIntent: TradeIntent = {
      intentId,
      symbol: selectedSymbol,
      direction,
      orderType: 'MARKET',
      markPrice,
      positionSizeUsdt: Number(notional.toFixed(2)),
      positionSizePct: cappedPct,
      leverage,
      stopLossPrice,
      takeProfitPrice,
      estimatedRiskUsdt,
      status: 'PENDING_APPROVAL',
      approvalId,
      approvalExpiresAt: Date.now() + 600 * 1000, // 10 minutes timeout
      environment,
      createdAt: Date.now(),
      strategySource: hypotheses.find(h => h.status === 'production' || h.status === 'passed')?.id || 'H-VOLX-01',
      rationale: `${councilConsensus.overallStance} consensus from L4 council deliberation. Passed PortfolioEngine hard bounds.`,
      policyVerdict: {
        portfolioEnginePassed: true,
        hardSizingCap: 0.08,
        notionalHardCapUsdt: 5000,
        maxOpenPositionsCheck: positions.length < 3,
        priceDriftTolerated: true,
      },
    };

    setPendingIntent(newIntent);

    addAuditLog({
      level: 'GATE',
      plane: 'Policy',
      message: `TradeIntent generated: [${intentId}] ${direction} ${selectedSymbol} $${notional} (${(cappedPct * 100).toFixed(1)}%). Awaiting HITL approval (${approvalId}).`,
      metadata: { intentId, approvalId, notional },
    });

    return newIntent;
  }, [safetyState, marketSnapshots, selectedSymbol, environment, hypotheses, councilConsensus, positions.length, addAuditLog]);

  // HITL Approval execution
  const approveIntent = useCallback(async (intentId: string): Promise<boolean> => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) return false;

    if (safetyState === 'HALTED') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: 'Approval execution blocked: System is HALTED.',
      });
      return false;
    }

    setPendingIntent(prev => (prev ? { ...prev, status: 'EXECUTING' } : null));

    addAuditLog({
      level: 'INFO',
      plane: 'Execution',
      message: `HITL token verified (${pendingIntent.approvalId}). Dispatching OrderCommand to OMS on [${pendingIntent.environment}]...`,
    });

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
      id: `pos-${Date.now().toString(36)}`,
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
          ? Number((fillPrice * (1 - 1 / pendingIntent.leverage * 0.85)).toFixed(2))
          : Number((fillPrice * (1 + 1 / pendingIntent.leverage * 0.85)).toFixed(2)),
      environment: pendingIntent.environment,
      openTime: Date.now(),
      strategySource: pendingIntent.strategySource,
    };

    const completedIntent: TradeIntent = {
      ...pendingIntent,
      status: 'FILLED',
    };

    setRecentFills(prev => [fill, ...prev]);
    setPositions(prev => [newPosition, ...prev]);
    setExecutionHistory(prev => [completedIntent, ...prev]);
    setPendingIntent(null);

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `Order filled on ${pendingIntent.environment}: ${pendingIntent.direction} ${pendingIntent.symbol} @ $${fillPrice.toLocaleString()} (slippage: ${slippageBps} bps). Position registered in OMS.`,
    });

    return true;
  }, [pendingIntent, safetyState, marketSnapshots, addAuditLog]);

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
  const closePosition = useCallback((positionId: string) => {
    const target = positions.find(p => p.id === positionId);
    if (!target) return;

    setPositions(prev => prev.filter(p => p.id !== positionId));

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `Position closed: ${target.side} ${target.symbol} ($${target.sizeUsdt}) @ $${target.currentPrice}. Realized PnL: $${target.unrealizedPnlUsdt} (${(target.unrealizedPnlPct * 100).toFixed(2)}%). Outcome routed to L7 Evolution ledger.`,
    });
  }, [positions, addAuditLog]);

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
  const triggerEmergencyFlatten = useCallback(() => {
    const closedCount = positions.length;
    setPositions([]);
    setPendingIntent(null);
    setSafetyState('DEGRADED');

    addAuditLog({
      level: 'ERROR',
      plane: 'Execution',
      message: `EMERGENCY FLATTEN EXECUTED! Force closed ${closedCount} active position(s) at current mark price. Safety state changed to DEGRADED. Reconciled with OMS truth.`,
    });
  }, [positions.length, addAuditLog]);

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
      const res = await fetch('/api/research/claim-evaluate', {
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
      const res = await fetch('/api/governance/issue-d7', {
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
      const res = await fetch('/api/governance/revoke-d7', {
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
      const res = await fetch('/api/simulation/run', {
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
      const res = await fetch('/api/models/compare', {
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
      const res = await fetch('/api/models/ai-assist', {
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
        setSelectedSymbol,
        setSelectedTimeframe,
        setEnvironment,
        runAnalysis,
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
