import { useCallback, useEffect, useState } from 'react';

import { apiFetch } from '../utils/api';
import type { Body, FlowInputs } from '../utils/researchFlow';

const EMPTY: FlowInputs = {
  screening: null,
  preRegistered: null,
  tests: null,
  certification: null,
  drafts: null,
  knowledge: null,
  literature: null,
  decay: null,
  drift: null,
  models: null,
  evaluations: null,
  governance: null,
  strategies: [],
};

export interface ResearchFlowState {
  loading: boolean;
  inputs: FlowInputs;
  /** Reads that failed, as "path: reason" (each one leaves its stage "--"). */
  failures: string[];
}

/**
 * Every read the research pipeline needs, once per refresh. Each read stands alone: a failed one is listed and its
 * figures stay missing, the others still render. Each call keeps its literal path (the frontend route contract test
 * reads apiFetch call sites).
 */
export function useResearchFlow(): ResearchFlowState & { refresh: () => Promise<void> } {
  const [state, setState] = useState<ResearchFlowState>({ loading: true, inputs: EMPTY, failures: [] });

  const refresh = useCallback(async () => {
    setState(prev => ({ ...prev, loading: true }));
    const failures: string[] = [];
    const read = async (path: string, request: Promise<Response>): Promise<Body> => {
      try {
        const res = await request;
        if (!res.ok) {
          failures.push(`${path}: HTTP ${res.status}`);
          return null;
        }
        return await res.json();
      } catch (e) {
        failures.push(`${path}: ${e instanceof Error ? e.message : String(e)}`);
        return null;
      }
    };
    const strategiesOf = (env: 'demo' | 'mainnet') => apiFetch(`/api/experimental/${env}/strategies`);
    const [
      screening, preRegistered, tests, certification, drafts, knowledge, literature,
      decay, drift, models, evaluations, governance, mainnet, demo,
    ] = await Promise.all([
      read('/api/research/screening', apiFetch('/api/research/screening')),
      read('/api/research/pre-registered', apiFetch('/api/research/pre-registered')),
      read('/api/research/confirmatory-tests', apiFetch('/api/research/confirmatory-tests')),
      read('/api/research/certification', apiFetch('/api/research/certification')),
      read('/api/lifecycle/recommendations', apiFetch('/api/lifecycle/recommendations')),
      read('/api/lifecycle/knowledge-base', apiFetch('/api/lifecycle/knowledge-base')),
      read('/api/research/literature', apiFetch('/api/research/literature')),
      read('/api/lifecycle/decay', apiFetch('/api/lifecycle/decay')),
      read('/api/lifecycle/drift', apiFetch('/api/lifecycle/drift')),
      read('/api/models', apiFetch('/api/models')),
      read('/api/models/evaluations', apiFetch('/api/models/evaluations')),
      read('/api/governance/status', apiFetch('/api/governance/status')),
      read('/api/experimental/mainnet/strategies', strategiesOf('mainnet')),
      read('/api/experimental/demo/strategies', strategiesOf('demo')),
    ]);
    setState({
      loading: false,
      failures,
      inputs: {
        screening, preRegistered, tests, certification, drafts, knowledge, literature,
        decay, drift, models, evaluations, governance,
        strategies: [
          { env: 'mainnet', body: mainnet },
          { env: 'demo', body: demo },
        ],
      },
    });
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { ...state, refresh };
}
