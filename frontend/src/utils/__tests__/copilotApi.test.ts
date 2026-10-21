import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  startSession,
  getSession,
  confirm,
  listSkills,
  rememberSessionId,
  lastSessionId,
} from '../copilotApi';

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('copilotApi', () => {
  it('returns ok data on 200', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { skills: [{ name: 'a', description: 'b' }] }));
    vi.stubGlobal('fetch', fetchMock);
    const r = await listSkills();
    expect(r).toEqual({ ok: true, data: { skills: [{ name: 'a', description: 'b' }] } });
    expect(fetchMock.mock.calls[0][0]).toBe('/api/copilot/skills');
  });

  it('startSession posts message and skill', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { session_id: 'x' }));
    vi.stubGlobal('fetch', fetchMock);
    await startSession('hi', 'factor-research');
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/copilot/sessions');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual({ message: 'hi', skill: 'factor-research' });
  });

  it('getSession and confirm hit the right URLs', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { session_id: 'x' }));
    vi.stubGlobal('fetch', fetchMock);
    await getSession('abc');
    expect(fetchMock.mock.calls[0][0]).toBe('/api/copilot/sessions/abc');
    await confirm('abc', 'cid', true, 'alice');
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe('/api/copilot/sessions/abc/confirm');
    expect(JSON.parse(init.body)).toEqual({ confirmation_id: 'cid', approve: true, operator: 'alice' });
  });

  it('maps an error status and detail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(409, { detail: 'CONFIRMATION_MISMATCH' })));
    const r = await confirm('abc', 'cid', false, 'alice');
    expect(r).toEqual({ ok: false, status: 409, detail: 'CONFIRMATION_MISMATCH' });
  });

  it('maps a network throw to status 0', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network down')));
    const r = await getSession('abc');
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.status).toBe(0);
  });

  it('rememberSessionId and lastSessionId survive a throwing localStorage', () => {
    const throwing = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    };
    vi.stubGlobal('localStorage', throwing);
    expect(() => rememberSessionId('abc')).not.toThrow();
    expect(lastSessionId()).toBeNull();
  });

  it('round-trips the session id through localStorage', () => {
    const store = new Map<string, string>();
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
    });
    rememberSessionId('abc');
    expect(lastSessionId()).toBe('abc');
  });
});
