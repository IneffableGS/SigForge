import type { RunView } from './runRecords';

export interface HoldoutTargetItem {
  target_kind: 'intraday_spec' | 'strategy_spec';
  record_id: string;
  name: string | null;
  strategy_id: string | null;
  symbol?: string | null;
  universe?: string | null;
  start: string | null;
  end: string | null;
  spec_sha256: string | null;
  hypothesis_id: string | null;
  summary?: Record<string, unknown> | null;
  suggested_clean_start: string;
  suggested_clean_end: string;
}

export interface HoldoutSpec {
  engine: string;
  target_kind: 'intraday_spec' | 'strategy_spec';
  target_record_id: string;
  target_spec_sha256: string;
  target_name: string | null;
  target_strategy_id: string | null;
  symbol: string | null;
  symbols: string[];
  family: string;
  start: string;
  end: string;
  isolation_mode: 'forward_clean' | 'strict_clean';
  min_sample: number;
}

export interface HoldoutFormData {
  engine: string;
  target_kinds: string[];
  isolation_modes: ('forward_clean' | 'strict_clean')[];
  targets: HoldoutTargetItem[];
  available_symbols: { symbol: string; bars?: number; start?: string | null; end?: string | null }[];
  yesterday: string;
  last_complete_monday: string;
}

export type HoldoutTestView = RunView<HoldoutSpec, HoldoutFormData>;

export interface HoldoutDraft {
  name: string;
  target_kind: 'intraday_spec' | 'strategy_spec';
  target_record_id: string;
  symbol: string;
  start: string;
  end: string;
  isolation_mode: 'forward_clean' | 'strict_clean';
  min_sample: string;
  hypothesis_id: string;
  submitted_by: string;
}

export function emptyHoldoutDraft(target?: HoldoutTargetItem | null, author = ''): HoldoutDraft {
  return {
    name: target ? `${target.record_id} Holdout` : '',
    target_kind: target?.target_kind ?? 'intraday_spec',
    target_record_id: target?.record_id ?? '',
    symbol: target?.symbol ?? '',
    start: target?.suggested_clean_start ?? '',
    end: target?.suggested_clean_end ?? '',
    isolation_mode: 'forward_clean',
    min_sample: target?.target_kind === 'strategy_spec' ? '4' : '5',
    hypothesis_id: target?.hypothesis_id ?? '',
    submitted_by: author,
  };
}

export function canCheckHoldout(d: HoldoutDraft): boolean {
  return (
    d.name.trim().length > 0 &&
    d.target_record_id.trim().length > 0 &&
    /^\d{4}-\d{2}-\d{2}$/.test(d.start.trim()) &&
    /^\d{4}-\d{2}-\d{2}$/.test(d.end.trim()) &&
    d.end > d.start
  );
}

export function canProposeHoldout(d: HoldoutDraft): boolean {
  return canCheckHoldout(d) && d.submitted_by.trim().length > 0;
}

export function buildHoldoutBody(d: HoldoutDraft, dryRun: boolean): Record<string, unknown> {
  const n = Number(d.min_sample) || (d.target_kind === 'strategy_spec' ? 4 : 5);
  return {
    name: d.name.trim(),
    target_kind: d.target_kind,
    target_record_id: d.target_record_id.trim(),
    symbol: d.target_kind === 'intraday_spec' && d.symbol.trim() ? d.symbol.trim() : null,
    start: d.start.trim(),
    end: d.end.trim(),
    isolation_mode: d.isolation_mode,
    min_trades: Math.max(1, Math.round(n)),
    min_weeks: Math.max(2, Math.round(n)),
    hypothesis_id: d.hypothesis_id.trim() || null,
    submitted_by: d.submitted_by.trim(),
    dry_run: dryRun,
  };
}
