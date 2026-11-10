import { useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';

/** The layered certification standard (cert-v2, CHG-2026-11-012) as GET /api/research/cost-model returns it. */
export interface CertificationStandard {
  rules_version: string;
  criteria: string[];
  min_samples: number;
  dsr_min: number;
  /** null when the confirmatory registry cannot be trusted (the DSR criterion is then UNKNOWN). */
  dsr_trials: number | null;
  sharpe_annualized_min: number;
  cost_stress_multiplier: number;
}

/** Alpha validity claim gate thresholds (ADR-0514, claim_policy_v1) as the backend's ClaimPolicy. */
export interface ClaimPolicy {
  sample_n_min: number;
  ic_ir_min: number;
  hit_rate_min: number;
  stability_min: number;
  ci_level: number;
  ci_lower_bound_min: number;
  min_oos_cycles: number;
  bootstrap_r: number;
  version: string;
}

/** GET /api/research/cost-model: production constants plus the certification standard. */
export interface CostModel {
  production_min_edge_bps: number;
  conservative_cost_bps?: number;
  edge_buffer_bps?: number;
  validated_order_notional_usdt?: number;
  certification_standard?: CertificationStandard;
  claim_policy?: ClaimPolicy;
  source: string;
}

/**
 * The certification constants, read once per mount from the backend so no view keeps its own copy.
 * null until (or unless) the backend answers; views then show "--".
 */
export function useCostModel(): CostModel | null {
  const [costModel, setCostModel] = useState<CostModel | null>(null);
  useEffect(() => {
    let alive = true;
    apiFetch('/api/research/cost-model')
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (alive) setCostModel(data);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);
  return costModel;
}
