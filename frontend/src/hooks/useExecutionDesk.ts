import { useCallback, useMemo } from 'react';
import type {
  AuditLogEntry,
  BinanceAccountInfo,
  ExecutionEnvironment,
  MarketSymbol,
  Position,
  SafetyState,
} from '../types';
import { apiFetch } from '../utils/api';
import type { KillSwitchBody } from '../generated/bodies';
import { interpretKillSwitchResponse } from '../utils/safety';
import { isNum } from '../utils/math';
import { translate } from '../i18n';
import { useTraderStatus } from './useTraderStatus';

export interface ExecutionDeskDeps {
  environment: ExecutionEnvironment;
  /** Derived from the backend kill-switch status; never set locally. */
  safetyState: SafetyState;
  binanceAccount: BinanceAccountInfo | null;
  addAuditLog: (entry: Omit<AuditLogEntry, 'id' | 'timestamp'>) => void;
  /** Re-reads only the kill-switch status (bounded by a timeout), not the whole snapshot. */
  refreshSafetyStatus: () => Promise<void>;
}

/**
 * The account's open positions and kill-switch commands.
 * Orders are never dispatched from the browser: opening is the experimental trader's job, closing goes
 * through the trader endpoints (PositionsSection), and mainnet orders only through the backend POST /trade.
 */
export function useExecutionDesk(deps: ExecutionDeskDeps) {
  const { environment, binanceAccount, addAuditLog, refreshSafetyStatus } = deps;

  // Demo positions are the experimental trader's own (its status file on the Binance Demo account).
  const demoStatus = useTraderStatus(environment === 'demo' ? 'demo' : null);

  // Positions Truth: mainnet = the authenticated Binance Futures account (read-only); demo = the trader's status.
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
    return demoStatus.positions.map((p): Position => ({
      id: `demo-${p.symbol}-${p.position_side ?? ''}`,
      symbol: (p.symbol.endsWith('USDT') ? `${p.symbol.slice(0, -4)}/USDT` : p.symbol) as MarketSymbol,
      side: p.amount > 0 ? 'LONG' : 'SHORT',
      // The status file carries only symbol, amount and unrealized PnL: the rest reads "--", never a guess.
      entryPrice: NaN,
      currentPrice: NaN,
      sizeUsdt: NaN,
      leverage: NaN,
      unrealizedPnlUsdt: isNum(p.unrealized_usdt) ? p.unrealized_usdt : NaN,
      unrealizedPnlPct: NaN,
      stopLoss: null,
      takeProfit: null,
      liquidationPrice: null,
      environment,
      openTime: NaN,
      strategySource: 'experimental trader (Binance Demo)',
      quantity: Math.abs(p.amount),
      marginType: null,
    }));
  }, [environment, binanceAccount, demoStatus.positions]);

  // False while the source has not been read (unauthenticated mainnet, demo status missing): views show "--", not "flat".
  const positionsReadable = environment === 'mainnet' ? !!binanceAccount?.authenticated : demoStatus.loaded && !demoStatus.error;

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

  return {
    positions,
    positionsReadable,
    engageKillSwitch,
    resumeTrading,
  };
}
