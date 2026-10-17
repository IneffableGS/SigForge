import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ResearchService } from '../src/server/services/ResearchService.js';
import { ResearchP1Service } from '../src/server/services/ResearchP1Service.js';

describe('P1 Research Credibility & Validation Tests', () => {
  it('manages pre-registered hypotheses and enforces trial budgets to prevent p-hacking', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    const hypotheses = p1.getPreRegisteredHypotheses();
    assert.equal(hypotheses.length >= 3, true);

    const hrC1 = p1.getPreRegisteredHypothesis('HR-C1');
    assert.ok(hrC1);
    assert.equal(hrC1.target_symbol, 'SOLUSDT');
    assert.equal(hrC1.max_allowable_tuning_trials, 10);
    assert.ok(hrC1.consumed_tuning_trials <= hrC1.max_allowable_tuning_trials);
    assert.equal(hrC1.status, 'FALSIFIED');
  });

  it('guarantees zero-leakage Purged & Embargoed Walk-Forward temporal isolation', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    const folds = p1.generatePurgedWalkForwardFolds('SOLUSDT', 'HR-C1');
    assert.equal(folds.length, 3);

    for (const fold of folds) {
      assert.equal(fold.purge_window.duration_hours, 24);
      assert.equal(fold.embargo_window.duration_hours, 12);
      assert.ok(fold.train_window.end_utc <= fold.purge_window.start_utc);
      assert.ok(fold.purge_window.end_utc <= fold.embargo_window.start_utc);
      assert.ok(fold.embargo_window.end_utc <= fold.oos_window.start_utc);
      // Net edge fails hurdle truthfully because net edge < 22 bps
      assert.equal(fold.passed_hurdle, false);
      assert.ok(fold.oos_net_edge_bps < 22.0);
    }

    const isLeakageFree = p1.validateZeroLeakage(folds);
    assert.equal(isLeakageFree, true);
  });

  it('detects and rejects temporal leakage if purge or embargo windows are violated', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    const folds = p1.generatePurgedWalkForwardFolds('SOLUSDT', 'HR-C1');

    // Introduce artificial leakage: train_end penetrates into OOS window
    const leakedFolds = JSON.parse(JSON.stringify(folds));
    leakedFolds[0].train_window.end_utc = '2026-03-10T00:00:00Z'; // Past purge start!

    const isLeakageFree = p1.validateZeroLeakage(leakedFolds);
    assert.equal(isLeakageFree, false);
  });

  it('computes Deflated Sharpe Ratio (DSR) and penalizes backtest overfitting from multiple trials', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    // Single trial baseline: SR = 1.45, 1 trial
    const singleTrial = p1.computeDeflatedSharpe(1.45, 1, 3168);
    assert.equal(singleTrial.number_of_trials, 1);
    assert.equal(singleTrial.expected_maximum_sharpe, 0.0);
    assert.ok(singleTrial.deflated_sharpe_ratio > 0.9);

    // Multiple trials penalty: same SR = 1.45, but after 100 trials of p-hacking
    const multiTrial = p1.computeDeflatedSharpe(1.45, 100, 3168);
    assert.equal(multiTrial.number_of_trials, 100);
    // Expected maximum Sharpe increases to ~3.0 under 100 trials null hypothesis
    assert.ok(multiTrial.expected_maximum_sharpe > 2.5);
    // DSR plummets because 1.45 is statistically indistinguishable from max noise of 100 trials!
    assert.ok(multiTrial.deflated_sharpe_ratio < singleTrial.deflated_sharpe_ratio);
  });

  it('evaluates market regime stratification and enforces >= 22.0 bps hurdle per regime', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    const regimes = p1.evaluateRegimeStratification('HR-C1');
    assert.equal(regimes.length, 4);

    const trending = regimes.find(r => r.regime === 'trending');
    const ranging = regimes.find(r => r.regime === 'ranging');
    assert.ok(trending);
    assert.ok(ranging);

    // Because trending net edge is 13.4 bps (< 22.0 bps threshold), it must fail the hurdle
    assert.equal(trending.passed_regime_hurdle, false);
    assert.equal(ranging.passed_regime_hurdle, false);
  });

  it('builds an immutable end-to-end cryptographic evidence chain from dataset to ADR-0514 verdict', () => {
    const research = new ResearchService();
    const p1 = new ResearchP1Service(research);

    const chain = p1.generateEndToEndEvidenceChain('HR-C1');

    assert.ok(chain.evidence_chain_id.startsWith('EVID-CHAIN-HR-C1-'));
    assert.equal(chain.dataset_manifest_ref.symbol, 'SOLUSDT');
    assert.equal(chain.dataset_manifest_ref.pit_compliant, true);
    assert.equal(chain.purged_walkforward_summary.zero_leakage_verified, true);
    assert.equal(chain.adr0514_verdict.minimum_net_edge_required_bps, 22.0);
    assert.equal(chain.adr0514_verdict.production_candidate_eligible, false);
    assert.ok(chain.chain_integrity_signature.startsWith('SIG-CHAIN-'));
  });
});
