/**
 * Strategy-lifecycle shapes as the /api/lifecycle/* bridge returns them (src/sigforge/api/bridge_lifecycle.py).
 * Fields the Python runtime does not measure arrive as null and render as "--"; nothing here is seeded.
 * The decay and drift shapes went with their routes (2026-11-11, CHG-2026-11-066).
 */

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
