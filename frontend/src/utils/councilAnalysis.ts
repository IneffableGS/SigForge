import type { CouncilForecast, RegimeType, StanceType } from '../types';
import { isNum } from './math';

/** Seat stance from the backend seat score (bias x confidence); display bands only. */
export function stanceFromScore(score: unknown): StanceType {
  if (!isNum(score)) return 'NEUTRAL';
  if (score >= 0.45) return 'STRONG_LONG';
  if (score >= 0.15) return 'LEAN_LONG';
  if (score <= -0.45) return 'STRONG_SHORT';
  if (score <= -0.15) return 'LEAN_SHORT';
  return 'NEUTRAL';
}

const REGIMES: readonly RegimeType[] = ['trending', 'ranging', 'high_volatility', 'event_risk'];

/** The council's own regime (backend `nativeRegime`); anything else reads 'unknown', never a guessed regime. */
export function councilRegime(native: unknown): RegimeType | 'unknown' {
  const value = typeof native === 'string' ? native.trim().toLowerCase() : '';
  return (REGIMES as readonly string[]).includes(value) ? (value as RegimeType) : 'unknown';
}

const numOrNull = (v: unknown): number | null => (isNum(v) ? v : null);

/** The backend forecast block of an analysis, unchanged except return -> bps; null when absent. */
export function forecastFromAnalysis(analysis: any): CouncilForecast | null {
  const f = analysis?.forecast;
  if (!f || typeof f !== 'object') return null;
  const ret = numOrNull(f.forecastReturn);
  return {
    trend: typeof f.trend === 'string' ? f.trend : null,
    returnBps: ret === null ? null : Math.round(ret * 10000 * 10) / 10,
    directionProb: numOrNull(f.directionProb),
    confidence: numOrNull(f.confidence),
    horizonBars: numOrNull(f.horizon),
    timeframe: typeof analysis?.timeframe === 'string' ? analysis.timeframe : null,
  };
}

/** Seat evidence lines, verbatim; non-strings dropped. */
export function seatEvidence(raw: unknown): string[] {
  return Array.isArray(raw) ? raw.filter((e): e is string => typeof e === 'string' && e.length > 0) : [];
}
