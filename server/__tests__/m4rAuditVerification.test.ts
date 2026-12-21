import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  computeEffectiveStrategyTrials,
  loadPersistedM4aValidation,
} from '../factor/validationSuite';
import {
  loadPersistedM3PortfolioSuite,
  runSharedCapitalPortfolioBacktest,
} from '../factor/portfolioBacktestEngine';
import {
  computeLiveMultiFactorScreener,
  clearLiveScreenerCache,
} from '../factor/multiFactorFusionEngine';
import { computeDeflatedSharpeRatio } from '../researchContracts';

const ROOT_DIR = path.resolve(process.cwd());

test('M4-R 1: Independent double-entry cash+realized+unrealized ledger reconciles < $0.01 across all 30 M3 strategies', () => {
  const m3 = loadPersistedM3PortfolioSuite();
  assert.ok(m3, 'Persisted M3 portfolio suite must exist');
  assert.equal(m3.results.length, 30);
  assert.equal(m3.engineVersion, 'sigforge.cs_portfolio_engine.v1.1-m4r');

  for (const r of m3.results) {
    assert.ok(
      Math.abs(r.attribution.accountingResidualUsd) < 0.01,
      `Legacy accounting residual exceeded $0.01 on ${r.strategyId}: ${r.attribution.accountingResidualUsd}`,
    );
    assert.ok(
      typeof r.attribution.independentLedgerResidualUsd === 'number' &&
        Math.abs(r.attribution.independentLedgerResidualUsd) < 0.01,
      `Independent double-entry residual exceeded $0.01 on ${r.strategyId}: ${r.attribution.independentLedgerResidualUsd}`,
    );
    assert.ok(
      typeof r.attribution.maxMarginUtilizationPct === 'number' &&
        r.attribution.maxMarginUtilizationPct >= 0 &&
        r.attribution.maxMarginUtilizationPct < 100,
      `Margin utilization out of bounds on ${r.strategyId}`,
    );
    assert.ok(r.attribution.missingFundingAudit, `Missing funding audit absent on ${r.strategyId}`);
    assert.ok(
      r.attribution.missingFundingAudit.missingFundingPosBarSharePct < 1.0,
      `Missing funding share unexpectedly high on ${r.strategyId}`,
    );
    assert.ok(r.tailAndBetaAudit, `Tail/beta audit absent on ${r.strategyId}`);
  }
});

test('M4-R 2: CAUSAL_ICIR_SHRINKAGE fix uses genuine dynamic causal weights in M3 (no silent static degradation)', () => {
  const m3 = loadPersistedM3PortfolioSuite();
  assert.ok(m3);
  const icir = m3.results.find(r => r.strategyId === 'CAND_CS_MF_ICIR_LS_7D_IV');
  assert.ok(icir, 'CAND_CS_MF_ICIR_LS_7D_IV must exist');
  assert.equal(icir.tailAndBetaAudit?.dynamicWeightsUsed, true);

  // Also verify single-run custom API path activates dynamic weights
  const single = runSharedCapitalPortfolioBacktest({
    strategyId: 'TEST_CUSTOM_ICIR_M4R',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Test Custom ICIR',
    modelId: 'CAUSAL_ICIR_SHRINKAGE',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  });
  assert.equal(single.tailAndBetaAudit?.dynamicWeightsUsed, true);
  assert.ok(Math.abs(single.attribution.independentLedgerResidualUsd ?? 999) < 0.01);
});

test('M4-R 3: Validation suite exposes N_eff,strat vs multi-stage DSR, full 4.9y 1D CSCV-PBO & market-neutral Walk-Forward', () => {
  const m4 = loadPersistedM4aValidation();
  assert.ok(m4, 'Persisted M4-A validation must exist');
  assert.equal(m4.engineVersion, 'sigforge.validation_suite.v1.1-m4r');
  assert.equal(m4.holdoutIntegrity.holdoutTouched, false);
  assert.equal(m4.holdoutIntegrity.confirmatoryRegistryModified, false);
  assert.ok(m4.holdoutIntegrity.maxObservedDataDate && m4.holdoutIntegrity.maxObservedDataDate < '2026-12-01');

  assert.ok(m4.strategyTrialAccounting, 'strategyTrialAccounting required');
  assert.ok(
    m4.strategyTrialAccounting.effectiveIndependentStrategyTrials > 1 &&
      m4.strategyTrialAccounting.effectiveIndependentStrategyTrials < m4.strategyTrialAccounting.comparablePoolSize,
  );
  assert.equal(m4.strategyTrialAccounting.rawMultiStageTotalTrials, 165);

  assert.ok(m4.cscvPboDiagnostics, 'cscvPboDiagnostics required');
  assert.equal(m4.cscvPboDiagnostics.full1d49y.status, 'COMPUTED');
  assert.ok(m4.cscvPboDiagnostics.full1d49y.commonDays > m4.cscvPbo.commonDays);
  assert.equal(m4.cscvPboDiagnostics.competitiveSubset1d49y.status, 'COMPUTED');

  assert.ok(m4.walkForwardDiagnostics, 'walkForwardDiagnostics required');
  assert.ok(m4.walkForwardDiagnostics.full49y1dFixedParam.folds.length >= 6);
  assert.ok(m4.walkForwardDiagnostics.marketNeutralPool49y1dInFold.folds.length >= 6);
  assert.ok(m4.walkForwardDiagnostics.discrepancyDiagnosis.includes('truncated'));

  // Monotonicity of DSR as trial count increases: N_eff,strat <= N=30 <= N=60 <= N=165
  for (const row of m4.dsrTable) {
    assert.ok(typeof row.dsrAtNEffStrat === 'number');
    assert.ok(typeof row.dsrAtRecordedTrials === 'number');
    assert.ok(typeof row.dsrAtConservativeTrials === 'number');
    assert.ok(typeof row.dsrAtMultiStageTrials === 'number');
    assert.ok(row.dsrAtNEffStrat >= row.dsrAtRecordedTrials - 1e-6);
    assert.ok(row.dsrAtRecordedTrials >= row.dsrAtConservativeTrials - 1e-6);
    assert.ok(row.dsrAtConservativeTrials >= row.dsrAtMultiStageTrials - 1e-6);
  }
});

test('M4-R 4: Effective strategy trials participation ratio math sanity check', () => {
  // Two identical series + one orthogonal series -> eigenvalues [2, 1, 0] -> N_eff = 9 / 5 = 1.8
  const a = [1, -1, 1, -1, 1, -1, 1, -1];
  const b = [1, 1, -1, -1, 1, 1, -1, -1];
  const res = computeEffectiveStrategyTrials([a, a, b]);
  assert.ok(Math.abs(res.nEff - 1.8) < 1e-3, `Expected N_eff=1.8, got ${res.nEff}`);

  // DSR deterministic reference check
  const sample = Array.from({ length: 200 }, (_, i) => (i % 5 === 0 ? -0.008 : 0.005));
  const d1 = computeDeflatedSharpeRatio(sample, 365, 1);
  const d30 = computeDeflatedSharpeRatio(sample, 365, 30);
  assert.ok(d1.dsrProbability > d30.dsrProbability);
});

test('M4-R 5: Screener enforces 3-mode runtime separation and Holdout firewall', () => {
  clearLiveScreenerCache();
  const replay = computeLiveMultiFactorScreener({
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    mode: 'HISTORICAL_RESEARCH_REPLAY',
    liveTickers: [
      { symbol: 'BTCUSDT', price: 99999, change24hPct: 5, quoteVolume24hUsdt: 1e9, fundingRate: 0.0001 },
    ],
  });
  assert.equal(replay.runtimeBoundary.activeMode, 'HISTORICAL_RESEARCH_REPLAY');
  assert.equal(replay.runtimeBoundary.holdoutFirewallActive, true);
  assert.equal(replay.runtimeBoundary.holdoutLockStatus, 'LOCKED_UNTOUCHED');
  // In pure historical replay mode, live unclosed overlay MUST be suppressed (null)
  assert.ok(replay.rows.every(r => r.livePrice === null));

  const liveObs = computeLiveMultiFactorScreener({
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    mode: 'LIVE_MARKET_OBSERVATION',
    liveTickers: [
      { symbol: 'BTCUSDT', price: 99999, change24hPct: 5, quoteVolume24hUsdt: 1e9, fundingRate: 0.0001 },
    ],
  });
  assert.equal(liveObs.runtimeBoundary.activeMode, 'LIVE_MARKET_OBSERVATION');
  assert.equal(liveObs.runtimeBoundary.liveFeedbackIntoResearchForbidden, true);
});

test('M4-R 6: Pre-M4-R immutable baselines remain intact', () => {
  const baseDir = path.join(ROOT_DIR, 'data_runs/research_factors/pre_m4r_baseline');
  for (const f of [
    'factor_study_1d.latest.json',
    'factor_study_4h.latest.json',
    'm2_fusion_study.latest.json',
    'm3_portfolio_suite.latest.json',
    'm4a_validation.latest.json',
  ]) {
    assert.ok(fs.existsSync(path.join(baseDir, f)), `Immutable baseline missing: ${f}`);
  }
});

test('M4-R 7: Frozen exploratory candidate snapshot and Python parity vectors satisfy schema & governance lock', () => {
  const frozenPath = path.join(ROOT_DIR, 'config/research/cs_mf_crypto_m4r_frozen_candidate.v1.json');
  const parityPath = path.join(ROOT_DIR, 'config/research/m4r_python_parity_vectors.v1.json');
  assert.ok(fs.existsSync(frozenPath), 'Frozen candidate snapshot JSON must exist');
  assert.ok(fs.existsSync(parityPath), 'Python parity vectors JSON must exist');

  const frozen = JSON.parse(fs.readFileSync(frozenPath, 'utf8'));
  assert.equal(frozen.schemaVersion, 'sigforge.m4r_frozen_exploratory_candidate.v1');
  assert.equal(frozen.governanceClassification.researchStatus, 'EXPLORATORY_CANDIDATE');
  assert.equal(frozen.governanceClassification.certificationStatus, 'NOT_CERTIFIED');
  assert.equal(frozen.governanceClassification.productionAuthority, 'FORBIDDEN_OFFLINE_RESEARCH_ONLY');
  assert.equal(frozen.governanceClassification.holdoutTouched, false);
  assert.equal(frozen.governanceClassification.confirmatoryRegistryModified, false);
  assert.equal(frozen.factorCatalogSummary.length, 15);
  assert.equal(frozen.fusionModelCatalogCount, 15);
  assert.equal(frozen.scientificValidationSummary.strategyTrialAccounting.rawMultiStageTotalTrials, 165);
  assert.equal(frozen.scientificValidationSummary.incrementalityVsS1S2S4, 'DEFERRED_HOST_DATA_ABSENT');

  const parity = JSON.parse(fs.readFileSync(parityPath, 'utf8'));
  assert.equal(parity.schemaVersion, 'sigforge.m4r_python_parity_vectors.v1');
  assert.equal(parity.vectors.realArchiveReferenceAnchor.bn1dIndependentLedgerResidualUsd, 0);
  assert.ok(parity.vectors.normalCdf.length >= 5);
  assert.ok(parity.vectors.normalQuantile.length >= 5);
  assert.ok(parity.vectors.neweyWestHac.returns.length >= 100);
});

