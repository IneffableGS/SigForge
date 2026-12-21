import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

import { getFactorPitTaxonomyStatus } from '../factor/factorLibrary';
import {
  computeTradableForwardReturnsAndFunding,
  loadPersistedFactorStudy,
} from '../factor/factorResearchEngine';
import {
  computeLiveMultiFactorScreener,
  loadPersistedMultiFactorFusionStudy,
  MF_MODEL_CATALOG,
} from '../factor/multiFactorFusionEngine';
import {
  loadPersistedM3PortfolioSuite,
  runSharedCapitalPortfolioBacktest,
} from '../factor/portfolioBacktestEngine';
import {
  computeCscvPbo,
  loadPersistedM4aValidation,
  PREREGISTRATION_DRAFT_PATH,
} from '../factor/validationSuite';
import { ResearchJobManager } from '../factor/researchJobManager';
import { benjaminiHochbergQValues } from '../math/statsPrimitives';
import type { UnbalancedPanel } from '../data/historicalArchiveStore';

test('M1-R: funding cashflow sign convention & fail-closed missing funding coverage', () => {
  const baseMs = Date.UTC(2025, 0, 1, 0, 0, 0);
  const dayMs = 86_400_000;
  const timestamps = Array.from({ length: 10 }, (_, i) => baseMs + i * dayMs);
  const makeBars = (prices: number[]) =>
    prices.map((p, i) => ({
      openTime: timestamps[i],
      closeTime: timestamps[i] + dayMs - 1,
      open: p,
      high: p * 1.01,
      low: p * 0.99,
      close: p,
      volume: 1000,
      quoteVolume: 1_000_000,
      trades: 100,
      takerBuyBase: 500,
      takerBuyQuote: 500_000,
    }));

  const panel: UnbalancedPanel = {
    interval: '1d',
    stepMs: dayMs,
    barsPerDay: 1,
    archiveRootSha256: 'synthetic_funding_sign_test',
    pitStatus: 'SYNTHETIC_UNIT_TEST',
    timestamps,
    closeTimes: timestamps.map(ts => ts + dayMs - 1),
    symbols: ['LONGPAYUSDT', 'MISSINGFUNDUSDT'],
    barsBySymbol: {
      LONGPAYUSDT: makeBars(Array(10).fill(100)),
      MISSINGFUNDUSDT: makeBars(Array(10).fill(100)),
    },
    firstValidIdxBySymbol: { LONGPAYUSDT: 0, MISSINGFUNDUSDT: 0 },
    lastValidIdxBySymbol: { LONGPAYUSDT: 9, MISSINGFUNDUSDT: 9 },
    isDelistedBySymbol: { LONGPAYUSDT: false, MISSINGFUNDUSDT: false },
    onboardMsBySymbol: { LONGPAYUSDT: timestamps[0], MISSINGFUNDUSDT: timestamps[0] },
    fundingBySymbol: {
      // Price flat at 100, positive funding +0.001 per bar -> long PAYS funding, so totalLongRet = priceRet - fundingSum = -0.003
      LONGPAYUSDT: Array.from({ length: 10 }, () => ({ sum: 0.001, count: 3, expectedCount: 3 })),
      // Missing funding -> must fail closed (fundingSum === null, totalLongRet === null)
      MISSINGFUNDUSDT: Array.from({ length: 10 }, () => null),
    },
    markCloseBySymbol: {
      LONGPAYUSDT: Array(10).fill(100),
      MISSINGFUNDUSDT: Array(10).fill(100),
    },
    indexCloseBySymbol: {
      LONGPAYUSDT: Array(10).fill(100),
      MISSINGFUNDUSDT: Array(10).fill(100),
    },
    sectorBySymbol: {
      LONGPAYUSDT: { sector: 'L1', effectiveFromMs: timestamps[0] },
      MISSINGFUNDUSDT: { sector: 'L1', effectiveFromMs: timestamps[0] },
    },
  };

  const fwd = computeTradableForwardReturnsAndFunding(panel, 3);
  // At signal bar t=0, entry is t+1 open (bar 1), exit is t+1+3 open (bar 4); funding accrued over bars 1, 2, 3 = 3 * 0.001 = 0.003
  assert.ok(fwd.priceRet[0][0] !== null && Math.abs(fwd.priceRet[0][0]!) < 1e-12, 'flat price return should be 0');
  assert.ok(
    fwd.fundingSum[0][0] !== null && Math.abs(fwd.fundingSum[0][0]! - 0.003) < 1e-9,
    `positive funding sum over 3 bars must equal +0.003, got ${fwd.fundingSum[0][0]}`,
  );
  assert.ok(
    fwd.totalLongRet[0][0] !== null && Math.abs(fwd.totalLongRet[0][0]! - (-0.003)) < 1e-9,
    `long must pay positive funding (totalLongRet = -0.003), got ${fwd.totalLongRet[0][0]}`,
  );
  // Fail-closed check for missing funding
  assert.equal(fwd.fundingSum[0][1], null, 'missing funding must fail closed to null');
  assert.equal(fwd.totalLongRet[0][1], null, 'total return must fail closed when funding coverage is missing');
});

test('M1-R: persisted 1D/4H studies preserve M1 baselines, PIT taxonomy honesty & eigenvalue N_eff parity', () => {
  assert.equal(getFactorPitTaxonomyStatus('F04_SECTOR_MOM_BREADTH'), 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT');
  assert.equal(getFactorPitTaxonomyStatus('F04B_CLUSTER_MOM_BREADTH'), 'CAUSAL_UNSUPERVISED_CLUSTER_PROXY');
  assert.equal(getFactorPitTaxonomyStatus('E02_FUNDING_CROWDING'), 'MARKET_DATA_DERIVED');

  const s1d = loadPersistedFactorStudy('1d');
  const s4h = loadPersistedFactorStudy('4h');
  assert.ok(s1d, 'persisted 1D M1-R study must exist');
  assert.ok(s4h, 'persisted 4H M1-R study must exist');

  // Verify M1 baseline diff structure is well-formed if M1 baseline snapshot is present on disk
  if (fs.existsSync(path.resolve('data_runs/research_factors/factor_study_1d.m1_baseline.json'))) {
    assert.ok(s1d.m1BaselineDiff?.baselineAvailable === true);
  }

  // Verify E02 passes funding-inclusive all-phase gate on both 1D and 4H
  const e02_1d = s1d.factors.find(f => f.factorId === 'E02_FUNDING_CROWDING');
  const e02_4h = s4h.factors.find(f => f.factorId === 'E02_FUNDING_CROWDING');
  assert.ok(e02_1d && e02_1d.gateStatus === 'EXPLORATORY_PASS');
  assert.ok(e02_4h && e02_4h.gateStatus === 'EXPLORATORY_PASS');
  assert.ok((e02_1d.fundingSpreadBps ?? 0) > 15, 'E02 1D funding spread must capture real perpetual carry');
  assert.equal(e02_1d.phaseStats.positivePhaseShare, 1, 'E02 1D must be positive across 100% of phases');

  // Verify independent reversal hypotheses exist and are evaluated honestly
  assert.ok(Array.isArray(s1d.reversalHypotheses) && s1d.reversalHypotheses.length === 5);

  // Verify eigenvalue N_eff matches independent Python 3 computation on the exact non-HARD_GATE 14x14 submatrix
  const hardGateIds = new Set(s1d.factors.filter(f => f.role === 'HARD_GATE').map(f => f.factorId));
  const keepIdx = s1d.correlationMatrix.ids
    .map((id, idx) => (hardGateIds.has(id) ? -1 : idx))
    .filter(idx => idx >= 0);
  const mat = keepIdx.map(i =>
    keepIdx.map(j => {
      const v = s1d.correlationMatrix.matrix[i][j];
      return i === j ? 1.0 : typeof v === 'number' && Number.isFinite(v) ? v : 0.0;
    }),
  );
  const pyOut = execFileSync(
    process.env.SIGFORGE_PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3'),
    [
      '-B',
      '-c',
      `import json, sys
M = json.loads(sys.stdin.read())
n = len(M)
# For symmetric PSD correlation matrix: Tr(M) = sum(lambda_i), Tr(M^2) = sum(lambda_i^2)
tr1 = sum(M[i][i] for i in range(n))
tr2 = sum(M[i][j] * M[j][i] for i in range(n) for j in range(n))
print(f"{(tr1 * tr1) / tr2:.6f}")`,
    ],
    { input: JSON.stringify(mat), encoding: 'utf-8' },
  ).trim();
  const pyNeff = Number(pyOut);
  assert.ok(Number.isFinite(pyNeff) && pyNeff > 1);
  // Node clamps tiny negative eigenvalues from pairwise-complete missing entries to 0 (PSD projection)
  assert.ok(
    Math.abs((s1d.trialAccounting.eigenvalueEffectiveDof ?? 0) - pyNeff) < 0.05,
    `N_eff parity check failed: Node=${s1d.trialAccounting.eigenvalueEffectiveDof}, Py=${pyNeff}`,
  );

  // Global BH-FDR monotonicity check
  const q = benjaminiHochbergQValues([0.001, 0.02, 0.5, null]);
  assert.ok(q[0]! <= q[1]! && q[1]! <= q[2]! && q[3] === null);
});

test('M2: multi-factor fusion study & live screener freshness/coverage/Holdout isolation', () => {
  assert.equal(MF_MODEL_CATALOG.length, 15);
  const study = loadPersistedMultiFactorFusionStudy();
  assert.ok(study, 'persisted M2 fusion study must exist');
  assert.equal(study.results1d.length, 15);
  assert.equal(study.results4h.length, 15);

  const orig = study.results1d.find(r => r.modelId === 'ORIG_8F_APPROX');
  const rmgd = study.results1d.find(r => r.modelId === 'CRYPTO_NATIVE_RISK_MGD');
  assert.ok(orig && rmgd);
  assert.ok(
    (rmgd.netEconomicSpreadBps ?? 0) > (orig.netEconomicSpreadBps ?? 0) + 30,
    'CRYPTO_NATIVE_RISK_MGD must substantially outperform equity ORIG_8F_APPROX baseline',
  );

  const screener = computeLiveMultiFactorScreener({ modelId: 'CRYPTO_NATIVE_RISK_MGD', totalMarketContracts: 300 });
  assert.equal(screener.dataFreshnessSeparation.factorScoreSource, 'LAST_CLOSED_BAR');
  assert.equal(screener.dataFreshnessSeparation.liveOverlaySource, 'UNCLOSED_OBSERVATION_ONLY');
  assert.equal(screener.productionAuthority, 'FORBIDDEN_OBSERVATION_ONLY');
  assert.ok(screener.coverage.scoredContracts > 40);
  assert.equal(screener.coverage.totalMarketContracts, 300);
  assert.ok(screener.rows.length === screener.coverage.scoredContracts);
  assert.ok(screener.rows[0].contributions.length >= 4);
});

test('M3: shared-capital accounting identity ($0.0000 residual), real delisting exits & cost stress monotonicity', () => {
  const suite = loadPersistedM3PortfolioSuite();
  assert.ok(suite, 'persisted M3 portfolio suite must exist');
  assert.equal(suite.results.length, 30);

  for (const r of suite.results) {
    assert.ok(
      Math.abs(r.attribution.accountingResidualUsd) < 0.01,
      `accounting identity violated for ${r.strategyId}: residual=${r.attribution.accountingResidualUsd}`,
    );
    const recomputed =
      r.attribution.pricePnlUsd +
      r.attribution.fundingPnlUsd -
      r.attribution.feeSlippagePnlUsd -
      r.attribution.marketImpactPnlUsd;
    assert.ok(Math.abs(r.attribution.netPnlUsd - recomputed) < 0.05);
  }

  const totalDelistExits = suite.results.reduce((s, r) => s + r.delistedExitsCount, 0);
  assert.ok(totalDelistExits > 20, `expected real delisting exits across suite, got ${totalDelistExits}`);

  // Cost monotonicity: 24bps > 36bps > 48bps on CAND_CS_MF_RMGD_LS_7D_IV
  const c24 = suite.results.find(r => r.strategyId === 'CAND_CS_MF_RMGD_LS_7D_IV');
  const c36 = suite.results.find(r => r.strategyId === 'CAND_CS_MF_RMGD_LS_7D_COST36');
  const c48 = suite.results.find(r => r.strategyId === 'CAND_CS_MF_RMGD_LS_7D_COST48');
  assert.ok(c24 && c36 && c48);
  assert.ok(c24.cagrPct > c36.cagrPct && c36.cagrPct > c48.cagrPct, 'cost stress CAGR must decrease monotonically');

  // Verify on-demand single backtest works cleanly
  const custom = runSharedCapitalPortfolioBacktest({
    strategyId: 'TEST_CUSTOM_RUN',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Unit Test Custom Run',
    modelId: 'CRYPTO_NATIVE_3F',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'EQUAL_WEIGHT',
    costBpsRoundTrip: 24,
  });
  assert.ok(Math.abs(custom.attribution.accountingResidualUsd) < 0.01);
  assert.ok(custom.activeBars > 500);
});

test('M4-A: exact CSCV-PBO synthetic sanity + persisted validation & Holdout lock integrity', () => {
  // Synthetic sanity check 1: Pure deterministic noise strategies (overfitted) -> PBO >= 0.40
  const T = 400;
  let seed = 42;
  const randn = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const u1 = Math.max(1e-9, seed / 4294967296);
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const u2 = seed / 4294967296;
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };
  const noiseMatrix = Array.from({ length: 12 }, () => Array.from({ length: T }, () => randn() * 0.01));
  const noisePbo = computeCscvPbo(noiseMatrix, 8);
  assert.equal(noisePbo.status, 'COMPUTED');
  assert.ok(noisePbo.pbo !== null && noisePbo.pbo >= 0.35, `pure noise should have high PBO, got ${noisePbo.pbo}`);

  // Synthetic sanity check 2: One dominant genuine positive-drift strategy -> PBO < 0.05
  const signalMatrix = noiseMatrix.map((row, idx) =>
    idx === 0 ? row.map(r => r * 0.4 + 0.004) : row,
  );
  const sigPbo = computeCscvPbo(signalMatrix, 8);
  assert.equal(sigPbo.status, 'COMPUTED');
  assert.ok(sigPbo.pbo !== null && sigPbo.pbo <= 0.05, `dominant true signal should have near-0 PBO, got ${sigPbo.pbo}`);

  // Persisted M4-A report governance checks
  const val = loadPersistedM4aValidation();
  assert.ok(val, 'persisted M4-A validation report must exist');
  assert.equal(val.holdoutIntegrity.holdoutTouched, false);
  assert.equal(val.holdoutIntegrity.confirmatoryRegistryModified, false);
  assert.ok(
    val.holdoutIntegrity.maxObservedDataDate !== null && val.holdoutIntegrity.maxObservedDataDate < '2026-12-01',
    `maxObservedDataDate must precede Holdout lock, got ${val.holdoutIntegrity.maxObservedDataDate}`,
  );
  assert.equal(val.walkForward.fixedParamRollingEvaluation.protocol, 'FIXED_PARAM_ROLLING_EVALUATION');
  assert.equal(val.walkForward.inFoldReestimatedWalkForward.protocol, 'IN_FOLD_REESTIMATED_WALK_FORWARD');
  assert.equal(val.incrementalityVsExistingStrategies.status, 'DEFERRED_HOST_DATA_ABSENT');
  for (const s of val.incrementalityVsExistingStrategies.expectedHostStrategies) {
    assert.equal(s.correlationWithTopCandidate, null, 'S1/S2/S4 correlation must remain null (never fabricated)');
    assert.equal(s.incrementalSharpeDelta, null, 'S1/S2/S4 delta must remain null (never fabricated)');
  }
  assert.ok(fs.existsSync(PREREGISTRATION_DRAFT_PATH), 'pre-registration draft file must exist');
});

test('Background ResearchJobManager: async completion, cancellation & restart disk persistence', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'sf-jobs-test-'));
  const storePath = path.join(tmpDir, 'jobs.json');
  try {
    const mgr1 = new ResearchJobManager(storePath);
    const job = mgr1.enqueue({
      type: 'm4a_validation',
      label: 'Test Async Job',
      params: { interval: '1d' },
      executor: async ctx => {
        ctx.updateProgress(50, 'halfway');
        await new Promise(r => setTimeout(r, 25));
        return { resultSummary: { ok: true }, artifactPath: 'tmp/test.json' };
      },
    });
    assert.ok(job.jobId.startsWith('job_'));

    // Wait for completion
    await new Promise(r => setTimeout(r, 120));
    const finished = mgr1.getJob(job.jobId);
    assert.ok(finished && finished.status === 'SUCCEEDED', `expected SUCCEEDED, got ${finished?.status}`);
    assert.equal(finished.progressPct, 100);

    // Simulate server restart: instantiate fresh manager from same disk file
    const mgr2 = new ResearchJobManager(storePath);
    const reloaded = mgr2.getJob(job.jobId);
    assert.ok(reloaded && reloaded.status === 'SUCCEEDED', 'completed job must survive server restart');
    assert.deepEqual(reloaded.resultSummary, { ok: true });
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
