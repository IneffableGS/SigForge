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
  BinanceAccountInfo,
} from '../types';
import { evaluateStrategyLeverage, USER_FAVORITE_LEVERAGE } from '../utils/leverageBrackets';
import { apiFetch } from '../utils/api';
import { submitJob, pollJob } from '../utils/jobs';
import type { IssueProductionAuthorizationBody, RevokeProductionAuthorizationBody } from '../generated/bodies';
import type { KillSwitchStatus } from '../utils/safety';
import { isNum } from '../utils/math';
import { useMarketFeed } from '../hooks/useMarketFeed';
import { useBackendSnapshot } from '../hooks/useBackendSnapshot';
import { useExecutionDesk } from '../hooks/useExecutionDesk';
import { translate, useI18n, type MessageKey, type TParams } from '../i18n';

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
    name: 'Microstructure Seat',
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
    role: 'Claim-gate guardian, volatility & macro limits',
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
  universeScanProgress: { done: number; total: number } | null;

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
  /** POST /api/governance/production-execution-authorization/issue (human-approved production execution authorization); returns the record or the backend's rejection. */
  issueProductionAuthorization: (params: IssueProductionAuthorizationBody) => Promise<{ authorization: any | null; error?: string }>;
  revokeProductionAuthorization: (authorizationId: string, revokedBy?: string, reason?: string) => Promise<boolean>;
  /** POST /api/simulation/run with a caller-built body (sandbox only, never a venue order). */
  runControlledSimulation: (body: Record<string, any>) => Promise<any>;
  refreshBackendData: () => Promise<void>;

  // Goal 3 AI Research Operations
  compareModels: (benchmarkId: string, challengerId: string) => Promise<any>;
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
        ? translate('runtime.consensus.bullish', { n: longs })
        : compositeScore <= -0.3
        ? translate('runtime.consensus.bearish')
        : translate('runtime.consensus.mixed', { regime }),
    horizonBpsExpected: horizonBps,
    councilVoteBreakdown: { longs, neutrals, shorts },
    recommendedLeverage: levEval.recommendedLeverage,
    recommendedLeverageRationale: levEval.rationale,
  };
}

export const SigForgeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [selectedSymbol, setSelectedSymbol] = useState<MarketSymbol>('BTC/USDT');
  const [selectedTimeframe, setSelectedTimeframe] = useState<TimeFrame>('1h');
  const [agentSeats, setAgentSeats] = useState<AgentSeat[]>(DEFAULT_AGENT_SEATS);
  const [hypotheses] = useState<AlphaHypothesis[]>(DEFAULT_ALPHA_HYPOTHESES);
  const [environment, setEnvironment] = useState<ExecutionEnvironment>('demo');
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [news] = useState<NewsItem[]>([]);

  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
  const [analysisProgressStep, setAnalysisProgressStep] = useState<number>(4);
  // Status is kept as a message key so the text follows a language switch immediately.
  const { t, locale } = useI18n();
  const [analysisStatus, setAnalysisStatus] = useState<{ key: MessageKey; params?: TParams }>({ key: 'runtime.status.ready' });
  const analysisStatusText = t(analysisStatus.key, analysisStatus.params);
  const [showPipelineModal, setShowPipelineModal] = useState<boolean>(false);

  const [selectedLeverage, setSelectedLeverage] = useState<number>(USER_FAVORITE_LEVERAGE);
  const [latestAnalysis, setLatestAnalysis] = useState<any>(null);
  const [universeScanResults, setUniverseScanResults] = useState<any[] | null>(null);
  const [isScanningUniverse, setIsScanningUniverse] = useState<boolean>(false);
  const [universeScanTimestamp, setUniverseScanTimestamp] = useState<string | null>(null);
  const [universeScanProgress, setUniverseScanProgress] = useState<{ done: number; total: number } | null>(null);

  const addAuditLog = useCallback((entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => {
    const newEntry: AuditLogEntry = {
      id: `log-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
      timestamp: Date.now(),
      ...entry,
    };
    setAuditLogs(prev => [newEntry, ...prev.slice(0, 99)]);
  }, []);

  // Market data + read-only account (tickers 3 s, account 4 s, klines); polling pauses while hidden.
  const market = useMarketFeed(selectedSymbol, selectedTimeframe);
  const { marketSnapshots, binanceAccount, userAccountEquity } = market;

  // Backend snapshot every 5 s plus an independent 5 s kill-switch status poll (the only source of safetyState).
  const backend = useBackendSnapshot();
  const { safetyState, availableSymbols, refreshBackendData, refreshSafetyStatus } = backend;

  // No fallback snapshot: until real data for the selected symbol arrives this is null.
  const currentSnapshot: MarketSnapshot | null = marketSnapshots[selectedSymbol] ?? null;
  const [councilConsensus, setCouncilConsensus] = useState<CouncilConsensus>(() =>
    computeConsensus(DEFAULT_AGENT_SEATS, null, 'BTC/USDT')
  );

  // Intents, local demo ledger and kill-switch commands.
  const desk = useExecutionDesk({
    environment,
    safetyState,
    marketSnapshots,
    binanceAccount,
    selectedSymbol,
    selectedLeverage,
    userAccountEquity,
    latestAnalysis,
    availableSymbols,
    hypotheses,
    councilConsensus,
    addAuditLog,
    refreshSafetyStatus,
  });

  // Recalculate consensus when symbol or seats change ONLY if no authoritative backend analysis exists
  useEffect(() => {
    if (currentSnapshot && !latestAnalysis) {
      setCouncilConsensus(computeConsensus(agentSeats, currentSnapshot, selectedSymbol));
    }
    // locale: the derived rationale text is re-rendered in the active UI language.
  }, [selectedSymbol, agentSeats, currentSnapshot, latestAnalysis, locale]);

  // When symbol changes, clear stale analysis
  useEffect(() => {
    setLatestAnalysis(null);
  }, [selectedSymbol]);

  // Run the backend analysis pipeline (market data -> forecast -> hypothesis -> decision council)
  const runAnalysis = useCallback(async (symbolOverride?: MarketSymbol, openModal: boolean = true) => {
    const sym = symbolOverride || selectedSymbol;
    const cleanSym = sym.replace('/', '').toUpperCase();
    if (openModal) {
      setShowPipelineModal(true);
    }
    setIsAnalyzing(true);
    setAnalysisProgressStep(1);
    setAnalysisStatus({ key: 'runtime.status.step1', params: { symbol: cleanSym } });

    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: translate('runtime.audit.analyzing', { symbol: sym }),
    });

    try {
      // Step 1: market data ingestion
      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(2);
      setAnalysisStatus({ key: 'runtime.status.step2' });

      // Trigger the backend analysis pipeline
      const res = await apiFetch(`/api/decision/pipeline/analyze?symbol=${cleanSym}&timeframe=1h&targetAccountBalance=${userAccountEquity}`);

      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(3);
      setAnalysisStatus({ key: 'runtime.status.step3' });

      if (!res.ok) {
        throw new Error(`Pipeline API returned status ${res.status}`);
      }

      const data = await res.json();
      if (!data.success || !data.analysis) {
        throw new Error(data.error || 'Pipeline execution failed');
      }

      await new Promise(r => setTimeout(r, 320));
      setAnalysisProgressStep(4);
      setAnalysisStatus({ key: 'runtime.status.step4', params: { symbol: cleanSym } });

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
          trend_follower: translate('runtime.role.trend_follower'),
          funding_carry: translate('runtime.role.funding_carry'),
          onchain_flow: translate('runtime.role.onchain_flow'),
          risk_sentinel: translate('runtime.role.risk_sentinel'),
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
        // No backend recommendation means no recommendation: the UI shows "--" and offers nothing to apply.
        recommendedLeverage: analysis.executionIntent?.recommendedLeverage || undefined,
        recommendedLeverageRationale: analysis.executionIntent?.recommendedLeverage
          ? translate('runtime.consensus.dynamicLev', { vol: analysis.indicators?.volatilityPercentile ?? '--', atr: analysis.indicators?.atr14 ?? '--' })
          : undefined,
      };

      setCouncilConsensus(newConsensus);
      setAnalysisStatus({ key: 'runtime.status.done', params: { regime: analysis.regime, direction: analysis.consensusDirection || overallStance } });

      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: translate('runtime.audit.analysisDone', {
          symbol: sym,
          regime: analysis.regime,
          direction: analysis.consensusDirection,
          score: analysis.consensusScore ?? '--',
          conviction: isNum(analysis.confidence) ? (analysis.confidence * 100).toFixed(0) : '--',
        }),
      });

      // Keep step 4 visible and mark analyzed
      await new Promise(r => setTimeout(r, 400));
      setIsAnalyzing(false);
    } catch (err: any) {
      addAuditLog({
        level: 'WARN',
        plane: 'Cognition',
        message: translate('runtime.audit.analysisError', { symbol: sym, error: err.message }),
      });
      setAnalysisProgressStep(0);
      setAnalysisStatus({ key: 'runtime.status.failed' });
      setIsAnalyzing(false);
    }
  }, [selectedSymbol, userAccountEquity, addAuditLog]);

  // Run the analysis pipeline across all Binance universe symbols
  const runUniverseScan = useCallback(async (timeframe: string = '1h') => {
    setIsScanningUniverse(true);
    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: translate('runtime.audit.scanStart'),
    });

    try {
      setUniverseScanProgress(null);
      const submitted = await submitJob('universe-scan', { timeframe, targetAccountBalance: userAccountEquity });
      if (!submitted.ok) throw new Error(`Universe scan submit failed (${submitted.status}): ${submitted.detail}`);
      const polled = await pollJob(submitted.job.job_id, {
        onEvents: events => {
          const last = events[events.length - 1]?.data;
          if (last && isNum(last.done) && isNum(last.total)) {
            setUniverseScanProgress({ done: last.done, total: last.total });
          }
        },
      });
      if (polled.status !== 'completed' || !polled.job) {
        throw new Error(`Universe scan ${polled.status}: ${polled.error ?? 'unknown error'}`);
      }
      const data = (polled.job.result ?? {}) as any;
      if (!data.success) throw new Error(data.error || 'Failed to scan universe');

      // Results are strictly sorted descending by grossEdgeBps
      const sorted = data.results || [];
      setUniverseScanResults(sorted);
      setUniverseScanTimestamp(data.timestampUtc || new Date().toISOString());

      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: translate('runtime.audit.scanDone', {
          n: sorted.length,
          symbol: sorted[0]?.symbol ?? '--',
          edge: isNum(sorted[0]?.grossEdgeBps) ? `+${sorted[0].grossEdgeBps} bps` : '-- bps',
        }),
      });

      return sorted;
    } catch (err: any) {
      addAuditLog({
        level: 'WARN',
        plane: 'Cognition',
        message: translate('runtime.audit.scanError', { error: err.message }),
      });
      return [];
    } finally {
      setIsScanningUniverse(false);
      setUniverseScanProgress(null);
    }
  }, [userAccountEquity, addAuditLog]);

  // Apply recommended leverage from the decision council (supports high-leverage 37x)
  const applyRecommendedLeverage = useCallback((lev?: number) => {
    const targetLev = lev || councilConsensus.recommendedLeverage || USER_FAVORITE_LEVERAGE;
    setSelectedLeverage(targetLev);
    addAuditLog({
      level: 'INFO',
      plane: 'Policy',
      message: translate('runtime.audit.levUpdated', { lev: targetLev, rationale: councilConsensus.recommendedLeverageRationale || '' }),
    });
  }, [councilConsensus, addAuditLog]);

  // Evaluate the Alpha validity claim gate via backend (decision record: ADR-0514)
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

  // Issue a production execution authorization via backend operator entry
  const issueProductionAuthorization = useCallback(async (params: IssueProductionAuthorizationBody): Promise<{ authorization: any | null; error?: string }> => {
    try {
      const res = await apiFetch('/api/governance/production-execution-authorization/issue', {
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
      return { authorization: null, error: err?.message || translate('runtime.audit.backendFailed') };
    }
  }, [refreshBackendData]);

  // Revoke a production execution authorization via backend
  const revokeProductionAuthorization = useCallback(async (authorizationId: string, revokedBy?: string, reason?: string): Promise<boolean> => {
    try {
      const payload: RevokeProductionAuthorizationBody = {
        authorization_id: authorizationId,
        revoked_by: revokedBy || 'HUMAN_OPERATOR',
        reason: reason || 'Revoked by operator from the web UI',
      };
      const res = await apiFetch('/api/governance/production-execution-authorization/revoke', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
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

  return (
    <SigForgeContext.Provider
      value={{
        ...market,
        ...backend,
        ...desk,
        selectedSymbol,
        selectedTimeframe,
        currentSnapshot,
        agentSeats,
        councilConsensus,
        hypotheses,
        environment,
        auditLogs,
        news,
        isAnalyzing,
        analysisProgressStep,
        analysisStatusText,
        showPipelineModal,
        setShowPipelineModal,
        selectedLeverage,
        setSelectedLeverage,
        latestAnalysis,
        setLatestAnalysis,
        universeScanResults,
        isScanningUniverse,
        universeScanTimestamp,
        universeScanProgress,
        setSelectedSymbol,
        setSelectedTimeframe,
        setEnvironment,
        runAnalysis,
        runUniverseScan,
        applyRecommendedLeverage,
        addAuditLog,
        evaluateClaimGate,
        issueProductionAuthorization,
        revokeProductionAuthorization,
        runControlledSimulation,
        compareModels,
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
