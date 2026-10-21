import { useCallback, useRef, useState } from 'react';
import type {
  AttemptLedgerEntry,
  CertificationRecord,
  DatasetManifest,
  EconomicSample,
  ExecutionTruth,
  ExperimentRun,
  ObservabilityMetrics,
  PredictiveModel,
  ProductionExecutionAuthorization,
  ResearchIntent,
  ResearchRun,
  SafetyState,
  ValidationEvidence,
} from '../types';
import { apiFetch } from '../utils/api';
import { mapSafetyStatus, readKillSwitchStatus, type KillSwitchStatus } from '../utils/safety';
import { usePolling } from './usePolling';

/** Upper bound for every polled GET; a request still pending after this is aborted. */
export const SNAPSHOT_TIMEOUT_MS = 8000;

/**
 * Backend snapshot polled every 5 s while the tab is visible: health, research,
 * governance, simulation, model registry, observability and symbol pool.
 *
 * The kill-switch status (the only source of the UI safety state) is polled by its
 * own 5 s task so that a slow snapshot endpoint can never delay or freeze it; an
 * unconfirmed status (error, non-OK, timeout) maps to null => UNKNOWN.
 */
export function useBackendSnapshot() {
  const [backendConnected, setBackendConnected] = useState<boolean>(false);
  const [certificationRecord, setCertificationRecord] = useState<CertificationRecord | null>(null);
  const [authorizations, setAuthorizations] = useState<ProductionExecutionAuthorization[]>([]);
  const [attemptLedger, setAttemptLedger] = useState<AttemptLedgerEntry[]>([]);
  const [datasets, setDatasets] = useState<DatasetManifest[]>([]);
  const [researchRuns, setResearchRuns] = useState<ResearchRun[]>([]);
  const [validationEvidence, setValidationEvidence] = useState<ValidationEvidence[]>([]);
  const [executionTruths, setExecutionTruths] = useState<ExecutionTruth[]>([]);
  const [economicSamples, setEconomicSamples] = useState<EconomicSample[]>([]);
  const [researchIntents, setResearchIntents] = useState<ResearchIntent[]>([]);
  const [models, setModels] = useState<PredictiveModel[]>([]);
  const [experiments, setExperiments] = useState<ExperimentRun[]>([]);
  const [observabilityMetrics, setObservabilityMetrics] = useState<ObservabilityMetrics | null>(null);
  const [availableSymbols, setAvailableSymbols] = useState<any[]>([]);
  const [poolStats, setPoolStats] = useState<any>(null);
  const [killSwitchStatus, setKillSwitchStatus] = useState<KillSwitchStatus | null>(null);
  const safetyState: SafetyState = mapSafetyStatus(killSwitchStatus);
  const safetyReadSeq = useRef(0);

  // Safety state is owned by the backend; unreachable/non-OK/timed out => UNKNOWN.
  // Only the most recently started read may set the status, so a slow older read
  // (e.g. a poll overlapping a post-command refresh) cannot overwrite a newer one.
  const refreshSafetyStatus = useCallback(async (): Promise<void> => {
    const seq = ++safetyReadSeq.current;
    const status = await readKillSwitchStatus(
      signal => apiFetch('/api/governance/kill-switch/status', { signal }),
      SNAPSHOT_TIMEOUT_MS,
    );
    if (seq === safetyReadSeq.current) setKillSwitchStatus(status);
  }, []);

  usePolling(refreshSafetyStatus, 5000);

  const refreshBackendData = useCallback(async () => {
    try {
      const [hRes, certRes, govRes, dsRes, runsRes, evidRes, exRes, econRes, resIntRes, modelsRes, metricsRes, symRes, statsRes] = await Promise.all([
        apiFetch('/api/health', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/research/certification', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/governance/status', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/research/datasets', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/research/runs', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/research/evidence', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/simulation/execution-truths', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/simulation/economic-samples', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/simulation/research-intents', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/models', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/observability/metrics', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/binance/symbols?limit=100', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
        apiFetch('/api/binance/symbols/stats', { signal: AbortSignal.timeout(SNAPSHOT_TIMEOUT_MS) }).catch(() => null),
      ]);

      if (symRes && symRes.ok) {
        const data = await symRes.json();
        if (Array.isArray(data.symbols)) {
          setAvailableSymbols(data.symbols);
        }
      }
      if (statsRes && statsRes.ok) {
        const data = await statsRes.json();
        if (data.stats) {
          setPoolStats(data.stats);
        }
      }

      if (hRes && hRes.ok) {
        setBackendConnected(true);
      }
      if (certRes && certRes.ok) {
        const data = await certRes.json();
        // No certification record yet means "none", never `undefined`.
        setCertificationRecord(data.certification ?? null);
      }
      if (govRes && govRes.ok) {
        const data = await govRes.json();
        setAuthorizations(data.authorizations || []);
        setAttemptLedger(data.attempt_ledger || []);
      }
      if (dsRes && dsRes.ok) {
        const data = await dsRes.json();
        setDatasets(data.datasets || []);
      }
      if (runsRes && runsRes.ok) {
        const data = await runsRes.json();
        setResearchRuns(data.runs || []);
      }
      if (evidRes && evidRes.ok) {
        const data = await evidRes.json();
        setValidationEvidence(data.evidence || []);
      }
      if (exRes && exRes.ok) {
        const data = await exRes.json();
        setExecutionTruths(data.execution_truths || []);
      }
      if (econRes && econRes.ok) {
        const data = await econRes.json();
        setEconomicSamples(data.economic_samples || []);
      }
      if (resIntRes && resIntRes.ok) {
        const data = await resIntRes.json();
        setResearchIntents(data.research_intents || []);
      }
      if (modelsRes && modelsRes.ok) {
        const data = await modelsRes.json();
        setModels(data.models || []);
        // The bridge serves the experiment list on GET /api/models
        // (/api/models/experiments is POST-only there), so do not poll it.
        setExperiments(data.experiments || []);
      }
      if (metricsRes && metricsRes.ok) {
        const data = await metricsRes.json();
        setObservabilityMetrics(data.metrics || null);
      }
    } catch {
      setBackendConnected(false);
    }
  }, []);

  usePolling(refreshBackendData, 5000);

  return {
    backendConnected,
    certificationRecord,
    authorizations,
    attemptLedger,
    datasets,
    researchRuns,
    validationEvidence,
    executionTruths,
    economicSamples,
    researchIntents,
    models,
    experiments,
    observabilityMetrics,
    availableSymbols,
    poolStats,
    killSwitchStatus,
    safetyState,
    refreshSafetyStatus,
    refreshBackendData,
  };
}
