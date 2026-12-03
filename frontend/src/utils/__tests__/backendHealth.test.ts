import { describe, expect, it } from 'vitest';
import { isHealthResponseOk, readBackendConnected } from '../backendHealth';

describe('backendHealth', () => {
  it('treats missing or non-OK health responses as disconnected', () => {
    expect(isHealthResponseOk({ ok: true })).toBe(true);
    expect(isHealthResponseOk({ ok: false })).toBe(false);
    expect(isHealthResponseOk(null)).toBe(false);
    expect(isHealthResponseOk(undefined)).toBe(false);
  });

  it('transitions from connected -> disconnected -> connected cleanly across polls', async () => {
    const sequence: Array<() => Promise<{ ok?: boolean } | null>> = [
      async () => ({ ok: true }),
      async () => ({ ok: false }),
      async () => {
        throw new Error('ECONNREFUSED');
      },
      async () => null,
      async () => ({ ok: true }),
    ];
    const results: boolean[] = [];
    for (const step of sequence) {
      results.push(await readBackendConnected(() => step(), 1000));
    }
    expect(results).toEqual([true, false, false, false, true]);
  });
});
