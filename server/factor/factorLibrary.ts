/**
 * Layer 1: Unified Financial Factor Library (`sigforge.factor_library.v1`).
 *
 * Single source of factor definitions, mathematical formulas, role classifications,
 * strict BAR_CLOSE causal computation, and PIT eligibility masking.
 * Consumes `config/research/unified_factor_research_contract.v1.json`.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { UnbalancedPanel } from '../data/historicalArchiveStore';
import {
  DEFAULT_RIDGE_LAMBDA,
  median,
  NUMERIC_EPS,
  quantileSorted,
  robustCrossSectionalZScore,
} from '../math/statsPrimitives';

/**
 * Exact O(L) typed-array sliding window median (binary search + Float64Array.copyWithin).
 * Bit-exact match to median() with zero heap allocations per bar (~300x faster on 4H panels).
 */
class RollingMedianWindow {
  private readonly buf: Float64Array;
  private len = 0;

  constructor(capacity: number) {
    this.buf = new Float64Array(Math.max(2, capacity));
  }

  public clear(): void {
    this.len = 0;
  }

  public add(v: number): void {
    let lo = 0;
    let hi = this.len;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (this.buf[mid] < v) lo = mid + 1;
      else hi = mid;
    }
    if (lo < this.len) {
      this.buf.copyWithin(lo + 1, lo, this.len);
    }
    this.buf[lo] = v;
    this.len++;
  }

  public remove(v: number): void {
    let lo = 0;
    let hi = this.len;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (this.buf[mid] < v) lo = mid + 1;
      else hi = mid;
    }
    if (lo < this.len && this.buf[lo] === v) {
      if (lo + 1 < this.len) {
        this.buf.copyWithin(lo, lo + 1, this.len);
      }
      this.len--;
    }
  }

  public median(): number {
    if (this.len === 0) return 0;
    const mid = this.len >>> 1;
    return (this.len & 1) === 1 ? this.buf[mid] : 0.5 * (this.buf[mid - 1] + this.buf[mid]);
  }
}

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export const FACTOR_CONTRACT_PATH = path.resolve(
  ROOT_DIR,
  'config/research/unified_factor_research_contract.v1.json',
);

export type FactorRole = 'ALPHA' | 'CONFIRMATION' | 'RISK_PENALTY' | 'HARD_GATE';
export type FactorDirection = 'long' | 'short';

export type PitTaxonomyStatus =
  | 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT'
  | 'CAUSAL_UNSUPERVISED_CLUSTER_PROXY'
  | 'MARKET_DATA_DERIVED';

export interface FactorSpec {
  id: string;
  version: string;
  name: string;
  family: string;
  role: FactorRole;
  direction: FactorDirection;
  formula: string;
  inputs: string[];
  lookbackDays: number;
  unit: string;
  availability: string;
  missingPolicy: string;
  economicRationale: string;
  failureConditions: string;
  pitTaxonomyStatus?: PitTaxonomyStatus;
}

export function getFactorPitTaxonomyStatus(factorId: string): PitTaxonomyStatus {
  if (factorId === 'F04_SECTOR_MOM_BREADTH') return 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT';
  if (factorId === 'F04B_CLUSTER_MOM_BREADTH') return 'CAUSAL_UNSUPERVISED_CLUSTER_PROXY';
  return 'MARKET_DATA_DERIVED';
}

export interface FactorResearchContractV1 {
  schemaVersion: string;
  version: string;
  declaredAt: string;
  studyId: string;
  authority: {
    canonicalHostKernel: string;
    standaloneExploratoryKernel: string;
    productionAuthority: string;
    crossLanguageTolerance: {
      continuousMaxAbsError: number;
      spearmanRankParityMin: number;
    };
  };
  dataUsageAndHoldoutGovernance: {
    checkedRegistry: string;
    historicalPriceAlreadyUsed: boolean;
    historicalPriceUsageRef: string;
    historicalFundingAlreadyUsed: boolean;
    historicalFundingUsageRef: string;
    holdoutClassification: string;
    prospectiveHoldoutLockStartUtc: string;
    prospectiveHoldoutStatus: string;
    preregisteredEvaluationSplit: {
      exploratoryTrainValidEndUtc: string;
      internalTemporalOosStartUtc: string;
      internalTemporalOosEndUtc: string;
      note: string;
    };
  };
  marketAndExecutionAlignment: {
    market: string;
    primaryTimeframes: string[];
    secondaryArchiveTimeframes: string[];
    deferredTimeframes: string[];
    availabilityRule: string;
    forwardReturnDefinition: string;
    delistingSettlementRule: string;
    minListingAgeDays: number;
    minMedianAdv14Usdt: number;
    maxZeroVolumeRatio14d: number;
    minCrossSectionSize: number;
    horizonsByTimeframe: Record<string, number[]>;
    primaryHorizonByTimeframe: Record<string, number>;
    annualization: {
      daysPerYear: number;
      icirMethod: string;
      roundTripCostBpsReference: number;
    };
  };
  preprocessingContract: {
    winsorization: { method: string; scaleFactor: number; zThreshold: number; constantVectorFallback: string };
    normalization: { primary: string; benchmark: string };
    matrixRegularization: { ridgeLambda: number; eigenvalueFloor: number; volFloor: number };
  };
  preregisteredAcceptanceGates: {
    singleFactor: {
      minAbsoluteRankIc: number;
      minHacTStat: number;
      maxBhFdrQValue: number;
      minQuantileMonotonicity: number;
      maxRedundancyAbsCorr: number;
      minOrthogonalIncrementalHacT: number;
      minPositiveYearShare: number;
    };
    trialAccounting: {
      distinguishRawVsEffectiveTrials: boolean;
      recordFailedAndBlockedRuns: boolean;
    };
  };
  factorCatalog: FactorSpec[];
}

export interface EligibilityOptions {
  minListingAgeDays?: number;
  minMedianAdv14Usdt?: number;
  maxZeroVolumeRatio14d?: number;
  excludeWorstAmihudPct?: number;
}

export interface ComputedFactorPanel {
  factorIds: string[];
  symbols: string[];
  timestamps: number[];
  /** eligibility[t][s] === true iff asset s passes all hard PIT liquidity/listing gates at bar t close */
  eligibility: boolean[][];
  /** values[factorId][t][s] = raw causal factor value or null (fail-closed) */
  values: Record<string, Array<Array<number | null>>>;
  /** Per-timestamp count of eligible assets */
  eligibleCounts: number[];
  /** Diagnostic summary of gate exclusions */
  gateStats: {
    totalAssetBarSlots: number;
    listedSlots: number;
    passedAllGatesSlots: number;
    rejectedListingAge: number;
    rejectedLiquidityAdv: number;
    rejectedZeroVolume: number;
    rejectedAmihudTail: number;
  };
}

const VOL_FLOOR = 0.005;
const EPS = 1e-8;

let cachedContract: FactorResearchContractV1 | null = null;
const factorPanelCache = new Map<string, ComputedFactorPanel>();

export function clearFactorPanelCache(): void {
  factorPanelCache.clear();
}

export function loadFactorResearchContract(): FactorResearchContractV1 {
  if (cachedContract) return cachedContract;
  const raw = fs.readFileSync(FACTOR_CONTRACT_PATH, 'utf-8');
  const parsed = JSON.parse(raw) as FactorResearchContractV1;
  parsed.factorCatalog = parsed.factorCatalog.map(f => ({
    ...f,
    pitTaxonomyStatus: f.pitTaxonomyStatus ?? getFactorPitTaxonomyStatus(f.id),
  }));
  cachedContract = parsed;
  return cachedContract;
}

export function getFactorSpecs(): FactorSpec[] {
  return loadFactorResearchContract().factorCatalog;
}

export function getFactorSpecById(factorId: string): FactorSpec | null {
  return getFactorSpecs().find(f => f.id === factorId) ?? null;
}

function allocMatrix(T: number, S: number): Array<Array<number | null>> {
  return Array.from({ length: T }, () => new Array<number | null>(S).fill(null));
}

/**
 * Simple deterministic complete-linkage correlation clustering into `targetK` clusters
 * using strictly prior log returns on [t - winBars, t - 1].
 */
function buildCausalCorrelationClusters(
  logRet: Array<Array<number | null>>,
  eligibleRow: boolean[],
  t: number,
  winBars: number,
  targetK = 5,
): number[] {
  const S = eligibleRow.length;
  const labels = new Array<number>(S).fill(-1);
  if (t < winBars) return labels;

  const activeSyms: number[] = [];
  const seriesBySym = new Map<number, Float64Array>();
  const minValid = Math.max(15, Math.floor(winBars * 0.8));

  for (let s = 0; s < S; s++) {
    if (!eligibleRow[s]) continue;
    const arr = new Float64Array(winBars);
    let validCnt = 0;
    for (let i = 0; i < winBars; i++) {
      const r = logRet[t - winBars + i][s];
      if (r !== null && Number.isFinite(r)) {
        arr[i] = r;
        validCnt++;
      } else {
        arr[i] = NaN;
      }
    }
    if (validCnt >= minValid) {
      activeSyms.push(s);
      seriesBySym.set(s, arr);
    }
  }

  const m = activeSyms.length;
  if (m < targetK + 2) return labels;

  // Compute Mantegna distance matrix d_ij = sqrt(2 * (1 - rho_ij)) with tight Float64 loop
  const dist = new Float64Array(m * m);
  for (let i = 0; i < m; i++) {
    const si = seriesBySym.get(activeSyms[i])!;
    for (let j = i + 1; j < m; j++) {
      const sj = seriesBySym.get(activeSyms[j])!;
      let n = 0;
      let sx = 0;
      let sy = 0;
      let sxx = 0;
      let syy = 0;
      let sxy = 0;
      for (let k = 0; k < winBars; k++) {
        const x = si[k];
        const y = sj[k];
        if (x === x && y === y) {
          n++;
          sx += x;
          sy += y;
          sxx += x * x;
          syy += y * y;
          sxy += x * y;
        }
      }
      let r: number | null = null;
      if (n >= 5) {
        const vx = sxx - (sx * sx) / n;
        const vy = syy - (sy * sy) / n;
        if (vx > NUMERIC_EPS && vy > NUMERIC_EPS) {
          r = Math.max(-1, Math.min(1, (sxy - (sx * sy) / n) / Math.sqrt(vx * vy)));
        }
      }
      const d = r !== null ? Math.sqrt(Math.max(0, 2 * (1 - r))) : Math.SQRT2;
      dist[i * m + j] = d;
      dist[j * m + i] = d;
    }
  }

  // Agglomerative complete-linkage clustering until targetK clusters remain
  const clusters: number[][] = Array.from({ length: m }, (_, i) => [i]);
  while (clusters.length > targetK) {
    let bestA = 0;
    let bestB = 1;
    let bestDist = Infinity;
    for (let a = 0; a < clusters.length; a++) {
      const ca = clusters[a];
      for (let b = a + 1; b < clusters.length; b++) {
        const cb = clusters[b];
        let maxD = 0;
        for (let ia = 0; ia < ca.length; ia++) {
          const rowOff = ca[ia] * m;
          for (let ib = 0; ib < cb.length; ib++) {
            const d = dist[rowOff + cb[ib]];
            if (d > maxD) maxD = d;
          }
        }
        if (maxD < bestDist) {
          bestDist = maxD;
          bestA = a;
          bestB = b;
        }
      }
    }
    clusters[bestA] = [...clusters[bestA], ...clusters[bestB]];
    clusters.splice(bestB, 1);
  }

  clusters.forEach((members, cid) => {
    for (const idx of members) {
      labels[activeSyms[idx]] = cid;
    }
  });
  return labels;
}

/**
 * Compute all declared factors and hard PIT eligibility mask on an unbalanced panel.
 * Strictly causal: factor[t] depends ONLY on bars with closeTime <= panel.closeTimes[t].
 * Uses O(1) prefix-sum sufficient statistics for rolling variance, downside semi-vol,
 * OLS trend slope/R^2, funding accumulation, and basis for ~10x faster 4H evaluation
 * while preserving bit-level causality and mathematical equivalence.
 */
export function computeFactorPanel(
  panel: UnbalancedPanel,
  options?: {
    factorIds?: string[];
    eligibility?: EligibilityOptions;
    cacheKey?: string;
  },
): ComputedFactorPanel {
  if (options?.cacheKey) {
    const cached = factorPanelCache.get(options.cacheKey);
    if (cached) return cached;
  }

  const contract = loadFactorResearchContract();
  const requestedIds = options?.factorIds ?? contract.factorCatalog.map(f => f.id);
  const want = new Set(requestedIds);

  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay; // 1 for 1d, 6 for 4h, 24 for 1h

  const minAgeMs = (options?.eligibility?.minListingAgeDays ?? contract.marketAndExecutionAlignment.minListingAgeDays) * 86_400_000;
  const minAdvUsdt = options?.eligibility?.minMedianAdv14Usdt ?? contract.marketAndExecutionAlignment.minMedianAdv14Usdt;
  const maxZeroVolRatio = options?.eligibility?.maxZeroVolumeRatio14d ?? contract.marketAndExecutionAlignment.maxZeroVolumeRatio14d;
  const excludeWorstAmihudPct = options?.eligibility?.excludeWorstAmihudPct ?? 0.10;

  // Pre-extract numeric arrays for fast cache-friendly scans
  const closes: Array<Array<number | null>> = allocMatrix(T, S);
  const logRet: Array<Array<number | null>> = allocMatrix(T, S);
  const qv: Array<Array<number | null>> = allocMatrix(T, S);
  const tbqv: Array<Array<number | null>> = allocMatrix(T, S);
  const volPositive: boolean[][] = Array.from({ length: T }, () => new Array<boolean>(S).fill(false));

  for (let s = 0; s < S; s++) {
    const sym = panel.symbols[s];
    const bars = panel.barsBySymbol[sym];
    let prevClose: number | null = null;
    for (let t = 0; t < T; t++) {
      const b = bars[t];
      if (!b || b.close <= 0) {
        prevClose = null;
        continue;
      }
      closes[t][s] = b.close;
      qv[t][s] = Number.isFinite(b.quoteVolume) ? b.quoteVolume : 0;
      tbqv[t][s] = typeof b.takerBuyQuoteVolume === 'number' && Number.isFinite(b.takerBuyQuoteVolume) ? b.takerBuyQuoteVolume : null;
      volPositive[t][s] = b.volume > 0 && b.quoteVolume > 0;
      if (prevClose !== null && prevClose > 0) {
        logRet[t][s] = Math.log(b.close / prevClose);
      }
      prevClose = b.close;
    }
  }

  // Step 1: Hard PIT Eligibility Mask & E05_LIQ_IMPACT_GATE (prefix sums for zeroVol/totalCnt/Amihud)
  const eligibility: boolean[][] = Array.from({ length: T }, () => new Array<boolean>(S).fill(false));
  const amihud14: Array<Array<number | null>> = allocMatrix(T, S);
  const eligibleCounts = new Array<number>(T).fill(0);
  const gateStats = {
    totalAssetBarSlots: T * S,
    listedSlots: 0,
    passedAllGatesSlots: 0,
    rejectedListingAge: 0,
    rejectedLiquidityAdv: 0,
    rejectedZeroVolume: 0,
    rejectedAmihudTail: 0,
  };

  const L14 = 14 * B;
  // Precompute per-symbol prefix arrays & bit-exact rolling 14d median ADV
  const prefListed = Array.from({ length: S }, () => new Int32Array(T + 1));
  const prefZero = Array.from({ length: S }, () => new Int32Array(T + 1));
  const prefAmiSum = Array.from({ length: S }, () => new Float64Array(T + 1));
  const prefAmiCnt = Array.from({ length: S }, () => new Int32Array(T + 1));
  const medAdv14 = Array.from({ length: S }, () => new Float64Array(T));
  const advWin = new RollingMedianWindow(L14 + 2);

  for (let s = 0; s < S; s++) {
    const pL = prefListed[s];
    const pZ = prefZero[s];
    const pAS = prefAmiSum[s];
    const pAC = prefAmiCnt[s];
    const mAdv = medAdv14[s];
    advWin.clear();
    for (let t = 0; t < T; t++) {
      const hasClose = closes[t][s] !== null;
      pL[t + 1] = pL[t] + (hasClose ? 1 : 0);
      pZ[t + 1] = pZ[t] + (hasClose && !volPositive[t][s] ? 1 : 0);
      let aAdd = 0;
      let acAdd = 0;
      if (hasClose && volPositive[t][s]) {
        const qVal = qv[t][s]! * B;
        advWin.add(qVal);
        const r = logRet[t][s];
        if (r !== null) {
          aAdd = Math.abs(r) / (qVal + EPS);
          acAdd = 1;
        }
      }
      if (t >= L14) {
        const oldIdx = t - L14;
        if (closes[oldIdx][s] !== null && volPositive[oldIdx][s]) {
          advWin.remove(qv[oldIdx][s]! * B);
        }
      }
      mAdv[t] = advWin.median();
      pAS[t + 1] = pAS[t] + aAdd;
      pAC[t + 1] = pAC[t] + acAdd;
    }
  }

  for (let t = 0; t < T; t++) {
    const ct = panel.closeTimes[t];
    const prelimPass: number[] = [];
    const amihudVals: number[] = [];
    const start = Math.max(0, t - L14 + 1);
    const minTotal14 = Math.max(5, Math.floor(L14 * 0.85));

    for (let s = 0; s < S; s++) {
      if (closes[t][s] === null) continue;
      gateStats.listedSlots++;

      const sym = panel.symbols[s];
      const onboardMs = panel.onboardMsBySymbol[sym] ?? 0;
      if (ct - onboardMs < minAgeMs) {
        gateStats.rejectedListingAge++;
        continue;
      }

      if (!volPositive[t][s]) {
        gateStats.rejectedZeroVolume++;
        continue;
      }

      const totalCnt = prefListed[s][t + 1] - prefListed[s][start];
      if (totalCnt < minTotal14) continue;
      const zeroCnt = prefZero[s][t + 1] - prefZero[s][start];
      if (zeroCnt / totalCnt > maxZeroVolRatio) {
        gateStats.rejectedZeroVolume++;
        continue;
      }

      const medAdv = medAdv14[s][t];
      if (!Number.isFinite(medAdv) || medAdv < minAdvUsdt) {
        gateStats.rejectedLiquidityAdv++;
        continue;
      }

      const amCnt = prefAmiCnt[s][t + 1] - prefAmiCnt[s][start];
      const am = amCnt > 0 ? (prefAmiSum[s][t + 1] - prefAmiSum[s][start]) / amCnt : null;
      amihud14[t][s] = am;
      prelimPass.push(s);
      if (am !== null && Number.isFinite(am)) amihudVals.push(am);
    }

    // Exclude worst Amihud illiquidity tail (top 10%)
    let amihudCutoff = Infinity;
    if (excludeWorstAmihudPct > 0 && amihudVals.length >= 10) {
      const sortedAm = amihudVals.slice().sort((a, b) => a - b);
      amihudCutoff = quantileSorted(sortedAm, 1 - excludeWorstAmihudPct);
    }
    let cnt = 0;
    for (const s of prelimPass) {
      const am = amihud14[t][s];
      if (am !== null && am > amihudCutoff) {
        gateStats.rejectedAmihudTail++;
        continue;
      }
      eligibility[t][s] = true;
      cnt++;
      gateStats.passedAllGatesSlots++;
    }
    eligibleCounts[t] = cnt;
  }

  // Precompute reusable intermediates needed across multiple factors
  const L5 = 5 * B;
  const L7 = 7 * B;
  const L10 = 10 * B;
  const L14bars = 14 * B;
  const L20 = 20 * B;
  const L30 = 30 * B;
  const L60 = 60 * B;
  const L90 = 90 * B;

  const volAdj7: Array<Array<number | null>> = allocMatrix(T, S);
  const volAdj14: Array<Array<number | null>> = allocMatrix(T, S);
  const volAdj30: Array<Array<number | null>> = allocMatrix(T, S);
  const ema20: Array<Array<number | null>> = allocMatrix(T, S);

  const needVolAdj7 = want.has('F02_MOM_ACCEL');
  const needVolAdj14 = want.has('F04_SECTOR_MOM_BREADTH') || want.has('F04B_CLUSTER_MOM_BREADTH');
  const needVolAdj30 = want.has('F02_MOM_ACCEL');
  const needEma20 = want.has('F04_SECTOR_MOM_BREADTH') || want.has('F04B_CLUSTER_MOM_BREADTH');

  if (needEma20) {
    const alpha = 2 / (L20 + 1);
    for (let s = 0; s < S; s++) {
      let cur: number | null = null;
      for (let t = 0; t < T; t++) {
        const c = closes[t][s];
        if (c === null) {
          cur = null;
          continue;
        }
        cur = cur === null ? c : alpha * c + (1 - alpha) * cur;
        ema20[t][s] = cur;
      }
    }
  }

  // Output map
  const values: Record<string, Array<Array<number | null>>> = {};
  for (const id of requestedIds) values[id] = allocMatrix(T, S);

  // Fill E05_LIQ_IMPACT_GATE
  if (want.has('E05_LIQ_IMPACT_GATE')) {
    for (let t = 0; t < T; t++) {
      for (let s = 0; s < S; s++) {
        if (!eligibility[t][s]) continue;
        const am = amihud14[t][s];
        if (am !== null && Number.isFinite(am)) {
          values.E05_LIQ_IMPACT_GATE[t][s] = -Math.log(am + 1e-12);
        }
      }
    }
  }

  // Single-asset time-series factors using O(1) prefix-sum sufficient statistics
  const btcIdx = panel.symbols.indexOf('BTCUSDT');

  const f06RelVolSigned = want.has('F06_VOL_CONFIRM') ? allocMatrix(T, S) : null;
  const f06UpVolShare = want.has('F06_VOL_CONFIRM') ? allocMatrix(T, S) : null;
  const f07SlopeR2 = want.has('F07_TREND_QUALITY') ? allocMatrix(T, S) : null;
  const f07SignedEr = want.has('F07_TREND_QUALITY') ? allocMatrix(T, S) : null;
  const f08VolRatio = want.has('F08_VOL_STABILITY_RISK') ? allocMatrix(T, S) : null;
  const f08DownVol = want.has('F08_VOL_STABILITY_RISK') ? allocMatrix(T, S) : null;
  const f08VoV = want.has('F08_VOL_STABILITY_RISK') ? allocMatrix(T, S) : null;

  // Reusable per-symbol prefix arrays (allocated once, overwritten per symbol)
  const pRetCnt = new Int32Array(T + 1);
  const pRetSum = new Float64Array(T + 1);
  const pRetSq = new Float64Array(T + 1);
  const pAbsRet = new Float64Array(T + 1);
  const pDownSq = new Float64Array(T + 1);

  const pQvCnt = new Int32Array(T + 1);
  const pQvSum = new Float64Array(T + 1);
  const pUpQv = new Float64Array(T + 1);
  const pTotQv = new Float64Array(T + 1);
  const pUpCnt = new Int32Array(T + 1);

  const pLogCCnt = new Int32Array(T + 1);
  const pLogCSum = new Float64Array(T + 1);
  const pLogCSq = new Float64Array(T + 1);
  const pTSum = new Float64Array(T + 1);
  const pTSq = new Float64Array(T + 1);
  const pTLogC = new Float64Array(T + 1);

  const pV7Cnt = new Int32Array(T + 1);
  const pV7Sum = new Float64Array(T + 1);
  const pV7Sq = new Float64Array(T + 1);

  const pFundSum = new Float64Array(T + 1);
  const pFundObs = new Int32Array(T + 1);
  const pFundExp = new Int32Array(T + 1);

  const pBasisSum = new Float64Array(T + 1);
  const pBasisCnt = new Int32Array(T + 1);

  const rollingVolO1 = (t: number, win: number): number | null => {
    if (t < win) return null;
    const lo = t - win + 1;
    const n = pRetCnt[t + 1] - pRetCnt[lo];
    if (n < Math.max(4, Math.floor(win * 0.9))) return null;
    const s1 = pRetSum[t + 1] - pRetSum[lo];
    const s2 = pRetSq[t + 1] - pRetSq[lo];
    const variance = Math.max(0, (s2 - (s1 * s1) / n) / (n - 1));
    const sd = Math.sqrt(variance);
    return Number.isFinite(sd) ? sd : null;
  };

  const qv30Win = new RollingMedianWindow(L30 + 2);
  const medQv30Arr = new Float64Array(T);

  for (let s = 0; s < S; s++) {
    const sym = panel.symbols[s];
    const fundArr = panel.fundingBySymbol[sym];
    const markArr = panel.markCloseBySymbol[sym];
    const indexArr = panel.indexCloseBySymbol[sym];

    // Build all O(1) prefix arrays & bit-exact rolling 30d median quote volume for symbol s
    qv30Win.clear();
    for (let t = 0; t < T; t++) {
      const r = logRet[t][s];
      const hasR = r !== null && Number.isFinite(r);
      pRetCnt[t + 1] = pRetCnt[t] + (hasR ? 1 : 0);
      pRetSum[t + 1] = pRetSum[t] + (hasR ? r! : 0);
      pRetSq[t + 1] = pRetSq[t] + (hasR ? r! * r! : 0);
      pAbsRet[t + 1] = pAbsRet[t] + (hasR ? Math.abs(r!) : 0);
      pDownSq[t + 1] = pDownSq[t] + (hasR && r! < 0 ? r! * r! : 0);

      const q = qv[t][s];
      const hasQ = q !== null && q > 0;
      if (hasQ) qv30Win.add(q!);
      if (t >= L30) {
        const oldQ = qv[t - L30][s];
        if (oldQ !== null && oldQ > 0) qv30Win.remove(oldQ);
      }
      medQv30Arr[t] = qv30Win.median();
      pQvCnt[t + 1] = pQvCnt[t] + (hasQ ? 1 : 0);
      pQvSum[t + 1] = pQvSum[t] + (hasQ ? q! : 0);
      const hasQR = hasQ && hasR;
      pTotQv[t + 1] = pTotQv[t] + (hasQR ? q! : 0);
      pUpQv[t + 1] = pUpQv[t] + (hasQR && r! > 0 ? q! : 0);
      pUpCnt[t + 1] = pUpCnt[t] + (hasQR ? 1 : 0);

      const c = closes[t][s];
      const hasC = c !== null && c > 0;
      const lc = hasC ? Math.log(c!) : 0;
      pLogCCnt[t + 1] = pLogCCnt[t] + (hasC ? 1 : 0);
      pLogCSum[t + 1] = pLogCSum[t] + lc;
      pLogCSq[t + 1] = pLogCSq[t] + lc * lc;
      pTSum[t + 1] = pTSum[t] + (hasC ? t : 0);
      pTSq[t + 1] = pTSq[t] + (hasC ? t * t : 0);
      pTLogC[t + 1] = pTLogC[t] + (hasC ? t * lc : 0);

      const f = fundArr ? fundArr[t] : null;
      pFundSum[t + 1] = pFundSum[t] + (f ? f.sum : 0);
      pFundObs[t + 1] = pFundObs[t] + (f ? f.count : 0);
      pFundExp[t + 1] = pFundExp[t] + (f ? f.expectedCount : 0);

      const mk = markArr ? markArr[t] : null;
      const ix = indexArr ? indexArr[t] : null;
      const hasB = mk !== null && ix !== null && ix > 0;
      pBasisSum[t + 1] = pBasisSum[t] + (hasB ? (mk! - ix!) / ix! : 0);
      pBasisCnt[t + 1] = pBasisCnt[t] + (hasB ? 1 : 0);
    }

    // E01 EMA state
    let emaImb: number | null = null;
    const alphaE01 = 2 / (L5 + 1);
    let e01ValidBars = 0;

    // Reset v7 prefix arrays
    pV7Cnt[0] = 0;
    pV7Sum[0] = 0;
    pV7Sq[0] = 0;

    for (let t = 0; t < T; t++) {
      const c = closes[t][s];
      // Update E01 EMA strictly causally whenever bar exists
      if (want.has('E01_BAR_CVD_FLOW')) {
        const q = qv[t][s];
        const tb = tbqv[t][s];
        if (c !== null && q !== null && q > 0 && tb !== null && Number.isFinite(tb)) {
          const imb = Math.max(-1, Math.min(1, (2 * tb - q) / (q + EPS)));
          emaImb = emaImb === null ? imb : alphaE01 * imb + (1 - alphaE01) * emaImb;
          e01ValidBars++;
          if (eligibility[t][s] && e01ValidBars >= L5) {
            values.E01_BAR_CVD_FLOW[t][s] = emaImb;
          }
        } else {
          emaImb = null;
          e01ValidBars = 0;
        }
      }

      // Always maintain v7 prefix sums for F08 VoV (matching previous behavior where only eligible bars populate v7)
      let v7ForPrefix: number | null = null;
      const isElig = c !== null && eligibility[t][s];
      if (isElig && f08VolRatio && f08DownVol && f08VoV) {
        v7ForPrefix = rollingVolO1(t, L7);
      }
      pV7Cnt[t + 1] = pV7Cnt[t] + (v7ForPrefix !== null ? 1 : 0);
      pV7Sum[t + 1] = pV7Sum[t] + (v7ForPrefix ?? 0);
      pV7Sq[t + 1] = pV7Sq[t] + (v7ForPrefix !== null ? v7ForPrefix * v7ForPrefix : 0);

      if (!isElig) continue;

      const sd20 = t >= L20 ? rollingVolO1(t, L20) : null;

      // F01_MOM_VOLADJ (5d with 1d skip) & F01B_MOM_VOLADJ_5D_RAW (no skip)
      if ((want.has('F01_MOM_VOLADJ') || want.has('F01B_MOM_VOLADJ_5D_RAW')) && sd20 !== null) {
        if (want.has('F01_MOM_VOLADJ')) {
          const cSkip = closes[t - B][s];
          const cPrev = closes[t - L5][s];
          if (cSkip !== null && cPrev !== null && cPrev > 0) {
            const denom = Math.max(sd20 * Math.sqrt(Math.max(1, L5 - B)), VOL_FLOOR);
            values.F01_MOM_VOLADJ[t][s] = Math.log(cSkip / cPrev) / denom;
          }
        }
        if (want.has('F01B_MOM_VOLADJ_5D_RAW')) {
          const cPrev = closes[t - L5][s];
          if (cPrev !== null && cPrev > 0) {
            const denom = Math.max(sd20 * Math.sqrt(L5), VOL_FLOOR);
            values.F01B_MOM_VOLADJ_5D_RAW[t][s] = Math.log(c! / cPrev) / denom;
          }
        }
      }

      // Vol-adjusted 7d / 14d / 30d intermediates
      if (needVolAdj7 && sd20 !== null) {
        const c7 = closes[t - L7][s];
        if (c7 !== null && c7 > 0) {
          volAdj7[t][s] = Math.log(c! / c7) / Math.max(sd20 * Math.sqrt(L7), VOL_FLOOR);
        }
      }
      if (needVolAdj14 && sd20 !== null) {
        const c14 = closes[t - L14bars][s];
        if (c14 !== null && c14 > 0) {
          volAdj14[t][s] = Math.log(c! / c14) / Math.max(sd20 * Math.sqrt(L14bars), VOL_FLOOR);
        }
      }
      if (needVolAdj30 && t >= L30) {
        const c30 = closes[t - L30][s];
        const sd30 = rollingVolO1(t, L30);
        if (c30 !== null && c30 > 0 && sd30 !== null) {
          volAdj30[t][s] = Math.log(c! / c30) / Math.max(sd30 * Math.sqrt(L30), VOL_FLOOR);
        }
      }

      // ORIG_F03_RS_VS_BTC (naive benchmark subtraction degeneracy control)
      if (want.has('ORIG_F03_RS_VS_BTC') && btcIdx >= 0 && t >= L30) {
        const c30 = closes[t - L30][s];
        const btcNow = closes[t][btcIdx];
        const btc30 = closes[t - L30][btcIdx];
        if (c30 !== null && c30 > 0 && btcNow !== null && btc30 !== null && btc30 > 0) {
          values.ORIG_F03_RS_VS_BTC[t][s] = Math.log(c! / c30) - Math.log(btcNow / btc30);
        }
      }

      // F05_MOM_3M_TREND (90d return with 7d skip / 60d vol)
      if (want.has('F05_MOM_3M_TREND') && t >= L90) {
        const cSkip = closes[t - L7][s];
        const c90 = closes[t - L90][s];
        const sd60 = rollingVolO1(t, L60);
        if (cSkip !== null && c90 !== null && c90 > 0 && sd60 !== null) {
          const denom = Math.max(sd60 * Math.sqrt(Math.max(1, L90 - L7)), VOL_FLOOR);
          values.F05_MOM_3M_TREND[t][s] = Math.log(cSkip / c90) / denom;
        }
      }

      // F06_VOL_CONFIRM intermediates
      if (f06RelVolSigned && f06UpVolShare && t >= L30) {
        const c5 = closes[t - L5][s];
        if (c5 !== null && c5 > 0) {
          const n5 = pQvCnt[t + 1] - pQvCnt[t - L5 + 1];
          const n30 = pQvCnt[t + 1] - pQvCnt[t - L30 + 1];
          if (n5 >= Math.max(2, Math.floor(L5 * 0.8)) && n30 >= Math.max(10, Math.floor(L30 * 0.85))) {
            const meanQv5 = (pQvSum[t + 1] - pQvSum[t - L5 + 1]) / n5;
            const relVol = Math.log(meanQv5 / (medQv30Arr[t] + EPS));
            const r5 = Math.log(c! / c5);
            const sgn = r5 > 0 ? 1 : r5 < 0 ? -1 : 0;
            f06RelVolSigned[t][s] = Math.tanh(relVol) * sgn;
          }
          const cnt10 = pUpCnt[t + 1] - pUpCnt[t - L10 + 1];
          const totQv10 = pTotQv[t + 1] - pTotQv[t - L10 + 1];
          if (cnt10 >= Math.max(4, Math.floor(L10 * 0.8)) && totQv10 > 0) {
            f06UpVolShare[t][s] = (pUpQv[t + 1] - pUpQv[t - L10 + 1]) / totQv10 - 0.5;
          }
        }
      }

      // F07_TREND_QUALITY intermediates via exact O(1) prefix sums (invariant to shifting x by t0)
      if (f07SlopeR2 && f07SignedEr && t >= L30) {
        const lo = t - L30 + 1;
        const n = pLogCCnt[t + 1] - pLogCCnt[lo];
        if (n >= Math.max(10, Math.floor(L30 * 0.9))) {
          const sx = pTSum[t + 1] - pTSum[lo];
          const sxxRaw = pTSq[t + 1] - pTSq[lo];
          const sy = pLogCSum[t + 1] - pLogCSum[lo];
          const syyRaw = pLogCSq[t + 1] - pLogCSq[lo];
          const sxyRaw = pTLogC[t + 1] - pTLogC[lo];

          const sxx = sxxRaw - (sx * sx) / n;
          const syy = Math.max(0, syyRaw - (sy * sy) / n);
          const sxy = sxyRaw - (sx * sy) / n;

          if (sxx > NUMERIC_EPS) {
            const slope = sxy / sxx;
            const r2 = syy > NUMERIC_EPS ? Math.max(0, Math.min(1, (sxy * sxy) / (sxx * syy))) : 0;
            const sd30 = rollingVolO1(t, L30);
            if (sd30 !== null) {
              f07SlopeR2[t][s] = (slope / Math.max(sd30, VOL_FLOOR)) * r2;
            }
            // Find first valid close in [lo, t] (usually closes[lo][s] directly in O(1))
            let firstC = closes[lo][s];
            if (firstC === null) {
              for (let k = lo + 1; k <= t; k++) {
                if (closes[k][s] !== null) {
                  firstC = closes[k][s];
                  break;
                }
              }
            }
            const netMove = firstC !== null && firstC > 0 ? Math.abs(Math.log(c! / firstC)) : 0;
            const absRetSum = pAbsRet[t + 1] - pAbsRet[lo];
            const er = absRetSum > EPS ? Math.min(1, netMove / absRetSum) : 0;
            const sgn = slope > 0 ? 1 : slope < 0 ? -1 : 0;
            f07SignedEr[t][s] = sgn * er;
          }
        }
      }

      // F08_VOL_STABILITY_RISK intermediates via exact O(1) prefix sums
      if (f08VolRatio && f08DownVol && f08VoV && t >= L60 && v7ForPrefix !== null) {
        const v60 = rollingVolO1(t, L60);
        if (v60 !== null) {
          f08VolRatio[t][s] = Math.log(Math.max(v7ForPrefix, VOL_FLOOR) / Math.max(v60, VOL_FLOOR));
        }
        const lo30 = t - L30 + 1;
        const downCnt = pRetCnt[t + 1] - pRetCnt[lo30];
        if (downCnt >= Math.max(10, Math.floor(L30 * 0.9))) {
          f08DownVol[t][s] = Math.sqrt((pDownSq[t + 1] - pDownSq[lo30]) / downCnt);
        }
        const v7n = pV7Cnt[t + 1] - pV7Cnt[lo30];
        if (v7n >= Math.max(10, Math.floor(L30 * 0.8))) {
          const vs1 = pV7Sum[t + 1] - pV7Sum[lo30];
          const vs2 = pV7Sq[t + 1] - pV7Sq[lo30];
          const vov = Math.sqrt(Math.max(0, (vs2 - (vs1 * vs1) / v7n) / (v7n - 1)));
          if (Number.isFinite(vov)) f08VoV[t][s] = vov;
        }
      }

      // E02_FUNDING_CROWDING via exact O(1) prefix sums (strictly fail-closed if settlement coverage < 80%)
      if (want.has('E02_FUNDING_CROWDING') && t >= L7 && fundArr) {
        const lo7 = t - L7 + 1;
        const sum = pFundSum[t + 1] - pFundSum[lo7];
        const observedSettlements = pFundObs[t + 1] - pFundObs[lo7];
        const expectedSettlements = pFundExp[t + 1] - pFundExp[lo7];
        const baselineExpected = 7 * 3;
        const denom = Math.max(baselineExpected, expectedSettlements);
        const settleCov = denom > 0 ? observedSettlements / denom : 0;
        if (observedSettlements >= Math.ceil(baselineExpected * 0.8) && settleCov >= 0.8) {
          values.E02_FUNDING_CROWDING[t][s] = sum;
        }
      }

      // E03_BASIS_TERM via exact O(1) prefix sums
      if (want.has('E03_BASIS_TERM') && t >= L7 && markArr && indexArr) {
        const lo7 = t - L7 + 1;
        const cnt = pBasisCnt[t + 1] - pBasisCnt[lo7];
        if (cnt >= Math.max(4, Math.floor(L7 * 0.8))) {
          values.E03_BASIS_TERM[t][s] = (pBasisSum[t + 1] - pBasisSum[lo7]) / cnt;
        }
      }
    }
  }

  // Step 2: Cross-sectional composite assembly for F02, F06, F07, F08
  for (let t = 0; t < T; t++) {
    if (want.has('F02_MOM_ACCEL')) {
      const z7 = robustCrossSectionalZScore(volAdj7[t]);
      const z30 = robustCrossSectionalZScore(volAdj30[t]);
      for (let s = 0; s < S; s++) {
        if (z7[s] !== null && z30[s] !== null) {
          values.F02_MOM_ACCEL[t][s] = Math.max(-3, Math.min(3, z7[s]! - z30[s]!));
        }
      }
    }

    if (want.has('F06_VOL_CONFIRM') && f06RelVolSigned && f06UpVolShare) {
      const zUp = robustCrossSectionalZScore(f06UpVolShare[t]);
      for (let s = 0; s < S; s++) {
        const rv = f06RelVolSigned[t][s];
        const zu = zUp[s];
        if (rv !== null && zu !== null) {
          values.F06_VOL_CONFIRM[t][s] = 0.5 * rv + 0.5 * zu;
        }
      }
    }

    if (want.has('F07_TREND_QUALITY') && f07SlopeR2 && f07SignedEr) {
      const zSr = robustCrossSectionalZScore(f07SlopeR2[t]);
      const zEr = robustCrossSectionalZScore(f07SignedEr[t]);
      for (let s = 0; s < S; s++) {
        if (zSr[s] !== null && zEr[s] !== null) {
          values.F07_TREND_QUALITY[t][s] = 0.5 * zSr[s]! + 0.5 * zEr[s]!;
        }
      }
    }

    if (want.has('F08_VOL_STABILITY_RISK') && f08VolRatio && f08DownVol && f08VoV) {
      const zVr = robustCrossSectionalZScore(f08VolRatio[t]);
      const zDv = robustCrossSectionalZScore(f08DownVol[t]);
      const zVv = robustCrossSectionalZScore(f08VoV[t]);
      for (let s = 0; s < S; s++) {
        if (zVr[s] !== null && zDv[s] !== null && zVv[s] !== null) {
          values.F08_VOL_STABILITY_RISK[t][s] = (zVr[s]! + zDv[s]! + zVv[s]!) / 3;
        }
      }
    }
  }

  // Step 3: Strictly Causal One-Step-Ahead Residual Momentum (F03_RESID_MOM_1M)
  // Avoids in-sample OLS residual zero-sum degeneracy AND contemporaneous lookahead!
  if (want.has('F03_RESID_MOM_1M') && btcIdx >= 0) {
    // Compute per-bar equal-weighted ex-BTC sum & count for O(1) leave-one-out market return
    const exBtcSum = new Float64Array(T);
    const exBtcCnt = new Int32Array(T);
    for (let t = 0; t < T; t++) {
      let sum = 0;
      let cnt = 0;
      for (let s = 0; s < S; s++) {
        if (s === btcIdx || !eligibility[t][s]) continue;
        const r = logRet[t][s];
        if (r !== null && Number.isFinite(r)) {
          sum += r;
          cnt++;
        }
      }
      exBtcSum[t] = sum;
      exBtcCnt[t] = cnt;
    }

    // One-step-ahead causal beta-hedged excess returns e[t][s] = r[t][s] - beta_hat(t-1)' * f[t]
    const residArr = new Float64Array(T);
    const residValid = new Uint8Array(T);
    const pResCnt = new Int32Array(T + 1);
    const pResSum = new Float64Array(T + 1);
    const pResSq = new Float64Array(T + 1);
    const fitStep = Math.max(1, B); // Re-estimate causal betas once per day on strictly prior 60d window
    const minFitObs = Math.max(30, Math.floor(L60 * 0.75));
    const evalLen = Math.max(5, L30 - B);
    const minEvalObs = Math.max(10, Math.floor(evalLen * 0.85));
    const lam = DEFAULT_RIDGE_LAMBDA;

    for (let s = 0; s < S; s++) {
      residArr.fill(0);
      residValid.fill(0);
      let curBetaBtc = s === btcIdx ? 0 : 1.0;
      let curBetaMkt = 0.0;
      let hasValidBeta = false;
      const isBtc = s === btcIdx;

      for (let t = L60; t < T; t++) {
        // Re-fit causal beta strictly on [t - L60, t - 1] via exact Ridge normal equations
        if (t % fitStep === 0 || !hasValidBeta) {
          let nObs = 0;
          let sx1 = 0;
          let sx2 = 0;
          let sy = 0;
          let s11 = 0;
          let s12 = 0;
          let s22 = 0;
          let s1y = 0;
          let s2y = 0;

          for (let k = t - L60; k < t; k++) {
            const ri = logRet[k][s];
            const rBtc = logRet[k][btcIdx];
            if (ri === null || rBtc === null) continue;
            let cnt = exBtcCnt[k];
            let sum = exBtcSum[k];
            if (!isBtc && eligibility[k][s]) {
              sum -= ri;
              cnt -= 1;
            }
            if (cnt < 3) continue;
            const rAltSpread = sum / cnt - rBtc;
            nObs++;
            sy += ri;
            if (isBtc) {
              sx1 += rAltSpread;
              s11 += rAltSpread * rAltSpread;
              s1y += rAltSpread * ri;
            } else {
              sx1 += rBtc;
              sx2 += rAltSpread;
              s11 += rBtc * rBtc;
              s12 += rBtc * rAltSpread;
              s22 += rAltSpread * rAltSpread;
              s1y += rBtc * ri;
              s2y += rAltSpread * ri;
            }
          }

          if (nObs >= minFitObs) {
            if (isBtc) {
              // 2x2 normal system: [n, sx1; sx1, s11 + lam] * [a, b1] = [sy, s1y + lam*0]
              const a00 = nObs;
              const a01 = sx1;
              const a11 = s11 + lam;
              const det = a00 * a11 - a01 * a01;
              if (Math.abs(det) > NUMERIC_EPS) {
                const b1 = (a00 * s1y - a01 * sy) / det;
                if (Number.isFinite(b1)) {
                  curBetaBtc = 0;
                  curBetaMkt = Math.max(-2, Math.min(2, b1));
                  hasValidBeta = true;
                }
              }
            } else {
              // Exact 3x3 normal system matching ridgeOlsFit(X, y, { lambda: lam, includeIntercept: true, betaPrior: [1, 0] })
              // Eliminate intercept a = (sy - sx1*b1 - sx2*b2) / nObs -> exact centered 2x2 system:
              const invN = 1 / nObs;
              const c11 = s11 - sx1 * sx1 * invN + lam;
              const c12 = s12 - sx1 * sx2 * invN;
              const c22 = s22 - sx2 * sx2 * invN + lam;
              const rhs1 = s1y - sx1 * sy * invN + lam * 1.0; // prior beta1 = 1
              const rhs2 = s2y - sx2 * sy * invN; // prior beta2 = 0
              const det = c11 * c22 - c12 * c12;
              if (Math.abs(det) > NUMERIC_EPS) {
                const b1 = (c22 * rhs1 - c12 * rhs2) / det;
                const b2 = (-c12 * rhs1 + c11 * rhs2) / det;
                if (Number.isFinite(b1) && Number.isFinite(b2)) {
                  curBetaBtc = Math.max(-2, Math.min(3.5, b1));
                  curBetaMkt = Math.max(-2, Math.min(2.5, b2));
                  hasValidBeta = true;
                }
              }
            }
          }
        }

        if (!hasValidBeta) continue;
        const ri = logRet[t][s];
        const rBtc = logRet[t][btcIdx];
        if (ri === null || rBtc === null) continue;
        let cnt = exBtcCnt[t];
        let sum = exBtcSum[t];
        if (!isBtc && eligibility[t][s]) {
          sum -= ri;
          cnt -= 1;
        }
        if (cnt < 3) continue;
        const rAltSpread = sum / cnt - rBtc;
        const factorPred = isBtc ? curBetaMkt * rAltSpread : curBetaBtc * rBtc + curBetaMkt * rAltSpread;
        const e = ri - factorPred;
        if (Number.isFinite(e)) {
          residArr[t] = e;
          residValid[t] = 1;
        }
      }

      // Build exact O(1) prefix sums over residuals for [t - L30 + 1, t - B]
      pResCnt[0] = 0;
      pResSum[0] = 0;
      pResSq[0] = 0;
      for (let t = 0; t < T; t++) {
        if (residValid[t]) {
          const e = residArr[t];
          pResCnt[t + 1] = pResCnt[t] + 1;
          pResSum[t + 1] = pResSum[t] + e;
          pResSq[t + 1] = pResSq[t] + e * e;
        } else {
          pResCnt[t + 1] = pResCnt[t];
          pResSum[t + 1] = pResSum[t];
          pResSq[t + 1] = pResSq[t];
        }
      }

      // Accumulate 30d residual IR with 1d skip: window [t - L30 + 1, t - B]
      for (let t = L60 + L30; t < T; t++) {
        if (!eligibility[t][s]) continue;
        const lo = t - L30 + 1;
        const hi = t - B + 1;
        const cnt = pResCnt[hi] - pResCnt[lo];
        if (cnt < minEvalObs || cnt < 2) continue;
        const eSum = pResSum[hi] - pResSum[lo];
        const eSq = pResSq[hi] - pResSq[lo];
        const variance = Math.max(0, (eSq - (eSum * eSum) / cnt) / (cnt - 1));
        const sdE = Math.sqrt(variance);
        if (!Number.isFinite(sdE)) continue;
        values.F03_RESID_MOM_1M[t][s] = eSum / (Math.sqrt(cnt) * Math.max(sdE, VOL_FLOOR));
      }
    }
  }

  // Step 4: Leave-One-Out PIT Curated Sector Momentum & Breadth (F04_SECTOR_MOM_BREADTH)
  if (want.has('F04_SECTOR_MOM_BREADTH')) {
    const minPeers = 3;
    for (let t = L20; t < T; t++) {
      const ct = panel.closeTimes[t];
      const secMomRaw = new Array<number | null>(S).fill(null);
      const secBreadthRaw = new Array<number | null>(S).fill(null);

      // Group eligible symbols by PIT-valid sector (effectiveFromMs <= closeTime[t])
      const bySector = new Map<string, number[]>();
      for (let s = 0; s < S; s++) {
        if (!eligibility[t][s]) continue;
        const sym = panel.symbols[s];
        const info = panel.sectorBySymbol[sym];
        if (!info || info.sector === 'UNCLASSIFIED' || info.effectiveFromMs > ct) continue;
        let arr = bySector.get(info.sector);
        if (!arr) {
          arr = [];
          bySector.set(info.sector, arr);
        }
        arr.push(s);
      }

      for (const [, members] of bySector.entries()) {
        if (members.length < minPeers + 1) continue; // need >= 3 peers excluding self
        for (const s of members) {
          const peerMoms: number[] = [];
          let aboveEma = 0;
          let breadthCnt = 0;
          for (const p of members) {
            if (p === s) continue;
            const pm = volAdj14[t][p];
            if (pm !== null && Number.isFinite(pm)) peerMoms.push(pm);
            const cp = closes[t][p];
            const ep = ema20[t][p];
            if (cp !== null && ep !== null) {
              if (cp > ep) aboveEma++;
              breadthCnt++;
            }
          }
          if (peerMoms.length >= minPeers && breadthCnt >= minPeers) {
            secMomRaw[s] = median(peerMoms);
            secBreadthRaw[s] = aboveEma / breadthCnt - 0.5;
          }
        }
      }

      const zMom = robustCrossSectionalZScore(secMomRaw);
      const zBr = robustCrossSectionalZScore(secBreadthRaw);
      for (let s = 0; s < S; s++) {
        if (zMom[s] !== null && zBr[s] !== null) {
          values.F04_SECTOR_MOM_BREADTH[t][s] = 0.5 * zMom[s]! + 0.5 * zBr[s]!;
        }
      }
    }
  }

  // Step 5: Strictly Causal Correlation-Cluster Proxy (F04B_CLUSTER_MOM_BREADTH)
  if (want.has('F04B_CLUSTER_MOM_BREADTH')) {
    const minPeers = 3;
    const clusterStep = 7 * B; // Recompute causal 60d clusters weekly on strictly prior bars [t-60d, t-1]
    let currentLabels = new Array<number>(S).fill(-1);

    for (let t = L60; t < T; t++) {
      if (t === L60 || (t - L60) % clusterStep === 0) {
        currentLabels = buildCausalCorrelationClusters(logRet, eligibility[t], t, L60, 5);
      }
      const byCluster = new Map<number, number[]>();
      for (let s = 0; s < S; s++) {
        if (!eligibility[t][s]) continue;
        const cid = currentLabels[s];
        if (cid < 0) continue;
        let arr = byCluster.get(cid);
        if (!arr) {
          arr = [];
          byCluster.set(cid, arr);
        }
        arr.push(s);
      }

      const clMomRaw = new Array<number | null>(S).fill(null);
      const clBreadthRaw = new Array<number | null>(S).fill(null);
      for (const [, members] of byCluster.entries()) {
        if (members.length < minPeers + 1) continue;
        for (const s of members) {
          const peerMoms: number[] = [];
          let aboveEma = 0;
          let breadthCnt = 0;
          for (const p of members) {
            if (p === s) continue;
            const pm = volAdj14[t][p];
            if (pm !== null && Number.isFinite(pm)) peerMoms.push(pm);
            const cp = closes[t][p];
            const ep = ema20[t][p];
            if (cp !== null && ep !== null) {
              if (cp > ep) aboveEma++;
              breadthCnt++;
            }
          }
          if (peerMoms.length >= minPeers && breadthCnt >= minPeers) {
            clMomRaw[s] = median(peerMoms);
            clBreadthRaw[s] = aboveEma / breadthCnt - 0.5;
          }
        }
      }

      const zMom = robustCrossSectionalZScore(clMomRaw);
      const zBr = robustCrossSectionalZScore(clBreadthRaw);
      for (let s = 0; s < S; s++) {
        if (zMom[s] !== null && zBr[s] !== null) {
          values.F04B_CLUSTER_MOM_BREADTH[t][s] = 0.5 * zMom[s]! + 0.5 * zBr[s]!;
        }
      }
    }
  }

  const result: ComputedFactorPanel = {
    factorIds: requestedIds,
    symbols: panel.symbols,
    timestamps: panel.timestamps,
    eligibility,
    values,
    eligibleCounts,
    gateStats,
  };

  if (options?.cacheKey) {
    if (factorPanelCache.size >= 8) {
      const oldestKey = factorPanelCache.keys().next().value;
      if (oldestKey !== undefined) factorPanelCache.delete(oldestKey);
    }
    factorPanelCache.set(options.cacheKey, result);
  }

  return result;
}
