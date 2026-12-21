import { useCallback, useEffect, useRef, useState } from 'react';

import { apiFetch } from '../utils/api';
import type { FactorProposals } from '../utils/factorProposals';
import type { HypothesisView } from '../utils/hypothesisRecords';
import type { IndicatorCatalogResponse } from '../utils/indicators';
import type { HoldoutTestView } from '../utils/holdoutTests';
import type { IntradaySpecView } from '../utils/intradaySpecs';
import type { DeepSequenceView } from '../utils/deepSequenceModels';
import type { MiningRunView } from '../utils/miningRuns';
import type { ModelExperimentView } from '../utils/modelExperimentRuns';
import type { StrategySpecView } from '../utils/strategySpecs';
import type {
  ExplorationLedger,
  FactorCatalog,
  FactorDetail,
  ModelExperiments,
  ResearchWorkflow,
  StrategyDetail,
  StrategyTable,
} from '../utils/researchObjects';

export interface ReadState<T> {
  data: T | null;
  /** Why the read failed ("HTTP 404", a network message); null while loading and after a success. */
  error: string | null;
  loading: boolean;
  refresh: () => Promise<void>;
}

/**
 * One read-only GET, read when the page opens and again on `refresh` (no polling: these are files the research
 * jobs write a few times a day). `key` null skips the read (a detail without a selection). A failed read keeps
 * no stale data: the page shows the reason and "--".
 */
function useRead<T>(request: () => Promise<Response>, key: string | null): ReadState<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({
    data: null,
    error: null,
    loading: key !== null,
  });
  const requestRef = useRef(request);
  requestRef.current = request;
  const turn = useRef(0);
  const shown = useRef<string | null>(key);

  const refresh = useCallback(async () => {
    const mine = ++turn.current;
    if (key === null) {
      shown.current = null;
      setState({ data: null, error: null, loading: false });
      return;
    }
    // Another object was selected: drop what is on screen, so one object's figures never sit under another's name.
    const sameObject = shown.current === key;
    shown.current = key;
    setState(prev => ({ data: sameObject ? prev.data : null, error: null, loading: true }));
    try {
      const res = await requestRef.current();
      if (mine !== turn.current) return; // a newer read replaced this one
      if (!res.ok) {
        setState({ data: null, error: `HTTP ${res.status}`, loading: false });
        return;
      }
      const data = (await res.json()) as T;
      if (mine === turn.current) setState({ data, error: null, loading: false });
    } catch (e) {
      if (mine === turn.current) setState({ data: null, error: e instanceof Error ? e.message : String(e), loading: false });
    }
  }, [key]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { ...state, refresh };
}

// Each hook keeps its literal path: the frontend route contract test reads apiFetch call sites.

export const useResearchWorkflow = () => useRead<ResearchWorkflow>(() => apiFetch('/api/research/workflow'), 'workflow');

export function useFactorCatalog(interval: '1d' | '4h' | '1w' = '1w') {
  return useRead<FactorCatalog>(
    () => (interval === '1w' ? apiFetch('/api/research/factors') : apiFetch('/api/research/node/factors?interval=' + interval)),
    `factors:${interval}`,
  );
}

export function useFactorDetail(entryId: string | null, interval: '1d' | '4h' | '1w' = '1w') {
  const id = encodeURIComponent(entryId ?? '');
  return useRead<FactorDetail>(
    () => (interval !== '1w' ? apiFetch(`/api/research/node/factors/${id}?interval=${interval}`) : apiFetch(`/api/research/factors/${id}`)),
    entryId ? `${entryId}:${interval}` : null,
  );
}

export const useExplorationLedger = () =>
  useRead<ExplorationLedger>(() => apiFetch('/api/research/exploration-ledger'), 'ledger');

export const useStrategyTable = () => useRead<StrategyTable>(() => apiFetch('/api/research/strategies'), 'strategies');

export function useStrategyDetail(strategyId: string | null) {
  const id = encodeURIComponent(strategyId ?? '');
  return useRead<StrategyDetail>(() => apiFetch(`/api/research/strategies/${id}`), strategyId);
}

export const useModelExperiments = () => useRead<ModelExperiments>(() => apiFetch('/api/models/experiments'), 'experiments');
export const useExploratoryModelExperiments = () =>
  useRead<ModelExperiments>(() => apiFetch('/api/research/node/models/experiments'), 'node-experiments');

export const useFactorProposals = () =>
  useRead<FactorProposals>(() => apiFetch('/api/research/factor-proposals'), 'factor-proposals');

export const useHypothesisRecords = () => useRead<HypothesisView>(() => apiFetch('/api/research/hypotheses'), 'hypotheses');

export const useStrategySpecs = () => useRead<StrategySpecView>(() => apiFetch('/api/research/strategy-specs'), 'strategy-specs');

export const useMiningRuns = () => useRead<MiningRunView>(() => apiFetch('/api/research/mining-runs'), 'mining-runs');

export const useModelExperimentRuns = () =>
  useRead<ModelExperimentView>(() => apiFetch('/api/research/model-experiments'), 'model-experiment-runs');

export const useIndicatorCatalog = () =>
  useRead<IndicatorCatalogResponse>(() => apiFetch('/api/indicators'), 'indicators');

export const useIntradaySpecs = () =>
  useRead<IntradaySpecView>(() => apiFetch('/api/research/intraday-specs'), 'intraday-specs');

export const useHoldoutTests = () =>
  useRead<HoldoutTestView>(() => apiFetch('/api/research/holdout-tests'), 'holdout-tests');

export const useDeepSequenceRuns = () =>
  useRead<DeepSequenceView>(() => apiFetch('/api/research/deep-sequences'), 'deep-sequences');
