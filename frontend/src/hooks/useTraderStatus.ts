import { useCallback, useEffect, useState } from 'react';

import { apiFetch } from '../utils/api';
import type { ExperimentalPosition } from '../utils/experimental';
import { usePolling } from './usePolling';

export interface TraderStatusState {
  loaded: boolean;
  /** The trader's own positions on the account (status.json, written by the monitor and after an owner close). */
  positions: ExperimentalPosition[];
  /** When status.json was written (ISO); null when there is none. */
  at: string | null;
  error: string | null;
}

const EMPTY: TraderStatusState = { loaded: false, positions: [], at: null, error: null };
const REFRESH_MS = 30_000;

/**
 * The experimental trader's status of one account (GET /api/experimental/overview, `accounts[env].status`); `env`
 * null = idle. Read-only; a failed read keeps the last data and says why.
 */
export function useTraderStatus(env: 'demo' | 'mainnet' | null): TraderStatusState & { refresh: () => Promise<void> } {
  const [state, setState] = useState<TraderStatusState>(EMPTY);

  useEffect(() => {
    setState(EMPTY);
  }, [env]);

  const refresh = useCallback(async () => {
    if (!env) return;
    try {
      const res = await apiFetch('/api/experimental/overview');
      if (!res.ok) {
        setState(prev => ({ ...prev, loaded: true, error: `HTTP ${res.status}` }));
        return;
      }
      const body = await res.json();
      const account = Array.isArray(body?.accounts) ? body.accounts.find((a: any) => a?.env === env) : null;
      const status = account?.status ?? null;
      setState({
        loaded: true,
        positions: Array.isArray(status?.positions)
          ? status.positions.filter((p: any) => typeof p?.symbol === 'string' && typeof p?.amount === 'number' && p.amount !== 0)
          : [],
        at: typeof status?.at === 'string' ? status.at : null,
        error: status ? null : 'NO_STATUS',
      });
    } catch (e) {
      setState(prev => ({ ...prev, loaded: true, error: e instanceof Error ? e.message : String(e) }));
    }
  }, [env]);

  usePolling(refresh, REFRESH_MS);
  return { ...state, refresh };
}
