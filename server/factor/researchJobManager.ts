/**
 * Non-Blocking Background Research Job Manager (`sigforge.research_job_manager.v1`).
 *
 * Prevents heavy 4H factor studies, M2 fusion evaluations, M3 shared-capital portfolio suites,
 * and M4-A validation jobs from blocking the Express event loop or HTTP requests.
 * Persists job state atomically to disk so status survives server restarts.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export type ResearchJobType =
  | 'm1r_factor_study'
  | 'm2_fusion_eval'
  | 'm3_portfolio_suite'
  | 'm4a_validation';

export type ResearchJobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED' | 'TIMED_OUT';

export interface ResearchJobRecord {
  jobId: string;
  type: ResearchJobType;
  label: string;
  params: Record<string, unknown>;
  status: ResearchJobStatus;
  progressPct: number;
  stage: string;
  createdAtUtc: string;
  startedAtUtc: string | null;
  finishedAtUtc: string | null;
  elapsedMs: number | null;
  timeoutMs: number;
  error: string | null;
  resultSummary: Record<string, unknown> | null;
  artifactPath: string | null;
}

export interface ResearchJobContext {
  signal: AbortSignal;
  updateProgress: (pct: number, stage: string) => void;
  isCancelled: () => boolean;
}

type JobExecutor = (ctx: ResearchJobContext) => Promise<{
  resultSummary: Record<string, unknown>;
  artifactPath?: string | null;
}>;

const DEFAULT_JOBS_PATH = path.resolve(ROOT_DIR, 'data_runs/research_jobs/jobs_v1.json');
const MAX_RETAINED_JOBS = 100;

export class ResearchJobManager {
  private readonly storePath: string;
  private jobs: ResearchJobRecord[] = [];
  private activeAbort: AbortController | null = null;
  private readonly queue: Array<{ jobId: string; executor: JobExecutor }> = [];
  private activeJobId: string | null = null;

  constructor(storePath = DEFAULT_JOBS_PATH) {
    this.storePath = path.resolve(storePath);
    this.loadFromDisk();
  }

  private loadFromDisk(): void {
    try {
      if (!fs.existsSync(this.storePath)) {
        this.jobs = [];
        return;
      }
      const parsed = JSON.parse(fs.readFileSync(this.storePath, 'utf-8')) as {
        jobs?: ResearchJobRecord[];
      };
      const rawJobs = Array.isArray(parsed.jobs) ? parsed.jobs : [];
      // Mark any jobs that were mid-flight before a server restart as FAILED with explicit note
      let dirty = false;
      this.jobs = rawJobs.map(j => {
        if (j.status === 'RUNNING' || j.status === 'QUEUED') {
          dirty = true;
          return {
            ...j,
            status: 'FAILED' as const,
            finishedAtUtc: new Date().toISOString(),
            error: 'Interrupted by server restart before completion.',
          };
        }
        return j;
      });
      if (dirty) this.persistToDisk();
    } catch {
      this.jobs = [];
    }
  }

  private persistToDisk(): void {
    try {
      fs.mkdirSync(path.dirname(this.storePath), { recursive: true });
      const tmp = `${this.storePath}.tmp`;
      const payload = {
        schemaVersion: 'sigforge.research_jobs.v1',
        updatedAtUtc: new Date().toISOString(),
        jobs: this.jobs.slice(0, MAX_RETAINED_JOBS),
      };
      fs.writeFileSync(tmp, JSON.stringify(payload, null, 2), 'utf-8');
      fs.renameSync(tmp, this.storePath);
    } catch {
      // Do not crash server on transient disk write failure
    }
  }

  public listJobs(limit = 30): ResearchJobRecord[] {
    return this.jobs.slice(0, Math.max(1, Math.min(limit, MAX_RETAINED_JOBS)));
  }

  public getJob(jobId: string): ResearchJobRecord | null {
    return this.jobs.find(j => j.jobId === jobId) ?? null;
  }

  public enqueue(options: {
    type: ResearchJobType;
    label: string;
    params?: Record<string, unknown>;
    timeoutMs?: number;
    executor: JobExecutor;
  }): ResearchJobRecord {
    const jobId = `job_${options.type}_${Date.now()}_${crypto.randomBytes(3).toString('hex')}`;
    const record: ResearchJobRecord = {
      jobId,
      type: options.type,
      label: options.label,
      params: options.params ?? {},
      status: 'QUEUED',
      progressPct: 0,
      stage: 'Queued',
      createdAtUtc: new Date().toISOString(),
      startedAtUtc: null,
      finishedAtUtc: null,
      elapsedMs: null,
      timeoutMs: Math.max(5_000, Math.min(options.timeoutMs ?? 120_000, 300_000)),
      error: null,
      resultSummary: null,
      artifactPath: null,
    };

    this.jobs.unshift(record);
    if (this.jobs.length > MAX_RETAINED_JOBS) {
      this.jobs = this.jobs.slice(0, MAX_RETAINED_JOBS);
    }
    this.persistToDisk();

    this.queue.push({ jobId, executor: options.executor });
    setImmediate(() => {
      void this.drainQueue();
    });
    return record;
  }

  public cancelJob(jobId: string): ResearchJobRecord | null {
    const job = this.jobs.find(j => j.jobId === jobId);
    if (!job) return null;
    if (job.status === 'SUCCEEDED' || job.status === 'FAILED' || job.status === 'CANCELLED' || job.status === 'TIMED_OUT') {
      return job;
    }
    if (job.status === 'QUEUED') {
      job.status = 'CANCELLED';
      job.stage = 'Cancelled before start';
      job.finishedAtUtc = new Date().toISOString();
      const qIdx = this.queue.findIndex(q => q.jobId === jobId);
      if (qIdx >= 0) this.queue.splice(qIdx, 1);
      this.persistToDisk();
    } else {
      this.activeAbort?.abort();
      job.stage = 'Cancellation requested';
      this.persistToDisk();
    }
    return job;
  }

  private async drainQueue(): Promise<void> {
    if (this.activeJobId !== null) return;
    const next = this.queue.shift();
    if (!next) return;

    const job = this.jobs.find(j => j.jobId === next.jobId);
    if (!job || job.status === 'CANCELLED') {
      setImmediate(() => {
        void this.drainQueue();
      });
      return;
    }

    this.activeJobId = job.jobId;
    const startedMs = performance.now();
    job.status = 'RUNNING';
    job.startedAtUtc = new Date().toISOString();
    job.progressPct = 5;
    job.stage = 'Initializing';
    this.persistToDisk();

    const abort = new AbortController();
    this.activeAbort = abort;
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      abort.abort();
    }, job.timeoutMs);

    const ctx: ResearchJobContext = {
      signal: abort.signal,
      updateProgress: (pct, stage) => {
        job.progressPct = Math.max(0, Math.min(100, Math.round(pct)));
        job.stage = stage;
        this.persistToDisk();
      },
      isCancelled: () => abort.signal.aborted,
    };

    try {
      // Yield a tick so HTTP caller receives 202 immediately before CPU-bound work begins
      await new Promise<void>(resolve => setImmediate(resolve));
      const outcome = await next.executor(ctx);
      clearTimeout(timer);
      job.elapsedMs = Number((performance.now() - startedMs).toFixed(1));
      job.finishedAtUtc = new Date().toISOString();

      if (timedOut) {
        job.status = 'TIMED_OUT';
        job.stage = 'Timed out';
        job.error = `Exceeded timeout budget of ${job.timeoutMs} ms`;
      } else if (abort.signal.aborted) {
        job.status = 'CANCELLED';
        job.stage = 'Cancelled';
        job.error = 'Cancelled by user request';
      } else {
        job.status = 'SUCCEEDED';
        job.progressPct = 100;
        job.stage = 'Completed';
        job.resultSummary = outcome.resultSummary;
        job.artifactPath = outcome.artifactPath ?? null;
      }
    } catch (err) {
      clearTimeout(timer);
      job.elapsedMs = Number((performance.now() - startedMs).toFixed(1));
      job.finishedAtUtc = new Date().toISOString();
      if (timedOut) {
        job.status = 'TIMED_OUT';
        job.error = `Exceeded timeout budget of ${job.timeoutMs} ms`;
      } else if (abort.signal.aborted) {
        job.status = 'CANCELLED';
        job.error = 'Cancelled by user request';
      } else {
        job.status = 'FAILED';
        job.error = err instanceof Error ? err.message : String(err);
      }
      job.stage = job.status;
    } finally {
      this.activeAbort = null;
      this.activeJobId = null;
      this.persistToDisk();
      setImmediate(() => {
        void this.drainQueue();
      });
    }
  }
}

export const defaultResearchJobManager = new ResearchJobManager();
