import { useCallback, useEffect, useState } from 'react';

import { apiFetch } from '../utils/api';
import type { StrategiesView } from '../utils/experimental';
import type { DeskAccount, ScopeView } from '../utils/strategyDesk';

export interface StrategyDeskState {
  loading: boolean;
  error: string | null;
  scope: ScopeView | null;
  accounts: DeskAccount[];
  view: StrategiesView | null;
  loadedAt: number;
}

/**
 * The experimental trader as the strategy desk reads it: GET /api/experimental/overview (scope, accounts, stop
 * markers) and GET /api/experimental/{env}/strategies (strategies, exits, S4, routes). Both need the API key.
 * Re-read every minute like the experimental trading page; a failed read keeps the last data and says so.
 */
export function useStrategyDesk(env: 'demo' | 'mainnet'): StrategyDeskState & { refresh: () => void } {
  const [state, setState] = useState<StrategyDeskState>({
    loading: true,
    error: null,
    scope: null,
    accounts: [],
    view: null,
    loadedAt: Date.now(),
  });

  const refresh = useCallback(() => {
    setState(prev => ({ ...prev, loading: true }));
    const json = (res: Response) => {
      if (!res.ok) throw new Error(`${res.url}: HTTP ${res.status}`);
      return res.json();
    };
    Promise.all([
      apiFetch('/api/experimental/overview').then(json),
      apiFetch(`/api/experimental/${env}/strategies`).then(json),
    ])
      .then(([overview, strategies]) => {
        const allAccounts = Array.isArray(overview?.accounts) ? (overview.accounts as DeskAccount[]) : [];
        setState({
          loading: false,
          error: null,
          scope: overview?.scope ?? null,
          accounts: allAccounts.filter(a => a.env === env),
          view: strategies ?? null,
          loadedAt: Date.now(),
        });
      })
      .catch(exc => setState(prev => ({ ...prev, loading: false, error: String(exc) })));
  }, [env]);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 60_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return { ...state, refresh };
}
