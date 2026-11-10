/**
 * Strategy-lifecycle shapes as the /api/lifecycle/* bridge returns them (src/sigforge/api/bridge_lifecycle.py).
 * Fields the Python runtime does not measure arrive as null and render as "--"; nothing here is seeded.
 */

/** GET /api/lifecycle/decay `decay_trackers[]`: the real AlphaDecayMonitor per (symbol, regime). */
export interface AlphaDecayTracker {
  /** '<symbol>|<regime>' of the AlphaDecayMonitor tracker. */
  tracker_id: string;
  hypothesis_id: string | null;
  strategy_identity: string | null;
  symbol: string;
  regime: string;
  /** What the monitor measures: signal IC or hit rate, never net edge in bps. */
  metric: string | null;
  decay_value: number | null;
  ic: number | null;
  hit_rate: number | null;
  sample_count: number;
  min_samples: number;
  window_days: number | null;
  halt_threshold: number | null;
  decay_status: 'HEALTHY' | 'DECAYING' | 'INSUFFICIENT';
  decay_status_rule: string;
  last_evaluated_at_utc: string;
  // null: the monitor measures signal IC, not net edge in bps.
  baseline_net_edge_bps: number | null;
  current_realized_edge_bps: number | null;
  revocation_reference: string | null;
}

/** GET /api/lifecycle/drift `model_lifecycle[]`: ModelLifecycleRegistry states. */
export interface ModelLifecycleEntry {
  model_id: string;
  lifecycle_state: string;
  event_count: number;
  last_event: Record<string, unknown> | null;
  /** null: the runtime records no decay / OOS IC / walk-forward inputs per model. */
  health: boolean | null;
  health_reason: string | null;
}

/** GET /api/lifecycle/knowledge-base `knowledge[]`: killed hypotheses from the Alpha Knowledge Graph. */
export interface FalsificationKnowledgeEntry {
  failure_id: string;
  hypothesis_id: string;
  /** The hypothesis source (factor id). */
  factor_name: string;
  /** The ledger's kill reason code, e.g. IC_BELOW_RANGE. */
  failure_category: string;
  falsified_at_utc: string | null;
  rejection_root_cause: string | null;
  effective_regime: string | null;
  measured_regime: string | null;
  ic_mean: number | null;
  normalized_ic_mean: number | null;
}

/** GET /api/lifecycle/knowledge-base `sources_exhausted[]` (derived, never persisted). */
export interface SourceExhaustion {
  source: string;
  killed_count: number;
  survivor_count: number;
  killed_hypothesis_ids: string[];
  survivor_hypothesis_ids: string[];
  exhausted: boolean;
}

/** GET /api/lifecycle/recommendations `recommendations[]`: DraftStore entries awaiting `sf alpha approve`. */
export interface ExperimentRecommendation {
  recommendation_id: string;
  parent_hypothesis_id: string | null;
  proposed_variation: string;
  source: string;
  symbol: string | null;
  target_regime: string | null;
  rationale: string | null;
  requires_human_approval: true;
  approval_status: 'PENDING_HUMAN_APPROVAL' | 'APPROVED' | 'DISMISSED' | string;
  review_state: string;
  machine_generated: boolean;
  author_of_record: string | null;
  batch_id: string | null;
}
