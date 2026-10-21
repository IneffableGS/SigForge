import { useEffect } from 'react';
import { createPoller, type PollerDeps } from '../utils/poller';

const browserDeps: PollerDeps = {
  setTimeout: (fn, ms) => window.setTimeout(fn, ms),
  clearTimeout: h => window.clearTimeout(h as number),
  isHidden: () => document.visibilityState === 'hidden',
  onVisibilityChange: cb => {
    document.addEventListener('visibilitychange', cb);
    return () => document.removeEventListener('visibilitychange', cb);
  },
};

/**
 * Poll `task` every `intervalMs` while the tab is visible: sequential (no overlapping
 * runs), paused while hidden, one immediate run on becoming visible. Restarts (with an
 * immediate run) whenever `task` identity or `intervalMs` changes.
 */
export function usePolling(task: () => Promise<void>, intervalMs: number): void {
  useEffect(() => {
    const poller = createPoller(task, intervalMs, browserDeps);
    poller.start();
    return () => poller.stop();
  }, [task, intervalMs]);
}
