import {
  DEFAULT_UNIVERSE_SYMBOLS,
  fetchAllBinanceTickers,
  fetchBinanceKlines,
  sanitizeSymbol,
  VALID_INTERVALS,
  type RawBinanceKline,
} from './binanceMarketData';
import { barsPerYearForInterval } from './researchContracts';
import { telemetryBus } from './telemetry';

export type NetworkObservationMode = 'correlation' | 'covariance' | 'clustering' | 'cointegration' | 'stat_arb' | 'lead_lag';
export type CorrelationMethod = 'pearson' | 'spearman';
export type NodeSizeMetric = 'volume24h' | 'volatility' | 'absReturn' | 'centrality';
export type NetworkRegimeKind = 'LOW_CORR' | 'NORMAL' | 'HIGH_CORR' | 'RISK_RESONANCE';

export type CointegrationState =
  | 'INSUFFICIENT_SAMPLE'
  | 'DEGENERATE_SERIES'
  | 'STATIONARY_INPUTS'
  | 'NOT_COINTEGRATED'
  | 'CANDIDATE_UNCORRECTED'
  | 'SIGNIFICANT_FDR';

export type HalfLifeStatus =
  | 'VALID_MEAN_REVERTING'
  | 'UNAVAILABLE_NON_MEAN_REVERTING'
  | 'UNAVAILABLE_INSUFFICIENT_SAMPLE'
  | 'UNAVAILABLE_OUT_OF_RANGE';

export interface AssetNetworkNode {
  id: string;
  label: string;
  lastPrice: number;
  periodReturn: number;
  change24hPct: number;
  annualizedVolatility: number;
  volume24hUsdt: number;
  fundingRate8h: number | null;
  clusterId: number;
  avgCorrelation: number;
  /** Unsigned eigenvector centrality on |rho| adjacency matrix (0 when disconnected). */
  centrality: number;
  degree: number;
  /** Deterministic MDS layout anchor in [-1, 1] derived directly from correlation distance. */
  anchorX: number;
  anchorY: number;
  regime: 'up' | 'down' | 'flat';
}

export interface AssetNetworkEdge {
  id: string;
  source: string;
  target: string;
  correlation: number;
  spearmanCorrelation: number;
  /** Recent half-window corr minus prior half-window corr (re-ranked independently for Spearman). */
  corrShift: number;
  corrBreakZStat: number | null;
  correlationBreakdown: boolean;
  /** Annualized pairwise covariance of contiguous log-returns. */
  covariance: number;
  distance: number;
  sameCluster: boolean;
  /** Descriptive lag-1 cross-correlation difference: corr(source_{t-1}, target_t) - corr(target_{t-1}, source_t). */
  leadLagDiff: number;
  leadLagZStat: number | null;
  leaderSymbol: string | null;
  /** Engle-Granger 2-step cointegration metrics computed over aligned log-prices (strictly gated). */
  hedgeRatio: number | null;
  adfTStat: number | null;
  adfTStatReverse: number | null;
  adfCritical5: number | null;
  adfCritical10: number | null;
  adfSelectedLag: number;
  adfApproxPValue: number | null;
  fdrAdjustedQValue: number | null;
  directionConsistent: boolean;
  cointegrationState: CointegrationState;
  cointegrated: boolean;
  halfLifeBars: number | null;
  halfLifeStatus: HalfLifeStatus;
  spreadZScore: number | null;
  statArbScore: number;
}

export interface AssetClusterSummary {
  clusterId: number;
  members: string[];
  meanIntraCorr: number;
  avgReturn: number;
  totalVolumeUsdt: number;
}

export interface AssetNetworkSnapshot {
  ts: number;
  status: 'LIVE' | 'STALE' | 'UNAVAILABLE';
  method: CorrelationMethod;
  interval: string;
  windowBars: number;
  alignedBars: number;
  skippedGapReturns: number;
  firstBarTime: number | null;
  lastBarTime: number | null;
  symbols: string[];
  nodes: AssetNetworkNode[];
  edges: AssetNetworkEdge[];
  clusters: AssetClusterSummary[];
  marketAvgCorr: number;
  networkRegime: NetworkRegimeKind;
  breakdownCount: number;
  cointegratedCount: number;
  fdrSignificantCount: number;
  topHubSymbol: string | null;
  statisticalCaveat: string;
  statArbCandidates: Array<{
    pair: string;
    source: string;
    target: string;
    hedgeRatio: number;
    adfTStat: number;
    adfCritical5: number | null;
    fdrAdjustedQValue: number | null;
    cointegrationState: CointegrationState;
    halfLifeBars: number | null;
    halfLifeStatus: HalfLifeStatus;
    spreadZScore: number;
    correlation: number;
    corrShift: number;
    /** Statistical deviation tag ONLY — strictly NOT a trading signal or execution recommendation. */
    signal: 'SPREAD_BELOW_MEAN' | 'SPREAD_ABOVE_MEAN' | 'WITHIN_BAND';
  }>;
  history: Array<{
    ts: number;
    marketAvgCorr: number;
    cointegratedCount: number;
    topPair: string | null;
  }>;
}

export interface PairDetailResponse {
  ts: number;
  status: 'LIVE' | 'UNAVAILABLE';
  source: string;
  target: string;
  interval: string;
  windowBars: number;
  alignedBars: number;
  skippedGapReturns: number;
  returnBasis: 'CONTIGUOUS_LOG_RETURNS';
  firstBarTime: number | null;
  lastBarTime: number | null;
  pearsonCorr: number | null;
  spearmanCorr: number | null;
  corrShift: number | null;
  corrBreakZStat: number | null;
  leadLagDiff: number | null;
  leadLagZStat: number | null;
  leaderSymbol: string | null;
  hedgeRatio: number | null;
  adfTStat: number | null;
  adfTStatReverse: number | null;
  adfCritical5: number | null;
  adfCritical10: number | null;
  adfSelectedLag: number;
  adfApproxPValue: number | null;
  directionConsistent: boolean;
  inputsI1Confirmed: boolean;
  cointegrationState: CointegrationState;
  cointegrated: boolean;
  halfLifeBars: number | null;
  halfLifeStatus: HalfLifeStatus;
  spreadZScore: number | null;
  scatter: Array<{ ts: number; x: number; y: number }>;
  spreadSeries: Array<{ ts: number; spread: number; zScore: number }>;
  rollingCorr: Array<{ ts: number; corr: number }>;
  sourceHistogram: { bins: number[]; extent: number; count: number };
  targetHistogram: { bins: number[]; extent: number; count: number };
  caveat: string;
}

export const MIN_COINTEGRATION_BARS = 40;
export const MIN_CORRELATION_BARS = 10;

export function intervalToMs(interval: string): number {
  switch (interval) {
    case '1m': return 60_000;
    case '3m': return 3 * 60_000;
    case '5m': return 5 * 60_000;
    case '15m': return 15 * 60_000;
    case '30m': return 30 * 60_000;
    case '1h': return 60 * 60_000;
    case '2h': return 2 * 60 * 60_000;
    case '4h': return 4 * 60 * 60_000;
    case '6h': return 6 * 60 * 60_000;
    case '8h': return 8 * 60 * 60_000;
    case '12h': return 12 * 60 * 60_000;
    case '1d': return 24 * 60 * 60_000;
    case '3d': return 3 * 24 * 60 * 60_000;
    case '1w': return 7 * 24 * 60 * 60_000;
    default: return 60 * 60_000;
  }
}

export function barsPerYear(interval: string): number {
  return barsPerYearForInterval(interval);
}

export function mean(xs: number[]): number {
  if (xs.length === 0) return 0;
  let s = 0;
  for (let i = 0; i < xs.length; i++) s += xs[i];
  return s / xs.length;
}

export function sampleVariance(xs: number[], mu: number): number {
  if (xs.length < 2) return 0;
  let s = 0;
  for (let i = 0; i < xs.length; i++) {
    const d = xs[i] - mu;
    s += d * d;
  }
  return s / (xs.length - 1);
}

export function sampleCovariance(xs: number[], muX: number, ys: number[], muY: number): number {
  const n = Math.min(xs.length, ys.length);
  if (n < 2) return 0;
  let s = 0;
  for (let i = 0; i < n; i++) {
    s += (xs[i] - muX) * (ys[i] - muY);
  }
  return s / (n - 1);
}

/**
 * Exact Pearson correlation with strict null semantics on insufficient samples, non-finite inputs, or zero variance.
 */
export function computePearson(xs: number[], ys: number[]): number | null {
  const n = Math.min(xs.length, ys.length);
  if (n < 4) return null;
  let sx = 0;
  let sy = 0;
  let validCount = 0;
  const cx: number[] = [];
  const cy: number[] = [];
  for (let i = 0; i < n; i++) {
    if (Number.isFinite(xs[i]) && Number.isFinite(ys[i])) {
      cx.push(xs[i]);
      cy.push(ys[i]);
      sx += xs[i];
      sy += ys[i];
      validCount++;
    }
  }
  if (validCount < 4) return null;
  const muX = sx / validCount;
  const muY = sy / validCount;
  let vx = 0;
  let vy = 0;
  let cov = 0;
  for (let i = 0; i < validCount; i++) {
    const dx = cx[i] - muX;
    const dy = cy[i] - muY;
    vx += dx * dx;
    vy += dy * dy;
    cov += dx * dy;
  }
  if (vx <= 1e-18 || vy <= 1e-18) return null;
  const denom = Math.sqrt(vx * vy);
  if (!Number.isFinite(denom) || denom <= 1e-18) return null;
  return Math.max(-1, Math.min(1, cov / denom));
}

/** Compute average ranks (handles ties accurately) for Spearman rank correlation. */
export function rankTransform(xs: number[]): number[] {
  const n = xs.length;
  const indexed = xs.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const ranks = new Array<number>(n);
  let i = 0;
  while (i < n) {
    let j = i;
    while (j + 1 < n && indexed[j + 1].v === indexed[i].v) j++;
    const avgRank = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) ranks[indexed[k].i] = avgRank;
    i = j + 1;
  }
  return ranks;
}

export function computeSpearman(xs: number[], ys: number[]): number | null {
  const n = Math.min(xs.length, ys.length);
  if (n < 4) return null;
  const cx: number[] = [];
  const cy: number[] = [];
  for (let i = 0; i < n; i++) {
    if (Number.isFinite(xs[i]) && Number.isFinite(ys[i])) {
      cx.push(xs[i]);
      cy.push(ys[i]);
    }
  }
  if (cx.length < 4) return null;
  return computePearson(rankTransform(cx), rankTransform(cy));
}

/**
 * Fisher-z significance test for structural correlation shift between two independent sub-windows.
 */
export function computeFisherZBreak(
  rPrior: number | null,
  nPrior: number,
  rRecent: number | null,
  nRecent: number,
): { deltaCorr: number; zStat: number; significant: boolean } | null {
  if (rPrior === null || rRecent === null || nPrior < 8 || nRecent < 8) return null;
  const clamp = (r: number) => Math.max(-0.9995, Math.min(0.9995, r));
  const z1 = Math.atanh(clamp(rPrior));
  const z2 = Math.atanh(clamp(rRecent));
  const se = Math.sqrt(1 / (nPrior - 3) + 1 / (nRecent - 3));
  const zStat = se > 1e-12 ? (z2 - z1) / se : 0;
  const deltaCorr = rRecent - rPrior;
  return {
    deltaCorr: Number(deltaCorr.toFixed(4)),
    zStat: Number(zStat.toFixed(3)),
    significant: Math.abs(deltaCorr) >= 0.35 && Math.abs(zStat) >= 1.96,
  };
}

/**
 * Descriptive lag-1 cross-correlation asymmetry test with Bartlett standard error.
 * Strictly descriptive: never implies causality or tradable predictive alpha.
 */
export function computeLeadLag(
  xs: number[],
  ys: number[],
): {
  lag1XY: number | null;
  lag1YX: number | null;
  diff: number | null;
  se: number | null;
  zStat: number | null;
  significant: boolean;
  direction: 'X_LEADS_Y' | 'Y_LEADS_X' | 'NONE';
} {
  const n = Math.min(xs.length, ys.length);
  if (n < 16) {
    return { lag1XY: null, lag1YX: null, diff: null, se: null, zStat: null, significant: false, direction: 'NONE' };
  }
  const lag1XY = computePearson(xs.slice(0, n - 1), ys.slice(1, n));
  const lag1YX = computePearson(ys.slice(0, n - 1), xs.slice(1, n));
  if (lag1XY === null || lag1YX === null) {
    return { lag1XY, lag1YX, diff: null, se: null, zStat: null, significant: false, direction: 'NONE' };
  }
  const diff = lag1XY - lag1YX;
  // Large-sample Bartlett SE for difference of two lag-1 cross-correlations under white-noise null
  const se = Math.sqrt(2 / Math.max(1, n - 1));
  const zStat = se > 1e-12 ? diff / se : 0;
  const significant = n >= 20 && Math.abs(diff) >= 0.15 && Math.abs(zStat) >= 1.96;
  const direction: 'X_LEADS_Y' | 'Y_LEADS_X' | 'NONE' = !significant
    ? 'NONE'
    : diff > 0
      ? 'X_LEADS_Y'
      : 'Y_LEADS_X';
  return {
    lag1XY: Number(lag1XY.toFixed(4)),
    lag1YX: Number(lag1YX.toFixed(4)),
    diff: Number(diff.toFixed(4)),
    se: Number(se.toFixed(4)),
    zStat: Number(zStat.toFixed(3)),
    significant,
    direction,
  };
}

function solveLinearSystem(A: number[][], b: number[]): number[] | null {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    if (Math.abs(M[pivot][col]) < 1e-12) return null;
    if (pivot !== col) [M[col], M[pivot]] = [M[pivot], M[col]];
    const div = M[col][col];
    for (let c = col; c <= n; c++) M[col][c] /= div;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const factor = M[r][col];
      for (let c = col; c <= n; c++) M[r][c] -= factor * M[col][c];
    }
  }
  return M.map(row => row[n]);
}

function invertMatrix(A: number[][]): number[][] | null {
  const n = A.length;
  const M = A.map((row, i) => [
    ...row,
    ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)),
  ]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    if (Math.abs(M[pivot][col]) < 1e-12) return null;
    if (pivot !== col) [M[col], M[pivot]] = [M[pivot], M[col]];
    const div = M[col][col];
    for (let c = col; c < 2 * n; c++) M[col][c] /= div;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const factor = M[r][col];
      for (let c = col; c < 2 * n; c++) M[r][c] -= factor * M[col][c];
    }
  }
  return M.map(row => row.slice(n));
}

/**
 * MacKinnon (1991 / 2010) finite-sample response-surface critical values:
 * - kind === 'single_const': standard ADF with intercept (1 variable, no trend)
 * - kind === 'eg2_const': Engle-Granger 2-variable residual ADF (constant in Step-1 OLS)
 */
export function macKinnonCriticalValues(
  n: number,
  kind: 'single_const' | 'eg2_const',
): { cv1: number; cv5: number; cv10: number } {
  const T = Math.max(20, n);
  const invT = 1 / T;
  const invT2 = invT * invT;
  if (kind === 'single_const') {
    return {
      cv1: Number((-3.43035 - 6.5393 * invT - 16.786 * invT2).toFixed(3)),
      cv5: Number((-2.86154 - 2.8903 * invT - 4.234 * invT2).toFixed(3)),
      cv10: Number((-2.56677 - 1.5384 * invT - 2.809 * invT2).toFixed(3)),
    };
  }
  return {
    cv1: Number((-3.9001 - 10.534 * invT - 30.03 * invT2).toFixed(3)),
    cv5: Number((-3.3377 - 5.967 * invT - 8.98 * invT2).toFixed(3)),
    cv10: Number((-3.0462 - 4.069 * invT - 5.73 * invT2).toFixed(3)),
  };
}

/** Monotonic response-surface approximation for one-sided Engle-Granger p-value (used for BH-FDR screening). */
export function approximateEg2PValue(tStat: number, n: number): number {
  const { cv1, cv5, cv10 } = macKinnonCriticalValues(n, 'eg2_const');
  // Reference quantiles for Engle-Granger 2-var residual t-distribution
  const cv25 = -2.42;
  const cv50 = -1.78;
  const cv90 = -0.65;
  if (tStat <= cv1) return 0.005;
  if (tStat <= cv5) return Number((0.01 + ((tStat - cv1) / (cv5 - cv1)) * 0.04).toFixed(4));
  if (tStat <= cv10) return Number((0.05 + ((tStat - cv5) / (cv10 - cv5)) * 0.05).toFixed(4));
  if (tStat <= cv25) return Number((0.10 + ((tStat - cv10) / (cv25 - cv10)) * 0.15).toFixed(4));
  if (tStat <= cv50) return Number((0.25 + ((tStat - cv25) / (cv50 - cv25)) * 0.25).toFixed(4));
  if (tStat <= cv90) return Number((0.50 + ((tStat - cv50) / (cv90 - cv50)) * 0.40).toFixed(4));
  return 0.95;
}

/**
 * Augmented Dickey-Fuller test with AIC automatic lag selection p in [0..maxLag].
 */
export function runAdfTest(
  series: number[],
  opts: { includeIntercept: boolean; maxLag?: number },
): {
  tStat: number;
  gamma: number;
  selectedLag: number;
  nObs: number;
} | null {
  const n = series.length;
  if (n < 16) return null;
  const mu = mean(series);
  if (sampleVariance(series, mu) <= 1e-18) return null;

  const diffs = new Array<number>(n - 1);
  for (let i = 1; i < n; i++) diffs[i - 1] = series[i] - series[i - 1];

  const maxLag = Math.min(opts.maxLag ?? Math.floor(Math.pow(n - 1, 1 / 3)), 4, Math.floor((n - 10) / 3));
  const safeMaxLag = Math.max(0, maxLag);
  // Common effective sample across candidate lags so AIC values are strictly comparable
  const startIdx = safeMaxLag + 1;
  const nObs = n - startIdx;
  if (nObs < 12) return null;

  let best: { aic: number; tStat: number; gamma: number; selectedLag: number; nObs: number } | null = null;

  for (let p = 0; p <= safeMaxLag; p++) {
    const k = (opts.includeIntercept ? 1 : 0) + 1 + p;
    const gammaCol = opts.includeIntercept ? 1 : 0;
    const XtX: number[][] = Array.from({ length: k }, () => new Array<number>(k).fill(0));
    const Xty = new Array<number>(k).fill(0);
    const rowsX: number[][] = [];
    const ys: number[] = [];

    for (let t = startIdx; t < n; t++) {
      const yVal = diffs[t - 1];
      const row: number[] = [];
      if (opts.includeIntercept) row.push(1);
      row.push(series[t - 1]);
      for (let lag = 1; lag <= p; lag++) {
        row.push(diffs[t - 1 - lag]);
      }
      rowsX.push(row);
      ys.push(yVal);
      for (let a = 0; a < k; a++) {
        Xty[a] += row[a] * yVal;
        for (let b = 0; b < k; b++) XtX[a][b] += row[a] * row[b];
      }
    }

    const beta = solveLinearSystem(XtX, Xty);
    if (!beta) continue;
    const inv = invertMatrix(XtX);
    if (!inv) continue;

    let sse = 0;
    for (let i = 0; i < nObs; i++) {
      let pred = 0;
      for (let a = 0; a < k; a++) pred += beta[a] * rowsX[i][a];
      const err = ys[i] - pred;
      sse += err * err;
    }
    const dof = Math.max(1, nObs - k);
    const sigma2 = sse / dof;
    const varGamma = sigma2 * inv[gammaCol][gammaCol];
    if (!Number.isFinite(varGamma) || varGamma <= 1e-20) continue;

    const gamma = beta[gammaCol];
    const tStat = gamma / Math.sqrt(varGamma);
    const aic = nObs * Math.log(Math.max(1e-24, sse / nObs)) + 2 * k;

    if (!best || aic < best.aic) {
      best = { aic, tStat, gamma, selectedLag: p, nObs };
    }
  }

  return best ? { tStat: best.tStat, gamma: best.gamma, selectedLag: best.selectedLag, nObs: best.nObs } : null;
}

export interface EngleGrangerResult {
  hedgeRatio: number | null;
  intercept: number | null;
  adfTStat: number | null;
  adfTStatReverse: number | null;
  adfCritical5: number | null;
  adfCritical10: number | null;
  adfSelectedLag: number;
  adfApproxPValue: number | null;
  inputsI1Confirmed: boolean;
  directionConsistent: boolean;
  cointegrationState: CointegrationState;
  cointegrated: boolean;
  halfLifeBars: number | null;
  halfLifeStatus: HalfLifeStatus;
  spreadZScore: number | null;
  residuals: number[];
  zSeries: number[];
}

/**
 * Full Engle-Granger 2-step cointegration analysis with:
 * 1. Minimum sample guard (N >= 40) & degenerate series check;
 * 2. Unit-root I(1) precondition check on both input log-price series;
 * 3. AIC-selected ADF residual test + MacKinnon finite-sample critical values;
 * 4. Regression direction symmetry check (Y ~ X vs X ~ Y);
 * 5. Strict half-life validity gate (never reports finite half-life on non-mean-reverting series).
 */
export function computeEngleGrangerCointegration(logY: number[], logX: number[]): EngleGrangerResult {
  const n = Math.min(logY.length, logX.length);
  if (n < MIN_COINTEGRATION_BARS) {
    return {
      hedgeRatio: null,
      intercept: null,
      adfTStat: null,
      adfTStatReverse: null,
      adfCritical5: null,
      adfCritical10: null,
      adfSelectedLag: 0,
      adfApproxPValue: null,
      inputsI1Confirmed: false,
      directionConsistent: false,
      cointegrationState: 'INSUFFICIENT_SAMPLE',
      cointegrated: false,
      halfLifeBars: null,
      halfLifeStatus: 'UNAVAILABLE_INSUFFICIENT_SAMPLE',
      spreadZScore: null,
      residuals: [],
      zSeries: [],
    };
  }

  const yArr = logY.slice(0, n);
  const xArr = logX.slice(0, n);
  if (yArr.some(v => !Number.isFinite(v)) || xArr.some(v => !Number.isFinite(v))) {
    return {
      hedgeRatio: null,
      intercept: null,
      adfTStat: null,
      adfTStatReverse: null,
      adfCritical5: null,
      adfCritical10: null,
      adfSelectedLag: 0,
      adfApproxPValue: null,
      inputsI1Confirmed: false,
      directionConsistent: false,
      cointegrationState: 'DEGENERATE_SERIES',
      cointegrated: false,
      halfLifeBars: null,
      halfLifeStatus: 'UNAVAILABLE_NON_MEAN_REVERTING',
      spreadZScore: null,
      residuals: [],
      zSeries: [],
    };
  }

  const muY = mean(yArr);
  const muX = mean(xArr);
  const varX = sampleVariance(xArr, muX);
  const varY = sampleVariance(yArr, muY);
  if (varX <= 1e-16 || varY <= 1e-16) {
    return {
      hedgeRatio: null,
      intercept: null,
      adfTStat: null,
      adfTStatReverse: null,
      adfCritical5: null,
      adfCritical10: null,
      adfSelectedLag: 0,
      adfApproxPValue: null,
      inputsI1Confirmed: false,
      directionConsistent: false,
      cointegrationState: 'DEGENERATE_SERIES',
      cointegrated: false,
      halfLifeBars: null,
      halfLifeStatus: 'UNAVAILABLE_NON_MEAN_REVERTING',
      spreadZScore: null,
      residuals: [],
      zSeries: [],
    };
  }

  // Step 0: Check I(1) non-stationarity of both input series
  const singleCv = macKinnonCriticalValues(n, 'single_const');
  const adfY = runAdfTest(yArr, { includeIntercept: true });
  const adfX = runAdfTest(xArr, { includeIntercept: true });
  const yStationary = adfY !== null && adfY.tStat <= singleCv.cv5;
  const xStationary = adfX !== null && adfX.tStat <= singleCv.cv5;
  const inputsI1Confirmed = !yStationary && !xStationary;

  // Step 1: Forward OLS Y_t = alpha + beta * X_t + e_t
  const covXY = sampleCovariance(xArr, muX, yArr, muY);
  const beta = covXY / varX;
  const alpha = muY - beta * muX;

  const residuals = new Array<number>(n);
  for (let i = 0; i < n; i++) {
    residuals[i] = yArr[i] - (alpha + beta * xArr[i]);
  }
  const muE = mean(residuals);
  const stdE = Math.sqrt(sampleVariance(residuals, muE));
  const zSeries = residuals.map(e => (stdE > 1e-12 ? Number(((e - muE) / stdE).toFixed(3)) : 0));
  const spreadZScore = stdE > 1e-12 ? zSeries[n - 1] : null;

  // Step 1b: Reverse OLS X_t = alpha' + beta' * Y_t + e'_t for direction sensitivity audit
  const betaRev = covXY / varY;
  const alphaRev = muX - betaRev * muY;
  const residualsRev = new Array<number>(n);
  for (let i = 0; i < n; i++) {
    residualsRev[i] = xArr[i] - (alphaRev + betaRev * yArr[i]);
  }

  // Step 2: Residual ADF tests (no intercept since OLS residuals are zero-mean)
  const adfRes = runAdfTest(residuals, { includeIntercept: false });
  const adfResRev = runAdfTest(residualsRev, { includeIntercept: false });
  const egCv = macKinnonCriticalValues(n, 'eg2_const');

  if (!adfRes) {
    return {
      hedgeRatio: Number(beta.toFixed(4)),
      intercept: Number(alpha.toFixed(5)),
      adfTStat: null,
      adfTStatReverse: null,
      adfCritical5: egCv.cv5,
      adfCritical10: egCv.cv10,
      adfSelectedLag: 0,
      adfApproxPValue: null,
      inputsI1Confirmed,
      directionConsistent: false,
      cointegrationState: 'DEGENERATE_SERIES',
      cointegrated: false,
      halfLifeBars: null,
      halfLifeStatus: 'UNAVAILABLE_NON_MEAN_REVERTING',
      spreadZScore,
      residuals,
      zSeries,
    };
  }

  const adfTStat = Number(adfRes.tStat.toFixed(3));
  const adfTStatReverse = adfResRev ? Number(adfResRev.tStat.toFixed(3)) : null;
  const adfApproxPValue = approximateEg2PValue(adfTStat, n);

  const passesEg10 = adfTStat <= egCv.cv10 && adfRes.gamma < 0;
  const passesEg5 = adfTStat <= egCv.cv5 && adfRes.gamma < 0;
  const directionConsistent =
    passesEg10 && adfTStatReverse !== null && adfTStatReverse <= egCv.cv10;
  const validBeta = Number.isFinite(beta) && beta > 0.1 && beta < 10;

  let cointegrationState: CointegrationState = 'NOT_COINTEGRATED';
  if (yStationary && xStationary) {
    cointegrationState = 'STATIONARY_INPUTS';
  } else if (passesEg5 && inputsI1Confirmed && validBeta && directionConsistent) {
    // Promoted to SIGNIFICANT_FDR only after multi-pair BH-FDR check in computeAssetNetwork
    cointegrationState = 'CANDIDATE_UNCORRECTED';
  } else if (passesEg10 && inputsI1Confirmed && validBeta) {
    cointegrationState = 'CANDIDATE_UNCORRECTED';
  }

  // Strict Half-Life gate: only estimate OU half-life when residual ADF rejects unit root at <=10%
  // AND first-order AR(1) gamma < 0 with 0 < 1 + gamma < 1.
  let halfLifeBars: number | null = null;
  let halfLifeStatus: HalfLifeStatus = 'UNAVAILABLE_NON_MEAN_REVERTING';

  if (passesEg10 && (inputsI1Confirmed || !(yStationary && xStationary))) {
    let num = 0;
    let den = 0;
    for (let i = 1; i < n; i++) {
      const prev = residuals[i - 1];
      const diff = residuals[i] - prev;
      num += prev * diff;
      den += prev * prev;
    }
    const ar1Gamma = den > 1e-18 ? num / den : 0;
    if (ar1Gamma < -1e-4 && 1 + ar1Gamma > 0) {
      const hl = -Math.log(2) / Math.log(1 + ar1Gamma);
      if (Number.isFinite(hl) && hl >= 0.5 && hl <= 200) {
        halfLifeBars = Number(hl.toFixed(1));
        halfLifeStatus = 'VALID_MEAN_REVERTING';
      } else {
        halfLifeStatus = 'UNAVAILABLE_OUT_OF_RANGE';
      }
    }
  }

  return {
    hedgeRatio: Number(beta.toFixed(4)),
    intercept: Number(alpha.toFixed(5)),
    adfTStat,
    adfTStatReverse,
    adfCritical5: egCv.cv5,
    adfCritical10: egCv.cv10,
    adfSelectedLag: adfRes.selectedLag,
    adfApproxPValue,
    inputsI1Confirmed,
    directionConsistent,
    cointegrationState,
    cointegrated: cointegrationState === 'CANDIDATE_UNCORRECTED' && passesEg5 && directionConsistent,
    halfLifeBars,
    halfLifeStatus,
    spreadZScore,
    residuals,
    zSeries,
  };
}

/** Benjamini-Hochberg FDR q-values for multiple hypothesis testing across M asset pairs. */
export function benjaminiHochbergQValues(pValues: Array<number | null>): Array<number | null> {
  const valid = pValues
    .map((p, idx) => ({ p, idx }))
    .filter((x): x is { p: number; idx: number } => x.p !== null && Number.isFinite(x.p));
  const out = new Array<number | null>(pValues.length).fill(null);
  const m = valid.length;
  if (m === 0) return out;
  valid.sort((a, b) => a.p - b.p);
  const q = new Array<number>(m);
  let runningMin = 1;
  for (let i = m - 1; i >= 0; i--) {
    const rank = i + 1;
    const rawQ = (valid[i].p * m) / rank;
    runningMin = Math.min(runningMin, rawQ);
    q[i] = Number(Math.min(1, runningMin).toFixed(4));
  }
  for (let i = 0; i < m; i++) {
    out[valid[i].idx] = q[i];
  }
  return out;
}

export function computeHistogram13(samples: number[]): { bins: number[]; extent: number; count: number } {
  if (samples.length < 4) return { bins: [], extent: 0, count: samples.length };
  const extent = Math.max(...samples.map(Math.abs), 1e-6);
  const k = 13;
  const bins = new Array<number>(k).fill(0);
  const half = extent * 1.0001;
  for (const s of samples) {
    const norm = (s + half) / (2 * half);
    const idx = Math.max(0, Math.min(k - 1, Math.floor(norm * k)));
    bins[idx]++;
  }
  return { bins, extent: Number(extent.toFixed(5)), count: samples.length };
}

function computeClusters(n: number, dist: number[][], targetK: number): number[] {
  const k = Math.max(1, Math.min(n, targetK));
  const groups: number[][] = Array.from({ length: n }, (_, i) => [i]);

  while (groups.length > k) {
    let bestA = 0;
    let bestB = 1;
    let bestD = Infinity;

    for (let a = 0; a < groups.length; a++) {
      for (let b = a + 1; b < groups.length; b++) {
        let maxPairDist = 0;
        for (const i of groups[a]) {
          for (const j of groups[b]) {
            if (dist[i][j] > maxPairDist) maxPairDist = dist[i][j];
          }
        }
        if (maxPairDist < bestD) {
          bestD = maxPairDist;
          bestA = a;
          bestB = b;
        }
      }
    }

    groups[bestA] = [...groups[bestA], ...groups[bestB]];
    groups.splice(bestB, 1);
  }

  groups.sort((a, b) => b.length - a.length || a[0] - b[0]);
  const assignment = new Array<number>(n).fill(0);
  groups.forEach((members, cid) => {
    for (const idx of members) assignment[idx] = cid;
  });
  return assignment;
}

function computeMdsAnchors(n: number, dist: number[][]): Array<{ x: number; y: number }> {
  if (n === 0) return [];
  if (n === 1) return [{ x: 0, y: 0 }];
  if (n === 2) return [{ x: -0.6, y: 0 }, { x: 0.6, y: 0 }];

  const d2: number[][] = Array.from({ length: n }, (_, i) =>
    Array.from({ length: n }, (_, j) => dist[i][j] * dist[i][j]),
  );
  const rowMean = d2.map(r => mean(r));
  const totalMean = mean(rowMean);
  const B: number[][] = Array.from({ length: n }, (_, i) =>
    Array.from({ length: n }, (_, j) => -0.5 * (d2[i][j] - rowMean[i] - rowMean[j] + totalMean)),
  );

  const powerIter = (mat: number[][], seedShift: number): { val: number; vec: number[] } => {
    let v = Array.from({ length: n }, (_, i) => Math.cos((i + 1) * 1.618 + seedShift));
    let norm = Math.hypot(...v) || 1;
    v = v.map(x => x / norm);

    for (let iter = 0; iter < 60; iter++) {
      const next = new Array<number>(n).fill(0);
      for (let i = 0; i < n; i++) {
        let s = 0;
        for (let j = 0; j < n; j++) s += mat[i][j] * v[j];
        next[i] = s;
      }
      norm = Math.hypot(...next);
      if (norm < 1e-10) break;
      v = next.map(x => x / norm);
    }
    let rayleigh = 0;
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < n; j++) s += mat[i][j] * v[j];
      rayleigh += v[i] * s;
    }
    if (v[0] < 0) v = v.map(x => -x);
    return { val: Math.max(0, rayleigh), vec: v };
  };

  const e1 = powerIter(B, 0.3);
  const B2 = B.map((row, i) => row.map((val, j) => val - e1.val * e1.vec[i] * e1.vec[j]));
  const e2 = powerIter(B2, 1.9);

  const s1 = Math.sqrt(e1.val);
  const s2 = Math.sqrt(e2.val);
  const raw = Array.from({ length: n }, (_, i) => ({
    x: e1.vec[i] * s1,
    y: e2.vec[i] * s2,
  }));

  const maxAbs = Math.max(1e-6, ...raw.map(p => Math.max(Math.abs(p.x), Math.abs(p.y))));
  return raw.map(p => ({
    x: Number((p.x / maxAbs).toFixed(4)),
    y: Number((p.y / maxAbs).toFixed(4)),
  }));
}

/**
 * Eigenvector centrality via power iteration on non-negative |corr| adjacency matrix.
 * Returns all zeros when the graph has no non-trivial off-diagonal coupling.
 */
export function computeEigenvectorCentrality(n: number, absCorr: number[][]): number[] {
  if (n === 0) return [];
  let maxWeight = 0;
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      if (i !== j && absCorr[i][j] > maxWeight) maxWeight = absCorr[i][j];
    }
  }
  if (maxWeight <= 1e-9) return new Array<number>(n).fill(0);

  let v = new Array<number>(n).fill(1 / Math.sqrt(n));
  for (let iter = 0; iter < 40; iter++) {
    const next = new Array<number>(n).fill(0);
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < n; j++) {
        if (i !== j) s += absCorr[i][j] * v[j];
      }
      next[i] = s;
    }
    const norm = Math.hypot(...next);
    if (norm <= 1e-12) return new Array<number>(n).fill(0);
    v = next.map(x => x / norm);
  }
  const maxV = Math.max(...v, 1e-6);
  return v.map(x => Number((x / maxV).toFixed(3)));
}

interface EvolutionPoint {
  ts: number;
  marketAvgCorr: number;
  cointegratedCount: number;
  topPair: string | null;
}

const evolutionHistoryMap = new Map<string, EvolutionPoint[]>();
const snapshotCache = new Map<string, { ts: number; data: AssetNetworkSnapshot }>();

export async function computeAssetNetwork(params: {
  symbols?: string[];
  interval?: string;
  windowBars?: number;
  method?: CorrelationMethod;
}): Promise<AssetNetworkSnapshot> {
  const interval = VALID_INTERVALS.has(params.interval ?? '') ? (params.interval as string) : '1h';
  const windowBars = Math.min(240, Math.max(24, Math.round(params.windowBars ?? 72)));
  const method: CorrelationMethod = params.method === 'spearman' ? 'spearman' : 'pearson';

  const requested = (params.symbols && params.symbols.length >= 3 ? params.symbols : [...DEFAULT_UNIVERSE_SYMBOLS])
    .map(sanitizeSymbol)
    .filter((s): s is string => s !== null);
  const uniqueSymbols = Array.from(new Set(requested)).slice(0, 20);

  const cacheKey = `${uniqueSymbols.join(',')}|${interval}|${windowBars}|${method}`;
  const cached = snapshotCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 8000) {
    return cached.data;
  }

  const t0 = Date.now();
  const [tickers, klineResults] = await Promise.all([
    fetchAllBinanceTickers(),
    Promise.all(
      uniqueSymbols.map(async sym => {
        try {
          const bars = await fetchBinanceKlines(sym, interval, windowBars + 4);
          return { sym, bars };
        } catch {
          return { sym, bars: [] as RawBinanceKline[] };
        }
      }),
    ),
  ]);

  const now = Date.now();
  const stepMs = intervalToMs(interval);
  const closedBySym = new Map<string, Map<number, number>>();
  const activeSymbols: string[] = [];

  for (const { sym, bars } of klineResults) {
    const closed = bars.filter(b => b.closeTime <= now && Number.isFinite(b.close) && b.close > 0);
    if (closed.length < 20) continue;
    const m = new Map<number, number>();
    for (const b of closed) m.set(b.openTime, b.close);
    closedBySym.set(sym, m);
    activeSymbols.push(sym);
  }

  if (activeSymbols.length < 2) {
    telemetryBus.recordFlow({
      edgeId: 'e_quality_feature',
      kind: 'asset_network_error',
      latencyMs: Date.now() - t0,
      ok: false,
      detail: '可用已收盘资产序列不足，无法计算相关性网络',
    });
    return {
      ts: now,
      status: 'UNAVAILABLE',
      method,
      interval,
      windowBars,
      alignedBars: 0,
      skippedGapReturns: 0,
      firstBarTime: null,
      lastBarTime: null,
      symbols: activeSymbols,
      nodes: [],
      edges: [],
      clusters: [],
      marketAvgCorr: 0,
      networkRegime: 'NORMAL',
      breakdownCount: 0,
      cointegratedCount: 0,
      fdrSignificantCount: 0,
      topHubSymbol: null,
      statisticalCaveat: '可用对齐已收盘样本不足（< 20 根），暂无法计算统计关系。',
      statArbCandidates: [],
      history: evolutionHistoryMap.get(cacheKey) ?? [],
    };
  }

  let commonTimes = Array.from(closedBySym.get(activeSymbols[0])!.keys());
  for (let i = 1; i < activeSymbols.length; i++) {
    const set = closedBySym.get(activeSymbols[i])!;
    commonTimes = commonTimes.filter(ts => set.has(ts));
  }
  commonTimes.sort((a, b) => a - b);
  const alignedTimes = commonTimes.slice(-(windowBars + 1));

  // Strictly skip non-contiguous bar transitions when building return series
  const contiguousIndices: number[] = [];
  let skippedGapReturns = 0;
  for (let i = 1; i < alignedTimes.length; i++) {
    if (alignedTimes[i] - alignedTimes[i - 1] === stepMs) {
      contiguousIndices.push(i);
    } else {
      skippedGapReturns++;
    }
  }
  const alignedBars = contiguousIndices.length;

  const annFactor = barsPerYear(interval);
  const logPrices: number[][] = [];
  const logReturns: number[][] = [];
  const meanReturns: number[] = [];
  const stdReturns: number[] = [];

  for (const sym of activeSymbols) {
    const map = closedBySym.get(sym)!;
    const lp = alignedTimes.map(ts => Math.log(map.get(ts)!));
    const lr = contiguousIndices.map(i => lp[i] - lp[i - 1]);
    const mu = mean(lr);
    const sd = Math.sqrt(sampleVariance(lr, mu));
    logPrices.push(lp);
    logReturns.push(lr);
    meanReturns.push(mu);
    stdReturns.push(sd);
  }

  const n = activeSymbols.length;
  const corrMat: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(1));
  const spearmanMat: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(1));
  const absCorrMat: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const covMat: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const distMat: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(0));

  for (let i = 0; i < n; i++) {
    covMat[i][i] = stdReturns[i] * stdReturns[i] * annFactor;
    for (let j = i + 1; j < n; j++) {
      const cov = sampleCovariance(logReturns[i], meanReturns[i], logReturns[j], meanReturns[j]);
      const rhoPearson = computePearson(logReturns[i], logReturns[j]) ?? 0;
      const rhoSpearman = computeSpearman(logReturns[i], logReturns[j]) ?? 0;
      const activeRho = method === 'spearman' ? rhoSpearman : rhoPearson;
      const d = Math.sqrt(Math.max(0, 2 * (1 - activeRho)));
      corrMat[i][j] = corrMat[j][i] = activeRho;
      spearmanMat[i][j] = spearmanMat[j][i] = rhoSpearman;
      absCorrMat[i][j] = absCorrMat[j][i] = Math.abs(activeRho);
      covMat[i][j] = covMat[j][i] = cov * annFactor;
      distMat[i][j] = distMat[j][i] = d;
    }
  }

  const targetClusters = n >= 12 ? 4 : n >= 6 ? 3 : 2;
  const clusterIds = computeClusters(n, distMat, targetClusters);
  const anchors = computeMdsAnchors(n, distMat);
  const centralities = computeEigenvectorCentrality(n, absCorrMat);

  const half = Math.floor(alignedBars / 2);
  const edges: AssetNetworkEdge[] = [];
  let corrSum = 0;
  let corrCount = 0;
  let breakdownCount = 0;

  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const rho = corrMat[i][j];
      corrSum += rho;
      corrCount++;

      // Sub-window correlation shift (independently re-ranked for Spearman) + Fisher-z significance test
      let corrShift = 0;
      let corrBreakZStat: number | null = null;
      let correlationBreakdown = false;
      if (half >= 10) {
        const priorI = logReturns[i].slice(0, half);
        const priorJ = logReturns[j].slice(0, half);
        const recentI = logReturns[i].slice(half);
        const recentJ = logReturns[j].slice(half);
        const priorCorr = method === 'spearman' ? computeSpearman(priorI, priorJ) : computePearson(priorI, priorJ);
        const recentCorr = method === 'spearman' ? computeSpearman(recentI, recentJ) : computePearson(recentI, recentJ);
        const brk = computeFisherZBreak(priorCorr, priorI.length, recentCorr, recentI.length);
        if (brk) {
          corrShift = brk.deltaCorr;
          corrBreakZStat = brk.zStat;
          correlationBreakdown = brk.significant;
        }
      }
      if (correlationBreakdown) breakdownCount++;

      // Descriptive lag-1 lead-lag asymmetry with Bartlett z-test
      const ll = computeLeadLag(logReturns[i], logReturns[j]);
      const leadLagDiff = ll.diff ?? 0;
      const leaderSymbol =
        ll.direction === 'X_LEADS_Y'
          ? activeSymbols[i]
          : ll.direction === 'Y_LEADS_X'
            ? activeSymbols[j]
            : null;

      // Full Engle-Granger cointegration (strictly gated when N < 40 or non-I(1))
      const coint = computeEngleGrangerCointegration(logPrices[i], logPrices[j]);

      edges.push({
        id: `${activeSymbols[i]}__${activeSymbols[j]}`,
        source: activeSymbols[i],
        target: activeSymbols[j],
        correlation: Number(rho.toFixed(4)),
        spearmanCorrelation: Number(spearmanMat[i][j].toFixed(4)),
        corrShift,
        corrBreakZStat,
        correlationBreakdown,
        covariance: Number(covMat[i][j].toFixed(5)),
        distance: Number(distMat[i][j].toFixed(4)),
        sameCluster: clusterIds[i] === clusterIds[j],
        leadLagDiff,
        leadLagZStat: ll.zStat,
        leaderSymbol,
        hedgeRatio: coint.hedgeRatio,
        adfTStat: coint.adfTStat,
        adfTStatReverse: coint.adfTStatReverse,
        adfCritical5: coint.adfCritical5,
        adfCritical10: coint.adfCritical10,
        adfSelectedLag: coint.adfSelectedLag,
        adfApproxPValue: coint.adfApproxPValue,
        fdrAdjustedQValue: null,
        directionConsistent: coint.directionConsistent,
        cointegrationState: coint.cointegrationState,
        cointegrated: coint.cointegrated,
        halfLifeBars: coint.halfLifeBars,
        halfLifeStatus: coint.halfLifeStatus,
        spreadZScore: coint.spreadZScore,
        statArbScore: 0,
      });
    }
  }

  // Benjamini-Hochberg FDR multiple-testing correction across all M tested pairs
  const qValues = benjaminiHochbergQValues(edges.map(e => e.adfApproxPValue));
  let fdrSignificantCount = 0;
  for (let k = 0; k < edges.length; k++) {
    const e = edges[k];
    e.fdrAdjustedQValue = qValues[k];
    if (
      e.cointegrated &&
      e.directionConsistent &&
      e.fdrAdjustedQValue !== null &&
      e.fdrAdjustedQValue <= 0.10
    ) {
      e.cointegrationState = 'SIGNIFICANT_FDR';
      fdrSignificantCount++;
    }
    e.statArbScore =
      e.cointegrated && e.halfLifeBars !== null && e.adfTStat !== null && e.spreadZScore !== null
        ? Number((Math.min(5, Math.abs(e.adfTStat) - 3.0) * Math.min(3.5, Math.abs(e.spreadZScore))).toFixed(3))
        : 0;
  }

  const nodes: AssetNetworkNode[] = activeSymbols.map((sym, i) => {
    const tk = tickers[sym];
    const lp = logPrices[i];
    const periodReturn = lp.length >= 2 ? Math.exp(lp[lp.length - 1] - lp[0]) - 1 : 0;
    const annVol = stdReturns[i] * Math.sqrt(annFactor);
    let sumRho = 0;
    let strongDeg = 0;
    for (let j = 0; j < n; j++) {
      if (i === j) continue;
      sumRho += corrMat[i][j];
      if (Math.abs(corrMat[i][j]) >= 0.5) strongDeg++;
    }
    const avgCorrelation = n > 1 ? sumRho / (n - 1) : 0;

    return {
      id: sym,
      label: sym.replace(/USDT$/, ''),
      lastPrice: tk?.lastPrice ?? Math.exp(lp[lp.length - 1]),
      periodReturn: Number(periodReturn.toFixed(5)),
      change24hPct: tk ? Number((tk.change24hPct / 100).toFixed(5)) : Number(periodReturn.toFixed(5)),
      annualizedVolatility: Number(annVol.toFixed(4)),
      volume24hUsdt: tk?.volume24hUsdt ?? 0,
      fundingRate8h: tk?.fundingRate8h ?? null,
      clusterId: clusterIds[i],
      avgCorrelation: Number(avgCorrelation.toFixed(4)),
      centrality: centralities[i] ?? 0,
      degree: strongDeg,
      anchorX: anchors[i]?.x ?? 0,
      anchorY: anchors[i]?.y ?? 0,
      regime: periodReturn > 0.002 ? 'up' : periodReturn < -0.002 ? 'down' : 'flat',
    };
  });

  const topHub = [...nodes].sort((a, b) => b.centrality - a.centrality)[0]?.id ?? null;

  const clusterMap = new Map<number, number[]>();
  clusterIds.forEach((cid, i) => {
    const list = clusterMap.get(cid) ?? [];
    list.push(i);
    clusterMap.set(cid, list);
  });

  const clusters: AssetClusterSummary[] = Array.from(clusterMap.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([clusterId, idxs]) => {
      let intraSum = 0;
      let intraN = 0;
      for (let a = 0; a < idxs.length; a++) {
        for (let b = a + 1; b < idxs.length; b++) {
          intraSum += corrMat[idxs[a]][idxs[b]];
          intraN++;
        }
      }
      const avgReturn = mean(idxs.map(i => nodes[i].periodReturn));
      const totalVolumeUsdt = idxs.reduce((acc, i) => acc + nodes[i].volume24hUsdt, 0);
      return {
        clusterId,
        members: idxs.map(i => activeSymbols[i]),
        meanIntraCorr: intraN > 0 ? Number((intraSum / intraN).toFixed(4)) : 1,
        avgReturn: Number(avgReturn.toFixed(5)),
        totalVolumeUsdt: Number(totalVolumeUsdt.toFixed(0)),
      };
    });

  // Strictly only surface pairs that at least passed Engle-Granger 10% candidate threshold (never non-cointegrated pairs)
  const cointegratedEdges = edges.filter(e => e.cointegrated);
  const statArbCandidates = [...edges]
    .filter(e => e.cointegrationState === 'SIGNIFICANT_FDR' || e.cointegrationState === 'CANDIDATE_UNCORRECTED')
    .sort((a, b) => b.statArbScore - a.statArbScore || (a.adfTStat ?? 0) - (b.adfTStat ?? 0))
    .slice(0, 12)
    .map(e => ({
      pair: `${e.source.replace(/USDT$/, '')}/${e.target.replace(/USDT$/, '')}`,
      source: e.source,
      target: e.target,
      hedgeRatio: e.hedgeRatio ?? 1,
      adfTStat: e.adfTStat ?? 0,
      adfCritical5: e.adfCritical5,
      fdrAdjustedQValue: e.fdrAdjustedQValue,
      cointegrationState: e.cointegrationState,
      halfLifeBars: e.halfLifeBars,
      halfLifeStatus: e.halfLifeStatus,
      spreadZScore: e.spreadZScore ?? 0,
      correlation: e.correlation,
      corrShift: e.corrShift,
      signal:
        (e.spreadZScore ?? 0) <= -2.0
          ? ('SPREAD_BELOW_MEAN' as const)
          : (e.spreadZScore ?? 0) >= 2.0
            ? ('SPREAD_ABOVE_MEAN' as const)
            : ('WITHIN_BAND' as const),
    }));

  const marketAvgCorr = corrCount > 0 ? Number((corrSum / corrCount).toFixed(4)) : 0;
  const networkRegime: NetworkRegimeKind =
    marketAvgCorr >= 0.78
      ? 'RISK_RESONANCE'
      : marketAvgCorr >= 0.60
        ? 'HIGH_CORR'
        : marketAvgCorr <= 0.30
          ? 'LOW_CORR'
          : 'NORMAL';

  const hist = evolutionHistoryMap.get(cacheKey) ?? [];
  const lastHist = hist[hist.length - 1];
  if (!lastHist || now - lastHist.ts >= 15_000) {
    hist.push({
      ts: now,
      marketAvgCorr,
      cointegratedCount: cointegratedEdges.length,
      topPair: statArbCandidates[0]?.pair ?? null,
    });
    if (hist.length > 24) hist.splice(0, hist.length - 24);
    evolutionHistoryMap.set(cacheKey, hist);
  }

  const pairCount = (n * (n - 1)) / 2;
  const egCv = macKinnonCriticalValues(alignedTimes.length, 'eg2_const');
  const statisticalCaveat = `基于 ${alignedBars} 根连续对齐已收盘 ${interval} 对数收益（共 ${pairCount} 组配对，跳过缺口 ${skippedGapReturns}）。协整检验采用 I(1) 前检 + AIC 滞后选择 ADF + MacKinnon 有限样本临界值（5%=${egCv.cv5} / 10%=${egCv.cv10}）+ 正反向一致性 + BH-FDR 多重检验校正；非均值回归序列不输出半衰期；相关性、价差偏离与领先滞后均为样本内描述统计，不构成因果关系或交易信号。`;

  const snapshot: AssetNetworkSnapshot = {
    ts: now,
    status: alignedBars >= 20 ? 'LIVE' : 'STALE',
    method,
    interval,
    windowBars,
    alignedBars,
    skippedGapReturns,
    firstBarTime: alignedTimes[0] ?? null,
    lastBarTime: alignedTimes[alignedTimes.length - 1] ?? null,
    symbols: activeSymbols,
    nodes,
    edges,
    clusters,
    marketAvgCorr,
    networkRegime,
    breakdownCount,
    cointegratedCount: cointegratedEdges.length,
    fdrSignificantCount,
    topHubSymbol: topHub,
    statisticalCaveat,
    statArbCandidates,
    history: hist,
  };

  snapshotCache.set(cacheKey, { ts: now, data: snapshot });

  const latencyMs = Date.now() - t0;
  telemetryBus.recordFlow({
    edgeId: 'e_quality_feature',
    kind: 'asset_network_compute',
    count: activeSymbols.length,
    latencyMs,
    ok: true,
    detail: `多资产网络计算 (${activeSymbols.length} 标的, ${method}, ${alignedBars} bars, avgρ=${marketAvgCorr.toFixed(2)}, FDR=${fdrSignificantCount})`,
  });
  telemetryBus.recordFlow({
    edgeId: 'e_feature_push',
    kind: 'asset_network_response',
    count: 1,
    latencyMs: 1.5,
    ok: true,
    detail: `输出相关性/协整/领先滞后矩阵 (${edges.length} 边, ${cointegratedEdges.length} 候选, ${fdrSignificantCount} FDR显著)`,
  });

  return snapshot;
}

/**
 * Detailed pairwise statistical drilldown using the exact same contiguous log-return basis and Engle-Granger rules as computeAssetNetwork.
 */
export async function computePairDetail(params: {
  source: string;
  target: string;
  interval?: string;
  windowBars?: number;
}): Promise<PairDetailResponse> {
  const symA = sanitizeSymbol(params.source) ?? 'BTCUSDT';
  const symB = sanitizeSymbol(params.target) ?? 'ETHUSDT';
  const interval = VALID_INTERVALS.has(params.interval ?? '') ? (params.interval as string) : '1h';
  const windowBars = Math.min(240, Math.max(24, Math.round(params.windowBars ?? 96)));
  const now = Date.now();
  const stepMs = intervalToMs(interval);

  const [barsA, barsB] = await Promise.all([
    fetchBinanceKlines(symA, interval, windowBars + 4),
    fetchBinanceKlines(symB, interval, windowBars + 4),
  ]);

  const mapA = new Map<number, number>();
  for (const b of barsA) if (b.closeTime <= now && b.close > 0) mapA.set(b.openTime, b.close);
  const mapB = new Map<number, number>();
  for (const b of barsB) if (b.closeTime <= now && b.close > 0) mapB.set(b.openTime, b.close);

  const common = Array.from(mapA.keys())
    .filter(t => mapB.has(t))
    .sort((a, b) => a - b)
    .slice(-(windowBars + 1));

  if (common.length < 16) {
    return {
      ts: now,
      status: 'UNAVAILABLE',
      source: symA,
      target: symB,
      interval,
      windowBars,
      alignedBars: Math.max(0, common.length - 1),
      skippedGapReturns: 0,
      returnBasis: 'CONTIGUOUS_LOG_RETURNS',
      firstBarTime: common[0] ?? null,
      lastBarTime: common[common.length - 1] ?? null,
      pearsonCorr: null,
      spearmanCorr: null,
      corrShift: null,
      corrBreakZStat: null,
      leadLagDiff: null,
      leadLagZStat: null,
      leaderSymbol: null,
      hedgeRatio: null,
      adfTStat: null,
      adfTStatReverse: null,
      adfCritical5: null,
      adfCritical10: null,
      adfSelectedLag: 0,
      adfApproxPValue: null,
      directionConsistent: false,
      inputsI1Confirmed: false,
      cointegrationState: 'INSUFFICIENT_SAMPLE',
      cointegrated: false,
      halfLifeBars: null,
      halfLifeStatus: 'UNAVAILABLE_INSUFFICIENT_SAMPLE',
      spreadZScore: null,
      scatter: [],
      spreadSeries: [],
      rollingCorr: [],
      sourceHistogram: { bins: [], extent: 0, count: 0 },
      targetHistogram: { bins: [], extent: 0, count: 0 },
      caveat: '可用对齐已收盘样本不足（< 15 对），不展示相关性或协整检验结果。',
    };
  }

  const logA = common.map(t => Math.log(mapA.get(t)!));
  const logB = common.map(t => Math.log(mapB.get(t)!));
  const retA: number[] = [];
  const retB: number[] = [];
  const retTimes: number[] = [];
  const scatter: Array<{ ts: number; x: number; y: number }> = [];
  let skippedGapReturns = 0;

  for (let i = 1; i < common.length; i++) {
    if (common[i] - common[i - 1] !== stepMs) {
      skippedGapReturns++;
      continue;
    }
    const rx = logA[i] - logA[i - 1];
    const ry = logB[i] - logB[i - 1];
    retA.push(rx);
    retB.push(ry);
    retTimes.push(common[i]);
    scatter.push({ ts: common[i], x: Number(rx.toFixed(6)), y: Number(ry.toFixed(6)) });
  }

  const pearsonRaw = computePearson(retA, retB);
  const spearmanRaw = computeSpearman(retA, retB);
  const pearsonCorr = pearsonRaw !== null ? Number(pearsonRaw.toFixed(4)) : null;
  const spearmanCorr = spearmanRaw !== null ? Number(spearmanRaw.toFixed(4)) : null;

  const half = Math.floor(retA.length / 2);
  let corrShift: number | null = null;
  let corrBreakZStat: number | null = null;
  if (half >= 8) {
    const r1 = computePearson(retA.slice(0, half), retB.slice(0, half));
    const r2 = computePearson(retA.slice(half), retB.slice(half));
    const brk = computeFisherZBreak(r1, half, r2, retA.length - half);
    if (brk) {
      corrShift = brk.deltaCorr;
      corrBreakZStat = brk.zStat;
    }
  }

  const ll = computeLeadLag(retA, retB);
  const leaderSymbol =
    ll.direction === 'X_LEADS_Y' ? symA : ll.direction === 'Y_LEADS_X' ? symB : null;

  const coint = computeEngleGrangerCointegration(logA, logB);
  const spreadSeries = coint.residuals.map((sp, idx) => ({
    ts: common[idx],
    spread: Number(sp.toFixed(5)),
    zScore: coint.zSeries[idx] ?? 0,
  }));

  const rollWin = Math.min(24, Math.max(12, Math.floor(retA.length / 3)));
  const rollingCorr: Array<{ ts: number; corr: number }> = [];
  for (let i = rollWin; i <= retA.length; i++) {
    const rc = computePearson(retA.slice(i - rollWin, i), retB.slice(i - rollWin, i));
    if (rc !== null) {
      rollingCorr.push({
        ts: retTimes[i - 1],
        corr: Number(rc.toFixed(4)),
      });
    }
  }

  const hlNote =
    coint.halfLifeBars !== null
      ? `半衰期 ${coint.halfLifeBars} 根 K 线（仅限均值回归显著时报告）`
      : `半衰期不可用（${coint.halfLifeStatus}，拒绝在非平稳价差上强行输出有限半衰期）`;

  return {
    ts: now,
    status: 'LIVE',
    source: symA,
    target: symB,
    interval,
    windowBars,
    alignedBars: retA.length,
    skippedGapReturns,
    returnBasis: 'CONTIGUOUS_LOG_RETURNS',
    firstBarTime: common[0],
    lastBarTime: common[common.length - 1],
    pearsonCorr,
    spearmanCorr,
    corrShift,
    corrBreakZStat,
    leadLagDiff: ll.diff,
    leadLagZStat: ll.zStat,
    leaderSymbol,
    hedgeRatio: coint.hedgeRatio,
    adfTStat: coint.adfTStat,
    adfTStatReverse: coint.adfTStatReverse,
    adfCritical5: coint.adfCritical5,
    adfCritical10: coint.adfCritical10,
    adfSelectedLag: coint.adfSelectedLag,
    adfApproxPValue: coint.adfApproxPValue,
    directionConsistent: coint.directionConsistent,
    inputsI1Confirmed: coint.inputsI1Confirmed,
    cointegrationState: coint.cointegrationState,
    cointegrated: coint.cointegrated,
    halfLifeBars: coint.halfLifeBars,
    halfLifeStatus: coint.halfLifeStatus,
    spreadZScore: coint.spreadZScore,
    scatter,
    spreadSeries,
    rollingCorr,
    sourceHistogram: computeHistogram13(retA),
    targetHistogram: computeHistogram13(retB),
    caveat: `严格按连续已收盘 ${interval} 对数收益计算（共 ${retA.length} 对，跳过缺口 ${skippedGapReturns}）。Engle-Granger 有限样本 MacKinnon 临界值 5%=${coint.adfCritical5 ?? '--'} / 10%=${coint.adfCritical10 ?? '--'}（AIC滞后 p=${coint.adfSelectedLag}，状态=${coint.cointegrationState}）；${hlNote}；单窗口样本内统计不含交易成本，不构成交易信号。`,
  };
}
