/**
 * Shared, numerically hardened statistical & linear-algebra primitives for SigForge.
 * Single source of mathematical truth shared across Factor Library, Factor Research Engine,
 * Multi-Factor Model, and Asset Relationship Network.
 *
 * All functions fail cleanly on empty, constant, small-sample, NaN, or singular inputs
 * (returning null / neutral zeros rather than NaN/Infinity explosions).
 */

import {
  computeNeweyWestHac,
  computeStationaryBlockBootstrap,
} from '../researchContracts';

export { computeNeweyWestHac, computeStationaryBlockBootstrap };

/** Standard normal CDF via Abramowitz & Stegun 7.1.26 (max error < 1.5e-7). */
export function normalCdf(x: number): number {
  if (!Number.isFinite(x)) return x > 0 ? 1 : 0;
  const sign = x < 0 ? -1 : 1;
  const z = Math.abs(x) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * z);
  const poly =
    (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) *
      t) *
    Math.exp(-z * z);
  const erf = sign * (1 - poly);
  return 0.5 * (1 + erf);
}

/**
 * Peter John Acklam's rational approximation for the inverse standard normal CDF (Phi^-1).
 * Max relative error < 1.15e-9 across (0, 1).
 */
export function normalQuantile(p: number): number {
  if (!Number.isFinite(p) || p <= 0 || p >= 1) {
    if (p <= 0) return -8;
    if (p >= 1) return 8;
    return NaN;
  }
  const a1 = -3.969683028665376e1;
  const a2 = 2.209460984245205e2;
  const a3 = -2.759285104469687e2;
  const a4 = 1.383577518672690e2;
  const a5 = -3.066479806614716e1;
  const a6 = 2.506628277459239e0;

  const b1 = -5.447609879822406e1;
  const b2 = 1.615858368580409e2;
  const b3 = -1.556989798598866e2;
  const b4 = 6.680131188771972e1;
  const b5 = -1.328068155288572e1;

  const c1 = -7.784894002430293e-3;
  const c2 = -3.223964580411365e-1;
  const c3 = -2.400758277161838e0;
  const c4 = -2.549732539343734e0;
  const c5 = 4.374664141464968e0;
  const c6 = 2.938163982698783e0;

  const d1 = 7.784695709041462e-3;
  const d2 = 3.224671290700398e-1;
  const d3 = 2.445134137142996e0;
  const d4 = 3.754408661907416e0;

  const pLow = 0.02425;
  const pHigh = 1 - pLow;

  if (p < pLow) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c1 * q + c2) * q + c3) * q + c4) * q + c5) * q + c6) /
      ((((d1 * q + d2) * q + d3) * q + d4) * q + 1);
  }
  if (p <= pHigh) {
    const q = p - 0.5;
    const r = q * q;
    return ((((((a1 * r + a2) * r + a3) * r + a4) * r + a5) * r + a6) * q) /
      (((((b1 * r + b2) * r + b3) * r + b4) * r + b5) * r + 1);
  }
  const q = Math.sqrt(-2 * Math.log(1 - p));
  return -(((((c1 * q + c2) * q + c3) * q + c4) * q + c5) * q + c6) /
    ((((d1 * q + d2) * q + d3) * q + d4) * q + 1);
}

export const NUMERIC_EPS = 1e-12;
export const DEFAULT_RIDGE_LAMBDA = 1e-3;
export const DEFAULT_EIG_FLOOR = 1e-6;

export function mean(xs: number[]): number {
  if (xs.length === 0) return NaN;
  let s = 0;
  for (let i = 0; i < xs.length; i++) s += xs[i];
  return s / xs.length;
}

export function median(xs: number[]): number {
  if (xs.length === 0) return NaN;
  const sorted = xs.slice().sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : 0.5 * (sorted[mid - 1] + sorted[mid]);
}

export function quantileSorted(sorted: number[], q: number): number {
  if (sorted.length === 0) return NaN;
  const clamped = Math.max(0, Math.min(1, q));
  const pos = clamped * (sorted.length - 1);
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  if (lo === hi) return sorted[lo];
  const frac = pos - lo;
  return sorted[lo] * (1 - frac) + sorted[hi] * frac;
}

export function sampleStd(xs: number[]): number {
  const n = xs.length;
  if (n < 2) return NaN;
  const m = mean(xs);
  let ss = 0;
  for (let i = 0; i < n; i++) {
    const d = xs[i] - m;
    ss += d * d;
  }
  return Math.sqrt(ss / (n - 1));
}

export function computePearson(xs: number[], ys: number[]): number | null {
  const n = Math.min(xs.length, ys.length);
  if (n < 3) return null;
  let sx = 0;
  let sy = 0;
  let cnt = 0;
  for (let i = 0; i < n; i++) {
    const x = xs[i];
    const y = ys[i];
    if (Number.isFinite(x) && Number.isFinite(y)) {
      sx += x;
      sy += y;
      cnt++;
    }
  }
  if (cnt < 3) return null;
  const mx = sx / cnt;
  const my = sy / cnt;
  let num = 0;
  let vx = 0;
  let vy = 0;
  for (let i = 0; i < n; i++) {
    const x = xs[i];
    const y = ys[i];
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    const dx = x - mx;
    const dy = y - my;
    num += dx * dy;
    vx += dx * dx;
    vy += dy * dy;
  }
  if (vx <= NUMERIC_EPS || vy <= NUMERIC_EPS) return null;
  const r = num / Math.sqrt(vx * vy);
  return Number.isFinite(r) ? Math.max(-1, Math.min(1, r)) : null;
}

/** Average-tie rank transform (1..N). */
export function rankTransform(values: number[]): number[] {
  const n = values.length;
  if (n === 0) return [];
  const indexed = values.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const ranks = new Array<number>(n);
  let i = 0;
  while (i < n) {
    let j = i;
    while (j + 1 < n && indexed[j + 1].v === indexed[i].v) j++;
    const avgRank = 0.5 * (i + j) + 1;
    for (let k = i; k <= j; k++) ranks[indexed[k].i] = avgRank;
    i = j + 1;
  }
  return ranks;
}

export function computeSpearman(xs: number[], ys: number[]): number | null {
  const n = Math.min(xs.length, ys.length);
  if (n < 3) return null;
  const fx: number[] = [];
  const fy: number[] = [];
  for (let i = 0; i < n; i++) {
    if (Number.isFinite(xs[i]) && Number.isFinite(ys[i])) {
      fx.push(xs[i]);
      fy.push(ys[i]);
    }
  }
  if (fx.length < 3) return null;
  const rx = rankTransform(fx);
  const ry = rankTransform(fy);
  return computePearson(rx, ry);
}

/**
 * MAD robust winsorization: clips values to [median - z*1.4826*MAD, median + z*1.4826*MAD].
 * On constant vectors (MAD === 0), falls back to std-based clipping if non-constant, or returns raw values unchanged.
 */
export function madWinsorize(values: Array<number | null>, zThreshold = 3.5): Array<number | null> {
  const valid = values.filter((v): v is number => v !== null && Number.isFinite(v));
  if (valid.length < 3) return values.slice();
  const med = median(valid);
  const absDev = valid.map(v => Math.abs(v - med));
  const mad = 1.4826 * median(absDev);
  let scale = mad;
  if (scale <= NUMERIC_EPS) {
    const s = sampleStd(valid);
    scale = Number.isFinite(s) && s > NUMERIC_EPS ? s : 0;
  }
  if (scale <= NUMERIC_EPS) return values.slice();
  const lo = med - zThreshold * scale;
  const hi = med + zThreshold * scale;
  return values.map(v => {
    if (v === null || !Number.isFinite(v)) return null;
    return Math.max(lo, Math.min(hi, v));
  });
}

/**
 * Robust cross-sectional Z-score after MAD winsorization.
 * Returns null entries for missing inputs and 0 for constant non-null vectors (no NaN/Infinity).
 */
export function robustCrossSectionalZScore(values: Array<number | null>, zClip = 3.5): Array<number | null> {
  const wins = madWinsorize(values, zClip);
  const valid = wins.filter((v): v is number => v !== null && Number.isFinite(v));
  if (valid.length < 2) return values.map(() => null);
  const m = mean(valid);
  const s = sampleStd(valid);
  if (!Number.isFinite(s) || s <= NUMERIC_EPS) {
    return wins.map(v => (v !== null && Number.isFinite(v) ? 0 : null));
  }
  return wins.map(v => {
    if (v === null || !Number.isFinite(v)) return null;
    const z = (v - m) / s;
    return Math.max(-zClip, Math.min(zClip, z));
  });
}

/**
 * Blom Rank-Gaussian transformation: Phi^-1((rank - 0.375) / (N + 0.25)).
 * Highly resilient to crypto fat tails and flash spikes; returns 0 on constant inputs.
 */
export function rankGaussianTransform(values: Array<number | null>): Array<number | null> {
  const idxs: number[] = [];
  const valid: number[] = [];
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (v !== null && Number.isFinite(v)) {
      idxs.push(i);
      valid.push(v);
    }
  }
  const out = new Array<number | null>(values.length).fill(null);
  const n = valid.length;
  if (n < 2) return out;
  // Detect constant vector
  let allSame = true;
  for (let i = 1; i < n; i++) {
    if (Math.abs(valid[i] - valid[0]) > NUMERIC_EPS) {
      allSame = false;
      break;
    }
  }
  if (allSame) {
    for (const idx of idxs) out[idx] = 0;
    return out;
  }
  const ranks = rankTransform(valid);
  for (let i = 0; i < n; i++) {
    const p = Math.max(1e-6, Math.min(1 - 1e-6, (ranks[i] - 0.375) / (n + 0.25)));
    out[idxs[i]] = normalQuantile(p);
  }
  return out;
}

/**
 * Solve linear system A x = b via Gaussian elimination with partial pivoting.
 * Returns null if singular / numerically unstable.
 */
export function solveLinearSystem(A: number[][], b: number[]): number[] | null {
  const n = A.length;
  if (n === 0 || b.length !== n) return null;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col++) {
    let pivotRow = col;
    let maxAbs = Math.abs(M[col][col]);
    for (let r = col + 1; r < n; r++) {
      const v = Math.abs(M[r][col]);
      if (v > maxAbs) {
        maxAbs = v;
        pivotRow = r;
      }
    }
    if (!Number.isFinite(maxAbs) || maxAbs <= 1e-14) return null;
    if (pivotRow !== col) {
      const tmp = M[col];
      M[col] = M[pivotRow];
      M[pivotRow] = tmp;
    }
    const pivot = M[col][col];
    for (let r = col + 1; r < n; r++) {
      const factor = M[r][col] / pivot;
      M[r][col] = 0;
      for (let c = col + 1; c <= n; c++) {
        M[r][c] -= factor * M[col][c];
      }
    }
  }
  const x = new Array<number>(n).fill(0);
  for (let i = n - 1; i >= 0; i--) {
    let s = M[i][n];
    for (let j = i + 1; j < n; j++) s -= M[i][j] * x[j];
    const v = s / M[i][i];
    if (!Number.isFinite(v)) return null;
    x[i] = v;
  }
  return x;
}

/**
 * Ridge-regularized OLS regression: y = intercept + X * beta.
 * Penalty lambda applies ONLY to slope coefficients (not intercept), optionally shrinking
 * slopes toward a prior vector `betaPrior` (default zero vector).
 */
export function ridgeOlsFit(
  X: number[][],
  y: number[],
  options?: { lambda?: number; includeIntercept?: boolean; betaPrior?: number[] },
): { intercept: number; betas: number[] } | null {
  const n = y.length;
  if (n < 3 || X.length !== n) return null;
  const p = X[0]?.length ?? 0;
  if (p === 0) return null;
  const includeIntercept = options?.includeIntercept ?? true;
  const lambda = options?.lambda ?? DEFAULT_RIDGE_LAMBDA;
  const prior = options?.betaPrior ?? new Array<number>(p).fill(0);
  const dim = includeIntercept ? p + 1 : p;

  const XtX: number[][] = Array.from({ length: dim }, () => new Array<number>(dim).fill(0));
  const Xty: number[] = new Array<number>(dim).fill(0);

  for (let i = 0; i < n; i++) {
    const yi = y[i];
    if (!Number.isFinite(yi)) return null;
    const row = includeIntercept ? [1, ...X[i]] : X[i];
    for (let j = 0; j < dim; j++) {
      const rj = row[j];
      if (!Number.isFinite(rj)) return null;
      Xty[j] += rj * yi;
      for (let k = j; k < dim; k++) {
        XtX[j][k] += rj * row[k];
      }
    }
  }
  for (let j = 0; j < dim; j++) {
    for (let k = 0; k < j; k++) XtX[j][k] = XtX[k][j];
  }
  const offset = includeIntercept ? 1 : 0;
  for (let j = 0; j < p; j++) {
    XtX[offset + j][offset + j] += lambda;
    Xty[offset + j] += lambda * (prior[j] ?? 0);
  }

  const sol = solveLinearSystem(XtX, Xty);
  if (!sol) return null;
  if (includeIntercept) {
    return { intercept: sol[0], betas: sol.slice(1) };
  }
  return { intercept: 0, betas: sol };
}

/**
 * Cross-sectional risk neutralization: regresses target vector `y` on exposure matrix `exposures`
 * (with intercept & Ridge regularization for rank-deficient dummies) and returns standardized residuals.
 */
export function neutralizeCrossSection(
  y: Array<number | null>,
  exposures: Array<Array<number | null>>,
  lambda = DEFAULT_RIDGE_LAMBDA,
): Array<number | null> {
  const n = y.length;
  const out = new Array<number | null>(n).fill(null);
  const validIdx: number[] = [];
  const X: number[][] = [];
  const yv: number[] = [];

  for (let i = 0; i < n; i++) {
    const yi = y[i];
    if (yi === null || !Number.isFinite(yi)) continue;
    const row: number[] = [];
    let ok = true;
    for (let k = 0; k < exposures.length; k++) {
      const v = exposures[k]?.[i] ?? null;
      if (v === null || !Number.isFinite(v)) {
        ok = false;
        break;
      }
      row.push(v);
    }
    if (ok) {
      validIdx.push(i);
      X.push(row);
      yv.push(yi);
    }
  }

  if (validIdx.length < Math.max(5, exposures.length + 2)) {
    return out;
  }
  const fit = ridgeOlsFit(X, yv, { lambda, includeIntercept: true });
  if (!fit) return out;

  const resids: number[] = [];
  for (let j = 0; j < validIdx.length; j++) {
    let pred = fit.intercept;
    for (let k = 0; k < fit.betas.length; k++) pred += fit.betas[k] * X[j][k];
    resids.push(yv[j] - pred);
  }
  const m = mean(resids);
  const s = sampleStd(resids);
  for (let j = 0; j < validIdx.length; j++) {
    out[validIdx[j]] = Number.isFinite(s) && s > NUMERIC_EPS ? (resids[j] - m) / s : 0;
  }
  return out;
}

/**
 * Jacobi eigendecomposition for real symmetric K x K matrix.
 * Deterministic, dependency-free, accurate to < 1e-12 for K <= 50.
 */
export function jacobiSymmetricEigen(matrix: number[][], maxIter = 200): { eigenvalues: number[]; eigenvectors: number[][] } {
  const n = matrix.length;
  const A = matrix.map(r => r.slice());
  const V: number[][] = Array.from({ length: n }, (_, i) =>
    Array.from({ length: n }, (__, j) => (i === j ? 1 : 0)),
  );
  if (n <= 1) {
    return { eigenvalues: n === 1 ? [A[0][0]] : [], eigenvectors: V };
  }

  for (let iter = 0; iter < maxIter * n; iter++) {
    let p = 0;
    let q = 1;
    let maxOff = Math.abs(A[0][1]);
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const v = Math.abs(A[i][j]);
        if (v > maxOff) {
          maxOff = v;
          p = i;
          q = j;
        }
      }
    }
    if (maxOff <= 1e-13) break;

    const app = A[p][p];
    const aqq = A[q][q];
    const apq = A[p][q];
    const tau = (aqq - app) / (2 * apq);
    const t = tau >= 0 ? 1 / (tau + Math.sqrt(1 + tau * tau)) : -1 / (-tau + Math.sqrt(1 + tau * tau));
    const c = 1 / Math.sqrt(1 + t * t);
    const s = t * c;

    A[p][p] = app - t * apq;
    A[q][q] = aqq + t * apq;
    A[p][q] = 0;
    A[q][p] = 0;

    for (let k = 0; k < n; k++) {
      if (k !== p && k !== q) {
        const akp = A[k][p];
        const akq = A[k][q];
        A[k][p] = c * akp - s * akq;
        A[p][k] = A[k][p];
        A[k][q] = s * akp + c * akq;
        A[q][k] = A[k][q];
      }
    }
    for (let k = 0; k < n; k++) {
      const vkp = V[k][p];
      const vkq = V[k][q];
      V[k][p] = c * vkp - s * vkq;
      V[k][q] = s * vkp + c * vkq;
    }
  }

  const eigenvalues = Array.from({ length: n }, (_, i) => A[i][i]);
  return { eigenvalues, eigenvectors: V };
}

/**
 * Lowdin symmetric orthogonalization: Z_orth = Z * U * Lambda^(-1/2) * U'.
 * Order-invariant and numerically guarded via eigenvalue flooring on singular/collinear columns.
 * Input `Z`: N x K standardized factor matrix.
 */
export function symmetricOrthogonalize(Z: number[][], eigFloor = DEFAULT_EIG_FLOOR): number[][] {
  const n = Z.length;
  const k = Z[0]?.length ?? 0;
  if (n === 0 || k === 0) return [];
  if (k === 1) return Z.map(r => r.slice());

  // Center each column so orthogonalization enforces exact zero Pearson correlation
  const colMeans = new Array<number>(k).fill(0);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < k; j++) colMeans[j] += Z[i][j];
  }
  for (let j = 0; j < k; j++) colMeans[j] /= n;
  const Zc: number[][] = Z.map(r => r.map((v, j) => v - colMeans[j]));

  // Compute covariance overlap matrix M = (1 / N) * Zc^T Zc
  const M: number[][] = Array.from({ length: k }, () => new Array<number>(k).fill(0));
  for (let i = 0; i < n; i++) {
    for (let a = 0; a < k; a++) {
      for (let b = a; b < k; b++) {
        M[a][b] += Zc[i][a] * Zc[i][b];
      }
    }
  }
  for (let a = 0; a < k; a++) {
    for (let b = a; b < k; b++) {
      M[a][b] /= n;
      M[b][a] = M[a][b];
    }
  }

  const { eigenvalues, eigenvectors: U } = jacobiSymmetricEigen(M);
  // W = U * diag(1 / sqrt(max(eig, eigFloor))) * U^T
  const invSqrt = eigenvalues.map(e => 1 / Math.sqrt(Math.max(e, eigFloor)));
  const W: number[][] = Array.from({ length: k }, () => new Array<number>(k).fill(0));
  for (let a = 0; a < k; a++) {
    for (let b = 0; b < k; b++) {
      let s = 0;
      for (let j = 0; j < k; j++) s += U[a][j] * invSqrt[j] * U[b][j];
      W[a][b] = s;
    }
  }

  const out: number[][] = Array.from({ length: n }, () => new Array<number>(k).fill(0));
  for (let i = 0; i < n; i++) {
    for (let b = 0; b < k; b++) {
      let s = 0;
      for (let a = 0; a < k; a++) s += Zc[i][a] * W[a][b];
      out[i][b] = s;
    }
  }
  return out;
}

/**
 * Benjamini-Hochberg FDR q-values for a list of two-sided p-values (preserves nulls).
 */
export function benjaminiHochbergQValues(pValues: Array<number | null>): Array<number | null> {
  const valid: Array<{ idx: number; p: number }> = [];
  for (let i = 0; i < pValues.length; i++) {
    const p = pValues[i];
    if (p !== null && Number.isFinite(p)) {
      valid.push({ idx: i, p: Math.max(0, Math.min(1, p)) });
    }
  }
  const out = new Array<number | null>(pValues.length).fill(null);
  const m = valid.length;
  if (m === 0) return out;
  valid.sort((a, b) => a.p - b.p);
  const q = new Array<number>(m);
  let runningMin = 1;
  for (let k = m - 1; k >= 0; k--) {
    const val = Math.min(1, (valid[k].p * m) / (k + 1));
    runningMin = Math.min(runningMin, val);
    q[k] = runningMin;
  }
  for (let k = 0; k < m; k++) {
    out[valid[k].idx] = Number(q[k].toFixed(6));
  }
  return out;
}

/**
 * Compute Variance Inflation Factor (VIF) for each column in a correlation matrix.
 * Returns null for degenerate/singular matrices.
 */
export function computeVifFromCorrMatrix(corr: number[][]): Array<number | null> {
  const k = corr.length;
  if (k === 0) return [];
  if (k === 1) return [1];
  const vifs: Array<number | null> = [];
  for (let target = 0; target < k; target++) {
    const idx = Array.from({ length: k }, (_, i) => i).filter(i => i !== target);
    const A = idx.map(r => idx.map(c => corr[r][c] + (r === c ? 1e-6 : 0)));
    const b = idx.map(r => corr[r][target]);
    const beta = solveLinearSystem(A, b);
    if (!beta) {
      vifs.push(null);
      continue;
    }
    let r2 = 0;
    for (let j = 0; j < beta.length; j++) r2 += beta[j] * b[j];
    const clampedR2 = Math.max(0, Math.min(0.9999, r2));
    vifs.push(Number((1 / (1 - clampedR2)).toFixed(3)));
  }
  return vifs;
}
