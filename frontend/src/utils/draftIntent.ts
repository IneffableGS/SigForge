import type { MarketSymbol } from '../types';

/**
 * The part of a backend (advisory) execution intent a draft is sized from: the decision
 * pipeline's ``analysis.executionIntent`` or a universe-scan row's ``executionIntent``.
 * The backend returns none on HOLD; then nothing may be drafted from its verdict.
 */
export interface BackendExecutionIntent {
  side: 'BUY' | 'SELL';
  quantity: number;
  notionalUsdt: number;
  stopLossPrice: number | null;
  takeProfitPrice: number | null;
  recommendedLeverage: number | null;
}

const finitePositive = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0;

/**
 * The backend execution intent for ``symbol`` (UI form ``BTC/USDT``), or null when the
 * backend gave none, it belongs to another symbol, or it lacks a side / size.
 */
export function backendIntentFor(
  source: { symbol?: unknown; executionIntent?: any } | null | undefined,
  symbol: MarketSymbol | string,
): BackendExecutionIntent | null {
  const intent = source?.executionIntent;
  if (!intent || (intent.side !== 'BUY' && intent.side !== 'SELL')) return null;
  const clean = String(symbol).replace('/', '').toUpperCase();
  const owner = String(intent.symbol ?? source?.symbol ?? '').replace('/', '').toUpperCase();
  if (owner !== clean) return null;
  if (!finitePositive(intent.quantity) || !finitePositive(intent.notionalUsdt)) return null;
  return {
    side: intent.side,
    quantity: intent.quantity,
    notionalUsdt: intent.notionalUsdt,
    stopLossPrice: finitePositive(intent.stopLossPrice) ? intent.stopLossPrice : null,
    takeProfitPrice: finitePositive(intent.takeProfitPrice) ? intent.takeProfitPrice : null,
    recommendedLeverage: finitePositive(intent.recommendedLeverage) ? Math.round(intent.recommendedLeverage) : null,
  };
}
