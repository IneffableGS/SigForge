/**
 * SigForge Canonical Contracts - Baseline Manifest & Integrity Specification
 * Scope: freeze baseline and establish trustworthy delivery evidence
 */

export interface ComponentFingerprint {
  component_name: string;
  file_path: string;
  sha256_hash: string;
  status: 'VERIFIED' | 'TAMPERED' | 'MISSING';
}

export interface GovernanceBaselineRules {
  production_min_edge_bps: number; // per-trade gross fallback, see GET /api/research/cost-model
  canonical_friction_floor_bps: number; // legacy; backend conservative cost is conservative_cost_bps (17)
  attempt_cap_per_authorization: number; // 1 mandatory
  fail_closed_mode: boolean; // true mandatory
  real_trading_eligible: boolean; // false until certified
  certified_candidate: string; // 'NONE'
}

export interface BaselineManifest {
  manifest_id: string;
  applet_id: string;
  version: string;
  generated_at_utc: string;
  git_status_declaration: {
    has_git_repo: boolean;
    commit_or_revision: string;
    note: string;
  };
  dependencies_fingerprint: {
    package_json_sha256: string;
    lockfile_present: boolean;
    lockfile_type: string;
    lockfile_sha256: string;
  };
  governance_contracts_fingerprints: ComponentFingerprint[];
  dataset_manifests_fingerprints: {
    manifest_id: string;
    symbol: string;
    timeframe: string;
    sha256_fingerprint: string;
  }[];
  rules_baseline: GovernanceBaselineRules;
  integrity_status: 'P0_FROZEN_VALID' | 'TAMPERED' | 'DRIFTED';
}

export interface BaselineVerificationReport {
  verified_at_utc: string;
  all_components_intact: boolean;
  tampered_components: string[];
  rules_aligned: boolean;
  status: 'BASELINE_PASS' | 'BASELINE_VIOLATED';
  evidence_summary: string;
}
