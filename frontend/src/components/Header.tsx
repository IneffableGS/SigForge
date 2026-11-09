import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol, ExecutionEnvironment } from '../types';
import { formatUsdt, formatPercent } from '../utils/math';
import { useI18n } from '../i18n';
import { LanguageSwitcher } from './LanguageSwitcher';
import {
  ShieldAlert,
  ShieldCheck,
  Activity,
  Play,
  RotateCcw,
  Sliders,
  Terminal,
  Radio,
  BarChart3,
  BookOpen,
  Cpu,
  Layers,
  Flame,
  Sparkles,
  TrendingUp,
  Search,
  Check,
  X,
  Bell,
  ArrowRight,
  ChevronDown,
  Workflow,
} from 'lucide-react';

interface HeaderProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  onNavigateToScanner?: () => void;
  onNavigateToExecution?: () => void;
}

export const Header: React.FC<HeaderProps> = ({ activeTab, setActiveTab, onNavigateToScanner, onNavigateToExecution }) => {
  const {
    selectedSymbol,
    setSelectedSymbol,
    marketSnapshots,
    environment,
    setEnvironment,
    safetyState,
    engageKillSwitch,
    resumeTrading,
    triggerEmergencyFlatten,
    runAnalysis,
    isAnalyzing,
    runUniverseScan,
    isScanningUniverse,
    showPipelineModal,
    setShowPipelineModal,
    latestAnalysis,
    positions,
    backendConnected,
    certificationRecord,
    binanceAccount,
    availableSymbols,
    poolStats,
  } = useSigForge();
  const { t } = useI18n();
  const mainnetExternalOnly = t('safety.mainnetExternalOnly');

  const [showLiveConfirmModal, setShowLiveConfirmModal] = useState(false);
  const [showFlattenConfirmModal, setShowFlattenConfirmModal] = useState(false);
  const [showKillSwitchModal, setShowKillSwitchModal] = useState(false);
  const [killReason, setKillReason] = useState('');
  const [killError, setKillError] = useState<string | null>(null);
  const [killBusy, setKillBusy] = useState(false);
  const [showSymbolSearchModal, setShowSymbolSearchModal] = useState(false);
  const [symbolSearchQuery, setSymbolSearchQuery] = useState('');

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
  const totalUnrealized = positions.reduce((acc, p) => acc + p.unrealizedPnlUsdt, 0);
  const envOptions: { id: ExecutionEnvironment; label: string; active: string; idle: string }[] = [
    { id: 'paper', label: t('header.envPaper'), active: 'bg-surface text-slate-100 shadow-sm ring-1 ring-slate-800', idle: 'text-slate-400 hover:text-slate-100' },
    { id: 'demo', label: t('header.envDemo'), active: 'bg-surface text-amber-300 shadow-sm ring-1 ring-amber-800', idle: 'text-slate-400 hover:text-slate-100' },
    { id: 'mainnet', label: t('header.envMainnet'), active: 'bg-rose-600 text-white shadow-sm', idle: 'text-rose-400 hover:text-rose-300' },
  ];
  const navItems = [
    { id: 'workflow', label: t('header.nav.workflow'), icon: Workflow },
    { id: 'trading', label: t('header.nav.trading'), icon: BarChart3 },
    { id: 'research', label: t('header.nav.research'), icon: BookOpen },
    { id: 'models', label: t('header.nav.models'), icon: Cpu },
    { id: 'governance', label: t('header.nav.governance'), icon: ShieldCheck },
    { id: 'data-layers', label: t('header.nav.dataLayers'), icon: Layers },
    { id: 'settings', label: t('header.nav.settings'), icon: Bell },
  ];

  return (
    <>
      <header className="sticky top-0 z-40 shadow-[0_1px_0_var(--color-line)]">
        {/* Horizon band: identity, environment, risk weather and the controls that act on the whole system */}
        <div className="sf-horizon" data-weather={weather}>
          <div className="max-w-[1480px] mx-auto px-4 sm:px-6 min-h-14 py-2 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs">
            <div className="flex items-center gap-2.5 shrink-0">
              <div className="w-9 h-9 rounded-xl bg-slate-100 flex items-center justify-center shadow-sm">
                <Cpu className="w-[18px] h-[18px] text-slate-950" strokeWidth={1.8} />
              </div>
              <div className="leading-tight">
                <div className="flex items-baseline gap-1.5">
                  <span className="text-[15px] font-semibold tracking-[-0.01em] text-slate-100">SigForge</span>
                  <span className="text-[11px] font-medium text-slate-400">Alpha OS</span>
                </div>
                <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                  <span className={`inline-block w-1.5 h-1.5 rounded-full ${backendConnected ? 'bg-emerald-500 animate-breathe' : 'bg-amber-500 animate-breathe'}`} />
                  <span>{backendConnected ? t('header.apiLive') : t('header.initializing')}</span>
                </div>
              </div>
            </div>

            {/* Execution environment: a segmented control, mainnet always reads as danger */}
            <div
              role="group"
              aria-label={t('header.env')}
              className="hidden md:flex items-center gap-0.5 p-1 rounded-full bg-white/55 ring-1 ring-white/70 backdrop-blur-sm ml-2"
            >
              <span className="flex items-center gap-1 pl-2 pr-1 text-[11px] font-medium text-slate-400">
                <Radio className="w-3 h-3" /> {t('header.env')}
              </span>
              {envOptions.map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  aria-pressed={environment === opt.id}
                  onClick={() => handleEnvChange(opt.id)}
                  className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors ${environment === opt.id ? opt.active : opt.idle}`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="flex-1" />

            {/* Account and authority truth */}
            <button
              type="button"
              onClick={() => setActiveTab('execution')}
              className={`hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium ring-1 transition-colors ${
                binanceAccount?.authenticated
                  ? 'bg-white/70 text-emerald-300 ring-emerald-800 hover:bg-surface'
                  : binanceAccount?.connected
                  ? 'bg-white/70 text-amber-300 ring-amber-800 hover:bg-surface'
                  : 'bg-white/55 text-slate-400 ring-white/70 hover:bg-surface'
              }`}
              title={
                binanceAccount?.authenticated
                  ? t('header.binanceAuthTitle', { wallet: formatUsdt(binanceAccount.totalWalletBalance) })
                  : binanceAccount?.authError?.message || t('header.binanceStatusTitle')
              }
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  binanceAccount?.authenticated
                    ? 'bg-emerald-500'
                    : binanceAccount?.connected
                    ? 'bg-amber-500 animate-breathe'
                    : 'bg-slate-600'
                }`}
              />
              <span className="font-semibold">
                {binanceAccount?.authenticated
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
                  : t('header.binanceDisconnected')}
              </span>
            </button>
            <span
              className="hidden xl:inline-flex items-center px-2.5 py-1 rounded-full bg-white/55 ring-1 ring-amber-800 text-[11px] font-semibold text-amber-300"
              title={t('header.candidateTitle')}
            >
              {t('header.candidate', { status: certificationRecord?.status ?? 'NONE' })}
            </span>
            <span
              className="hidden 2xl:inline-flex items-center px-2.5 py-1 rounded-full bg-white/55 ring-1 ring-rose-800 text-[11px] font-semibold text-rose-300"
              title={t('header.realTradingTitle')}
            >
              {t('header.realTrading')}
            </span>

            <LanguageSwitcher />

            {/* Safety cluster: environment (compact, small screens), state, kill switch, emergency flatten */}
            <div className="flex items-center gap-1.5">
              <label className="md:hidden relative flex items-center">
                <span className="sr-only">{t('header.env')}</span>
                <select
                  value={environment}
                  onChange={e => handleEnvChange(e.target.value as ExecutionEnvironment)}
                  className={`appearance-none pl-3 pr-7 py-1.5 rounded-full text-[11px] font-semibold ring-1 ${
                    environment === 'mainnet'
                      ? 'bg-rose-600 text-white ring-rose-600'
                      : environment === 'demo'
                      ? 'bg-surface text-amber-300 ring-amber-800'
                      : 'bg-surface text-slate-100 ring-slate-800'
                  }`}
                >
                  {envOptions.map(opt => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  aria-hidden="true"
                  className={`pointer-events-none absolute right-2 w-3 h-3 ${environment === 'mainnet' ? 'text-white' : 'text-slate-400'}`}
                />
              </label>
              <span
                className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-semibold ring-1 ${
                  safetyState === 'NORMAL'
                    ? 'bg-emerald-950 text-emerald-300 ring-emerald-800'
                    : safetyState === 'HALTED'
                    ? 'bg-rose-950 text-rose-300 ring-rose-800'
                    : 'bg-amber-950 text-amber-300 ring-amber-800'
                }`}
              >
                {safetyState === 'NORMAL' ? <ShieldCheck className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
                <span>{safetyState}</span>
              </span>
              <button
                type="button"
                onClick={() => {
                  setKillReason('');
                  setKillError(null);
                  setShowKillSwitchModal(true);
                }}
                disabled={safetyState === 'UNKNOWN'}
                className={`flex items-center gap-1 px-3 py-1.5 rounded-full text-[11px] font-semibold ring-1 transition-colors ${
                  safetyState === 'UNKNOWN'
                    ? 'bg-white/50 text-slate-500 ring-slate-800 cursor-not-allowed'
                    : safetyState === 'HALTED'
                    ? 'bg-emerald-600 text-white ring-emerald-600 hover:bg-emerald-500'
                    : 'bg-surface text-rose-400 ring-rose-800 hover:bg-rose-950'
                }`}
                title={safetyState === 'UNKNOWN' ? t('header.killUnknownTitle') : t('header.killTitle')}
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>{safetyState === 'HALTED' ? t('header.resumeTrading') : t('header.killSwitch')}</span>
              </button>
              {positions.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowFlattenConfirmModal(true)}
                  className="flex items-center gap-1 px-3 py-1.5 rounded-full text-[11px] font-semibold bg-surface text-amber-400 ring-1 ring-amber-800 hover:bg-amber-950 transition-colors"
                  title={environment === 'mainnet' ? mainnetExternalOnly : t('header.flattenSimTitle')}
                >
                  <Flame className="w-3.5 h-3.5" />
                  <span>{t('header.emergencyFlatten')}</span>
                </button>
              )}
            </div>
          </div>

          {/* Workbench navigation and analysis actions, still on the horizon */}
          <div className="max-w-[1480px] mx-auto px-4 sm:px-6 h-12 flex items-center gap-3">
            <nav aria-label="SigForge" className="flex items-center gap-1 overflow-x-auto -mx-1 px-1 min-w-0">
              {navItems.map(tab => {
                const Icon = tab.icon;
                const isTabActive =
                  activeTab === tab.id ||
                  (tab.id === 'trading' && (activeTab === 'overview' || activeTab === 'council' || activeTab === 'execution')) ||
                  (tab.id === 'research' && (activeTab === 'scorecard' || activeTab === 'radar')) ||
                  (tab.id === 'governance' && (activeTab === 'simulation' || activeTab === 'audit'));
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-current={isTabActive ? 'page' : undefined}
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[13px] font-medium whitespace-nowrap transition-colors ${
                      isTabActive
                        ? 'bg-surface text-slate-100 shadow-sm ring-1 ring-slate-800'
                        : 'text-slate-400 hover:text-slate-100 hover:bg-white/55'
                    }`}
                  >
                    <Icon className={`w-4 h-4 ${isTabActive ? 'text-cyan-400' : ''}`} strokeWidth={1.8} />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </nav>
            <div className="flex-1" />
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => runAnalysis(undefined, true)}
                disabled={isAnalyzing}
                className={`flex items-center gap-1.5 px-3 min-[1440px]:px-4 py-1.5 rounded-full text-xs font-semibold transition-colors ${
                  isAnalyzing ? 'bg-slate-800 text-slate-400 cursor-not-allowed' : 'bg-slate-100 text-slate-950 hover:bg-slate-300'
                }`}
                title={t('header.runTitle', { symbol: selectedSymbol })}
                aria-label={t('header.run')}
              >
                {isAnalyzing ? <RotateCcw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-current" />}
                <span className="hidden min-[1440px]:inline">{isAnalyzing ? t('header.analyzing') : t('header.run')}</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  if (onNavigateToScanner) {
                    onNavigateToScanner();
                  } else {
                    setActiveTab('trading');
                  }
                  runUniverseScan();
                }}
                disabled={isScanningUniverse}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold ring-1 transition-colors ${
                  isScanningUniverse
                    ? 'bg-slate-800 text-slate-400 ring-slate-800 cursor-not-allowed'
                    : 'bg-surface text-slate-200 ring-slate-800 hover:ring-slate-700 hover:bg-slate-900'
                }`}
                title={t('header.scanTitle')}
                aria-label={t('header.scan')}
              >
                <TrendingUp className={`w-3.5 h-3.5 text-cyan-400 ${isScanningUniverse ? 'animate-spin' : ''}`} />
                <span className="hidden min-[1440px]:inline">{isScanningUniverse ? t('header.scanning') : t('header.scan')}</span>
              </button>
              <button
                type="button"
                onClick={() => setShowPipelineModal(true)}
                className="w-8 h-8 rounded-full bg-surface ring-1 ring-slate-800 text-slate-400 hover:text-cyan-400 hover:ring-slate-700 flex items-center justify-center transition-colors"
                title={t('header.hudTitle')}
                aria-label={t('header.hudTitle')}
              >
                <Layers className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        {/* Market strip: symbols, catalog, open positions */}
        <div className="bg-surface/95 backdrop-blur-sm border-t border-slate-800">
          <div className="max-w-[1480px] mx-auto px-4 sm:px-6 h-11 flex items-center gap-3">
            <span className="text-[11px] font-medium text-slate-400 shrink-0">{t('header.pairs')}</span>
            <div className="flex items-center gap-1 overflow-x-auto min-w-0 flex-1 [mask-image:linear-gradient(to_right,black_calc(100%-40px),transparent)] pr-8">
              {/* Symbols: the backend default ticker list = core 10 of the crypto 20 index (CHG-2026-11-013). */}
              {Array.from(new Set([...(Object.keys(marketSnapshots) as MarketSymbol[]), selectedSymbol])).map(sym => {
                // No snapshot yet -> show only the symbol (no seeded price).
                const snap = marketSnapshots[sym];
                const lastPrice = snap?.lastPrice ?? null;
                const change = snap?.change24hPct ?? null;
                const isSelected = selectedSymbol === sym;
                const isPositive = change !== null && change >= 0;

                return (
                  <button
                    key={sym}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => {
                      setSelectedSymbol(sym);
                    }}
                    className={`px-2.5 py-1 rounded-full flex items-center gap-1.5 text-xs transition-colors shrink-0 ring-1 ${
                      isSelected
                        ? 'bg-cyan-950 ring-cyan-800 text-slate-100'
                        : 'ring-transparent text-slate-400 hover:bg-slate-900 hover:text-slate-100'
                    }`}
                  >
                    <span className="font-semibold text-slate-100">{sym.split('/')[0]}</span>
                    <span className="text-slate-300">
                      {lastPrice !== null && lastPrice > 0
                        ? formatUsdt(lastPrice, sym.includes('DOGE') ? 4 : sym.includes('XRP') ? 3 : 1)
                        : '--'}
                    </span>
                    {change !== null && change !== 0 && (
                      <span className={`text-[11px] font-semibold ${isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {formatPercent(change)}
                      </span>
                    )}
                  </button>
                );
              })}

              {/* Browse Catalog Button */}
              <button
                type="button"
                onClick={() => setShowSymbolSearchModal(true)}
                className="px-2.5 py-1 rounded-full flex items-center gap-1.5 text-xs font-medium text-cyan-400 hover:bg-cyan-950 transition-colors shrink-0"
                title={t('header.catalogTitle')}
              >
                <Search className="w-3.5 h-3.5" />
                <span>{t('header.catalogButton', { n: availableSymbols.length || '300+' })}</span>
              </button>
            </div>

            {/* Quick Active Position & Unrealized PnL Clickable Badge */}
            <button
              type="button"
              onClick={() => {
                // One click = one navigation (one history entry): the parent sets trading/execution in a single step.
                if (onNavigateToExecution) {
                  onNavigateToExecution();
                } else {
                  setActiveTab('execution');
                }
              }}
              className="hidden md:flex items-center gap-2 text-xs px-3 py-1 rounded-full ring-1 ring-slate-800 hover:ring-cyan-800 hover:bg-cyan-950 transition-colors text-slate-300 group shrink-0"
              title={t('header.positionsTitle')}
            >
              <span className="text-slate-400">{t('header.positions')}</span>
              <span className="font-semibold text-slate-100">{positions.length}/3</span>
              <span className="w-px h-3 bg-slate-800" />
              <span className="text-slate-400">{t('header.unrealizedPnl')}</span>
              <span className={`font-semibold ${totalUnrealized >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {formatUsdt(totalUnrealized)}
              </span>
              <ArrowRight className="w-3 h-3 text-slate-500 group-hover:text-cyan-400 group-hover:translate-x-0.5 transition-transform" />
            </button>
          </div>
        </div>
      </header>

      {/* Confirmation modal for mainnet live (decision records: ADR-0002, ADR-0205) */}
      {showLiveConfirmModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div className="bg-surface ring-1 ring-rose-800 rounded-2xl max-w-md w-full p-6 shadow-2xl">
            <div className="flex items-center space-x-3 mb-4 text-rose-400">
              <ShieldAlert className="w-8 h-8 flex-shrink-0" />
              <div>
                <h3 className="font-extrabold text-lg text-slate-100">{t('header.live.title')}</h3>
                <p className="text-xs text-rose-300">{t('header.live.subtitle')}</p>
              </div>
            </div>

            <p className="text-xs text-slate-300 mb-4 leading-relaxed">
              {t('header.live.bodyBefore')}<strong>{t('header.live.bodyStrong')}</strong>{t('header.live.bodyAfter')}
            </p>

            <div className="p-3 bg-rose-950/30 border border-rose-900/60 rounded-lg text-xs text-rose-200 mb-6 font-mono space-y-1">
              <div>{t('header.live.rule1')}</div>
              <div>{t('header.live.rule2')}</div>
              <div>{t('header.live.rule3')}</div>
            </div>

            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowLiveConfirmModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                {t('header.live.cancel')}
              </button>
              <button
                onClick={confirmLiveTrading}
                className="px-4 py-2 rounded-lg text-xs font-bold bg-rose-600 text-white hover:bg-rose-500 shadow-md"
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
          <div className="bg-surface ring-1 ring-rose-800 rounded-2xl max-w-md w-full p-6 shadow-2xl">
            <h3 className="font-extrabold text-lg text-slate-100 mb-1">
              {safetyState === 'HALTED' ? t('header.kill.resumeTitle') : t('header.kill.engageTitle')}
            </h3>
            <p className="text-xs text-slate-400 mb-3">
              {safetyState === 'HALTED'
                ? t('header.kill.resumeHint')
                : t('header.kill.engageHint')}
            </p>
            <label className="block text-xs text-slate-300 mb-1" htmlFor="kill-reason">
              {t('header.kill.reason')}
            </label>
            <textarea
              id="kill-reason"
              value={killReason}
              onChange={(e) => setKillReason(e.target.value)}
              rows={3}
              className="w-full bg-slate-950 border border-slate-700 rounded-md p-2 text-xs text-slate-200 mb-3"
            />
            {killError && (
              <p className="text-xs text-rose-400 mb-3 break-words" role="alert">
                {killError}
              </p>
            )}
            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowKillSwitchModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                {t('common.actions.cancel')}
              </button>
              <button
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
                className="px-4 py-2 rounded-lg text-xs font-bold bg-rose-600 text-white hover:bg-rose-500 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {safetyState === 'HALTED' ? t('header.kill.confirmResume') : t('header.kill.confirmKill')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal for Emergency Flatten */}
      {showFlattenConfirmModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div className="bg-surface ring-1 ring-amber-800 rounded-2xl max-w-md w-full p-6 shadow-2xl">
            <div className="flex items-center space-x-3 mb-4 text-amber-400">
              <Flame className="w-8 h-8 flex-shrink-0" />
              <div>
                <h3 className="font-extrabold text-lg text-slate-100">{t('header.flatten.title')}</h3>
                <p className="text-xs text-amber-300">
                  {environment === 'mainnet' ? t('header.flatten.mainnetNote') : t('header.flatten.simNote')}
                </p>
              </div>
            </div>

            <p className="text-xs text-slate-300 mb-4 leading-relaxed">
              {environment === 'mainnet' ? (
                mainnetExternalOnly
              ) : (
                <>
                  {t('header.flatten.bodyBefore')}<strong>{positions.length}</strong>{t('header.flatten.bodyAfter')}
                </>
              )}
            </p>

            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowFlattenConfirmModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                {environment === 'mainnet' ? t('common.actions.close') : t('common.actions.cancel')}
              </button>
              {environment !== 'mainnet' && (
                <button
                  onClick={() => {
                    triggerEmergencyFlatten();
                    setShowFlattenConfirmModal(false);
                  }}
                  className="px-4 py-2 rounded-lg text-xs font-bold bg-amber-600 text-slate-950 hover:bg-amber-500 font-extrabold shadow-md"
                >
                  {t('header.flatten.execute')}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Binance futures 6-tier candidate catalog modal */}
      {showSymbolSearchModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div className="bg-surface ring-1 ring-slate-800 rounded-2xl max-w-2xl w-full p-6 shadow-2xl flex flex-col max-h-[85vh]">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2.5">
                <div className="p-2 bg-cyan-950/80 border border-cyan-800 rounded-lg text-cyan-400">
                  <Search className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-base text-slate-100">{t('header.catalog.title')}</h3>
                  <p className="text-xs text-slate-400">
                    {t('header.catalog.subtitle', { n: availableSymbols.length > 0 ? availableSymbols.length : '--' })}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowSymbolSearchModal(false)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition-all"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Search Input */}
            <div className="pt-4 pb-2">
              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                <input
                  type="text"
                  placeholder={t('header.catalog.searchPlaceholder')}
                  value={symbolSearchQuery}
                  onChange={e => setSymbolSearchQuery(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl pl-9 pr-4 py-2.5 text-xs font-mono text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-400"
                  autoFocus
                />
              </div>
            </div>

            {/* Symbols Table */}
            <div className="flex-1 overflow-y-auto mt-2 border border-slate-800/80 rounded-xl">
              <table className="w-full text-left font-mono text-xs">
                <thead className="bg-slate-950/80 sticky top-0 border-b border-slate-800 text-slate-400 text-[11px]">
                  <tr>
                    <th className="py-2.5 px-3">{t('header.catalog.colSymbol')}</th>
                    <th className="py-2.5 px-3">{t('header.catalog.colTier')}</th>
                    <th className="py-2.5 px-3">tickSize</th>
                    <th className="py-2.5 px-3">stepSize</th>
                    <th className="py-2.5 px-3">{t('header.catalog.colAction')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {/* No catalog -> no rows: never seeded tick / step sizes (CHG-2026-11-013). */}
                  {availableSymbols
                    .filter((item: any) => {
                      if (!symbolSearchQuery) return true;
                      const q = symbolSearchQuery.toUpperCase().trim();
                      return item.symbol.includes(q) || (item.baseAsset && item.baseAsset.includes(q));
                    })
                    .slice(0, 30)
                    .map((item: any) => {
                      const slashSym = (item.baseAsset ? `${item.baseAsset}/USDT` : `${item.symbol.replace('USDT', '')}/USDT`) as MarketSymbol;
                      const isCurrent = selectedSymbol === slashSym;

                      return (
                        <tr
                          key={item.symbol}
                          className={`hover:bg-slate-900/60 transition-colors cursor-pointer ${
                            isCurrent ? 'bg-cyan-950/30' : ''
                          }`}
                          onClick={() => {
                            setSelectedSymbol(slashSym);
                            setShowSymbolSearchModal(false);
                          }}
                        >
                          <td className="py-2.5 px-3 font-bold text-slate-200">
                            <div className="flex items-center gap-1.5">
                              <span>{slashSym}</span>
                              {isCurrent && <Check className="w-3.5 h-3.5 text-cyan-400" />}
                            </div>
                          </td>
                          <td className="py-2.5 px-3">
                            <span className="px-2 py-0.5 rounded-md text-[11px] font-bold bg-slate-900 text-slate-300 border border-slate-800">
                              {item.tier || 'QUALIFIED_TRADING'}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-slate-300">{item.tickSize || '0.01'}</td>
                          <td className="py-2.5 px-3 text-slate-300">{item.stepSize || '0.001'}</td>
                          <td className="py-2.5 px-3">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedSymbol(slashSym);
                                setShowSymbolSearchModal(false);
                              }}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-cyan-600 hover:text-slate-950 text-slate-300 text-[11px] font-bold transition-all"
                            >
                              {t('header.catalog.select')}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400 font-mono">
              <span>{t('header.catalog.footer')}</span>
              <button
                onClick={() => setShowSymbolSearchModal(false)}
                className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold"
              >
                {t('common.actions.close')}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
