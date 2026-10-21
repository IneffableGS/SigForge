import { apiFetch } from './api';

export type AttributionDimension = 'by-symbol' | 'by-regime' | 'by-alpha' | 'by-factor';
export type AttributionKind = 'live_alpha' | 'paper_alpha';

/** by-symbol / by-regime rows (DimensionRow.to_dict). Null = not computable, never 0. */
export interface DimensionAttributionRow {
  key: string;
  trades: number;
  wins: number;
  win_rate: number | null;
  total_pnl_pct: number | null;
  avg_pnl_pct: number | null;
  total_pnl_usdt: number | null;
}

/** by-alpha rows (AlphaAttribution.to_dict); no usdt field exists. */
export interface AlphaAttributionRow {
  alpha_ref: string;
  trades: number;
  wins: number;
  win_rate: number | null;
  total_pnl_pct: number | null;
  avg_pnl_pct: number | null;
}

export type AttributionRow = DimensionAttributionRow | AlphaAttributionRow;

export interface AttributionResponse {
  dimension: AttributionDimension;
  kind: AttributionKind;
  truth: 'execution' | 'paper';
  rows: AttributionRow[] | null;
  total_records: number;
  skipped: number;
  source: string;
  available: boolean;
  reason: string | null;
}

export type CellKind = 'pct' | 'usdt' | 'ratio' | 'int';

export function formatCell(v: number | null | undefined, kind: CellKind): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  switch (kind) {
    case 'pct':
      return `${(v * 100).toFixed(2)}%`;
    case 'int':
      return String(Math.trunc(v));
    default:
      return v.toFixed(2);
  }
}

export async function fetchAttribution(
  dimension: AttributionDimension,
  kind: AttributionKind,
): Promise<AttributionResponse> {
  const res = await apiFetch(`/api/attribution/${dimension}?kind=${kind}`);
  if (!res.ok) throw new Error(`attribution ${dimension} failed: HTTP ${res.status}`);
  return (await res.json()) as AttributionResponse;
}
