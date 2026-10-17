import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol, ExecutionEnvironment } from '../types';
import { formatUsdt, formatPercent } from '../utils/math';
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
} from 'lucide-react';

interface HeaderProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

const symbols: MarketSymbol[] = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'DOGE/USDT', 'XRP/USDT'];

export const Header: React.FC<HeaderProps> = ({ activeTab, setActiveTab }) => {
  const {
    selectedSymbol,
    setSelectedSymbol,
    marketSnapshots,
    environment,
    setEnvironment,
    safetyState,
    toggleKillSwitch,
    triggerEmergencyFlatten,
    runAnalysis,
    isAnalyzing,
    positions,
    backendConnected,
    certificationRecord,
    binanceAccount,
  } = useSigForge();

  const [showLiveConfirmModal, setShowLiveConfirmModal] = useState(false);
  const [showFlattenConfirmModal, setShowFlattenConfirmModal] = useState(false);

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
                  <span>L0-L7 Pipeline Active</span>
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
                ? `Binance Authenticated. Wallet: $${binanceAccount.totalWalletBalance.toLocaleString()}`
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
                ? `Binance: 需IP白名单 (${binanceAccount.authError?.code || -2015})`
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

            {/* Run Analyze Button */}
            <button
              onClick={() => runAnalysis()}
              disabled={isAnalyzing}
              className={`flex items-center space-x-1.5 px-3 py-1 rounded-md text-xs font-semibold transition-all shadow-sm ${
                isAnalyzing
                  ? 'bg-slate-800 text-slate-400 cursor-not-allowed'
                  : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold shadow-cyan-600/30'
              }`}
            >
              {isAnalyzing ? (
                <RotateCcw className="w-3.5 h-3.5 animate-spin text-cyan-400" />
              ) : (
                <Play className="w-3.5 h-3.5 fill-current" />
              )}
              <span>{isAnalyzing ? 'Analyzing...' : 'Run L1→L4'}</span>
            </button>

            {/* Kill Switch */}
            <button
              onClick={toggleKillSwitch}
              className={`flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold border transition-all ${
                safetyState === 'HALTED'
                  ? 'bg-emerald-600 text-white border-emerald-500 hover:bg-emerald-500'
                  : 'bg-rose-950/80 text-rose-300 border-rose-800 hover:bg-rose-900/90'
              }`}
              title="Immediate L5 Execution Gate freeze"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>{safetyState === 'HALTED' ? 'Disengage Kill Switch' : 'Kill Switch'}</span>
            </button>

            {/* Emergency Flatten */}
            {positions.length > 0 && (
              <button
                onClick={() => setShowFlattenConfirmModal(true)}
                className="flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-amber-950/80 text-amber-300 border border-amber-800 hover:bg-amber-900/90 transition-all"
                title="Force-close all positions at market price"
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
              Universe:
            </span>
            <div className="flex items-center space-x-1.5">
              {symbols.map(sym => {
                const snap = marketSnapshots[sym];
                const isSelected = selectedSymbol === sym;
                const isPositive = snap.change24hPct >= 0;

                return (
                  <button
                    key={sym}
                    onClick={() => setSelectedSymbol(sym)}
                    className={`px-3 py-1.5 rounded-lg flex items-center space-x-2 text-xs font-mono transition-all border ${
                      isSelected
                        ? 'bg-slate-800/90 border-cyan-500 text-slate-100 shadow-sm shadow-cyan-500/10'
                        : 'bg-slate-900/60 border-slate-800/80 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                    }`}
                  >
                    <span className="font-bold text-slate-200">{sym.split('/')[0]}</span>
                    <span className="text-slate-300 font-medium">
                      {formatUsdt(snap.lastPrice, sym === 'DOGE/USDT' ? 4 : sym === 'XRP/USDT' ? 3 : 1)}
                    </span>
                    <span
                      className={`text-[11px] font-bold ${
                        isPositive ? 'text-emerald-400' : 'text-rose-400'
                      }`}
                    >
                      {formatPercent(snap.change24hPct)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Quick Active Position Count indicator */}
          <div className="flex items-center space-x-3 text-xs text-slate-400 font-mono">
            <div className="flex items-center space-x-1.5 bg-slate-900 px-2.5 py-1 rounded border border-slate-800">
              <span className="text-slate-400">Open Positions:</span>
              <span className="font-bold text-cyan-400">{positions.length} / 3</span>
            </div>
            <div className="flex items-center space-x-1.5 bg-slate-900 px-2.5 py-1 rounded border border-slate-800">
              <span className="text-slate-400">Unrealized PnL:</span>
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
          </div>
        </div>

        {/* Primary Navigation Tabs */}
        <div className="px-4 flex items-center space-x-1 border-t border-slate-800/40 bg-slate-950/20 overflow-x-auto">
          {[
            { id: 'overview', label: 'Overview & Market', icon: BarChart3 },
            { id: 'research', label: 'Offline Research & Evidence (Goal 1)', icon: BookOpen },
            { id: 'simulation', label: 'Controlled Simulation (Goal 2)', icon: Sliders },
            { id: 'models', label: 'AI Models & Registry (Goal 3)', icon: Sparkles },
            { id: 'council', label: 'Decision Council (L4)', icon: Cpu },
            { id: 'execution', label: 'L5 OMS & Execution', icon: Sliders },
            { id: 'scorecard', label: 'Alpha Lifecycle (L7)', icon: Layers },
            { id: 'radar', label: 'Market Radar & News', icon: Activity },
            { id: 'audit', label: 'System Audit Trail', icon: Terminal },
          ].map(tab => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center space-x-2 px-3.5 py-2.5 text-xs font-semibold border-b-2 transition-all ${
                  isActive
                    ? 'border-cyan-400 text-cyan-400 bg-cyan-950/20'
                    : 'border-transparent text-slate-400 hover:text-slate-200 hover:border-slate-700'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-cyan-400' : 'text-slate-400'}`} />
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

      {/* Confirmation Modal for Emergency Flatten */}
      {showFlattenConfirmModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border-2 border-amber-600 rounded-xl max-w-md w-full p-6 shadow-2xl shadow-amber-950/40">
            <div className="flex items-center space-x-3 mb-4 text-amber-400">
              <Flame className="w-8 h-8 flex-shrink-0" />
              <div>
                <h3 className="font-extrabold text-lg text-slate-100">Emergency Flatten Protocol</h3>
                <p className="text-xs text-amber-300">L5 Frozen Zone Action</p>
              </div>
            </div>

            <p className="text-xs text-slate-300 mb-4 leading-relaxed">
              This will instantaneously market-close all <strong>{positions.length}</strong> open positions across
              the OMS truth ledger and adjust safety state to <code>DEGRADED</code>.
            </p>

            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => setShowFlattenConfirmModal(false)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  triggerEmergencyFlatten();
                  setShowFlattenConfirmModal(false);
                }}
                className="px-4 py-2 rounded-lg text-xs font-bold bg-amber-600 text-slate-950 hover:bg-amber-500 font-extrabold shadow-md shadow-amber-600/30"
              >
                Execute Flatten Now
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
