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

export interface DraftSizingInput {
  direction: 'BUY' | 'SELL';
  /** Known USDT equity (authenticated wallet or operator-set); never a preset. */
  equity: number;
  /** Margin share of equity for a manual draft (0.001 .. 1). */
  marginPct: number;
  leverage: number;
  /** Live premiumIndex mark. */
  markPrice: number;
  /** exchangeInfo LOT_SIZE stepSize; undefined when the symbol's filters are not loaded. */
  stepSize?: string;
  backend?: BackendExecutionIntent | null;
}

export interface DraftSizing {
  coinQuantity: number;
  notionalUsdt: number;
  marginUsdt: number;
  marginPct: number;
  leverage: number;
  stopLossPrice: number | null;
  takeProfitPrice: number | null;
  estimatedRiskUsdt: number | null;
  origin: 'backend_intent' | 'manual';
  venueFiltersApplied: boolean;
}

function snapToStep(qty: number, stepSize: string | undefined): { qty: number; snapped: boolean } {
  const step = Number(stepSize);
  if (!stepSize || !Number.isFinite(step) || step <= 0) return { qty: Number(qty.toFixed(8)), snapped: false };
  const decimals = Math.max(0, (stepSize.split('.')[1] || '').replace(/0+$/, '').length);
  return { qty: Number((Math.floor(qty / step + 1e-9) * step).toFixed(decimals)), snapped: true };
}

/**
 * Size a draft. A backend intent fixes quantity, notional and its stop / target; a manual
 * draft is margin x leverage at the mark, with no stop or target (the paper account places none).
 */
export function sizeDraft(input: DraftSizingInput): DraftSizing {
  const leverage = Math.max(1, Math.round(input.leverage));
  const b = input.backend && input.backend.side === input.direction ? input.backend : null;
  if (b) {
    const { qty, snapped } = snapToStep(b.quantity, input.stepSize);
    const notional = Number((qty * input.markPrice).toFixed(2));
    const margin = Number((notional / leverage).toFixed(2));
    return {
      coinQuantity: qty,
      notionalUsdt: notional,
      marginUsdt: margin,
      marginPct: margin / input.equity,
      leverage,
      stopLossPrice: b.stopLossPrice,
      takeProfitPrice: b.takeProfitPrice,
      estimatedRiskUsdt: b.stopLossPrice !== null ? Number((Math.abs(input.markPrice - b.stopLossPrice) * qty).toFixed(2)) : null,
      origin: 'backend_intent',
      venueFiltersApplied: snapped,
    };
  }
  const budgetPct = Math.min(1, Math.max(0.001, input.marginPct));
  const budget = Number((input.equity * budgetPct).toFixed(2));
  const { qty, snapped } = snapToStep((budget * leverage) / input.markPrice, input.stepSize);
  const notional = Number((qty * input.markPrice).toFixed(2));
  // The margin the rounded-down quantity actually uses (<= the budget), never the budget itself.
  const margin = Number((notional / leverage).toFixed(2));
  return {
    coinQuantity: qty,
    notionalUsdt: notional,
    marginUsdt: margin,
    marginPct: margin / input.equity,
    leverage,
    stopLossPrice: null,
    takeProfitPrice: null,
    estimatedRiskUsdt: null,
    origin: 'manual',
    venueFiltersApplied: snapped,
  };
}
