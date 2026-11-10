import { useCallback, useEffect, useMemo, useState } from 'react';
import type {
  AuditLogEntry,
  BinanceAccountInfo,
  ExecutionEnvironment,
  MarketSnapshot,
  MarketSymbol,
  Position,
  SafetyState,
  TradeIntent,
} from '../types';
import { DEFAULT_DRAFT_LEVERAGE } from '../utils/leverageBrackets';
import { sizeDraft, type BackendExecutionIntent } from '../utils/draftIntent';
import { quoteProblem, type TickerFeedStatus } from '../utils/tickerFeed';
import { apiFetch } from '../utils/api';
import type { KillSwitchBody } from '../generated/bodies';
import {
  interpretKillSwitchResponse,
  opensBlocked,
} from '../utils/safety';
import { isNum } from '../utils/math';
import { paperFillsToStream, paperOrdersToStream, type StreamFill, type StreamOrder } from '../utils/executionStream';
import { translate, type MessageKey } from '../i18n';

// Fail-closed guard text in the active UI language (canonical zh copy lives in utils/safety).
const mainnetExternalOnly = () => translate('safety.mainnetExternalOnly');

// --- Backend paper account (/api/simulation/paper/*, PAPER_EVIDENCE_ONLY) ---

interface PaperOrder {
  order_id: string;
  symbol: string;
  side: 'buy' | 'sell';
  qty: number;
  status: 'OPEN' | 'FILLED' | 'PARTIALLY_FILLED' | 'REJECTED' | 'EXPIRED';
  reason: string | null;
  decision_ts_s: number;
}

interface PaperFill {
  fill_id: string;
  order_id: string;
  symbol: string;
  side: 'buy' | 'sell';
  qty: number;
  price: number;
  fee: number;
  ts_s: number;
  /** Mid at the decision; null when no quote was recorded just before it. */
  decision_mid: number | null;
  /** Fill vs decision mid, positive = cost (fees excluded). */
  slippage_bps: number | null;
}

interface PaperPosition {
  symbol: string;
  qty: number;
  avgEntry: number | null;
  realizedPnl: number;
  fees: number;
  mark: number | null;
  markSource: string | null;
  unrealizedPnl: number | null;
}

interface PaperState {
  orders: PaperOrder[];
  fills: PaperFill[];
  positions: PaperPosition[];
  quotes_available: boolean;
}

const PAPER_REFRESH_MS = 5000;
// Fills need the quote at decision + 1 s, written by the collector ~2 s later.
const SETTLE_ATTEMPTS = 8;
const SETTLE_INTERVAL_MS = 1500;

async function fetchPaperState(): Promise<PaperState | null> {
  try {
    const res = await apiFetch('/api/simulation/paper/state');
    if (!res.ok) return null;
    const body = await res.json();
    return body?.state ?? null;
  } catch {
    return null;
  }
}

async function settlePaper(): Promise<void> {
  try {
    await apiFetch('/api/simulation/paper/settle', { method: 'POST' });
  } catch {
    /* next refresh retries */
  }
}

async function submitPaperOrder(
  symbol: string,
  side: 'buy' | 'sell',
  qty: number,
  clientRef?: string
): Promise<{ ok: true; orderId: string } | { ok: false; error: string }> {
  try {
    const res = await apiFetch('/api/simulation/paper/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol, side, qty, orderType: 'market', ...(clientRef ? { clientRef } : {}) }),
    });
    const body = await res.json().catch(() => null);
    if (!res.ok || !body?.order) return { ok: false, error: body?.error || `HTTP ${res.status}` };
    return { ok: true, orderId: body.order.order_id };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}

/** Settle until the given order (or every order) is no longer OPEN; returns the last state. */
async function settleUntilDone(
  refresh: () => Promise<PaperState | null>,
  orderId?: string
): Promise<PaperState | null> {
  let state: PaperState | null = null;
  for (let i = 0; i < SETTLE_ATTEMPTS; i++) {
    await new Promise(r => setTimeout(r, SETTLE_INTERVAL_MS));
    await settlePaper();
    state = await refresh();
    const open = (state?.orders ?? []).filter(o => o.status === 'OPEN' && (!orderId || o.order_id === orderId));
    if (state && open.length === 0) break;
  }
  return state;
}

const toMarketSymbol = (symbol: string) =>
  (symbol.endsWith('USDT') ? `${symbol.slice(0, -4)}/USDT` : symbol) as MarketSymbol;

const paperPositionId = (symbol: string) => `paper-${symbol}`;

function paperPositionView(p: PaperPosition, environment: ExecutionEnvironment): Position {
  const entry = p.avgEntry ?? NaN;
  const size = Math.abs(p.qty);
  const unrealized = p.unrealizedPnl ?? NaN;
  return {
    id: paperPositionId(p.symbol),
    symbol: toMarketSymbol(p.symbol),
    side: p.qty > 0 ? 'LONG' : 'SHORT',
    entryPrice: entry,
    currentPrice: p.mark ?? NaN,
    sizeUsdt: size * (p.mark ?? entry),
    // Unleveraged netting account: PnL = qty x price move; no SL/TP orders, no liquidation.
    leverage: 1,
    unrealizedPnlUsdt: unrealized,
    unrealizedPnlPct: size > 0 && entry > 0 ? unrealized / (size * entry) : NaN,
    stopLoss: null,
    takeProfit: null,
    liquidationPrice: null,
    environment,
    openTime: NaN,
    strategySource: 'paper account (recorded quotes)',
    quantity: size,
    marginType: null,
  };
}

/** The paper account's fills and order outcomes, newest first; `loaded` false until the first read. */
export interface PaperStream {
  loaded: boolean;
  fills: StreamFill[];
  orders: StreamOrder[];
  quotesAvailable: boolean | null;
}

/** What a close did: the paper order's final status, or why nothing was sent. */
export interface CloseResult {
  ok: boolean;
  status?: string;
  error?: string;
}

export interface DraftOptions {
  /** Defaults to the selected symbol; a scan row passes its own. */
  symbol?: MarketSymbol;
  /** Margin share of equity for a manual draft (default 5%). */
  marginPct?: number;
  leverage?: number;
  /** Backend execution intent to size from; its side must equal the draft direction. */
  backend?: BackendExecutionIntent | null;
}

export interface ExecutionDeskDeps {
  environment: ExecutionEnvironment;
  /** Derived from the backend kill-switch status; never set locally. */
  safetyState: SafetyState;
  marketSnapshots: Record<string, MarketSnapshot>;
  binanceAccount: BinanceAccountInfo | null;
  selectedSymbol: MarketSymbol;
  selectedLeverage: number;
  /** Operator-set equity; null until set (the authenticated wallet balance wins when present). */
  userAccountEquity: number | null;
  tickerFeed: TickerFeedStatus;
  availableSymbols: any[];
  addAuditLog: (entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => void;
  /** Re-reads only the kill-switch status (bounded by a timeout), not the whole snapshot. */
  refreshSafetyStatus: () => Promise<void>;
}

/**
 * Trade intents, the backend paper account (demo/paper) and kill-switch commands.
 * Mainnet orders are never dispatched from the browser (MAINNET_EXTERNAL_ONLY).
 */
export function useExecutionDesk(deps: ExecutionDeskDeps) {
  const {
    environment,
    safetyState,
    marketSnapshots,
    binanceAccount,
    selectedSymbol,
    selectedLeverage,
    userAccountEquity,
    tickerFeed,
    availableSymbols,
    addAuditLog,
    refreshSafetyStatus,
  } = deps;

  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
  // Why the last draft attempt was refused (shown by the view that asked); null after a draft.
  const [lastDraftBlock, setLastDraftBlock] = useState<string | null>(null);
  const [executionHistory, setExecutionHistory] = useState<TradeIntent[]>([]);
  // Demo / paper ledger lives in the backend quote-based paper account.
  const [paperState, setPaperState] = useState<PaperState | null>(null);

  const refreshPaper = useCallback(async (): Promise<PaperState | null> => {
    const state = await fetchPaperState();
    if (state) setPaperState(state);
    return state;
  }, []);

  // Keep the paper ledger current: settle open orders on newly recorded quotes.
  useEffect(() => {
    if (environment === 'mainnet') return;
    let stopped = false;
    const tick = async () => {
      const state = await fetchPaperState();
      if (state && state.orders.some(o => o.status === 'OPEN')) await settlePaper();
      if (!stopped) await refreshPaper();
    };
    void tick();
    const timer = setInterval(() => void tick(), PAPER_REFRESH_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [environment, refreshPaper]);

  const simulatedPositions: Position[] = useMemo(
    () => (paperState?.positions ?? []).filter(p => p.qty !== 0).map(p => paperPositionView(p, environment)),
    [paperState, environment]
  );
  const paperStream: PaperStream = useMemo(
    () => ({
      loaded: paperState !== null,
      fills: paperFillsToStream(paperState?.fills),
      orders: paperOrdersToStream(paperState?.orders),
      quotesAvailable: paperState ? paperState.quotes_available : null,
    }),
    [paperState]
  );

  // Positions Truth: In Mainnet, bound to actual Binance Futures positions!
  // In demo / paper, bound to simulatedPositions.
  const positions: Position[] = useMemo(() => {
    if (environment === 'mainnet') {
      if (binanceAccount && binanceAccount.authenticated && Array.isArray(binanceAccount.positions)) {
        return binanceAccount.positions.map((p, idx): Position => {
          // /fapi/v2/account rows carry no mark or liquidation price (null): show "--", never $0.
          const mark = isNum(p.markPrice) && p.markPrice > 0 ? p.markPrice : NaN;
          const lev = isNum(p.leverage) && p.leverage > 0 ? p.leverage : NaN;
          const entryMargin = isNum(p.entryPrice) && p.entryPrice > 0 ? Math.abs(p.positionAmt * p.entryPrice) / lev : NaN;
          return {
            id: `binance-pos-${p.symbol}-${idx}`,
            symbol: (p.symbol.includes('USDT') ? `${p.symbol.replace('USDT', '')}/USDT` : p.symbol) as MarketSymbol,
            side: p.positionAmt > 0 ? 'LONG' : 'SHORT',
            entryPrice: isNum(p.entryPrice) ? p.entryPrice : NaN,
            currentPrice: mark,
            sizeUsdt: Math.abs(p.positionAmt) * mark,
            leverage: lev,
            unrealizedPnlUsdt: isNum(p.unrealizedProfit) ? p.unrealizedProfit : NaN,
            unrealizedPnlPct: isNum(p.unrealizedProfit) && entryMargin > 0 ? p.unrealizedProfit / entryMargin : NaN,
            // The account endpoint carries no SL/TP orders; never derive them from the entry.
            stopLoss: null,
            takeProfit: null,
            liquidationPrice: isNum(p.liquidationPrice) && p.liquidationPrice > 0 ? p.liquidationPrice : null,
            environment: 'mainnet',
            // The account endpoint has no open time.
            openTime: NaN,
            strategySource: 'Binance Live Account',
            quantity: isNum(p.positionAmt) ? Math.abs(p.positionAmt) : null,
            marginType: typeof p.marginType === 'string' ? p.marginType.toUpperCase() : null,
          };
        });
      }
      return []; // Unauthenticated: nothing is readable (the views say so instead of "flat").
    }
    return simulatedPositions;
  }, [environment, binanceAccount, simulatedPositions]);

  // Close every open paper position with an opposite market order.
  const flattenPaper = useCallback(async (): Promise<number> => {
    const state = await refreshPaper();
    const open = (state?.positions ?? []).filter(p => p.qty !== 0);
    for (const pos of open) {
      const res = await submitPaperOrder(pos.symbol, pos.qty > 0 ? 'sell' : 'buy', Math.abs(pos.qty));
      if (!res.ok) {
        addAuditLog({ level: 'ERROR', plane: 'Execution', message: translate('runtime.audit.flattenFailed', { symbol: pos.symbol, error: res.error }) });
      }
    }
    if (open.length > 0) await settleUntilDone(refreshPaper);
    return open.length;
  }, [refreshPaper, addAuditLog]);

  const clearSimulatedPositions = useCallback(async () => {
    const count = await flattenPaper();
    addAuditLog({
      level: 'INFO',
      plane: 'Execution',
      message: translate('runtime.audit.flattenSubmitted', { n: count }),
    });
  }, [flattenPaper, addAuditLog]);

  // A drafted intent is bound to its environment; drop it when the environment changes.
  useEffect(() => {
    setPendingIntent(null);
  }, [environment]);

  /**
   * Draft a TradeIntent for the HITL card. Fails closed without a live mark or a known equity.
   * ``backend`` (the decision pipeline's or a scan row's execution intent) fixes size and
   * stop / target; without it the draft is manual (margin share x leverage, no stop / target).
   */
  const generateTradeIntent = useCallback(
    (direction: 'BUY' | 'SELL', options: DraftOptions = {}): TradeIntent | null => {
      const symbol = options.symbol ?? selectedSymbol;
      const block = (key: MessageKey, params: Record<string, string | number> = {}) => {
        const message = translate(key, { symbol, ...params });
        setLastDraftBlock(message);
        addAuditLog({ level: 'WARN', plane: 'Policy', message });
        return null;
      };
      if (opensBlocked(safetyState)) {
        const message = translate('runtime.audit.intentRejected', { state: safetyState });
        setLastDraftBlock(message);
        addAuditLog({ level: 'ERROR', plane: 'Policy', message });
        return null;
      }
      if (options.backend && options.backend.side !== direction) return block('runtime.audit.intentSideMismatch', { side: direction });

      const snap = marketSnapshots[symbol];
      const problem = quoteProblem(snap, tickerFeed, Date.now());
      if (problem !== null || !snap || snap.markPrice === null) {
        return block(problem === 'FEED_ERROR' || problem === 'STALE' ? 'runtime.audit.intentStaleMark' : 'runtime.audit.intentNoMark', {
          error: tickerFeed.error ?? '--',
        });
      }
      const markPrice = snap.markPrice;

      const equity =
        binanceAccount && binanceAccount.authenticated && isNum(binanceAccount.totalWalletBalance) && binanceAccount.totalWalletBalance > 0
          ? binanceAccount.totalWalletBalance
          : userAccountEquity;
      if (equity === null || !isNum(equity) || equity <= 0) return block('runtime.audit.intentNoEquity');

      const clean = symbol.replace('/', '');
      const spec = availableSymbols.find((s: any) => s?.symbol === clean);
      const sizing = sizeDraft({
        direction,
        equity,
        marginPct: options.marginPct ?? 0.05,
        leverage: options.leverage ?? options.backend?.recommendedLeverage ?? selectedLeverage ?? DEFAULT_DRAFT_LEVERAGE,
        markPrice,
        stepSize: typeof spec?.stepSize === 'string' ? spec.stepSize : undefined,
        backend: options.backend ?? null,
      });
      if (!(sizing.coinQuantity > 0)) return block('runtime.audit.intentBelowStep', { qty: sizing.coinQuantity });

      const intentId = `intent-${Date.now().toString(36)}-${Math.random().toString(36).substring(2, 6)}`;
      const base = symbol.split('/')[0];
      const sizeParams = {
        margin: sizing.marginUsdt.toFixed(2),
        pct: (sizing.marginPct * 100).toFixed(1),
        notional: sizing.notionalUsdt.toFixed(2),
        lev: sizing.leverage,
        qty: sizing.coinQuantity,
        base,
      };

      const newIntent: TradeIntent = {
        intentId,
        symbol,
        direction,
        orderType: 'MARKET',
        markPrice,
        positionSizeUsdt: sizing.notionalUsdt,
        marginUsdt: sizing.marginUsdt,
        coinQuantity: sizing.coinQuantity,
        positionSizePct: sizing.marginPct,
        leverage: sizing.leverage,
        stopLossPrice: sizing.stopLossPrice,
        takeProfitPrice: sizing.takeProfitPrice,
        estimatedRiskUsdt: sizing.estimatedRiskUsdt,
        origin: sizing.origin,
        venueFiltersApplied: sizing.venueFiltersApplied,
        status: 'PENDING_APPROVAL',
        environment,
        createdAt: Date.now(),
        strategySource: sizing.origin === 'backend_intent' ? 'decision pipeline (advisory intent)' : 'manual',
        rationale: translate(
          sizing.origin === 'backend_intent' ? 'runtime.audit.intentRationaleBackend' : 'runtime.audit.intentRationaleManual',
          { side: direction, ...sizeParams },
        ),
      };

      setPendingIntent(newIntent);
      setLastDraftBlock(null);

      addAuditLog({
        level: 'GATE',
        plane: 'Policy',
        message: translate('runtime.audit.intentGenerated', {
          id: intentId,
          side: direction,
          symbol,
          ...sizeParams,
          route: translate(environment === 'mainnet' ? 'runtime.audit.routeMainnet' : 'runtime.audit.routeSim'),
        }),
        metadata: {
          intentId,
          origin: sizing.origin,
          notional: sizing.notionalUsdt,
          marginRequired: sizing.marginUsdt,
          leverage: sizing.leverage,
          coinQuantity: sizing.coinQuantity,
        },
      });

      return newIntent;
    },
    [safetyState, marketSnapshots, tickerFeed, selectedSymbol, selectedLeverage, binanceAccount, userAccountEquity, availableSymbols, environment, addAuditLog]
  );

  // Approval: demo/paper goes to the backend paper account; mainnet is refused.
  const approveIntent = useCallback(async (intentId: string): Promise<{ success: boolean; error?: string; orderId?: string }> => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) {
      return { success: false, error: translate('runtime.audit.noIntent') };
    }

    if (pendingIntent.environment !== environment) {
      return { success: false, error: translate('runtime.audit.envChanged') };
    }

    // Mainnet orders are never dispatched from the browser: only the backend
    // POST /trade path (API key + production execution authorization + HITL) may place them.
    if (pendingIntent.environment === 'mainnet') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: mainnetExternalOnly(),
      });
      return { success: false, error: mainnetExternalOnly() };
    }

    if (opensBlocked(safetyState)) {
      const err = translate('runtime.audit.killActive');
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: err,
      });
      setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: err } : null));
      return { success: false, error: err };
    }

    setPendingIntent(prev => (prev ? { ...prev, status: 'EXECUTING', executionError: undefined } : null));

    // Demo / Paper: a market order on the backend paper account, filled on the
    // recorded book (touch price, top-of-book size, fees); nothing reaches a venue.
    const intent = pendingIntent;
    const fail = (err: string) => {
      addAuditLog({ level: 'ERROR', plane: 'Execution', message: err });
      setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: err } : null));
      return { success: false, error: err };
    };
    const qty = intent.coinQuantity ?? (intent.markPrice > 0 ? intent.positionSizeUsdt / intent.markPrice : NaN);
    if (!isNum(qty) || qty <= 0) return fail(translate('runtime.audit.badQty', { qty }));
    const submitted = await submitPaperOrder(intent.symbol, intent.direction === 'BUY' ? 'buy' : 'sell', qty, intent.intentId);
    if (!submitted.ok) return fail(translate('runtime.audit.orderRejected', { error: submitted.error }));

    const state = await settleUntilDone(refreshPaper, submitted.orderId);
    const order = state?.orders.find(o => o.order_id === submitted.orderId);
    if (!order || order.status === 'OPEN') return fail(translate('runtime.audit.orderPending', { id: submitted.orderId }));
    if (order.status !== 'FILLED' && order.status !== 'PARTIALLY_FILLED') {
      return fail(translate('runtime.audit.orderNotFilled', { status: order.status, reason: order.reason ? ` (${order.reason})` : '' }));
    }

    setExecutionHistory(prev => [{ ...intent, status: 'FILLED' }, ...prev]);
    setPendingIntent(null);
    const fill = state?.fills.find(f => f.order_id === order.order_id);
    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: translate('runtime.audit.filled', {
        partial: order.status === 'PARTIALLY_FILLED' ? translate('runtime.audit.partial') : '',
        side: intent.direction,
        symbol: intent.symbol,
        price: fill ? translate('runtime.audit.fillPrice', { price: fill.price.toLocaleString('en-US') }) : '',
        slippage: fill && isNum(fill.slippage_bps) ? translate('runtime.audit.fillSlippage', { bps: fill.slippage_bps.toFixed(2) }) : '',
      }),
      metadata: { orderId: order.order_id, reason: order.reason },
    });
    return { success: true, orderId: order.order_id };
  }, [pendingIntent, environment, safetyState, addAuditLog, refreshPaper]);

  // Reject Intent
  const rejectIntent = useCallback((intentId: string, reason: string = translate('runtime.audit.operatorRejected')) => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) return;

    const rejectedIntent: TradeIntent = {
      ...pendingIntent,
      status: 'REJECTED',
    };

    setExecutionHistory(prev => [rejectedIntent, ...prev]);
    setPendingIntent(null);

    addAuditLog({
      level: 'WARN',
      plane: 'Policy',
      message: translate('runtime.audit.intentRejectedLog', { id: intentId, reason }),
    });
  }, [pendingIntent, addAuditLog]);

  // Close Position (the desk asks for confirmation first); returns what happened.
  const closePosition = useCallback(async (positionId: string): Promise<CloseResult> => {
    const target = positions.find(p => p.id === positionId);
    if (!target) return { ok: false, error: translate('runtime.audit.closeGone') };

    // Mainnet: the browser never sends orders (close included).
    if (environment === 'mainnet') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: mainnetExternalOnly(),
      });
      return { ok: false, error: mainnetExternalOnly() };
    }

    const raw = paperState?.positions.find(p => paperPositionId(p.symbol) === positionId);
    if (!raw || raw.qty === 0) return { ok: false, error: translate('runtime.audit.closeGone') };
    const res = await submitPaperOrder(raw.symbol, raw.qty > 0 ? 'sell' : 'buy', Math.abs(raw.qty));
    if (!res.ok) {
      addAuditLog({ level: 'ERROR', plane: 'Execution', message: translate('runtime.audit.closeRejected', { symbol: target.symbol, error: res.error }) });
      return { ok: false, error: res.error };
    }
    const state = await settleUntilDone(refreshPaper, res.orderId);
    const order = state?.orders.find(o => o.order_id === res.orderId);
    addAuditLog({
      level: order?.status === 'FILLED' ? 'EXECUTION' : 'WARN',
      plane: 'Execution',
      message: translate('runtime.audit.closeResult', {
        side: target.side,
        symbol: target.symbol,
        status: order?.status ?? 'UNKNOWN',
        reason: order?.reason ? ` (${order.reason})` : '',
      }),
    });
    const status = order?.status ?? 'UNKNOWN';
    return status === 'FILLED' || status === 'PARTIALLY_FILLED'
      ? { ok: true, status }
      : { ok: false, status, error: order?.reason ?? undefined };
  }, [positions, environment, addAuditLog, paperState, refreshPaper]);

  // Kill switch: backed by the durable backend SafetyStateMachine.
  const callKillSwitch = useCallback(
    async (path: string, confirm: string, reason: string): Promise<{ ok: boolean; error?: string }> => {
      try {
        const payload: KillSwitchBody = { reason, operator: 'react-ui', confirm };
        const res = await apiFetch(path, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        let body: unknown = null;
        try {
          body = await res.json();
        } catch {
          /* non-JSON body */
        }
        return interpretKillSwitchResponse(res.status, body, res.statusText || 'Unauthorized');
      } catch (e) {
        return { ok: false, error: e instanceof Error ? e.message : String(e) };
      }
    },
    []
  );

  const engageKillSwitch = useCallback(
    async (reason: string) => {
      const result = await callKillSwitch('/api/governance/kill-switch', 'KILL_HALT', reason);
      if (result.ok) {
        setPendingIntent(null);
      }
      addAuditLog({
        level: result.ok ? 'ERROR' : 'WARN',
        plane: 'Policy',
        message: result.ok
          ? translate('runtime.audit.killEngaged', { reason })
          : translate('runtime.audit.killFailed', { error: result.error }),
      });
      await refreshSafetyStatus();
      return result;
    },
    [callKillSwitch, addAuditLog, refreshSafetyStatus]
  );

  const resumeTrading = useCallback(
    async (reason: string) => {
      const result = await callKillSwitch('/api/governance/kill-switch/reset', 'RESUME_TRADING', reason);
      addAuditLog({
        level: result.ok ? 'INFO' : 'WARN',
        plane: 'Policy',
        message: result.ok
          ? translate('runtime.audit.resumeOk', { reason })
          : translate('runtime.audit.resumeRejected', { error: result.error }),
      });
      await refreshSafetyStatus();
      return result;
    },
    [callKillSwitch, addAuditLog, refreshSafetyStatus]
  );

  // Emergency Flatten
  const triggerEmergencyFlatten = useCallback(async () => {
    // Mainnet: nothing is sent from the browser; flatten must go through the backend.
    if (environment === 'mainnet') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: mainnetExternalOnly(),
      });
      return;
    }

    setPendingIntent(null);
    const count = await flattenPaper();
    addAuditLog({
      level: 'WARN',
      plane: 'Execution',
      message: translate('runtime.audit.emergencyFlatten', { n: count }),
    });
  }, [environment, addAuditLog, flattenPaper]);

  // Promotion is never executed in the browser: it requires the
  // sf alpha-lifecycle gates plus human approval. This only records the refusal.
  const promoteHypothesis = useCallback((hypoId: string) => {
    addAuditLog({
      level: 'WARN',
      plane: 'Evolution',
      message: translate('safety.promotionExternalOnly'),
      metadata: { hypothesisId: hypoId },
    });
  }, [addAuditLog]);

  return {
    positions,
    paperStream,
    pendingIntent,
    lastDraftBlock,
    executionHistory,
    clearSimulatedPositions,
    generateTradeIntent,
    approveIntent,
    rejectIntent,
    closePosition,
    engageKillSwitch,
    resumeTrading,
    triggerEmergencyFlatten,
    promoteHypothesis,
  };
}
