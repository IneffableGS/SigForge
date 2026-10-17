import React, { useState } from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { BinanceFundingRateWidget } from './components/BinanceFundingRateWidget';
import { CandleChart } from './components/CandleChart';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AlphaScorecardView } from './components/AlphaScorecardView';
import { MarketRadar } from './components/MarketRadar';
import { AuditTrail } from './components/AuditTrail';
import { CommandConsole } from './components/CommandConsole';
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { ControlledSimulationView } from './components/ControlledSimulationView';
import { AIModelRegistryView } from './components/AIModelRegistryView';
import { formatUsdt, formatBps } from './utils/math';
import {
  Brain,
  ShieldCheck,
  TrendingUp,
  Activity,
  ArrowRight,
  Sliders,
  Award,
} from 'lucide-react';

const MainAppContent: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('overview');
  const {
    currentSnapshot,
    councilConsensus,
    positions,
    generateTradeIntent,
    hypotheses,
    closePosition,
  } = useSigForge();

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex flex-col">
      <Header activeTab={activeTab} setActiveTab={setActiveTab} />

      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 space-y-6">
        {activeTab === 'overview' && (
          <div className="space-y-6">
            {/* Top: Candlestick & Volume chart with indicators */}
            <CandleChart />

            {/* Real-time Binance Funding Rates & Contract Settlement Monitoring */}
            <BinanceFundingRateWidget />

            {/* Middle Cockpit: 3 columns */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Left Column: Decision Council Quick Stance */}
              <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                    <div className="flex items-center space-x-2">
                      <Brain className="w-4 h-4 text-cyan-400" />
                      <h3 className="font-extrabold text-sm text-slate-100">Council Deliberation</h3>
                    </div>
                    <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
                      L4 Quorum
                    </span>
                  </div>

                  <div className="my-3.5 space-y-2.5">
                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-mono text-slate-400">Consensus Stance:</span>
                      <span
                        className={`text-base font-black font-mono px-2 py-0.5 rounded ${
                          councilConsensus.overallStance === 'LONG'
                            ? 'text-emerald-400 bg-emerald-950/80 border border-emerald-800'
                            : councilConsensus.overallStance === 'SHORT'
                            ? 'text-rose-400 bg-rose-950/80 border border-rose-800'
                            : 'text-slate-300 bg-slate-900 border border-slate-800'
                        }`}
                      >
                        {councilConsensus.overallStance}
                      </span>
                    </div>

                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-mono text-slate-400">Conviction Level:</span>
                      <span className="text-sm font-bold font-mono text-cyan-400">
                        {councilConsensus.convictionPct}%
                      </span>
                    </div>

                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-mono text-slate-400">Market Regime:</span>
                      <span className="text-xs font-mono uppercase font-bold text-slate-200">
                        {councilConsensus.regime.replace('_', ' ')}
                      </span>
                    </div>

                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-mono text-slate-400">L2 Horizon (12h):</span>
                      <span className="text-xs font-mono font-bold text-emerald-400">
                        {formatBps(councilConsensus.horizonBpsExpected.h12)}
                      </span>
                    </div>

                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-mono text-slate-400">Recommended Lev:</span>
                      <span className="text-xs font-mono font-black text-indigo-400 bg-indigo-950/80 px-1.5 py-0.5 rounded border border-indigo-800/60">
                        {councilConsensus.recommendedLeverage || 37}x
                      </span>
                    </div>

                    <p className="text-xs text-slate-400 italic pt-2 border-t border-slate-800/80 line-clamp-3">
                      "{councilConsensus.summaryRationale}"
                    </p>
                  </div>
                </div>

                <div className="pt-2 flex items-center space-x-2">
                  <button
                    onClick={() => setActiveTab('council')}
                    className="flex-1 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 border border-slate-700 transition-all flex items-center justify-center space-x-1"
                  >
                    <span>View All 4 Seats</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => {
                      generateTradeIntent('BUY');
                      setActiveTab('execution');
                    }}
                    className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-extrabold text-xs transition-all shadow-md shadow-cyan-600/20"
                  >
                    Draft Intent
                  </button>
                </div>
              </div>

              {/* Middle Column: Active Positions (OMS Truth) */}
              <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                    <div className="flex items-center space-x-2">
                      <ShieldCheck className="w-4 h-4 text-emerald-400" />
                      <h3 className="font-extrabold text-sm text-slate-100">OMS Active Positions</h3>
                    </div>
                    <span className="text-xs font-mono text-cyan-400 font-bold">
                      {positions.length} / 3 Open
                    </span>
                  </div>

                  <div className="my-3 space-y-2">
                    {positions.length === 0 ? (
                      <div className="py-8 text-center text-xs font-mono text-slate-400">
                        Zero positions open. PortfolioEngine is flat.
                      </div>
                    ) : (
                      positions.map(pos => (
                        <div
                          key={pos.id}
                          className="p-2.5 bg-slate-950/70 border border-slate-800 rounded-lg text-xs font-mono flex items-center justify-between"
                        >
                          <div>
                            <div className="flex items-center space-x-2">
                              <span className="font-bold text-slate-100">{pos.symbol}</span>
                              <span
                                className={`px-1 py-0.2 rounded text-[10px] font-bold ${
                                  pos.side === 'LONG'
                                    ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                                    : 'bg-rose-950 text-rose-400 border border-rose-800'
                                }`}
                              >
                                {pos.side} {pos.leverage}x
                              </span>
                            </div>
                            <div className="text-[11px] text-slate-400 mt-0.5">
                              Size: {formatUsdt(pos.sizeUsdt)} @ {formatUsdt(pos.entryPrice)}
                            </div>
                          </div>

                          <div className="text-right">
                            <div
                              className={`font-bold ${
                                pos.unrealizedPnlUsdt >= 0 ? 'text-emerald-400' : 'text-rose-400'
                              }`}
                            >
                              {formatUsdt(pos.unrealizedPnlUsdt)}
                            </div>
                            <button
                              onClick={() => closePosition(pos.id)}
                              className="text-[10px] text-slate-400 hover:text-rose-400 mt-0.5 underline block ml-auto"
                            >
                              Close
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="pt-2">
                  <button
                    onClick={() => setActiveTab('execution')}
                    className="w-full py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 border border-slate-700 transition-all flex items-center justify-center space-x-1"
                  >
                    <span>Open Full L5 Execution OMS</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {/* Right Column: Interactive CLI Console */}
              <CommandConsole />
            </div>
          </div>
        )}

        {activeTab === 'research' && <ResearchEvidenceView />}

        {activeTab === 'simulation' && <ControlledSimulationView />}

        {activeTab === 'models' && <AIModelRegistryView />}

        {activeTab === 'council' && (
          <DecisionCouncil onNavigateToExecution={() => setActiveTab('execution')} />
        )}

        {activeTab === 'execution' && <ExecutionPanel />}

        {activeTab === 'scorecard' && <AlphaScorecardView />}

        {activeTab === 'radar' && <MarketRadar />}

        {activeTab === 'audit' && <AuditTrail />}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/60 bg-[#0a0e19] px-6 py-4 text-xs font-mono text-slate-400">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <span className="font-extrabold text-slate-300">SigForge Alpha OS</span>
            <span>•</span>
            <span>Four Planes: Cognition | Policy | Execution | Evolution</span>
            <span>•</span>
            <span className="text-cyan-400">ADR-0002 AI No Direct Execution Invariant</span>
          </div>
          <div>
            <span>Target: React SPA on Vite • TypeScript • Tailwind CSS</span>
          </div>
        </div>
      </footer>
    </div>
  );
};

export function App() {
  return (
    <SigForgeProvider>
      <MainAppContent />
    </SigForgeProvider>
  );
}

export default App;
