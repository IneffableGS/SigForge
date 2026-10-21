import { apiFetch } from './api';

/** Mirrors src/sigforge/api/bridge_jobs.py (datetimes are ISO strings). */
export interface JobRecord {
  job_id: string;
  kind: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface JobEvent {
  seq: number;
  at: string;
  data: Record<string, unknown>;
}

export const POLL_INTERVAL_MS = 1000;
export const POLL_MAX_DURATION_MS = 600000;
export const MAX_CONSECUTIVE_404 = 3;
export const MAX_NETWORK_RETRIES = 5;
const BACKOFF_BASE_MS = 1000;

function detailOf(body: unknown, fallback: string): string {
  const d = (body as { detail?: unknown } | null)?.detail;
  if (typeof d === 'string') return d;
  if (d !== undefined && d !== null) {
    try {
      return JSON.stringify(d);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

/** Submit a background job. Only known kinds have a (literal) route. */
export async function submitJob(
  kind: string,
  body: object,
): Promise<{ ok: true; job: JobRecord } | { ok: false; status: number; detail: string }> {
  if (kind !== 'universe-scan') return { ok: false, status: 0, detail: `UNKNOWN_JOB_KIND: ${kind}` };
  let res: Response;
  try {
    res = await apiFetch('/api/jobs/universe-scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (e) {
    return { ok: false, status: 0, detail: e instanceof Error ? e.message : 'NETWORK_ERROR' };
  }
  let json: unknown = null;
  try {
    json = await res.json();
  } catch {
    json = null;
  }
  if (!res.ok) return { ok: false, status: res.status, detail: detailOf(json, res.statusText || `HTTP_${res.status}`) };
  const job = (json as { job?: JobRecord } | null)?.job;
  if (!job) return { ok: false, status: res.status, detail: 'MALFORMED_RESPONSE' };
  return { ok: true, job };
}

export interface PollOptions {
  onEvents?: (e: JobEvent[]) => void;
  intervalMs?: number;
  maxDurationMs?: number;
  fetchFn?: typeof apiFetch;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
}

export interface PollOutcome {
  status: 'completed' | 'failed' | 'lost' | 'timeout' | 'network_error';
  job?: JobRecord;
  error?: string;
}

/** Poll a job until it finishes. Never reports a non-completed outcome as completed. */
export async function pollJob(jobId: string, opts: PollOptions = {}): Promise<PollOutcome> {
  const intervalMs = opts.intervalMs ?? POLL_INTERVAL_MS;
  const maxDurationMs = opts.maxDurationMs ?? POLL_MAX_DURATION_MS;
  const fetchFn = opts.fetchFn;
  const sleep = opts.sleep ?? ((ms: number) => new Promise<void>(r => setTimeout(r, ms)));
  const now = opts.now ?? (() => Date.now());

  const start = now();
  let offset = 0;
  let notFound = 0;
  let netErrors = 0;
  let lastError = 'NETWORK_ERROR';

  for (;;) {
    if (now() - start > maxDurationMs) return { status: 'timeout', error: 'POLL_TIMEOUT' };

    let res: Response | null = null;
    try {
      // Literal apiFetch template stays visible to the route contract guard; fetchFn is a test seam.
      res = fetchFn
        ? await fetchFn(`/api/jobs/${encodeURIComponent(jobId)}?offset=${offset}`)
        : await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}?offset=${offset}`);
    } catch (e) {
      lastError = e instanceof Error ? e.message : 'NETWORK_ERROR';
    }

    if (res && res.status === 404) {
      notFound += 1;
      netErrors = 0;
      if (notFound >= MAX_CONSECUTIVE_404) return { status: 'lost', error: 'JOB_NOT_FOUND' };
      await sleep(intervalMs);
      continue;
    }

    if (res && res.ok) {
      let body: { job?: JobRecord; events?: JobEvent[]; next_offset?: number } | null = null;
      try {
        body = await res.json();
      } catch {
        body = null;
      }
      if (body && body.job) {
        notFound = 0;
        netErrors = 0;
        if (body.events && body.events.length > 0) opts.onEvents?.(body.events);
        if (typeof body.next_offset === 'number') offset = body.next_offset;
        const job = body.job;
        if (job.status === 'completed') return { status: 'completed', job };
        if (job.status === 'failed') return { status: 'failed', job, error: job.error ?? 'JOB_FAILED' };
        await sleep(intervalMs);
        continue;
      }
      lastError = 'MALFORMED_RESPONSE';
    } else if (res) {
      lastError = `HTTP_${res.status}`;
    }

    netErrors += 1;
    if (netErrors > MAX_NETWORK_RETRIES) return { status: 'network_error', error: lastError };
    await sleep(BACKOFF_BASE_MS * 2 ** (netErrors - 1));
  }
}
