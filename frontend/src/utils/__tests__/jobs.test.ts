import { describe, it, expect } from 'vitest';
import { pollJob, type JobRecord } from '../jobs';

function job(status: JobRecord['status'], extra: Partial<JobRecord> = {}): JobRecord {
  return { job_id: 'j1', kind: 'universe-scan', status, result: null, error: null, ...extra };
}
function resp(status: number, body: unknown): Response {
  return { ok: status >= 200 && status < 300, status, statusText: '', json: async () => body } as Response;
}
type Step = Response | Error;

function harness(steps: Step[], clock?: () => number) {
  const urls: string[] = [];
  const sleeps: number[] = [];
  let i = 0;
  const fetchFn = (async (input: RequestInfo | URL) => {
    urls.push(String(input));
    const s = steps[Math.min(i++, steps.length - 1)];
    if (s instanceof Error) throw s;
    return s;
  }) as unknown as typeof import('../api').apiFetch;
  const sleep = async (ms: number) => {
    sleeps.push(ms);
  };
  return { urls, sleeps, opts: { fetchFn, sleep, now: clock ?? (() => 0) } };
}

describe('pollJob', () => {
  it('completes after two polls, delivering events in order and advancing offset', async () => {
    const h = harness([
      resp(200, { job: job('running'), events: [{ seq: 0, at: 'a', data: { done: 1 } }], next_offset: 1 }),
      resp(200, { job: job('completed', { result: { success: true } }), events: [{ seq: 1, at: 'b', data: { done: 2 } }], next_offset: 2 }),
    ]);
    const seen: number[] = [];
    const out = await pollJob('j1', { ...h.opts, onEvents: e => e.forEach(x => seen.push(x.seq)) });
    expect(out.status).toBe('completed');
    expect(out.job?.result).toEqual({ success: true });
    expect(seen).toEqual([0, 1]);
    expect(h.urls[0]).toContain('offset=0');
    expect(h.urls[1]).toContain('offset=1');
  });

  it('reports failed job with its error', async () => {
    const h = harness([resp(200, { job: job('failed', { error: 'ScanInProgress: x' }), events: [], next_offset: 0 })]);
    const out = await pollJob('j1', h.opts);
    expect(out.status).toBe('failed');
    expect(out.error).toBe('ScanInProgress: x');
  });

  it('3 consecutive 404 -> lost', async () => {
    const h = harness([resp(404, { detail: 'JOB_NOT_FOUND' })]);
    const out = await pollJob('j1', h.opts);
    expect(out.status).toBe('lost');
    expect(h.urls.length).toBe(3);
  });

  it('2 network errors then success -> completed, with exponential backoff', async () => {
    const h = harness([
      new Error('boom'),
      new Error('boom'),
      resp(200, { job: job('completed', { result: {} }), events: [], next_offset: 0 }),
    ]);
    const out = await pollJob('j1', h.opts);
    expect(out.status).toBe('completed');
    expect(h.sleeps).toEqual([1000, 2000]);
  });

  it('6 network errors -> network_error', async () => {
    const h = harness([new Error('down')]);
    const out = await pollJob('j1', h.opts);
    expect(out.status).toBe('network_error');
    expect(h.urls.length).toBe(6);
  });

  it('elapsed beyond max -> timeout', async () => {
    let t = 0;
    const h = harness([resp(200, { job: job('running'), events: [], next_offset: 0 })], () => (t += 400000));
    const out = await pollJob('j1', { ...h.opts, maxDurationMs: 600000 });
    expect(out.status).toBe('timeout');
  });
});
