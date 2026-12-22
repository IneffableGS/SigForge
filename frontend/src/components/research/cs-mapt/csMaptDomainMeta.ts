import type { DataOrigin, WorkbenchGrantInfo, WorkbenchRunItem } from '../../../api/csMaptWorkbench';
import {
  ARCHIVED_EVT_20261221_01,
  ARCHIVED_L1_20261221_01,
  AUTH_REASONS,
  BUDGET_STATUS_TEXT,
  COMPARE_CONTRACT_TEXT,
  CS_FACTOR_DUAL_META,
  DATA_ORIGIN_TEXT,
  DATA_STATUS_TEXT,
  DISCLOSURE_LABELS,
  HUB_DISPLAY_SPECS,
  INTRA_VARIANTS,
  MODE_LABELS,
  PARAM_GROUP_LABELS,
  RUN_STATUS_TEXT,
} from '../../../i18n/csMaptDomainData';

export {
  ARCHIVED_EVT_20261221_01,
  ARCHIVED_L1_20261221_01,
  CS_FACTOR_DUAL_META,
  HUB_DISPLAY_SPECS,
  INTRA_VARIANTS,
  PARAM_GROUP_LABELS,
};

export function groupLabel(groupKey: string, isEn: boolean): string {
  const m = PARAM_GROUP_LABELS[groupKey];
  if (!m) return groupKey;
  return isEn ? m.en : m.zh;
}

export function groupOrder(groupKey: string): number {
  return PARAM_GROUP_LABELS[groupKey]?.order ?? 99;
}

export function formatModeLabel(mode: string, isEn: boolean): string {
  const pair = MODE_LABELS[mode];
  return pair ? (isEn ? pair[1] : pair[0]) : mode;
}

export function formatDataStatusLabel(
  status: string,
  isEn: boolean,
): { text: string; tone: 'neutral' | 'warn' | 'down' } {
  const hit = DATA_STATUS_TEXT[status];
  if (hit) return { text: isEn ? hit.en : hit.zh, tone: hit.tone };
  return { text: status, tone: 'warn' };
}

export function formatDisclosureLabel(code: string, isEn: boolean): string {
  const pair = DISCLOSURE_LABELS[code];
  return pair ? (isEn ? pair[1] : pair[0]) : code;
}

export interface TrialBudgetBreakdown {
  authActive: boolean;
  statusLabelZh: string;
  statusLabelEn: string;
  statusTone: 'neutral' | 'warn' | 'down';
  plannedCap: number;
  effectiveAuthorized: number;
  usedTrials: number;
  availableTrials: number;
}

/**
 * Strictly separates planned quota, effective authorized quota, consumed trials, and available trials.
 * Eliminates the ambiguous `0 / 30` display when the owner manifest is unsigned.
 */
export function computeTrialBudget(auth: WorkbenchGrantInfo | null | undefined): TrialBudgetBreakdown {
  if (!auth) {
    return {
      authActive: false,
      statusLabelZh: BUDGET_STATUS_TEXT.unavailable.zh,
      statusLabelEn: BUDGET_STATUS_TEXT.unavailable.en,
      statusTone: 'warn',
      plannedCap: 30,
      effectiveAuthorized: 0,
      usedTrials: 0,
      availableTrials: 0,
    };
  }
  const active = auth.status === 'ACTIVE';
  const planned = auth.max_trials ?? 30;
  const used = auth.used_trials ?? 0;
  const effective = active ? planned : 0;
  const available = active ? Math.max(0, auth.remaining_trials) : 0;

  let statusLabelZh: string = BUDGET_STATUS_TEXT.unsigned.zh;
  let statusLabelEn: string = BUDGET_STATUS_TEXT.unsigned.en;
  let statusTone: 'neutral' | 'warn' | 'down' = 'warn';
  if (active) {
    statusLabelZh = BUDGET_STATUS_TEXT.active.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.active.en;
    statusTone = 'neutral';
  } else if (auth.status === 'REVOKED') {
    statusLabelZh = BUDGET_STATUS_TEXT.revoked.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.revoked.en;
    statusTone = 'down';
  } else if (auth.status === 'EXPIRED_OR_INVALID') {
    statusLabelZh = BUDGET_STATUS_TEXT.expired.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.expired.en;
    statusTone = 'down';
  } else if (auth.status.startsWith('WORKBENCH_')) {
    statusLabelZh = BUDGET_STATUS_TEXT.attestFail.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.attestFail.en;
    statusTone = 'down';
  }

  return {
    authActive: active,
    statusLabelZh,
    statusLabelEn,
    statusTone,
    plannedCap: planned,
    effectiveAuthorized: effective,
    usedTrials: used,
    availableTrials: available,
  };
}

export function isAuthorizedForMode(auth: WorkbenchGrantInfo | null | undefined, mode: string): {
  allowed: boolean;
  reasonZh: string;
  reasonEn: string;
} {
  if (!auth) {
    return { allowed: false, reasonZh: AUTH_REASONS.unavailable.zh, reasonEn: AUTH_REASONS.unavailable.en };
  }
  if (mode === 'L3') {
    return { allowed: false, reasonZh: AUTH_REASONS.l3Blocked.zh, reasonEn: AUTH_REASONS.l3Blocked.en };
  }
  if (mode === 'L1') {
    const l1 = auth.independent_grants?.L1_factor_statistics;
    if (l1?.active) {
      return { allowed: true, reasonZh: AUTH_REASONS.l1Active.zh, reasonEn: AUTH_REASONS.l1Active.en };
    }
    return { allowed: false, reasonZh: AUTH_REASONS.l1Missing.zh, reasonEn: AUTH_REASONS.l1Missing.en };
  }
  if (mode === 'L1_RISK_CALIBRATION') {
    const evt = auth.independent_grants?.L1_evt_risk_calibration;
    if (evt?.active) {
      return { allowed: true, reasonZh: AUTH_REASONS.evtActive.zh, reasonEn: AUTH_REASONS.evtActive.en };
    }
    return { allowed: false, reasonZh: AUTH_REASONS.evtMissing.zh, reasonEn: AUTH_REASONS.evtMissing.en };
  }
  if (auth.status !== 'ACTIVE') {
    return {
      allowed: false,
      reasonZh: auth.reason_zh || AUTH_REASONS.l2Unsigned.zh,
      reasonEn: AUTH_REASONS.l2Unsigned.en,
    };
  }
  if (auth.remaining_trials <= 0) {
    return { allowed: false, reasonZh: AUTH_REASONS.l2Exhausted.zh, reasonEn: AUTH_REASONS.l2Exhausted.en };
  }
  return { allowed: true, reasonZh: AUTH_REASONS.l2Active.zh, reasonEn: AUTH_REASONS.l2Active.en };
}

export interface ContractCompatibilityReport {
  sameContract: boolean;
  mismatchesZh: string[];
  mismatchesEn: string[];
  economicRankingAllowed: boolean;
}

/**
 * Resolves authoritative data origin strictly from backend provenance metadata.
 * NEVER infers formal research qualification from string patterns (such as 'SYNTH' in record_id).
 * Missing provenance fails closed to UNVERIFIED_PROVENANCE.
 */
export function resolveDataOrigin(input: {
  data_origin?: DataOrigin | string | null;
  data_provenance?: Record<string, unknown> | null;
  result?: Record<string, unknown> | null;
} | null | undefined): DataOrigin {
  if (!input) return 'NOT_RUN';
  const res = input.result;
  const prov =
    (res?.data_provenance as Record<string, unknown> | undefined) ??
    input.data_provenance ??
    null;
  const explicit = String(res?.data_origin ?? input.data_origin ?? prov?.data_origin ?? '').toUpperCase();
  if (explicit === 'SYNTHETIC_ENGINEERING') return 'SYNTHETIC_ENGINEERING';
  if (explicit === 'ARCHIVED_EVIDENCE') return 'ARCHIVED_EVIDENCE';
  if (explicit === 'TEACHING_SCHEMATIC') return 'TEACHING_SCHEMATIC';
  if (explicit === 'REAL_HISTORICAL') {
    if (prov && (prov.minutes_manifest_sha256 || (prov.source === 'SQLITE_RO_FALLBACK' && prov.synthetic === false))) {
      return 'REAL_HISTORICAL';
    }
    return 'UNVERIFIED_PROVENANCE';
  }
  if (prov) {
    if (prov.synthetic === true) return 'SYNTHETIC_ENGINEERING';
    const src = String(prov.source ?? '').toUpperCase();
    if (src === 'SYNTHETIC_ENGINEERING_PANEL' || src === 'GRANT_DATASET_FILE' || src === 'SYNTHETIC_FIXTURE') {
      return 'SYNTHETIC_ENGINEERING';
    }
    if (src === 'RECOVERED_PARQUET_ROOT' && prov.minutes_manifest_sha256) return 'REAL_HISTORICAL';
    if (src === 'ARCHIVED_EVIDENCE') return 'ARCHIVED_EVIDENCE';
  }
  return 'UNVERIFIED_PROVENANCE';
}

export function formatDataOriginBadge(
  origin: DataOrigin,
  isEn: boolean,
): { label: string; desc: string; tone: 'up' | 'warn' | 'down' | 'sim' | 'tide' | 'neutral' } {
  const hit = DATA_ORIGIN_TEXT[origin] ?? DATA_ORIGIN_TEXT.UNVERIFIED_PROVENANCE;
  return {
    label: isEn ? hit.en : hit.zh,
    desc: isEn ? hit.descEn : hit.descZh,
    tone: hit.tone,
  };
}

export function checkCompareCompatibility(
  runs: {
    record_id: string;
    strategy_id: string;
    mode: string;
    data_origin?: DataOrigin;
    diffs_vs_first: { param_id: string; before: unknown; after: unknown }[];
  }[],
): ContractCompatibilityReport {
  if (runs.length < 2) {
    return { sameContract: true, mismatchesZh: [], mismatchesEn: [], economicRankingAllowed: false };
  }
  const mismatchesZh: string[] = [];
  const mismatchesEn: string[] = [];
  const strategies = new Set(runs.map(r => r.strategy_id));
  const modes = new Set(runs.map(r => r.mode));
  if (strategies.size > 1) {
    mismatchesZh.push(COMPARE_CONTRACT_TEXT.crossStrategy.zh);
    mismatchesEn.push(COMPARE_CONTRACT_TEXT.crossStrategy.en);
  }
  if (modes.size > 1) {
    mismatchesZh.push(COMPARE_CONTRACT_TEXT.crossMode.zh);
    mismatchesEn.push(COMPARE_CONTRACT_TEXT.crossMode.en);
  }
  const hasNonReal = runs.some(r => (r.data_origin ?? 'UNVERIFIED_PROVENANCE') !== 'REAL_HISTORICAL');
  if (hasNonReal) {
    mismatchesZh.push(COMPARE_CONTRACT_TEXT.nonRealData.zh);
    mismatchesEn.push(COMPARE_CONTRACT_TEXT.nonRealData.en);
  }

  const hitZh = new Set<string>();
  const hitEn = new Set<string>();
  for (const r of runs) {
    for (const d of r.diffs_vs_first) {
      const pair = COMPARE_CONTRACT_TEXT.fields[d.param_id];
      if (pair) {
        hitZh.add(pair[0]);
        hitEn.add(pair[1]);
      }
    }
  }
  if (hitZh.size > 0) {
    mismatchesZh.push(`${COMPARE_CONTRACT_TEXT.fieldPrefix.zh}${Array.from(hitZh).join(', ')}`);
    mismatchesEn.push(`${COMPARE_CONTRACT_TEXT.fieldPrefix.en}${Array.from(hitEn).join(', ')}`);
  }
  const allEconomic = runs.every(r => r.mode === 'L2' || r.mode === 'L3');
  const sameContract = mismatchesZh.length === 0;
  return {
    sameContract,
    mismatchesZh,
    mismatchesEn,
    economicRankingAllowed: sameContract && allEconomic,
  };
}

export function formatRunStatusTag(
  state: string,
  isEn = false,
): { label: string; labelZh: string; tone: 'up' | 'down' | 'warn' | 'sim' | 'tide' | 'neutral' } {
  const hit = RUN_STATUS_TEXT[state] ?? RUN_STATUS_TEXT.UNKNOWN;
  return {
    label: isEn ? hit.en : hit.zh,
    labelZh: hit.zh,
    tone: hit.tone,
  };
}

export function sortRecentRuns(items: WorkbenchRunItem[]): WorkbenchRunItem[] {
  return [...items].sort((a, b) => (b.submitted_at || '').localeCompare(a.submitted_at || ''));
}
