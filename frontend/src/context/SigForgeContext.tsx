import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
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
  UniverseScanReport,
} from '../types';
import { DEFAULT_DRAFT_LEVERAGE } from '../utils/leverageBrackets';
import type { TickerFeedStatus } from '../utils/tickerFeed';
import type { DraftOptions } from '../hooks/useExecutionDesk';
import { apiFetch } from '../utils/api';
import { submitJob, pollJob } from '../utils/jobs';
import type { IssueProductionAuthorizationBody, RevokeProductionAuthorizationBody } from '../generated/bodies';
import type { KillSwitchStatus } from '../utils/safety';
import { isNum } from '../utils/math';
import { hypothesisFromLedger } from '../utils/hypotheses';
import { useMarketFeed, type KlineHistoryState } from '../hooks/useMarketFeed';
import { useBackendSnapshot } from '../hooks/useBackendSnapshot';
import { useExecutionDesk } from '../hooks/useExecutionDesk';
import { translate, useI18n, type MessageKey, type TParams } from '../i18n';

/**
 * No analysis for the selected symbol yet: no seats, no stance, no forecast. Logic reads it as
 * "observe only"; every view shows "--" for its numbers (source 'none'), never a seeded value.
 */
function noConsensus(): CouncilConsensus {
  return {
    source: 'none',
    regime: 'ranging',
    regimeConfidence: NaN,
    overallStance: 'OBSERVE_ONLY',
    compositeScore: 0,
    convictionPct: 0,
    passedRiskGate: false,
    summaryRationale: '',
    horizonBpsExpected: { h1: NaN, h4: NaN, h12: NaN, h24: NaN },
    councilVoteBreakdown: { longs: 0, neutrals: 0, shorts: 0 },
  };
}

interface SigForgeContextType {
  selectedSymbol: MarketSymbol;
  selectedTimeframe: TimeFrame;
  /** Real market snapshots keyed by 'BASE/USDT'; empty until the backend answers. */
  marketSnapshots: Record<string, MarketSnapshot>;
  /** Snapshot of the selected symbol, or null while no real data has arrived. */
  currentSnapshot: MarketSnapshot | null;
  agentSeats: AgentSeat[];
  councilConsensus: CouncilConsensus;
  /** Registered hypotheses from the Alpha Lifecycle Ledger (GET /api/research/pre-registered). */
  hypotheses: AlphaHypothesis[];
  /** The ledger route's `source` (e.g. alpha-lifecycle-ledger:absent), or null before it answers. */
  hypothesesSource: string | null;
  refreshHypotheses: () => Promise<void>;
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
  /** Why the last kline request for the selected symbol/timeframe failed (e.g. 1s unsupported, a dropped connection). */
  klineError: string | null;
  /** Paging state of the selected symbol/timeframe's history (older pages, listing day reached). */
  klineHistory: KlineHistoryState;
  /** Loads the page before the oldest loaded bar. */
  loadOlderKlines: () => void;
  /** Loads every page back to the listing day (offered from 1h up). */
  loadFullKlineHistory: () => void;
  /** Ticker poll health: last successful update and the last error since (stale prices never size drafts). */
  tickerFeed: TickerFeedStatus;
  clearSimulatedPositions: () => void;
  /** Operator-set equity; null until set or reported by the authenticated account (never a preset). */
  userAccountEquity: number | null;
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
  /** The last scan's outcome (requested / analysed / per-symbol failures), null before the first scan. */
  universeScanReport: UniverseScanReport | null;

  // Actions
  setSelectedSymbol: (symbol: MarketSymbol) => void;
  setSelectedTimeframe: (tf: TimeFrame) => void;
  setEnvironment: (env: ExecutionEnvironment) => void;
  runAnalysis: (symbol?: MarketSymbol, openModal?: boolean) => Promise<void>;
  runUniverseScan: (timeframe?: string) => Promise<any[]>;
  applyRecommendedLeverage: (lev?: number) => void;
  generateTradeIntent: (direction: 'BUY' | 'SELL', options?: DraftOptions) => TradeIntent | null;
  /** Why the last draft attempt was refused (no live mark, unknown equity, ...); null after a draft. */
  lastDraftBlock: string | null;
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

export const SigForgeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [selectedSymbol, setSelectedSymbol] = useState<MarketSymbol>('BTC/USDT');
  const [selectedTimeframe, setSelectedTimeframe] = useState<TimeFrame>('1h');
  // Seats exist only after a backend analysis of the selected symbol; never seeded.
  const [agentSeats, setAgentSeats] = useState<AgentSeat[]>([]);
  // Hypotheses come from the Alpha Lifecycle Ledger; never seeded.
  const [hypotheses, setHypotheses] = useState<AlphaHypothesis[]>([]);
  const [hypothesesSource, setHypothesesSource] = useState<string | null>(null);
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

  const [selectedLeverage, setSelectedLeverage] = useState<number>(DEFAULT_DRAFT_LEVERAGE);
  const [latestAnalysis, setLatestAnalysis] = useState<any>(null);
  const [universeScanResults, setUniverseScanResults] = useState<any[] | null>(null);
  const [isScanningUniverse, setIsScanningUniverse] = useState<boolean>(false);
  const [universeScanTimestamp, setUniverseScanTimestamp] = useState<string | null>(null);
  const [universeScanProgress, setUniverseScanProgress] = useState<{ done: number; total: number } | null>(null);
  // What the last scan actually did (per-symbol failures included); the view shows it instead of an empty table.
  const [universeScanReport, setUniverseScanReport] = useState<UniverseScanReport | null>(null);
  const scanInFlightRef = useRef(false);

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
  const { marketSnapshots, binanceAccount, userAccountEquity, tickerFeed } = market;

  // Backend snapshot every 5 s plus an independent 5 s kill-switch status poll (the only source of safetyState).
  const backend = useBackendSnapshot();
  const { safetyState, availableSymbols, refreshBackendData, refreshSafetyStatus } = backend;

  // No fallback snapshot: until real data for the selected symbol arrives this is null.
  const currentSnapshot: MarketSnapshot | null = marketSnapshots[selectedSymbol] ?? null;
  const [councilConsensus, setCouncilConsensus] = useState<CouncilConsensus>(noConsensus);

  // Intents, local demo ledger and kill-switch commands.
  const desk = useExecutionDesk({
    environment,
    safetyState,
    marketSnapshots,
    binanceAccount,
    selectedSymbol,
    selectedLeverage,
    userAccountEquity,
    tickerFeed,
    availableSymbols,
    addAuditLog,
    refreshSafetyStatus,
  });

  // A new symbol has no analysis yet: clear the previous symbol's analysis, seats and consensus.
  useEffect(() => {
    const clean = selectedSymbol.replace('/', '').toUpperCase();
    setLatestAnalysis((prev: any) => (prev && String(prev.symbol ?? '').replace('/', '').toUpperCase() === clean ? prev : null));
    setAgentSeats([]);
    setCouncilConsensus(noConsensus());
  }, [selectedSymbol]);

  // Registered hypotheses from the Alpha Lifecycle Ledger (read-only; refreshed on demand).
  const refreshHypotheses = useCallback(async () => {
    try {
      const res = await apiFetch('/api/research/pre-registered');
      if (!res.ok) {
        setHypothesesSource(`HTTP ${res.status}`);
        return;
      }
      const data = await res.json();
      const items = Array.isArray(data?.hypotheses) ? data.hypotheses : [];
      setHypotheses(items.map(hypothesisFromLedger).filter((h: AlphaHypothesis | null): h is AlphaHypothesis => h !== null));
      setHypothesesSource(typeof data?.source === 'string' ? data.source : null);
    } catch {
      setHypothesesSource(null);
    }
  }, []);
  useEffect(() => {
    refreshHypotheses();
  }, [refreshHypotheses]);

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
      // Equity is sent only when known; the backend then sizes its advisory intent from it.
      const balanceParam = userAccountEquity !== null ? `&targetAccountBalance=${userAccountEquity}` : '';
      const res = await apiFetch(`/api/decision/pipeline/analyze?symbol=${cleanSym}&timeframe=1h${balanceParam}`);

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

      const newConsensus: CouncilConsensus = {
        source: 'backend',
        regime: mappedRegime,
        regimeConfidence: isNum(analysis.confidence) ? analysis.confidence : 0,
        overallStance,
        compositeScore: isNum(analysis.consensusScore) ? analysis.consensusScore : 0,
        convictionPct: isNum(analysis.confidence) ? Math.round(analysis.confidence * 100) : 0,
        passedRiskGate: isNum(analysis.consensusScore) && Math.abs(analysis.consensusScore) >= 0.15 && mappedRegime !== 'event_risk',
        summaryRationale: `${analysis.regime}: ${analysis.regimeExplanation}`,
        // The analysis returns no per-horizon forecast; none is derived from the score.
        horizonBpsExpected: { h1: NaN, h4: NaN, h12: NaN, h24: NaN },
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
    // One scan at a time from this page. The backend is single-flight too (a second job fails with
    // SCAN_IN_PROGRESS), and React StrictMode runs the scanner's mount effect twice in development:
    // without this guard the second call's failure overwrote the report and re-enabled the button
    // while the first scan was still running.
    if (scanInFlightRef.current) return [];
    scanInFlightRef.current = true;
    setIsScanningUniverse(true);
    addAuditLog({
      level: 'INFO',
      plane: 'Cognition',
      message: translate('runtime.audit.scanStart'),
    });

    try {
      setUniverseScanProgress(null);
      const submitted = await submitJob('universe-scan', {
        timeframe,
        ...(userAccountEquity !== null ? { targetAccountBalance: userAccountEquity } : {}),
      });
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
      setUniverseScanReport({
        requested: isNum(data.requestedSymbols) ? data.requestedSymbols : null,
        scanned: isNum(data.totalScanned) ? data.totalScanned : sorted.length,
        errors: Array.isArray(data.errors)
          ? data.errors.filter((e: any) => e && typeof e.error === 'string').map((e: any) => ({ symbol: String(e.symbol ?? '--'), error: e.error }))
          : [],
        timedOut: data.timedOut === true,
        timeframe: typeof data.timeframe === 'string' ? data.timeframe : timeframe,
        failure: null,
      });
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
      setUniverseScanReport({ requested: null, scanned: null, errors: [], timedOut: false, timeframe, failure: String(err?.message ?? err) });
      addAuditLog({
        level: 'WARN',
        plane: 'Cognition',
        message: translate('runtime.audit.scanError', { error: err.message }),
      });
      return [];
    } finally {
      scanInFlightRef.current = false;
      setIsScanningUniverse(false);
      setUniverseScanProgress(null);
    }
  }, [userAccountEquity, addAuditLog]);

  // Apply the leverage the backend recommended (decision council); nothing when it gave none.
  const applyRecommendedLeverage = useCallback((lev?: number) => {
    const targetLev = lev || councilConsensus.recommendedLeverage;
    if (!targetLev) return;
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
        hypothesesSource,
        refreshHypotheses,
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
        universeScanReport,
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
