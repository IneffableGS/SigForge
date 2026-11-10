import type { AlphaHypothesis, MarketSymbol } from '../types';

export const HYPOTHESIS_STATUSES: AlphaHypothesis['status'][] = [
  'backlog',
  'validating',
  'passed',
  'shadow',
  'small_capital',
  'production',
  'killed',
];

const text = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);

/**
 * One GET /api/research/pre-registered item (Alpha Lifecycle Ledger) as an AlphaHypothesis.
 * The ledger records no metrics, so the scorecard is all null and no gate passes; fields the ledger
 * leaves out stay null (shown as "--"). Items without an id or with an unknown status are dropped.
 */
export function hypothesisFromLedger(item: any): AlphaHypothesis | null {
  if (!item || typeof item.hypothesis_id !== 'string' || !HYPOTHESIS_STATUSES.includes(item.status)) return null;
  return {
    id: item.hypothesis_id,
    name: text(item.name) ?? item.hypothesis_id,
    author: text(item.author),
    targetSymbol: text(item.target_symbol) as MarketSymbol | null,
    timeframe: text(item.target_timeframe),
    description: text(item.description) ?? text(item.hypothesis_text) ?? '',
    status: item.status,
    regimeTarget: Array.isArray(item.target_regimes) ? item.target_regimes.filter((r: unknown) => typeof r === 'string') : [],
    scorecard: {
      ic: null,
      ic_ir: null,
      netEdgeBps: null,
      oosSamples: null,
      sharpeRatio: null,
      maxDrawdownPct: null,
      calmarRatio: null,
      stability: null,
      decayHalfLifeHours: null,
    },
    gates: { edgeGatePassed: false, sampleGatePassed: false, confidenceGatePassed: false, regimeSlicedPassed: false },
  };
}
