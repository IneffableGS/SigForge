/** Page sizes offered by list pages (alerts, audit log). */
export const PAGE_SIZES = [20, 50, 100] as const;
export type PageSize = (typeof PAGE_SIZES)[number];

/** Number of pages for `total` rows; an empty list still has page 1. */
export const pageCount = (total: number, size: number): number => Math.max(1, Math.ceil(Math.max(0, total) / size));

/** `page` (1-based) kept inside 1..pageCount; non-numbers fall back to 1. */
export const clampPage = (page: number, total: number, size: number): number =>
  Number.isFinite(page) ? Math.min(pageCount(total, size), Math.max(1, Math.trunc(page))) : 1;

/** The 0-based slice start and the 1-based "from-to" shown to the reader (0-0 when empty). */
export function pageWindow(page: number, size: number, total: number): { start: number; from: number; to: number } {
  const p = clampPage(page, total, size);
  const start = (p - 1) * size;
  return { start, from: total === 0 ? 0 : start + 1, to: Math.min(start + size, total) };
}

/** The rows of one page of a list held in memory. */
export const pageSlice = <T,>(rows: T[], page: number, size: number): T[] => {
  const { start } = pageWindow(page, size, rows.length);
  return rows.slice(start, start + size);
};
