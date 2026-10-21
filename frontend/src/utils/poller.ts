/**
 * Visibility-aware sequential poller (pure: all timers and visibility come from deps).
 *
 * - start() runs the task immediately (when the page is visible).
 * - The next run is scheduled only after the previous promise settles, so two
 *   runs never overlap even when the task outlasts the interval.
 * - While hidden nothing is scheduled; a timer that fires while hidden is skipped.
 * - Becoming visible runs the task once immediately (unless a run is in flight,
 *   whose settlement schedules the next one), then the interval resumes.
 */
export interface PollerDeps {
  setTimeout: (fn: () => void, ms: number) => unknown;
  clearTimeout: (h: unknown) => void;
  isHidden: () => boolean;
  /** Subscribe to visibility changes; returns an unsubscribe function. */
  onVisibilityChange: (cb: () => void) => () => void;
}

export function createPoller(
  task: () => Promise<void>,
  intervalMs: number,
  deps: PollerDeps,
): { start(): void; stop(): void } {
  let running = false;
  let inFlight = false;
  let timer: unknown = null;
  let unsubscribe: (() => void) | null = null;

  const clearTimer = () => {
    if (timer !== null) {
      deps.clearTimeout(timer);
      timer = null;
    }
  };

  const schedule = () => {
    clearTimer();
    if (!running || deps.isHidden()) return;
    timer = deps.setTimeout(() => {
      timer = null;
      run();
    }, intervalMs);
  };

  const run = () => {
    if (!running || inFlight || deps.isHidden()) return;
    inFlight = true;
    let pending: Promise<void>;
    try {
      pending = Promise.resolve(task());
    } catch (err) {
      pending = Promise.reject(err);
    }
    pending
      .catch(() => {
        // a failed run must not stop polling; the task reports its own errors
      })
      .finally(() => {
        inFlight = false;
        schedule();
      });
  };

  const onVisibility = () => {
    if (!running) return;
    if (deps.isHidden()) {
      clearTimer();
      return;
    }
    if (inFlight) return; // its settlement schedules the next run
    clearTimer();
    run();
  };

  return {
    start() {
      if (running) return;
      running = true;
      unsubscribe = deps.onVisibilityChange(onVisibility);
      run();
    },
    stop() {
      running = false;
      clearTimer();
      if (unsubscribe) {
        unsubscribe();
        unsubscribe = null;
      }
    },
  };
}
