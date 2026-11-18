import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  NAV_WORKBENCHES,
  HOVER_CLOSE_DELAY_MS,
  HOVER_OPEN_DELAY_MS,
  HOVER_SWITCH_DELAY_MS,
  clampMenuLeft,
  createHoverIntentScheduler,
  isSubPageActive,
  isWorkbenchActive,
} from '../navMenu';
import { SUBS } from '../routes';

describe('navigation hierarchy parity', () => {
  it('matches SUBS in routes.ts for every workbench', () => {
    for (const entry of NAV_WORKBENCHES) {
      expect(entry.subs.map(s => s.id)).toEqual([...SUBS[entry.id]]);
    }
  });

  it('recognizes active top-level and second-level routes including legacy aliases', () => {
    expect(isWorkbenchActive('trading', 'trading')).toBe(true);
    expect(isWorkbenchActive('trading', 'council')).toBe(true);
    expect(isWorkbenchActive('research', 'research')).toBe(true);
    expect(isSubPageActive('research', 'validation', 'research', 'validation')).toBe(true);
    expect(isSubPageActive('research', 'factors', 'research', 'validation')).toBe(false);
    expect(isSubPageActive('models', 'backtests', 'models', 'backtests')).toBe(true);
  });
});

describe('clampMenuLeft', () => {
  it('keeps popovers inside the container viewport bounds', () => {
    expect(clampMenuLeft(-10, 220, 1000)).toBe(4);
    expect(clampMenuLeft(300, 220, 1000)).toBe(300);
    expect(clampMenuLeft(900, 220, 1000)).toBe(776);
  });
});

describe('hover intent scheduler', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('prevents flicker during brief pointer pass-through and closes after exit grace', () => {
    let current: string | null = null;
    const scheduler = createHoverIntentScheduler(tab => {
      current = tab;
    });

    // Quick sweep: leave before HOVER_OPEN_DELAY_MS elapses -> stays closed
    scheduler.onEnterTab('research', true, false);
    vi.advanceTimersByTime(HOVER_OPEN_DELAY_MS - 10);
    scheduler.onLeave();
    vi.advanceTimersByTime(500);
    expect(current).toBeNull();

    // Dwell on tab -> opens after HOVER_OPEN_DELAY_MS
    scheduler.onEnterTab('research', true, false);
    vi.advanceTimersByTime(HOVER_OPEN_DELAY_MS);
    expect(current).toBe('research');

    // Cross gap from button to menu card: leave then enter panel before HOVER_CLOSE_DELAY_MS
    scheduler.onLeave();
    vi.advanceTimersByTime(HOVER_CLOSE_DELAY_MS - 30);
    scheduler.onEnterPanel();
    vi.advanceTimersByTime(500);
    expect(current).toBe('research'); // stayed open without flicker

    // Horizontal switch across bar while open: fast switch delay
    scheduler.onEnterTab('models', true, true);
    vi.advanceTimersByTime(HOVER_SWITCH_DELAY_MS);
    expect(current).toBe('models');

    // Hovering a workbench without subpages closes an open menu after a short grace delay
    scheduler.onEnterTab('workflow', false, true);
    vi.advanceTimersByTime(109);
    expect(current).toBe('models');
    vi.advanceTimersByTime(1);
    expect(current).toBeNull();

    // Moving completely outside closes smoothly after HOVER_CLOSE_DELAY_MS
    scheduler.onEnterTab('models', true, false);
    vi.advanceTimersByTime(HOVER_OPEN_DELAY_MS);
    expect(current).toBe('models');
    scheduler.onLeave();
    vi.advanceTimersByTime(HOVER_CLOSE_DELAY_MS - 1);
    expect(current).toBe('models');
    vi.advanceTimersByTime(1);
    expect(current).toBeNull();

    // Immediate closure (e.g. Escape / item click / outside tap) resets state at once
    scheduler.onEnterTab('trading', true, false);
    vi.advanceTimersByTime(HOVER_OPEN_DELAY_MS);
    expect(current).toBe('trading');
    scheduler.closeNow();
    expect(current).toBeNull();

    scheduler.dispose();
  });
});
