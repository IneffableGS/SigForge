import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { ExecutionEnvironment } from '../types';
import { formatUsdt } from '../utils/math';
import {
  DROPDOWN_ESTIMATED_WIDTH,
  NAV_WORKBENCHES,
  clampMenuLeft,
  createHoverIntentScheduler,
  isSubPageActive,
  isWorkbenchActive,
} from '../utils/navMenu';
import type { Workbench } from '../utils/routes';
import { useI18n } from '../i18n';
import { LanguageSwitcher } from './LanguageSwitcher';
import { Bracketed } from './ui/Bracketed';
import { Ruler } from './ui/PageGrid';
import { useRiskLimits } from '../hooks/useRiskLimits';

/** The live chain's limits, read when the mainnet confirmation opens ("--" when unavailable). */
const LiveRiskRules: React.FC = () => {
  const { t } = useI18n();
  const { limits } = useRiskLimits();
  return (
    <>
      <div>{t('header.live.rule1', { pct: limits ? (limits.maxPositionPct * 100).toFixed(1) : '--' })}</div>
      <div>
        {t('header.live.rule2', {
          cap: limits?.maxNotionalHardCapUsdt != null ? formatUsdt(limits.maxNotionalHardCapUsdt, 0) : '--',
          lev: limits ? limits.maxLeverage : '--',
        })}
      </div>
    </>
  );
};
import {
  ShieldAlert,
  ShieldCheck,
  Play,
  RotateCcw,
  BarChart3,
  BookOpen,
  Cpu,
  Layers,
  Bell,
  Workflow,
  Brain,
  Sliders,
  Sigma,
  ScanSearch,
  FlaskConical,
  Award,
  LineChart,
  Bot,
  Activity,
  Terminal,
  ChevronDown,
  type LucideIcon,
} from 'lucide-react';

interface HeaderProps {
  activeTab: string;
  activeSub?: string | null;
  setActiveTab: (tab: string) => void;
}

const WORKBENCH_ICONS: Record<Workbench, LucideIcon> = {
  workflow: Workflow,
  trading: BarChart3,
  research: BookOpen,
  models: Cpu,
  governance: ShieldCheck,
  'data-layers': Layers,
  settings: Bell,
};

const SUB_ICONS: Record<string, LucideIcon> = {
  cockpit: BarChart3,
  council: Brain,
  execution: Sliders,
  overview: Workflow,
  factors: Sigma,
  discovery: ScanSearch,
  validation: FlaskConical,
  evidence: Award,
  literature: BookOpen,
  experiments: Cpu,
  backtests: LineChart,
  strategies: Bot,
  runs: Activity,
  attribution: BarChart3,
  audit: Terminal,
  alerts: Bell,
};

export const Header: React.FC<HeaderProps> = ({ activeTab, activeSub, setActiveTab }) => {
  const {
    selectedSymbol,
    environment,
    setEnvironment,
    safetyState,
    engageKillSwitch,
    resumeTrading,
    runAnalysis,
    isAnalyzing,
    setShowPipelineModal,
    backendConnected,
    certificationRecord,
    binanceAccount,
  } = useSigForge();
  const { t } = useI18n();

  const [showLiveConfirmModal, setShowLiveConfirmModal] = useState(false);
  const [showKillSwitchModal, setShowKillSwitchModal] = useState(false);
  const [killReason, setKillReason] = useState('');
  const [killError, setKillError] = useState<string | null>(null);
  const [killBusy, setKillBusy] = useState(false);

  const handleEnvChange = (env: ExecutionEnvironment) => {
    if (env === 'mainnet') {
      setShowLiveConfirmModal(true);
    } else {
      setEnvironment(env);
    }
  };

  const confirmLiveTrading = () => {
    setEnvironment('mainnet');
    setShowLiveConfirmModal(false);
  };

  // Risk weather: the horizon band takes its hue from the backend safety state.
  const weather =
    safetyState === 'NORMAL' ? 'clear' : safetyState === 'HALTED' ? 'dusk' : safetyState === 'UNKNOWN' ? 'unknown' : 'haze';
  const envOptions: { id: ExecutionEnvironment; label: string }[] = [
    { id: 'demo', label: t('header.envDemo') },
    { id: 'mainnet', label: t('header.envMainnet') },
  ];
  // The trading cockpit and its sub-views (same grouping as the nav highlight below).
  const onTradingCockpit = ['trading', 'overview', 'council', 'execution'].includes(activeTab);
  // Status line values carry their semantic colour; mainnet turns the whole environment item red.
  const envTone = environment === 'mainnet' ? 'text-down' : environment === 'demo' ? 'text-warn' : 'text-ink';
  const safetyTone = safetyState === 'NORMAL' ? 'text-up' : safetyState === 'HALTED' ? 'text-down' : 'text-warn';
  const accountTone = binanceAccount?.authenticated ? 'text-up' : binanceAccount?.connected ? 'text-warn' : 'text-ink-4';
  const accountValue = binanceAccount?.authenticated
    ? t('header.binanceAuthed', { wallet: formatUsdt(binanceAccount.totalWalletBalance), n: binanceAccount.positions.length })
    : binanceAccount?.connected
    ? binanceAccount.authError?.code === -2015
      ? t('header.binanceNeedWhitelist')
      : binanceAccount.reason?.startsWith('RATE_LIMIT')
      ? binanceAccount.rateLimitedUntil
        ? t('header.binanceRateLimitedUntil', {
            time: new Date(binanceAccount.rateLimitedUntil).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          })
        : t('header.binanceRateLimited')
      : t('header.binanceUnauthed')
    : t('header.binanceDisconnected');
  const navItems = NAV_WORKBENCHES;
  const navWrapRef = useRef<HTMLDivElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const triggerRefs = useRef<Partial<Record<Workbench, HTMLElement | null>>>({});
  const [openMenu, setOpenMenu] = useState<Workbench | null>(null);
  const [menuLeft, setMenuLeft] = useState<number>(0);

  const measureMenuLeft = useCallback((tabId: Workbench) => {
    const wrap = navWrapRef.current;
    const trigger = triggerRefs.current[tabId];
    if (!wrap || !trigger) return;
    const wrapRect = wrap.getBoundingClientRect();
    const trigRect = trigger.getBoundingClientRect();
    setMenuLeft(clampMenuLeft(trigRect.left - wrapRect.left, DROPDOWN_ESTIMATED_WIDTH, wrap.clientWidth));
  }, []);

  const openMenuNow = useCallback(
    (tabId: Workbench | null) => {
      if (tabId !== null) measureMenuLeft(tabId);
      setOpenMenu(tabId);
    },
    [measureMenuLeft],
  );

  const scheduler = useMemo(() => createHoverIntentScheduler(openMenuNow), [openMenuNow]);
  useEffect(() => () => scheduler.dispose(), [scheduler]);

  useEffect(() => {
    if (!openMenu) return;
    const onResize = () => measureMenuLeft(openMenu);
    const onPointerDown = (e: PointerEvent) => {
      if (navWrapRef.current && !navWrapRef.current.contains(e.target as Node)) {
        scheduler.closeNow();
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') scheduler.closeNow();
    };
    window.addEventListener('resize', onResize);
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('resize', onResize);
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [openMenu, measureMenuLeft, scheduler]);

  const activeDropdown = openMenu ? navItems.find(item => item.id === openMenu && item.subs.length > 0) ?? null : null;

  return (
    <>
      <header className="sticky top-0 z-40">
        {/* Horizon band: identity, environment, risk weather and the controls that act on the whole system */}
        <div className="sf-horizon" data-weather={weather}>
          {/* Status line, after the owner's reference header (gaki-portfolio.vercel.app): plain uppercase
              mono items, values in brackets, a dotted box on hover. At xl the identity sits in the first
              third of the page grid and the status items spread across the other two. */}
          <div className="sf-status-line max-w-[1480px] mx-auto px-[var(--page-gutter)] py-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <div className="flex items-center min-w-0 shrink-0">
              <span className="sf-chrome-item font-display text-[19px] leading-4 font-semibold tracking-[-0.01em] normal-case">SigForge</span>
              <span className="sf-chrome-item text-ink-4">Alpha OS</span>
              <span className="sf-chrome-item">
                <Bracketed label="API" tone={backendConnected ? 'text-up' : 'text-warn'}>
                  {backendConnected ? t('header.apiLive') : t('header.initializing')}
                </Bracketed>
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-x-0.5 min-w-0">
              {/* Research UI (`npm run dev:research`): this page talks to the analysis backend, not the
                  trading runtime; iris marks model suggestions (DESIGN.md "The Iris Quarantine Rule"). */}
              {import.meta.env.MODE === 'research' && (
                <span className="sf-chrome-item" title={t('header.backendResearchTitle')}>
                  <Bracketed label={t('header.backend')} tone="text-sim">
                    {t('header.backendResearch')}
                  </Bracketed>
                </span>
              )}

              {/* Execution environment: choosing mainnet still goes through the confirmation modal */}
              <label className={`sf-chrome-item sf-chrome-link cursor-pointer ${environment === 'mainnet' ? 'text-down' : ''}`}>
                <Bracketed label={t('header.env')} tone={envTone}>
                  <select
                    value={environment}
                    onChange={e => handleEnvChange(e.target.value as ExecutionEnvironment)}
                    aria-label={t('header.env')}
                    className="sf-chrome-select"
                  >
                    {envOptions.map(opt => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </Bracketed>
              </label>

              {/* Account truth: opens the execution view */}
              <button
                type="button"
                onClick={() => setActiveTab('execution')}
                className="sf-chrome-item sf-chrome-link hidden sm:inline-flex"
                title={
                  binanceAccount?.authenticated
                    ? t('header.binanceAuthTitle', { wallet: formatUsdt(binanceAccount.totalWalletBalance) })
                    : binanceAccount?.authError?.message || t('header.binanceStatusTitle')
                }
              >
                <Bracketed label="Binance" tone={accountTone}>
                  {accountValue}
                </Bracketed>
              </button>

              <span className="sf-chrome-item hidden xl:inline-flex" title={t('header.candidateTitle')}>
                <Bracketed label={t('header.candidate')} tone="text-warn">
                  {certificationRecord?.status ?? 'NONE'}
                </Bracketed>
              </span>

              <LanguageSwitcher />

              <span className="sf-chrome-item">
                <Bracketed label={t('header.safety')} tone={safetyTone}>
                  {safetyState}
                </Bracketed>
              </span>

              <button
                type="button"
                onClick={() => {
                  setKillReason('');
                  setKillError(null);
                  setShowKillSwitchModal(true);
                }}
                disabled={safetyState === 'UNKNOWN'}
                className={`sf-chrome-item sf-chrome-link ${
                  safetyState === 'UNKNOWN' ? 'text-ink-4 cursor-not-allowed' : safetyState === 'HALTED' ? 'text-up' : 'text-down'
                }`}
                title={
                  safetyState === 'UNKNOWN'
                    ? t('header.killUnknownTitle')
                    : import.meta.env.MODE === 'research'
                      ? t('header.killTitleResearch')  // another store: it does not control the experimental trader
                      : t('header.killTitle')
                }
              >
                {safetyState === 'HALTED' ? t('header.resumeTrading') : t('header.killSwitch')}
              </button>
            </div>
          </div>

          {/* Workbench navigation and analysis actions, still on the horizon */}
          <div className="max-w-[1480px] mx-auto px-[var(--page-gutter)] h-12 flex items-center gap-3">
            <div ref={navWrapRef} className="relative flex items-center min-w-0 flex-1">
              <nav aria-label="SigForge" className="sf-scroll-fade flex items-center gap-0.5 overflow-x-auto -mx-1 px-1 min-w-0">
                {navItems.map(tab => {
                  const Icon = WORKBENCH_ICONS[tab.id];
                  const hasSubs = tab.subs.length > 0;
                  const isTabActive = isWorkbenchActive(tab.id, activeTab);
                  const isExpanded = openMenu === tab.id;
                  const labelText = t(tab.labelKey);
                  return (
                    <div
                      key={tab.id}
                      ref={el => {
                        triggerRefs.current[tab.id] = el;
                      }}
                      onPointerEnter={e => {
                        if (e.pointerType === 'mouse') {
                          scheduler.onEnterTab(tab.id, hasSubs, openMenu !== null);
                        }
                      }}
                      onPointerLeave={e => {
                        if (e.pointerType === 'mouse') {
                          scheduler.onLeave();
                        }
                      }}
                      className={`inline-flex items-center rounded-md transition-colors shrink-0 ${
                        isTabActive
                          ? 'bg-hover text-ink ring-1 ring-line-strong'
                          : isExpanded
                          ? 'bg-hover text-ink'
                          : 'text-ink-3 hover:text-ink hover:bg-hover'
                      }`}
                    >
                      <button
                        type="button"
                        aria-current={isTabActive ? 'page' : undefined}
                        onClick={() => {
                          scheduler.closeNow();
                          setActiveTab(tab.id);
                        }}
                        onKeyDown={e => {
                          if (e.key === 'ArrowDown' && hasSubs) {
                            e.preventDefault();
                            openMenuNow(tab.id);
                            requestAnimationFrame(() => {
                              dropdownRef.current?.querySelector<HTMLButtonElement>('button')?.focus();
                            });
                          }
                        }}
                        className={`flex items-center gap-1 min-h-8 ${hasSubs ? 'pl-2.5 pr-1' : 'px-2.5'} text-[13px] font-medium whitespace-nowrap`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${isTabActive ? 'text-tide' : ''}`} strokeWidth={1.8} aria-hidden="true" />
                        <span>{labelText}</span>
                      </button>
                      {hasSubs && (
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          aria-haspopup="menu"
                          aria-label={t('header.nav.submenuToggle', { label: labelText })}
                          onClick={e => {
                            e.stopPropagation();
                            if (isExpanded) {
                              scheduler.closeNow();
                            } else {
                              openMenuNow(tab.id);
                            }
                          }}
                          className="inline-flex items-center justify-center min-h-8 pr-1.5 pl-0.5 text-ink-4 hover:text-ink"
                        >
                          <ChevronDown
                            className={`w-3.5 h-3.5 transition-transform duration-150 ${isExpanded ? 'rotate-180 text-tide' : ''}`}
                            strokeWidth={1.8}
                            aria-hidden="true"
                          />
                        </button>
                      )}
                    </div>
                  );
                })}
              </nav>

              {activeDropdown && (
                <div
                  ref={dropdownRef}
                  role="menu"
                  aria-label={t(activeDropdown.labelKey)}
                  onPointerEnter={() => scheduler.onEnterPanel()}
                  onPointerLeave={e => {
                    if (e.pointerType === 'mouse') scheduler.onLeave();
                  }}
                  style={{ left: menuLeft }}
                  className="sf-nav-dropdown absolute top-full z-50 pt-1.5 max-w-[calc(100vw-2*var(--page-gutter))]"
                >
                  <div className="min-w-[216px] w-[228px] rounded-xl bg-surface-raised ring-1 ring-line-strong shadow-lg p-1.5">
                    {activeDropdown.subs.map(sub => {
                      const SubIcon = SUB_ICONS[sub.id] ?? WORKBENCH_ICONS[activeDropdown.id];
                      const active = isSubPageActive(activeDropdown.id, sub.id, activeTab, activeSub);
                      const subLabelKey =
                        activeDropdown.id === 'models' && sub.id === 'strategies'
                          ? (environment === 'mainnet' ? 'app.models.strategiesMainnet' : 'app.models.strategiesDemo')
                          : sub.labelKey;
                      return (
                        <button
                          key={sub.id}
                          type="button"
                          role="menuitem"
                          aria-current={active ? 'page' : undefined}
                          onClick={() => {
                            scheduler.closeNow();
                            setActiveTab(`${activeDropdown.id}/${sub.id}`);
                          }}
                          className={`w-full flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors ${
                            active
                              ? 'bg-tide-soft text-ink font-semibold'
                              : 'text-ink-2 font-medium hover:bg-hover hover:text-ink'
                          }`}
                        >
                          <SubIcon className={`w-4 h-4 shrink-0 ${active ? 'text-tide' : 'text-ink-3'}`} strokeWidth={1.8} aria-hidden="true" />
                          <span className="truncate">{t(subLabelKey)}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
            {/* Analysis actions act on the cockpit's symbol, so they live only on the trading cockpit. */}
            {onTradingCockpit && (
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => runAnalysis(undefined, true)}
                disabled={isAnalyzing}
                className="sf-btn sf-btn-primary sf-btn-sm"
                title={t('header.runTitle', { symbol: selectedSymbol })}
                aria-label={t('header.run')}
              >
                {isAnalyzing ? <RotateCcw className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> : <Play className="w-3.5 h-3.5 fill-current" aria-hidden="true" />}
                <span className="hidden min-[1440px]:inline">{isAnalyzing ? t('header.analyzing') : t('header.run')}</span>
              </button>
              <button
                type="button"
                onClick={() => setShowPipelineModal(true)}
                className="sf-btn sf-btn-secondary sf-btn-sm w-8 px-0"
                title={t('header.hudTitle')}
                aria-label={t('header.hudTitle')}
              >
                <Layers className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
            )}
          </div>
        </div>
        {/* The ruler under the header: the page grid's column ticks (DESIGN.md "Background Grid") */}
        <Ruler edge="bottom" />
      </header>

      {/* Confirmation modal for mainnet live (decision records: ADR-0002, ADR-0205) */}
      {showLiveConfirmModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div role="dialog" aria-modal="true" aria-labelledby="sf-live-title" className="bg-surface-raised ring-1 ring-down-border rounded-2xl max-w-md w-full p-7 shadow-2xl">
            <div className="flex items-start gap-3 mb-4">
              <ShieldAlert className="w-6 h-6 mt-1 shrink-0 text-down" aria-hidden="true" />
              <div className="min-w-0">
                <h3 id="sf-live-title">{t('header.live.title')}</h3>
                <p className="text-xs text-down">{t('header.live.subtitle')}</p>
              </div>
            </div>

            <p className="text-xs text-ink-2 mb-4 leading-relaxed">
              {t('header.live.bodyBefore')}<strong>{t('header.live.bodyStrong')}</strong>{t('header.live.bodyAfter')}
            </p>

            <div className="sf-notice flex-col gap-1 mb-6" data-tone="down">
              <LiveRiskRules />
              <div>{t('header.live.rule3')}</div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowLiveConfirmModal(false)}
                className="sf-btn sf-btn-quiet"
              >
                {t('header.live.cancel')}
              </button>
              <button
                type="button"
                onClick={confirmLiveTrading}
                className="sf-btn sf-btn-danger"
              >
                {t('header.live.confirm')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Kill switch / resume modal (backend SafetyStateMachine) */}
      {showKillSwitchModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div role="dialog" aria-modal="true" aria-labelledby="sf-kill-title" className="bg-surface-raised ring-1 ring-down-border rounded-2xl max-w-md w-full p-7 shadow-2xl">
            <h3 id="sf-kill-title" className="mb-1">
              {safetyState === 'HALTED' ? t('header.kill.resumeTitle') : t('header.kill.engageTitle')}
            </h3>
            <p className="text-xs text-ink-3 mb-4">
              {safetyState === 'HALTED'
                ? t('header.kill.resumeHint')
                : t('header.kill.engageHint')}
            </p>
            {import.meta.env.MODE === 'research' && (
              <p className="text-xs text-warn mb-4">{t('header.kill.researchNote')}</p>
            )}
            <label className="sf-label" htmlFor="kill-reason">
              {t('header.kill.reason')}
            </label>
            <textarea
              id="kill-reason"
              value={killReason}
              onChange={(e) => setKillReason(e.target.value)}
              rows={3}
              className="sf-field mb-3"
            />
            {killError && (
              <p className="text-xs text-down mb-3 break-words" role="alert">
                {killError}
              </p>
            )}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowKillSwitchModal(false)}
                className="sf-btn sf-btn-quiet"
              >
                {t('common.actions.cancel')}
              </button>
              <button
                type="button"
                disabled={killBusy || killReason.trim() === ''}
                onClick={async () => {
                  setKillBusy(true);
                  setKillError(null);
                  const reason = killReason.trim();
                  try {
                    const result =
                      safetyState === 'HALTED'
                        ? await resumeTrading(reason)
                        : await engageKillSwitch(reason);
                    if (result.ok) {
                      setShowKillSwitchModal(false);
                    } else {
                      setKillError(result.error ?? t('header.kill.unknownError'));
                    }
                  } catch (e) {
                    setKillError(e instanceof Error ? e.message : String(e));
                  } finally {
                    setKillBusy(false);
                  }
                }}
                className={`sf-btn ${safetyState === 'HALTED' ? 'sf-btn-primary' : 'sf-btn-danger'}`}
              >
                {safetyState === 'HALTED' ? t('header.kill.confirmResume') : t('header.kill.confirmKill')}
              </button>
            </div>
          </div>
        </div>
      )}

    </>
  );
};
