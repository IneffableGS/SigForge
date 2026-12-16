import { apiFetch } from './api';
import type { SpecDraft } from './strategySpecs';

export type StrategyArchetype = 'SINGLE_ASSET_RULES' | 'CROSS_SECTIONAL_PORTFOLIO';
export type StrategyCategory =
  | 'trend'
  | 'momentum'
  | 'mean_reversion'
  | 'stat_arb'
  | 'volatility'
  | 'multi_factor'
  | 'breakout';
export type SupportedTimeframe = '15m' | '1h' | '4h' | '1d';
export type BuiltinField = 'close' | 'open' | 'high' | 'low' | 'volume' | 'funding_rate';
export type IndicatorKind =
  | 'sma'
  | 'ema'
  | 'rsi'
  | 'atr'
  | 'atr_pct'
  | 'rv_ann'
  | 'volume_ma'
  | 'volume_ratio'
  | 'donchian_high'
  | 'donchian_low'
  | 'bb_upper'
  | 'bb_mid'
  | 'bb_lower'
  | 'bb_zscore'
  | 'macd_line'
  | 'macd_signal'
  | 'macd_hist'
  | 'adx'
  | 'return_n'
  | 'zscore_close'
  | 'vwap_rolling'
  | 'funding_rate';
export type CrossSectionalFactorKind =
  | 'cs_return_zscore'
  | 'cs_momentum'
  | 'cs_trend_ema_ratio'
  | 'cs_realized_vol'
  | 'cs_funding_carry';
export type ComparatorOp = '>' | '>=' | '<' | '<=' | 'cross_above' | 'cross_below';

export interface IndicatorCatalogItem {
  kind: IndicatorKind;
  labelZh: string;
  labelEn: string;
  category: string;
  defaultParams: Record<string, number>;
  paramBounds: Record<string, { min: number; max: number; integer?: boolean; labelZh: string }>;
  unit: string;
}

export interface IndicatorDef {
  id: string;
  kind: IndicatorKind;
  params: Record<string, number>;
  timeframe?: SupportedTimeframe;
  sourceQuote?: string;
}

export type OperandRef =
  | { type: 'indicator'; id: string }
  | { type: 'field'; field: BuiltinField }
  | { type: 'constant'; value: number };

export interface ConditionClause {
  kind: 'clause';
  id: string;
  left: OperandRef;
  op: ComparatorOp;
  right: OperandRef;
  sourceQuote?: string;
  description?: string;
}

export interface ConditionGroup {
  kind: 'group';
  id: string;
  op: 'AND' | 'OR';
  children: ConditionNode[];
  sourceQuote?: string;
}

export type ConditionNode = ConditionClause | ConditionGroup;

export interface CrossSectionalFactorDef {
  id: string;
  kind: CrossSectionalFactorKind;
  weight: number;
  lookbackBars: number;
  fastBars?: number;
  slowBars?: number;
  sourceQuote?: string;
}

export interface CrossSectionalConfig {
  mode: 'ZSCORE_MEAN_REVERSION' | 'MULTI_FACTOR_RANK';
  factors: CrossSectionalFactorDef[];
  zscoreEntryThreshold: number;
  zscoreExitThreshold: number;
  topBottomFraction: number;
  longShortMode: 'LONG_SHORT' | 'LONG_ONLY';
  rebalanceEveryBars: number;
  weighting: 'EQUAL' | 'INVERSE_VOL';
}

export interface PositionSizingConfig {
  mode: 'FIXED_FRACTION' | 'VOLATILITY_TARGET' | 'ATR_RISK_BUDGET';
  fixedFraction: number;
  targetVolAnnPct: number;
  volLookbackBars: number;
  riskPerTradePct: number;
  atrPeriod: number;
  maxPositionFraction: number;
  sourceQuote?: string;
}

export interface RiskControlConfig {
  stopLossPct: number | null;
  stopLossAtrMult: number | null;
  takeProfitPct: number | null;
  takeProfitAtrMult: number | null;
  trailingStopPct: number | null;
  maxHoldingBars: number | null;
  cooldownBars: number;
  maxLeverage: number;
  maintenanceMarginRate: number;
  maxDrawdownCircuitBreakerPct: number | null;
  sourceQuote?: string;
}

export interface ExecutionConfig {
  signalTiming: 'ON_BAR_CLOSE';
  fillTiming: 'NEXT_BAR_OPEN';
  lookbackBars: number;
  commissionBpsPerSide: number;
  slippageBps: number;
  spreadBps: number;
  includeFunding: boolean;
  initialEquityUsdt: number;
}

export interface ExplicitAssumption {
  field: string;
  value: string;
  reasonZh: string;
  reasonEn: string;
}

export interface ClarificationQuestion {
  id: string;
  field: string;
  questionZh: string;
  questionEn: string;
  suggestions: string[];
}

export interface UnsupportedRequest {
  clause: string;
  reasonZh: string;
  reasonEn: string;
  blocking: boolean;
}

export interface StrategySpecV1 {
  schemaVersion: 'sigforge.strategy_spec.v1';
  id: string;
  name: string;
  category: StrategyCategory;
  archetype: StrategyArchetype;
  market: 'BINANCE_USDT_PERP';
  symbols: string[];
  timeframe: SupportedTimeframe;
  direction: 'LONG_ONLY' | 'SHORT_ONLY' | 'LONG_SHORT';
  indicators: IndicatorDef[];
  entryLong: ConditionNode | null;
  exitLong: ConditionNode | null;
  entryShort: ConditionNode | null;
  exitShort: ConditionNode | null;
  crossSectional: CrossSectionalConfig | null;
  sizing: PositionSizingConfig;
  risk: RiskControlConfig;
  execution: ExecutionConfig;
  provenance: {
    originalPrompt: string;
    intentSummaryZh: string;
    intentSummaryEn: string;
    hypothesisZh: string;
    hypothesisEn: string;
    explicitAssumptions: ExplicitAssumption[];
    clarificationQuestions: ClarificationQuestion[];
    unsupportedRequests: UnsupportedRequest[];
  };
}

export interface ValidationIssue {
  severity: 'ERROR' | 'WARNING' | 'INFO';
  code: string;
  field: string;
  messageZh: string;
  messageEn: string;
  impactZh: string;
  suggestionZh: string;
}

export interface ValidationReport {
  valid: boolean;
  canBacktest: boolean;
  specHash: string;
  warmupBars: number;
  effectiveSampleBars: number;
  astDepth: number;
  clauseCount: number;
  lookaheadSafe: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  infos: ValidationIssue[];
  summaryZh: string;
}

export interface SpecDiffEntry {
  path: string;
  labelZh: string;
  before: string;
  after: string;
}

export type ParserMode = 'gemini_interactions' | 'deterministic_local_parser';

export interface BacktestTradeRecord {
  id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  entryTime: number;
  exitTime: number;
  entryPrice: number;
  exitPrice: number;
  triggerPrice?: number | null;
  rawFillPrice?: number;
  qty: number;
  notionalUsdt: number;
  grossPnlUsdt: number;
  feeUsdt: number;
  slippageUsdt: number;
  fundingUsdt: number;
  liquidationFeeUsdt?: number;
  netPnlUsdt: number;
  returnPct: number;
  holdingBars: number;
  exitReason: string;
}

export interface RejectedOrderRecord {
  ts: number;
  symbol: string;
  side: 'LONG' | 'SHORT' | 'EXIT';
  reason: string;
  detail: string;
}

export interface EquityPoint {
  ts: number;
  equity: number;
  returnPct: number;
  benchmarkReturnPct: number;
  drawdownPct: number;
  leverage: number;
  cost15xReturnPct?: number;
  cost2xReturnPct?: number;
}

export interface CoreBacktestMetrics {
  initialEquityUsdt: number;
  finalEquityUsdt: number;
  totalReturnPct: number;
  annualizedReturnPct: number;
  cagrPct?: number | null;
  benchmarkReturnPct: number;
  excessReturnPct: number;
  maxDrawdownPct: number;
  maxDrawdownDurationBars: number;
  annualizedVolPct: number;
  downsideVolPct: number;
  sharpe: number;
  sortino: number;
  calmar: number;
  tradeCount: number;
  winRatePct: number;
  payoffRatio: number | null;
  profitFactor: number | null;
  expectancyUsdt: number;
  avgHoldingBars: number;
  turnoverRatio: number;
  avgLeverage: number;
  maxLeverageUsed: number;
  capitalUtilizationPct: number;
  totalGrossPnlUsdt: number;
  totalFeeUsdt: number;
  totalSlippageUsdt: number;
  liquidationFeeUsdt?: number;
  netFundingUsdt: number;
  totalNetPnlUsdt: number;
  costDragPctOfGross: number | null;
  liquidationCount: number;
  circuitBreakerTriggered: boolean;
  rejectedOrderCount?: number;
  returnBasis?: string;
  annualizationFactor?: number;
  metricReliability?: 'SUFFICIENT' | 'LOW_SAMPLE' | 'NO_TRADES';
}

export type ExecutionFidelityTier =
  | 'IDEAL_CLOSE_ONLY'
  | 'CONSERVATIVE_OHLC_NEXT_OPEN'
  | 'DELAY_ADJUSTED_OHLC'
  | 'HIGH_FIDELITY_TICK_L2_UNAVAILABLE';

export type WalkForwardEvaluationMode = 'FIXED_PARAM_ROLLING_EVALUATION' | 'PER_FOLD_OPTIMIZED_WFO';

export type PitUniverseStatus = 'PIT_CONTRACT_LOADED' | 'NON_PIT_PUBLIC_REST_UNIVERSE' | 'PIT_CONTRACT_BLOCKED_ABSENT';

export interface QualificationBreakdown {
  engineeringValidity: {
    status: 'PASS' | 'FAIL';
    reasonZh: string;
  };
  dataResearchQualification: {
    status: 'QUALIFIED' | 'DEGRADED' | 'BLOCKED';
    pitUniverseStatus: PitUniverseStatus;
    fundingCoveragePct: number;
    missingBarGaps: number;
    reasonZh: string;
  };
  statisticalSufficiency: {
    status: 'SUFFICIENT' | 'WEAK' | 'INSUFFICIENT';
    tradeCount: number;
    hacPValueOneSided: number | null;
    blockBootstrapPValue: number | null;
    dsrProbability: number | null;
    effectiveTrialsCount: number;
    reasonZh: string;
  };
  economicFeasibilityAfterCosts: {
    status: 'FEASIBLE' | 'MARGINAL' | 'UNPROFITABLE';
    netReturn1xPct: number;
    netReturn15xPct: number | null;
    netReturn2xPct: number | null;
    excessVsFundingBenchPct: number | null;
    reasonZh: string;
  };
  productionAuthority: {
    status: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';
    reasonZh: string;
  };
}

export interface PeriodSplitMetrics {
  label: string;
  startTs: number;
  endTs: number;
  bars: number;
  tradeCount?: number;
  returnPct: number;
  benchmarkReturnPct: number;
  excessReturnPct?: number;
  sharpe: number;
  maxDrawdownPct: number;
  purgedGapBars?: number;
  evaluationMode?: WalkForwardEvaluationMode;
}

export interface OosStatisticalSummary {
  sampleBars: number;
  meanBarReturnBps: number;
  tStat: number;
  pValueOneSided: number;
  significantAt5Pct: boolean;
  hacTStat?: number;
  hacPValueOneSided?: number;
  hacLags?: number;
  lag1Autocorr?: number;
  blockBootstrapPValue?: number;
  blockBootstrapSharpeCi95?: [number, number];
  blockLength?: number;
  bootstrapIterations?: number;
  dsrProbability?: number;
  expectedMaxNullSharpe?: number;
  effectiveTrialsCount?: number;
  skewness?: number;
  excessKurtosis?: number;
  significantRobustAt5Pct?: boolean;
  holdoutGovernanceNoticeZh: string;
}

export interface RegimeBreakdownRow {
  regime: string;
  labelZh: string;
  bars: number;
  sharePct: number;
  returnPct: number;
  benchmarkReturnPct: number;
  sharpe: number;
}

export interface ParamSensitivityPoint {
  label: string;
  paramName: string;
  paramValue: number;
  totalReturnPct: number;
  sharpe: number;
  maxDrawdownPct: number;
  tradeCount: number;
}

export interface ParamSensitivityGridCell {
  xIndex: number;
  yIndex: number;
  xLabel: string;
  yLabel: string;
  xValue: number;
  yValue: number;
  isBase: boolean;
  totalReturnPct: number;
  sharpe: number;
  maxDrawdownPct: number;
  tradeCount: number;
}

export interface ParamSensitivityGrid {
  xParamName: string;
  yParamName: string;
  xLabels: string[];
  yLabels: string[];
  cells: ParamSensitivityGridCell[];
  positiveSharpeSharePct: number;
  sharpeSpread: number;
  stabilityVerdict: 'ROBUST' | 'MODERATE' | 'FRAGILE' | 'INSUFFICIENT';
  failureConditionsZh: string[];
}

export interface SymbolContributionRow {
  symbol: string;
  tradeCount: number;
  winRatePct: number;
  netPnlUsdt: number;
  returnContributionPct: number;
  feeUsdt: number;
  fundingUsdt: number;
}

export interface FundingAuditReport {
  enabled: boolean;
  usesFundingSignal: boolean;
  overallStatus: 'COMPLETE' | 'PARTIAL' | 'MISSING' | 'FETCH_FAILED' | 'DISABLED';
  overallCoveragePct: number;
  expectedSettlements: number;
  matchedSettlements: number;
  missingSettlements: number;
  intraBarFundingAmbiguityCount?: number;
}

export type QualificationStatus =
  | 'QUALIFIED_RESEARCH'
  | 'DEGRADED_FUNDING_COVERAGE'
  | 'LOW_SAMPLE_WARNING'
  | 'BLOCKED_FUNDING_UNAVAILABLE';

export interface BacktestRunResult {
  runId: string;
  specId: string;
  specHash: string;
  versionNumber: number;
  executedAt: number;
  elapsedMs: number;
  executionAuthority: 'OFFLINE_RESEARCH_ONLY';
  engineVersion?: string;
  costModelVersion?: string;
  executionFidelityTier?: ExecutionFidelityTier;
  dataTier?: string;
  marginModel?: string;
  qualificationStatus?: QualificationStatus;
  qualificationReasonsZh?: string[];
  qualificationBreakdown?: QualificationBreakdown;
  fundingAudit?: FundingAuditReport;
  benchmarkMeta?: {
    kind: string;
    rebalanced: boolean;
    costAdjusted: boolean;
    includesFunding?: boolean;
    benchmarkFundingCarryPct?: number;
    fundingAdjustedBenchmarkReturnPct?: number;
    excessReturnVsFundingBenchPct?: number;
    noteZh: string;
  };
  dataSnapshot: {
    source: string;
    dataFingerprintSha256?: string;
    symbols: string[];
    timeframe: SupportedTimeframe;
    barCount: number;
    warmupBars: number;
    effectiveBars: number;
    startTs: number;
    endTs: number;
    fundingCoveragePct: number;
    missingBarGaps?: number;
    pitUniverseStatus?: PitUniverseStatus;
    noLookaheadVerified: true;
  };
  metrics1x: CoreBacktestMetrics;
  metrics15x?: CoreBacktestMetrics | null;
  metrics2x: CoreBacktestMetrics | null;
  delayStress1Bar?: CoreBacktestMetrics | null;
  isOos: {
    inSample: PeriodSplitMetrics;
    outOfSample: PeriodSplitMetrics;
    embargoBars?: number;
    oosStats?: OosStatisticalSummary;
  } | null;
  walkForward: PeriodSplitMetrics[];
  walkForwardMeta?: {
    evaluationMode: WalkForwardEvaluationMode;
    embargoBars: number;
    noteZh: string;
  };
  regimeBreakdown: RegimeBreakdownRow[];
  paramSensitivity: ParamSensitivityPoint[];
  paramSensitivityGrid?: ParamSensitivityGrid | null;
  symbolBreakdown: SymbolContributionRow[];
  rejectedOrders?: RejectedOrderRecord[];
  equityCurve: EquityPoint[];
  trades: BacktestTradeRecord[];
}

export interface ReproduceRunResponse {
  exactMatch: boolean;
  diffFields: string[];
  originalRunId: string;
  reproducedRunId: string;
  specHash: string;
  dataFingerprintSha256: string;
  engineVersion: string;
  verifiedAt: number;
}

export interface DiagnosisSuggestion {
  id: string;
  titleZh: string;
  hypothesisZh: string;
  evidenceZh: string;
  instruction: string;
}

export interface BacktestDiagnosisResponse {
  parserMode: ParserMode;
  llmConfigured: boolean;
  llmModel: string | null;
  llmError: string | null;
  overallAssessmentZh: string;
  keyFindingsZh: string[];
  overfittingRisksZh: string[];
  suggestions: DiagnosisSuggestion[];
  caveatZh: string;
}

export interface StrategyVersionRecord {
  versionNumber: number;
  createdAt: number;
  sourceAction: 'PARSE_NL' | 'MODIFY_NL' | 'MANUAL_EDIT';
  noteZh: string;
  parserMode: ParserMode | 'manual';
  specHash: string;
  spec: StrategySpecV1;
  diffsFromPrev: SpecDiffEntry[];
  validation: ValidationReport;
}

export interface StrategyChatTurn {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  ts: number;
  versionNumber?: number;
}

export interface StrategySessionRecord {
  sessionId: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  activeVersion: number;
  turns: StrategyChatTurn[];
  versions: StrategyVersionRecord[];
  runs: BacktestRunResult[];
  diagnoses: Record<string, BacktestDiagnosisResponse>;
}

export interface StrategySessionSummary {
  sessionId: string;
  title: string;
  updatedAt: number;
  versionCount: number;
  runCount: number;
  latestSpecHash: string;
  latestReturnPct: number | null;
  latestSharpe: number | null;
}

export interface StrategyBuilderCatalog {
  schemaVersion: string;
  executionAuthority: 'OFFLINE_RESEARCH_ONLY';
  llmConfigured: boolean;
  parserDefaultMode: ParserMode;
  indicators: IndicatorCatalogItem[];
  symbols: string[];
  timeframes: SupportedTimeframe[];
  storeMeta: {
    schemaVersion: string;
    storagePath: string;
    restoredOnBoot: boolean;
    restoredCount: number;
    sessionCount: number;
  };
}

async function readJsonOrThrow<T>(res: Response): Promise<T> {
  const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : typeof body.error === 'string' ? body.error : `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return body as T;
}

export async function fetchStrategyCatalog(): Promise<StrategyBuilderCatalog> {
  const res = await apiFetch('/api/strategy-builder/catalog');
  return readJsonOrThrow<StrategyBuilderCatalog>(res);
}

export async function listStrategySessions(): Promise<{ sessions: StrategySessionSummary[] }> {
  const res = await apiFetch('/api/strategy-builder/sessions');
  return readJsonOrThrow<{ sessions: StrategySessionSummary[] }>(res);
}

export async function getStrategySession(sessionId: string): Promise<{ session: StrategySessionRecord }> {
  const res = await apiFetch(`/api/strategy-builder/sessions/${encodeURIComponent(sessionId)}`);
  return readJsonOrThrow<{ session: StrategySessionRecord }>(res);
}

export async function parseNaturalLanguage(prompt: string): Promise<{
  session: StrategySessionRecord;
  parseResult: {
    parserMode: ParserMode;
    llmConfigured: boolean;
    llmModel: string | null;
    llmError: string | null;
    spec: StrategySpecV1;
    validation: ValidationReport;
    needsClarification: boolean;
  };
}> {
  const res = await apiFetch('/api/strategy-builder/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  });
  return readJsonOrThrow(res);
}

export async function modifyStrategyWithNl(
  sessionId: string,
  instruction: string,
  spec?: StrategySpecV1,
): Promise<{
  session: StrategySessionRecord | null;
  modifyResult: {
    parserMode: ParserMode;
    llmConfigured: boolean;
    llmModel: string | null;
    llmError: string | null;
    spec: StrategySpecV1;
    diffs: SpecDiffEntry[];
    changeSummaryZh: string;
    validation: ValidationReport;
  };
}> {
  const res = await apiFetch('/api/strategy-builder/modify', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sessionId, instruction, spec }),
  });
  return readJsonOrThrow(res);
}

export async function validateStrategyDraft(params: {
  spec: StrategySpecV1;
  sessionId?: string;
  saveVersion?: boolean;
  noteZh?: string;
}): Promise<{
  validation: ValidationReport;
  diffs: SpecDiffEntry[];
  session: StrategySessionRecord | null;
}> {
  const res = await apiFetch('/api/strategy-builder/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return readJsonOrThrow(res);
}

export async function runStrategyBacktest(params: {
  spec: StrategySpecV1;
  sessionId?: string;
  versionNumber?: number;
  runCostStress2x?: boolean;
  runParamSensitivity?: boolean;
}): Promise<{
  run: BacktestRunResult;
  validation: ValidationReport;
  session: StrategySessionRecord | null;
}> {
  const res = await apiFetch('/api/strategy-builder/backtest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return readJsonOrThrow(res);
}

export async function diagnoseStrategyRun(params: {
  sessionId?: string;
  runId?: string;
  spec?: StrategySpecV1;
  run?: BacktestRunResult;
}): Promise<{
  diagnosis: BacktestDiagnosisResponse;
  session: StrategySessionRecord | null;
}> {
  const res = await apiFetch('/api/strategy-builder/diagnose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return readJsonOrThrow(res);
}

export async function reproduceStrategyRun(params: {
  sessionId: string;
  runId: string;
}): Promise<ReproduceRunResponse> {
  const res = await apiFetch('/api/strategy-builder/reproduce', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return readJsonOrThrow<ReproduceRunResponse>(res);
}

export async function fetchResearchExperiments(limit = 30): Promise<{
  summary: {
    totalExperiments: number;
    succeededCount: number;
    validationBlockedCount: number;
    fundingBlockedCount: number;
    executionFailedCount: number;
    totalTrialsTracked: number;
    holdoutStatus: string;
  };
  entries: Array<{
    experimentId: string;
    recordedAt: number;
    sessionId: string | null;
    runId: string | null;
    specName: string;
    specHash: string;
    outcome: string;
    failureReason: string | null;
    cumulativeTrialsInSession: number;
  }>;
}> {
  const res = await apiFetch(`/api/research/experiments?limit=${encodeURIComponent(String(limit))}`);
  return readJsonOrThrow(res);
}

export function mapSpecToLegacyWeeklyDraft(spec: StrategySpecV1): SpecDraft {
  const isCross = spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO';
  const end = new Date().toISOString().slice(0, 10);
  const start = new Date(Date.now() - 180 * 86_400_000).toISOString().slice(0, 10);
  return {
    name: spec.name,
    universe: 'u100',
    symbols: [...spec.symbols],
    rule: isCross ? 'quantile_long_short' : 'trend_sign',
    direction: 'long',
    quantile: spec.crossSectional?.topBottomFraction ?? 0.2,
    perLeg: Math.max(2, Math.floor(spec.symbols.length / 2)),
    lookbacks: [28, 84],
    signalSource: 'panel_factor',
    factor: isCross ? 'return_zscore_24' : '',
    experiment: '',
    start,
    end,
    hypothesisId: spec.id,
    submittedBy: 'strategy-builder',
  };
}
