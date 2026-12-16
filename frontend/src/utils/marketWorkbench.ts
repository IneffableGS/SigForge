import type { MarketSymbol } from '../types';
import { translateIn, type Locale } from '../i18n';

export type WorkbenchViewId =
  | 'price_book'
  | 'screener'
  | 'network'
  | 'regime'
  | 'probability'
  | 'derivatives';

export type ChartSplitLayout = 'split_v' | 'split_h' | 'candles' | 'l2';

export interface WorkbenchPreferences {
  view: WorkbenchViewId;
  watchlistOpen: boolean;
  chartLayout: ChartSplitLayout;
  favorites: string[];
  universeFilter: 'ALL' | 'FULL_QUANT' | 'TIER_5' | 'TIER_4' | 'EXTREME_FUNDING' | 'ANOMALY' | 'FAVORITES';
}

export interface ResearchHandoffPayload {
  ts: number;
  originView: WorkbenchViewId;
  targetRoute: '#/research/validation' | '#/research/discovery' | '#/research/factors' | '#/models/backtests';
  symbol: string;
  secondarySymbol?: string;
  interval?: string;
  reason: string;
  metrics?: Record<string, string | number | null>;
  mode: 'READ_ONLY_OBSERVATION_HANDOFF';
}

const PREFS_KEY = 'sigforge.miw.prefs.v1';
const HANDOFF_KEY = 'sigforge.research.handoff.v1';

export const DEFAULT_WORKBENCH_PREFS: WorkbenchPreferences = {
  view: 'price_book',
  watchlistOpen: true,
  chartLayout: 'split_v',
  favorites: ['BTC/USDT', 'ETH/USDT', 'SOL/USDT'],
  universeFilter: 'ALL',
};

const VALID_VIEWS = new Set<WorkbenchViewId>([
  'price_book',
  'screener',
  'network',
  'regime',
  'probability',
  'derivatives',
]);

const VALID_LAYOUTS = new Set<ChartSplitLayout>(['split_v', 'split_h', 'candles', 'l2']);

export function toUiSymbol(cleanOrUi: string): MarketSymbol {
  const s = cleanOrUi.trim().toUpperCase();
  if (s.includes('/')) return s as MarketSymbol;
  if (s.endsWith('USDT') && s.length > 4) return `${s.slice(0, -4)}/USDT` as MarketSymbol;
  return s as MarketSymbol;
}

export function toCleanSymbol(cleanOrUi: string): string {
  return cleanOrUi.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
}

export function loadWorkbenchPreferences(): WorkbenchPreferences {
  try {
    if (typeof localStorage === 'undefined') return DEFAULT_WORKBENCH_PREFS;
    const raw = localStorage.getItem(PREFS_KEY);
    if (!raw) return DEFAULT_WORKBENCH_PREFS;
    const parsed = JSON.parse(raw) as Partial<WorkbenchPreferences>;
    return {
      view: parsed.view && VALID_VIEWS.has(parsed.view) ? parsed.view : DEFAULT_WORKBENCH_PREFS.view,
      watchlistOpen: typeof parsed.watchlistOpen === 'boolean' ? parsed.watchlistOpen : DEFAULT_WORKBENCH_PREFS.watchlistOpen,
      chartLayout: parsed.chartLayout && VALID_LAYOUTS.has(parsed.chartLayout) ? parsed.chartLayout : DEFAULT_WORKBENCH_PREFS.chartLayout,
      favorites: Array.isArray(parsed.favorites)
        ? parsed.favorites.filter((s): s is string => typeof s === 'string').slice(0, 40)
        : DEFAULT_WORKBENCH_PREFS.favorites,
      universeFilter: parsed.universeFilter ?? DEFAULT_WORKBENCH_PREFS.universeFilter,
    };
  } catch {
    return DEFAULT_WORKBENCH_PREFS;
  }
}

export function saveWorkbenchPreferences(prefs: WorkbenchPreferences): void {
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    }
  } catch {
    // Ignore private mode / quota errors
  }
}

/**
 * Strictly read-only handoff from Market Intelligence Workbench into Research/Model views.
 * Never carries execution permissions, order intent, or strategy approval flags.
 */
export function handoffToResearch(payload: Omit<ResearchHandoffPayload, 'ts' | 'mode'>): ResearchHandoffPayload {
  const full: ResearchHandoffPayload = {
    ...payload,
    ts: Date.now(),
    mode: 'READ_ONLY_OBSERVATION_HANDOFF',
  };
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem(HANDOFF_KEY, JSON.stringify(full));
    }
  } catch {
    // ignore storage errors
  }
  if (typeof window !== 'undefined') {
    window.location.hash = full.targetRoute;
  }
  return full;
}

export function readLatestResearchHandoff(): ResearchHandoffPayload | null {
  try {
    if (typeof sessionStorage === 'undefined') return null;
    const raw = sessionStorage.getItem(HANDOFF_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ResearchHandoffPayload>;
    if (!parsed || parsed.mode !== 'READ_ONLY_OBSERVATION_HANDOFF' || typeof parsed.symbol !== 'string') {
      return null;
    }
    return parsed as ResearchHandoffPayload;
  } catch {
    return null;
  }
}

export function clearResearchHandoff(): void {
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.removeItem(HANDOFF_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

/**
 * Converts a read-only observation payload into an editable natural language strategy hypothesis prompt.
 * Never executes a backtest automatically and never carries order/live authority.
 */
export function buildResearchPromptFromHandoff(payload: ResearchHandoffPayload, locale: Locale): string {
  const primary = toCleanSymbol(payload.symbol || 'BTCUSDT') || 'BTCUSDT';
  const secondary = payload.secondarySymbol ? toCleanSymbol(payload.secondarySymbol) : '';
  const tf = payload.interval && ['15m', '1h', '4h', '1d'].includes(payload.interval) ? payload.interval : '1h';
  const reason = (payload.reason || payload.originView).slice(0, 140);

  if (secondary && secondary !== primary) {
    return translateIn(locale, 'strategyBuilder.handoff.promptPair', {
      symbol: primary,
      secondary,
      tf,
      reason,
    });
  }
  if (payload.originView === 'derivatives') {
    return translateIn(locale, 'strategyBuilder.handoff.promptDerivatives', {
      symbol: primary,
      tf: '4h',
      reason,
    });
  }
  return translateIn(locale, 'strategyBuilder.handoff.promptSingle', {
    symbol: primary,
    tf,
    reason,
  });
}
