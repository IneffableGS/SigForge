// Regime state board (GET /api/regime/board). Research context only: a state
// never forms an intent. WARMUP rows have no state and are shown as such.
import { translate } from '../i18n';

export type RegimeTimeframe = '1h' | '4h' | '1d';

export interface RegimeInvalidation {
  condition: string;
  metric: string;
  value: number | null;
  threshold: number;
  distance: number | null;
}

export interface RegimeRow {
  symbol: string;
  state: string;
  direction?: 'up' | 'down' | null;
  confidence?: number;
  indicators?: Record<string, number | null>;
  invalidation?: RegimeInvalidation;
  bars: number;
  required_bars?: number;
  last_bar_ts: string | null;
  reason?: string;
}

export interface RegimeBoard {
  available: boolean;
  timeframe: RegimeTimeframe;
  reason?: string;
  stale?: boolean;
  newest_bar_ts?: string | null;
  counts?: Record<string, number>;
  rows: RegimeRow[];
}

export function stateLabel(row: RegimeRow): string {
  switch (row.state) {
    case 'trending':
      return row.direction === 'down'
        ? translate('regime.state.trendDown')
        : row.direction === 'up'
        ? translate('regime.state.trendUp')
        : translate('regime.state.trend');
    case 'ranging':
      return translate('regime.state.ranging');
    case 'high_volatility':
      return translate('regime.state.highVol');
    case 'WARMUP':
      return translate('regime.state.warmup');
    default:
      return row.state;
  }
}

export function stateClass(row: RegimeRow): string {
  if (row.state === 'trending') return row.direction === 'down' ? 'bg-red-900/60 text-red-300' : 'bg-emerald-900/60 text-emerald-300';
  if (row.state === 'high_volatility') return 'bg-amber-900/60 text-amber-300';
  if (row.state === 'ranging') return 'bg-sky-900/60 text-sky-300';
  return 'bg-slate-800 text-slate-400';
}

// Closest to flipping first; warm-up rows last.
export function sortByDistance(rows: RegimeRow[]): RegimeRow[] {
  const key = (r: RegimeRow) => (r.invalidation?.distance === null || r.invalidation?.distance === undefined
    ? Number.POSITIVE_INFINITY
    : Math.abs(r.invalidation.distance));
  return [...rows].sort((a, b) => key(a) - key(b) || a.symbol.localeCompare(b.symbol));
}
