import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';
import { parseDirectionReports, parseLatency, parseRegistry, type DirectionReport, type LatencyRun, type ModelRegistry } from '../utils/modelEvidence';

export interface ModelEvidenceState {
  loading: boolean;
  registry: ModelRegistry | null;
  registryError: string | null;
  direction: DirectionReport[];
  /** Raw blocks of GET /api/models/evaluations (copied from the workspace files). */
  volatility: any | null;
  ranker: any | null;
  skill: any | null;
  latency: LatencyRun[];
  evaluationsError: string | null;
  evaluationsSource: string | null;
}

const EMPTY: ModelEvidenceState = {
  loading: true,
  registry: null,
  registryError: null,
  direction: [],
  volatility: null,
  ranker: null,
  skill: null,
  latency: [],
  evaluationsError: null,
  evaluationsSource: null,
};

/** GET /api/models (the running forecast layer) and GET /api/models/evaluations (the workspace evidence). */
export function useModelEvidence(): ModelEvidenceState & { refresh: () => Promise<void> } {
  const [state, setState] = useState<ModelEvidenceState>(EMPTY);

  const refresh = useCallback(async () => {
    setState(prev => ({ ...prev, loading: true }));
    // Each call keeps its literal path (the route contract test reads apiFetch call sites).
    const read = async (request: Promise<Response>) => {
      try {
        const res = await request;
        return res.ok ? { body: await res.json(), error: null } : { body: null, error: `HTTP ${res.status}` };
      } catch (e) {
        return { body: null, error: e instanceof Error ? e.message : String(e) };
      }
    };
    const [reg, ev] = await Promise.all([read(apiFetch('/api/models')), read(apiFetch('/api/models/evaluations'))]);
    setState({
      loading: false,
      registry: reg.body ? parseRegistry(reg.body) : null,
      registryError: reg.error ?? (typeof reg.body?.detail === 'string' ? reg.body.detail : null),
      direction: parseDirectionReports(ev.body?.direction),
      volatility: ev.body?.volatility ?? null,
      ranker: ev.body?.ranker ?? null,
      skill: ev.body?.skill ?? null,
      latency: parseLatency(ev.body?.latency),
      evaluationsError: ev.error,
      evaluationsSource: typeof ev.body?.source === 'string' ? ev.body.source : null,
    });
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { ...state, refresh };
}
