import { afterEach, describe, it, expect, vi } from 'vitest';
import { readKillSwitchStatus, mapSafetyStatus, type KillSwitchStatus } from '../safety';

const STATUS: KillSwitchStatus = {
  state: 'normal',
  kill_switch: false,
  kill_armed: false,
  opens_allowed: true,
  promotion_locked: false,
  last_reason: '',
  last_source: '',
};

function jsonResponse(body: string, status = 200): Response {
  return new Response(body, { status, headers: { 'Content-Type': 'application/json' } });
}

describe('readKillSwitchStatus', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('returns the parsed status for an OK JSON response', async () => {
    const result = await readKillSwitchStatus(async () => jsonResponse(JSON.stringify(STATUS)), 8000);
    expect(result).toEqual(STATUS);
    expect(mapSafetyStatus(result)).toBe('NORMAL');
  });

  it('passes an AbortSignal to the fetcher', async () => {
    let seen: AbortSignal | null = null;
    await readKillSwitchStatus(async signal => {
      seen = signal;
      return jsonResponse(JSON.stringify(STATUS));
    }, 8000);
    expect(seen).toBeInstanceOf(AbortSignal);
  });

  it('returns null for a non-OK response', async () => {
    const result = await readKillSwitchStatus(async () => jsonResponse(JSON.stringify(STATUS), 503), 8000);
    expect(result).toBeNull();
    expect(mapSafetyStatus(result)).toBe('UNKNOWN');
  });

  it('returns null when the fetch rejects', async () => {
    const result = await readKillSwitchStatus(() => Promise.reject(new TypeError('network down')), 8000);
    expect(result).toBeNull();
  });

  it('returns null for an invalid JSON body', async () => {
    const result = await readKillSwitchStatus(async () => jsonResponse('not json{'), 8000);
    expect(result).toBeNull();
  });

  it('returns null for a JSON body that is not an object', async () => {
    const result = await readKillSwitchStatus(async () => jsonResponse('null'), 8000);
    expect(result).toBeNull();
  });

  it('returns null after the timeout when the fetch never resolves, and aborts it', async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | null = null;
    const pending = readKillSwitchStatus(s => {
      signal = s;
      return new Promise<Response>(() => {
        /* never settles, even on abort */
      });
    }, 8000);
    let settled = false;
    let value: KillSwitchStatus | null | undefined;
    pending.then(v => {
      settled = true;
      value = v;
    });

    await vi.advanceTimersByTimeAsync(7999);
    expect(settled).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    expect(settled).toBe(true);
    expect(value).toBeNull();
    expect(signal!.aborted).toBe(true);
  });

  it('returns null after the timeout when the body never finishes', async () => {
    vi.useFakeTimers();
    const pending = readKillSwitchStatus(async () => {
      return { ok: true, status: 200, json: () => new Promise(() => {}) } as unknown as Response;
    }, 8000);
    await vi.advanceTimersByTimeAsync(8000);
    await expect(pending).resolves.toBeNull();
  });
});
