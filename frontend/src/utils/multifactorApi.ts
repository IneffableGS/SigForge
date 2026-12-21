import { apiFetch } from './api';

export interface MultiFactorComponent {
  factorId: string;
  sign: 1 | -1;
  weight: number;
  role: 'ALPHA' | 'CONFIRMATION' | 'RISK_PENALTY';
}

export interface MultiFactorModelSpec {
  modelId: string;
  version: string;
  name: string;
  family: 'BASELINE_8F' | 'SINGLE_FACTOR_ABLATION' | 'CRYPTO_NATIVE' | 'ADAPTIVE_ORTHO';
  scheme: 'STATIC_WEIGHTED' | 'LAYERED_RISK_MANAGED' | 'CAUSAL_ICIR_SHRINKAGE' | 'LOWDIN_ORTHO';
  description: string;
  components: MultiFactorComponent[];
  f08PenaltyScale?: number;
  usesCuratedStaticSector: boolean;
}

export interface MultiFactorModelEvalResult {
  modelId: string;
  name: string;
  family: MultiFactorModelSpec['family'];
  scheme: MultiFactorModelSpec['scheme'];
  usesCuratedStaticSector: boolean;
  interval: '1d' | '4h';
  horizonBars: number;
  horizonDays: number;
  validPeriods: number;
  nonOverlappingPeriods: number;
  rankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  bhFdrQValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossEconomicSpreadBps: number | null;
  netEconomicSpreadBps: number | null;
  meanTurnover: number | null;
  positivePhaseShare: number | null;
  minPhaseNetBps: number | null;
  maxPhaseNetBps: number | null;
  quintileBucketsBps: Array<number | null>;
  quantileMonotonicity: number | null;
  exploratoryNetBps: number | null;
  internalOosNetBps: number | null;
  internalOosIc: number | null;
  deltaVsOrig8fNetBps: number | null;
  deltaVsDualCoreNetBps: number | null;
  verdict: 'OUTPERFORMS_BASELINE' | 'POSITIVE_NET_EXPLORATORY' | 'NEGATIVE_NET_FAIL' | 'INSUFFICIENT_DATA';
}

export interface MultiFactorFusionStudyReport {
  schemaVersion: string;
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: string;
  authoritativeKernelAttached: boolean;
  productionAuthority: string;
  archiveRootSha256: string;
  pitStatus: string;
  prospectiveHoldoutLockUtc: string;
  results1d: MultiFactorModelEvalResult[];
  results4h: MultiFactorModelEvalResult[];
  bestModel1d: string | null;
  bestModel4h: string | null;
  ablationSummary: string;
}

export interface MultiFactorModelsApiResponse {
  catalog: MultiFactorModelSpec[];
  study: MultiFactorFusionStudyReport | null;
  runtime_mode: string;
  authoritative_kernel_attached: boolean;
  production_authority: string;
}

export interface AssetFactorContribution {
  factorId: string;
  role: 'ALPHA' | 'CONFIRMATION' | 'RISK_PENALTY';
  sign: 1 | -1;
  rawValue?: number | null;
  effectiveWeight?: number;
  weight?: number;
  zScore: number | null;
  contribution: number;
}

export interface LiveScreenerRow {
  symbol: string;
  sector: string;
  sectorPitStatus: string;
  rank: number;
  rankDelta7d: number | null;
  percentile: number;
  compositeScore: number;
  signalBucket: 'LONG_CANDIDATE' | 'NEUTRAL' | 'SHORT_CANDIDATE';
  riskPenalty: number;
  e05LiquidityGatePassed: boolean;
  adv14Usdt: number | null;
  closedBarClose: number | null;
  livePrice: number | null;
  liveChange24hPct: number | null;
  liveFundingRateBps: number | null;
  contributions: AssetFactorContribution[];
  scoreHistory14d: Array<{ ts: string; score: number | null; rank: number | null }>;
}

export interface SectorBreadthItem {
  sector: string;
  count: number;
  meanCompositeScore: number;
  breadthAbove20dEmaPct: number;
  meanFundingBps: number | null;
  topSymbol: string;
  pitTaxonomyStatus: string;
}

export interface LiveMultiFactorScreenerResponse {
  schemaVersion: string;
  runtimeMode: string;
  authoritativeKernelAttached: boolean;
  productionAuthority: string;
  dataFreshnessSeparation: {
    factorScoreSource: 'LAST_CLOSED_BAR';
    factorScoreBarCloseUtc: string | null;
    liveOverlaySource: 'UNCLOSED_OBSERVATION_ONLY';
    liveOverlayUpdatedUtc: string | null;
    holdoutIsolationNotice: string;
  };
  coverage: {
    scoredContracts: number;
    eligibleContracts: number;
    archivedContracts: number;
    totalMarketContracts: number;
    coverageNote: string;
  };
  activeModel: MultiFactorModelSpec;
  availableModels: Array<{
    modelId: string;
    name: string;
    family: MultiFactorModelSpec['family'];
    scheme: MultiFactorModelSpec['scheme'];
    usesCuratedStaticSector: boolean;
  }>;
  latestWeights: Record<string, number>;
  regimeSummary: {
    btcRegime: 'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL';
    crossSectionDispersion: number | null;
    flowBreadthPositivePct: number | null;
    crowdingMeanFunding7dBps: number | null;
    crowdingExtremeSharePct: number | null;
    volStressSharePct: number | null;
    trendBreadthAbove20dPct: number | null;
    longCandidatesCount: number;
    shortCandidatesCount: number;
  };
  sectorBreadth: SectorBreadthItem[];
  rows: LiveScreenerRow[];
  runtimeBoundary?: {
    activeMode: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION';
    availableModes: ['HISTORICAL_RESEARCH_REPLAY', 'LIVE_MARKET_OBSERVATION', 'LOCKED_HOLDOUT'];
    holdoutLockDateUtc: string;
    holdoutLockStatus: 'LOCKED_UNTOUCHED';
    holdoutFirewallActive: boolean;
    liveFeedbackIntoResearchForbidden: boolean;
    modeDescription: string;
  };
}

export interface PortfolioAttribution {
  initialCapitalUsd: number;
  endingEquityUsd: number;
  netPnlUsd: number;
  pricePnlUsd: number;
  fundingPnlUsd: number;
  feeSlippagePnlUsd: number;
  marketImpactPnlUsd: number;
  longLegPnlUsd: number;
  shortLegPnlUsd: number;
  accountingResidualUsd: number;
  independentLedgerResidualUsd?: number;
  endingCashUsd?: number;
  realizedPnlUsd?: number;
  unrealizedPnlUsd?: number;
  maxMarginUtilizationPct?: number;
  liquidationEventsCount?: number;
  missingFundingAudit?: {
    heldPositionBars: number;
    missingFundingPosBars: number;
    missingFundingPosBarSharePct: number;
    conservativeStress5bpsPerDayUsd: number;
  };
}

export interface PortfolioEquityPoint {
  ts: string;
  tsMs: number;
  equity: number;
  drawdownPct: number;
  grossLeverage: number;
  netExposure: number;
  cumFundingUsd: number;
}

export interface PortfolioSplitMetrics {
  label: string;
  startUtc: string;
  endUtc: string;
  bars: number;
  totalReturnPct: number;
  cagrPct: number;
  annualizedSharpe: number | null;
  maxDrawdownPct: number;
  netPnlUsd: number;
}

export interface PortfolioBacktestResult {
  strategyId: string;
  familyId: string;
  label: string;
  modelId: string;
  usesCuratedStaticSector: boolean;
  config: {
    interval: '1d' | '4h';
    rebalanceDays: number;
    construction: 'LONG_ONLY' | 'LONG_SHORT' | 'BETA_NEUTRAL' | 'VOL_TARGET';
    weighting: 'EQUAL_WEIGHT' | 'INVERSE_VOL' | 'RISK_BUDGET_F08';
    costBpsRoundTrip: number;
    executionDelayBars: number;
    turnoverBufferPct: number;
  };
  engineVersion: string;
  runtimeMode: string;
  productionAuthority: string;
  pitStatus: string;
  firstTsUtc: string | null;
  lastTsUtc: string | null;
  activeBars: number;
  rebalanceCount: number;
  delistedExitsCount: number;
  betaNeutralInfeasibleBars: number;
  fundingCoverageRatio: number;
  totalReturnPct: number;
  cagrPct: number;
  annualizedVolPct: number;
  annualizedSharpe: number | null;
  sortinoRatio: number | null;
  calmarRatio: number | null;
  maxDrawdownPct: number;
  winRatePct: number;
  annualizedTurnover: number;
  avgGrossLeverage: number;
  avgNetExposure: number;
  avgRealizedBtcBeta: number | null;
  corrWithBtc: number | null;
  corrWithEth: number | null;
  attribution: PortfolioAttribution;
  byYear: Array<{
    year: string;
    bars: number;
    returnPct: number;
    annualizedSharpe: number | null;
    maxDrawdownPct: number;
    fundingPnlUsd: number;
    netPnlUsd: number;
  }>;
  byRegime: Array<{
    regime: string;
    bars: number;
    totalReturnPct: number;
    annualizedSharpe: number | null;
    netPnlUsd: number;
  }>;
  exploratorySplit: PortfolioSplitMetrics;
  internalOosSplit: PortfolioSplitMetrics;
  equityCurve: PortfolioEquityPoint[];
  tailAndBetaAudit?: {
    dailySkewness: number | null;
    dailyExcessKurtosis: number | null;
    top1DayDate: string | null;
    top1DayReturnPct: number | null;
    worst1DayDate: string | null;
    worst1DayReturnPct: number | null;
    exTop1DaySharpe: number | null;
    exTop1DayCagrPct: number | null;
    realizedFullSampleBtcBeta: number | null;
    maxAbsRolling60dBtcBeta: number | null;
    rolling60dBtcBetaStd: number | null;
    dynamicWeightsUsed?: boolean;
  };
  verdict: 'CANDIDATE_PASS_EXPLORATORY' | 'MARGINAL_EXPLORATORY' | 'CANDIDATE_FAIL' | 'INSUFFICIENT_DATA';
  verdictReasons: string[];
}

export interface M3PortfolioSuiteReport {
  schemaVersion: string;
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: string;
  authoritativeKernelAttached: boolean;
  productionAuthority: string;
  archiveRootSha256: string;
  pitStatus: string;
  prospectiveHoldoutLockUtc: string;
  totalTrialsRecorded: number;
  benchmarks: {
    btc: { totalReturnPct: number; cagrPct: number; annualizedSharpe: number | null; maxDrawdownPct: number };
    eth: { totalReturnPct: number; cagrPct: number; annualizedSharpe: number | null; maxDrawdownPct: number };
  };
  results: PortfolioBacktestResult[];
  familySummary: Array<{
    familyId: string;
    variantsTested: number;
    passedCount: number;
    bestStrategyId: string;
    bestSharpe: number | null;
    bestCagrPct: number;
    bestMaxDrawdownPct: number;
  }>;
  topCandidateIds: string[];
  simpleVsComplexComparison?: {
    simpleBaselineId: string;
    simpleSharpe: number | null;
    simpleCagrPct: number;
    simpleMaxDdPct: number;
    simpleCalmar: number | null;
    comparisons: Array<{
      complexStrategyId: string;
      sharpeDelta: number | null;
      cagrDeltaPct: number;
      maxDdDeltaPct: number;
      calmarDelta: number | null;
      beatsSimpleOnSharpe: boolean;
      beatsSimpleOnCalmar: boolean;
      note: string;
    }>;
  };
}

export interface PortfolioSuiteApiResponse {
  available: boolean;
  suite: M3PortfolioSuiteReport | null;
}

export interface WalkForwardFold {
  foldIndex: number;
  trainStart: string;
  trainEnd: string;
  purgeEmbargoDays: number;
  testStart: string;
  testEnd: string;
  selectedStrategyId: string;
  trainSharpe: number | null;
  testSharpe: number | null;
  testReturnPct: number;
  testMaxDrawdownPct: number;
}

export interface ValidationSuiteReport {
  schemaVersion: string;
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: string;
  authoritativeKernelAttached: boolean;
  productionAuthority: string;
  archiveRootSha256: string;
  pitStatus: string;
  holdoutIntegrity: {
    prospectiveHoldoutLockUtc: string;
    holdoutTouched: boolean;
    maxObservedDataDate: string | null;
    preregistrationDraftPath: string;
    preregistrationDraftPresent: boolean;
    confirmatoryRegistryModified: boolean;
  };
  walkForward: {
    purgeDays: number;
    embargoDays: number;
    fixedParamRollingEvaluation: {
      protocol: 'FIXED_PARAM_ROLLING_EVALUATION';
      strategyId: string;
      folds: WalkForwardFold[];
      meanTestSharpe: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
    };
    inFoldReestimatedWalkForward: {
      protocol: 'IN_FOLD_REESTIMATED_WALK_FORWARD';
      candidatePoolSize: number;
      folds: WalkForwardFold[];
      meanTrainSharpe: number | null;
      meanTestSharpe: number | null;
      isToOosRetentionRatio: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
    };
  };
  cscvPbo: {
    status: string;
    reason: string;
    numStrategies: number;
    commonDays: number;
    numBlocks: number;
    numCombinations: number;
    pbo: number | null;
    meanOosRankPct: number | null;
    oosLossProb: number | null;
    medianLogit: number | null;
    isVsOosSharpeCorrelation: number | null;
    logitBins: Array<{ binLabel: string; count: number }>;
  };
  cscvPboDiagnostics?: {
    full1d49y: ValidationSuiteReport['cscvPbo'];
    competitiveSubset3y: ValidationSuiteReport['cscvPbo'];
    competitiveSubset1d49y: ValidationSuiteReport['cscvPbo'];
    excludedBaselineIds: string[];
    truncationAuditNote: string;
  };
  walkForwardDiagnostics?: {
    discrepancyDiagnosis: string;
    full49y1dFixedParam: {
      protocol: string;
      label: string;
      windowStart: string | null;
      windowEnd: string | null;
      commonDays: number;
      candidatePoolSize: number;
      folds: WalkForwardFold[];
      meanTrainSharpe: number | null;
      meanTestSharpe: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
      strategySwitchCount: number;
      switchingCostBpsPerSwitch: number;
      switchingCostTotalPct: number;
      postSwitchCombinedOosReturnPct: number;
      postSwitchCombinedOosSharpe: number | null;
    };
    full49y1dInFold: {
      protocol: string;
      label: string;
      windowStart: string | null;
      windowEnd: string | null;
      commonDays: number;
      candidatePoolSize: number;
      folds: WalkForwardFold[];
      meanTrainSharpe: number | null;
      meanTestSharpe: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
      strategySwitchCount: number;
      switchingCostBpsPerSwitch: number;
      switchingCostTotalPct: number;
      postSwitchCombinedOosReturnPct: number;
      postSwitchCombinedOosSharpe: number | null;
    };
    marketNeutralPool49y1dInFold: {
      protocol: string;
      label: string;
      windowStart: string | null;
      windowEnd: string | null;
      commonDays: number;
      candidatePoolSize: number;
      folds: WalkForwardFold[];
      meanTrainSharpe: number | null;
      meanTestSharpe: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
      strategySwitchCount: number;
      switchingCostBpsPerSwitch: number;
      switchingCostTotalPct: number;
      postSwitchCombinedOosReturnPct: number;
      postSwitchCombinedOosSharpe: number | null;
    };
  };
  strategyTrialAccounting?: {
    m3RecordedTrials: number;
    comparablePoolSize: number;
    effectiveIndependentStrategyTrials: number;
    effectiveIndependentStrategyTrialsRounded: number;
    top3EigenvalueSharePct: number;
    m1rFactorHorizonPairsTotal: number;
    m2FusionModelsCount: number;
    rawMultiStageTotalTrials: number;
    separationNote: string;
  };
  dsrTable: Array<{
    strategyId: string;
    label: string;
    observedSharpe: number | null;
    dsrAtRecordedTrials: number | null;
    dsrAtConservativeTrials: number | null;
    dsrAtNEffStrat?: number | null;
    dsrAtMultiStageTrials?: number | null;
    recordedTrialsCount: number;
    conservativeTrialsCount: number;
    nEffStratCount?: number;
    multiStageTrialsCount?: number;
    skewness: number | null;
    kurtosis: number | null;
    observations: number;
    passesDsr95: boolean;
    passesDsr95AtNEffStrat?: boolean;
    passesDsr95AtMultiStage?: boolean;
  }>;
  stabilityAndStress: {
    cadenceSensitivity: Array<{
      strategyId: string;
      interval: string;
      rebalanceDays: number;
      cagrPct: number;
      sharpe: number | null;
      maxDrawdownPct: number;
    }>;
    costStress: Array<{
      strategyId: string;
      costBpsRoundTrip: number;
      cagrPct: number;
      sharpe: number | null;
      internalOosSharpe: number | null;
      maxDrawdownPct: number;
    }>;
    executionDelayStress: Array<{
      strategyId: string;
      executionDelayBars: number;
      cagrPct: number;
      sharpe: number | null;
      internalOosSharpe: number | null;
    }>;
    constructionComparison: Array<{
      strategyId: string;
      construction: string;
      weighting: string;
      cagrPct: number;
      sharpe: number | null;
      maxDrawdownPct: number;
      avgBtcBeta: number | null;
      betaInfeasibleBars: number;
    }>;
  };
  correlationMatrix: {
    labels: string[];
    ids: string[];
    matrix: Array<Array<number | null>>;
  };
  incrementalityVsExistingStrategies: {
    status: 'DEFERRED_HOST_DATA_ABSENT';
    reason: string;
    expectedHostStrategies: Array<{
      strategyCode: string;
      status: string;
      correlationWithTopCandidate: null;
      incrementalSharpeDelta: null;
      expectedArtifactContract: string;
    }>;
  };
  powerAnalysis: {
    alphaOneSided: number;
    targetPower: number;
    requiredYearsByTrueSharpe: Array<{
      assumedTrueSharpe: number;
      requiredYears: number;
      requiredWeeklyRebalances: number;
      powerIn12MonthsPct: number;
    }>;
    interpretationNote: string;
  };
  overallM4aVerdict: string;
  verdictSummary: string[];
}

export interface ValidationApiResponse {
  available: boolean;
  validation: ValidationSuiteReport | null;
  preregistrationDraft: Record<string, unknown> | null;
}

export interface ResearchJobRecord {
  jobId: string;
  type: 'm1r_factor_study' | 'm2_fusion_eval' | 'm3_portfolio_suite' | 'm4a_validation';
  label: string;
  status: 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED' | 'TIMED_OUT';
  progressPct: number;
  stage: string;
  createdAtUtc: string;
  startedAtUtc: string | null;
  finishedAtUtc: string | null;
  elapsedMs: number | null;
  artifactPath: string | null;
  error: string | null;
  resultSummary: Record<string, unknown> | null;
}

export async function fetchMultiFactorScreener(
  modelId?: string,
  mode?: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION',
): Promise<LiveMultiFactorScreenerResponse> {
  const params = new URLSearchParams();
  if (modelId) params.set('modelId', modelId);
  if (mode) params.set('mode', mode);
  const qs = params.toString() ? `?${params.toString()}` : '';
  const res = await apiFetch('/api/market/multifactor-screener' + qs, { signal: AbortSignal.timeout(20_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as LiveMultiFactorScreenerResponse;
}

export async function fetchMultiFactorModels(): Promise<MultiFactorModelsApiResponse> {
  const res = await apiFetch('/api/research/multifactor/models', { signal: AbortSignal.timeout(15_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as MultiFactorModelsApiResponse;
}

export async function fetchPortfolioSuite(): Promise<PortfolioSuiteApiResponse> {
  const res = await apiFetch('/api/research/portfolio/suite', { signal: AbortSignal.timeout(15_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as PortfolioSuiteApiResponse;
}

export async function runCustomPortfolioBacktest(params: {
  modelId: string;
  interval: '1d' | '4h';
  rebalanceDays: number;
  construction: 'LONG_ONLY' | 'LONG_SHORT' | 'BETA_NEUTRAL' | 'VOL_TARGET';
  weighting: 'EQUAL_WEIGHT' | 'INVERSE_VOL' | 'RISK_BUDGET_F08';
  costBpsRoundTrip: number;
  executionDelayBars: number;
  turnoverBufferPct: number;
}): Promise<PortfolioBacktestResult> {
  const res = await apiFetch('/api/research/portfolio/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
    signal: AbortSignal.timeout(60_000),
  });
  const body = (await res.json().catch(() => ({}))) as { result?: PortfolioBacktestResult; detail?: string; error?: string };
  if (!res.ok || !body.result) throw new Error(body.detail ?? body.error ?? `HTTP ${res.status}`);
  return body.result;
}

export async function fetchValidationSuite(): Promise<ValidationApiResponse> {
  const res = await apiFetch('/api/research/validation/cs-mf-crypto', { signal: AbortSignal.timeout(15_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as ValidationApiResponse;
}

export async function fetchResearchJobs(limit = 20): Promise<ResearchJobRecord[]> {
  const res = await apiFetch(`/api/research/jobs?limit=${limit}`, { signal: AbortSignal.timeout(10_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const body = (await res.json()) as { jobs: ResearchJobRecord[] };
  return body.jobs ?? [];
}

export async function enqueueResearchJob(
  type: ResearchJobRecord['type'],
  interval: '1d' | '4h' = '1d',
): Promise<ResearchJobRecord> {
  const res = await apiFetch('/api/research/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type, interval }),
    signal: AbortSignal.timeout(10_000),
  });
  const body = (await res.json().catch(() => ({}))) as { job?: ResearchJobRecord; detail?: string; error?: string };
  if (!res.ok || !body.job) throw new Error(body.detail ?? body.error ?? `HTTP ${res.status}`);
  return body.job;
}

export async function cancelResearchJob(jobId: string): Promise<ResearchJobRecord> {
  const res = await apiFetch(`/api/research/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: 'POST',
    signal: AbortSignal.timeout(10_000),
  });
  const body = (await res.json().catch(() => ({}))) as { job?: ResearchJobRecord; error?: string };
  if (!res.ok || !body.job) throw new Error(body.error ?? `HTTP ${res.status}`);
  return body.job;
}
