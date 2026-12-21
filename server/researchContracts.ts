/**
 * Unified Quantitative Research Contracts & Pure Statistical Inference Primitives.
 *
 * Single source of truth shared across:
 * - Market Intelligence Workbench (`assetNetworkEngine`, `marketIntelligenceEngine`, `probabilisticForecastEngine`)
 * - AI Strategy Builder & Causal Backtest Engine (`strategyBacktestEngine`)
 * - Unified Experiment Registry (`experimentRegistry`)
 *
 * Strictly OFFLINE_RESEARCH_ONLY: never imports execution/live modules and never grants trading authority.
 */

export const PROSPECTIVE_HOLDOUT_LOCK_UTC = '2026-12-01T00:00:00Z';
export const CRYPTO_DAYS_PER_YEAR = 365;
export const CRYPTO_MINUTES_PER_YEAR = CRYPTO_DAYS_PER_YEAR * 24 * 60;

export const UNIFIED_RESEARCH_CONTRACTS_VERSION = 'sigforge.research_contracts.v1' as const;

export const CANONICAL_TIMEFRAME_MINUTES: Record<string, number> = {
  '1m': 1,
  '3m': 3,
  '5m': 5,
  '15m': 15,
  '30m': 30,
  '1h': 60,
  '2h': 120,
  '4h': 240,
  '6h': 360,
  '8h': 480,
  '12h': 720,
  '1d': 1440,
  '1w': 10080,
};

export function barsPerYearForInterval(interval: string): number {
  const mins = CANONICAL_TIMEFRAME_MINUTES[interval] ?? 60;
  return CRYPTO_MINUTES_PER_YEAR / mins;
}

/**
 * Honest execution fidelity taxonomy — explicitly distinguishes simplified OHLC simulation
 * from delay-adjusted simulation and unavailable exchange-grade L2/tick matching.
 */
export type ExecutionFidelityTier =
  | 'IDEAL_CLOSE_ONLY'
  | 'CONSERVATIVE_OHLC_NEXT_OPEN'
  | 'DELAY_ADJUSTED_OHLC'
  | 'HIGH_FIDELITY_TICK_L2_UNAVAILABLE';

/**
 * Explicit Walk-Forward evaluation mode — prevents fixed-parameter rolling evaluation
 * from ever being mislabeled as per-fold re-optimized Walk-Forward Optimization (WFO).
 */
export type WalkForwardEvaluationMode = 'FIXED_PARAM_ROLLING_EVALUATION' | 'PER_FOLD_OPTIMIZED_WFO';

export type PitUniverseStatus = 'PIT_CONTRACT_LOADED' | 'NON_PIT_PUBLIC_REST_UNIVERSE' | 'PIT_CONTRACT_BLOCKED_ABSENT';

/**
 * Five-dimensional research qualification taxonomy (strictly separates engineering execution,
 * data quality, statistical sufficiency, economic feasibility, and production authority).
 */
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

// ============================================================================
// Pure Mathematical & Statistical Inference Primitives
// ============================================================================

export function standardNormalCdf(x: number): number {
  if (!Number.isFinite(x)) return 0.5;
  const sign = x < 0 ? -1 : 1;
  const z = Math.abs(x) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * z);
  const a1 = 0.254829592;
  const a2 = -0.284496736;
  const a3 = 1.421413741;
  const a4 = -1.453152027;
  const a5 = 1.061405429;
  const erf = 1 - (((((a5 * t + a4) * t + a3) * t + a2) * t + a1) * t) * Math.exp(-z * z);
  return 0.5 * (1 + sign * erf);
}

/**
 * Rational approximation to inverse standard normal CDF (Acklam's algorithm, accuracy ~1.15e-9).
 */
export function standardNormalInvCdf(pRaw: number): number {
  const p = Math.min(1 - 1e-12, Math.max(1e-12, pRaw));
  const a = [
    -3.969683028665376e1,
    2.209460984245205e2,
    -2.759285104469687e2,
    1.38357751867269e2,
    -3.066479806614716e1,
    2.506628277459239,
  ];
  const b = [
    -5.447609879822406e1,
    1.615858368580409e2,
    -1.556989798598866e2,
    6.680131188771972e1,
    -1.328068155288572e1,
  ];
  const c = [
    -7.784894002430293e-3,
    -3.223964580411365e-1,
    -2.400758277161838,
    -2.549732539343734,
    4.374664141464968,
    2.938163982698783,
  ];
  const d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996, 3.754408661907416];
  const pLow = 0.02425;
  const pHigh = 1 - pLow;

  if (p < pLow) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
      ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p <= pHigh) {
    const q = p - 0.5;
    const r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  const q = Math.sqrt(-2 * Math.log(1 - p));
  return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
    ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
}

export interface NeweyWestHacResult {
  n: number;
  mean: number;
  naiveSe: number;
  hacSe: number;
  hacLags: number;
  lag1Autocorr: number;
  naiveTStat: number;
  hacTStat: number;
  naivePValueOneSided: number;
  hacPValueOneSided: number;
}

/**
 * Newey-West (1987) Heteroskedasticity & Autocorrelation Consistent (HAC) variance estimator
 * for the sample mean of a financial return series using the Bartlett kernel:
 *   omega_hat = gamma_0 + 2 * sum_{l=1..L} (1 - l / (L + 1)) * gamma_l
 *   hacSe = sqrt(omega_hat / T), default lag L = floor(4 * (T / 100)^(2/9)).
 */
export function computeNeweyWestHac(returns: number[], explicitMaxLag?: number): NeweyWestHacResult {
  const clean = returns.filter(r => Number.isFinite(r));
  const n = clean.length;
  if (n < 3) {
    return {
      n,
      mean: n > 0 ? clean.reduce((s, x) => s + x, 0) / n : 0,
      naiveSe: 0,
      hacSe: 0,
      hacLags: 0,
      lag1Autocorr: 0,
      naiveTStat: 0,
      hacTStat: 0,
      naivePValueOneSided: 1,
      hacPValueOneSided: 1,
    };
  }

  const mean = clean.reduce((s, x) => s + x, 0) / n;
  const centered = clean.map(x => x - mean);

  let gamma0 = 0;
  for (let t = 0; t < n; t++) gamma0 += centered[t] * centered[t];
  gamma0 /= n; // MLE autocovariance for Bartlett PSD guarantee
  const sampleVar = (gamma0 * n) / (n - 1);
  const naiveSe = Math.sqrt(Math.max(0, sampleVar / n));

  let gamma1 = 0;
  for (let t = 1; t < n; t++) gamma1 += centered[t] * centered[t - 1];
  gamma1 /= n;
  const lag1Autocorr = gamma0 > 1e-18 ? Math.max(-1, Math.min(1, gamma1 / gamma0)) : 0;

  const autoLag = Math.max(1, Math.min(Math.floor(n / 3), Math.floor(4 * Math.pow(n / 100, 2 / 9))));
  const L = explicitMaxLag !== undefined ? Math.max(0, Math.min(n - 2, Math.floor(explicitMaxLag))) : autoLag;

  let longRunVar = gamma0;
  for (let lag = 1; lag <= L; lag++) {
    let g = 0;
    for (let t = lag; t < n; t++) g += centered[t] * centered[t - lag];
    g /= n;
    const weight = 1 - lag / (L + 1);
    longRunVar += 2 * weight * g;
  }
  // Small-sample DOF correction n / (n - 1), floored at small positive multiple of gamma0 if numerical underflow
  const adjustedLrv = Math.max(gamma0 * 1e-6, longRunVar) * (n / (n - 1));
  const hacSe = Math.sqrt(Math.max(0, adjustedLrv / n));

  const naiveTStat = naiveSe > 1e-12 ? mean / naiveSe : 0;
  const hacTStat = hacSe > 1e-12 ? mean / hacSe : 0;
  const naivePValueOneSided = naiveSe > 1e-12 ? Math.max(0, Math.min(1, 1 - standardNormalCdf(naiveTStat))) : 1;
  const hacPValueOneSided = hacSe > 1e-12 ? Math.max(0, Math.min(1, 1 - standardNormalCdf(hacTStat))) : 1;

  return {
    n,
    mean,
    naiveSe,
    hacSe,
    hacLags: L,
    lag1Autocorr: Number(lag1Autocorr.toFixed(4)),
    naiveTStat: Number(naiveTStat.toFixed(4)),
    hacTStat: Number(hacTStat.toFixed(4)),
    naivePValueOneSided: Number(naivePValueOneSided.toFixed(4)),
    hacPValueOneSided: Number(hacPValueOneSided.toFixed(4)),
  };
}

/** Deterministic Mulberry32 PRNG (ensures 100% bit-exact reproducibility across replays). */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export interface BlockBootstrapResult {
  iterations: number;
  blockLength: number;
  seed: number;
  pValueOneSided: number;
  sharpeCi95: [number, number];
  meanBpsCi95: [number, number];
}

/**
 * Deterministic Politis-Romano Stationary Block Bootstrap for autocorrelated & fat-tailed return series.
 * Under H0 (zero mean return), resamples centered returns with geometrically distributed block lengths
 * (mean block length = blockLength) to compute a one-sided p-value, and resamples raw returns for 95% Sharpe & mean CI.
 */
export function computeStationaryBlockBootstrap(
  returns: number[],
  barsPerYear: number,
  seed = 20261216,
  iterations = 400,
): BlockBootstrapResult {
  const clean = returns.filter(r => Number.isFinite(r));
  const n = clean.length;
  const blockLength = Math.max(2, Math.min(24, Math.round(Math.pow(Math.max(4, n), 1 / 3))));

  if (n < 10) {
    return {
      iterations: 0,
      blockLength,
      seed,
      pValueOneSided: 1,
      sharpeCi95: [0, 0],
      meanBpsCi95: [0, 0],
    };
  }

  const obsMean = clean.reduce((s, r) => s + r, 0) / n;
  const obsVar = clean.reduce((s, r) => s + (r - obsMean) ** 2, 0) / (n - 1);
  if (obsVar <= 1e-20) {
    return {
      iterations,
      blockLength,
      seed,
      pValueOneSided: 1,
      sharpeCi95: [0, 0],
      meanBpsCi95: [Number((obsMean * 10_000).toFixed(2)), Number((obsMean * 10_000).toFixed(2))],
    };
  }

  const centered = clean.map(r => r - obsMean);
  const pRestart = 1 / blockLength;
  const rng = mulberry32(seed);
  const sqrtBpy = Math.sqrt(Math.max(1, barsPerYear));

  let exceedNullCount = 0;
  const bootSharpes: number[] = [];
  const bootMeansBps: number[] = [];

  for (let iter = 0; iter < iterations; iter++) {
    let idx = Math.floor(rng() * n);
    let sumRaw = 0;
    let sumRawSq = 0;
    let sumNull = 0;

    for (let t = 0; t < n; t++) {
      if (t > 0) {
        if (rng() < pRestart) {
          idx = Math.floor(rng() * n);
        } else {
          idx = (idx + 1) % n;
        }
      }
      const rRaw = clean[idx];
      const rNull = centered[idx];
      sumRaw += rRaw;
      sumRawSq += rRaw * rRaw;
      sumNull += rNull;
    }

    const meanNull = sumNull / n;
    if (meanNull >= obsMean) exceedNullCount++;

    const meanRaw = sumRaw / n;
    const varRaw = Math.max(0, (sumRawSq - n * meanRaw * meanRaw) / (n - 1));
    const sdRaw = Math.sqrt(varRaw);
    const sh = sdRaw > 1e-12 ? (meanRaw / sdRaw) * sqrtBpy : 0;
    bootSharpes.push(sh);
    bootMeansBps.push(meanRaw * 10_000);
  }

  bootSharpes.sort((a, b) => a - b);
  bootMeansBps.sort((a, b) => a - b);
  const loIdx = Math.max(0, Math.floor(iterations * 0.025));
  const hiIdx = Math.min(iterations - 1, Math.floor(iterations * 0.975));
  // Continuity-adjusted p-value: (count + 1) / (B + 1)
  const pValueOneSided = obsMean <= 0 ? 1 : (exceedNullCount + 1) / (iterations + 1);

  return {
    iterations,
    blockLength,
    seed,
    pValueOneSided: Number(Math.max(0, Math.min(1, pValueOneSided)).toFixed(4)),
    sharpeCi95: [Number(bootSharpes[loIdx].toFixed(2)), Number(bootSharpes[hiIdx].toFixed(2))],
    meanBpsCi95: [Number(bootMeansBps[loIdx].toFixed(2)), Number(bootMeansBps[hiIdx].toFixed(2))],
  };
}

export interface DeflatedSharpeResult {
  effectiveTrialsCount: number;
  observedPerBarSharpe: number;
  expectedMaxNullSharpeAnnualized: number;
  skewness: number;
  excessKurtosis: number;
  dsrProbability: number;
}

/**
 * Bailey & López de Prado (2014) Deflated Sharpe Ratio (DSR):
 * Adjusts observed Sharpe ratio for non-normality (skewness & excess kurtosis),
 * sample length T, and multiple testing across N >= 1 effective trials.
 */
export function computeDeflatedSharpeRatio(
  returns: number[],
  barsPerYear: number,
  effectiveTrialsRaw = 1,
): DeflatedSharpeResult {
  const clean = returns.filter(r => Number.isFinite(r));
  const n = clean.length;
  const trials = Math.max(1, Math.round(effectiveTrialsRaw));
  if (n < 5) {
    return {
      effectiveTrialsCount: trials,
      observedPerBarSharpe: 0,
      expectedMaxNullSharpeAnnualized: 0,
      skewness: 0,
      excessKurtosis: 0,
      dsrProbability: 0,
    };
  }

  const mean = clean.reduce((s, r) => s + r, 0) / n;
  let m2 = 0;
  let m3 = 0;
  let m4 = 0;
  for (const r of clean) {
    const d = r - mean;
    const d2 = d * d;
    m2 += d2;
    m3 += d2 * d;
    m4 += d2 * d2;
  }
  const variance = m2 / (n - 1);
  const sd = Math.sqrt(Math.max(0, variance));
  if (sd <= 1e-12) {
    return {
      effectiveTrialsCount: trials,
      observedPerBarSharpe: 0,
      expectedMaxNullSharpeAnnualized: 0,
      skewness: 0,
      excessKurtosis: 0,
      dsrProbability: 0,
    };
  }

  const srBar = mean / sd; // non-annualized per-bar Sharpe
  const sigmaPop = Math.sqrt(m2 / n);
  const skewness = sigmaPop > 1e-12 ? (m3 / n) / Math.pow(sigmaPop, 3) : 0;
  const kurtosis = sigmaPop > 1e-12 ? (m4 / n) / Math.pow(sigmaPop, 4) : 3;
  const excessKurtosis = kurtosis - 3;

  // Expected maximum per-bar Sharpe under H0 across N independent trials (Euler-Mascheroni approximation)
  const EULER_GAMMA = 0.5772156649015329;
  let srStarBar = 0;
  if (trials > 1) {
    const z1 = standardNormalInvCdf(1 - 1 / trials);
    const z2 = standardNormalInvCdf(1 - 1 / (trials * Math.E));
    // Variance of null Sharpe estimator across trials is approximately 1 / (n - 1)
    srStarBar = ((1 - EULER_GAMMA) * z1 + EULER_GAMMA * z2) / Math.sqrt(Math.max(1, n - 1));
  }

  // Standard error of Sharpe estimator under non-normality (Lo 2002 / Bailey & LdP 2014)
  const denomTerm = Math.max(1e-6, 1 - skewness * srBar + ((kurtosis - 1) / 4) * srBar * srBar);
  const zDsr = ((srBar - srStarBar) * Math.sqrt(n - 1)) / Math.sqrt(denomTerm);
  const dsrProbability = Math.max(0, Math.min(1, standardNormalCdf(zDsr)));

  return {
    effectiveTrialsCount: trials,
    observedPerBarSharpe: Number(srBar.toFixed(4)),
    expectedMaxNullSharpeAnnualized: Number((srStarBar * Math.sqrt(Math.max(1, barsPerYear))).toFixed(2)),
    skewness: Number(skewness.toFixed(3)),
    excessKurtosis: Number(excessKurtosis.toFixed(3)),
    dsrProbability: Number(dsrProbability.toFixed(4)),
  };
}
