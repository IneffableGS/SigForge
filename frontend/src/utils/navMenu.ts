// Primary workbench navigation hierarchy and anti-flicker hover-dropdown state machine.
import type { MessageKey } from '../i18n';
import type { Workbench } from './routes';

export interface NavSubSpec {
  id: string;
  labelKey: MessageKey;
}

export interface NavWorkbenchSpec {
  id: Workbench;
  labelKey: MessageKey;
  subs: readonly NavSubSpec[];
}

export const NAV_WORKBENCHES: readonly NavWorkbenchSpec[] = [
  { id: 'workflow', labelKey: 'header.nav.workflow', subs: [] },
  {
    id: 'trading',
    labelKey: 'header.nav.trading',
    subs: [
      { id: 'cockpit', labelKey: 'app.trading.cockpit' },
      { id: 'council', labelKey: 'app.trading.council' },
      { id: 'execution', labelKey: 'app.trading.execution' },
    ],
  },
  {
    id: 'research',
    labelKey: 'header.nav.research',
    subs: [
      { id: 'overview', labelKey: 'app.research.overview' },
      { id: 'factors', labelKey: 'app.research.factors' },
      { id: 'discovery', labelKey: 'app.research.discovery' },
      { id: 'validation', labelKey: 'app.research.validation' },
      { id: 'evidence', labelKey: 'app.research.evidence' },
      { id: 'literature', labelKey: 'app.research.literature' },
    ],
  },
  {
    id: 'models',
    labelKey: 'header.nav.models',
    subs: [
      { id: 'experiments', labelKey: 'app.models.experiments' },
      { id: 'backtests', labelKey: 'app.models.backtests' },
      { id: 'strategies', labelKey: 'app.models.strategies' },
      { id: 'runs', labelKey: 'app.models.runs' },
      { id: 'attribution', labelKey: 'app.models.attribution' },
      { id: 'channels', labelKey: 'app.models.channels' },
    ],
  },
  {
    id: 'governance',
    labelKey: 'header.nav.governance',
    subs: [
      { id: 'audit', labelKey: 'app.governance.audit' },
      { id: 'alerts', labelKey: 'app.governance.alerts' },
    ],
  },
  { id: 'data-layers', labelKey: 'header.nav.dataLayers', subs: [] },
  { id: 'settings', labelKey: 'header.nav.settings', subs: [] },
];

/** Hover delays chosen to prevent flicker while sweeping across buttons or bridging into the dropdown panel. */
export const HOVER_OPEN_DELAY_MS = 85;
export const HOVER_SWITCH_DELAY_MS = 35;
export const HOVER_CLOSE_DELAY_MS = 180;
export const DROPDOWN_ESTIMATED_WIDTH = 228;

export function isWorkbenchActive(tabId: Workbench, activeTab: string): boolean {
  return (
    activeTab === tabId ||
    (tabId === 'trading' && (activeTab === 'overview' || activeTab === 'council' || activeTab === 'execution')) ||
    (tabId === 'research' && activeTab === 'scorecard') ||
    (tabId === 'governance' && activeTab === 'audit')
  );
}

export function isSubPageActive(
  tabId: Workbench,
  subId: string,
  activeTab: string,
  activeSub?: string | null,
): boolean {
  return isWorkbenchActive(tabId, activeTab) && activeSub === subId;
}

/** Clamp dropdown horizontal offset inside the navigation container so right-edge tabs never clip off-screen. */
export function clampMenuLeft(
  triggerLeft: number,
  menuWidth: number,
  containerWidth: number,
  edgePad: number = 4,
): number {
  if (containerWidth <= 0) return Math.max(0, triggerLeft);
  const maxLeft = Math.max(edgePad, containerWidth - menuWidth - edgePad);
  return Math.round(Math.min(Math.max(edgePad, triggerLeft), maxLeft));
}

export interface HoverIntentScheduler {
  onEnterTab: (tabId: Workbench, hasSubs: boolean, currentlyOpen: boolean) => void;
  onEnterPanel: () => void;
  onLeave: () => void;
  closeNow: () => void;
  dispose: () => void;
}

/**
 * Pure timer controller separating hover open/switch/close orchestration from React DOM state.
 * - Entering a tab with submenus opens after `HOVER_OPEN_DELAY_MS` (or `HOVER_SWITCH_DELAY_MS` if another tab is open).
 * - Entering a tab with no submenus schedules close so the previous submenu doesn't stay orphaned.
 * - Entering the dropdown panel cancels pending closure cleanly (preventing gap flicker).
 */
export function createHoverIntentScheduler(
  setOpenTab: (tabId: Workbench | null) => void,
  timers: Pick<typeof globalThis, 'setTimeout' | 'clearTimeout'> = globalThis,
): HoverIntentScheduler {
  let openTimer: ReturnType<typeof setTimeout> | null = null;
  let closeTimer: ReturnType<typeof setTimeout> | null = null;

  const clearOpen = () => {
    if (openTimer !== null) {
      timers.clearTimeout(openTimer);
      openTimer = null;
    }
  };
  const clearClose = () => {
    if (closeTimer !== null) {
      timers.clearTimeout(closeTimer);
      closeTimer = null;
    }
  };

  const scheduleClose = (delay: number) => {
    clearOpen();
    clearClose();
    closeTimer = timers.setTimeout(() => {
      closeTimer = null;
      setOpenTab(null);
    }, delay);
  };

  return {
    onEnterTab(tabId, hasSubs, currentlyOpen) {
      clearClose();
      clearOpen();
      if (!hasSubs) {
        if (currentlyOpen) scheduleClose(110);
        return;
      }
      const delay = currentlyOpen ? HOVER_SWITCH_DELAY_MS : HOVER_OPEN_DELAY_MS;
      openTimer = timers.setTimeout(() => {
        openTimer = null;
        setOpenTab(tabId);
      }, delay);
    },
    onEnterPanel() {
      clearClose();
      clearOpen();
    },
    onLeave() {
      scheduleClose(HOVER_CLOSE_DELAY_MS);
    },
    closeNow() {
      clearOpen();
      clearClose();
      setOpenTab(null);
    },
    dispose() {
      clearOpen();
      clearClose();
    },
  };
}
