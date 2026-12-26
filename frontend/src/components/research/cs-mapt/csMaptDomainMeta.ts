import type { BudgetFreezeInfo, DataOrigin, WorkbenchGrantInfo, WorkbenchRunItem } from '../../../api/csMaptWorkbench';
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
  /** False when backend authorization payload has not been received (fail-closed: never default to 0/ACTIVE). */
  authAvailable: boolean;
  /** True ONLY when contract is ACTIVE and budget is NOT frozen and executable trials > 0. */
  authActive: boolean;
  /** Authoritative signed contract status (e.g. ACTIVE, UNSIGNED_MANIFEST_REQUIRED, REVOKED, EXPIRED_OR_INVALID). */
  contractStatus: string;
  contractActive: boolean;
  /** True when backend reports budget_frozen=true, status=BUDGET_FROZEN, or freeze sentinel object. */
  budgetFrozen: boolean;
  budgetFreeze: BudgetFreezeInfo | null;
  statusLabelZh: string;
  statusLabelEn: string;
  statusTone: 'neutral' | 'warn' | 'down';
  /** Total campaign quota (from authoritative total_campaign_cap; null if unavailable). */
  plannedCap: number | null;
  /** Current signed amendment max_trials (null if unavailable). */
  amendmentCap: number | null;
  /** Trials consumed in prior contracts before current amendment. */
  priorTrialsConsumed: number | null;
  /** Trials consumed strictly under current amendment. */
  amendmentUsedTrials: number | null;
  /** Full campaign cumulative trials consumed (never substituted by amendment-only used_trials). */
  cumulativeUsedTrials: number | null;
  /** Book remaining trials recorded on paper (may be > 0 while frozen). */
  bookRemainingTrials: number | null;
  /** Frozen book trials (book remaining locked by freeze gate). */
  frozenTrials: number | null;
  /** Actual executable trials right now (always 0 when frozen/unactive, null when API unavailable). */
  effectiveAvailableTrials: number | null;
  /** Backward-compatible summary fields (null-safe fail-closed). */
  effectiveAuthorized: number | null;
  usedTrials: number | null;
  availableTrials: number | null;
}

function asFiniteInt(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? Math.max(0, Math.trunc(v)) : null;
}

/**
 * Strictly separates campaign quota, contract status, amendment cap, cumulative consumed trials,
 * book remaining trials, frozen trials, and effective executable trials.
 * Never fabricates 0 / 30 / ACTIVE when backend authority data is missing.
 */
export function computeTrialBudget(auth: WorkbenchGrantInfo | null | undefined): TrialBudgetBreakdown {
  if (!auth) {
    return {
      authAvailable: false,
      authActive: false,
      contractStatus: 'UNAVAILABLE',
      contractActive: false,
      budgetFrozen: false,
      budgetFreeze: null,
      statusLabelZh: BUDGET_STATUS_TEXT.unavailable.zh,
      statusLabelEn: BUDGET_STATUS_TEXT.unavailable.en,
      statusTone: 'warn',
      plannedCap: null,
      amendmentCap: null,
      priorTrialsConsumed: null,
      amendmentUsedTrials: null,
      cumulativeUsedTrials: null,
      bookRemainingTrials: null,
      frozenTrials: null,
      effectiveAvailableTrials: null,
      effectiveAuthorized: null,
      usedTrials: null,
      availableTrials: null,
    };
  }

  const rawStatus = String(auth.status ?? '').trim() || 'UNKNOWN';
  const contractStatus = String(auth.contract_status ?? (rawStatus === 'BUDGET_FROZEN' ? 'ACTIVE' : rawStatus)).trim();
  const freezeObj = auth.budget_freeze && typeof auth.budget_freeze === 'object' ? auth.budget_freeze : null;
  const budgetFrozen = Boolean(
    auth.budget_frozen === true ||
      rawStatus === 'BUDGET_FROZEN' ||
      rawStatus === 'WORKBENCH_BUDGET_FROZEN' ||
      freezeObj?.frozen === true,
  );
  const contractActive = contractStatus === 'ACTIVE' && auth.revoked !== true && auth.code_fingerprints_ok !== false;

  const amendmentCap = asFiniteInt(auth.max_trials);
  const priorConsumed = asFiniteInt(auth.prior_trials_consumed);
  const amendmentUsed = asFiniteInt(auth.used_trials);
  const auditUsed = asFiniteInt(auth.campaign_audit_trials_used);
  const explicitCumUsed = asFiniteInt(auth.cumulative_used_trials);
  const cumulativeUsed =
    explicitCumUsed !== null
      ? explicitCumUsed
      : priorConsumed !== null || amendmentUsed !== null || auditUsed !== null
        ? Math.max((priorConsumed ?? 0) + (amendmentUsed ?? 0), auditUsed ?? 0)
        : null;

  const explicitCap = asFiniteInt(auth.total_campaign_cap);
  const plannedCap =
    explicitCap !== null
      ? explicitCap
      : amendmentCap !== null
        ? (priorConsumed ?? 0) + amendmentCap
        : null;

  const bookRemaining = asFiniteInt(auth.remaining_trials);
  const explicitEffective = asFiniteInt(auth.effective_remaining_trials);
  const effectiveAvailable =
    budgetFrozen || !contractActive
      ? 0
      : explicitEffective !== null
        ? explicitEffective
        : bookRemaining !== null
          ? bookRemaining
          : 0;

  const frozenTrials = budgetFrozen ? (bookRemaining ?? 0) : 0;
  const authActive = contractActive && !budgetFrozen;
  const effectiveAuthorized = contractActive ? (amendmentCap ?? plannedCap ?? 0) : 0;

  let statusLabelZh: string = BUDGET_STATUS_TEXT.unsigned.zh;
  let statusLabelEn: string = BUDGET_STATUS_TEXT.unsigned.en;
  let statusTone: 'neutral' | 'warn' | 'down' = 'warn';

  if (budgetFrozen) {
    statusLabelZh = BUDGET_STATUS_TEXT.frozen.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.frozen.en;
    statusTone = 'down';
  } else if (authActive) {
    statusLabelZh = BUDGET_STATUS_TEXT.active.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.active.en;
    statusTone = 'neutral';
  } else if (contractStatus === 'REVOKED' || auth.revoked === true) {
    statusLabelZh = BUDGET_STATUS_TEXT.revoked.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.revoked.en;
    statusTone = 'down';
  } else if (contractStatus === 'WORKBENCH_CODE_FINGERPRINT_MISMATCH' || auth.code_fingerprints_ok === false) {
    statusLabelZh = BUDGET_STATUS_TEXT.codeDrift.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.codeDrift.en;
    statusTone = 'down';
  } else if (contractStatus === 'WORKBENCH_CAMPAIGN_CAP_EXCEEDED') {
    statusLabelZh = BUDGET_STATUS_TEXT.capExceeded.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.capExceeded.en;
    statusTone = 'down';
  } else if (contractStatus === 'INVALID_GRANT_FILE') {
    statusLabelZh = BUDGET_STATUS_TEXT.invalidFile.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.invalidFile.en;
    statusTone = 'down';
  } else if (contractStatus === 'EXPIRED_OR_INVALID') {
    statusLabelZh = BUDGET_STATUS_TEXT.expired.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.expired.en;
    statusTone = 'down';
  } else if (contractStatus.startsWith('WORKBENCH_')) {
    statusLabelZh = BUDGET_STATUS_TEXT.attestFail.zh;
    statusLabelEn = BUDGET_STATUS_TEXT.attestFail.en;
    statusTone = 'down';
  }

  return {
    authAvailable: true,
    authActive,
    contractStatus,
    contractActive,
    budgetFrozen,
    budgetFreeze: freezeObj,
    statusLabelZh,
    statusLabelEn,
    statusTone,
    plannedCap,
    amendmentCap,
    priorTrialsConsumed: priorConsumed,
    amendmentUsedTrials: amendmentUsed,
    cumulativeUsedTrials: cumulativeUsed,
    bookRemainingTrials: bookRemaining,
    frozenTrials,
    effectiveAvailableTrials: effectiveAvailable,
    effectiveAuthorized,
    usedTrials: cumulativeUsed,
    availableTrials: effectiveAvailable,
  };
}

export function isAuthorizedForMode(auth: WorkbenchGrantInfo | null | undefined, mode: string): {
  allowed: boolean;
  code: string;
  reasonZh: string;
  reasonEn: string;
} {
  if (!auth) {
    return {
      allowed: false,
      code: 'AUTH_UNAVAILABLE',
      reasonZh: AUTH_REASONS.unavailable.zh,
      reasonEn: AUTH_REASONS.unavailable.en,
    };
  }
  if (mode === 'L3') {
    return {
      allowed: false,
      code: 'L3_PROMOTION_FORBIDDEN',
      reasonZh: AUTH_REASONS.l3Blocked.zh,
      reasonEn: AUTH_REASONS.l3Blocked.en,
    };
  }

  const budget = computeTrialBudget(auth);

  if (auth.revoked === true || budget.contractStatus === 'REVOKED') {
    return {
      allowed: false,
      code: 'WORKBENCH_GRANT_REVOKED',
      reasonZh: AUTH_REASONS.revoked.zh,
      reasonEn: AUTH_REASONS.revoked.en,
    };
  }

  // Hard budget freeze blocks ALL execution tiers (including independent L1/EVT grants) to prevent bypass
  if (budget.budgetFrozen) {
    if (mode === 'L1') {
      return {
        allowed: false,
        code: 'WORKBENCH_BUDGET_FROZEN',
        reasonZh: budget.budgetFreeze?.note_zh || AUTH_REASONS.l1Frozen.zh,
        reasonEn: AUTH_REASONS.l1Frozen.en,
      };
    }
    if (mode === 'L1_RISK_CALIBRATION') {
      return {
        allowed: false,
        code: 'WORKBENCH_BUDGET_FROZEN',
        reasonZh: budget.budgetFreeze?.note_zh || AUTH_REASONS.evtFrozen.zh,
        reasonEn: AUTH_REASONS.evtFrozen.en,
      };
    }
    return {
      allowed: false,
      code: 'WORKBENCH_BUDGET_FROZEN',
      reasonZh: budget.budgetFreeze?.note_zh || AUTH_REASONS.frozen.zh,
      reasonEn: AUTH_REASONS.frozen.en,
    };
  }

  if (mode === 'L1') {
    const l1 = auth.independent_grants?.L1_factor_statistics;
    if (l1?.active) {
      return { allowed: true, code: 'OK', reasonZh: AUTH_REASONS.l1Active.zh, reasonEn: AUTH_REASONS.l1Active.en };
    }
    return {
      allowed: false,
      code: 'L1_INDEPENDENT_OWNER_GRANT_REQUIRED',
      reasonZh: AUTH_REASONS.l1Missing.zh,
      reasonEn: AUTH_REASONS.l1Missing.en,
    };
  }
  if (mode === 'L1_RISK_CALIBRATION') {
    const evt = auth.independent_grants?.L1_evt_risk_calibration;
    if (evt?.active) {
      return { allowed: true, code: 'OK', reasonZh: AUTH_REASONS.evtActive.zh, reasonEn: AUTH_REASONS.evtActive.en };
    }
    return {
      allowed: false,
      code: 'EVT_INDEPENDENT_OWNER_GRANT_REQUIRED',
      reasonZh: AUTH_REASONS.evtMissing.zh,
      reasonEn: AUTH_REASONS.evtMissing.en,
    };
  }

  if (budget.contractStatus === 'WORKBENCH_CODE_FINGERPRINT_MISMATCH' || auth.code_fingerprints_ok === false) {
    return {
      allowed: false,
      code: 'WORKBENCH_CODE_FINGERPRINT_MISMATCH',
      reasonZh: AUTH_REASONS.codeDrift.zh,
      reasonEn: AUTH_REASONS.codeDrift.en,
    };
  }
  if (budget.contractStatus === 'EXPIRED_OR_INVALID') {
    return {
      allowed: false,
      code: 'WORKBENCH_GRANT_EXPIRED',
      reasonZh: AUTH_REASONS.expired.zh,
      reasonEn: AUTH_REASONS.expired.en,
    };
  }
  if (!budget.authActive) {
    return {
      allowed: false,
      code: budget.contractStatus || 'WORKBENCH_OWNER_MANIFEST_REQUIRED',
      reasonZh: auth.reason_zh || AUTH_REASONS.l2Unsigned.zh,
      reasonEn: AUTH_REASONS.l2Unsigned.en,
    };
  }
  if ((budget.effectiveAvailableTrials ?? 0) <= 0) {
    return {
      allowed: false,
      code: 'WORKBENCH_BUDGET_EXHAUSTED',
      reasonZh: AUTH_REASONS.l2Exhausted.zh,
      reasonEn: AUTH_REASONS.l2Exhausted.en,
    };
  }
  return { allowed: true, code: 'OK', reasonZh: AUTH_REASONS.l2Active.zh, reasonEn: AUTH_REASONS.l2Active.en };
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
    if (
      prov &&
      (prov.minutes_manifest_sha256 ||
        prov.multiyear_manifest_sha256 ||
        prov.pit_snapshot_manifest_sha256 ||
        (prov.source === 'SQLITE_RO_FALLBACK' && prov.synthetic === false))
    ) {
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
    if (
      (src === 'RECOVERED_PARQUET_ROOT' && prov.minutes_manifest_sha256) ||
      (src === 'MULTIYEAR_SQLITE_SNAPSHOT' && prov.multiyear_manifest_sha256)
    ) {
      return 'REAL_HISTORICAL';
    }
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
