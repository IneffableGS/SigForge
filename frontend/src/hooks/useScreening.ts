import { useCallback, useEffect, useState } from 'react';

import { apiFetch } from '../utils/api';
import type { Screening } from '../utils/screening';

/**
 * The screening read (GET /api/research/screening): the index and research universe members, the discovery batches
 * and the candidates. Read when the screen opens and again on `refresh`; a failed read keeps no stale data.
 */
export function useScreening() {
  const [state, setState] = useState<{ data: Screening | null; error: string | null; loading: boolean }>({
    data: null,
    error: null,
    loading: true,
  });

  const refresh = useCallback(async () => {
    setState(prev => ({ ...prev, loading: true }));
    try {
      const res = await apiFetch('/api/research/screening');
      if (!res.ok) {
        setState({ data: null, error: `HTTP ${res.status}`, loading: false });
        return;
      }
      setState({ data: (await res.json()) as Screening, error: null, loading: false });
    } catch (e) {
      setState({ data: null, error: e instanceof Error ? e.message : String(e), loading: false });
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { ...state, refresh };
}
