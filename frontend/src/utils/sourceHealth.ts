// Data-source health matrix (GET /api/data-sources/health). Observation only:
// a status never gates anything; UNKNOWN / NOT_PROBED are shown as such.

export type SourceStatus = 'OK' | 'DEGRADED' | 'DOWN' | 'UNKNOWN' | 'NOT_PROBED';

export interface SourceHealthRow {
  source_id: string;
  name: string;
  category: string;
  auth?: string;
  host?: string;
  status: SourceStatus;
  reason: string | null;
  samples?: number;
  availability_pct?: number | null;
  p50_ms?: number | null;
  p95_ms?: number | null;
  last_probed_at?: string | null;
  last_ok_at?: string | null;
  last_error?: string | null;
  updated_at?: string | null;
  age_s?: number | null;
  detail?: string | null;
  observed_via?: string | null;
}

export interface StreamGapSummary {
  generated_at: string | null;
  symbols: number;
  gaps: number;
  trade_gaps_filled: number;
  missing_minutes: number;
  min_coverage_pct: number | null;
  longest_gap_minutes: number | null;
  quotes_recoverable: boolean;
}

export interface SourceHealthReport {
  generated_at: string;
  window_hours: number;
  newest_probe_at: string | null;
  counts: Partial<Record<SourceStatus, number>>;
  sources: SourceHealthRow[];
  observed?: SourceHealthRow[];
  local: SourceHealthRow[];
  stream_gaps?: StreamGapSummary | null;
}

const KNOWN: SourceStatus[] = ['OK', 'DEGRADED', 'DOWN', 'UNKNOWN', 'NOT_PROBED'];

export function normaliseStatus(raw: unknown): SourceStatus {
  return KNOWN.includes(raw as SourceStatus) ? (raw as SourceStatus) : 'UNKNOWN';
}

export function statusClass(status: SourceStatus): string {
  switch (status) {
    case 'OK':
      return 'bg-emerald-900/60 text-emerald-300';
    case 'DEGRADED':
      return 'bg-amber-900/60 text-amber-300';
    case 'DOWN':
      return 'bg-red-900/60 text-red-300';
    default:
      return 'bg-slate-800 text-slate-400';
  }
}

export function formatMs(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '--';
  return value >= 1000 ? `${(value / 1000).toFixed(1)} s` : `${Math.round(value)} ms`;
}

export function formatAge(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return '--';
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return '--';
  const sec = Math.max(0, Math.round((now.getTime() - ts) / 1000));
  if (sec < 60) return `${sec}s ago`;
  if (sec < 3600) return `${Math.round(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.round(sec / 3600)}h ago`;
  return `${Math.round(sec / 86400)}d ago`;
}

// Worst first, so failing sources are at the top of the table.
const ORDER: Record<SourceStatus, number> = { DOWN: 0, DEGRADED: 1, UNKNOWN: 2, OK: 3, NOT_PROBED: 4 };

export function sortRows(rows: SourceHealthRow[]): SourceHealthRow[] {
  return [...rows].sort(
    (a, b) =>
      ORDER[normaliseStatus(a.status)] - ORDER[normaliseStatus(b.status)] ||
      a.category.localeCompare(b.category) ||
      a.name.localeCompare(b.name),
  );
}
