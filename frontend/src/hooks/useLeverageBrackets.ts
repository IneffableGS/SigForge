import { useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';
import { parseLeverageBrackets, type LeverageBrackets } from '../utils/leverageTiers';

export interface LeverageBracketsState {
  /** null while loading or without a symbol. */
  brackets: LeverageBrackets | null;
  loading: boolean;
  /** Transport failure (the route itself reports sync problems inside `brackets.syncError`). */
  error: string | null;
}

/**
 * The symbol's Binance leverage tiers from GET /api/binance/leverage-brackets (the backend reads them
 * with the signed read-only key and caches them for an hour). Read once per symbol; null symbol = idle.
 */
export function useLeverageBrackets(symbol: string | null): LeverageBracketsState {
  const [state, setState] = useState<LeverageBracketsState>({ brackets: null, loading: false, error: null });

  useEffect(() => {
    if (!symbol) {
      setState({ brackets: null, loading: false, error: null });
      return;
    }
    const clean = symbol.replace('/', '').toUpperCase();
    let cancelled = false;
    setState({ brackets: null, loading: true, error: null });
    (async () => {
      try {
        const res = await apiFetch(`/api/binance/leverage-brackets?symbol=${encodeURIComponent(clean)}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const body = await res.json();
        if (!cancelled) setState({ brackets: parseLeverageBrackets(body, clean), loading: false, error: null });
      } catch (e) {
        if (!cancelled) setState({ brackets: null, loading: false, error: e instanceof Error ? e.message : String(e) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [symbol]);

  return state;
}
