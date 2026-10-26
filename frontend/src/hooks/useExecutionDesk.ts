import { useCallback, useEffect, useMemo, useState } from 'react';
import type {
  AlphaHypothesis,
  AuditLogEntry,
  BinanceAccountInfo,
  CouncilConsensus,
  ExecutionEnvironment,
  MarketSnapshot,
  MarketSymbol,
  OrderFill,
  Position,
  SafetyState,
  TradeIntent,
} from '../types';
import { USER_FAVORITE_LEVERAGE } from '../utils/leverageBrackets';
import { apiFetch } from '../utils/api';
import type { KillSwitchBody } from '../generated/bodies';
import {
  interpretKillSwitchResponse,
  opensBlocked,
  MAINNET_EXTERNAL_ONLY,
  PROMOTION_EXTERNAL_ONLY,
} from '../utils/safety';
import { isNum } from '../utils/math';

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
  };
}

function paperFillView(f: PaperFill, environment: ExecutionEnvironment): OrderFill {
  return {
    fillId: f.fill_id,
    intentId: f.order_id,
    symbol: toMarketSymbol(f.symbol),
    side: f.side === 'buy' ? 'BUY' : 'SELL',
    fillPrice: f.price,
    quantity: f.qty,
    filledNotional: f.qty * f.price,
    feeUsdt: f.fee,
    environment,
    timestamp: f.ts_s * 1000,
  };
}

export interface ExecutionDeskDeps {
  environment: ExecutionEnvironment;
  /** Derived from the backend kill-switch status; never set locally. */
  safetyState: SafetyState;
  marketSnapshots: Record<string, MarketSnapshot>;
  binanceAccount: BinanceAccountInfo | null;
  selectedSymbol: MarketSymbol;
  selectedLeverage: number;
  userAccountEquity: number;
  latestAnalysis: any;
  availableSymbols: any[];
  hypotheses: AlphaHypothesis[];
  councilConsensus: CouncilConsensus;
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
    latestAnalysis,
    availableSymbols,
    hypotheses,
    councilConsensus,
    addAuditLog,
    refreshSafetyStatus,
  } = deps;

  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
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
  const recentFills: OrderFill[] = useMemo(
    () => (paperState?.fills ?? []).slice().reverse().map(f => paperFillView(f, environment)),
    [paperState, environment]
  );

  // Positions Truth: In Mainnet, bound to actual Binance Futures positions!
  // In demo / paper, bound to simulatedPositions.
  const positions: Position[] = useMemo(() => {
    if (environment === 'mainnet') {
      if (binanceAccount && binanceAccount.authenticated && Array.isArray(binanceAccount.positions)) {
        return binanceAccount.positions.map((p, idx) => ({
          id: `binance-pos-${p.symbol}-${idx}`,
          symbol: (p.symbol.includes('USDT') ? `${p.symbol.replace('USDT', '')}/USDT` : p.symbol) as MarketSymbol,
          side: p.positionAmt > 0 ? 'LONG' : 'SHORT',
          entryPrice: p.entryPrice,
          currentPrice: p.markPrice,
          sizeUsdt: Math.abs(p.positionAmt * p.markPrice),
          leverage: p.leverage,
          unrealizedPnlUsdt: p.unrealizedProfit,
          unrealizedPnlPct: p.entryPrice > 0 ? p.unrealizedProfit / (Math.abs(p.positionAmt * p.entryPrice) / p.leverage) : 0,
          // The account endpoint carries no SL/TP orders; never derive them from the entry.
          stopLoss: null,
          takeProfit: null,
          liquidationPrice: p.liquidationPrice,
          environment: 'mainnet',
          openTime: Date.now(),
          strategySource: 'Binance Live Account',
        }));
      }
      return []; // Truthful zero positions if Binance has no active positions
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
        addAuditLog({ level: 'ERROR', plane: 'Execution', message: `模拟平仓失败 ${pos.symbol}：${res.error}` });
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
      message: `已提交 ${count} 笔模拟平仓（按记录的盘口成交，非 OMS truth）。`,
    });
  }, [flattenPaper, addAuditLog]);

  // A drafted intent is bound to its environment; drop it when the environment changes.
  useEffect(() => {
    setPendingIntent(null);
  }, [environment]);

  // Generate Trade Intent with True USDT Capital Sizing & Dynamic Leverage
  const generateTradeIntent = useCallback(
    (direction: 'BUY' | 'SELL', customPct: number = 0.05, customLeverage?: number): TradeIntent | null => {
      if (opensBlocked(safetyState)) {
        addAuditLog({
          level: 'ERROR',
          plane: 'Policy',
          message: `Intent generation rejected: 新开仓被阻止：safety state = ${safetyState}`,
        });
        return null;
      }

      if (positions.length >= 3) {
        addAuditLog({
          level: 'WARN',
          plane: 'Policy',
          message: 'Intent generation blocked: Maximum 3 active positions reached. Close an existing position first.',
        });
        return null;
      }

      const snap = marketSnapshots[selectedSymbol];
      if (!snap || !isNum(snap.markPrice) || snap.markPrice <= 0) {
        addAuditLog({
          level: 'WARN',
          plane: 'Policy',
          message: `Intent generation blocked: no live mark price for ${selectedSymbol} yet (market data not loaded).`,
        });
        return null;
      }
      const markPrice = snap.markPrice;
      const lev = customLeverage ?? selectedLeverage ?? USER_FAVORITE_LEVERAGE;

      // Effective Capital Consideration: actual Binance wallet balance (USDT) or configured capital
      const effectiveCapital =
        binanceAccount && binanceAccount.authenticated && isNum(binanceAccount.totalWalletBalance) && binanceAccount.totalWalletBalance > 0
          ? binanceAccount.totalWalletBalance
          : userAccountEquity;

      // Allocation percentage of USDT equity: valid range 0.1% to 100%
      const validPct = Math.min(1.0, Math.max(0.001, customPct));
      // Margin capital required in USDT
      const marginRequired = Number((effectiveCapital * validPct).toFixed(2));
      // Position Notional in USDT = Margin * Leverage
      let notional = Number((marginRequired * lev).toFixed(2));

      // Dynamic Position Sizing using candidate pool specs or latestAnalysis execution intent
      let coinQty: number;
      let stopLossPrice: number;
      let takeProfitPrice: number;

      if (
        latestAnalysis?.executionIntent &&
        latestAnalysis.symbol === snap.symbol.replace('/', '') &&
        latestAnalysis.executionIntent.side === direction
      ) {
        coinQty = latestAnalysis.executionIntent.quantity;
        stopLossPrice = latestAnalysis.executionIntent.stopLossPrice;
        takeProfitPrice = latestAnalysis.executionIntent.takeProfitPrice;
        notional = latestAnalysis.executionIntent.notionalUsdt;
      } else {
        const symbolSpec = availableSymbols.find((s: any) => s.symbol === snap.symbol.replace('/', ''));
        const stepSize = symbolSpec?.stepSize || (snap.symbol.includes('DOGE') ? '1' : snap.symbol.includes('SOL') ? '0.01' : '0.001');
        const tickSize = symbolSpec?.tickSize || (snap.symbol.includes('DOGE') ? '0.00001' : '0.01');

        const rawQty = notional / markPrice;
        const stepDecimals = Math.max(0, (stepSize.split('.')[1] || '').length);
        const stepNum = Number(stepSize);
        coinQty = stepNum > 0 ? Number((Math.floor(rawQty / stepNum) * stepNum).toFixed(stepDecimals)) : Number(rawQty.toFixed(stepDecimals));

        const priceDecimals = Math.max(0, (tickSize.split('.')[1] || '').length);
        const tickNum = Number(tickSize);
        const atrApprox = markPrice * 0.025;
        const rawSl = direction === 'BUY' ? markPrice - atrApprox : markPrice + atrApprox;
        const rawTp = direction === 'BUY' ? markPrice + atrApprox * 2.2 : markPrice - atrApprox * 2.2;
        stopLossPrice = tickNum > 0 ? Number((Math.round(rawSl / tickNum) * tickNum).toFixed(priceDecimals)) : Number(rawSl.toFixed(priceDecimals));
        takeProfitPrice = tickNum > 0 ? Number((Math.round(rawTp / tickNum) * tickNum).toFixed(priceDecimals)) : Number(rawTp.toFixed(priceDecimals));
      }

      const estimatedRiskUsdt = Number((marginRequired * 0.025 * lev).toFixed(2));

      const intentId = `intent-${Date.now().toString(36)}-${Math.random().toString(36).substring(2, 6)}`;

      const newIntent: TradeIntent = {
        intentId,
        symbol: selectedSymbol,
        direction,
        orderType: 'MARKET',
        markPrice,
        positionSizeUsdt: notional,
        marginUsdt: marginRequired,
        coinQuantity: coinQty,
        positionSizePct: validPct,
        leverage: lev,
        stopLossPrice,
        takeProfitPrice,
        estimatedRiskUsdt,
        status: 'PENDING_APPROVAL',
        environment,
        createdAt: Date.now(),
        strategySource: hypotheses.find(h => h.status === 'production' || h.status === 'passed')?.id || 'manual',
        rationale: `${councilConsensus.overallStance} 共识。投入保证金: $${marginRequired.toFixed(2)} USDT (占总资产 ${(validPct * 100).toFixed(1)}%)，名义头寸: $${notional.toFixed(2)} USDT (${lev}x 杠杆)，折合约 ${coinQty} ${snap.symbol.split('/')[0]}。`,
        policyVerdict: {
          portfolioEnginePassed: true,
          hardSizingCap: validPct,
          notionalHardCapUsdt: notional,
          maxOpenPositionsCheck: positions.length < 3,
          priceDriftTolerated: true,
        },
      };

      setPendingIntent(newIntent);

      addAuditLog({
        level: 'GATE',
        plane: 'Policy',
        message: `TradeIntent generated: [${intentId}] ${direction} ${selectedSymbol} 保证金: $${marginRequired.toFixed(2)} USDT (${(validPct * 100).toFixed(1)}%), 名义头寸: $${notional.toFixed(2)} USDT (${lev}x, 约 ${coinQty} ${snap.symbol.split('/')[0]}). 待人工确认（${environment === 'mainnet' ? '主网：仅后端 /trade' : '后端模拟账户（非 OMS truth）'}）`,
        metadata: { intentId, notional, marginRequired, leverage: lev, coinQuantity: coinQty },
      });

      return newIntent;
    },
    [safetyState, positions.length, marketSnapshots, selectedSymbol, selectedLeverage, binanceAccount, userAccountEquity, environment, hypotheses, councilConsensus, addAuditLog]
  );

  // Approval: demo/paper goes to the backend paper account; mainnet is refused.
  const approveIntent = useCallback(async (intentId: string): Promise<{ success: boolean; error?: string; orderId?: string }> => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) {
      return { success: false, error: 'No active intent matching ticket ID' };
    }

    if (pendingIntent.environment !== environment) {
      return { success: false, error: '环境已切换，请重新起草 TradeIntent' };
    }

    // Mainnet orders are never dispatched from the browser: only the backend
    // POST /trade path (API key + production execution authorization + HITL) may place them.
    if (pendingIntent.environment === 'mainnet') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: MAINNET_EXTERNAL_ONLY,
      });
      return { success: false, error: MAINNET_EXTERNAL_ONLY };
    }

    if (opensBlocked(safetyState)) {
      const err = 'Approval execution blocked: System Kill Switch is currently ACTIVE.';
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
    if (!isNum(qty) || qty <= 0) return fail(`模拟下单被拒：无效数量 ${qty}`);
    const submitted = await submitPaperOrder(intent.symbol, intent.direction === 'BUY' ? 'buy' : 'sell', qty, intent.intentId);
    if (!submitted.ok) return fail(`模拟下单被拒：${submitted.error}`);

    const state = await settleUntilDone(refreshPaper, submitted.orderId);
    const order = state?.orders.find(o => o.order_id === submitted.orderId);
    if (!order || order.status === 'OPEN') return fail(`模拟单 ${submitted.orderId} 尚未成交（等待盘口数据超时），稍后在成交记录中查看。`);
    if (order.status !== 'FILLED' && order.status !== 'PARTIALLY_FILLED') {
      return fail(`模拟单未成交：${order.status}${order.reason ? ` (${order.reason})` : ''}`);
    }

    setExecutionHistory(prev => [{ ...intent, status: 'FILLED' }, ...prev]);
    setPendingIntent(null);
    const fill = state?.fills.find(f => f.order_id === order.order_id);
    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `模拟账户（非 OMS truth）${order.status === 'PARTIALLY_FILLED' ? '部分' : ''}成交：${intent.direction} ${intent.symbol}，按记录的盘口吃单价成交${fill ? ` @ $${fill.price.toLocaleString()}` : ''}${fill && isNum(fill.slippage_bps) ? `，相对决策时中间价滑点 ${fill.slippage_bps.toFixed(2)} bps` : ''}。`,
      metadata: { orderId: order.order_id, reason: order.reason },
    });
    return { success: true, orderId: order.order_id };
  }, [pendingIntent, environment, safetyState, addAuditLog, refreshPaper]);

  // Reject Intent
  const rejectIntent = useCallback((intentId: string, reason: string = 'Operator rejected intent') => {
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
      message: `TradeIntent [${intentId}] rejected: ${reason}.`,
    });
  }, [pendingIntent, addAuditLog]);

  // Close Position
  const closePosition = useCallback(async (positionId: string) => {
    const target = positions.find(p => p.id === positionId);
    if (!target) return;

    // Mainnet: the browser never sends orders (close included).
    if (environment === 'mainnet') {
      addAuditLog({
        level: 'ERROR',
        plane: 'Execution',
        message: MAINNET_EXTERNAL_ONLY,
      });
      return;
    }

    const raw = paperState?.positions.find(p => paperPositionId(p.symbol) === positionId);
    if (!raw || raw.qty === 0) return;
    const res = await submitPaperOrder(raw.symbol, raw.qty > 0 ? 'sell' : 'buy', Math.abs(raw.qty));
    if (!res.ok) {
      addAuditLog({ level: 'ERROR', plane: 'Execution', message: `模拟平仓被拒 ${target.symbol}：${res.error}` });
      return;
    }
    const state = await settleUntilDone(refreshPaper, res.orderId);
    const order = state?.orders.find(o => o.order_id === res.orderId);
    addAuditLog({
      level: order?.status === 'FILLED' ? 'EXECUTION' : 'WARN',
      plane: 'Execution',
      message: `模拟平仓（非 OMS truth）${target.side} ${target.symbol}：${order?.status ?? 'UNKNOWN'}${order?.reason ? ` (${order.reason})` : ''}。`,
    });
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
          ? `Kill switch engaged via backend SafetyStateMachine. Reason: ${reason}`
          : `Kill switch engage FAILED: ${result.error}`,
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
          ? `Resume trading accepted by backend. Reason: ${reason}`
          : `Resume trading REJECTED: ${result.error}`,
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
        message: MAINNET_EXTERNAL_ONLY,
      });
      return;
    }

    setPendingIntent(null);
    const count = await flattenPaper();
    addAuditLog({
      level: 'WARN',
      plane: 'Execution',
      message: `紧急平仓：已提交 ${count} 笔模拟平仓（非 OMS truth）。`,
    });
  }, [environment, addAuditLog, flattenPaper]);

  // Promotion is never executed in the browser: it requires the
  // sf alpha-lifecycle gates plus human approval. This only records the refusal.
  const promoteHypothesis = useCallback((hypoId: string) => {
    addAuditLog({
      level: 'WARN',
      plane: 'Evolution',
      message: PROMOTION_EXTERNAL_ONLY,
      metadata: { hypothesisId: hypoId },
    });
  }, [addAuditLog]);

  return {
    positions,
    recentFills,
    pendingIntent,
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
