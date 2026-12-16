import React, { useState, useEffect, useRef } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { useStrategyDesk } from '../hooks/useStrategyDesk';
import { useTraderStatus } from '../hooks/useTraderStatus';
import { formatUsdt, isNum } from '../utils/math';
import { Check, X, AlertOctagon, Clock, RefreshCw, Copy, Settings, ChevronDown, ChevronUp, CandlestickChart } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { accountStatusKey, positionModeLabelKey } from '../utils/approval';
import { useI18n } from '../i18n';
import type { MarketSymbol } from '../types';
import { SimBadge } from './ui/SimBadge';
import { CrosshairCorners } from './ui/CrosshairCorners';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { CandleChart } from './CandleChart';
import { OrderBookHeatmapPanel } from './visualizations/OrderBookHeatmapPanel';
import { ExperimentalTradingView } from './ExperimentalTradingView';
import { PositionsSection } from './execution/PositionsSection';
import { ExecutionStreamSection } from './execution/ExecutionStreamSection';
import { OmsAutomationAndStopsPanel } from './execution/LiveDeskOpsPanels';

type DeskBottomTab = 'positions' | 'exits' | 'stream' | 'ops';
type CockpitVizTab = 'candles' | 'heatmap';

const CHART_COLLAPSE_KEY = 'sigforge_desk_chart_collapsed';

export const ExecutionPanel: React.FC = () => {
  const {
    environment,
    safetyState,
    binanceAccount,
    positions,
    selectedSymbol,
    setSelectedSymbol,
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
  const activeExitsCount = (desk.view?.exits?.levels ?? []).filter(lv => lv.state === 'open' || lv.state === 'monitor_only').length;

  const openPositionsCount = mainnet
    ? binanceAccount?.authenticated
      ? positions.length
      : null
    : demoStatus.loaded && !demoStatus.error
      ? demoStatus.positions.length
      : null;

  const totalUnrealizedPnl = mainnet
    ? binanceAccount?.authenticated && positions.length > 0
      ? positions.reduce((acc, p) => acc + (isNum(p.unrealizedPnlUsdt) ? p.unrealizedPnlUsdt : 0), 0)
      : binanceAccount?.authenticated
        ? 0
        : null
    : demoStatus.loaded && !demoStatus.error
      ? demoStatus.positions.reduce((acc, p) => acc + (isNum(p.unrealized_usdt) ? p.unrealized_usdt : 0), 0)
      : null;

  // The sizing capital shown when the account does not authenticate: set by the operator, or the last
  // wallet balance read before it stopped (stale, real), never presented as the other.
  const manualCapital = userAccountEquity !== null && userAccountEquityOrigin?.kind === 'manual';
  const staleCapital = userAccountEquity !== null && userAccountEquityOrigin?.kind === 'account';
  // The IP whitelist steps apply only when Binance refused the key (-2015) or named the rejected IP; a network
  // failure (URLError, timeout) is not fixed by whitelisting anything.
  const ipRejected =
    binanceAccount?.authError?.code === -2015 || !!(binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp);

  const [activeBottomTab, setActiveBottomTab] = useState<DeskBottomTab>('positions');
  const [cockpitVizTab, setCockpitVizTab] = useState<CockpitVizTab>('candles');
  const [chartCollapsed, setChartCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(CHART_COLLAPSE_KEY) === '1';
    } catch {
      return false;
    }
  });
  const chartWrapRef = useRef<HTMLDivElement>(null);

  const toggleChartCollapsed = () => {
    setChartCollapsed(prev => {
      const next = !prev;
      try {
        localStorage.setItem(CHART_COLLAPSE_KEY, next ? '1' : '0');
      } catch {}
      return next;
    });
  };

  const handleInspectSymbol = (sym: string) => {
    setSelectedSymbol(sym as MarketSymbol);
    if (chartCollapsed) {
      setChartCollapsed(false);
      try {
        localStorage.setItem(CHART_COLLAPSE_KEY, '0');
      } catch {}
    }
    window.requestAnimationFrame(() => {
      chartWrapRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
  };

  const [isSyncingBinance, setIsSyncingBinance] = useState<boolean>(false);
  const [isEditingEquity, setIsEditingEquity] = useState<boolean>(false);
  const [equityInput, setEquityInput] = useState<string>(userAccountEquity !== null ? userAccountEquity.toString() : '');

  // Binance Connection & IP Diagnostic Modal State
  const [showApiConfigModal, setShowApiConfigModal] = useState<boolean>(false);
  const [syncToast, setSyncToast] = useState<{ type: 'success' | 'error' | 'info'; message: string } | null>(null);
  // DESIGN.md: The Real-Result Toast Rule: a success clears itself after 4 s, an error stays until dismissed.
  useEffect(() => {
    if (syncToast?.type !== 'success') return;
    const timer = window.setTimeout(() => setSyncToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [syncToast]);
  const [testResult, setTestResult] = useState<any>(null);
  const [isTestingConn, setIsTestingConn] = useState<boolean>(false);
  const [copiedIp, setCopiedIp] = useState<boolean>(false);
  // Clipboard writes can be refused (permissions, insecure context): only a written IP reads "copied".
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
          setSyncToast({
            type: 'success',
            message: t('execAccount.toast.futuresOk'),
          });
        } else if (data.futuresStatus?.probed === false) {
          setSyncToast({
            type: 'info',
            message: t('execAccount.toast.notProbed', { reason: data.futuresStatus?.message || data.diagnosis || t('execAccount.toast.noCreds') }),
          });
        } else if (data.futuresStatus?.code === -2015) {
          const targetIp = data.rejectedIp || data.detectedIp || '--';
          setSyncToast({
            type: 'error',
            message: t('execAccount.toast.rejected2015', { ip: targetIp }),
          });
        } else if (!data.futuresStatus?.ok && data.futuresStatus?.message) {
          setSyncToast({
            type: 'error',
            message: t('execAccount.toast.futuresError', { code: data.futuresStatus?.code != null ? ` ${data.futuresStatus.code}` : '', message: data.futuresStatus.message }),
          });
        } else {
          setSyncToast({
            type: 'info',
            message: data.diagnosis || t('execAccount.toast.latest'),
          });
        }
      }
    } catch (err: any) {
      setSyncToast({ type: 'error', message: t('execAccount.toast.connError', { error: err.message }) });
    } finally {
      setIsSyncingBinance(false);
    }
  };

  return (
    <div className="space-y-5 min-w-0">
      {/* 1. Compact account & risk status strip */}
      <section className="sf-panel relative px-5 py-4 space-y-3" data-rail="" aria-label={t(environment === 'mainnet' ? 'execAccount.titleMainnet' : 'execAccount.titleDemo')}>
        <CrosshairCorners />
        <div className="flex flex-wrap items-center justify-between gap-3">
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
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={toggleChartCollapsed}
              aria-expanded={!chartCollapsed}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <CandlestickChart className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{chartCollapsed ? t('execSections.deskTabs.showChart') : t('execSections.deskTabs.hideChart')}</span>
              {chartCollapsed ? <ChevronDown className="w-3 h-3" aria-hidden="true" /> : <ChevronUp className="w-3 h-3" aria-hidden="true" />}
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

        {/* Unified compact 6-item account & risk bar */}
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

        {/* Diagnostic banner when Binance auth failed (for example -2015) */}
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
              <button
                onClick={() => setShowApiConfigModal(true)}
                className="sf-btn sf-btn-secondary sf-btn-sm"
              >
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
                {binanceAccount?.authError?.diagnosticHelp ||
                  t('execAccount.diag.tip')}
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

      {/* 2. Linked & collapsible real-time market visualization deck (L2 Heatmap / Candles / Asset Network / Forecast) */}
      <div ref={chartWrapRef} className="scroll-mt-20 space-y-3">
        {chartCollapsed ? (
          <div className="sf-panel px-5 py-3 flex flex-wrap items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2 text-xs text-ink-3">
              <CandlestickChart className="w-4 h-4 text-ink-4 shrink-0" aria-hidden="true" />
              <span>{t('execSections.deskTabs.chartCollapsedHint', { symbol: selectedSymbol })}</span>
            </span>
            <button type="button" onClick={toggleChartCollapsed} className="sf-btn sf-btn-secondary sf-btn-sm">
              <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{t('execSections.deskTabs.showChart')}</span>
            </button>
          </div>
        ) : (
          <>
            <div className="border-y border-line bg-surface px-5 py-2.5 flex flex-wrap items-center justify-between gap-3">
              <div role="tablist" aria-label={t('viz.cockpit.deckLabel')} className="flex flex-wrap items-center gap-1">
                {([
                  { id: 'candles' as CockpitVizTab, label: t('viz.cockpit.tabCandles') },
                  { id: 'heatmap' as CockpitVizTab, label: t('viz.cockpit.tabHeatmap') },
                ]).map(tab => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={cockpitVizTab === tab.id}
                    onClick={() => setCockpitVizTab(tab.id)}
                    className={`px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap ${
                      cockpitVizTab === tab.id
                        ? 'bg-tide-soft text-tide border border-tide-border'
                        : 'text-ink-3 hover:text-ink hover:bg-hover border border-transparent'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-4">
                <a
                  href="#/trading/observe"
                  className="text-xs text-tide hover:underline whitespace-nowrap"
                >
                  {t('viz.cockpit.openWorkbenchLink')}
                </a>
                <a
                  href="#/workflow"
                  className="text-xs text-ink-3 hover:text-tide hover:underline whitespace-nowrap"
                >
                  {t('viz.cockpit.viewTopologyLink')}
                </a>
              </div>
            </div>

            {cockpitVizTab === 'candles' && <CandleChart />}
            {cockpitVizTab === 'heatmap' && <OrderBookHeatmapPanel />}
          </>
        )}
      </div>

      {/* 3. Standard exchange bottom tabs (Positions / Protective Exits / Fills & Orders / Risk & Ops) */}
      <div className="space-y-4">
        <div role="tablist" aria-label={t('execSections.deskTabs.label')} className="border-b border-line flex flex-wrap items-center gap-1">
          {([
            {
              id: 'positions' as DeskBottomTab,
              label: t('execSections.deskTabs.positions'),
              count: openPositionsCount,
            },
            {
              id: 'exits' as DeskBottomTab,
              label: t('execSections.deskTabs.exits'),
              count: activeExitsCount > 0 ? activeExitsCount : null,
            },
            {
              id: 'stream' as DeskBottomTab,
              label: t('execSections.deskTabs.stream'),
              count: null,
            },
            {
              id: 'ops' as DeskBottomTab,
              label: t('execSections.deskTabs.ops'),
              count: null,
            },
          ]).map(tab => {
            const active = activeBottomTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveBottomTab(tab.id)}
                className={`px-4 py-2.5 text-[13px] font-semibold border-b-2 -mb-px transition-colors inline-flex items-center gap-2 cursor-pointer ${
                  active
                    ? 'border-ink text-ink'
                    : 'border-transparent text-ink-3 hover:text-ink'
                }`}
              >
                <span>{tab.label}</span>
                {tab.count !== null && (
                  <span className={`px-1.5 py-0.5 text-[11px] rounded tabular-nums ${active ? 'bg-ink text-canvas' : 'bg-inset text-ink-3'}`}>
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div role="tabpanel" className="sf-desk-ledger">
          {activeBottomTab === 'positions' && (
            <PositionsSection activeSymbol={selectedSymbol} onSelectSymbol={handleInspectSymbol} />
          )}
          {activeBottomTab === 'exits' && <ExperimentalTradingView mode="operations" />}
          {activeBottomTab === 'stream' && <ExecutionStreamSection />}
          {activeBottomTab === 'ops' && <OmsAutomationAndStopsPanel />}
        </div>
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
            {/* Modal header */}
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
              {/* Core diagnostic status */}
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

              {/* 4-step resolution guide */}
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
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s3')}
                      </div>
                    </div>
                  </li>

                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">4</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s4Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s4')}
                      </div>
                    </div>
                  </li>
                </ol>
              </div>

              {/* Test connection suite */}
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

              {/* API key credentials status (server-side .env injection) */}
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
                <p className="text-[13px] text-ink-3">
                  {t('execApi.credNote')}
                </p>
              </div>

              {/* Modal footer */}
              <div className="flex justify-end border-t border-line pt-4">
                <button
                  onClick={() => setShowApiConfigModal(false)}
                  className="sf-btn sf-btn-secondary"
                >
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
