/**
 * Unified Research Experiment Registry (Atomic JSON Ledger).
 *
 * Records EVERY research experiment attempt — BOTH succeeded AND failed/blocked runs —
 * with complete provenance:
 * - strategy session, version lineage, specHash, dataFingerprintSha256
 * - engineVersion, costModelVersion, executionFidelityTier, dataTier, pitUniverseStatus
 * - cumulative trial count (feeds directly into multiple-testing Deflated Sharpe Ratio!)
 * - 5-dimensional QualificationBreakdown
 * - holdout access governance (exploratory OOS vs one-shot untouched Holdout)
 *
 * Strictly OFFLINE_RESEARCH_ONLY; writes only to git-ignored `data_runs/research_registry/`.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type {
  ExecutionFidelityTier,
  PitUniverseStatus,
  QualificationBreakdown,
} from './researchContracts';

export const EXPERIMENT_REGISTRY_SCHEMA = 'sigforge.experiment_registry.v1' as const;

export type ExperimentOutcomeStatus =
  | 'SUCCEEDED'
  | 'VALIDATION_BLOCKED'
  | 'FUNDING_BLOCKED'
  | 'EXECUTION_FAILED';

export interface ExperimentRegistryEntry {
  experimentId: string;
  recordedAt: number;
  sessionId: string | null;
  runId: string | null;
  specId: string;
  specName: string;
  specHash: string;
  versionNumber: number;
  parentVersionNumber: number | null;
  archetype: string;
  symbols: string[];
  timeframe: string;
  outcome: ExperimentOutcomeStatus;
  failureReason: string | null;
  engineVersion: string;
  costModelVersion: string;
  executionFidelityTier: ExecutionFidelityTier;
  dataTier: string;
  pitUniverseStatus: PitUniverseStatus;
  dataFingerprintSha256: string | null;
  barCount: number | null;
  artifactPath?: string;
  /** Number of parameter grid cells + base run evaluated in this execution. */
  trialsEvaluatedInRun: number;
  /** Cumulative trials across this session up to and including this experiment (feeds DSR). */
  cumulativeTrialsInSession: number;
  sampleSplitPolicy: string;
  holdoutPolicy: 'RESERVED_ONE_SHOT_UNTOUCHED';
  metricsSummary: {
    totalReturn1xPct: number | null;
    totalReturn15xPct: number | null;
    totalReturn2xPct: number | null;
    delay1BarReturnPct: number | null;
    sharpe1x: number | null;
    maxDrawdownPct: number | null;
    tradeCount: number | null;
    oosHacPValue: number | null;
    oosBlockBootstrapPValue: number | null;
    dsrProbability: number | null;
  };
  qualificationBreakdown: QualificationBreakdown | null;
  executionAuthority: 'OFFLINE_RESEARCH_ONLY';
}

interface DiskRegistryPayload {
  schemaVersion: typeof EXPERIMENT_REGISTRY_SCHEMA;
  updatedAt: number;
  entries: ExperimentRegistryEntry[];
}

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');
const DEFAULT_DIR = path.resolve(ROOT_DIR, 'data_runs', 'research_registry');

export class ResearchExperimentRegistry {
  private readonly dirPath: string;
  private readonly filePath: string;
  private entries: ExperimentRegistryEntry[] = [];
  private loadError = false;

  constructor(customDir?: string) {
    this.dirPath = customDir ? path.resolve(customDir) : DEFAULT_DIR;
    this.filePath = path.join(this.dirPath, `${EXPERIMENT_REGISTRY_SCHEMA}.json`);
    this.loadFromDisk();
  }

  private loadFromDisk(): void {
    try {
      if (!fs.existsSync(this.filePath)) return;
      const raw = fs.readFileSync(this.filePath, 'utf-8');
      const parsed = JSON.parse(raw) as Partial<DiskRegistryPayload>;
      if (parsed.schemaVersion !== EXPERIMENT_REGISTRY_SCHEMA || !Array.isArray(parsed.entries)) throw new Error('Invalid experiment registry');
      this.entries = parsed.entries;
    } catch {
      this.loadError = true;
    }
  }

  private flush(): void {
    try {
      fs.mkdirSync(this.dirPath, { recursive: true });
      const resolved = path.resolve(this.filePath);
      if (!resolved.startsWith(this.dirPath + path.sep)) return;
      const payload: DiskRegistryPayload = {
        schemaVersion: EXPERIMENT_REGISTRY_SCHEMA,
        updatedAt: Date.now(),
        entries: this.entries,
      };
      const tmp = `${this.filePath}.tmp.${process.pid}.${Date.now()}`;
      fs.writeFileSync(tmp, JSON.stringify(payload, null, 2), 'utf-8');
      fs.renameSync(tmp, this.filePath);
    } catch {
      throw new Error('EXPERIMENT_REGISTRY_WRITE_FAILED');
    }
  }

  /**
   * Returns cumulative trials already executed for a given session (or specHash fallback).
   * Includes prior base runs and parameter-sensitivity grid evaluations so DSR reflects true search breadth.
   */
  getCumulativeTrials(sessionId: string | null, specHash?: string): number {
    if (this.loadError) throw new Error('EXPERIMENT_REGISTRY_UNREADABLE');
    let sum = 0;
    for (const e of this.entries) {
      if (sessionId && e.sessionId === sessionId) {
        sum += Math.max(1, e.trialsEvaluatedInRun || 1);
      } else if (!sessionId && specHash && e.specHash === specHash) {
        sum += Math.max(1, e.trialsEvaluatedInRun || 1);
      }
    }
    return sum;
  }

  recordExperiment(
    input: Omit<ExperimentRegistryEntry, 'experimentId' | 'recordedAt' | 'cumulativeTrialsInSession' | 'holdoutPolicy' | 'executionAuthority'>,
  ): ExperimentRegistryEntry {
    const now = Date.now();
    const priorTrials = this.getCumulativeTrials(input.sessionId, input.specHash);
    const trialsThisRun = Math.max(1, Math.round(input.trialsEvaluatedInRun || 1));
    const entry: ExperimentRegistryEntry = {
      ...input,
      experimentId: `EXP-${now.toString(36).toUpperCase()}-${Math.random().toString(36).slice(2, 6).toUpperCase()}`,
      recordedAt: now,
      trialsEvaluatedInRun: trialsThisRun,
      cumulativeTrialsInSession: priorTrials + trialsThisRun,
      holdoutPolicy: 'RESERVED_ONE_SHOT_UNTOUCHED',
      executionAuthority: 'OFFLINE_RESEARCH_ONLY',
    };
    this.entries.unshift(entry);
    try {
      this.flush();
    } catch (err) {
      this.entries.shift();
      throw err;
    }
    return entry;
  }

  recordArchiveExperiment(input: Pick<ExperimentRegistryEntry,
    'runId' | 'sessionId' | 'specId' | 'specName' | 'specHash' | 'timeframe' | 'symbols' |
    'outcome' | 'failureReason' | 'dataFingerprintSha256' | 'artifactPath' | 'barCount' |
    'trialsEvaluatedInRun' | 'engineVersion' | 'costModelVersion'
  > & { metrics?: Partial<ExperimentRegistryEntry['metricsSummary']> }): ExperimentRegistryEntry {
    const { metrics, ...fields } = input;
    return this.recordExperiment({
      ...fields,
      archetype: 'CROSS_SECTIONAL_PORTFOLIO',
      versionNumber: 1,
      parentVersionNumber: null,
      dataTier: 'PARTIAL_PIT_ARCHIVE_EXPLORATORY',
      pitUniverseStatus: 'PIT_CONTRACT_BLOCKED_ABSENT',
      executionFidelityTier: 'CONSERVATIVE_OHLC_NEXT_OPEN',
      sampleSplitPolicy: 'EXPLORATORY_INTERNAL_OOS_ONLY',
      qualificationBreakdown: null,
      metricsSummary: {
        totalReturn1xPct: null,
        totalReturn15xPct: null,
        totalReturn2xPct: null,
        delay1BarReturnPct: null,
        sharpe1x: null,
        maxDrawdownPct: null,
        tradeCount: null,
        oosHacPValue: null,
        oosBlockBootstrapPValue: null,
        dsrProbability: null,
        ...metrics,
      },
    });
  }

  listExperiments(opts?: { sessionId?: string; outcome?: ExperimentOutcomeStatus; limit?: number }): ExperimentRegistryEntry[] {
    if (this.loadError) throw new Error('EXPERIMENT_REGISTRY_UNREADABLE');
    let list = this.entries;
    if (opts?.sessionId) {
      list = list.filter(e => e.sessionId === opts.sessionId);
    }
    if (opts?.outcome) {
      list = list.filter(e => e.outcome === opts.outcome);
    }
    const lim = Math.min(200, Math.max(1, Math.round(opts?.limit ?? 50)));
    return list.slice(0, lim);
  }

  getSummary(): {
    schemaVersion: typeof EXPERIMENT_REGISTRY_SCHEMA;
    totalExperiments: number;
    succeededCount: number;
    validationBlockedCount: number;
    fundingBlockedCount: number;
    executionFailedCount: number;
    uniqueSnapshotsCount: number;
    uniqueSpecsCount: number;
    totalTrialsTracked: number;
    holdoutStatus: 'RESERVED_ONE_SHOT_UNTOUCHED';
  } {
    let succeededCount = 0;
    let validationBlockedCount = 0;
    let fundingBlockedCount = 0;
    let executionFailedCount = 0;
    let totalTrialsTracked = 0;
    const snapshots = new Set<string>();
    const specs = new Set<string>();

    for (const e of this.entries) {
      if (e.outcome === 'SUCCEEDED') succeededCount++;
      else if (e.outcome === 'VALIDATION_BLOCKED') validationBlockedCount++;
      else if (e.outcome === 'FUNDING_BLOCKED') fundingBlockedCount++;
      else executionFailedCount++;
      totalTrialsTracked += Math.max(1, e.trialsEvaluatedInRun || 1);
      if (e.dataFingerprintSha256) snapshots.add(e.dataFingerprintSha256);
      if (e.specHash) specs.add(e.specHash);
    }

    return {
      schemaVersion: EXPERIMENT_REGISTRY_SCHEMA,
      totalExperiments: this.entries.length,
      succeededCount,
      validationBlockedCount,
      fundingBlockedCount,
      executionFailedCount,
      uniqueSnapshotsCount: snapshots.size,
      uniqueSpecsCount: specs.size,
      totalTrialsTracked,
      holdoutStatus: 'RESERVED_ONE_SHOT_UNTOUCHED',
    };
  }
}

export const defaultExperimentRegistry = new ResearchExperimentRegistry();
