import { apiFetch } from '../utils/api';

export type CsMaptStrategyId = 'CS-MAPT-CS' | 'CS-MAPT-INTRA' | 'CS-MAPT-EVT';
export type CsMaptKind = 'cs_mapt_cs' | 'cs_mapt_intra' | 'cs_mapt_evt';
export type DataOrigin =
  | 'REAL_HISTORICAL'
  | 'SYNTHETIC_ENGINEERING'
  | 'ARCHIVED_EVIDENCE'
  | 'TEACHING_SCHEMATIC'
  | 'UNVERIFIED_PROVENANCE'
  | 'NOT_RUN';

export interface ParamOption {
  value: string | number;
  label_zh: string;
  label_en: string;
  blocked?: boolean;
  blocker_code?: string;
}

export interface WorkbenchParamDef {
  id: string;
  group: string;
  tier: 'basic' | 'advanced';
  label_zh: string;
  label_en: string;
  math_symbol: string;
  description_zh: string;
  type: 'enum' | 'number' | 'integer' | 'boolean' | 'multi_enum' | 'weight_map' | 'date' | 'string';
  default: unknown;
  unit: string;
  min: number | null;
  max: number | null;
  step: number | null;
  options: ParamOption[] | null;
  state: 'EDITABLE' | 'DERIVED_READONLY' | 'DATA_BLOCKED' | 'GOVERNANCE_LOCKED';
  blocker_code: string | null;
  blocker_reason_zh: string | null;
  data_source: string;
  warmup_hint: string;
  depends_on: Record<string, unknown> | null;
  consumer: string;
  sensitivity_eligible: boolean;
}

export interface StrategyFormula {
  id: string;
  title_zh: string;
  latex: string;
  linked_params: string[];
  note_zh: string;
}

export interface StrategyPreset {
  preset_id: string;
  name_zh: string;
  name_en: string;
  mode: string;
  values: Record<string, unknown>;
}

export interface EmpiricalVerdict {
  experiment_id: string;
  record_id: string | null;
  status: string;
  trials_consumed: number;
  summary_zh: string;
  retained_candidates: string[];
  evidence_ref: string;
}

export interface IndependentGrantStatus {
  present: boolean;
  active: boolean;
  status: string;
  experiment_id?: string | null;
  owner?: string | null;
  expires?: string | null;
  path: string;
}

export interface BudgetFreezeInfo {
  frozen: boolean;
  reason_code: string;
  frozen_at_utc?: string | null;
  cumulative_trials_at_freeze?: number | null;
  dsr_threshold?: number | null;
  best_observed_dsr?: number | null;
  grant_id?: string | null;
  unfreeze_requires?: string | null;
  note_zh?: string | null;
  detail?: string | null;
  path?: string | null;
}

export interface WorkbenchGrantInfo {
  status: string;
  contract_status?: string;
  budget_frozen?: boolean;
  budget_freeze?: BudgetFreezeInfo | null;
  grant_present: boolean;
  grant_path: string;
  template_path?: string;
  template_present?: boolean;
  attestation_scheme?: string;
  attestation_verified?: boolean;
  attestation_reason?: string;
  code_bundle_sha256?: string;
  code_fingerprints_ok?: boolean | null;
  code_fingerprints_reason?: string;
  signing_key_configured?: boolean;
  revoked?: boolean;
  grant_sha256?: string;
  grant_id?: string;
  owner: string | null;
  max_trials?: number;
  prior_trials_consumed?: number;
  used_trials?: number;
  campaign_audit_trials_used?: number;
  cumulative_used_trials?: number;
  total_campaign_cap?: number;
  remaining_trials: number;
  effective_remaining_trials?: number;
  valid_from?: string | null;
  expires?: string | null;
  allowed_strategies?: string[];
  allowed_modes?: string[];
  allowed_window_utc?: string[];
  assumptions?: Record<string, unknown>;
  independent_grants?: Record<string, IndependentGrantStatus>;
  promotion_to_l3_forbidden?: boolean;
  live_eligible: boolean;
  authorizes_orders: boolean;
  reason_zh?: string;
  error?: string;
  cumulative_exploration_ledger?: { total?: number; records?: number };
}

export interface StrategyCardMeta {
  strategy_id: string;
  kind: string;
  category: 'RETAINED_INTRADAY' | 'CS_MAPT_WORKBENCH';
  name_zh: string;
  name_en: string;
  subtitle_zh: string;
  subtitle_en: string;
  route: string;
  supported_modes: string[];
  default_mode: string;
  data_status: string;
  parameter_stats?: {
    total: number;
    editable: number;
    data_blocked: number;
    governance_locked: number;
    consumed_editable: number;
  };
  empirical_verdict?: EmpiricalVerdict;
  counts: { drafts: number; records: number; done: number };
  authorizes_orders: boolean;
  live_eligible: boolean;
}

export interface WorkbenchCatalogResponse {
  schema_version: string;
  strategies: StrategyCardMeta[];
  authorization: WorkbenchGrantInfo;
  holdout_cutoff_utc: string;
  active_run: Record<string, unknown> | null;
  global_readiness: {
    formal_bindings_signed: number;
    formal_bindings_total: number;
    engineering_ready_bindings: string[];
    external_evidence_blocked_bindings: string[];
    owner_gate_bindings: string[];
  };
  authorizes_orders: boolean;
  live_eligible: boolean;
}

export interface StrategySchemaResponse {
  schema_version: string;
  strategy_id: CsMaptStrategyId;
  kind: CsMaptKind;
  algorithm_version?: string;
  archived_l1_algorithm_version?: string;
  name_zh: string;
  name_en: string;
  subtitle_zh: string;
  subtitle_en: string;
  supported_modes: string[];
  default_mode: string;
  empirical_verdict: EmpiricalVerdict;
  formulas: StrategyFormula[];
  presets: StrategyPreset[];
  parameters: WorkbenchParamDef[];
  cross_rules: { rule_id: string; severity: string; message_zh: string }[];
  parameter_stats: {
    total: number;
    editable: number;
    data_blocked: number;
    governance_locked: number;
    consumed_editable: number;
  };
  authorization: WorkbenchGrantInfo;
  readiness_summary: {
    formal_bindings_signed: number;
    formal_bindings_total: number;
    engineering_ready_count: number;
    external_blocked_count: number;
    external_evidence_blocked_bindings: string[];
    pair_repo_files_all_match: boolean;
  };
}

export interface ValidationIssue {
  code: string;
  field?: string;
  param_id?: string;
  message_zh: string;
}

export interface ValidateResponse {
  schema_version: string;
  strategy_id: CsMaptStrategyId;
  mode: string;
  valid: boolean;
  executable: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  blockers: ValidationIssue[];
  disclosures: string[];
  canonical_params: Record<string, unknown>;
  derived_values: Record<string, unknown>;
  sensitivity_points: Record<string, unknown>[];
  estimated_trials: number;
  spec_sha256: string;
  spec_sha256_short: string;
  trial_preview?: {
    trials_now: number;
    trials_after: number;
    estimated_trials: number;
    noise_benchmark_now: number | null;
    noise_benchmark_after: number | null;
  };
  authorization?: WorkbenchGrantInfo;
}

export interface DraftVersion {
  version_no: number;
  mode: string;
  params: Record<string, unknown>;
  sensitivity_grid?: Record<string, unknown>[];
  spec_sha256: string;
  estimated_trials: number;
  note: string;
  saved_at: string;
}

export interface DraftRecord {
  draft_id: string;
  strategy_id: CsMaptStrategyId;
  name: string;
  mode: string;
  latest_version: number;
  spec_sha256: string;
  spec_sha256_short: string;
  updated_at: string;
  versions: DraftVersion[];
}

export interface ParamDiffRow {
  param_id: string;
  label_zh: string;
  label_en: string;
  group: string;
  before: unknown;
  after: unknown;
  unit: string;
}

export interface WorkbenchRunItem {
  record_id: string;
  kind: CsMaptKind;
  strategy_id: CsMaptStrategyId;
  name: string;
  mode: string;
  status: string;
  state: string;
  spec_sha256: string;
  spec_sha256_short: string;
  submitted_by: string;
  submitted_at: string;
  decided_by: string | null;
  decided_at: string | null;
  trials: number;
  summary?: Record<string, unknown> | null;
  data_origin?: DataOrigin;
  data_provenance?: Record<string, unknown> | null;
  disclosures?: string[];
}

export interface WorkbenchRunDetail extends WorkbenchRunItem {
  spec: {
    strategy_id: CsMaptStrategyId;
    mode: string;
    params: Record<string, unknown>;
    sensitivity_grid?: Record<string, unknown>[];
    disclosures?: string[];
  };
  result?: Record<string, unknown> | null;
  metrics_v2?: Record<string, unknown> | null;
  log_tail?: string[];
}

export interface RunTradesResponse {
  record_id: string;
  kind: CsMaptKind;
  total: number;
  page: number;
  page_size: number;
  rows: Record<string, unknown>[];
}

export interface RunLogResponse {
  record_id: string;
  kind: CsMaptKind;
  state: string;
  heartbeat_age_s: number | null;
  error: string | null;
  lines: string[];
}

export interface CompareRunsResponse {
  schema_version: string;
  runs: {
    record_id: string;
    kind: CsMaptKind;
    strategy_id: CsMaptStrategyId;
    name: string;
    mode: string;
    state: string;
    spec_sha256: string;
    data_origin?: DataOrigin;
    summary?: Record<string, unknown> | null;
    dual_ledger?: Record<string, unknown> | null;
    fusion_comparison?: Record<string, unknown> | null;
    diffs_vs_first: ParamDiffRow[];
  }[];
  series: {
    record_id: string;
    label: string;
    equity_curve: { timestamp_ms: number; timestamp_utc?: string; equity: number; drawdown?: number }[];
  }[];
}

export class WorkbenchApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly report?: Record<string, unknown>;

  constructor(status: number, code: string, message: string, report?: Record<string, unknown>) {
    super(message);
    this.name = 'WorkbenchApiError';
    this.status = status;
    this.code = code;
    this.report = report;
  }
}

async function parseJson<T>(res: Response): Promise<T> {
  const text = await res.text();
  let body: unknown = {};
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = { message: text };
    }
  }
  if (!res.ok) {
    const det = (body as { detail?: { code?: string; message?: string; report?: Record<string, unknown> } | string })?.detail;
    const code =
      typeof det === 'object' && det?.code
        ? det.code
        : res.status === 404
          ? 'HTTP_404_ROUTE_UNAVAILABLE'
          : res.status === 503
            ? 'HTTP_503_SERVICE_UNAVAILABLE'
            : `HTTP_${res.status}`;
    const msg =
      typeof det === 'string'
        ? det
        : det?.code
          ? `${det.code}: ${det.message ?? ''}`
          : `HTTP ${res.status}`;
    const report = typeof det === 'object' && det?.report ? det.report : undefined;
    throw new WorkbenchApiError(res.status, code, msg, report);
  }
  return body as T;
}

export async function fetchWorkbenchCatalog(signal?: AbortSignal): Promise<WorkbenchCatalogResponse> {
  const res = await apiFetch('/api/research/cs-mapt/workbench/catalog', { signal });
  return parseJson<WorkbenchCatalogResponse>(res);
}

export async function fetchStrategySchema(
  strategyId: CsMaptStrategyId,
  signal?: AbortSignal,
): Promise<StrategySchemaResponse> {
  const res = await apiFetch(`/api/research/cs-mapt/workbench/schema/${encodeURIComponent(strategyId)}`, { signal });
  return parseJson<StrategySchemaResponse>(res);
}

export async function validateStrategyConfig(payload: {
  strategy_id: CsMaptStrategyId;
  mode: string;
  params: Record<string, unknown>;
  sensitivity_grid?: { axes: { param_id: string; values: number[] }[] } | null;
}): Promise<ValidateResponse> {
  const res = await apiFetch('/api/research/cs-mapt/workbench/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJson<ValidateResponse>(res);
}

export async function fetchStrategyDrafts(strategyId: CsMaptStrategyId): Promise<{ drafts: DraftRecord[] }> {
  const res = await apiFetch(`/api/research/cs-mapt/workbench/drafts?strategy_id=${encodeURIComponent(strategyId)}`);
  return parseJson<{ drafts: DraftRecord[] }>(res);
}

export async function saveStrategyDraft(payload: {
  strategy_id: CsMaptStrategyId;
  name: string;
  mode: string;
  params: Record<string, unknown>;
  note?: string;
  draft_id?: string | null;
  sensitivity_grid?: { axes: { param_id: string; values: number[] }[] } | null;
}): Promise<{ draft_id: string; version_no: number; spec_sha256: string; draft: DraftRecord }> {
  const res = await apiFetch('/api/research/cs-mapt/workbench/drafts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJson(res);
}

export async function fetchDraftDiff(
  draftId: string,
  strategyId: CsMaptStrategyId,
  baseRef: string,
  targetRef: string,
): Promise<{ diffs: ParamDiffRow[] }> {
  const q = new URLSearchParams({ strategy_id: strategyId, base_ref: baseRef, target_ref: targetRef }).toString();
  const res = await apiFetch(`/api/research/cs-mapt/workbench/drafts/${encodeURIComponent(draftId)}/diff?${q}`);
  return parseJson(res);
}

export async function proposeWorkbenchRun(payload: {
  strategy_id: CsMaptStrategyId;
  name: string;
  mode: string;
  params: Record<string, unknown>;
  sensitivity_grid?: { axes: { param_id: string; values: number[] }[] } | null;
  submitted_by: string;
  dry_run?: boolean;
}): Promise<{ dry_run: boolean; kind: CsMaptKind; record?: WorkbenchRunDetail; report?: Record<string, unknown> }> {
  const res = await apiFetch('/api/research/cs-mapt/runs/propose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJson(res);
}

export async function approveWorkbenchRun(
  kind: CsMaptKind,
  recordId: string,
  payload: {
    confirm: string;
    approved_by: string;
    confirm_spec_sha256: string;
    risk_disclosure_ack: boolean;
    note?: string;
  },
): Promise<{ ok: boolean; record_id: string; status: string; run: Record<string, unknown> }> {
  const res = await apiFetch(
    `/api/research/cs-mapt/runs/${encodeURIComponent(kind)}/${encodeURIComponent(recordId)}/approve`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  );
  return parseJson(res);
}

export async function fetchWorkbenchRuns(strategyId?: CsMaptStrategyId): Promise<{ items: WorkbenchRunItem[] }> {
  const res = strategyId
    ? await apiFetch(`/api/research/cs-mapt/runs?strategy_id=${encodeURIComponent(strategyId)}`)
    : await apiFetch('/api/research/cs-mapt/runs');
  return parseJson(res);
}

export async function fetchWorkbenchRunDetail(kind: CsMaptKind, recordId: string): Promise<WorkbenchRunDetail> {
  const res = await apiFetch(
    `/api/research/cs-mapt/runs/${encodeURIComponent(kind)}/${encodeURIComponent(recordId)}`,
  );
  return parseJson(res);
}

export async function fetchWorkbenchRunTrades(
  kind: CsMaptKind,
  recordId: string,
  page = 1,
  pageSize = 50,
  symbol?: string,
): Promise<RunTradesResponse> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (symbol) params.set('symbol', symbol);
  const res = await apiFetch(
    `/api/research/cs-mapt/runs/${encodeURIComponent(kind)}/${encodeURIComponent(recordId)}/trades?${params.toString()}`,
  );
  return parseJson(res);
}

export async function fetchWorkbenchRunLog(kind: CsMaptKind, recordId: string, tail = 200): Promise<RunLogResponse> {
  const res = await apiFetch(
    `/api/research/cs-mapt/runs/${encodeURIComponent(kind)}/${encodeURIComponent(recordId)}/log?tail=${tail}`,
  );
  return parseJson(res);
}

export async function compareWorkbenchRuns(
  runRefs: { kind: CsMaptKind; record_id: string }[],
): Promise<CompareRunsResponse> {
  const res = await apiFetch('/api/research/cs-mapt/runs/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ run_refs: runRefs }),
  });
  return parseJson(res);
}
