import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol, ExecutionEnvironment } from '../types';
import { formatUsdt, formatPercent } from '../utils/math';
import { MAINNET_EXTERNAL_ONLY } from '../utils/safety';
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

const DEFAULT_SYMBOLS: MarketSymbol[] = [
  'BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'DOGE/USDT', 'XRP/USDT',
  'ADA/USDT', 'AVAX/USDT', 'LINK/USDT', 'SUI/USDT'
];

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
                  <span>Autonomous Pipeline Active</span>
                  <span className="text-slate-600">|</span>
                  <span className="text-slate-400 font-mono">Heartbeat: 42ms</span>
                </div>
              </div>
            </div>
          </div>

          {/* Execution Environment Selector */}
          <div className="flex items-center space-x-2 bg-slate-900/90 p-1 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] font-medium px-2 flex items-center gap-1">
              <Radio className="w-3 h-3 text-cyan-400" /> Env:
            </span>
            <button
              onClick={() => handleEnvChange('paper')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'paper'
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              Paper
            </button>
            <button
              onClick={() => handleEnvChange('demo')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'demo'
                  ? 'bg-amber-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              Binance Demo
            </button>
            <button
              onClick={() => handleEnvChange('mainnet')}
              className={`px-2.5 py-1 rounded text-xs font-semibold transition-all ${
                environment === 'mainnet'
                  ? 'bg-rose-600 text-white shadow-sm animate-pulse'
                  : 'text-rose-400 hover:text-rose-300 hover:bg-rose-950/40'
              }`}
            >
              Mainnet Live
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
                ? `Binance Authenticated. Wallet: ${formatUsdt(binanceAccount.totalWalletBalance)}`
                : binanceAccount?.authError?.message || 'Binance account status'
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
                ? `Binance: ${formatUsdt(binanceAccount.totalWalletBalance)} (${binanceAccount.positions.length} pos)`
                : binanceAccount?.connected
                ? binanceAccount.authError?.code === -2015
                  ? 'Binance: 需IP白名单 (-2015)'
                  : 'Binance: 未认证 (只读)'
                : 'Binance: 未连接'}
            </span>
          </button>

          {/* Real Domain Authority State (Goal 1 & Goal 2 Truth) */}
          <div className="hidden lg:flex items-center space-x-2 font-mono text-[11px]">
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
              <span className={`w-2 h-2 rounded-full ${backendConnected ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`} />
              <span className="text-slate-300 font-bold">{backendConnected ? 'API: LIVE' : 'INITIALIZING'}</span>
            </div>
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-amber-950/40 border border-amber-800/60 text-amber-400 font-bold" title="Strict production gate: 22.0 bps net edge required">
              <span>CANDIDATE: {certificationRecord?.status ?? 'NONE'}</span>
            </div>
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-rose-950/40 border border-rose-800/60 text-rose-300 font-bold" title="D8 8-Predicate Conjunct: FAIL CLOSED">
              <span>REAL_TRADING: INELIGIBLE</span>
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
                title={`Run L1-L4 Pipeline for ${selectedSymbol}`}
              >
                {isAnalyzing ? (
                  <RotateCcw className="w-3.5 h-3.5 animate-spin text-cyan-400" />
                ) : (
                  <Play className="w-3.5 h-3.5 fill-current" />
                )}
                <span>{isAnalyzing ? 'Analyzing L1→L4...' : 'Run L1→L4'}</span>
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
                title="RUN L1->L4 全币种扫描 & Gross Edge 降序排序"
              >
                <TrendingUp className={`w-3.5 h-3.5 text-indigo-400 ${isScanningUniverse ? 'animate-spin' : ''}`} />
                <span>{isScanningUniverse ? 'Scanning All...' : 'RUN ALL L1→L4'}</span>
              </button>

              <button
                onClick={() => setShowPipelineModal(true)}
                className="px-2 py-1 rounded-md bg-slate-900/90 hover:bg-slate-800 text-slate-300 hover:text-cyan-300 border border-slate-700/80 text-[11px] font-mono flex items-center space-x-1 transition-all"
                title="Inspect L1-L4 Pipeline Diagnostics HUD"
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
                  ? '安全状态未知（后端不可达）'
                  : 'Immediate L5 Execution Gate freeze'
              }
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>{safetyState === 'HALTED' ? 'Resume Trading' : 'Kill Switch'}</span>
            </button>

            {/* Emergency Flatten */}
            {positions.length > 0 && (
              <button
                onClick={() => setShowFlattenConfirmModal(true)}
                className="flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-amber-950/80 text-amber-300 border border-amber-800 hover:bg-amber-900/90 transition-all"
                title={environment === 'mainnet' ? MAINNET_EXTERNAL_ONLY : '模拟账户全部平仓（非 OMS truth）'}
              >
                <Flame className="w-3.5 h-3.5" />
                <span>Emergency Flatten</span>
              </button>
            )}
          </div>
        </div>

        {/* Market Symbols Ticker Bar */}
        <div className="px-4 py-2 bg-slate-950/50 flex items-center justify-between overflow-x-auto gap-2 border-b border-slate-800/40">
          <div className="flex items-center space-x-2">
            <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider pl-1">
              Pairs:
            </span>

            <div className="flex items-center space-x-1.5 overflow-x-auto">
              {Array.from(new Set([...DEFAULT_SYMBOLS, selectedSymbol])).map(sym => {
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
                title="Browse full Binance USDⓈ-M Futures catalog"
              >
                <Search className="w-3.5 h-3.5 text-cyan-400" />
                <span>+ Catalog ({availableSymbols.length || '300+'})</span>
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
            title="点击跳转至执行面板的持仓列表查看与管理持仓"
          >
            <div className="flex items-center space-x-1.5">
              <span className="text-slate-400 group-hover:text-cyan-300">Positions:</span>
              <span className="font-bold text-cyan-400">{positions.length}/3</span>
            </div>
            <span className="text-slate-600">|</span>
            <div className="flex items-center space-x-1.5">
              <span className="text-slate-400 group-hover:text-cyan-300">Unrealized PnL:</span>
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

        {/* Primary Navigation 5 Workbenches (Phase 3) */}
        <div className="px-4 flex items-center space-x-1 border-t border-slate-800/40 bg-slate-950/20 overflow-x-auto">
          {[
            { id: 'trading', label: 'Trading & OMS Cockpit', icon: BarChart3 },
            { id: 'research', label: 'Research & Hypothesis Lab', icon: BookOpen },
            { id: 'models', label: 'Models & Compute Engine', icon: Cpu },
            { id: 'governance', label: 'Governance & Audit Center', icon: ShieldCheck },
            { id: 'data-layers', label: 'Data Layers (L1–L5)', icon: Layers },
            { id: 'settings', label: 'Settings & Channel Center', icon: Bell },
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

      {/* Confirmation Modal for Mainnet Live (ADR-0002 / ADR-0205 Protection) */}
      {showLiveConfirmModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border-2 border-rose-600/80 rounded-xl max-w-md w-full p-6 shadow-2xl shadow-rose-950/40">
            <div className="flex items-center space-x-3 mb-4 text-rose-400">
              <ShieldAlert className="w-8 h-8 flex-shrink-0" />
              <div>
                <h3 className="font-extrabold text-lg text-slate-100">Live Mainnet Confirmation</h3>
                <p className="text-xs text-rose-300">--confirm-live Human In The Loop Gate</p>
              </div>
            </div>

            <p className="text-xs text-slate-300 mb-4 leading-relaxed">
              You are about to switch to the <strong>Mainnet Live</strong> runtime environment. In this mode,
              approved TradeIntents interact directly with live Binance Perpetual orderbooks using real capital.
            </p>

            <div className="p-3 bg-rose-950/30 border border-rose-900/60 rounded-lg text-xs text-rose-200 mb-6 font-mono space-y-1">
              <div>* Hard Sizing Truth will strictly enforce 8% cap.</div>
              <div>* Absolute notional capped at $5,000 USDT.</div>
              <div>* Kill Switch and Emergency Flatten remain hot.</div>
            </div>

            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowLiveConfirmModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                Cancel (Stay Safe)
              </button>
              <button
                onClick={confirmLiveTrading}
                className="px-4 py-2 rounded-lg text-xs font-bold bg-rose-600 text-white hover:bg-rose-500 shadow-md shadow-rose-600/30"
              >
                Acknowledge & Enable Mainnet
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
              {safetyState === 'HALTED' ? 'Resume Trading' : 'Engage Kill Switch'}
            </h3>
            <p className="text-xs text-slate-400 mb-3">
              {safetyState === 'HALTED'
                ? '恢复交易须经后端校验（例如执行真值已核验）；被拒绝时保持 HALTED。'
                : '将由后端 SafetyStateMachine 持久化停止新开仓。'}
            </p>
            <label className="block text-xs text-slate-300 mb-1" htmlFor="kill-reason">
              Reason (required)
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
                Cancel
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
                      setKillError(result.error ?? 'Unknown error');
                    }
                  } catch (e) {
                    setKillError(e instanceof Error ? e.message : String(e));
                  } finally {
                    setKillBusy(false);
                  }
                }}
                className="px-4 py-2 rounded-lg text-xs font-bold bg-rose-600 text-white hover:bg-rose-500 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {safetyState === 'HALTED' ? 'Confirm Resume' : 'Confirm Kill Switch'}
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
                <h3 className="font-extrabold text-lg text-slate-100">Emergency Flatten</h3>
                <p className="text-xs text-amber-300">
                  {environment === 'mainnet' ? '主网：前端不发送任何订单' : '仅后端模拟账户（非 OMS truth）'}
                </p>
              </div>
            </div>

            <p className="text-xs text-slate-300 mb-4 leading-relaxed">
              {environment === 'mainnet' ? (
                MAINNET_EXTERNAL_ONLY
              ) : (
                <>
                  将以反向市价模拟单平掉模拟账户（非 OMS truth）中的 <strong>{positions.length}</strong> 笔模拟仓位。
                  不会向交易所发送任何订单，也不会改变后端 safety state。
                </>
              )}
            </p>

            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowFlattenConfirmModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                {environment === 'mainnet' ? 'Close' : 'Cancel'}
              </button>
              {environment !== 'mainnet' && (
                <button
                  onClick={() => {
                    triggerEmergencyFlatten();
                    setShowFlattenConfirmModal(false);
                  }}
                  className="px-4 py-2 rounded-lg text-xs font-bold bg-amber-600 text-slate-950 hover:bg-amber-500 font-extrabold shadow-md shadow-amber-600/30"
                >
                  Execute Flatten Now
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Binance Futures 6-Tier Candidate Catalog Modal (Phase 1) */}
      {showSymbolSearchModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-cyan-500/50 rounded-2xl max-w-2xl w-full p-6 shadow-2xl shadow-cyan-950/30 flex flex-col max-h-[85vh]">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2.5">
                <div className="p-2 bg-cyan-950/80 border border-cyan-800 rounded-lg text-cyan-400">
                  <Search className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-base text-slate-100">Binance Futures Contract Catalog</h3>
                  <p className="text-xs text-slate-400">
                    6-Tier Qualification Architecture • {availableSymbols.length > 0 ? availableSymbols.length : '--'} Pairs Indexed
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
                  placeholder="Search by symbol or asset (e.g. BTC, SUI, DOGE, SOL, PEPE, AVAX)..."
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
                    <th className="py-2.5 px-3">Symbol</th>
                    <th className="py-2.5 px-3">Tier</th>
                    <th className="py-2.5 px-3">tickSize</th>
                    <th className="py-2.5 px-3">stepSize</th>
                    <th className="py-2.5 px-3">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(availableSymbols.length > 0 ? availableSymbols : DEFAULT_SYMBOLS.map(s => ({
                    symbol: s.replace('/', ''),
                    baseAsset: s.split('/')[0],
                    tier: 'QUALIFIED_TRADING',
                    tickSize: s.includes('DOGE') ? '0.00001' : '0.01',
                    stepSize: s.includes('DOGE') ? '1' : s.includes('SOL') ? '0.01' : '0.001',
                  })))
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
                              Select Symbol
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400 font-mono">
              <span>Binance USDⓈ-M Futures Official Filter Rules Active</span>
              <button
                onClick={() => setShowSymbolSearchModal(false)}
                className="px-4 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
