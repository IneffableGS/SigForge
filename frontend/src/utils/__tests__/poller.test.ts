import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { createPoller, type PollerDeps } from '../poller';

interface FakeEnv {
  deps: PollerDeps;
  setHidden: (h: boolean) => void;
  fireVisibility: () => void;
  subscribers: () => number;
}

function fakeEnv(): FakeEnv {
  let hidden = false;
  const callbacks = new Set<() => void>();
  const deps: PollerDeps = {
    setTimeout: (fn, ms) => setTimeout(fn, ms),
    clearTimeout: h => clearTimeout(h as ReturnType<typeof setTimeout>),
    isHidden: () => hidden,
    onVisibilityChange: cb => {
      callbacks.add(cb);
      return () => {
        callbacks.delete(cb);
      };
    },
  };
  return {
    deps,
    setHidden: h => {
      hidden = h;
    },
    fireVisibility: () => {
      callbacks.forEach(cb => cb());
    },
    subscribers: () => callbacks.size,
  };
}

/** Advance fake time and let settled task promises run their continuations. */
async function advance(ms: number): Promise<void> {
  await vi.advanceTimersByTimeAsync(ms);
}

describe('createPoller', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('runs immediately on start and again after the interval', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => Promise.resolve());
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(0);
    expect(task).toHaveBeenCalledTimes(1);

    await advance(4999);
    expect(task).toHaveBeenCalledTimes(1);
    await advance(1);
    expect(task).toHaveBeenCalledTimes(2);

    poller.stop();
  });

  it('never runs two invocations concurrently when the task outlasts the interval', async () => {
    const env = fakeEnv();
    let inFlight = 0;
    let maxInFlight = 0;
    const task = vi.fn(
      () =>
        new Promise<void>(resolve => {
          inFlight++;
          maxInFlight = Math.max(maxInFlight, inFlight);
          setTimeout(() => {
            inFlight--;
            resolve();
          }, 8000);
        }),
    );
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(60_000);

    expect(maxInFlight).toBe(1);
    // Each cycle is 8000 ms of work followed by a 5000 ms wait: starts at 0, 13000, 26000, 39000, 52000.
    expect(task).toHaveBeenCalledTimes(5);

    poller.stop();
  });

  it('pauses while hidden and runs exactly once immediately when visible again', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => Promise.resolve());
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(0);
    expect(task).toHaveBeenCalledTimes(1);

    env.setHidden(true);
    env.fireVisibility();
    await advance(60_000);
    expect(task).toHaveBeenCalledTimes(1);

    env.setHidden(false);
    env.fireVisibility();
    await advance(0);
    expect(task).toHaveBeenCalledTimes(2);

    await advance(4999);
    expect(task).toHaveBeenCalledTimes(2);
    await advance(1);
    expect(task).toHaveBeenCalledTimes(3);

    poller.stop();
  });

  it('skips a timer that fires while hidden even without a visibility event', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => Promise.resolve());
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(0);
    env.setHidden(true);
    await advance(60_000);
    expect(task).toHaveBeenCalledTimes(1);

    env.setHidden(false);
    env.fireVisibility();
    await advance(0);
    expect(task).toHaveBeenCalledTimes(2);

    poller.stop();
  });

  it('does not start a second run when becoming visible while a run is pending', async () => {
    const env = fakeEnv();
    let inFlight = 0;
    let maxInFlight = 0;
    const task = vi.fn(
      () =>
        new Promise<void>(resolve => {
          inFlight++;
          maxInFlight = Math.max(maxInFlight, inFlight);
          setTimeout(() => {
            inFlight--;
            resolve();
          }, 3000);
        }),
    );
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    env.setHidden(true);
    env.fireVisibility();
    env.setHidden(false);
    env.fireVisibility();
    await advance(1000);
    expect(task).toHaveBeenCalledTimes(1);
    expect(maxInFlight).toBe(1);

    poller.stop();
  });

  it('keeps polling after the task rejects', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => Promise.reject(new Error('boom')));
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(10_000);
    expect(task).toHaveBeenCalledTimes(3);

    poller.stop();
  });

  it('stop() prevents further calls and unsubscribes from visibility changes', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => Promise.resolve());
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(0);
    expect(env.subscribers()).toBe(1);

    poller.stop();
    expect(env.subscribers()).toBe(0);

    await advance(60_000);
    env.fireVisibility();
    await advance(0);
    expect(task).toHaveBeenCalledTimes(1);
  });

  it('stop() during an in-flight run schedules nothing after it settles', async () => {
    const env = fakeEnv();
    const task = vi.fn(() => new Promise<void>(resolve => setTimeout(resolve, 2000)));
    const poller = createPoller(task, 5000, env.deps);

    poller.start();
    await advance(500);
    poller.stop();
    await advance(60_000);
    expect(task).toHaveBeenCalledTimes(1);
  });
});
