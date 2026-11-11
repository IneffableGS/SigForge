import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';
import { usePolling } from './usePolling';
import { accountFillsToStream, accountOrdersToStream, type StreamFill, type StreamOrder } from '../utils/executionStream';

export interface AccountStreamState {
  loaded: boolean;
  fills: StreamFill[];
  orders: StreamOrder[];
  /** Total rows in the order ledger (the list is capped). */
  ordersTotal: number | null;
  error: string | null;
}

const EMPTY: AccountStreamState = { loaded: false, fills: [], orders: [], ordersTotal: null, error: null };
const REFRESH_MS = 15000;

/**
 * A Binance account's own records (GET /api/experimental/{env}/fills and /orders): the fills Binance
 * reported on the account event stream and the experimental trader's order outcomes. Read-only;
 * `env` null = idle. Missing data stays empty with the backend's error, never filled in.
 */
export function useAccountStream(env: 'demo' | 'mainnet' | null): AccountStreamState {
  const [state, setState] = useState<AccountStreamState>(EMPTY);

  useEffect(() => {
    setState(EMPTY);
  }, [env]);

  const refresh = useCallback(async () => {
    if (!env) return;
    try {
      const [fillsRes, ordersRes] = await Promise.all([
        apiFetch(`/api/experimental/${env}/fills?limit=200`),
        apiFetch(`/api/experimental/${env}/orders?limit=100`),
      ]);
      const problems: string[] = [];
      const fills = fillsRes.ok ? await fillsRes.json() : (problems.push(`fills HTTP ${fillsRes.status}`), null);
      const orders = ordersRes.ok ? await ordersRes.json() : (problems.push(`orders HTTP ${ordersRes.status}`), null);
      setState({
        loaded: true,
        fills: accountFillsToStream(fills?.fills),
        orders: accountOrdersToStream(orders?.orders),
        ordersTotal: typeof orders?.total === 'number' ? orders.total : null,
        error: problems.length > 0 ? problems.join('; ') : null,
      });
    } catch (e) {
      setState(prev => ({ ...prev, loaded: true, error: e instanceof Error ? e.message : String(e) }));
    }
  }, [env]);

  // With env null the task returns at once: nothing is requested.
  usePolling(refresh, REFRESH_MS);
  return state;
}
