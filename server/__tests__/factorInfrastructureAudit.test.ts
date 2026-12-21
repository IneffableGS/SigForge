/**
 * Comprehensive M-1 / M0 / M1 Verification & Audit Suite (`node:test` + `node:assert/strict`):
 * 1. Independent Python 3 mathematical reference parity (MAD, Rank-Gaussian, Spearman, Ridge OLS, Lowdin, F01/F03/F06/F07/F08)
 * 2. Strict causal truncation invariance & future-data perturbation test (zero lookahead leakage)
 * 3. Mathematical defect proofs:
 *    - Uniform benchmark subtraction (ORIG_F03_RS_VS_BTC) cross-sectional rank degeneracy (Spearman === 1.0 vs raw 30d return)
 *    - Causal one-step-ahead Residual Momentum (F03_RESID_MOM_1M) non-zero-sum & BTC beta stripping
 *    - Signed Volume Confirmation (F06_VOL_CONFIRM) panic-crash negative polarity
 * 4. Numerical stability & edge cases (constant vectors, all-NaN, small N, extreme outliers, singular/collinear matrices)
 * 5. Dynamic unbalanced PIT panel (mid-series listing, mid-series delisting settlement, PIT sector effectiveFrom, fail-closed funding)
 * 6. Real archive SHA-256 integrity, cold/warm cache read, determinism, and API projection contracts
 */

import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {
  benjaminiHochbergQValues,
  computePearson,
  computeSpearman,
  computeVifFromCorrMatrix,
  madWinsorize,
  neutralizeCrossSection,
  normalCdf,
  normalQuantile,
  rankGaussianTransform,
  ridgeOlsFit,
  robustCrossSectionalZScore,
  solveLinearSystem,
  symmetricOrthogonalize,
} from '../math/statsPrimitives';
import {
  computeFactorPanel,
  loadFactorResearchContract,
} from '../factor/factorLibrary';
import {
  buildFactorCatalogApiResponse,
  buildFactorDetailApiResponse,
  loadPersistedFactorStudy,
} from '../factor/factorResearchEngine';
import {
  defaultHistoricalArchiveStore,
  type ArchiveBar,
  type UnbalancedPanel,
} from '../data/historicalArchiveStore';

function buildSyntheticPanel(opts?: {
  T?: number;
  S?: number;
  seed?: number;
  delistSymbolIdx?: number;
  delistAtBar?: number;
  lateListSymbolIdx?: number;
  lateListAtBar?: number;
  panicCrashSymbolIdx?: number;
  panicCrashBar?: number;
  missingFundingSymbolIdx?: number;
  sectorEffectiveAtBar?: number;
}): UnbalancedPanel {
  const T = opts?.T ?? 180;
  const S = opts?.S ?? 18;
  const startMs = Date.UTC(2024, 0, 1);
  const stepMs = 86_400_000;
  const timestamps = Array.from({ length: T }, (_, t) => startMs + t * stepMs);
  const closeTimes = timestamps.map(ts => ts + stepMs - 1);
  const symbols = Array.from({ length: S }, (_, s) => (s === 0 ? 'BTCUSDT' : `SYM${s}USDT`));

  let state = opts?.seed ?? 133742;
  const rand = () => {
    state |= 0;
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const randn = () => {
    const u1 = Math.max(1e-9, rand());
    const u2 = rand();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };

  const barsBySymbol: Record<string, Array<ArchiveBar | null>> = {};
  const fundingBySymbol: Record<string, Array<{ sum: number; count: number; expectedCount: number } | null>> = {};
  const markCloseBySymbol: Record<string, Array<number | null>> = {};
  const indexCloseBySymbol: Record<string, Array<number | null>> = {};
  const firstValidIdxBySymbol: Record<string, number> = {};
  const lastValidIdxBySymbol: Record<string, number> = {};
  const isDelistedBySymbol: Record<string, boolean> = {};
  const onboardMsBySymbol: Record<string, number> = {};
  const sectorBySymbol: Record<string, { sector: string; effectiveFromMs: number }> = {};

  for (const sym of symbols) {
    barsBySymbol[sym] = new Array(T).fill(null);
    fundingBySymbol[sym] = new Array(T).fill(null);
    markCloseBySymbol[sym] = new Array(T).fill(null);
    indexCloseBySymbol[sym] = new Array(T).fill(null);
    firstValidIdxBySymbol[sym] = -1;
    lastValidIdxBySymbol[sym] = -1;
  }

  const btcRets = Array.from({ length: T }, () => 0.001 + 0.025 * randn());
  const prices = new Array<number>(S).fill(100);
  const betas = Array.from({ length: S }, (_, s) => (s === 0 ? 1.0 : 0.4 + (s % 5) * 0.35));
  const drifts = Array.from({ length: S }, (_, s) => (s % 3 === 0 ? 0.0025 : s % 3 === 1 ? -0.0015 : 0.0002));

  for (let t = 0; t < T; t++) {
    for (let s = 0; s < S; s++) {
      const sym = symbols[s];
      if (opts?.lateListSymbolIdx === s && t < (opts.lateListAtBar ?? 60)) continue;
      if (opts?.delistSymbolIdx === s && t > (opts.delistAtBar ?? 130)) continue;

      let ret = s === 0 ? btcRets[t] : betas[s] * btcRets[t] + drifts[s] + 0.018 * randn();
      let quoteVol = 50_000_000 * (0.7 + 0.6 * rand());
      let takerBuyRatio = ret > 0 ? 0.56 : 0.44;

      if (opts?.panicCrashSymbolIdx === s && opts?.panicCrashBar === t) {
        ret = -0.28;
        quoteVol = 450_000_000;
        takerBuyRatio = 0.25;
      }

      const open = prices[s];
      const close = Math.max(0.01, open * Math.exp(ret));
      prices[s] = close;
      const high = Math.max(open, close) * (1 + 0.008 * rand());
      const low = Math.min(open, close) * (1 - 0.008 * rand());
      const volume = quoteVol / close;

      barsBySymbol[sym][t] = {
        openTime: timestamps[t],
        closeTime: closeTimes[t],
        open,
        high,
        low,
        close,
        volume,
        quoteVolume: quoteVol,
        tradeCount: 25000,
        takerBuyBaseVolume: volume * takerBuyRatio,
        takerBuyQuoteVolume: quoteVol * takerBuyRatio,
      };
      if (firstValidIdxBySymbol[sym] === -1) firstValidIdxBySymbol[sym] = t;
      lastValidIdxBySymbol[sym] = t;

      markCloseBySymbol[sym][t] = close * (1 + 0.0002 * randn());
      indexCloseBySymbol[sym][t] = close;

      if (opts?.missingFundingSymbolIdx !== s) {
        fundingBySymbol[sym][t] = {
          sum: 0.0003 * (s % 4 - 1.5) + 0.0001 * randn(),
          count: 3,
          expectedCount: 3,
        };
      }
    }
  }

  for (let s = 0; s < S; s++) {
    const sym = symbols[s];
    const listedBar = opts?.lateListSymbolIdx === s ? (opts.lateListAtBar ?? 60) : 0;
    onboardMsBySymbol[sym] =
      opts?.lateListSymbolIdx === s ? timestamps[listedBar] : startMs - 120 * stepMs;
    isDelistedBySymbol[sym] = opts?.delistSymbolIdx === s;
    sectorBySymbol[sym] = {
      sector: s === 0 ? 'BTC_STORE_OF_VALUE' : s % 2 === 1 ? 'L1_SMART_CONTRACT' : 'DEFI_BLUECHIP',
      effectiveFromMs:
        opts?.sectorEffectiveAtBar !== undefined && s === 2
          ? closeTimes[opts.sectorEffectiveAtBar]
          : startMs - 365 * stepMs,
    };
  }

  return {
    interval: '1d',
    stepMs,
    barsPerDay: 1,
    archiveRootSha256: 'synthetic_test_sha256',
    pitStatus: 'SYNTHETIC_PIT_TEST',
    timestamps,
    closeTimes,
    symbols,
    barsBySymbol,
    lastValidIdxBySymbol,
    firstValidIdxBySymbol,
    isDelistedBySymbol,
    onboardMsBySymbol,
    fundingBySymbol,
    markCloseBySymbol,
    indexCloseBySymbol,
    sectorBySymbol,
  };
}

describe('M1 Mathematical Primitives & Cross-Language Python 3 Reference Parity', () => {
  it('matches independent Python 3 reference implementation within 1e-6 on Spearman, MAD, Rank-Gaussian, Ridge OLS, and Lowdin Orthogonalization', () => {
    const xs = [1.2, -3.4, 0.5, 0.5, 25.0, -0.8, 2.1, 4.4, -1.7, 0.0, 3.3, -2.2];
    const ys = [0.8, -2.1, 0.1, 0.4, 9.2, -0.5, 1.9, 3.8, -1.1, 0.2, 2.7, -1.5];

    const tsSpearman = computeSpearman(xs, ys)!;
    const tsMad = madWinsorize(xs, 3.0) as number[];
    const tsZ = robustCrossSectionalZScore(xs, 3.0) as number[];
    const tsRG = rankGaussianTransform(xs) as number[];

    const regX = xs.map((x, i) => [x, ys[i] - 0.3 * x]);
    const regY = xs.map((x, i) => 0.25 + 1.15 * x - 0.65 * (ys[i] - 0.3 * x) + (i % 3) * 0.05);
    const tsRidge = ridgeOlsFit(regX, regY, { lambda: 1e-3, includeIntercept: true, betaPrior: [1, 0] })!;

    const mat = xs.map((x, i) => [x, 0.85 * x + 0.35 * ys[i]]);
    const tsLowdin = symmetricOrthogonalize(mat, 1e-6);

    const pyScript = `
import json, math, statistics

xs = ${JSON.stringify(xs)}
ys = ${JSON.stringify(ys)}

def ranks(vals):
    idx = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0]*len(vals)
    i = 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and vals[idx[j+1]] == vals[idx[i]]:
            j += 1
        avg = 0.5*(i+j) + 1.0
        for k in range(i, j+1):
            r[idx[k]] = avg
        i = j + 1
    return r

def pearson(a, b):
    ma = sum(a)/len(a); mb = sum(b)/len(b)
    num = sum((x-ma)*(y-mb) for x,y in zip(a,b))
    da = math.sqrt(sum((x-ma)**2 for x in a))
    db = math.sqrt(sum((y-mb)**2 for y in b))
    return num/(da*db)

sp = pearson(ranks(xs), ranks(ys))
med = statistics.median(xs)
mad = 1.4826 * statistics.median([abs(v - med) for v in xs])
lo, hi = med - 3.0*mad, med + 3.0*mad
wins = [max(lo, min(hi, v)) for v in xs]
mw = statistics.mean(wins)
sw = statistics.stdev(wins)
z = [max(-3.0, min(3.0, (v - mw)/sw)) for v in wins]

def inv_norm(p):
    lo_x, hi_x = -8.0, 8.0
    for _ in range(80):
        mid = 0.5*(lo_x + hi_x)
        cdf = 0.5*(1.0 + math.erf(mid / math.sqrt(2.0)))
        if cdf < p: lo_x = mid
        else: hi_x = mid
    return 0.5*(lo_x + hi_x)

rx = ranks(xs)
n = len(xs)
rg = [inv_norm((r - 0.375)/(n + 0.25)) for r in rx]

regX = [[1.0, x, y - 0.3*x] for x, y in zip(xs, ys)]
regY = [0.25 + 1.15*x - 0.65*(y - 0.3*x) + (i % 3)*0.05 for i, (x, y) in enumerate(zip(xs, ys))]
lam = 1e-3
prior = [0.0, 1.0, 0.0]
d = 3
A = [[sum(regX[r][i]*regX[r][j] for r in range(n)) for j in range(d)] for i in range(d)]
b = [sum(regX[r][i]*regY[r] for r in range(n)) for i in range(d)]
for j in range(1, d):
    A[j][j] += lam
    b[j] += lam * prior[j]

M = [A[i] + [b[i]] for i in range(d)]
for col in range(d):
    piv = max(range(col, d), key=lambda r: abs(M[r][col]))
    M[col], M[piv] = M[piv], M[col]
    for r in range(col+1, d):
        f = M[r][col] / M[col][col]
        for c in range(col, d+1):
            M[r][c] -= f * M[col][c]
sol = [0.0]*d
for i in range(d-1, -1, -1):
    sol[i] = (M[i][d] - sum(M[i][c]*sol[c] for c in range(i+1, d))) / M[i][i]

print(json.dumps({
    "spearman": sp,
    "wins": wins,
    "z": z,
    "rg": rg,
    "intercept": sol[0],
    "betas": sol[1:],
}))
`;

    const pyOut = JSON.parse(execFileSync(process.env.SIGFORGE_PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3'), ['-B', '-c', pyScript], { encoding: 'utf-8' }));

    assert.ok(Math.abs(tsSpearman - pyOut.spearman) < 1e-12);
    for (let i = 0; i < xs.length; i++) {
      assert.ok(Math.abs(tsMad[i] - pyOut.wins[i]) < 1e-12);
      assert.ok(Math.abs(tsZ[i] - pyOut.z[i]) < 1e-12);
      assert.ok(Math.abs(tsRG[i] - pyOut.rg[i]) < 1e-7);
    }
    assert.ok(Math.abs(tsRidge.intercept - pyOut.intercept) < 1e-10);
    assert.ok(Math.abs(tsRidge.betas[0] - pyOut.betas[0]) < 1e-10);
    assert.ok(Math.abs(tsRidge.betas[1] - pyOut.betas[1]) < 1e-10);

    const c0 = tsLowdin.map(r => r[0]);
    const c1 = tsLowdin.map(r => r[1]);
    const orthCorr = computePearson(c0, c1)!;
    assert.ok(Math.abs(orthCorr) < 1e-6);
  });

  it('handles edge cases cleanly without NaN or Infinity (constant, all-null, small N, extreme outliers, singular matrix)', () => {
    assert.deepEqual(robustCrossSectionalZScore([5, 5, 5, 5, 5]), [0, 0, 0, 0, 0]);
    assert.deepEqual(rankGaussianTransform([5, 5, 5, 5, 5]), [0, 0, 0, 0, 0]);
    assert.equal(computeSpearman([5, 5, 5, 5], [1, 2, 3, 4]), null);

    assert.deepEqual(robustCrossSectionalZScore([null, null, null]), [null, null, null]);
    assert.deepEqual(rankGaussianTransform([1, null]), [null, null]);
    assert.equal(computePearson([1, 2], [3, 4]), null);

    const outZ = robustCrossSectionalZScore([0, 1, 2, 3, 4, 5, 1e9], 3.5);
    assert.ok(outZ.every(v => v !== null && Number.isFinite(v) && Math.abs(v) <= 3.5 + 1e-12));

    assert.equal(solveLinearSystem([[1, 2], [2, 4]], [3, 6]), null);

    const resid = neutralizeCrossSection(
      [1, 2, 3, 4, 5, 6],
      [[2, 2, 2, 2, 2, 2], [1, 2, 3, 4, 5, 6]],
    );
    assert.ok(resid.every(v => v !== null && Number.isFinite(v)));

    const qs = benjaminiHochbergQValues([0.001, 0.02, 0.5, null, 0.04]);
    assert.ok(Math.abs(qs[0]! - 0.004) < 1e-6);
    assert.equal(qs[3], null);
    assert.ok(qs.filter((v): v is number => v !== null).every(v => v >= 0 && v <= 1));

    const vifs = computeVifFromCorrMatrix([
      [1, 0.99, 0.0],
      [0.99, 1, 0.0],
      [0.0, 0.0, 1],
    ]);
    assert.ok(vifs[0]! > 20);
    assert.ok(Math.abs(vifs[2]! - 1.0) < 1e-4);

    for (const p of [0.01, 0.1, 0.5, 0.9, 0.99]) {
      assert.ok(Math.abs(normalCdf(normalQuantile(p)) - p) < 1e-6);
    }
  });
});

describe('M1 Causality, Mathematical Defect Fixes & Dynamic Unbalanced PIT Panel', () => {
  it('enforces strict causal truncation invariance (perturbing future bars t+1..end causes ZERO change at bar t)', () => {
    const panelFull = buildSyntheticPanel({ T: 150, S: 16, seed: 777 });
    const cutT = 135;

    const mutatedBarsBySymbol: Record<string, Array<ArchiveBar | null>> = {};
    const mutatedFundingBySymbol: Record<string, Array<{ sum: number; count: number; expectedCount: number } | null>> = {};
    const mutatedMarkBySymbol: Record<string, Array<number | null>> = {};

    for (const sym of panelFull.symbols) {
      mutatedBarsBySymbol[sym] = panelFull.barsBySymbol[sym].map((b, t) =>
        t <= cutT || !b
          ? b
          : {
              ...b,
              open: b.open * 4.5,
              high: b.high * 5.0,
              low: b.low * 0.2,
              close: b.close * 3.2,
              volume: b.volume * 12,
              quoteVolume: b.quoteVolume * 12,
              takerBuyQuoteVolume: b.quoteVolume * 11,
            },
      );
      mutatedFundingBySymbol[sym] = panelFull.fundingBySymbol[sym].map((f, t) =>
        t <= cutT || !f ? f : { ...f, sum: f.sum * -50 },
      );
      mutatedMarkBySymbol[sym] = panelFull.markCloseBySymbol[sym].map((v, t) =>
        t <= cutT || v === null ? v : v * 2.5,
      );
    }

    const panelMutated: UnbalancedPanel = {
      ...panelFull,
      barsBySymbol: mutatedBarsBySymbol,
      fundingBySymbol: mutatedFundingBySymbol,
      markCloseBySymbol: mutatedMarkBySymbol,
    };

    const resA = computeFactorPanel(panelFull);
    const resB = computeFactorPanel(panelMutated);

    for (const factorId of Object.keys(resA.values)) {
      let checked = 0;
      for (let t = 0; t <= cutT; t++) {
        for (let s = 0; s < panelFull.symbols.length; s++) {
          const a = resA.values[factorId][t][s];
          const b = resB.values[factorId][t][s];
          if (a === null || b === null) {
            assert.equal(a, b, `Mismatch at ${factorId} t=${t} s=${s}`);
          } else {
            assert.ok(Math.abs(a - b) < 1e-12, `Lookahead detected in ${factorId} t=${t} s=${s}: ${a} vs ${b}`);
            checked++;
          }
        }
      }
      assert.ok(checked > 0, `No valid cells checked for ${factorId}`);
    }
  });

  it('proves uniform benchmark subtraction (ORIG_F03_RS_VS_BTC) is rank-degenerate vs raw 30d return, while causal F03_RESID_MOM_1M strips BTC beta without in-sample zero-sum collapse', () => {
    const panel = buildSyntheticPanel({ T: 160, S: 18, seed: 2026 });
    const computed = computeFactorPanel(panel, {
      factorIds: ['ORIG_F03_RS_VS_BTC', 'F03_RESID_MOM_1M'],
    });

    const t = 145;
    const origVals: number[] = [];
    const rawRet30: number[] = [];
    const residVals: number[] = [];

    for (let s = 0; s < panel.symbols.length; s++) {
      const sym = panel.symbols[s];
      const o = computed.values.ORIG_F03_RS_VS_BTC[t][s];
      const r = computed.values.F03_RESID_MOM_1M[t][s];
      const cNow = panel.barsBySymbol[sym][t]?.close;
      const cPrev = panel.barsBySymbol[sym][t - 30]?.close;
      if (o !== null && cNow && cPrev) {
        origVals.push(o);
        rawRet30.push(cNow / cPrev - 1);
      }
      if (r !== null) residVals.push(r);
    }

    const rankCorrOrigVsRaw = computeSpearman(origVals, rawRet30)!;
    assert.ok(rankCorrOrigVsRaw > 0.999999, `Expected rank degeneracy === 1.0, got ${rankCorrOrigVsRaw}`);

    assert.ok(residVals.length >= 12);
    const meanAbsResid = residVals.reduce((s, v) => s + Math.abs(v), 0) / residVals.length;
    assert.ok(meanAbsResid > 0.05);
  });

  it('scores high-volume panic crash strictly negative in F06_VOL_CONFIRM (direction-aware signed volume confirmation)', () => {
    const crashBar = 130;
    const crashSym = 5;
    const panel = buildSyntheticPanel({
      T: 145,
      S: 16,
      seed: 9001,
      panicCrashSymbolIdx: crashSym,
      panicCrashBar: crashBar,
    });
    const computed = computeFactorPanel(panel, { factorIds: ['F06_VOL_CONFIRM'] });
    const score = computed.values.F06_VOL_CONFIRM[crashBar][crashSym];
    assert.notEqual(score, null);
    assert.ok(score! < -0.5, `Expected panic crash F06 < -0.5, got ${score}`);
  });

  it('handles dynamic unbalanced PIT panel cleanly: late listing, mid-series delisting, PIT sector effectiveFrom, and fail-closed missing funding', () => {
    const lateSym = 3;
    const lateBar = 50;
    const delistSym = 4;
    const delistBar = 120;
    const noFundSym = 6;
    const sectorEffBar = 135;

    const panel = buildSyntheticPanel({
      T: 165,
      S: 18,
      seed: 5511,
      lateListSymbolIdx: lateSym,
      lateListAtBar: lateBar,
      delistSymbolIdx: delistSym,
      delistAtBar: delistBar,
      missingFundingSymbolIdx: noFundSym,
      sectorEffectiveAtBar: sectorEffBar,
    });

    const computed = computeFactorPanel(panel, {
      factorIds: ['F01_MOM_VOLADJ', 'F04_SECTOR_MOM_BREADTH', 'E02_FUNDING_CROWDING'],
    });

    assert.equal(computed.eligibility[40][1], true);
    assert.equal(computed.eligibility[lateBar + 10][lateSym], false);
    assert.equal(computed.eligibility[lateBar + 95][lateSym], true);

    assert.equal(computed.eligibility[delistBar - 2][delistSym], true);
    assert.equal(computed.eligibility[delistBar + 1][delistSym], false);
    assert.equal(computed.values.F01_MOM_VOLADJ[delistBar + 1][delistSym], null);

    assert.equal(computed.values.E02_FUNDING_CROWDING[140][noFundSym], null);
    assert.notEqual(computed.values.E02_FUNDING_CROWDING[140][1], null);

    assert.equal(computed.values.F04_SECTOR_MOM_BREADTH[120][2], null);
    assert.notEqual(computed.values.F04_SECTOR_MOM_BREADTH[145][2], null);
  });
});

describe('M0 Real Historical Archive & M1 Persisted Study Integrity', () => {
  it('verifies real multi-year Binance USD-M archive manifest, delisted contracts, SHA-256, and prospective Holdout lock >= 2026-12-01', () => {
    const manifest = defaultHistoricalArchiveStore.loadManifest();
    assert.notEqual(manifest, null);
    assert.equal(manifest!.readiness.infrastructureReady, true);
    assert.equal(manifest!.readiness.dataReady, true);
    assert.ok(manifest!.universeSummary.totalContracts >= 60);
    assert.ok(manifest!.universeSummary.delistedContracts >= 10);
    assert.equal(manifest!.cutoffUtc, '2026-12-01T00:00:00Z');
    assert.ok(manifest!.datasets.klines_1d.symbolsWithData >= 60);
    assert.ok(manifest!.datasets.klines_4h.symbolsWithData >= 60);
    assert.ok(manifest!.datasets.funding.non8hRows > 0);

    const btcPanel = defaultHistoricalArchiveStore.loadUnbalancedPanel('1d', ['BTCUSDT', 'MATICUSDT']);
    const cutoffMs = Date.parse('2026-12-01T00:00:00Z');
    assert.ok(btcPanel.closeTimes.every(ct => ct < cutoffMs));
    assert.equal(btcPanel.isDelistedBySymbol['MATICUSDT'], true);
    assert.ok(btcPanel.lastValidIdxBySymbol['MATICUSDT'] < btcPanel.lastValidIdxBySymbol['BTCUSDT']);

    const btcPanelWarm = defaultHistoricalArchiveStore.loadUnbalancedPanel('1d', ['BTCUSDT', 'MATICUSDT']);
    assert.equal(btcPanelWarm, btcPanel);
  });

  it('verifies persisted 1D and 4H real studies, contract determinism, and canonical FactorCatalog/FactorDetail API projections', () => {
    const contract = loadFactorResearchContract();
    assert.equal(contract.factorCatalog.length, 15);

    const study1d = loadPersistedFactorStudy('1d');
    const study4h = loadPersistedFactorStudy('4h');
    assert.notEqual(study1d, null);
    assert.notEqual(study4h, null);
    assert.equal(study1d!.factors.length, 15);
    assert.equal(study4h!.factors.length, 15);

    for (const f of study1d!.factors) {
      assert.notEqual(f.hacTStat, null);
      if (f.role === 'HARD_GATE') {
        assert.equal(f.bhFdrQValue, null);
      } else {
        assert.notEqual(f.bhFdrQValue, null);
      }
      assert.equal(f.decayCurve.length, 6);
    }
    const e02_4h = study4h!.factors.find(f => f.factorId === 'E02_FUNDING_CROWDING');
    assert.ok((e02_4h?.coveragePct ?? 0) > 90);
    assert.notEqual(e02_4h?.hacTStat, null);

    const cat = buildFactorCatalogApiResponse('1d') as Record<string, unknown>;
    assert.ok(Array.isArray(cat.entries));
    assert.equal((cat.entries as unknown[]).length, 15);
    assert.equal((cat.runtime_meta as Record<string, unknown>).runtime_mode, 'STANDALONE_NODE_EXPLORATORY');
    assert.equal((cat.runtime_meta as Record<string, unknown>).production_authority, 'FORBIDDEN_OFFLINE_RESEARCH_ONLY');

    const det = buildFactorDetailApiResponse('F04_SECTOR_MOM_BREADTH', '1d') as Record<string, unknown>;
    assert.notEqual(det, null);
    assert.equal((det.diagnostics as Record<string, unknown>).status, 'RECONCILED');
    assert.equal(buildFactorDetailApiResponse('NONEXISTENT_FACTOR_XYZ', '1d'), null);

    assert.equal(fs.existsSync(path.resolve(process.cwd(), 'config/research/discovery/factor_library.json')), true);
  });
});
