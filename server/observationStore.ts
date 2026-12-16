import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

export const OBSERVATION_SCHEMA_VERSION = 'workbench_observations_v1';
export const REGIME_RULE_VERSION = 'regime_rule_v1.1';
const RETENTION_DAYS = 7;
const RETENTION_MS = RETENTION_DAYS * 24 * 3_600_000;
const MAX_REGIME_HISTORY = 2000;
const MAX_REGIME_TRANSITIONS = 200;
const MAX_ANOMALIES = 500;

export interface PersistedRegimeHistoryEntry {
  ts: number;
  ruleVersion: string;
  trend: string;
  volatility: string;
  liquidity: string;
  breadth: string;
  correlation: string;
  derivatives: string;
  medianRvAnnPct: number | null;
  marketAvgCorr: number | null;
  breadthRatio: number;
}

export interface PersistedRegimeTransition {
  ts: number;
  dimension: string;
  from: string;
  to: string;
}

export interface PersistedAnomalyEvent {
  id: string;
  detectedAt: number;
  lastSeenAt: number;
  resolvedAt?: number | null;
  status: 'ACTIVE' | 'RESOLVED';
  severity: 'HIGH' | 'MEDIUM' | 'INFO';
  category: 'price' | 'volume' | 'funding' | 'basis' | 'volatility' | 'correlation' | 'orderbook' | 'data_feed';
  symbol: string;
  titleZh: string;
  titleEn: string;
  rule: string;
  referenceWindow: string;
  observedValue: string;
  threshold: string;
  evidenceZh: string;
}

interface ObservationDiskPayload {
  schemaVersion: string;
  ruleVersion: string;
  updatedAt: number;
  regimeHistory: PersistedRegimeHistoryEntry[];
  regimeTransitions: PersistedRegimeTransition[];
  anomalies: PersistedAnomalyEvent[];
}

export interface ObservationPersistenceMeta {
  enabled: boolean;
  storagePath: string;
  schemaVersion: string;
  ruleVersion: string;
  retentionDays: number;
  restoredOnBoot: boolean;
  restoredCounts: {
    regimeHistory: number;
    regimeTransitions: number;
    anomalies: number;
  };
  currentCounts: {
    regimeHistory: number;
    regimeTransitions: number;
    anomalies: number;
  };
  lastFlushedAt: number | null;
  writeCount: number;
  lastWriteError: string | null;
}

export class ObservationStore {
  private readonly dirPath: string;
  private readonly filePath: string;
  private regimeHistory: PersistedRegimeHistoryEntry[] = [];
  private regimeTransitions: PersistedRegimeTransition[] = [];
  private anomalyMap = new Map<string, PersistedAnomalyEvent>();
  private restoredOnBoot = false;
  private restoredCounts = { regimeHistory: 0, regimeTransitions: 0, anomalies: 0 };
  private lastFlushedAt: number | null = null;
  private writeCount = 0;
  private lastWriteError: string | null = null;

  constructor(customDir?: string) {
    const defaultDir = path.resolve(ROOT_DIR, 'data_runs', 'market_workbench_observations');
    const resolvedDir = customDir ? path.resolve(customDir) : defaultDir;
    this.dirPath = resolvedDir;
    this.filePath = path.join(this.dirPath, `${OBSERVATION_SCHEMA_VERSION}.json`);
    this.loadFromDisk();
  }

  private loadFromDisk(): void {
    try {
      if (!fs.existsSync(this.filePath)) return;
      const raw = fs.readFileSync(this.filePath, 'utf-8');
      const parsed = JSON.parse(raw) as Partial<ObservationDiskPayload>;
      if (parsed.schemaVersion !== OBSERVATION_SCHEMA_VERSION) return;

      const cutoff = Date.now() - RETENTION_MS;
      if (Array.isArray(parsed.regimeHistory)) {
        this.regimeHistory = parsed.regimeHistory
          .filter(
            e =>
              e &&
              typeof e.ts === 'number' &&
              Number.isFinite(e.ts) &&
              e.ts >= cutoff &&
              typeof e.trend === 'string',
          )
          .slice(-MAX_REGIME_HISTORY);
      }
      if (Array.isArray(parsed.regimeTransitions)) {
        this.regimeTransitions = parsed.regimeTransitions
          .filter(
            t =>
              t &&
              typeof t.ts === 'number' &&
              Number.isFinite(t.ts) &&
              t.ts >= cutoff &&
              typeof t.dimension === 'string',
          )
          .slice(0, MAX_REGIME_TRANSITIONS);
      }
      if (Array.isArray(parsed.anomalies)) {
        for (const ev of parsed.anomalies) {
          if (
            ev &&
            typeof ev.id === 'string' &&
            typeof ev.lastSeenAt === 'number' &&
            Number.isFinite(ev.lastSeenAt) &&
            ev.lastSeenAt >= cutoff
          ) {
            this.anomalyMap.set(ev.id, ev);
          }
        }
      }

      this.restoredCounts = {
        regimeHistory: this.regimeHistory.length,
        regimeTransitions: this.regimeTransitions.length,
        anomalies: this.anomalyMap.size,
      };
      this.restoredOnBoot =
        this.regimeHistory.length > 0 || this.regimeTransitions.length > 0 || this.anomalyMap.size > 0;
    } catch (err) {
      this.lastWriteError = `load_error: ${err instanceof Error ? err.message : String(err)}`;
    }
  }

  private prune(now: number): void {
    const cutoff = now - RETENTION_MS;
    if (this.regimeHistory.length > 0) {
      this.regimeHistory = this.regimeHistory.filter(e => e.ts >= cutoff).slice(-MAX_REGIME_HISTORY);
    }
    if (this.regimeTransitions.length > 0) {
      this.regimeTransitions = this.regimeTransitions.filter(t => t.ts >= cutoff).slice(0, MAX_REGIME_TRANSITIONS);
    }
    for (const [id, ev] of this.anomalyMap.entries()) {
      if (ev.lastSeenAt < cutoff) {
        this.anomalyMap.delete(id);
      }
    }
    if (this.anomalyMap.size > MAX_ANOMALIES) {
      const sorted = Array.from(this.anomalyMap.values()).sort((a, b) => b.lastSeenAt - a.lastSeenAt);
      this.anomalyMap.clear();
      for (const ev of sorted.slice(0, MAX_ANOMALIES)) {
        this.anomalyMap.set(ev.id, ev);
      }
    }
  }

  flush(now = Date.now()): boolean {
    this.prune(now);
    try {
      fs.mkdirSync(this.dirPath, { recursive: true });
      const payload: ObservationDiskPayload = {
        schemaVersion: OBSERVATION_SCHEMA_VERSION,
        ruleVersion: REGIME_RULE_VERSION,
        updatedAt: now,
        regimeHistory: this.regimeHistory,
        regimeTransitions: this.regimeTransitions,
        anomalies: Array.from(this.anomalyMap.values()),
      };
      const tmpPath = `${this.filePath}.tmp.${process.pid}.${now}`;
      fs.writeFileSync(tmpPath, JSON.stringify(payload, null, 2), 'utf-8');
      fs.renameSync(tmpPath, this.filePath);
      this.lastFlushedAt = now;
      this.writeCount++;
      this.lastWriteError = null;
      return true;
    } catch (err) {
      this.lastWriteError = err instanceof Error ? err.message : String(err);
      return false;
    }
  }

  getRegimeHistory(): PersistedRegimeHistoryEntry[] {
    return [...this.regimeHistory];
  }

  getRegimeTransitions(): PersistedRegimeTransition[] {
    return [...this.regimeTransitions];
  }

  appendRegimeSnapshot(
    entry: Omit<PersistedRegimeHistoryEntry, 'ruleVersion'>,
    minSpacingMs = 30_000,
  ): { appended: boolean; newTransitions: PersistedRegimeTransition[] } {
    const prev = this.regimeHistory[this.regimeHistory.length - 1];
    if (prev && entry.ts - prev.ts < minSpacingMs) {
      return { appended: false, newTransitions: [] };
    }
    const stamped: PersistedRegimeHistoryEntry = {
      ...entry,
      ruleVersion: REGIME_RULE_VERSION,
    };
    const newTransitions: PersistedRegimeTransition[] = [];
    if (prev) {
      const checks: Array<[string, string, string]> = [
        ['趋势状态', prev.trend, stamped.trend],
        ['波动率状态', prev.volatility, stamped.volatility],
        ['流动性状态', prev.liquidity, stamped.liquidity],
        ['市场广度', prev.breadth, stamped.breadth],
        ['资产关系', prev.correlation, stamped.correlation],
        ['衍生品状态', prev.derivatives, stamped.derivatives],
      ];
      for (const [dim, from, to] of checks) {
        if (from !== to) {
          const tr = { ts: stamped.ts, dimension: dim, from, to };
          this.regimeTransitions.unshift(tr);
          newTransitions.push(tr);
        }
      }
      if (this.regimeTransitions.length > MAX_REGIME_TRANSITIONS) {
        this.regimeTransitions.length = MAX_REGIME_TRANSITIONS;
      }
    }

    this.regimeHistory.push(stamped);
    if (this.regimeHistory.length > MAX_REGIME_HISTORY) {
      this.regimeHistory.splice(0, this.regimeHistory.length - MAX_REGIME_HISTORY);
    }
    this.flush(stamped.ts);
    return { appended: true, newTransitions };
  }

  upsertAnomaly(ev: Omit<PersistedAnomalyEvent, 'detectedAt' | 'lastSeenAt' | 'status' | 'resolvedAt'>, now: number): void {
    const existing = this.anomalyMap.get(ev.id);
    if (existing && existing.status === 'ACTIVE') {
      existing.lastSeenAt = now;
      existing.observedValue = ev.observedValue;
      existing.evidenceZh = ev.evidenceZh;
      existing.severity = ev.severity;
      return;
    }
    this.anomalyMap.set(ev.id, {
      ...ev,
      detectedAt: now,
      lastSeenAt: now,
      resolvedAt: null,
      status: 'ACTIVE',
    });
  }

  reconcileAnomalies(seenIds: Set<string>, now: number, hysteresisMs = 30_000): PersistedAnomalyEvent[] {
    for (const [id, ev] of this.anomalyMap.entries()) {
      if (!seenIds.has(id) && ev.status === 'ACTIVE' && now - ev.lastSeenAt > hysteresisMs) {
        ev.status = 'RESOLVED';
        ev.resolvedAt = now;
      }
      if (ev.status === 'RESOLVED' && now - ev.lastSeenAt > RETENTION_MS) {
        this.anomalyMap.delete(id);
      }
    }
    this.flush(now);
    return Array.from(this.anomalyMap.values()).sort(
      (a, b) => (a.status === 'ACTIVE' ? 0 : 1) - (b.status === 'ACTIVE' ? 0 : 1) || b.lastSeenAt - a.lastSeenAt,
    );
  }

  getPersistenceMeta(): ObservationPersistenceMeta {
    const relPath = path.relative(ROOT_DIR, this.filePath);
    const displayPath = relPath.startsWith('..') ? this.filePath : relPath;
    return {
      enabled: true,
      storagePath: displayPath,
      schemaVersion: OBSERVATION_SCHEMA_VERSION,
      ruleVersion: REGIME_RULE_VERSION,
      retentionDays: RETENTION_DAYS,
      restoredOnBoot: this.restoredOnBoot,
      restoredCounts: { ...this.restoredCounts },
      currentCounts: {
        regimeHistory: this.regimeHistory.length,
        regimeTransitions: this.regimeTransitions.length,
        anomalies: this.anomalyMap.size,
      },
      lastFlushedAt: this.lastFlushedAt,
      writeCount: this.writeCount,
      lastWriteError: this.lastWriteError,
    };
  }
}

export function createObservationStore(customDir?: string): ObservationStore {
  return new ObservationStore(customDir);
}

const envDir = process.env.SIGFORGE_OBSERVATION_DIR?.trim();
export const defaultObservationStore = new ObservationStore(envDir || undefined);
