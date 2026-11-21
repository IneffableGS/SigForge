// Pure helpers of the factor library and factor discovery screens: grouping, chart inputs and the colour of a
// correlation cell. Nothing here invents a figure: a missing value stays null and the screen writes "--".
import { CHART } from '../theme/chartPalette';
import { isNum, type FactorCatalog, type FactorDiagnostics, type FactorEntry, type LedgerBatch } from './researchObjects';

/** "#0462d3" -> "rgba(4, 98, 211, 0.4)". */
export function hexToRgba(hex: string, alpha: number): string {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.replace(/./g, c => c + c) : h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

/**
 * The ground of one correlation cell: the primary series colour for a positive correlation, the second series
 * colour for a negative one, more opaque the stronger it is. A missing value has no tint.
 */
export function correlationTint(value: number | null | undefined): string | null {
  if (!isNum(value)) return null;
  const alpha = Math.min(0.75, Math.abs(value) * 0.8);
  return hexToRgba(value >= 0 ? CHART.ma50 : CHART.ma20, Number(alpha.toFixed(3)));
}

export interface CorrelationPair {
  a: string;
  b: string;
  value: number;
}

/** The two different entries with the largest absolute correlation (the most redundant pair), or null. */
export function strongestPair(
  correlation: { ids: string[]; matrix: (number | null)[][] } | null | undefined,
): CorrelationPair | null {
  if (!correlation) return null;
  let best: CorrelationPair | null = null;
  correlation.matrix.forEach((row, i) => {
    row.forEach((v, j) => {
      if (j <= i || !isNum(v)) return;
      if (best === null || Math.abs(v) > Math.abs(best.value)) best = { a: correlation.ids[i], b: correlation.ids[j], value: v };
    });
  });
  return best;
}

/** Entries per data family in the order the families first appear. */
export function familyCounts(entries: readonly Pick<FactorEntry, 'family'>[]): { family: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const e of entries) counts.set(e.family, (counts.get(e.family) ?? 0) + 1);
  return [...counts].map(([family, count]) => ({ family, count }));
}

/**
 * Factors the weekly panel holds. The payload carries a mapping factor -> coverage (the shared type says list);
 * anything else is unknown.
 */
export function panelFactorCount(panels: FactorCatalog['panels']): number | null {
  const factors: unknown = panels?.panels?.['1w']?.factors;
  if (Array.isArray(factors)) return factors.length;
  if (factors && typeof factors === 'object') return Object.keys(factors).length;
  return null;
}

/** Diagnostics are drawn only when they were reconciled against the recorded trial and carry a series. */
export function diagnosticsDrawable(d: FactorDiagnostics | null | undefined): boolean {
  return !!d && d.status === 'RECONCILED' && Array.isArray(d.series) && d.series.length > 0;
}

/** By-year rows in calendar order. */
export function yearRows(byYear: FactorDiagnostics['by_year']): { year: string; periods: number; mean: number }[] {
  return Object.entries(byYear ?? {})
    .map(([year, v]) => ({ year, periods: v.periods, mean: v.mean_net_bps }))
    .sort((a, b) => a.year.localeCompare(b.year));
}

/**
 * Chart points of a ledger column: the x position is the batch's order (batches often share a day), a batch
 * without a value leaves no point.
 */
export function ledgerPoints(batches: readonly LedgerBatch[], pick: (b: LedgerBatch) => number | null): { t: number; v: number }[] {
  const points: { t: number; v: number }[] = [];
  batches.forEach((b, i) => {
    const v = pick(b);
    if (isNum(v)) points.push({ t: i + 1, v });
  });
  return points;
}

/** The noise benchmark of the newest batch that has one. */
export function latestNoise(batches: readonly LedgerBatch[]): number | null {
  for (let i = batches.length - 1; i >= 0; i--) {
    const v = batches[i].noise_benchmark_sharpe;
    if (isNum(v)) return v;
  }
  return null;
}

/** Entries whose latest screen belongs to the given quarter. */
export function screenedInQuarter(entries: readonly Pick<FactorEntry, 'latest_screen'>[], quarter: string | null | undefined): number | null {
  if (!quarter) return null;
  return entries.filter(e => e.latest_screen?.quarter === quarter).length;
}

/** Entries whose latest screen passed the fixed rule. */
export const passedCount = (entries: readonly Pick<FactorEntry, 'passed'>[]): number => entries.filter(e => e.passed === true).length;

/** "2026-11-08" -> "11-08". */
export const monthDay = (day: string | null | undefined): string => (day ? day.slice(5, 10) : '--');

export type LedgerCategory = 'discovery' | 'mining' | 'strategy' | 'unit';

/** Bucket a ledger batch by origin so the trajectory panel can filter by source. */
export function ledgerCategory(b: Pick<LedgerBatch, 'kind' | 'unit_id'>): LedgerCategory {
  if (b.unit_id.startsWith('MR-')) return 'mining';
  if (b.kind === 'discovery') return 'discovery';
  if (b.kind === 'unit') return 'unit';
  return 'strategy';
}
