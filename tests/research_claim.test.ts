import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ResearchService } from '../src/server/services/ResearchService.js';
import { DEFAULT_CLAIM_POLICY } from '../src/server/contracts/research.js';

describe('Goal 1: ADR-0514 Alpha Validity Claim Gate Tests', () => {
  const researchService = new ResearchService();

  it('correctly evaluates Phase 10 killed factors as FALSIFIED', () => {
    // Phase 10 real factor: ret_4h had negative normalized IC (-0.012)
    const verdictRet4h = researchService.evaluateClaimGate('HYP-FACTOR-RET4H');
    assert.equal(verdictRet4h.verdict, 'FALSIFIED');
    assert.equal(verdictRet4h.is_zero_write, true);
    assert.match(verdictRet4h.reasons[0], /FALSIFIED/);

    // Phase 10 real factor: vol_24h had negative normalized IC (-0.028)
    const verdictVol24h = researchService.evaluateClaimGate('HYP-FACTOR-VOL24H');
    assert.equal(verdictVol24h.verdict, 'FALSIFIED');
    assert.equal(verdictVol24h.is_zero_write, true);

    // Phase 10 real factor: ret_24h had IC 0.004 which falls inside noise band [-0.015, 0.015]
    const verdictRet24h = researchService.evaluateClaimGate('HYP-FACTOR-RET24H');
    assert.equal(verdictRet24h.verdict, 'FALSIFIED');
  });

  it('returns INSUFFICIENT for unknown hypothesis or missing data', () => {
    const verdictUnknown = researchService.evaluateClaimGate('HYP-UNKNOWN-999');
    assert.equal(verdictUnknown.verdict, 'INSUFFICIENT');
    assert.equal(verdictUnknown.evaluated_evidence_count, 0);
  });

  it('truthfully reports CERTIFIED_CANDIDATE = NONE with 22.0 bps threshold', () => {
    const cert = researchService.getCertificationRecord();
    assert.equal(cert.status, 'NONE');
    assert.equal(cert.min_production_edge_bps, 22.0);
    assert.equal(cert.candidate_id, null);
  });

  it('guarantees PIT compliance and dataset manifests with fingerprints', () => {
    const datasets = researchService.getDatasets();
    assert.equal(datasets.length >= 3, true);
    for (const ds of datasets) {
      assert.equal(ds.timezone, 'UTC');
      assert.equal(ds.pit_compliant, true);
      assert.match(ds.fingerprint, /^[a-f0-9]{64}$/);

      // Verify canonical SHA-256 calculation matches stored fingerprint
      const computed = researchService.computeManifestFingerprint(ds);
      assert.equal(ds.fingerprint, computed);

      // Validate manifest through validation gate
      const validation = researchService.validateDatasetManifest(ds);
      assert.equal(validation.valid, true);
      assert.equal(validation.pit_compliant, true);
    }
  });

  it('rejects dataset manifest with non-UTC timezone or invalid time range', () => {
    const invalidManifest = {
      dataset_id: 'DS-BAD',
      symbol: 'BTCUSDT',
      market_type: 'USDT_FUTURES' as const,
      timeframe: '1h',
      fingerprint: 'e4cf31116ffe2258df6f4daec2253dd94caa0fd863e8ac6289092fafde64f0e7',
      timezone: 'EST' as any,
      start_time_utc: '2026-05-01T00:00:00Z',
      end_time_utc: '2026-01-01T00:00:00Z', // start > end
      row_count: 0,
      data_version: 'v1',
      pit_compliant: true,
    };
    const res = researchService.validateDatasetManifest(invalidManifest);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some(e => e.includes('UTC')));
    assert.ok(res.errors.some(e => e.includes('temporal range')));
    assert.ok(res.errors.some(e => e.includes('row_count')));
  });

  it('validates research run temporal disjointness and rejects lookahead bias', () => {
    // 1. Valid disjoint run
    const validRun = researchService.getResearchRuns()[0];
    const validCheck = researchService.validateResearchRun(validRun);
    assert.equal(validCheck.valid, true);
    assert.equal(validCheck.is_disjoint, true);

    // 2. Overlapping run with look-ahead leakage (val window overlaps train window)
    const leakingRun = {
      run_id: 'RUN-LEAK',
      dataset_id: 'DS-TEST',
      timestamp_utc: '2026-08-01T00:00:00Z',
      config_fingerprint: 'cf-1234',
      train_window: { start: '2026-01-01T00:00:00Z', end: '2026-05-01T00:00:00Z' },
      val_window: { start: '2026-04-15T00:00:00Z', end: '2026-06-15T00:00:00Z' }, // Overlaps train!
      oos_window: { start: '2026-06-15T00:00:00Z', end: '2026-08-01T00:00:00Z' },
      is_oos_disjoint: false,
      code_version: 'test@123',
    };
    const leakCheck = researchService.validateResearchRun(leakingRun);
    assert.equal(leakCheck.valid, false);
    assert.equal(leakCheck.is_disjoint, false);
    assert.ok(leakCheck.errors.some(e => e.includes('Look-ahead leakage')));
  });

  it('validates canonical cost model (18.1 bps floor) and where 22.0 bps gate acts', () => {
    const costModel = researchService.getCostModel();
    // 1. Cost model parameters
    assert.equal(costModel.taker_fee_bps * 2, 10.0); // 10 bps roundtrip fee
    assert.equal(costModel.assumed_spread_bps * 2, 4.0); // 4 bps roundtrip spread
    assert.equal(costModel.assumed_slippage_bps * 2, 4.0); // 4 bps roundtrip slippage
    assert.equal(costModel.precision_buffer_bps, 0.1);
    assert.equal(costModel.base_round_trip_cost_bps, 18.1); // Exactly 18.1 bps base friction

    // 2. Strategy with 25.0 bps gross alpha:
    // Net edge = 25.0 - 18.1 = 6.9 bps
    // With N=52 and std=20, 95% CI lower = 6.9 - 1.645*(20/sqrt(52)) = 2.34 bps
    // This MUST FAIL the 22.0 bps production certification gate!
    const subEdge = researchService.assessEconomicEdge({
      gross_edge_bps: 25.0,
      sample_count: 52,
      std_dev_bps: 20.0,
    });
    assert.equal(subEdge.net_edge_bps, 6.9);
    assert.equal(subEdge.meets_certification_threshold, false);
    assert.ok(subEdge.failure_reasons.some(r => r.includes('22.0 bps threshold')));

    // 3. Strategy with insufficient samples (< 50) fails certification regardless of edge
    const smallSample = researchService.assessEconomicEdge({
      gross_edge_bps: 60.0,
      sample_count: 30, // < 50
    });
    assert.equal(smallSample.meets_certification_threshold, false);
    assert.ok(smallSample.failure_reasons.some(r => r.includes('minimum 50 samples')));

    // 4. Candidate certification evaluation: truthfully keeps status NONE
    const certResult = researchService.evaluateCandidateCertification({
      candidate_id: 'CANDIDATE-CANONICAL-001',
      gross_edge_bps: 25.0,
      sample_count: 52,
    });
    assert.equal(certResult.status, 'NONE');
    assert.equal(certResult.candidate_id, null);
    assert.equal(certResult.min_production_edge_bps, 22.0);
    assert.equal(certResult.min_sample_count, 50);
    assert.match(certResult.evaluation_details!.verdict_reason, /22.0 bps/);
  });
});
