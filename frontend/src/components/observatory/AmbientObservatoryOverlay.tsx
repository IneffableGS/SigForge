import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Minimize2,
  Pause,
  Play,
  SlidersHorizontal,
} from 'lucide-react';

import { useSigForge } from '../../context/SigForgeContext';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import { Tag } from '../ui/Tag';
import { SystemDataFlowTopologyPanel } from '../visualizations/SystemDataFlowTopologyPanel';
import { usePageVisible, useSystemReducedMotion } from '../visualizations/vizUtils';

const MarketObserver = React.lazy(() => import('../MarketObserver'));
const PitObservatoryView = React.lazy(() =>
  import('../research/PitObservatoryView').then(m => ({ default: m.PitObservatoryView })),
);
const ResearchEvidenceObservatoryPanel = React.lazy(() =>
  import('../research/ResearchEvidenceObservatoryPanel').then(m => ({
    default: m.ResearchEvidenceObservatoryPanel,
  })),
);
const PortfolioRiskObservatoryView = React.lazy(() =>
  import('../research/PortfolioRiskObservatoryView').then(m => ({
    default: m.PortfolioRiskObservatoryView,
  })),
);

export type AmbientSceneId = 'live_market' | 'topology' | 'pit' | 'evidence' | 'risk';

interface SceneConfig {
  id: AmbientSceneId;
  enabled: boolean;
}

const DEFAULT_SCENES: SceneConfig[] = [
  { id: 'topology', enabled: true },
  { id: 'live_market', enabled: true },
  { id: 'pit', enabled: true },
  { id: 'evidence', enabled: true },
  { id: 'risk', enabled: true },
];

export const AmbientObservatoryOverlay: React.FC<{
  open: boolean;
  initialScene?: AmbientSceneId;
  onClose: () => void;
}> = ({ open, initialScene = 'topology', onClose }) => {
  const { locale } = useI18n();
  const c = getObservatoryCopy(locale).ambient;
  const { backendConnected, safetyState } = useSigForge();
  const pageVisible = usePageVisible();
  const reducedMotion = useSystemReducedMotion();

  const [scenes, setScenes] = useState<SceneConfig[]>(DEFAULT_SCENES);
  const [activeScene, setActiveScene] = useState<AmbientSceneId>(initialScene);
  // Auto-cycle is strictly OFF by default per Phase 3 specification
  const [autoCycle, setAutoCycle] = useState<boolean>(false);
  const [pausedByUser, setPausedByUser] = useState<boolean>(false);
  const [intervalSec, setIntervalSec] = useState<number>(30);
  const [configOpen, setConfigOpen] = useState<boolean>(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) {
      setActiveScene(initialScene);
      setPausedByUser(false);
    }
  }, [open, initialScene]);

  const enabledScenes = useMemo(() => {
    const list = scenes.filter(s => s.enabled);
    return list.length > 0 ? list : [scenes[0]];
  }, [scenes]);

  const stepScene = useCallback(
    (delta: number) => {
      const idx = enabledScenes.findIndex(s => s.id === activeScene);
      const next = enabledScenes[(Math.max(0, idx) + delta + enabledScenes.length) % enabledScenes.length];
      if (next) setActiveScene(next.id);
    },
    [enabledScenes, activeScene],
  );

  // Keyboard navigation: Esc exit, Space pause/resume, Left/Right switch scene, A toggle auto-cycle
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === ' ') {
        e.preventDefault();
        setPausedByUser(p => !p);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        setPausedByUser(true);
        stepScene(1);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setPausedByUser(true);
        stepScene(-1);
      } else if (e.key.toLowerCase() === 'a') {
        e.preventDefault();
        setAutoCycle(v => !v);
        setPausedByUser(false);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose, stepScene]);

  // Opt-in rotation timer: pauses automatically on user interaction or hidden tab
  useEffect(() => {
    if (!open || !autoCycle || pausedByUser || !pageVisible || enabledScenes.length < 2) return;
    const id = window.setInterval(() => {
      stepScene(1);
    }, intervalSec * 1000);
    return () => window.clearInterval(id);
  }, [open, autoCycle, pausedByUser, pageVisible, intervalSec, enabledScenes.length, stepScene]);

  if (!open) return null;

  const sceneLabel = (id: AmbientSceneId) => {
    switch (id) {
      case 'live_market':
        return c.sceneLiveMarket;
      case 'topology':
        return c.sceneTopology;
      case 'pit':
        return c.scenePit;
      case 'evidence':
        return c.sceneEvidence;
      case 'risk':
        return c.sceneRisk;
    }
  };

  const isHistoricalScene = activeScene === 'pit' || activeScene === 'evidence' || activeScene === 'risk';
  const sceneModeTag = !pageVisible
    ? { label: c.statusPaused, tone: 'warn' as const }
    : pausedByUser
      ? { label: c.statusPaused, tone: 'warn' as const }
      : isHistoricalScene
        ? { label: c.statusReplay, tone: 'sim' as const }
        : backendConnected
          ? { label: c.statusLive, tone: 'up' as const }
          : { label: c.statusUnavailable, tone: 'warn' as const };

  const moveScene = (idx: number, dir: -1 | 1) => {
    const nextIdx = idx + dir;
    if (nextIdx < 0 || nextIdx >= scenes.length) return;
    setScenes(prev => {
      const arr = [...prev];
      const [item] = arr.splice(idx, 1);
      arr.splice(nextIdx, 0, item);
      return arr;
    });
  };

  const toggleSceneEnabled = (id: AmbientSceneId) => {
    setScenes(prev => {
      const enabledCount = prev.filter(s => s.enabled).length;
      return prev.map(s => {
        if (s.id !== id) return s;
        if (s.enabled && enabledCount <= 1) return s;
        return { ...s, enabled: !s.enabled };
      });
    });
  };

  return (
    <div
      ref={containerRef}
      role="dialog"
      aria-modal="true"
      aria-label={c.title}
      data-testid="ambient-observatory-overlay"
      className="fixed inset-0 z-50 bg-canvas flex flex-col overflow-hidden"
    >
      {/* Top Light-Grid Precision Instrument Control Strip */}
      <div className="border-b border-line bg-surface px-5 py-2.5 flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <span className="font-display text-[17px] font-semibold text-ink tracking-[-0.01em]">{c.title}</span>
          <Tag tone={sceneModeTag.tone} data-testid="ambient-mode-badge">
            {sceneModeTag.label}
          </Tag>
          <Tag tone="down">{c.statusFrozen}</Tag>
          <Tag tone={safetyState === 'NORMAL' ? 'up' : 'warn'}>{safetyState}</Tag>
          {reducedMotion && <Tag tone="neutral">{c.reducedMotionTag}</Tag>}
          {!pageVisible && <Tag tone="warn">{c.hiddenPaused}</Tag>}
          {pausedByUser && autoCycle && <Tag tone="warn">{c.pausedByUser}</Tag>}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={() => {
              setPausedByUser(true);
              stepScene(-1);
            }}
            aria-label={c.prevScene}
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            data-testid="ambient-pause-toggle"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={() => setPausedByUser(p => !p)}
          >
            {pausedByUser ? <Play className="h-3.5 w-3.5" aria-hidden="true" /> : <Pause className="h-3.5 w-3.5" aria-hidden="true" />}
            <span>{pausedByUser ? c.resumeAction : c.pauseAction}</span>
          </button>
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={() => {
              setPausedByUser(true);
              stepScene(1);
            }}
            aria-label={c.nextScene}
          >
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>

          <button
            type="button"
            data-testid="ambient-autocycle-toggle"
            onClick={() => {
              setAutoCycle(v => !v);
              setPausedByUser(false);
            }}
            className={`sf-btn sf-btn-sm ${autoCycle ? 'sf-btn-action' : 'sf-btn-secondary'}`}
          >
            {autoCycle ? `${c.autoCycleOn} (${intervalSec}s)` : c.autoCycleOff}
          </button>

          {autoCycle && (
            <select
              aria-label={c.intervalLabel}
              className="sf-input text-xs py-1 font-code"
              value={intervalSec}
              onChange={e => setIntervalSec(Number(e.target.value))}
            >
              <option value={20}>20s</option>
              <option value={30}>30s</option>
              <option value={60}>60s</option>
              <option value={90}>90s</option>
            </select>
          )}

          <button
            type="button"
            data-testid="ambient-config-toggle"
            className={`sf-btn sf-btn-sm ${configOpen ? 'sf-btn-action' : 'sf-btn-secondary'}`}
            onClick={() => setConfigOpen(o => !o)}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{c.configureBtn}</span>
          </button>

          <button
            type="button"
            data-testid="ambient-exit-btn"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={onClose}
          >
            <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{c.exit}</span>
          </button>
        </div>
      </div>

      {/* Scene Tab Bar + Optional Scene Order Drawer */}
      <div className="border-b border-line bg-canvas px-5 py-1.5 flex flex-wrap items-center justify-between gap-2 shrink-0 text-xs">
        <div className="flex flex-wrap items-center gap-1" role="tablist">
          {enabledScenes.map(sc => (
            <button
              key={sc.id}
              type="button"
              role="tab"
              aria-selected={activeScene === sc.id}
              data-testid={`ambient-scene-${sc.id}`}
              onClick={() => {
                setPausedByUser(true);
                setActiveScene(sc.id);
              }}
              className={`px-3 py-1 border cursor-pointer font-medium ${
                activeScene === sc.id
                  ? 'bg-tide-soft text-tide border-tide-border'
                  : 'border-transparent text-ink-3 hover:text-ink hover:bg-hover'
              }`}
            >
              {sceneLabel(sc.id)}
            </button>
          ))}
        </div>
        <span className="font-code text-[11px] text-ink-4 hidden lg:inline">{c.shortcutsHint}</span>
      </div>

      {configOpen && (
        <div className="border-b border-line bg-surface px-5 py-3 shrink-0" data-testid="ambient-config-drawer">
          <div className="text-xs font-semibold text-ink mb-2">{c.configureTitle}</div>
          <div className="flex flex-wrap gap-2">
            {scenes.map((sc, idx) => (
              <div key={sc.id} className="flex items-center gap-1.5 border border-line bg-canvas px-2.5 py-1 text-xs">
                <input
                  type="checkbox"
                  checked={sc.enabled}
                  onChange={() => toggleSceneEnabled(sc.id)}
                  aria-label={sceneLabel(sc.id)}
                />
                <span className="font-medium text-ink">{sceneLabel(sc.id)}</span>
                <button
                  type="button"
                  disabled={idx === 0}
                  onClick={() => moveScene(idx, -1)}
                  className="p-0.5 text-ink-3 hover:text-ink disabled:opacity-30 cursor-pointer"
                  aria-label={c.moveUp}
                >
                  <ArrowUp className="h-3 w-3" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  disabled={idx === scenes.length - 1}
                  onClick={() => moveScene(idx, 1)}
                  className="p-0.5 text-ink-3 hover:text-ink disabled:opacity-30 cursor-pointer"
                  aria-label={c.moveDown}
                >
                  <ArrowDown className="h-3 w-3" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Main Observatory Canvas Area — pauses auto-cycle on pointer interaction */}
      <div
        className="flex-1 overflow-y-auto px-5 py-4"
        onPointerDown={() => {
          if (autoCycle && !pausedByUser) setPausedByUser(true);
        }}
      >
        <div className="mx-auto max-w-[1640px]">
          <React.Suspense fallback={<div className="py-12 text-center text-xs text-ink-4">Loading observatory…</div>}>
            {activeScene === 'topology' && <SystemDataFlowTopologyPanel />}
            {activeScene === 'live_market' && <MarketObserver />}
            {activeScene === 'pit' && <PitObservatoryView />}
            {activeScene === 'evidence' && <ResearchEvidenceObservatoryPanel />}
            {activeScene === 'risk' && <PortfolioRiskObservatoryView />}
          </React.Suspense>
        </div>
      </div>
    </div>
  );
};
