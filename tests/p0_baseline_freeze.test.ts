import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ResearchService } from '../src/server/services/ResearchService.js';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { BaselineService } from '../src/server/services/BaselineService.js';

describe('P0 Baseline Freeze & Delivery Evidence Verification', () => {
  it('generates a frozen BaselineManifest with SHA-256 fingerprints across dependencies and contracts', () => {
    const research = new ResearchService();
    const governance = new GovernanceService();
    const baseline = new BaselineService(research, governance);

    const manifest = baseline.generateBaselineManifest();

    assert.ok(manifest.manifest_id.startsWith('BASELINE-P0-'));
    assert.equal(manifest.applet_id, '8f24b8e4-7dba-4db1-8de6-8321db29eeb0');
    assert.equal(manifest.version, '1.0.0');

    // Verify dependencies fingerprint
    assert.equal(manifest.dependencies_fingerprint.package_json_sha256.length, 64);
    assert.equal(manifest.dependencies_fingerprint.lockfile_present, true);
    assert.equal(manifest.dependencies_fingerprint.lockfile_sha256.length, 64);

    // Verify all governance contracts fingerprints
    assert.equal(manifest.governance_contracts_fingerprints.length >= 5, true);
    for (const c of manifest.governance_contracts_fingerprints) {
      assert.equal(c.status, 'VERIFIED');
      assert.equal(c.sha256_hash.length, 64);
    }

    // Verify dataset fingerprints
    assert.equal(manifest.dataset_manifests_fingerprints.length >= 3, true);
    for (const ds of manifest.dataset_manifests_fingerprints) {
      assert.equal(ds.sha256_fingerprint.length, 64);
    }

    // Verify non-negotiable governance invariants
    assert.equal(manifest.rules_baseline.production_min_edge_bps, 22.0);
    assert.equal(manifest.rules_baseline.canonical_friction_floor_bps, 18.1);
    assert.equal(manifest.rules_baseline.attempt_cap_per_authorization, 1);
    assert.equal(manifest.rules_baseline.fail_closed_mode, true);
    assert.equal(manifest.rules_baseline.real_trading_eligible, false);
    assert.equal(manifest.rules_baseline.certified_candidate, 'NONE');
  });

  it('passes baseline integrity verification on unmodified canonical workspace', () => {
    const research = new ResearchService();
    const governance = new GovernanceService();
    const baseline = new BaselineService(research, governance);

    const report = baseline.verifyIntegrity();

    assert.equal(report.status, 'BASELINE_PASS');
    assert.equal(report.all_components_intact, true);
    assert.equal(report.tampered_components.length, 0);
    assert.equal(report.rules_aligned, true);
    assert.match(report.evidence_summary, /All contracts, dependencies/);
  });

  it('fails verification and flags violation if production 22.0 bps gate is altered', () => {
    const research = new ResearchService();
    const governance = new GovernanceService();
    const baseline = new BaselineService(research, governance);

    // Mock tampering of the governance rule
    const originalGetRules = baseline.getGovernanceRules.bind(baseline);
    baseline.getGovernanceRules = () => {
      const r = originalGetRules();
      r.production_min_edge_bps = 15.0; // Tampered!
      return r;
    };

    const report = baseline.verifyIntegrity();
    assert.equal(report.status, 'BASELINE_VIOLATED');
    assert.equal(report.rules_aligned, false);
    assert.ok(report.tampered_components.some(t => t.includes('production_min_edge_bps')));
  });

  it('fails verification if attempt cap is altered from 1', () => {
    const research = new ResearchService();
    const governance = new GovernanceService();
    const baseline = new BaselineService(research, governance);

    // Mock tampering of attempt cap
    const originalGetRules = baseline.getGovernanceRules.bind(baseline);
    baseline.getGovernanceRules = () => {
      const r = originalGetRules();
      r.attempt_cap_per_authorization = 5; // Tampered!
      return r;
    };

    const report = baseline.verifyIntegrity();
    assert.equal(report.status, 'BASELINE_VIOLATED');
    assert.equal(report.rules_aligned, false);
    assert.ok(report.tampered_components.some(t => t.includes('attempt_cap')));
  });
});
