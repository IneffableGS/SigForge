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

  return (
    <>
      <header className="border-b border-slate-800/80 bg-[#0e1424]/90 backdrop-blur-md sticky top-0 z-40">
        {/* Top Operational Status Bar */}
        <div className="px-4 py-2 border-b border-slate-800/50 flex flex-wrap items-center justify-between text-xs gap-3">
          {/* Brand & Identity */}
          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-2">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-600 to-blue-500 flex items-center justify-center font-black tracking-tighter text-slate-950 shadow-md shadow-cyan-500/20">
                <Cpu className="w-5 h-5 text-slate-950" />
              </div>
              <div>
                <div className="flex items-center space-x-2">
                  <span className="font-extrabold text-sm tracking-wide text-slate-100 uppercase">SigForge</span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-cyan-950/80 text-cyan-400 border border-cyan-800/60 font-mono">
                    ALPHA OS v2.6
                  </span>
                </div>
                <div className="text-[10px] text-slate-400 flex items-center gap-1.5">
                  <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                  <span>{t('header.pipelineActive')}</span>
                  <span className="text-slate-600">|</span>
                  <span className="text-slate-400 font-mono">{t('header.heartbeat')}</span>
                </div>
              </div>
            </div>
            <LanguageSwitcher />
          </div>

          {/* Execution Environment Selector */}
          <div className="flex items-center space-x-2 bg-slate-900/90 p-1 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] font-medium px-2 flex items-center gap-1">
              <Radio className="w-3 h-3 text-cyan-400" /> {t('header.env')}
            </span>
            <button
              onClick={() => handleEnvChange('paper')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'paper'
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              {t('header.envPaper')}
            </button>
            <button
              onClick={() => handleEnvChange('demo')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'demo'
                  ? 'bg-amber-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              {t('header.envDemo')}
            </button>
            <button
              onClick={() => handleEnvChange('mainnet')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'mainnet'
                  ? 'bg-rose-600 text-white shadow-sm animate-pulse'
                  : 'text-rose-400 hover:text-rose-300 hover:bg-rose-950/40'
              }`}
            >
              {t('header.envMainnet')}
            </button>
          </div>

          {/* Binance Account Live Status Pill */}
          <button
            onClick={() => setActiveTab('execution')}
            className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-lg border font-mono text-xs transition-all ${
              binanceAccount?.authenticated
                ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700 hover:bg-emerald-900/60'
                : binanceAccount?.connected
                ? 'bg-amber-950/60 text-amber-300 border-amber-700 hover:bg-amber-900/60'
                : 'bg-slate-900 text-slate-400 border-slate-800'
            }`}
            title={
              binanceAccount?.authenticated
                ? t('header.binanceAuthTitle', { wallet: formatUsdt(binanceAccount.totalWalletBalance) })
                : binanceAccount?.authError?.message || t('header.binanceStatusTitle')
            }
          >
            <span
              className={`w-2 h-2 rounded-full ${
                binanceAccount?.authenticated
                  ? 'bg-emerald-400'
                  : binanceAccount?.connected
                  ? 'bg-amber-400 animate-pulse'
                  : 'bg-slate-500'
              }`}
            />
            <span className="font-bold">
              {binanceAccount?.authenticated
                ? t('header.binanceAuthed', { wallet: formatUsdt(binanceAccount.totalWalletBalance), n: binanceAccount.positions.length })
                : binanceAccount?.connected
                ? binanceAccount.authError?.code === -2015
                  ? t('header.binanceNeedWhitelist')
                  : t('header.binanceUnauthed')
                : t('header.binanceDisconnected')}
            </span>
          </button>

          {/* Real Domain Authority State (Goal 1 & Goal 2 Truth) */}
          <div className="hidden lg:flex items-center space-x-2 font-mono text-[11px]">
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
              <span className={`w-2 h-2 rounded-full ${backendConnected ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`} />
              <span className="text-slate-300 font-bold">{backendConnected ? t('header.apiLive') : t('header.initializing')}</span>
            </div>
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-amber-950/40 border border-amber-800/60 text-amber-400 font-bold" title={t('header.candidateTitle')}>
              <span>{t('header.candidate', { status: certificationRecord?.status ?? 'NONE' })}</span>
            </div>
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-rose-950/40 border border-rose-800/60 text-rose-300 font-bold" title={t('header.realTradingTitle')}>
              <span>{t('header.realTrading')}</span>
            </div>
          </div>

          {/* Safety State Controls (Frozen Zone) */}
          <div className="flex items-center space-x-2">
            {/* Safety badge */}
            <div
              className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md border font-mono text-[11px] font-bold ${
                safetyState === 'NORMAL'
                  ? 'bg-emerald-950/40 text-emerald-400 border-emerald-800/60'
                  : safetyState === 'DEGRADED'
                  ? 'bg-amber-950/40 text-amber-400 border-amber-800/60'
                  : safetyState === 'UNKNOWN'
                  ? 'bg-amber-950/40 text-amber-400 border-amber-700'
                  : 'bg-rose-950/60 text-rose-300 border-rose-700 animate-pulse'
              }`}
            >
              {safetyState === 'NORMAL' ? (
                <ShieldCheck className="w-3.5 h-3.5" />
              ) : (
                <ShieldAlert className="w-3.5 h-3.5" />
              )}
              <span>{safetyState}</span>
            </div>

            {/* Run Analyze Button & HUD Inspect */}
            <div className="flex items-center space-x-1.5">
              <button
                onClick={() => runAnalysis(undefined, true)}
                disabled={isAnalyzing}
                className={`flex items-center space-x-1.5 px-3 py-1 rounded-md text-xs font-semibold transition-all shadow-sm ${
                  isAnalyzing
                    ? 'bg-slate-800 text-slate-400 cursor-not-allowed'
                    : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold shadow-cyan-600/30'
                }`}
                title={t('header.runTitle', { symbol: selectedSymbol })}
              >
                {isAnalyzing ? (
                  <RotateCcw className="w-3.5 h-3.5 animate-spin text-cyan-400" />
                ) : (
                  <Play className="w-3.5 h-3.5 fill-current" />
                )}
                <span>{isAnalyzing ? t('header.analyzing') : t('header.run')}</span>
              </button>

              {/* All Binance Symbols Run Button */}
              <button
                onClick={() => {
                  if (onNavigateToScanner) {
                    onNavigateToScanner();
                  } else {
                    setActiveTab('trading');
                  }
                  runUniverseScan();
                }}
                disabled={isScanningUniverse}
                className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md text-xs font-semibold transition-all border shadow-sm ${
                  isScanningUniverse
                    ? 'bg-slate-800 text-slate-400 border-slate-700 cursor-not-allowed'
                    : 'bg-indigo-950/90 hover:bg-indigo-900 text-indigo-300 hover:text-white border-indigo-700/80 shadow-indigo-950/40'
                }`}
                title={t('header.scanTitle')}
              >
                <TrendingUp className={`w-3.5 h-3.5 text-indigo-400 ${isScanningUniverse ? 'animate-spin' : ''}`} />
                <span>{isScanningUniverse ? t('header.scanning') : t('header.scan')}</span>
              </button>

              <button
                onClick={() => setShowPipelineModal(true)}
                className="px-2 py-1 rounded-md bg-slate-900/90 hover:bg-slate-800 text-slate-300 hover:text-cyan-300 border border-slate-700/80 text-[11px] font-mono flex items-center space-x-1 transition-all"
                title={t('header.hudTitle')}
              >
                <Layers className="w-3 h-3 text-cyan-400" />
                <span className="hidden xl:inline">HUD</span>
              </button>
            </div>

            {/* Kill Switch */}
            <button
              onClick={() => {
                setKillReason('');
                setKillError(null);
                setShowKillSwitchModal(true);
              }}
              disabled={safetyState === 'UNKNOWN'}
              className={`flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold border transition-all ${
                safetyState === 'UNKNOWN'
                  ? 'bg-slate-900 text-slate-500 border-slate-700 cursor-not-allowed'
                  : safetyState === 'HALTED'
                  ? 'bg-emerald-600 text-white border-emerald-500 hover:bg-emerald-500'
                  : 'bg-rose-950/80 text-rose-300 border-rose-800 hover:bg-rose-900/90'
              }`}
              title={
                safetyState === 'UNKNOWN'
                  ? t('header.killUnknownTitle')
                  : t('header.killTitle')
              }
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>{safetyState === 'HALTED' ? t('header.resumeTrading') : t('header.killSwitch')}</span>
            </button>

            {/* Emergency Flatten */}
            {positions.length > 0 && (
              <button
                onClick={() => setShowFlattenConfirmModal(true)}
                className="flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-amber-950/80 text-amber-300 border border-amber-800 hover:bg-amber-900/90 transition-all"
                title={environment === 'mainnet' ? mainnetExternalOnly : t('header.flattenSimTitle')}
              >
                <Flame className="w-3.5 h-3.5" />
                <span>{t('header.emergencyFlatten')}</span>
              </button>
            )}
          </div>
        </div>

        {/* Market Symbols Ticker Bar */}
        <div className="px-4 py-2 bg-slate-950/50 flex items-center justify-between overflow-x-auto gap-2 border-b border-slate-800/40">
          <div className="flex items-center space-x-2">
            <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider pl-1">
              {t('header.pairs')}
            </span>

            <div className="flex items-center space-x-1.5 overflow-x-auto">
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
                    onClick={() => {
                      setSelectedSymbol(sym);
                    }}
                    className={`px-2.5 py-1.5 rounded-lg flex items-center space-x-1.5 text-xs font-mono transition-all border flex-shrink-0 ${
                      isSelected
                        ? 'bg-slate-800/90 border-cyan-500 text-slate-100 shadow-sm shadow-cyan-500/10'
                        : 'bg-slate-900/60 border-slate-800/80 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                    }`}
                  >
                    <span className="font-bold text-slate-200">{sym.split('/')[0]}</span>
                    <span className="text-slate-300 font-medium">
                      {lastPrice !== null && lastPrice > 0
                        ? formatUsdt(lastPrice, sym.includes('DOGE') ? 4 : sym.includes('XRP') ? 3 : 1)
                        : '--'}
                    </span>
                    {change !== null && change !== 0 && (
                      <span
                        className={`text-[10px] font-bold ${
                          isPositive ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {formatPercent(change)}
                      </span>
                    )}
                  </button>
                );
              })}

              {/* Browse Catalog Button */}
              <button
                onClick={() => setShowSymbolSearchModal(true)}
                className="px-2.5 py-1.5 rounded-lg flex items-center gap-1.5 text-xs font-mono bg-cyan-950/60 border border-cyan-800 text-cyan-300 hover:bg-cyan-900/60 transition-all flex-shrink-0"
                title={t('header.catalogTitle')}
              >
                <Search className="w-3.5 h-3.5 text-cyan-400" />
                <span>{t('header.catalogButton', { n: availableSymbols.length || '300+' })}</span>
              </button>
            </div>
          </div>

          {/* Quick Active Position & Unrealized PnL Clickable Badge */}
          <button
            onClick={() => {
              // One click = one navigation (one history entry): the parent sets trading/execution in a single step.
              if (onNavigateToExecution) {
                onNavigateToExecution();
              } else {
                setActiveTab('execution');
              }
            }}
            className="flex items-center space-x-2 text-xs font-mono bg-slate-900/90 hover:bg-slate-850 px-3 py-1 rounded-lg border border-slate-800 hover:border-cyan-600 transition-all text-slate-300 shadow-sm group shrink-0"
            title={t('header.positionsTitle')}
          >
            <div className="flex items-center space-x-1.5">
              <span className="text-slate-400 group-hover:text-cyan-300">{t('header.positions')}</span>
              <span className="font-bold text-cyan-400">{positions.length}/3</span>
            </div>
            <span className="text-slate-600">|</span>
            <div className="flex items-center space-x-1.5">
              <span className="text-slate-400 group-hover:text-cyan-300">{t('header.unrealizedPnl')}</span>
              <span
                className={`font-bold ${
                  positions.reduce((acc, p) => acc + p.unrealizedPnlUsdt, 0) >= 0
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {formatUsdt(positions.reduce((acc, p) => acc + p.unrealizedPnlUsdt, 0))}
              </span>
            </div>
            <ArrowRight className="w-3 h-3 text-slate-500 group-hover:text-cyan-400 group-hover:translate-x-0.5 transition-all" />
          </button>
        </div>

        {/* Primary navigation: 5 workbenches */}
        <div className="px-4 flex items-center space-x-1 border-t border-slate-800/40 bg-slate-950/20 overflow-x-auto">
          {[
            { id: 'trading', label: t('header.nav.trading'), icon: BarChart3 },
            { id: 'research', label: t('header.nav.research'), icon: BookOpen },
            { id: 'models', label: t('header.nav.models'), icon: Cpu },
            { id: 'governance', label: t('header.nav.governance'), icon: ShieldCheck },
            { id: 'data-layers', label: t('header.nav.dataLayers'), icon: Layers },
            { id: 'settings', label: t('header.nav.settings'), icon: Bell },
          ].map(tab => {
            const Icon = tab.icon;
            const isTabActive =
              activeTab === tab.id ||
              (tab.id === 'trading' && (activeTab === 'overview' || activeTab === 'council' || activeTab === 'execution')) ||
              (tab.id === 'research' && (activeTab === 'scorecard' || activeTab === 'radar')) ||
              (tab.id === 'governance' && (activeTab === 'simulation' || activeTab === 'audit'));

            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center space-x-2 px-4 py-2.5 text-xs font-bold border-b-2 transition-all ${
                  isTabActive
                    ? 'border-cyan-400 text-cyan-400 bg-cyan-950/30'
                    : 'border-transparent text-slate-400 hover:text-slate-200 hover:border-slate-700'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isTabActive ? 'text-cyan-400' : 'text-slate-400'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </header>

      {/* Confirmation modal for mainnet live (decision records: ADR-0002, ADR-0205) */}
      {showLiveConfirmModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border-2 border-rose-600/80 rounded-xl max-w-md w-full p-6 shadow-2xl shadow-rose-950/40">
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
                className="px-4 py-2 rounded-lg text-xs font-bold bg-rose-600 text-white hover:bg-rose-500 shadow-md shadow-rose-600/30"
              >
                {t('header.live.confirm')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Kill switch / resume modal (backend SafetyStateMachine) */}
      {showKillSwitchModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border-2 border-rose-700 rounded-xl max-w-md w-full p-6 shadow-2xl">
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
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border-2 border-amber-600 rounded-xl max-w-md w-full p-6 shadow-2xl shadow-amber-950/40">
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
                  className="px-4 py-2 rounded-lg text-xs font-bold bg-amber-600 text-slate-950 hover:bg-amber-500 font-extrabold shadow-md shadow-amber-600/30"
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
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-cyan-500/50 rounded-2xl max-w-2xl w-full p-6 shadow-2xl shadow-cyan-950/30 flex flex-col max-h-[85vh]">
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
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-950 text-indigo-300 border border-indigo-800">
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
