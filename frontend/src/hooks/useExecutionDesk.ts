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
 * Trade intents, the local demo/paper ledger and kill-switch commands.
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

  const [recentFills, setRecentFills] = useState<OrderFill[]>([]);
  const [pendingIntent, setPendingIntent] = useState<TradeIntent | null>(null);
  const [executionHistory, setExecutionHistory] = useState<TradeIntent[]>([]);
  const [simulatedPositions, setSimulatedPositions] = useState<Position[]>([]);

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
          stopLoss: p.positionAmt > 0 ? p.entryPrice * 0.975 : p.entryPrice * 1.025,
          takeProfit: p.positionAmt > 0 ? p.entryPrice * 1.055 : p.entryPrice * 0.945,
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

  const clearSimulatedPositions = useCallback(() => {
    setSimulatedPositions([]);
    addAuditLog({
      level: 'INFO',
      plane: 'Execution',
      message: '已清空全部本地模拟仓位（非 OMS truth）。',
    });
  }, [addAuditLog]);

  // Demo-position unrealized PnL follows the real mark price (no simulated ticks).
  useEffect(() => {
    setSimulatedPositions(prev => {
      if (prev.length === 0) return prev;
      return prev.map(pos => {
        const snap = marketSnapshots[pos.symbol];
        if (!snap || !isNum(snap.markPrice) || !(pos.entryPrice > 0)) return pos;
        const price = snap.markPrice;
        const priceDiff = pos.side === 'LONG' ? price - pos.entryPrice : pos.entryPrice - price;
        const returnPct = priceDiff / pos.entryPrice;
        // sizeUsdt is the notional, so PnL = notional x return; ROE on margin = return x leverage.
        const unrealizedPnlUsdt = Number((pos.sizeUsdt * returnPct).toFixed(2));
        const unrealizedPnlPct = Number((returnPct * pos.leverage).toFixed(4));
        return {
          ...pos,
          currentPrice: price,
          unrealizedPnlUsdt,
          unrealizedPnlPct,
        };
      });
    });
  }, [marketSnapshots]);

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
        message: `TradeIntent generated: [${intentId}] ${direction} ${selectedSymbol} 保证金: $${marginRequired.toFixed(2)} USDT (${(validPct * 100).toFixed(1)}%), 名义头寸: $${notional.toFixed(2)} USDT (${lev}x, 约 ${coinQty} ${snap.symbol.split('/')[0]}). 待人工确认（${environment === 'mainnet' ? '主网：仅后端 /trade' : '本地模拟账本（非 OMS truth）'}）`,
        metadata: { intentId, notional, marginRequired, leverage: lev, coinQuantity: coinQty },
      });

      return newIntent;
    },
    [safetyState, positions.length, marketSnapshots, selectedSymbol, selectedLeverage, binanceAccount, userAccountEquity, environment, hypotheses, councilConsensus, addAuditLog]
  );

  // Local approval: demo/paper fill into the simulated ledger; mainnet is refused.
  const approveIntent = useCallback(async (intentId: string): Promise<{ success: boolean; error?: string; orderId?: string }> => {
    if (!pendingIntent || pendingIntent.intentId !== intentId) {
      return { success: false, error: 'No active intent matching ticket ID' };
    }

    if (pendingIntent.environment !== environment) {
      return { success: false, error: '环境已切换，请重新起草 TradeIntent' };
    }

    // Mainnet orders are never dispatched from the browser: only the backend
    // POST /trade path (API key + D7 authorization + HITL) may place them.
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

    // Demo / Paper: local simulated ledger only (no order leaves the browser)
    await new Promise(r => setTimeout(r, 600));

    const snap = marketSnapshots[pendingIntent.symbol];
    if (!snap || !isNum(snap.markPrice) || snap.markPrice <= 0) {
      const err = `Demo fill aborted: no live mark price for ${pendingIntent.symbol}.`;
      addAuditLog({ level: 'ERROR', plane: 'Execution', message: err });
      setPendingIntent(prev => (prev ? { ...prev, status: 'REJECTED', executionError: err } : null));
      return { success: false, error: err };
    }
    // Demo ledger fills at the live mark price; slippage is not modelled here.
    const fillPrice = snap.markPrice;

    const fill: OrderFill = {
      fillId: `fill-${Date.now()}-${Math.random().toString(36).substring(2, 5)}`,
      intentId: pendingIntent.intentId,
      symbol: pendingIntent.symbol,
      side: pendingIntent.direction,
      fillPrice,
      quantity: Number((pendingIntent.positionSizeUsdt / fillPrice).toFixed(4)),
      filledNotional: pendingIntent.positionSizeUsdt,
      feeUsdt: Number((pendingIntent.positionSizeUsdt * 0.0004).toFixed(3)),
      environment: pendingIntent.environment,
      timestamp: Date.now(),
    };

    const newPosition: Position = {
      id: `demo-pos-${Date.now().toString(36)}`,
      symbol: pendingIntent.symbol,
      side: pendingIntent.direction === 'BUY' ? 'LONG' : 'SHORT',
      entryPrice: fillPrice,
      currentPrice: fillPrice,
      sizeUsdt: pendingIntent.positionSizeUsdt,
      leverage: pendingIntent.leverage,
      unrealizedPnlUsdt: 0,
      unrealizedPnlPct: 0,
      stopLoss: pendingIntent.stopLossPrice,
      takeProfit: pendingIntent.takeProfitPrice,
      liquidationPrice:
        pendingIntent.direction === 'BUY'
          ? Number((fillPrice * (1 - (1 / pendingIntent.leverage) * 0.85)).toFixed(2))
          : Number((fillPrice * (1 + (1 / pendingIntent.leverage) * 0.85)).toFixed(2)),
      environment: pendingIntent.environment,
      openTime: Date.now(),
      strategySource: pendingIntent.strategySource,
    };

    const completedIntent: TradeIntent = {
      ...pendingIntent,
      status: 'FILLED',
    };

    setRecentFills(prev => [fill, ...prev]);
    setSimulatedPositions(prev => [newPosition, ...prev]);
    setExecutionHistory(prev => [completedIntent, ...prev]);
    setPendingIntent(null);

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `本地模拟账本（非 OMS truth）成交：${pendingIntent.direction} ${pendingIntent.symbol} @ $${fillPrice.toLocaleString()} (live mark price; slippage not modelled).`,
    });

    return { success: true, orderId: fill.fillId };
  }, [pendingIntent, environment, safetyState, marketSnapshots, addAuditLog]);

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

    setSimulatedPositions(prev => prev.filter(p => p.id !== positionId));

    addAuditLog({
      level: 'EXECUTION',
      plane: 'Execution',
      message: `已清空本地模拟仓位 1 笔（非 OMS truth）：${target.side} ${target.symbol} ($${target.sizeUsdt}) @ $${target.currentPrice}，模拟盈亏 $${target.unrealizedPnlUsdt} (${(target.unrealizedPnlPct * 100).toFixed(2)}%)。`,
    });
  }, [positions, environment, addAuditLog]);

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

    const clearedCount = positions.length;
    setSimulatedPositions([]);
    setPendingIntent(null);

    addAuditLog({
      level: 'WARN',
      plane: 'Execution',
      message: `已清空本地模拟仓位 ${clearedCount} 笔（非 OMS truth）。`,
    });
  }, [positions, environment, addAuditLog]);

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
