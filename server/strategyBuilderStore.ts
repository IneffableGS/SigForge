import fs from 'node:fs';
import { randomUUID } from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { BacktestRunResult, LoadedSymbolData } from './strategyBacktestEngine';
import type { BacktestDiagnosisResponse, ParserMode } from './strategyNlParser';
import { computeSpecDiff, computeSpecHash, type SpecDiffEntry, type StrategySpecV1, type ValidationReport } from './strategySpecDsl';

export const STRATEGY_BUILDER_STORE_SCHEMA = 'strategy_builder_sessions_v1' as const;

export interface StrategyVersionRecord {
  versionNumber: number;
  parentVersionNumber?: number | null;
  createdAt: number;
  sourceAction: 'PARSE_NL' | 'MODIFY_NL' | 'MANUAL_EDIT';
  noteZh: string;
  parserMode: ParserMode | 'manual';
  specHash: string;
  spec: StrategySpecV1;
  diffsFromPrev: SpecDiffEntry[];
  validation: ValidationReport;
}

export interface VersionComparisonReport {
  sessionId: string;
  versionA: number;
  versionB: number;
  specHashA: string;
  specHashB: string;
  parameterDiffs: SpecDiffEntry[];
  runIdA: string | null;
  runIdB: string | null;
  performanceDelta: {
    totalReturnPctDelta: number | null;
    excessReturnPctDelta: number | null;
    sharpeDelta: number | null;
    maxDrawdownPctDelta: number | null;
    tradeCountDelta: number | null;
    winRatePctDelta: number | null;
    avgHoldingBarsDelta: number | null;
    turnoverRatioDelta: number | null;
    totalFeeUsdtDelta: number | null;
    netFundingUsdtDelta: number | null;
  };
}

export interface StrategyChatTurn {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  ts: number;
  versionNumber?: number;
}

export interface StrategySessionRecord {
  sessionId: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  activeVersion: number;
  turns: StrategyChatTurn[];
  versions: StrategyVersionRecord[];
  runs: BacktestRunResult[];
  diagnoses: Record<string, BacktestDiagnosisResponse>; // keyed by runId
}

interface DiskStorePayload {
  schemaVersion: typeof STRATEGY_BUILDER_STORE_SCHEMA;
  updatedAt: number;
  sessions: StrategySessionRecord[];
}

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');
const DEFAULT_DIR = path.resolve(ROOT_DIR, 'data_runs', 'strategy_builder');
const MAX_RUNS_PER_SESSION = 20;
const MAX_SNAPSHOTS = 40;

export class StrategyBuilderStore {
  private readonly dirPath: string;
  private readonly snapshotsDir: string;
  private readonly filePath: string;
  private sessions: StrategySessionRecord[] = [];
  private restoredOnBoot = false;
  private restoredCount = 0;
  private loadError = false;

  constructor(customDir?: string) {
    this.dirPath = customDir ? path.resolve(customDir) : DEFAULT_DIR;
    this.snapshotsDir = path.join(this.dirPath, 'snapshots');
    this.filePath = path.join(this.dirPath, `${STRATEGY_BUILDER_STORE_SCHEMA}.json`);
    this.loadFromDisk();
  }

  private loadFromDisk(): void {
    try {
      if (!fs.existsSync(this.filePath)) return;
      const raw = fs.readFileSync(this.filePath, 'utf-8');
      const parsed = JSON.parse(raw) as Partial<DiskStorePayload>;
      if (parsed.schemaVersion !== STRATEGY_BUILDER_STORE_SCHEMA || !Array.isArray(parsed.sessions)) throw new Error('Invalid strategy store');
      this.sessions = parsed.sessions;
      this.restoredOnBoot = this.sessions.length > 0;
      this.restoredCount = this.sessions.length;
    } catch {
      this.loadError = true;
    }
  }

  private flush(): void {
    try {
      if (this.loadError) throw new Error('STRATEGY_STORE_UNREADABLE');
      fs.mkdirSync(this.dirPath, { recursive: true });
      const payload: DiskStorePayload = {
        schemaVersion: STRATEGY_BUILDER_STORE_SCHEMA,
        updatedAt: Date.now(),
        sessions: this.sessions,
      };
      const tmp = `${this.filePath}.tmp.${process.pid}.${Date.now()}`;
      fs.writeFileSync(tmp, JSON.stringify(payload, null, 2), 'utf-8');
      fs.renameSync(tmp, this.filePath);
    } catch (error) {
      this.sessions = [];
      this.loadError = false;
      this.loadFromDisk();
      throw error;
    }
  }

  saveDataSnapshot(fingerprintSha256: string, datasets: LoadedSymbolData[]): boolean {
    if (!/^[a-f0-9]{16,64}$/i.test(fingerprintSha256)) return false;
    try {
      fs.mkdirSync(this.snapshotsDir, { recursive: true });
      const target = path.join(this.snapshotsDir, `${fingerprintSha256}.json`);
      if (fs.existsSync(target)) return true; // Immutable content-addressed snapshot already exists
      const tmp = `${target}.tmp.${process.pid}.${Date.now()}`;
      fs.writeFileSync(tmp, JSON.stringify({ fingerprintSha256, savedAt: Date.now(), datasets }), 'utf-8');
      fs.renameSync(tmp, target);

      // Prune oldest snapshots beyond MAX_SNAPSHOTS
      const files = fs
        .readdirSync(this.snapshotsDir)
        .filter(f => f.endsWith('.json'))
        .map(f => ({ name: f, mtime: fs.statSync(path.join(this.snapshotsDir, f)).mtimeMs }))
        .sort((a, b) => b.mtime - a.mtime);
      for (const old of files.slice(MAX_SNAPSHOTS)) {
        try {
          fs.unlinkSync(path.join(this.snapshotsDir, old.name));
        } catch {
          // ignore
        }
      }
      return true;
    } catch {
      return false;
    }
  }

  loadDataSnapshot(fingerprintSha256: string): LoadedSymbolData[] | null {
    if (!/^[a-f0-9]{16,64}$/i.test(fingerprintSha256)) return null;
    try {
      const target = path.join(this.snapshotsDir, `${fingerprintSha256}.json`);
      if (!fs.existsSync(target)) return null;
      const parsed = JSON.parse(fs.readFileSync(target, 'utf-8')) as { datasets?: LoadedSymbolData[] };
      return Array.isArray(parsed.datasets) ? parsed.datasets : null;
    } catch {
      return null;
    }
  }

  listSessions(): Array<{
    sessionId: string;
    title: string;
    updatedAt: number;
    versionCount: number;
    runCount: number;
    latestSpecHash: string;
    latestReturnPct: number | null;
    latestSharpe: number | null;
  }> {
    if (this.loadError) throw new Error('STRATEGY_STORE_UNREADABLE');
    return this.sessions.map(s => {
      const latestVer = s.versions[s.versions.length - 1];
      const latestRun = s.runs[0];
      return {
        sessionId: s.sessionId,
        title: s.title,
        updatedAt: s.updatedAt,
        versionCount: s.versions.length,
        runCount: s.runs.length,
        latestSpecHash: latestVer?.specHash ?? '',
        latestReturnPct: latestRun?.metrics1x.totalReturnPct ?? null,
        latestSharpe: latestRun?.metrics1x.sharpe ?? null,
      };
    });
  }

  getSession(sessionId: string): StrategySessionRecord | null {
    if (this.loadError) throw new Error('STRATEGY_STORE_UNREADABLE');
    return this.sessions.find(s => s.sessionId === sessionId) ?? null;
  }

  createSession(params: {
    prompt: string;
    spec: StrategySpecV1;
    validation: ValidationReport;
    parserMode: ParserMode;
    assistantSummary: string;
  }): StrategySessionRecord {
    const now = Date.now();
    const sessionId = `SBS-${now.toString(36).toUpperCase() + '-' + randomUUID().slice(0, 8)}`;
    const ver: StrategyVersionRecord = {
      versionNumber: 1,
      parentVersionNumber: null,
      createdAt: now,
      sourceAction: 'PARSE_NL',
      noteZh: '自然语言首次解析生成 v1',
      parserMode: params.parserMode,
      specHash: computeSpecHash(params.spec),
      spec: params.spec,
      diffsFromPrev: [],
      validation: params.validation,
    };
    const session: StrategySessionRecord = {
      sessionId,
      title: params.spec.name || '未命名策略研究会话',
      createdAt: now,
      updatedAt: now,
      activeVersion: 1,
      turns: [
        { id: `u_${now}`, role: 'user', content: params.prompt, ts: now, versionNumber: 1 },
        { id: `a_${now + 1}`, role: 'assistant', content: params.assistantSummary, ts: now + 1, versionNumber: 1 },
      ],
      versions: [ver],
      runs: [],
      diagnoses: {},
    };
    if (this.loadError) throw new Error('STRATEGY_STORE_UNREADABLE');
    this.sessions.unshift(session);
    this.flush();
    return session;
  }

  appendVersion(
    sessionId: string,
    params: {
      sourceAction: 'MODIFY_NL' | 'MANUAL_EDIT';
      noteZh: string;
      parserMode: ParserMode | 'manual';
      spec: StrategySpecV1;
      diffsFromPrev: SpecDiffEntry[];
      validation: ValidationReport;
      userMessage?: string;
      assistantMessage?: string;
    },
  ): StrategySessionRecord | null {
    const session = this.getSession(sessionId);
    if (!session) return null;
    const now = Date.now();
    const prevVerNum = session.versions[session.versions.length - 1]?.versionNumber ?? null;
    const nextNum = (prevVerNum ?? 0) + 1;
    const ver: StrategyVersionRecord = {
      versionNumber: nextNum,
      parentVersionNumber: prevVerNum,
      createdAt: now,
      sourceAction: params.sourceAction,
      noteZh: params.noteZh,
      parserMode: params.parserMode,
      specHash: computeSpecHash(params.spec),
      spec: params.spec,
      diffsFromPrev: params.diffsFromPrev,
      validation: params.validation,
    };
    session.versions.push(ver);
    session.activeVersion = nextNum;
    session.title = params.spec.name || session.title;
    session.updatedAt = now;
    if (params.userMessage) {
      session.turns.push({ id: `u_${now}`, role: 'user', content: params.userMessage, ts: now, versionNumber: nextNum });
    }
    if (params.assistantMessage) {
      session.turns.push({ id: `a_${now + 1}`, role: 'assistant', content: params.assistantMessage, ts: now + 1, versionNumber: nextNum });
    }
    this.flush();
    return session;
  }

  recordRun(sessionId: string, run: BacktestRunResult, datasets?: LoadedSymbolData[]): StrategySessionRecord | null {
    const session = this.getSession(sessionId);
    if (!session) return null;
    if (datasets && run.dataSnapshot?.dataFingerprintSha256) {
      this.saveDataSnapshot(run.dataSnapshot.dataFingerprintSha256, datasets);
    }
    session.runs.unshift(run);
    if (session.runs.length > MAX_RUNS_PER_SESSION) session.runs.length = MAX_RUNS_PER_SESSION;
    session.updatedAt = Date.now();
    this.flush();
    return session;
  }

  compareVersions(sessionId: string, versionA: number, versionB: number): VersionComparisonReport | null {
    const session = this.getSession(sessionId);
    if (!session) return null;
    const recA = session.versions.find(v => v.versionNumber === versionA);
    const recB = session.versions.find(v => v.versionNumber === versionB);
    if (!recA || !recB) return null;

    const runA = session.runs.find(r => r.versionNumber === versionA) ?? null;
    const runB = session.runs.find(r => r.versionNumber === versionB) ?? null;
    const diffNum = (a?: number, b?: number) =>
      typeof a === 'number' && typeof b === 'number' ? Number((b - a).toFixed(2)) : null;

    return {
      sessionId,
      versionA,
      versionB,
      specHashA: recA.specHash,
      specHashB: recB.specHash,
      parameterDiffs: computeSpecDiff(recA.spec, recB.spec),
      runIdA: runA?.runId ?? null,
      runIdB: runB?.runId ?? null,
      performanceDelta: {
        totalReturnPctDelta: diffNum(runA?.metrics1x.totalReturnPct, runB?.metrics1x.totalReturnPct),
        excessReturnPctDelta: diffNum(runA?.metrics1x.excessReturnPct, runB?.metrics1x.excessReturnPct),
        sharpeDelta: diffNum(runA?.metrics1x.sharpe, runB?.metrics1x.sharpe),
        maxDrawdownPctDelta: diffNum(runA?.metrics1x.maxDrawdownPct, runB?.metrics1x.maxDrawdownPct),
        tradeCountDelta: diffNum(runA?.metrics1x.tradeCount, runB?.metrics1x.tradeCount),
        winRatePctDelta: diffNum(runA?.metrics1x.winRatePct, runB?.metrics1x.winRatePct),
        avgHoldingBarsDelta: diffNum(runA?.metrics1x.avgHoldingBars, runB?.metrics1x.avgHoldingBars),
        turnoverRatioDelta: diffNum(runA?.metrics1x.turnoverRatio, runB?.metrics1x.turnoverRatio),
        totalFeeUsdtDelta: diffNum(runA?.metrics1x.totalFeeUsdt, runB?.metrics1x.totalFeeUsdt),
        netFundingUsdtDelta: diffNum(runA?.metrics1x.netFundingUsdt, runB?.metrics1x.netFundingUsdt),
      },
    };
  }

  recordDiagnosis(sessionId: string, runId: string, diagnosis: BacktestDiagnosisResponse): void {
    const session = this.getSession(sessionId);
    if (!session) return;
    session.diagnoses[runId] = diagnosis;
    session.updatedAt = Date.now();
    this.flush();
  }

  getMeta() {
    const rel = path.relative(ROOT_DIR, this.filePath);
    let snapshotCount = 0;
    try {
      if (fs.existsSync(this.snapshotsDir)) {
        snapshotCount = fs.readdirSync(this.snapshotsDir).filter(f => f.endsWith('.json')).length;
      }
    } catch {
      snapshotCount = 0;
    }
    return {
      schemaVersion: STRATEGY_BUILDER_STORE_SCHEMA,
      storagePath: rel.startsWith('..') ? this.filePath : rel,
      restoredOnBoot: this.restoredOnBoot,
      restoredCount: this.restoredCount,
      sessionCount: this.sessions.length,
      snapshotCount,
    };
  }
}

export function createStrategyBuilderStore(customDir?: string): StrategyBuilderStore {
  return new StrategyBuilderStore(customDir);
}

const envDir = process.env.SIGFORGE_STRATEGY_BUILDER_DIR?.trim();
export const defaultStrategyBuilderStore = new StrategyBuilderStore(envDir || undefined);
