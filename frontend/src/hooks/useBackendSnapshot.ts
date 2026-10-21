import { useCallback, useState } from 'react';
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
import { mapSafetyStatus, type KillSwitchStatus } from '../utils/safety';
import { usePolling } from './usePolling';

/**
 * Backend snapshot polled every 5 s while the tab is visible: health, research,
 * governance, simulation, model registry, observability, symbol pool and the
 * kill-switch status (the only source of the UI safety state).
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

  const refreshBackendData = useCallback(async () => {
    try {
      const [hRes, certRes, govRes, dsRes, runsRes, evidRes, exRes, econRes, resIntRes, modelsRes, metricsRes, symRes, statsRes, ksRes] = await Promise.all([
        apiFetch('/api/health').catch(() => null),
        apiFetch('/api/research/certification').catch(() => null),
        apiFetch('/api/governance/status').catch(() => null),
        apiFetch('/api/research/datasets').catch(() => null),
        apiFetch('/api/research/runs').catch(() => null),
        apiFetch('/api/research/evidence').catch(() => null),
        apiFetch('/api/simulation/execution-truths').catch(() => null),
        apiFetch('/api/simulation/economic-samples').catch(() => null),
        apiFetch('/api/simulation/research-intents').catch(() => null),
        apiFetch('/api/models').catch(() => null),
        apiFetch('/api/observability/metrics').catch(() => null),
        apiFetch('/api/binance/symbols?limit=100').catch(() => null),
        apiFetch('/api/binance/symbols/stats').catch(() => null),
        apiFetch('/api/governance/kill-switch/status').catch(() => null),
      ]);

      // Safety state is owned by the backend; unreachable/non-OK => UNKNOWN.
      if (ksRes && ksRes.ok) {
        try {
          setKillSwitchStatus((await ksRes.json()) as KillSwitchStatus);
        } catch {
          setKillSwitchStatus(null);
        }
      } else {
        setKillSwitchStatus(null);
      }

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
    refreshBackendData,
  };
}
