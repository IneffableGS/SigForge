import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { useStrategyDesk } from '../hooks/useStrategyDesk';
import { useTraderStatus } from '../hooks/useTraderStatus';
import {
  formatBps,
  formatCompactUsd,
  formatCountdown,
  formatPercent,
  formatUsdt,
  isNum,
} from '../utils/math';
import {
  AlertOctagon,
  CandlestickChart,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  Crosshair,
  Layers,
  PanelRightClose,
  PanelRightOpen,
  PenTool,
  RefreshCw,
  Rows2,
  Settings,
  Sparkles,
  X,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { accountStatusKey, positionModeLabelKey } from '../utils/approval';
import { councilSymbolOptions } from '../utils/councilSymbols';
import { klineFreshness } from '../utils/klineFreshness';
import { venueSymbol } from '../utils/traderActions';
import { stopDistanceUsdt } from '../utils/experimental';
import { useI18n } from '../i18n';
import type { MarketSymbol, TimeFrame } from '../types';
import type { LiveOrderBookQuote, NormalizedPositionRow, PositionChartOverlay } from '../types/cockpit';
import { SimBadge } from './ui/SimBadge';
import { CrosshairCorners } from './ui/CrosshairCorners';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { CandleChart, type ChartEngine } from './CandleChart';
import { OrderBookHeatmapPanel } from './visualizations/OrderBookHeatmapPanel';
import { ExperimentalTradingView } from './ExperimentalTradingView';
import { PositionsSection } from './execution/PositionsSection';
import { ExecutionStreamSection } from './execution/ExecutionStreamSection';
import { OmsAutomationAndStopsPanel } from './execution/LiveDeskOpsPanels';

type LeftVizMode = 'split' | 'candles' | 'heatmap';
type SecondaryLedgerTab = 'exits' | 'stream' | 'ops';

const VIZ_MODE_KEY = 'sigforge_cockpit_viz_mode_v2';
const RAIL_COLLAPSE_KEY = 'sigforge_cockpit_rail_collapsed_v2';
const POS_LINES_KEY = 'sigforge_cockpit_pos_lines_v2';

const TIMEFRAMES: Array<{ tf: TimeFrame; labelKey?: string; label?: string }> = [
  { tf: '1s', label: '1s' },
  { tf: '1m', label: '1m' },
  { tf: '5m', label: '5m' },
  { tf: '15m', label: '15m' },
  { tf: '1h', label: '1h' },
  { tf: '4h', label: '4h' },
  { tf: '1d', label: '1d' },
  { tf: '1w', label: '1w' },
  { tf: '1M', labelKey: 'chart.tf.1M' },
  { tf: '6M', labelKey: 'chart.tf.6M' },
  { tf: '12M', labelKey: 'chart.tf.12M' },
];

export const ExecutionPanel: React.FC = () => {
  const {
    environment,
    safetyState,
    binanceAccount,
    positions,
    currentSnapshot,
    availableSymbols,
    selectedSymbol,
    setSelectedSymbol,
    selectedTimeframe,
    setSelectedTimeframe,
    klineError,
    syncBinanceAccount,
    userAccountEquity,
    userAccountEquityOrigin,
    setUserAccountEquity,
  } = useSigForge();
  const { t, formatTime } = useI18n();
  const mainnet = environment === 'mainnet';
  const env: 'demo' | 'mainnet' = mainnet ? 'mainnet' : 'demo';
  const desk = useStrategyDesk(env);
  const demoStatus = useTraderStatus(environment === 'demo' ? 'demo' : null);

  const account = desk.accounts.find(a => a.env === env) ?? null;
  const liqRisk = desk.view?.liquidation_risk ?? account?.liquidation_risk ?? null;
  const failures = account?.monitor_health?.consecutive_failures ?? null;
  const exitLevels = desk.view?.exits?.levels ?? [];
  const activeExitsCount = exitLevels.filter(lv => lv.state === 'open' || lv.state === 'monitor_only').length;
  const stopBuffer = stopDistanceUsdt(account?.status ?? null);

  // Build single source of truth normalized position rows shared by right rail and left chart overlays
  const normalizedRows: NormalizedPositionRow[] = useMemo(() => {
    const liqByCode = new Map((liqRisk?.positions ?? []).map(p => [venueSymbol(p.symbol), p]));
    const exitByCode = new Map(
      exitLevels
        .filter(lv => lv.state === 'open' || lv.state === 'monitor_only')
        .map(lv => [venueSymbol(lv.symbol), lv]),
    );
    const binanceRawByCode = new Map(
      (binanceAccount?.positions ?? []).map(p => [venueSymbol(p.symbol), p]),
    );

    if (environment === 'demo') {
      return demoStatus.positions.map(p => {
        const sym = p.symbol.endsWith('USDT') ? `${p.symbol.slice(0, -4)}/USDT` : p.symbol;
        const code = venueSymbol(sym);
        const lr = liqByCode.get(code);
        const ex = exitByCode.get(code);
        const qty = Math.abs(p.amount);
        const mark = isNum(p.mark_price) ? p.mark_price : isNum(lr?.mark_price) ? lr!.mark_price : null;
        const liqRaw = isNum(p.liquidation_price) && p.liquidation_price > 0
          ? p.liquidation_price
          : isNum(lr?.liquidation_price) && lr!.liquidation_price! > 0
            ? lr!.liquidation_price!
            : null;
        const entry = isNum(ex?.entry) ? ex!.entry : null;
        const leverage = isNum(p.leverage) ? p.leverage : isNum(lr?.leverage) ? lr!.leverage : null;
        const notional = isNum(lr?.notional_usdt)
          ? lr!.notional_usdt
          : isNum(ex?.notional_usdt)
            ? ex!.notional_usdt
            : mark !== null
              ? qty * mark
              : null;
        const isolatedMargin = isNum(p.isolated_margin)
          ? p.isolated_margin
          : isNum(lr?.isolated_margin_usdt)
            ? lr!.isolated_margin_usdt
            : null;
        const liqDistancePct = isNum(lr?.est_liq_distance_pct)
          ? lr!.est_liq_distance_pct
          : mark !== null && mark > 0 && liqRaw !== null
            ? (Math.abs(mark - liqRaw) / mark) * 100
            : null;
        const pnl = isNum(p.unrealized_usdt) ? p.unrealized_usdt : null;
        const pnlPct = pnl !== null && isolatedMargin !== null && isolatedMargin > 0 ? pnl / isolatedMargin : null;
        return {
          id: `demo-${p.symbol}-${p.position_side ?? ''}`,
          symbol: sym,
          venueCode: code,
          side: p.amount > 0 ? 'LONG' : 'SHORT',
          leverage,
          marginType: liqRisk?.margin_type ?? null,
          qty,
          entry,
          mark,
          liq: liqRaw,
          liqDistancePct,
          notional,
          isolatedMargin,
          pnl,
          pnlPct,
          stop: isNum(ex?.stop) ? ex!.stop : null,
          take: isNum(ex?.take) ? ex!.take : null,
          exitMode: ex?.mode ?? null,
          exitState: ex?.state ?? null,
        };
      });
    }

    return positions.map(p => {
      const code = venueSymbol(p.symbol);
      const lr = liqByCode.get(code);
      const ex = exitByCode.get(code);
      const raw = binanceRawByCode.get(code);
      const mark = isNum(p.currentPrice) ? p.currentPrice : isNum(lr?.mark_price) ? lr!.mark_price : null;
      const liqRaw = isNum(p.liquidationPrice) && p.liquidationPrice > 0
        ? p.liquidationPrice
        : isNum(lr?.liquidation_price) && lr!.liquidation_price! > 0
          ? lr!.liquidation_price!
          : null;
      const liqDistancePct = isNum(lr?.est_liq_distance_pct)
        ? lr!.est_liq_distance_pct
        : mark !== null && mark > 0 && liqRaw !== null
          ? (Math.abs(mark - liqRaw) / mark) * 100
          : null;
      return {
        id: p.id,
        symbol: p.symbol,
        venueCode: code,
        side: p.side,
        leverage: isNum(p.leverage) ? p.leverage : isNum(lr?.leverage) ? lr!.leverage : null,
        marginType: p.marginType ?? null,
        qty: isNum(p.quantity) ? p.quantity : null,
        entry: isNum(p.entryPrice) ? p.entryPrice : isNum(ex?.entry) ? ex!.entry : null,
        mark,
        liq: liqRaw,
        liqDistancePct,
        notional: isNum(p.sizeUsdt) ? p.sizeUsdt : isNum(lr?.notional_usdt) ? lr!.notional_usdt : null,
        isolatedMargin:
          raw && String(raw.marginType).toUpperCase() === 'ISOLATED' && isNum(raw.isolatedMargin)
            ? raw.isolatedMargin
            : isNum(lr?.isolated_margin_usdt)
              ? lr!.isolated_margin_usdt
              : null,
        pnl: isNum(p.unrealizedPnlUsdt) ? p.unrealizedPnlUsdt : null,
        pnlPct: isNum(p.unrealizedPnlPct) ? p.unrealizedPnlPct : null,
        stop: isNum(ex?.stop) ? ex!.stop : null,
        take: isNum(ex?.take) ? ex!.take : null,
        exitMode: ex?.mode ?? null,
        exitState: ex?.state ?? null,
      };
    });
  }, [environment, demoStatus.positions, positions, liqRisk, exitLevels, binanceAccount]);

  const positionsReadable = mainnet ? !!binanceAccount?.authenticated : demoStatus.loaded && !demoStatus.error;
  const positionsEmpty = mainnet
    ? binanceAccount?.authenticated
      ? t('execSections.pos.emptyMainnet')
      : t('execSections.pos.unauthed')
    : !demoStatus.loaded
    ? t('execSections.pos.loadingSim')
    : demoStatus.error
    ? t('execSections.pos.demoUnread', { reason: demoStatus.error })
    : t('execSections.pos.emptyDemo');

  const openPositionsCount = positionsReadable ? normalizedRows.length : null;
  const totalUnrealizedPnl = positionsReadable
    ? normalizedRows.reduce((acc, r) => acc + (isNum(r.pnl) ? r.pnl : 0), 0)
    : null;

  // Active position overlay for the currently selected contract (rendered on both K-line & L2 Heatmap)
  const activePositionOverlay: PositionChartOverlay | null = useMemo(() => {
    const code = venueSymbol(selectedSymbol);
    const match = normalizedRows.find(r => r.venueCode === code);
    if (!match) return null;
    return {
      symbol: match.symbol,
      side: match.side,
      qty: match.qty,
      entry: match.entry,
      mark: match.mark,
      liq: match.liq,
      stop: match.stop,
      take: match.take,
      exitMode: match.exitMode,
    };
  }, [normalizedRows, selectedSymbol]);

  // Persistent cockpit layout preferences
  const [leftVizMode, setLeftVizMode] = useState<LeftVizMode>(() => {
    try {
      const saved = localStorage.getItem(VIZ_MODE_KEY);
      if (saved === 'split' || saved === 'candles' || saved === 'heatmap') return saved;
    } catch {}
    return 'split';
  });
  const handleSetVizMode = (mode: LeftVizMode) => {
    setLeftVizMode(mode);
    try {
      localStorage.setItem(VIZ_MODE_KEY, mode);
    } catch {}
  };

  const [rightRailCollapsed, setRightRailCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(RAIL_COLLAPSE_KEY) === '1';
    } catch {
      return false;
    }
  });
  const toggleRightRail = () => {
    setRightRailCollapsed(prev => {
      const next = !prev;
      try {
        localStorage.setItem(RAIL_COLLAPSE_KEY, next ? '1' : '0');
      } catch {}
      return next;
    });
  };

  const [showPositionLines, setShowPositionLines] = useState<boolean>(() => {
    try {
      return localStorage.getItem(POS_LINES_KEY) !== '0';
    } catch {
      return true;
    }
  });
  const togglePositionLines = () => {
    setShowPositionLines(prev => {
      const next = !prev;
      try {
        localStorage.setItem(POS_LINES_KEY, next ? '1' : '0');
      } catch {}
      return next;
    });
  };

  const [chartEngine, setChartEngine] = useState<ChartEngine>(() => {
    try {
      if (localStorage.getItem('sigforge_chart_engine') === 'tradingview') return 'tradingview';
    } catch {}
    return 'lw';
  });
  const handleChartEngineChange = (engine: ChartEngine) => {
    setChartEngine(engine);
    try {
      localStorage.setItem('sigforge_chart_engine', engine);
    } catch {}
  };

  // Bottom secondary ledgers drawer (collapsed by default to preserve above-the-fold trading loop)
  const [bottomDrawerTab, setBottomDrawerTab] = useState<SecondaryLedgerTab | null>(null);
  const toggleBottomDrawer = (tab: SecondaryLedgerTab) => {
    setBottomDrawerTab(prev => (prev === tab ? null : tab));
  };

  // Live L2 quote forwarded from OrderBookHeatmapPanel to inline position close confirmation
  const [liveQuote, setLiveQuote] = useState<LiveOrderBookQuote | null>(null);

  // Subtle restrained price tick flash (350ms, obeys prefers-reduced-motion)
  const prevPriceRef = useRef<{ sym: string; price: number } | null>(null);
  const [priceTickFlash, setPriceTickFlash] = useState<'up' | 'down' | null>(null);
  const lastPriceVal = currentSnapshot?.lastPrice ?? null;
  useEffect(() => {
    if (!isNum(lastPriceVal)) return;
    const prev = prevPriceRef.current;
    prevPriceRef.current = { sym: selectedSymbol, price: lastPriceVal };
    if (!prev || prev.sym !== selectedSymbol || prev.price === lastPriceVal) return;
    setPriceTickFlash(lastPriceVal > prev.price ? 'up' : 'down');
    const timer = window.setTimeout(() => setPriceTickFlash(null), 350);
    return () => window.clearTimeout(timer);
  }, [lastPriceVal, selectedSymbol]);

  const handleInspectSymbol = useCallback(
    (sym: string) => {
      setSelectedSymbol(sym as MarketSymbol);
    },
    [setSelectedSymbol],
  );

  const handleRefreshAfterTrade = useCallback(() => {
    if (mainnet) void syncBinanceAccount();
    else void demoStatus.refresh();
    desk.refresh();
  }, [mainnet, syncBinanceAccount, demoStatus, desk]);

  // Keyboard ergonomics: '[' and ']' cycle through active position contracts; Escape closes API modal
  const [showApiConfigModal, setShowApiConfigModal] = useState<boolean>(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && showApiConfigModal) {
        setShowApiConfigModal(false);
        return;
      }
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }
      if ((e.key === '[' || e.key === ']') && normalizedRows.length > 0) {
        e.preventDefault();
        const curCode = venueSymbol(selectedSymbol);
        const curIdx = normalizedRows.findIndex(r => r.venueCode === curCode);
        const nextIdx =
          curIdx === -1
            ? 0
            : e.key === ']'
              ? (curIdx + 1) % normalizedRows.length
              : (curIdx - 1 + normalizedRows.length) % normalizedRows.length;
        setSelectedSymbol(normalizedRows[nextIdx].symbol as MarketSymbol);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [normalizedRows, selectedSymbol, setSelectedSymbol, showApiConfigModal]);

  // Unified instrument header data
  const symbolOptions = useMemo(() => {
    const listed = councilSymbolOptions(null, availableSymbols).listed;
    const merged = new Set<string>(listed);
    for (const r of normalizedRows) merged.add(r.symbol);
    merged.add(selectedSymbol);
    return Array.from(merged);
  }, [availableSymbols, normalizedRows, selectedSymbol]);

  const klines = currentSnapshot?.klines || [];
  const feedFreshness = klineFreshness(klines[klines.length - 1]?.timestamp, selectedTimeframe, Date.now());
  const chartSymbol = currentSnapshot?.symbol ?? selectedSymbol;
  const priceDecimals = chartSymbol === 'DOGE/USDT' ? 4 : chartSymbol === 'XRP/USDT' ? 3 : 1;

  // Account sizing capital & IP rejection state
  const manualCapital = userAccountEquity !== null && userAccountEquityOrigin?.kind === 'manual';
  const staleCapital = userAccountEquity !== null && userAccountEquityOrigin?.kind === 'account';
  const ipRejected =
    binanceAccount?.authError?.code === -2015 || !!(binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp);

  const [isSyncingBinance, setIsSyncingBinance] = useState<boolean>(false);
  const [isEditingEquity, setIsEditingEquity] = useState<boolean>(false);
  const [equityInput, setEquityInput] = useState<string>(userAccountEquity !== null ? userAccountEquity.toString() : '');

  const [syncToast, setSyncToast] = useState<{ type: 'success' | 'error' | 'info'; message: string } | null>(null);
  useEffect(() => {
    if (syncToast?.type !== 'success') return;
    const timer = window.setTimeout(() => setSyncToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [syncToast]);

  const [testResult, setTestResult] = useState<any>(null);
  const [isTestingConn, setIsTestingConn] = useState<boolean>(false);
  const [copiedIp, setCopiedIp] = useState<boolean>(false);
  const copyIp = (ip: string | null | undefined) => {
    if (!ip || !navigator.clipboard) return;
    navigator.clipboard
      .writeText(ip)
      .then(() => {
        setCopiedIp(true);
        window.setTimeout(() => setCopiedIp(false), 2000);
      })
      .catch(() => setCopiedIp(false));
  };

  const handleManualSync = async () => {
    setIsSyncingBinance(true);
    setSyncToast(null);
    try {
      await syncBinanceAccount();
      const testRes = await apiFetch('/api/binance/test-connection');
      if (!testRes.ok) {
        const body = await testRes.json().catch(() => null);
        setSyncToast({
          type: 'error',
          message: t('execAccount.toast.httpError', { status: testRes.status, detail: typeof body?.detail === 'string' ? body.detail : '--' }),
        });
      } else {
        const data = await testRes.json();
        setTestResult(data);
        if (data.futuresStatus?.ok) {
          setSyncToast({ type: 'success', message: t('execAccount.toast.futuresOk') });
        } else if (data.futuresStatus?.probed === false) {
          setSyncToast({
            type: 'info',
            message: t('execAccount.toast.notProbed', { reason: data.futuresStatus?.message || data.diagnosis || t('execAccount.toast.noCreds') }),
          });
        } else if (data.futuresStatus?.code === -2015) {
          const targetIp = data.rejectedIp || data.detectedIp || '--';
          setSyncToast({ type: 'error', message: t('execAccount.toast.rejected2015', { ip: targetIp }) });
        } else if (!data.futuresStatus?.ok && data.futuresStatus?.message) {
          setSyncToast({
            type: 'error',
            message: t('execAccount.toast.futuresError', { code: data.futuresStatus?.code != null ? ` ${data.futuresStatus.code}` : '', message: data.futuresStatus.message }),
          });
        } else {
          setSyncToast({ type: 'info', message: data.diagnosis || t('execAccount.toast.latest') });
        }
      }
    } catch (err: any) {
      setSyncToast({ type: 'error', message: t('execAccount.toast.connError', { error: err.message }) });
    } finally {
      setIsSyncingBinance(false);
    }
  };

  return (
    <div className="space-y-4 min-w-0">
      {/* 1. Slim Account & Risk Status Strip */}
      <section
        className="sf-panel relative px-5 py-3.5 space-y-2.5"
        data-rail=""
        aria-label={t(environment === 'mainnet' ? 'execAccount.titleMainnet' : 'execAccount.titleDemo')}
      >
        <CrosshairCorners />
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <h2 className="m-0 text-[15px] font-semibold text-ink">
              {t(environment === 'mainnet' ? 'execAccount.titleMainnet' : 'execAccount.titleDemo')}
            </h2>
            <Tag
              tone={binanceAccount?.authenticated ? 'up' : binanceAccount?.hasApiKey ? 'warn' : 'neutral'}
              title={binanceAccount && !binanceAccount.authenticated ? binanceAccount.authError?.message || binanceAccount.reason || undefined : undefined}
            >
              {t(accountStatusKey(binanceAccount))}
            </Tag>
            <Tag tone={environment === 'mainnet' ? 'down' : 'neutral'}>
              {t('execAccount.env')}
              <strong className="font-semibold">{environment}</strong>
            </Tag>
            {binanceAccount?.authenticated && (
              <Tag
                tone={binanceAccount.positionMode ? 'neutral' : 'warn'}
                title={binanceAccount.positionMode ? undefined : t('execAccount.modeUnknownTitle', { error: binanceAccount.positionModeError ?? '--' })}
              >
                {t(positionModeLabelKey(binanceAccount.positionMode))}
              </Tag>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={toggleRightRail}
              aria-pressed={!rightRailCollapsed}
              className="hidden lg:inline-flex sf-btn sf-btn-secondary sf-btn-sm"
              title={rightRailCollapsed ? t('execSections.deskTabs.showPositionsRail') : t('execSections.deskTabs.hidePositionsRail')}
            >
              {rightRailCollapsed ? <PanelRightOpen className="w-3.5 h-3.5" aria-hidden="true" /> : <PanelRightClose className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{rightRailCollapsed ? t('execSections.deskTabs.showPositionsRail') : t('execSections.deskTabs.hidePositionsRail')}</span>
            </button>
            <button
              type="button"
              onClick={() => setShowApiConfigModal(true)}
              className="sf-btn sf-btn-secondary sf-btn-sm"
              title={t('execAccount.apiTitle')}
            >
              <Settings className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{t('execAccount.api')}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                void handleManualSync();
                desk.refresh();
                if (!mainnet) void demoStatus.refresh();
              }}
              disabled={isSyncingBinance}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isSyncingBinance || desk.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{isSyncingBinance ? t('execAccount.syncing') : t('execAccount.sync')}</span>
            </button>
          </div>
        </div>

        {/* Sync toast feedback */}
        {syncToast && (
          <div
            role={syncToast.type === 'error' ? 'alert' : 'status'}
            className="sf-notice justify-between items-center"
            data-tone={syncToast.type === 'success' ? 'up' : syncToast.type === 'error' ? 'down' : undefined}
          >
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
              {syncToast.type === 'success' ? (
                <Check className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              ) : syncToast.type === 'error' ? (
                <AlertOctagon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              ) : (
                <Clock className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              )}
              <span className="leading-snug min-w-0 break-words">{syncToast.message}</span>
            </div>
            <button
              onClick={() => setSyncToast(null)}
              title={t('execAccount.toast.dismiss')}
              aria-label={t('execAccount.toast.dismiss')}
              className="sf-btn sf-btn-quiet sf-btn-sm flex-shrink-0"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        )}

        {/* Unified compact 5-item account & risk bar */}
        <Readout label={t(environment === 'mainnet' ? 'execAccount.titleMainnet' : 'execAccount.titleDemo')}>
          <ReadoutItem
            lead
            tone={binanceAccount?.authenticated ? undefined : manualCapital ? 'sim' : staleCapital ? 'warn' : 'muted'}
            label={
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>{t('execAccount.stat.equity')}</span>
                {!binanceAccount?.authenticated && manualCapital && <SimBadge />}
                {!binanceAccount?.authenticated && (
                  <button
                    type="button"
                    onClick={() => setIsEditingEquity(!isEditingEquity)}
                    className="text-[13px] text-tide hover:underline"
                  >
                    {isEditingEquity ? t('execAccount.stat.cancel') : t('execAccount.stat.setCapital')}
                  </button>
                )}
              </span>
            }
            value={
              isEditingEquity ? (
                <span className="flex flex-wrap items-center gap-2">
                  <input
                    type="number"
                    value={equityInput}
                    onChange={e => setEquityInput(e.target.value)}
                    className="sf-field w-32"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const val = parseFloat(equityInput);
                      if (Number.isFinite(val) && val > 0) setUserAccountEquity(val);
                      setIsEditingEquity(false);
                    }}
                    className="sf-btn sf-btn-action sf-btn-sm"
                  >
                    {t('execAccount.stat.save')}
                  </button>
                </span>
              ) : binanceAccount?.authenticated ? (
                formatUsdt(binanceAccount.totalWalletBalance)
              ) : (
                formatUsdt(userAccountEquity)
              )
            }
            note={
              binanceAccount?.authenticated ? (
                environment === 'mainnet' ? t('execAccount.stat.liveFromBinance') : t('execAccount.stat.sizingBase')
              ) : (
                <span className={manualCapital ? 'text-sim' : staleCapital ? 'text-warn' : undefined}>
                  {userAccountEquity === null
                    ? t('execAccount.stat.capitalUnset')
                    : manualCapital
                    ? t('execAccount.stat.simulatedCapital')
                    : t('execAccount.stat.staleAccount', { time: userAccountEquityOrigin ? formatTime(userAccountEquityOrigin.at) : '--' })}
                </span>
              )
            }
          />
          <ReadoutItem
            label={t('execAccount.stat.available')}
            value={binanceAccount?.authenticated ? formatUsdt(binanceAccount.availableBalance) : '--'}
            note={!binanceAccount?.authenticated ? t('execAccount.stat.notAuthed') : mainnet ? t('execAccount.stat.ready') : t('execAccount.stat.mainnetRef')}
          />
          <ReadoutItem
            label={t('execSections.pos.unrealized')}
            tone={totalUnrealizedPnl === null ? 'muted' : totalUnrealizedPnl > 0 ? 'up' : totalUnrealizedPnl < 0 ? 'down' : undefined}
            value={totalUnrealizedPnl === null ? '--' : `${totalUnrealizedPnl > 0 ? '+' : ''}${formatUsdt(totalUnrealizedPnl)}`}
            note={openPositionsCount === null ? t('execAccount.stat.notAuthed') : t('execAccount.stat.open', { n: openPositionsCount })}
          />
          <ReadoutItem
            label={t('desk.rail.guard')}
            tone={
              safetyState === 'HALTED' ? 'down'
              : failures != null && failures > 0 ? 'warn'
              : safetyState === 'NORMAL' ? 'up'
              : 'muted'
            }
            value={
              safetyState === 'HALTED'
                ? t('execDesk.sizing.killHalted')
                : safetyState === 'NORMAL'
                  ? t('execDesk.sizing.killNormal')
                  : t('execDesk.sizing.killUnknown')
            }
            note={[
              failures === null ? null : failures === 0 ? t('desk.rail.monitorOk') : t('desk.rail.monitorFailing', { n: failures }),
              account?.monitor_health?.last_ok_at ? `${account.monitor_health.last_ok_at.replace('T', ' ').slice(0, 16)} UTC` : null,
            ].filter(Boolean).join(' · ') || undefined}
          />
          <ReadoutItem
            label={t('desk.rail.marginLiq')}
            value={liqRisk?.min_liq_distance_pct != null ? `${liqRisk.min_liq_distance_pct.toFixed(1)}%` : '--'}
            tone={!liqRisk ? 'muted' : liqRisk.risk_level === 'critical' ? 'down' : liqRisk.risk_level === 'elevated' ? 'warn' : 'up'}
            note={
              liqRisk
                ? t('desk.rail.marginLiqNote', {
                    util: liqRisk.margin_utilization_pct != null ? `${liqRisk.margin_utilization_pct.toFixed(1)}%` : '--',
                    lev: liqRisk.scope_leverage,
                  })
                : undefined
            }
          />
        </Readout>

        {/* Diagnostic banner when Binance auth failed */}
        {!binanceAccount?.authenticated && (
          <div className="sf-notice flex-col gap-3" data-tone="warn">
            <div className="flex flex-wrap items-center justify-between gap-2 w-full">
              <div className="flex items-center gap-2 font-semibold min-w-0">
                <AlertOctagon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                <span className="min-w-0 break-words">
                  {t('execAccount.diag.title', {
                    code: binanceAccount?.authError?.code != null ? t('execAccount.diag.error', { code: binanceAccount.authError.code }) : t('execAccount.diag.unauthed'),
                    message: binanceAccount?.authError?.message || binanceAccount?.reason || '--',
                  })}
                </span>
              </div>
              <button onClick={() => setShowApiConfigModal(true)} className="sf-btn sf-btn-secondary sf-btn-sm">
                <span>{t('execAccount.diag.guide')}</span>
              </button>
            </div>

            <div className="w-full border-t border-warn-border pt-3 space-y-3 text-ink-2">
              {ipRejected && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-warn font-semibold">{t('execAccount.diag.ipLabel')}</span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-code text-sm font-semibold text-ink select-all break-all">
                      {binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp || binanceAccount?.outboundIp || '--'}
                    </span>
                    <button
                      onClick={() => copyIp(binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp || binanceAccount?.outboundIp)}
                      className="sf-btn sf-btn-secondary sf-btn-sm"
                    >
                      {copiedIp ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                      <span>{copiedIp ? t('execAccount.diag.copied') : t('execAccount.diag.copy')}</span>
                    </button>
                  </div>
                </div>
              )}

              <p className="text-[13px] leading-relaxed">
                <strong className="text-ink">{t('execAccount.diag.tipTitle')}</strong>
                {binanceAccount?.authError?.diagnosticHelp || t('execAccount.diag.tip')}
              </p>

              {ipRejected && (
                <ul className="text-[13px] text-ink-2 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-warn-border pt-3">
                  <li className="flex items-center gap-1">
                    <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step1', { ip: binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || '--' })}
                  </li>
                  <li className="flex items-center gap-1">
                    <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step2')}
                  </li>
                  <li className="flex items-center gap-1">
                    <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step3')}
                  </li>
                </ul>
              )}
            </div>
          </div>
        )}
      </section>

      {/* Collapsed Right-Rail Quick Restore Bar (desktop only when collapsed) */}
      {rightRailCollapsed && (
        <div className="hidden lg:flex items-center justify-between gap-3 bg-surface border border-line px-4 py-2 text-xs">
          <div className="flex items-center gap-4 font-code tabular-nums">
            <span className="font-sans font-semibold text-ink">{t('execSections.deskTabs.positions')}</span>
            <span className="text-ink-3">
              {openPositionsCount === null ? '--' : t('execAccount.stat.open', { n: openPositionsCount })}
            </span>
            <span
              className={
                totalUnrealizedPnl === null
                  ? 'text-ink-4'
                  : totalUnrealizedPnl > 0
                    ? 'text-up font-semibold'
                    : totalUnrealizedPnl < 0
                      ? 'text-down font-semibold'
                      : 'text-ink'
              }
            >
              {totalUnrealizedPnl === null ? '--' : `${totalUnrealizedPnl > 0 ? '+' : ''}${formatUsdt(totalUnrealizedPnl)} USDT`}
            </span>
          </div>
          <button type="button" onClick={toggleRightRail} className="sf-btn sf-btn-secondary sf-btn-sm">
            <PanelRightOpen className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{t('execSections.deskTabs.showPositionsRail')}</span>
          </button>
        </div>
      )}

      {/* 2. Primary Asymmetric Split Terminal Workspace
           Desktop (lg+): Left Market & L2 Deck (~67%) | Right Sticky Positions & Close Rail (~33%)
           Mobile (<lg): Positions & Close first (action priority), then Charts below */}
      <div
        className={
          rightRailCollapsed
            ? 'flex flex-col gap-4 min-w-0'
            : 'flex flex-col lg:grid lg:grid-cols-[minmax(0,1fr)_356px] xl:grid-cols-[minmax(0,1fr)_416px] 2xl:grid-cols-[minmax(0,1fr)_456px] gap-4 items-start min-w-0'
        }
      >
        {/* LEFT COLUMN: Unified Instrument Header + K-Line + L2 Liquidity Heatmap */}
        <div className="order-2 lg:order-1 min-w-0 w-full space-y-3">
          {/* Unified Instrument Command & Market Header */}
          <div className="bg-surface border border-line relative min-w-0">
            <CrosshairCorners />
            {/* Row 1: Contract Selector + Active Position Quick Chips + Live Price & Derivatives Readout */}
            <div className="px-4 py-2.5 border-b border-line flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <div className="flex flex-wrap items-center gap-2 min-w-0">
                <select
                  aria-label={t('chart.symbolPick')}
                  value={selectedSymbol}
                  onChange={e => e.target.value && setSelectedSymbol(e.target.value as MarketSymbol)}
                  disabled={symbolOptions.length === 0}
                  className="border border-line-strong bg-canvas px-2.5 py-1 text-xs font-code font-semibold text-ink min-w-[7.5rem]"
                >
                  {symbolOptions.map(sym => (
                    <option key={sym} value={sym}>{sym}</option>
                  ))}
                </select>

                {/* Active position quick-switch chips */}
                {normalizedRows.length > 0 && (
                  <div
                    role="group"
                    aria-label={t('execSections.pos.quickSwitchLabel')}
                    title={t('execSections.pos.quickSwitchHint')}
                    className="flex flex-wrap items-center gap-1"
                  >
                    {normalizedRows.slice(0, 6).map(r => {
                      const active = venueSymbol(selectedSymbol) === r.venueCode;
                      const pnlClass = r.pnl === null ? 'text-ink-3' : r.pnl > 0 ? 'text-up' : r.pnl < 0 ? 'text-down' : 'text-ink-2';
                      return (
                        <button
                          key={r.id}
                          type="button"
                          aria-pressed={active}
                          onClick={() => handleInspectSymbol(r.symbol)}
                          className={`px-2 py-0.5 text-[11px] font-code tabular-nums border transition-colors whitespace-nowrap inline-flex items-center gap-1 cursor-pointer ${
                            active
                              ? 'bg-tide-soft text-tide border-tide-border font-semibold'
                              : 'bg-canvas text-ink-2 border-line hover:bg-hover hover:text-ink'
                          }`}
                        >
                          <span className={r.side === 'LONG' ? 'text-up' : 'text-down'} aria-hidden="true">
                            {r.side === 'LONG' ? '▲' : '▼'}
                          </span>
                          <span>{r.symbol.replace('/USDT', '')}</span>
                          {r.pnl !== null && (
                            <span className={`text-[10.5px] ${pnlClass}`}>
                              {r.pnl >= 0 ? '+' : ''}{formatCompactUsd(r.pnl).replace('$', '')}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Live Price + 24h Change */}
                <div className="flex items-baseline gap-2 pl-1">
                  <span
                    className={`font-code tabular-nums text-[17px] font-semibold transition-colors duration-300 ${
                      priceTickFlash === 'up'
                        ? 'text-up'
                        : priceTickFlash === 'down'
                          ? 'text-down'
                          : 'text-ink'
                    }`}
                  >
                    {formatUsdt(currentSnapshot?.lastPrice, priceDecimals)}
                  </span>
                  <span
                    className={`font-code tabular-nums text-xs font-semibold ${
                      !currentSnapshot || !isNum(currentSnapshot.change24hPct)
                        ? 'text-ink-4'
                        : currentSnapshot.change24hPct >= 0
                          ? 'text-up'
                          : 'text-down'
                    }`}
                  >
                    {formatPercent(currentSnapshot?.change24hPct)}
                  </span>
                </div>
              </div>

              {/* Inline Derivatives Micro-Metrics */}
              <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-[11.5px] font-code tabular-nums text-ink-3">
                <span>
                  <span className="font-sans text-ink-4 mr-1">{t('execSections.deskTabs.markShort')}</span>
                  <span className="text-ink-2">{formatUsdt(currentSnapshot?.markPrice, priceDecimals)}</span>
                </span>
                <span>
                  <span className="font-sans text-ink-4 mr-1">{t('chart.basis')}</span>
                  <span className="text-ink-2">{formatBps(currentSnapshot?.basisBps)}</span>
                </span>
                <span>
                  <span className="font-sans text-ink-4 mr-1">{t('chart.funding')}</span>
                  <span className="text-ink-2">
                    {currentSnapshot && isNum(currentSnapshot.fundingRate8h)
                      ? `${(currentSnapshot.fundingRate8h * 100).toFixed(4)}%`
                      : '--'}
                  </span>
                  <span className="ml-1 text-ink-4">{formatCountdown(currentSnapshot?.nextFundingTime)}</span>
                </span>
                <span>
                  <span className="font-sans text-ink-4 mr-1">OI</span>
                  <span className="text-ink-2">{formatCompactUsd(currentSnapshot?.openInterestUsd)}</span>
                </span>
              </div>
            </div>

            {/* Row 2: Feed Status + Timeframe + Engine + Position Overlay Toggle + Split View Mode */}
            <div className="px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs bg-canvas/35">
              <div className="flex flex-wrap items-center gap-2 min-w-0">
                {/* Feed Freshness */}
                <span role="status" className="inline-flex items-center gap-1.5">
                  {klines.length > 0 && feedFreshness === 'fresh' ? (
                    <Tag tone="up">{t('chart.liveFeed', { tf: selectedTimeframe })}</Tag>
                  ) : klines.length > 0 ? (
                    <Tag tone="warn">
                      {feedFreshness === 'stale' ? t('chart.staleFeed', { tf: selectedTimeframe }) : t('chart.unknownFeed', { tf: selectedTimeframe })}
                    </Tag>
                  ) : (
                    <Tag>{t('chart.waiting', { tf: selectedTimeframe })}</Tag>
                  )}
                  {klines.length > 0 && klineError && chartEngine === 'lw' && (
                    <Tag tone="warn">{t('chart.history.refreshFailed', { error: klineError })}</Tag>
                  )}
                </span>

                {/* Timeframe Segmented Control */}
                {leftVizMode !== 'heatmap' && (
                  <div className="sf-seg" role="group" aria-label={t('execSections.deskTabs.timeframeGroup')}>
                    {TIMEFRAMES.map(({ tf, label, labelKey }) => {
                      const text = labelKey ? t(labelKey as any) : label!;
                      return (
                        <button
                          type="button"
                          key={tf}
                          onClick={() => setSelectedTimeframe(tf)}
                          aria-pressed={selectedTimeframe === tf}
                          className="tabular-nums !px-2 !py-0.5 text-[11.5px]"
                          title={t('chart.tf.switch', { tf: text })}
                        >
                          {text}
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Chart Engine Switcher */}
                {leftVizMode !== 'heatmap' && (
                  <div className="sf-seg" role="group" aria-label={t('execSections.deskTabs.engineGroup')}>
                    <button
                      type="button"
                      onClick={() => handleChartEngineChange('lw')}
                      aria-pressed={chartEngine === 'lw'}
                      className="inline-flex items-center gap-1 !px-2 !py-0.5 text-[11.5px]"
                      title={t('chart.engine.lwTitle')}
                    >
                      <Sparkles className="w-3 h-3" aria-hidden="true" />
                      <span>{t('chart.engine.lw')}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleChartEngineChange('tradingview')}
                      aria-pressed={chartEngine === 'tradingview'}
                      className="inline-flex items-center gap-1 !px-2 !py-0.5 text-[11.5px]"
                      title={t('chart.engine.tvTitle')}
                    >
                      <PenTool className="w-3 h-3" aria-hidden="true" />
                      <span>{t('chart.engine.tv')}</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Right Side: Position Lines Toggle + 3-Mode Split Selector + Quick Links */}
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={togglePositionLines}
                  aria-pressed={showPositionLines}
                  title={t('execSections.deskTabs.posLinesTitle')}
                  className={`px-2 py-1 text-[11.5px] border transition-colors inline-flex items-center gap-1 whitespace-nowrap cursor-pointer ${
                    showPositionLines && activePositionOverlay
                      ? 'bg-tide-soft text-tide border-tide-border font-medium'
                      : showPositionLines
                        ? 'bg-canvas text-ink-2 border-line-strong hover:bg-hover'
                        : 'bg-canvas text-ink-4 border-line hover:text-ink hover:bg-hover'
                  }`}
                >
                  <Crosshair className="w-3 h-3" aria-hidden="true" />
                  <span>{t('execSections.deskTabs.posLines')}</span>
                </button>

                <div role="tablist" aria-label={t('viz.cockpit.deckLabel')} className="flex items-center border border-line bg-canvas">
                  {([
                    { id: 'split' as LeftVizMode, label: t('viz.cockpit.modeSplit'), icon: Rows2 },
                    { id: 'candles' as LeftVizMode, label: t('viz.cockpit.modeCandles'), icon: CandlestickChart },
                    { id: 'heatmap' as LeftVizMode, label: t('viz.cockpit.modeHeatmap'), icon: Layers },
                  ]).map(item => {
                    const Icon = item.icon;
                    const active = leftVizMode === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => handleSetVizMode(item.id)}
                        className={`px-2.5 py-1 text-[11.5px] inline-flex items-center gap-1 transition-colors whitespace-nowrap cursor-pointer ${
                          active
                            ? 'bg-tide-soft text-tide font-semibold'
                            : 'text-ink-3 hover:text-ink hover:bg-hover'
                        }`}
                      >
                        <Icon className="w-3 h-3" aria-hidden="true" />
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </div>

                <a href="#/trading/observe" className="text-[11.5px] text-tide hover:underline whitespace-nowrap">
                  {t('viz.cockpit.openWorkbenchShort')}
                </a>
              </div>
            </div>
          </div>

          {/* K-Line & L2 Liquidity Heatmap Stack */}
          {leftVizMode !== 'heatmap' && (
            <div className="min-w-0">
              <CandleChart
                key={leftVizMode}
                embedded
                mainHeight={leftVizMode === 'split' ? 320 : 450}
                tvHeight={leftVizMode === 'split' ? 430 : 580}
                defaultSubPanes={leftVizMode === 'split' ? ['macd'] : ['macd', 'rsi']}
                chartEngine={chartEngine}
                onChartEngineChange={handleChartEngineChange}
                positionOverlay={activePositionOverlay}
                showPositionLines={showPositionLines}
              />
            </div>
          )}

          {leftVizMode !== 'candles' && (
            <div className="min-w-0">
              <OrderBookHeatmapPanel
                embedded
                canvasHeight={leftVizMode === 'split' ? 268 : 440}
                positionOverlay={activePositionOverlay}
                showPositionLines={showPositionLines}
                onLiveQuote={setLiveQuote}
              />
            </div>
          )}
        </div>

        {/* RIGHT COLUMN: Sticky High-Density Active Positions & Close Rail */}
        {!rightRailCollapsed && (
          <aside
            className="order-1 lg:order-2 w-full min-w-0 lg:sticky lg:top-3"
            aria-label={t('execSections.deskTabs.positions')}
          >
            <PositionsSection
              variant="rail"
              rows={normalizedRows}
              readable={positionsReadable}
              emptyMessage={positionsEmpty}
              activeSymbol={selectedSymbol}
              onSelectSymbol={handleInspectSymbol}
              liveQuote={liveQuote}
              liqRisk={liqRisk}
              stopDistanceUsdt={stopBuffer}
              onRefreshAfterTrade={handleRefreshAfterTrade}
              onOpenApiConfig={() => setShowApiConfigModal(true)}
            />
          </aside>
        )}
      </div>

      {/* 3. Full-Width Bottom Secondary Ledgers Drawer (Collapsed by default; click tab to expand) */}
      <div className="bg-surface border border-line min-w-0">
        <div className="px-4 py-2 flex flex-wrap items-center justify-between gap-2 border-b border-line/80 bg-canvas/40">
          <div role="tablist" aria-label={t('execSections.deskTabs.label')} className="flex flex-wrap items-center gap-1">
            {([
              { id: 'exits' as SecondaryLedgerTab, label: t('execSections.deskTabs.exits'), count: activeExitsCount > 0 ? activeExitsCount : null },
              { id: 'stream' as SecondaryLedgerTab, label: t('execSections.deskTabs.stream'), count: null },
              { id: 'ops' as SecondaryLedgerTab, label: t('execSections.deskTabs.ops'), count: null },
            ]).map(tab => {
              const active = bottomDrawerTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => toggleBottomDrawer(tab.id)}
                  className={`px-3 py-1.5 text-xs font-semibold transition-colors inline-flex items-center gap-1.5 cursor-pointer border ${
                    active
                      ? 'bg-tide-soft text-tide border-tide-border'
                      : 'border-transparent text-ink-3 hover:text-ink hover:bg-hover'
                  }`}
                >
                  <span>{tab.label}</span>
                  {tab.count !== null && (
                    <span className={`px-1.5 py-0.5 text-[10.5px] font-code tabular-nums ${active ? 'bg-tide text-on-accent' : 'bg-inset text-ink-3'}`}>
                      {tab.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-3">
            <a href="#/workflow" className="text-xs text-ink-3 hover:text-tide hover:underline whitespace-nowrap">
              {t('viz.cockpit.viewTopologyLink')}
            </a>
            {bottomDrawerTab !== null ? (
              <button
                type="button"
                onClick={() => setBottomDrawerTab(null)}
                className="sf-btn sf-btn-quiet sf-btn-sm text-xs"
              >
                <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{t('execSections.deskTabs.collapseLedger')}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setBottomDrawerTab('exits')}
                className="sf-btn sf-btn-quiet sf-btn-sm text-xs text-ink-3"
              >
                <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{t('execSections.deskTabs.expandLedger')}</span>
              </button>
            )}
          </div>
        </div>

        {bottomDrawerTab !== null && (
          <div role="tabpanel" className="p-4 sf-desk-ledger">
            {bottomDrawerTab === 'exits' && <ExperimentalTradingView mode="operations" />}
            {bottomDrawerTab === 'stream' && <ExecutionStreamSection />}
            {bottomDrawerTab === 'ops' && <OmsAutomationAndStopsPanel />}
          </div>
        )}
      </div>

      {/* Binance connection and IP diagnostic modal */}
      {showApiConfigModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-scrim backdrop-blur-[2px]">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="exec-api-title"
            className="sf-panel border border-line max-w-2xl w-full max-h-[90vh] overflow-y-auto min-w-0"
          >
            <div className="sf-panel-head">
              <div className="min-w-0">
                <h3 id="exec-api-title">{t('execApi.title')}</h3>
                <p className="sf-panel-meta">{t('execApi.subtitle')}</p>
              </div>
              <div className="sf-panel-actions">
                <button
                  onClick={() => setShowApiConfigModal(false)}
                  title={t('execApi.close')}
                  aria-label={t('execApi.close')}
                  className="sf-btn sf-btn-quiet sf-btn-sm"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>
            </div>

            <div className="space-y-5">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs text-ink-3 font-semibold">{t('execApi.egress')}</span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-code text-base font-semibold text-ink select-all break-all">
                      {binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || testResult?.detectedIp || '--'}
                    </span>
                    <button
                      onClick={() => copyIp(binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || testResult?.detectedIp)}
                      className="sf-btn sf-btn-action sf-btn-sm"
                    >
                      {copiedIp ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                      <span>{copiedIp ? t('execApi.copied') : t('execApi.copy')}</span>
                    </button>
                  </div>
                </div>

                <div className="sf-notice flex-col gap-1" data-tone="warn">
                  <div className="font-semibold flex items-center gap-1.5">
                    <AlertOctagon className="w-4 h-4" aria-hidden="true" />
                    <span>{t('execApi.whyTitle')}</span>
                  </div>
                  <p className="text-ink-2">
                    {t('execApi.why1')}<code className="font-code">request ip</code>{t('execApi.why2')}
                    <code className="font-code text-ink block break-all mt-1">
                      {testResult?.futuresStatus?.message || binanceAccount?.authError?.message || '--'}
                    </code>
                  </p>
                </div>
              </div>

              <div className="border-t border-line pt-4">
                <h4 className="sf-subhead mb-1">{t('execApi.steps')}</h4>
                <ol className="sf-rows list-none p-0 m-0 text-xs">
                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">1</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s1Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s1a')}<strong>Binance API Management</strong>{t('execApi.s1b')}
                      </div>
                    </div>
                  </li>
                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">2</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s2Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5 break-words">
                        {t('execApi.s2a')}<strong>{binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || '--'}</strong>{t('execApi.s2b')}
                      </div>
                    </div>
                  </li>
                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">3</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s3Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">{t('execApi.s3')}</div>
                    </div>
                  </li>
                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">4</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s4Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">{t('execApi.s4')}</div>
                    </div>
                  </li>
                </ol>
              </div>

              <div className="border-t border-line pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="sf-subhead">{t('execApi.probeTitle')}</h4>
                  <button
                    type="button"
                    onClick={async () => {
                      setIsTestingConn(true);
                      try {
                        const res = await apiFetch('/api/binance/test-connection');
                        const data = await res.json();
                        setTestResult(data);
                        await syncBinanceAccount();
                      } catch (e: any) {
                        setTestResult({ diagnosis: t('execApi.testError', { error: e.message }) });
                      } finally {
                        setIsTestingConn(false);
                      }
                    }}
                    disabled={isTestingConn}
                    className="sf-btn sf-btn-action sf-btn-sm"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isTestingConn ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
                    <span>{isTestingConn ? t('execApi.testing') : t('execApi.test')}</span>
                  </button>
                </div>

                {testResult && (
                  <div className="space-y-3 text-xs">
                    <div className="grid grid-cols-3 divide-x divide-line">
                      <div className="min-w-0 pr-2 sm:pr-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.ping')}</div>
                        <div className={`font-semibold mt-0.5 break-words ${testResult.ping ? 'text-up' : testResult.ping === false ? 'text-down' : 'text-ink-3'}`}>
                          {testResult.ping ? t('execApi.pingOk', { ms: testResult.pingLatencyMs ?? '--' }) : testResult.ping === false ? t('execApi.timeout') : '--'}
                        </div>
                      </div>
                      <div className="min-w-0 px-2 sm:px-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.spot')}</div>
                        <div className={`font-semibold mt-0.5 break-words ${testResult.spotStatus?.ok ? 'text-up' : testResult.spotStatus?.probed === false ? 'text-ink-3' : 'text-warn'}`}>
                          {testResult.spotStatus?.ok
                            ? 'OK'
                            : testResult.spotStatus?.probed === false || !testResult.spotStatus
                            ? t('execApi.notProbed')
                            : t('execApi.rejected', {
                                code: testResult.spotStatus?.code != null ? ` (${testResult.spotStatus.code})` : '',
                                message: testResult.spotStatus?.message ? `: ${testResult.spotStatus.message}` : '',
                              })}
                        </div>
                      </div>
                      <div className="min-w-0 pl-2 sm:pl-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.futures')}</div>
                        <div className={`font-semibold mt-0.5 break-words ${testResult.futuresStatus?.ok ? 'text-up' : testResult.futuresStatus?.probed === false ? 'text-ink-3' : 'text-down'}`}>
                          {testResult.futuresStatus?.ok
                            ? t('execApi.futuresOk')
                            : testResult.futuresStatus?.probed === false || !testResult.futuresStatus
                            ? t('execApi.notProbed')
                            : t('execApi.rejected', {
                                code: testResult.futuresStatus?.code != null ? ` (${testResult.futuresStatus.code})` : '',
                                message: testResult.futuresStatus?.message ? `: ${testResult.futuresStatus.message}` : '',
                              })}
                        </div>
                      </div>
                    </div>

                    <div className="border-t border-line pt-3 text-[13px] text-ink-2 break-words">
                      <span className="font-semibold text-ink">{t('execApi.diagnosis')}</span>
                      <span>{testResult.diagnosis || testResult.detail || '--'}</span>
                    </div>
                  </div>
                )}
              </div>

              <div className="border-t border-line pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="sf-subhead">{t('execApi.credTitle')}</h4>
                  <Tag tone={binanceAccount?.hasApiKey ? 'up' : 'warn'}>
                    {binanceAccount?.hasApiKey ? t('execApi.credInjected') : t('execApi.credMissing')}
                  </Tag>
                </div>

                <dl className="sf-kv text-xs">
                  <dt>{t('execApi.credMode')}</dt>
                  <dd className="break-words">{t('execApi.credModeValue')}</dd>
                  <dt>{t('execApi.masked')}</dt>
                  <dd className="font-code break-all">{binanceAccount?.apiKeyMasked || '--'}</dd>
                </dl>
                <p className="text-[13px] text-ink-3">{t('execApi.credNote')}</p>
              </div>

              <div className="flex justify-end border-t border-line pt-4">
                <button onClick={() => setShowApiConfigModal(false)} className="sf-btn sf-btn-secondary">
                  {t('execApi.close')}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
