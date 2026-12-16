import { fetchBinanceKlines, sanitizeSymbol } from './binanceMarketData';
import { telemetryBus } from './telemetry';

export type ForecastModelId = 'har_rv_v1' | 'return_quantile_v1';
export type ForecastTargetKind = 'VOLATILITY_RISK' | 'RETURN_DISTRIBUTION';
export type ForecastQualificationStatus =
  | 'QUALIFIED_DISPLAY'
  | 'LIMITED_OOS_EVIDENCE'
  | 'EXPERIMENTAL_RESEARCH'
  | 'INSUFFICIENT_DATA'
  | 'STALE_OR_DEGRADED'
  | 'GOVERNANCE_FROZEN';

export interface QuantilePoint {
  step: number;
  ts: number;
  q05: number;
  q10: number;
  q25: number;
  q50: number;
  q75: number;
  q90: number;
  q95: number;
  mean: number;
}

export interface DensitySlice {
  step: number;
  label: string;
  ts: number;
  points: Array<{ x: number; density: number }>;
  median: number;
  iqrWidth: number;
}

export interface RiskEventProbability {
  id: string;
  labelZh: string;
  labelEn: string;
  thresholdText: string;
  probability: number;
  horizonStep: number;
  category: 'volatility_regime' | 'tail_risk' | 'directional_prob';
}

export interface HistoricalAuditPoint {
  ts: number;
  actual: number;
  predictedMedian: number;
  q10: number;
  q25: number;
  q75: number;
  q90: number;
  error: number;
  inside50: boolean;
  inside80: boolean;
  inside90: boolean;
  pitValue: number;
}

export interface NaiveBenchmarkComparison {
  persistenceQlike: number | null;
  persistenceMae: number;
  persistenceRmse: number;
  rolling24MeanQlike: number | null;
  rolling24MeanMae: number | null;
  rolling24MeanRmse: number | null;
  beatsPersistenceQlike: boolean | null;
  beatsRollingMeanQlike: boolean | null;
  qlikeSkillVsPersistencePct: number | null;
  /** For return_quantile_v1: random-walk zero-drift naive benchmark CRPS in bps. */
  naiveCrpsBps: number | null;
  beatsNaiveCrps: boolean | null;
}

export interface HorizonOosMetric {
  horizon: number;
  sampleCount: number;
  effectiveNonOverlappingN: number;
  qlike: number | null;
  persistenceQlike: number | null;
  beatsPersistence: boolean | null;
  mae: number;
  rmse: number;
  coverage80: number;
  meanIntervalWidth80: number;
}

export interface PitCalibrationSummary {
  bins: number[];
  expectedPerBin: number;
  chiSqStat: number;
  /** Chi-square 5% critical value with df=9 is 16.919. */
  chiSqCritical5: number;
  uniformPass: boolean;
}

export interface CalibrationMetrics {
  sampleCount: number;
  rmse: number;
  mae: number;
  qlike: number | null;
  crps: number | null;
  pinballLossMean: number | null;
  logScore: number | null;
  meanIntervalWidth80: number | null;
  coverage50: number;
  coverage80: number;
  coverage90: number;
  meanError: number;
  naiveBenchmarks: NaiveBenchmarkComparison;
  horizonMetrics: HorizonOosMetric[];
  pitCalibration: PitCalibrationSummary;
}

export interface ForecastTrajectoryVersion {
  versionId: string;
  generatedAt: number;
  anchorBarTime: number;
  anchorValue: number;
  medianPath: Array<{ step: number; ts: number; value: number }>;
  q10End: number;
  q90End: number;
}

export interface FrozenModelEntry {
  modelId: string;
  name: string;
  status: 'FROZEN';
  freezeId: string;
  until: string;
  sourcePath: string;
  noteZh: string;
  noteEn: string;
}

export interface ProbabilisticForecastResponse {
  ts: number;
  status: 'LIVE' | 'STALE' | 'UNAVAILABLE';
  symbol: string;
  interval: string;
  horizonSteps: number;
  modelId: ForecastModelId;
  modelName: string;
  modelVersion: string;
  targetKind: ForecastTargetKind;
  unit: 'annualized_vol_pct' | 'price_usdt';
  qualificationStatus: ForecastQualificationStatus;
  qualificationReasonZh: string;
  qualificationReasonEn: string;
  /** Clear warning ensuring HAR-RV is never confused with a price direction forecast. */
  semanticGuardZh: string;
  semanticGuardEn: string;
  nonProductionNotice: string;
  generatedAt: number;
  lastClosedBarTime: number;
  sampleBarsUsed: number;
  currentObservedValue: number;
  currentPrice: number;
  modelParameters: Record<string, number>;
  observedHistory: Array<{ ts: number; value: number }>;
  fan: QuantilePoint[];
  densitySlices: DensitySlice[];
  riskEvents: RiskEventProbability[];
  historicalAudit: HistoricalAuditPoint[];
  calibration: CalibrationMetrics;
  trajectories: ForecastTrajectoryVersion[];
  frozenModels: FrozenModelEntry[];
}

export const FROZEN_MODELS: FrozenModelEntry[] = [
  {
    modelId: 'kronos',
    name: 'Kronos Foundation Direction',
    status: 'FROZEN',
    freezeId: 'FREEZE-2026-11-05',
    until: '2027-01-31',
    sourcePath: 'layer2_forecast/models/kronos.py',
    noteZh: '处于证据冻结，无正向实证证据，禁止启用或伪造预测区间。',
    noteEn: 'Under Evidence Freeze without positive certification; disabled and never simulated.',
  },
  {
    modelId: 'chronos2',
    name: 'Chronos-2 Zero-Shot',
    status: 'FROZEN',
    freezeId: 'FREEZE-2026-11-05',
    until: '2027-01-31',
    sourcePath: 'layer2_forecast/models/chronos2.py',
    noteZh: '处于证据冻结，停止开发且不接入主线推断。',
    noteEn: 'Under Evidence Freeze; excluded from active inference.',
  },
  {
    modelId: 'timesfm_runtime',
    name: 'TimesFM Runtime',
    status: 'FROZEN',
    freezeId: 'FREEZE-2026-11-05',
    until: '2027-01-31',
    sourcePath: 'layer2_forecast/models/timesfm_runtime.py',
    noteZh: '处于证据冻结，仅保留历史审计记录。',
    noteEn: 'Under Evidence Freeze; historical audit artifacts only.',
  },
  {
    modelId: 'ml_direction',
    name: 'ML Direction Classifier',
    status: 'FROZEN',
    freezeId: 'FREEZE-2026-11-05',
    until: '2027-01-31',
    sourcePath: 'layer2_forecast/models/ml_direction.py',
    noteZh: '无资格方向预测模型，严格与非冻结 HAR-RV 风险模型隔离。',
    noteEn: 'Unqualified directional model, strictly separated from non-frozen HAR-RV risk models.',
  },
];

const SUPPORTED_INTERVALS: Record<string, { ms: number; barsPerYear: number }> = {
  '15m': { ms: 15 * 60_000, barsPerYear: 365 * 24 * 4 },
  '1h': { ms: 60 * 60_000, barsPerYear: 365 * 24 },
  '4h': { ms: 4 * 60 * 60_000, barsPerYear: 365 * 6 },
  '1d': { ms: 24 * 60 * 60_000, barsPerYear: 365 },
};

// ============================================================================
// Pure Statistical & Calibration Primitives (exported for deterministic tests)
// ============================================================================

export function quantile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0;
  const idx = Math.max(0, Math.min(sorted.length - 1, p * (sorted.length - 1)));
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}

/** Empirical CDF value (PIT) of observation y relative to sorted predictive samples. */
export function empiricalPit(sortedSamples: number[], actual: number): number {
  const n = sortedSamples.length;
  if (n === 0) return 0.5;
  let lo = 0;
  let hi = n;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (sortedSamples[mid] <= actual) lo = mid + 1;
    else hi = mid;
  }
  return Math.max(0.001, Math.min(0.999, lo / n));
}

export function computeQlike(actualVol: number, predictedVol: number): number {
  const a2 = Math.max(1e-8, actualVol * actualVol);
  const p2 = Math.max(1e-8, predictedVol * predictedVol);
  const ratio = a2 / p2;
  return ratio - Math.log(ratio) - 1;
}

export function computePinballLoss(actual: number, quantilePairs: Array<[number, number]>): number {
  if (quantilePairs.length === 0) return 0;
  let sum = 0;
  for (const [tau, qVal] of quantilePairs) {
    const diff = actual - qVal;
    sum += diff >= 0 ? tau * diff : (tau - 1) * diff;
  }
  return sum / quantilePairs.length;
}

/** Gaussian kernel predictive log-density score for actual observation given empirical samples. */
export function computeEmpiricalLogScore(sortedSamples: number[], actual: number): number {
  const n = sortedSamples.length;
  if (n < 4) return -10;
  const mean = sortedSamples.reduce((s, v) => s + v, 0) / n;
  const variance = sortedSamples.reduce((s, v) => s + (v - mean) ** 2, 0) / Math.max(1, n - 1);
  const sd = Math.sqrt(Math.max(1e-12, variance));
  const iqr = quantile(sortedSamples, 0.75) - quantile(sortedSamples, 0.25);
  const bw = Math.max(sd * 0.15, 0.9 * Math.min(sd, iqr / 1.34 || sd) * Math.pow(n, -0.2));
  const invSqrt2Pi = 1 / Math.sqrt(2 * Math.PI);
  let sum = 0;
  for (let i = 0; i < n; i++) {
    const z = (actual - sortedSamples[i]) / bw;
    sum += Math.exp(-0.5 * z * z) * invSqrt2Pi;
  }
  const density = Math.max(1e-12, sum / (n * bw));
  return Math.log(density);
}

export function computePitBinStats(pitValues: number[], binCount = 10): PitCalibrationSummary {
  const bins = new Array<number>(binCount).fill(0);
  for (const u of pitValues) {
    if (!Number.isFinite(u)) continue;
    const idx = Math.min(binCount - 1, Math.max(0, Math.floor(u * binCount)));
    bins[idx]++;
  }
  const n = pitValues.length;
  const expectedPerBin = n / binCount;
  let chiSqStat = 0;
  if (expectedPerBin > 0) {
    for (const c of bins) {
      chiSqStat += ((c - expectedPerBin) ** 2) / expectedPerBin;
    }
  }
  // df = binCount - 1 = 9 => 5% critical value = 16.919
  const chiSqCritical5 = binCount === 10 ? 16.919 : 16.919;
  return {
    bins,
    expectedPerBin: Number(expectedPerBin.toFixed(2)),
    chiSqStat: Number(chiSqStat.toFixed(3)),
    chiSqCritical5,
    uniformPass: n >= 40 && chiSqStat <= chiSqCritical5,
  };
}

/** Solve 4x4 linear system A * x = b via Gaussian elimination with partial pivoting (for HAR-RV OLS). */
function solve4x4(A: number[][], b: number[]): number[] | null {
  const M = A.map((row, i) => [...row, b[i]]);
  const n = 4;
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    if (Math.abs(M[pivot][col]) < 1e-10) return null;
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

export function fitHarOls(X: number[][], y: number[]): { beta: number[]; residuals: number[]; r2: number } {
  const n = y.length;
  const XtX = Array.from({ length: 4 }, () => new Array<number>(4).fill(0));
  const Xty = new Array<number>(4).fill(0);
  const ridge = 1e-4;
  for (let i = 0; i < n; i++) {
    const row = X[i];
    for (let a = 0; a < 4; a++) {
      Xty[a] += row[a] * y[i];
      for (let b = 0; b < 4; b++) {
        XtX[a][b] += row[a] * row[b];
      }
    }
  }
  for (let a = 1; a < 4; a++) XtX[a][a] += ridge;

  const solved = solve4x4(XtX, Xty);
  const yMean = y.reduce((s, v) => s + v, 0) / Math.max(1, n);
  const beta = solved ?? [yMean * 0.2, 0.35, 0.3, 0.15];

  const residuals: number[] = [];
  let sse = 0;
  let sst = 0;
  for (let i = 0; i < n; i++) {
    const pred = beta[0] + beta[1] * X[i][1] + beta[2] * X[i][2] + beta[3] * X[i][3];
    const err = y[i] - pred;
    residuals.push(err);
    sse += err * err;
    sst += (y[i] - yMean) * (y[i] - yMean);
  }
  const r2 = sst > 1e-12 ? Math.max(0, 1 - sse / sst) : 0;
  return { beta, residuals, r2 };
}

export function buildGaussianKde(samples: number[], gridCount = 28): Array<{ x: number; density: number }> {
  if (samples.length < 4) return [];
  const sorted = [...samples].sort((a, b) => a - b);
  const n = sorted.length;
  const meanVal = sorted.reduce((s, v) => s + v, 0) / n;
  const variance = sorted.reduce((s, v) => s + (v - meanVal) * (v - meanVal), 0) / Math.max(1, n - 1);
  const sd = Math.sqrt(Math.max(1e-12, variance));
  const iqr = quantile(sorted, 0.75) - quantile(sorted, 0.25);
  const bw = Math.max(sd * 0.15, 0.9 * Math.min(sd, iqr / 1.34 || sd) * Math.pow(n, -0.2));

  const lo = quantile(sorted, 0.02) - bw * 1.2;
  const hi = quantile(sorted, 0.98) + bw * 1.2;
  const step = (hi - lo) / Math.max(1, gridCount - 1);
  const invSqrt2Pi = 1 / Math.sqrt(2 * Math.PI);

  const pts: Array<{ x: number; density: number }> = [];
  for (let k = 0; k < gridCount; k++) {
    const x = lo + k * step;
    let sum = 0;
    for (let i = 0; i < n; i++) {
      const z = (x - sorted[i]) / bw;
      sum += Math.exp(-0.5 * z * z) * invSqrt2Pi;
    }
    pts.push({
      x: Number(x.toFixed(4)),
      density: Number((sum / (n * bw)).toFixed(6)),
    });
  }
  return pts;
}

const trajectoryStore = new Map<string, ForecastTrajectoryVersion[]>();
const forecastCache = new Map<string, { ts: number; data: ProbabilisticForecastResponse }>();

export function getForecastCacheStats() {
  return {
    forecastCacheSize: forecastCache.size,
    trajectoryKeys: trajectoryStore.size,
  };
}

export async function computeProbabilisticForecast(params: {
  symbol: string;
  interval?: string;
  modelId?: ForecastModelId;
  horizonSteps?: number;
}): Promise<ProbabilisticForecastResponse> {
  const symbol = sanitizeSymbol(params.symbol) ?? 'BTCUSDT';
  const interval = params.interval && SUPPORTED_INTERVALS[params.interval] ? params.interval : '1h';
  const modelId: ForecastModelId = params.modelId === 'return_quantile_v1' ? 'return_quantile_v1' : 'har_rv_v1';
  const horizonSteps = Math.min(24, Math.max(6, Math.round(params.horizonSteps ?? 16)));

  const cacheKey = `${symbol}|${interval}|${modelId}|${horizonSteps}`;
  const cached = forecastCache.get(cacheKey);
  if (cached && Date.now() - cached.ts < 12_000) {
    return cached.data;
  }

  const t0 = Date.now();
  const cfg = SUPPORTED_INTERVALS[interval];
  // Fetch 600 bars (up from 420) for larger expanding walk-forward OOS calibration sample (~120 bars)
  const rawBars = await fetchBinanceKlines(symbol, interval, 600);
  const now = Date.now();
  const bars = rawBars.filter(b => b.closeTime <= now);

  if (bars.length < 80) {
    throw new Error('INSUFFICIENT_CLOSED_BARS');
  }

  const n = bars.length;
  const logRet: number[] = [];
  const barRv: number[] = [];
  const barTimes: number[] = [];
  const closes: number[] = [];

  for (let i = 1; i < n; i++) {
    const r = Math.log(bars[i].close / bars[i - 1].close);
    const hl = Math.log(Math.max(bars[i].high, bars[i].low) / Math.max(1e-12, Math.min(bars[i].high, bars[i].low)));
    const parkinsonVar = (hl * hl) / (4 * Math.LN2);
    const blendedVar = Math.max(1e-10, 0.55 * parkinsonVar + 0.45 * r * r);
    const annVolPct = Math.sqrt(blendedVar * cfg.barsPerYear) * 100;
    logRet.push(r);
    barRv.push(annVolPct);
    barTimes.push(bars[i].openTime);
    closes.push(bars[i].close);
  }

  const m = barRv.length;
  const logVol = barRv.map(v => Math.log(Math.max(0.5, v)));

  const L_MED = 6;
  const L_LONG = 24;
  const avgSlice = (arr: number[], end: number, len: number) => {
    let s = 0;
    for (let k = end - len + 1; k <= end; k++) s += arr[k];
    return s / len;
  };

  const X: number[][] = [];
  const y: number[] = [];
  const targetIdx: number[] = [];
  for (let t = L_LONG; t < m - 1; t++) {
    X.push([
      1,
      logVol[t],
      avgSlice(logVol, t, L_MED),
      avgSlice(logVol, t, L_LONG),
    ]);
    y.push(logVol[t + 1]);
    targetIdx.push(t + 1);
  }

  const fit = fitHarOls(X, y);
  const [b0, bShort, bMed, bLong] = fit.beta;
  const sortedLogRes = [...fit.residuals].sort((a, b) => a - b);
  const resStd = Math.sqrt(
    fit.residuals.reduce((s, e) => s + e * e, 0) / Math.max(1, fit.residuals.length - 4),
  );
  const currentPrice = closes[m - 1];
  const lastClosedBarTime = barTimes[m - 1];

  // Iterated HAR-RV conditional volatility median path over horizonSteps
  const iterateHarPath = (hist: number[], beta: number[], steps: number): number[] => {
    const sim = [...hist];
    const pathOut: number[] = [];
    for (let h = 1; h <= steps; h++) {
      const tEnd = sim.length - 1;
      const predLog =
        beta[0] +
        beta[1] * sim[tEnd] +
        beta[2] * avgSlice(sim, tEnd, L_MED) +
        beta[3] * avgSlice(sim, tEnd, L_LONG);
      const clampedLog = Math.max(Math.log(2), Math.min(Math.log(350), predLog));
      pathOut.push(clampedLog);
      sim.push(clampedLog);
    }
    return pathOut;
  };

  const harMedianLogPath = iterateHarPath(logVol, fit.beta, horizonSteps);
  const phi = Math.max(0.15, Math.min(0.94, Math.abs(bShort + bMed * 0.5 + bLong * 0.25)));

  let fan: QuantilePoint[] = [];
  let densitySlices: DensitySlice[] = [];
  let riskEvents: RiskEventProbability[] = [];
  let historicalAudit: HistoricalAuditPoint[] = [];
  let calibration: CalibrationMetrics;
  let observedHistory: Array<{ ts: number; value: number }> = [];
  let currentObservedValue = barRv[m - 1];
  let modelParameters: Record<string, number> = {};
  let qualificationStatus: ForecastQualificationStatus = 'EXPERIMENTAL_RESEARCH';
  let qualificationReasonZh = '';
  let qualificationReasonEn = '';

  if (modelId === 'har_rv_v1') {
    const currentVol = barRv[m - 1];
    currentObservedValue = Number(currentVol.toFixed(2));
    observedHistory = barRv.slice(-64).map((v, idx) => ({
      ts: barTimes[m - 64 + idx],
      value: Number(v.toFixed(2)),
    }));

    const sliceSteps = new Set([1, Math.min(4, horizonSteps), Math.min(8, horizonSteps), horizonSteps]);

    for (let h = 1; h <= horizonSteps; h++) {
      let accumVar = 0;
      for (let k = 0; k < h; k++) accumVar += Math.pow(phi, 2 * k);
      const scale = Math.sqrt(accumVar);
      const muLog = harMedianLogPath[h - 1];

      const distSamples = sortedLogRes.map(e => Math.exp(muLog + e * scale));
      distSamples.sort((a, b) => a - b);
      const stepTs = lastClosedBarTime + h * cfg.ms;

      const meanVal = distSamples.reduce((s, v) => s + v, 0) / distSamples.length;
      const point: QuantilePoint = {
        step: h,
        ts: stepTs,
        q05: Number(quantile(distSamples, 0.05).toFixed(2)),
        q10: Number(quantile(distSamples, 0.10).toFixed(2)),
        q25: Number(quantile(distSamples, 0.25).toFixed(2)),
        q50: Number(quantile(distSamples, 0.50).toFixed(2)),
        q75: Number(quantile(distSamples, 0.75).toFixed(2)),
        q90: Number(quantile(distSamples, 0.90).toFixed(2)),
        q95: Number(quantile(distSamples, 0.95).toFixed(2)),
        mean: Number(meanVal.toFixed(2)),
      };
      fan.push(point);

      if (sliceSteps.has(h)) {
        densitySlices.push({
          step: h,
          label: `t+${h} (${interval})`,
          ts: stepTs,
          points: buildGaussianKde(distSamples, 28),
          median: point.q50,
          iqrWidth: Number((point.q75 - point.q25).toFixed(2)),
        });
      }
    }

    const probAbove = (step: number, thresholdVol: number) => {
      const h = Math.min(horizonSteps, step);
      let accumVar = 0;
      for (let k = 0; k < h; k++) accumVar += Math.pow(phi, 2 * k);
      const scale = Math.sqrt(accumVar);
      const muLog = harMedianLogPath[h - 1];
      let hits = 0;
      for (const e of sortedLogRes) {
        if (Math.exp(muLog + e * scale) >= thresholdVol) hits++;
      }
      return Number((hits / sortedLogRes.length).toFixed(4));
    };

    const expansionThresh = Number((currentVol * 1.25).toFixed(1));
    const compressionThresh = Number((currentVol * 0.75).toFixed(1));
    const hMid = Math.min(6, horizonSteps);
    const pCompress = Number((1 - probAbove(hMid, compressionThresh)).toFixed(4));

    // True hMid-bar empirical standardized tail shock probability (matching hMid cumulative horizon)
    const cumHarSigmaHMid = (() => {
      let v = 0;
      for (let h = 1; h <= hMid; h++) {
        const s = (Math.exp(harMedianLogPath[h - 1]) / 100) / Math.sqrt(cfg.barsPerYear);
        v += s * s;
      }
      return Math.sqrt(Math.max(1e-10, v));
    })();

    const tailMove2PctProb = (() => {
      const stdMultiBarMoves: number[] = [];
      for (let i = hMid; i < m; i++) {
        const cumRet = Math.log(closes[i] / closes[i - hMid]);
        let realizedVar = 0;
        for (let k = i - hMid + 1; k <= i; k++) {
          const s = (barRv[k] / 100) / Math.sqrt(cfg.barsPerYear);
          realizedVar += s * s;
        }
        const sigH = Math.sqrt(Math.max(1e-10, realizedVar));
        stdMultiBarMoves.push(Math.abs(cumRet) / sigH);
      }
      if (stdMultiBarMoves.length === 0) return 0;
      const zThresh = 0.02 / cumHarSigmaHMid;
      const hits = stdMultiBarMoves.filter(z => z >= zThresh).length;
      return Number((hits / stdMultiBarMoves.length).toFixed(4));
    })();

    riskEvents = [
      {
        id: 'vol_expansion',
        labelZh: `波动率扩张事件 (> ${expansionThresh}% 年化)`,
        labelEn: `Vol Expansion (> ${expansionThresh}% ann.)`,
        thresholdText: `+25% vs 当前 ${currentVol.toFixed(1)}%`,
        probability: probAbove(hMid, expansionThresh),
        horizonStep: hMid,
        category: 'volatility_regime',
      },
      {
        id: 'vol_stress_80',
        labelZh: '高波动压力区 (> 80% 年化)',
        labelEn: 'High-Vol Stress (> 80% ann.)',
        thresholdText: 'RV_ann > 80%',
        probability: probAbove(horizonSteps, 80),
        horizonStep: horizonSteps,
        category: 'volatility_regime',
      },
      {
        id: 'vol_extreme_120',
        labelZh: '极端波动警报 (> 120% 年化)',
        labelEn: 'Extreme Vol Alert (> 120% ann.)',
        thresholdText: 'RV_ann > 120%',
        probability: probAbove(horizonSteps, 120),
        horizonStep: horizonSteps,
        category: 'tail_risk',
      },
      {
        id: 'tail_shock_2pct',
        labelZh: `绝对波动冲击 (|ΔP| > 2% / ${hMid} bars)`,
        labelEn: `Absolute Shock (|ΔP| > 2% / ${hMid} bars)`,
        thresholdText: `基于 ${hMid}-bar 累计 HAR-RV 尺度与经验厚尾`,
        probability: tailMove2PctProb,
        horizonStep: hMid,
        category: 'tail_risk',
      },
      {
        id: 'vol_compression',
        labelZh: `波动率收敛事件 (< ${compressionThresh}% 年化)`,
        labelEn: `Vol Compression (< ${compressionThresh}% ann.)`,
        thresholdText: `-25% vs 当前 ${currentVol.toFixed(1)}%`,
        probability: pCompress,
        horizonStep: hMid,
        category: 'volatility_regime',
      },
    ];

    // Expanding-window walk-forward OOS audit over up to 120 bars + Naive Persistence & Rolling-24 Mean baselines
    const auditStart = Math.max(80, X.length - 120);
    let sqErrSum = 0;
    let absErrSum = 0;
    let errSum = 0;
    let qlikeSum = 0;
    let pinballSum = 0;
    let logScoreSum = 0;
    let width80Sum = 0;
    let hit50 = 0;
    let hit80 = 0;
    let hit90 = 0;

    let persQlikeSum = 0;
    let persAbsSum = 0;
    let persSqSum = 0;
    let rollQlikeSum = 0;
    let rollAbsSum = 0;
    let rollSqSum = 0;
    const pitValues: number[] = [];

    // Multi-horizon accumulators for h = 1, 4, 8
    const evalHorizons = [1, 4, 8];
    const hStats = new Map<
      number,
      { n: number; qlike: number; persQlike: number; abs: number; sq: number; hit80: number; width80: number }
    >(evalHorizons.map(h => [h, { n: 0, qlike: 0, persQlike: 0, abs: 0, sq: 0, hit80: 0, width80: 0 }]));

    for (let i = auditStart; i < X.length; i++) {
      const subFit = fitHarOls(X.slice(0, i), y.slice(0, i));
      const predLog =
        subFit.beta[0] +
        subFit.beta[1] * X[i][1] +
        subFit.beta[2] * X[i][2] +
        subFit.beta[3] * X[i][3];
      const subRes = [...subFit.residuals].sort((a, b) => a - b);
      const predDist = subRes.map(e => Math.exp(predLog + e));
      const q05 = quantile(predDist, 0.05);
      const q10 = quantile(predDist, 0.10);
      const q25 = quantile(predDist, 0.25);
      const q50 = quantile(predDist, 0.50);
      const q75 = quantile(predDist, 0.75);
      const q90 = quantile(predDist, 0.90);
      const q95 = quantile(predDist, 0.95);
      const actual = Math.exp(y[i]);
      const error = actual - q50;
      const in50 = actual >= q25 && actual <= q75;
      const in80 = actual >= q10 && actual <= q90;
      const in90 = actual >= q05 && actual <= q95;
      const pit = empiricalPit(predDist, actual);
      pitValues.push(pit);

      const ql = computeQlike(actual, q50);
      const pb = computePinballLoss(actual, [
        [0.05, q05],
        [0.10, q10],
        [0.25, q25],
        [0.50, q50],
        [0.75, q75],
        [0.90, q90],
        [0.95, q95],
      ]);
      const ls = computeEmpiricalLogScore(predDist, actual);

      sqErrSum += error * error;
      absErrSum += Math.abs(error);
      errSum += error;
      qlikeSum += ql;
      pinballSum += pb;
      logScoreSum += ls;
      width80Sum += q90 - q10;
      if (in50) hit50++;
      if (in80) hit80++;
      if (in90) hit90++;

      // Naive Baseline 1: Persistence (RV_hat_{t+1} = RV_t = exp(X[i][1]))
      const persPred = Math.exp(X[i][1]);
      persQlikeSum += computeQlike(actual, persPred);
      persAbsSum += Math.abs(actual - persPred);
      persSqSum += (actual - persPred) ** 2;

      // Naive Baseline 2: Rolling-24 Mean (exp(X[i][3]))
      const rollPred = Math.exp(X[i][3]);
      rollQlikeSum += computeQlike(actual, rollPred);
      rollAbsSum += Math.abs(actual - rollPred);
      rollSqSum += (actual - rollPred) ** 2;

      // h = 1 stats
      const s1 = hStats.get(1)!;
      s1.n++;
      s1.qlike += ql;
      s1.persQlike += computeQlike(actual, persPred);
      s1.abs += Math.abs(error);
      s1.sq += error * error;
      if (in80) s1.hit80++;
      s1.width80 += q90 - q10;

      // Multi-step h = 4, 8 expanding walk-forward evaluation
      const tOrigin = targetIdx[i] - 1;
      const subPhi = Math.max(
        0.15,
        Math.min(0.94, Math.abs(subFit.beta[1] + subFit.beta[2] * 0.5 + subFit.beta[3] * 0.25)),
      );
      if (tOrigin + 8 < m) {
        const subPath = iterateHarPath(logVol.slice(0, tOrigin + 1), subFit.beta, 8);
        for (const h of [4, 8] as const) {
          let av = 0;
          for (let k = 0; k < h; k++) av += Math.pow(subPhi, 2 * k);
          const sc = Math.sqrt(av);
          const muH = subPath[h - 1];
          const q10H = Math.exp(muH + quantile(subRes, 0.10) * sc);
          const q50H = Math.exp(muH + quantile(subRes, 0.50) * sc);
          const q90H = Math.exp(muH + quantile(subRes, 0.90) * sc);
          const actH = barRv[tOrigin + h];
          const st = hStats.get(h)!;
          st.n++;
          st.qlike += computeQlike(actH, q50H);
          st.persQlike += computeQlike(actH, persPred);
          st.abs += Math.abs(actH - q50H);
          st.sq += (actH - q50H) ** 2;
          if (actH >= q10H && actH <= q90H) st.hit80++;
          st.width80 += q90H - q10H;
        }
      }

      historicalAudit.push({
        ts: barTimes[targetIdx[i]],
        actual: Number(actual.toFixed(2)),
        predictedMedian: Number(q50.toFixed(2)),
        q10: Number(q10.toFixed(2)),
        q25: Number(q25.toFixed(2)),
        q75: Number(q75.toFixed(2)),
        q90: Number(q90.toFixed(2)),
        error: Number(error.toFixed(2)),
        inside50: in50,
        inside80: in80,
        inside90: in90,
        pitValue: Number(pit.toFixed(4)),
      });
    }

    const cnt = Math.max(1, historicalAudit.length);
    const harQlike = Number((qlikeSum / cnt).toFixed(4));
    const persQlike = Number((persQlikeSum / cnt).toFixed(4));
    const rollQlike = Number((rollQlikeSum / cnt).toFixed(4));
    const beatsPersistenceQlike = harQlike < persQlike;
    const beatsRollingMeanQlike = harQlike < rollQlike;
    const qlikeSkillVsPersistencePct =
      persQlike > 1e-8 ? Number((((persQlike - harQlike) / persQlike) * 100).toFixed(2)) : null;

    const horizonMetrics: HorizonOosMetric[] = evalHorizons.map(h => {
      const st = hStats.get(h)!;
      const denom = Math.max(1, st.n);
      const qH = st.n > 0 ? Number((st.qlike / denom).toFixed(4)) : null;
      const pqH = st.n > 0 ? Number((st.persQlike / denom).toFixed(4)) : null;
      return {
        horizon: h,
        sampleCount: st.n,
        effectiveNonOverlappingN: Math.floor(st.n / h),
        qlike: qH,
        persistenceQlike: pqH,
        beatsPersistence: qH !== null && pqH !== null ? qH < pqH : null,
        mae: Number((st.abs / denom).toFixed(2)),
        rmse: Number(Math.sqrt(st.sq / denom).toFixed(2)),
        coverage80: Number((st.hit80 / denom).toFixed(3)),
        meanIntervalWidth80: Number((st.width80 / denom).toFixed(2)),
      };
    });

    const pitCalibration = computePitBinStats(pitValues, 10);
    const cov80 = Number((hit80 / cnt).toFixed(3));

    calibration = {
      sampleCount: historicalAudit.length,
      rmse: Number(Math.sqrt(sqErrSum / cnt).toFixed(2)),
      mae: Number((absErrSum / cnt).toFixed(2)),
      qlike: harQlike,
      crps: null,
      pinballLossMean: Number((pinballSum / cnt).toFixed(3)),
      logScore: Number((logScoreSum / cnt).toFixed(3)),
      meanIntervalWidth80: Number((width80Sum / cnt).toFixed(2)),
      coverage50: Number((hit50 / cnt).toFixed(3)),
      coverage80: cov80,
      coverage90: Number((hit90 / cnt).toFixed(3)),
      meanError: Number((errSum / cnt).toFixed(2)),
      naiveBenchmarks: {
        persistenceQlike: persQlike,
        persistenceMae: Number((persAbsSum / cnt).toFixed(2)),
        persistenceRmse: Number(Math.sqrt(persSqSum / cnt).toFixed(2)),
        rolling24MeanQlike: rollQlike,
        rolling24MeanMae: Number((rollAbsSum / cnt).toFixed(2)),
        rolling24MeanRmse: Number(Math.sqrt(rollSqSum / cnt).toFixed(2)),
        beatsPersistenceQlike,
        beatsRollingMeanQlike,
        qlikeSkillVsPersistencePct,
        naiveCrpsBps: null,
        beatsNaiveCrps: null,
      },
      horizonMetrics,
      pitCalibration,
    };

    if (historicalAudit.length < 40) {
      qualificationStatus = 'INSUFFICIENT_DATA';
      qualificationReasonZh = `样本外窗口仅 ${historicalAudit.length} bars (< 40)，无法评估校准质量。`;
      qualificationReasonEn = `OOS sample (${historicalAudit.length} bars) < 40 minimum; calibration cannot be judged.`;
    } else if (beatsPersistenceQlike && cov80 >= 0.65 && cov80 <= 0.95 && pitCalibration.uniformPass) {
      qualificationStatus = 'LIMITED_OOS_EVIDENCE';
      qualificationReasonZh = `在线滚动 OOS (n=${historicalAudit.length}) QLIKE=${harQlike} 优于持久性基线 (${persQlike})，80% 覆盖=${(cov80 * 100).toFixed(1)}%，PIT 均匀性通过 (χ²=${pitCalibration.chiSqStat})；仍未经过跨市场周期离线全量认证，仅限风险观测。`;
      qualificationReasonEn = `Rolling OOS (n=${historicalAudit.length}) QLIKE=${harQlike} beats persistence (${persQlike}), 80% coverage=${(cov80 * 100).toFixed(1)}%, PIT χ²=${pitCalibration.chiSqStat} passes; not full-cycle certified.`;
    } else {
      qualificationStatus = 'EXPERIMENTAL_RESEARCH';
      qualificationReasonZh = `在线 OOS (n=${historicalAudit.length}) 未同时满足优于持久性基线、80% 区间校准与 PIT 均匀性 (QLIKE=${harQlike} vs Pers=${persQlike}, Cov80=${(cov80 * 100).toFixed(1)}%, PIT χ²=${pitCalibration.chiSqStat})，保持实验研究级展示。`;
      qualificationReasonEn = `Rolling OOS (n=${historicalAudit.length}) does not jointly beat persistence & pass PIT/80% calibration (QLIKE=${harQlike} vs ${persQlike}, Cov80=${(cov80 * 100).toFixed(1)}%); experimental research display only.`;
    }

    modelParameters = {
      beta0_intercept: Number(b0.toFixed(4)),
      beta_short_1bar: Number(bShort.toFixed(4)),
      beta_med_6bar: Number(bMed.toFixed(4)),
      beta_long_24bar: Number(bLong.toFixed(4)),
      in_sample_r2: Number(fit.r2.toFixed(4)),
      log_resid_std: Number(resStd.toFixed(4)),
    };
  } else {
    // Non-frozen conditional return distribution fan (HAR-RV vol-scaled empirical standardized returns)
    currentObservedValue = currentPrice;
    observedHistory = closes.slice(-64).map((p, idx) => ({
      ts: barTimes[m - 64 + idx],
      value: Number(p.toPrecision(7)),
    }));

    const recentWindow = Math.min(240, m);
    const recentRets = logRet.slice(-recentWindow);
    const recentVols = barRv.slice(-recentWindow);
    const drift = recentRets.reduce((s, r) => s + r, 0) / recentRets.length;
    const zSamples = recentRets.map((r, i) => {
      const sig = Math.max(1e-5, (recentVols[i] / 100) / Math.sqrt(cfg.barsPerYear));
      return (r - drift) / sig;
    });
    zSamples.sort((a, b) => a - b);

    const sliceSteps = new Set([1, Math.min(4, horizonSteps), Math.min(8, horizonSteps), horizonSteps]);

    let cumVar = 0;
    for (let h = 1; h <= horizonSteps; h++) {
      const hVolAnn = Math.exp(harMedianLogPath[h - 1]) / 100;
      const stepSigma = hVolAnn / Math.sqrt(cfg.barsPerYear);
      cumVar += stepSigma * stepSigma;
      const cumSigma = Math.sqrt(cumVar);
      const cumDrift = drift * h * 0.5;
      const stepTs = lastClosedBarTime + h * cfg.ms;

      const priceDist = zSamples.map(z => currentPrice * Math.exp(cumDrift + z * cumSigma));
      priceDist.sort((a, b) => a - b);
      const meanVal = priceDist.reduce((s, v) => s + v, 0) / priceDist.length;

      const point: QuantilePoint = {
        step: h,
        ts: stepTs,
        q05: Number(quantile(priceDist, 0.05).toPrecision(7)),
        q10: Number(quantile(priceDist, 0.10).toPrecision(7)),
        q25: Number(quantile(priceDist, 0.25).toPrecision(7)),
        q50: Number(quantile(priceDist, 0.50).toPrecision(7)),
        q75: Number(quantile(priceDist, 0.75).toPrecision(7)),
        q90: Number(quantile(priceDist, 0.90).toPrecision(7)),
        q95: Number(quantile(priceDist, 0.95).toPrecision(7)),
        mean: Number(meanVal.toPrecision(7)),
      };
      fan.push(point);

      if (sliceSteps.has(h)) {
        const pctDist = priceDist.map(p => ((p - currentPrice) / currentPrice) * 100);
        densitySlices.push({
          step: h,
          label: `t+${h} (${interval})`,
          ts: stepTs,
          points: buildGaussianKde(pctDist, 28),
          median: Number((((point.q50 - currentPrice) / currentPrice) * 100).toFixed(2)),
          iqrWidth: Number((((point.q75 - point.q25) / currentPrice) * 100).toFixed(2)),
        });
      }
    }

    const endCumSigma = (() => {
      let v = 0;
      for (let h = 1; h <= horizonSteps; h++) {
        const s = (Math.exp(harMedianLogPath[h - 1]) / 100) / Math.sqrt(cfg.barsPerYear);
        v += s * s;
      }
      return Math.sqrt(v);
    })();
    const endDrift = drift * horizonSteps * 0.5;
    const endRets = zSamples.map(z => Math.exp(endDrift + z * endCumSigma) - 1);
    const probEnd = (fn: (r: number) => boolean) =>
      Number((endRets.filter(fn).length / Math.max(1, endRets.length)).toFixed(4));

    riskEvents = [
      {
        id: 'prob_positive_return',
        labelZh: `期末正收益概率 (t+${horizonSteps} > 现价)`,
        labelEn: `Positive Horizon Return (t+${horizonSteps} > spot)`,
        thresholdText: '条件经验分布 P(r > 0)',
        probability: probEnd(r => r > 0),
        horizonStep: horizonSteps,
        category: 'directional_prob',
      },
      {
        id: 'prob_upside_2pct',
        labelZh: `上行突破概率 (r > +2% / t+${horizonSteps})`,
        labelEn: `Upside Move (r > +2% / t+${horizonSteps})`,
        thresholdText: '+2.0% 条件分位尾部',
        probability: probEnd(r => r >= 0.02),
        horizonStep: horizonSteps,
        category: 'directional_prob',
      },
      {
        id: 'prob_downside_2pct',
        labelZh: `下行回撤概率 (r < -2% / t+${horizonSteps})`,
        labelEn: `Downside Drawdown (r < -2% / t+${horizonSteps})`,
        thresholdText: '-2.0% 条件分位尾部',
        probability: probEnd(r => r <= -0.02),
        horizonStep: horizonSteps,
        category: 'tail_risk',
      },
      {
        id: 'prob_tail_5pct',
        labelZh: `极端双向尾部 (|r| > 5% / t+${horizonSteps})`,
        labelEn: `Extreme Two-Sided Tail (|r| > 5%)`,
        thresholdText: '±5.0% 经验厚尾风险',
        probability: probEnd(r => Math.abs(r) >= 0.05),
        horizonStep: horizonSteps,
        category: 'tail_risk',
      },
    ];

    // True walk-forward 1-step-ahead audit using expanding HAR-RV predicted volatility (NOT raw barRv[i-1])
    const auditStartX = Math.max(80, X.length - 100);
    let sqErrSum = 0;
    let absErrSum = 0;
    let errSum = 0;
    let crpsSum = 0;
    let naiveCrpsSum = 0;
    let persAbsSum = 0;
    let persSqSum = 0;
    let pinballBpsSum = 0;
    let logScoreSum = 0;
    let width80PctSum = 0;
    let hit50 = 0;
    let hit80 = 0;
    let hit90 = 0;
    const pitValues: number[] = [];

    for (let xi = auditStartX; xi < X.length; xi++) {
      const i = targetIdx[xi];
      if (i < 30 || i >= m) continue;
      const prevClose = closes[i - 1];
      const histStart = Math.max(0, i - 160);
      const localRets = logRet.slice(histStart, i);
      const localVols = barRv.slice(histStart, i);
      const localDrift = localRets.reduce((s, r) => s + r, 0) / Math.max(1, localRets.length);
      const localZ = localRets
        .map((r, k) => (r - localDrift) / Math.max(1e-5, (localVols[k] / 100) / Math.sqrt(cfg.barsPerYear)))
        .sort((a, b) => a - b);

      // Fit expanding HAR-RV up to xi (strictly causal) to predict 1-step volatility
      const subFit = fitHarOls(X.slice(0, xi), y.slice(0, xi));
      const predLogVol =
        subFit.beta[0] +
        subFit.beta[1] * X[xi][1] +
        subFit.beta[2] * X[xi][2] +
        subFit.beta[3] * X[xi][3];
      const predAnnVol = Math.max(2, Math.min(350, Math.exp(predLogVol)));
      const stepSig = Math.max(1e-5, (predAnnVol / 100) / Math.sqrt(cfg.barsPerYear));

      const predDist = localZ.map(z => prevClose * Math.exp(localDrift * 0.5 + z * stepSig));
      const q05 = quantile(predDist, 0.05);
      const q10 = quantile(predDist, 0.10);
      const q25 = quantile(predDist, 0.25);
      const q50 = quantile(predDist, 0.50);
      const q75 = quantile(predDist, 0.75);
      const q90 = quantile(predDist, 0.90);
      const q95 = quantile(predDist, 0.95);
      const actual = closes[i];
      const error = actual - q50;
      const in50 = actual >= q25 && actual <= q75;
      const in80 = actual >= q10 && actual <= q90;
      const in90 = actual >= q05 && actual <= q95;
      const pit = empiricalPit(predDist, actual);
      pitValues.push(pit);

      const qPairs: Array<[number, number]> = [
        [0.05, q05],
        [0.10, q10],
        [0.25, q25],
        [0.50, q50],
        [0.75, q75],
        [0.90, q90],
        [0.95, q95],
      ];
      const meanPinball = computePinballLoss(actual, qPairs);
      const crpsBps = (2 * meanPinball / Math.max(1e-6, prevClose)) * 10_000;
      crpsSum += crpsBps;
      pinballBpsSum += (meanPinball / Math.max(1e-6, prevClose)) * 10_000;

      // Naive zero-drift unconditional empirical return benchmark
      const rawSortedRets = [...localRets].sort((a, b) => a - b);
      const naivePairs: Array<[number, number]> = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95].map(tau => [
        tau,
        prevClose * Math.exp(quantile(rawSortedRets, tau)),
      ]);
      naiveCrpsSum += ((2 * computePinballLoss(actual, naivePairs)) / Math.max(1e-6, prevClose)) * 10_000;

      // Log score in % return space for scale invariance across BTC/SOL/altcoins
      const pctDist = predDist.map(p => ((p - prevClose) / prevClose) * 100);
      const actualPct = ((actual - prevClose) / prevClose) * 100;
      logScoreSum += computeEmpiricalLogScore(pctDist, actualPct);

      width80PctSum += ((q90 - q10) / Math.max(1e-6, prevClose)) * 100;
      sqErrSum += error * error;
      absErrSum += Math.abs(error);
      errSum += error;
      persAbsSum += Math.abs(actual - prevClose);
      persSqSum += (actual - prevClose) ** 2;
      if (in50) hit50++;
      if (in80) hit80++;
      if (in90) hit90++;

      historicalAudit.push({
        ts: barTimes[i],
        actual: Number(actual.toPrecision(7)),
        predictedMedian: Number(q50.toPrecision(7)),
        q10: Number(q10.toPrecision(7)),
        q25: Number(q25.toPrecision(7)),
        q75: Number(q75.toPrecision(7)),
        q90: Number(q90.toPrecision(7)),
        error: Number(error.toFixed(4)),
        inside50: in50,
        inside80: in80,
        inside90: in90,
        pitValue: Number(pit.toFixed(4)),
      });
    }

    const cnt = Math.max(1, historicalAudit.length);
    const crpsMean = Number((crpsSum / cnt).toFixed(2));
    const naiveCrpsMean = Number((naiveCrpsSum / cnt).toFixed(2));
    const pitCalibration = computePitBinStats(pitValues, 10);

    calibration = {
      sampleCount: historicalAudit.length,
      rmse: Number(Math.sqrt(sqErrSum / cnt).toPrecision(5)),
      mae: Number((absErrSum / cnt).toPrecision(5)),
      qlike: null,
      crps: crpsMean,
      pinballLossMean: Number((pinballBpsSum / cnt).toFixed(2)),
      logScore: Number((logScoreSum / cnt).toFixed(3)),
      meanIntervalWidth80: Number((width80PctSum / cnt).toFixed(3)),
      coverage50: Number((hit50 / cnt).toFixed(3)),
      coverage80: Number((hit80 / cnt).toFixed(3)),
      coverage90: Number((hit90 / cnt).toFixed(3)),
      meanError: Number((errSum / cnt).toPrecision(4)),
      naiveBenchmarks: {
        persistenceQlike: null,
        persistenceMae: Number((persAbsSum / cnt).toPrecision(5)),
        persistenceRmse: Number(Math.sqrt(persSqSum / cnt).toPrecision(5)),
        rolling24MeanQlike: null,
        rolling24MeanMae: null,
        rolling24MeanRmse: null,
        beatsPersistenceQlike: null,
        beatsRollingMeanQlike: null,
        qlikeSkillVsPersistencePct: null,
        naiveCrpsBps: naiveCrpsMean,
        beatsNaiveCrps: crpsMean < naiveCrpsMean,
      },
      horizonMetrics: [
        {
          horizon: 1,
          sampleCount: historicalAudit.length,
          effectiveNonOverlappingN: historicalAudit.length,
          qlike: null,
          persistenceQlike: null,
          beatsPersistence: crpsMean < naiveCrpsMean,
          mae: Number((absErrSum / cnt).toPrecision(5)),
          rmse: Number(Math.sqrt(sqErrSum / cnt).toPrecision(5)),
          coverage80: Number((hit80 / cnt).toFixed(3)),
          meanIntervalWidth80: Number((width80PctSum / cnt).toFixed(3)),
        },
      ],
      pitCalibration,
    };

    if (historicalAudit.length < 40) {
      qualificationStatus = 'INSUFFICIENT_DATA';
      qualificationReasonZh = `条件收益分布样本外窗口仅 ${historicalAudit.length} bars (< 40)，不具备统计评估意义。`;
      qualificationReasonEn = `Return distribution OOS sample (${historicalAudit.length} bars) < 40; insufficient for evaluation.`;
    } else {
      // Strictly capped at EXPERIMENTAL_RESEARCH: return direction quantiles never carry production alpha qualification
      qualificationStatus = 'EXPERIMENTAL_RESEARCH';
      qualificationReasonZh = `实验研究级条件分布展示（CRPS=${crpsMean} bps vs 无条件基线 ${naiveCrpsMean} bps, PIT χ²=${pitCalibration.chiSqStat}），用于观察波动率尺度化的不确定性区间，绝不构成方向 Alpha 或交易授权。`;
      qualificationReasonEn = `Experimental research display only (CRPS=${crpsMean} bps vs unconditional ${naiveCrpsMean} bps, PIT χ²=${pitCalibration.chiSqStat}); illustrates vol-scaled uncertainty, NOT directional alpha.`;
    }

    modelParameters = {
      cond_drift_bps: Number((drift * 10_000).toFixed(2)),
      har_step1_vol_pct: Number(Math.exp(harMedianLogPath[0]).toFixed(2)),
      z_skew_p90_p10: Number((quantile(zSamples, 0.90) + quantile(zSamples, 0.10)).toFixed(3)),
      z_kurtosis_iqr: Number((quantile(zSamples, 0.75) - quantile(zSamples, 0.25)).toFixed(3)),
    };
  }

  const trajKey = `${symbol}|${interval}|${modelId}`;
  const trajectories = trajectoryStore.get(trajKey) ?? [];
  const latestTraj = trajectories[trajectories.length - 1];
  const versionId = `${modelId}@${new Date(lastClosedBarTime).toISOString().slice(0, 16)}`;
  if (!latestTraj || latestTraj.anchorBarTime !== lastClosedBarTime || now - latestTraj.generatedAt >= 30_000) {
    trajectories.push({
      versionId,
      generatedAt: now,
      anchorBarTime: lastClosedBarTime,
      anchorValue: currentObservedValue,
      medianPath: fan.map(p => ({ step: p.step, ts: p.ts, value: p.q50 })),
      q10End: fan[fan.length - 1]?.q10 ?? currentObservedValue,
      q90End: fan[fan.length - 1]?.q90 ?? currentObservedValue,
    });
    if (trajectories.length > 10) trajectories.splice(0, trajectories.length - 10);
    trajectoryStore.set(trajKey, trajectories);
  }

  const response: ProbabilisticForecastResponse = {
    ts: now,
    status: 'LIVE',
    symbol,
    interval,
    horizonSteps,
    modelId,
    modelName:
      modelId === 'har_rv_v1'
        ? 'HAR-RV 波动率与风险事件预测 (Corsi 2009)'
        : 'HAR-RV 尺度条件收益分位分布 (实验研究)',
    modelVersion: modelId === 'har_rv_v1' ? 'har_rv_v1.3-logols-oos' : 'return_quantile_v1.1-harvol',
    targetKind: modelId === 'har_rv_v1' ? 'VOLATILITY_RISK' : 'RETURN_DISTRIBUTION',
    unit: modelId === 'har_rv_v1' ? 'annualized_vol_pct' : 'price_usdt',
    qualificationStatus,
    qualificationReasonZh,
    qualificationReasonEn,
    semanticGuardZh:
      modelId === 'har_rv_v1'
        ? '风险与波动率模型（非冻结）：预测未来已实现波动率分位区间与波动率/尾部风险概率，不是价格涨跌方向预测。'
        : '非生产收益分布研究模型：以 HAR-RV 条件波动率为尺度叠加经验标准化残差分位，不授权实盘下单，严格区别于冻结方向模型。',
    semanticGuardEn:
      modelId === 'har_rv_v1'
        ? 'Non-frozen Volatility & Risk Model: forecasts conditional realized volatility quantiles and stress probabilities — NOT a price direction forecast.'
        : 'Non-production Return Distribution Research Model: HAR-RV volatility scaling over empirical residual quantiles — advisory only, never authorizes execution.',
    nonProductionNotice: 'RESEARCH_NON_PRODUCTION · NO_EXECUTION_AUTHORITY',
    generatedAt: now,
    lastClosedBarTime,
    sampleBarsUsed: bars.length,
    currentObservedValue,
    currentPrice,
    modelParameters,
    observedHistory,
    fan,
    densitySlices,
    riskEvents,
    historicalAudit,
    calibration,
    trajectories,
    frozenModels: FROZEN_MODELS,
  };

  forecastCache.set(cacheKey, { ts: now, data: response });
  if (forecastCache.size > 80) {
    const oldest = forecastCache.keys().next().value;
    if (oldest) forecastCache.delete(oldest);
  }

  const latencyMs = Date.now() - t0;
  telemetryBus.recordFlow({
    edgeId: 'e_buffer_inference',
    kind: 'forecast_window_read',
    count: 1,
    latencyMs: 1.4,
    ok: true,
    symbol,
    detail: `${symbol} ${interval} 加载 ${bars.length} 根已收盘 K 线`,
  });
  telemetryBus.recordFlow({
    edgeId: 'e_feature_inference',
    kind: `${modelId}_fit`,
    count: 1,
    latencyMs,
    ok: true,
    symbol,
    detail: `${symbol} ${modelId} 推断完成 (${qualificationStatus}, R²=${fit.r2.toFixed(2)}, n=${historicalAudit.length})`,
  });
  telemetryBus.recordFlow({
    edgeId: 'e_inference_push',
    kind: 'probabilistic_forecast_emit',
    count: 1,
    latencyMs: 1.0,
    ok: true,
    symbol,
    detail: `推送 ${symbol} ${modelId} ${horizonSteps}-step 概率扇形与校准结果`,
  });

  return response;
}
