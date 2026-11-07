import React, { useMemo } from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { BinanceFundingRateWidget } from './components/BinanceFundingRateWidget';
import { CandleChart } from './components/CandleChart';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AlphaScorecardView } from './components/AlphaScorecardView';
import { MarketRadar } from './components/MarketRadar';
import { RegimeBoardPanel } from './components/RegimeBoardPanel';
import { AuditTrail } from './components/AuditTrail';
import { CommandConsole } from './components/CommandConsole';
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { AttributionView } from './components/AttributionView';
import { ControlledSimulationView } from './components/ControlledSimulationView';
import { AIModelRegistryView } from './components/AIModelRegistryView';
import { StrategyLifecycleView } from './components/StrategyLifecycleView';
import { LiteratureLibraryView } from './components/LiteratureLibraryView';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { UniverseScannerView } from './components/UniverseScannerView';
import { DataLayersView } from './components/DataLayersView';
import { ExperimentalTradingView } from './components/ExperimentalTradingView';
import { AlertsView } from './components/AlertsView';
import { ResearchScreeningView } from './components/ResearchScreeningView';
import { formatUsdt, formatBps } from './utils/math';
import { useI18n } from './i18n';
import { useHashRoute } from './hooks/useHashRoute';
import {
  DEFAULT_SUB,
  parseRoute,
  type TradingSub,
  type ResearchSub,
  type GovernanceSub,
} from './utils/routes';
import {
  Brain,
  ShieldCheck,
  TrendingUp,
  Activity,
  ArrowRight,
  Sliders,
  Award,
  BookOpen,
  Cpu,
  Layers,
  Terminal,
  FileText,
  BarChart3,
  Bell,
  Sparkles,
  Zap,
} from 'lucide-react';

const MainAppContent: React.FC = () => {
  const [route, setRoute] = useHashRoute();
  const { t } = useI18n();
  const activeTab = route.tab;
  const tradingSubTab = (route.tab === 'trading' ? route.sub : DEFAULT_SUB.trading) as TradingSub;
  const researchSubTab = (route.tab === 'research' ? route.sub : DEFAULT_SUB.research) as ResearchSub;
  const governanceSubTab = (route.tab === 'governance' ? route.sub : DEFAULT_SUB.governance) as GovernanceSub;
  const setTradingSubTab = (sub: TradingSub) => setRoute({ tab: 'trading', sub });
  const setResearchSubTab = (sub: ResearchSub) => setRoute({ tab: 'research', sub });
  const setGovernanceSubTab = (sub: GovernanceSub) => setRoute({ tab: 'governance', sub });

  const {
    currentSnapshot,
    councilConsensus,
    positions,
    generateTradeIntent,
    hypotheses,
    closePosition,
    showPipelineModal,
    setShowPipelineModal,
    runAnalysis,
    isAnalyzing,
    latestAnalysis,
    agentSeats,
    selectedLeverage,
  } = useSigForge();

  // Determine directional stance adhering strictly to consensus & seat conviction (preventing strategy divergence)
  const targetDirection: 'BUY' | 'SELL' = useMemo(() => {
    if (latestAnalysis?.executionIntent?.side) {
      return latestAnalysis.executionIntent.side;
    }
    if (councilConsensus.overallStance === 'SHORT' || councilConsensus.compositeScore < -0.05) {
      return 'SELL';
    }
    if (councilConsensus.overallStance === 'LONG' || councilConsensus.compositeScore > 0.05) {
      return 'BUY';
    }
    const shortWeight = (agentSeats || [])
      .filter(s => s.stance === 'STRONG_SHORT' || s.stance === 'LEAN_SHORT' || s.score < 0)
      .reduce((sum, s) => sum + s.weight, 0);
    const longWeight = (agentSeats || [])
      .filter(s => s.stance === 'STRONG_LONG' || s.stance === 'LEAN_LONG' || s.score > 0)
      .reduce((sum, s) => sum + s.weight, 0);
    return shortWeight > longWeight ? 'SELL' : 'BUY';
  }, [latestAnalysis, councilConsensus, agentSeats]);

  const handleDraftIntent = () => {
    const lev = councilConsensus.recommendedLeverage || selectedLeverage || 2;
    generateTradeIntent(targetDirection, 0.05, lev);
    setTradingSubTab('execution');
  };

  const navigateToActivePositions = () => {
    setTradingSubTab('execution');
    setTimeout(() => {
      const el = document.getElementById('oms-truth-active-positions');
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        el.classList.add('ring-2', 'ring-cyan-400', 'shadow-2xl', 'shadow-cyan-500/20');
        setTimeout(() => {
          el.classList.remove('ring-2', 'ring-cyan-400', 'shadow-2xl', 'shadow-cyan-500/20');
        }, 2200);
      }
    }, 150);
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex flex-col">
      <Header
        activeTab={activeTab}
        setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))}
        onNavigateToScanner={() => {
          setTradingSubTab('scanner');
        }}
        onNavigateToExecution={navigateToActivePositions}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 space-y-6">
        {/* ========================================================================= */}
        {/* WORKBENCH 1: TRADING & OMS COCKPIT                                        */}
        {/* ========================================================================= */}
        {activeTab === 'trading' && (
          <div className="space-y-6">
            {/* Sub-workbench Switcher */}
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
              {[
                { id: 'cockpit', label: t('app.trading.cockpit'), icon: BarChart3 },
                { id: 'scanner', label: t('app.trading.scanner'), icon: TrendingUp },
                { id: 'council', label: t('app.trading.council'), icon: Brain },
                { id: 'execution', label: t('app.trading.execution'), icon: Sliders },
                { id: 'experimental', label: t('app.trading.experimental'), icon: Activity },
              ].map(sub => {
                const Icon = sub.icon;
                const isSubActive = tradingSubTab === sub.id;
                return (
                  <button
                    key={sub.id}
                    onClick={() => setTradingSubTab(sub.id as TradingSub)}
                    className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                      isSubActive
                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800 shadow-md shadow-cyan-950/40'
                        : 'bg-slate-900/60 text-slate-400 hover:text-slate-200 border border-slate-800/80'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{sub.label}</span>
                  </button>
                );
              })}
            </div>

            {tradingSubTab === 'cockpit' && (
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
                          <h3 className="font-extrabold text-sm text-slate-100">{t('app.council.title')}</h3>
                        </div>
                        <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
                          {t('app.council.badge')}
                        </span>
                      </div>

                      <div className="my-3.5 space-y-2.5">
                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.consensusStance')}</span>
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
                          <span className="text-xs font-mono text-slate-400">{t('app.council.conviction')}</span>
                          <span className="text-sm font-bold font-mono text-cyan-400">
                            {councilConsensus.convictionPct}%
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.regime')}</span>
                          <span className="text-xs font-mono uppercase font-bold text-slate-200">
                            {councilConsensus.regime.replace('_', ' ')}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.forecast12h')}</span>
                          <span className="text-xs font-mono font-bold text-emerald-400">
                            {formatBps(councilConsensus.horizonBpsExpected.h12)}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.recommendedLev')}</span>
                          <span className="text-xs font-mono font-black text-indigo-400 bg-indigo-950/80 px-1.5 py-0.5 rounded border border-indigo-800/60">
                            {councilConsensus.recommendedLeverage || 37}x
                          </span>
                        </div>

                        <p className="text-xs text-slate-400 italic pt-2 border-t border-slate-800/80 line-clamp-3">
                          "{councilConsensus.summaryRationale}"
                        </p>
                      </div>
                    </div>

                    <div className="pt-3 space-y-2">
                      <button
                        onClick={() => runAnalysis(undefined, true)}
                        className="w-full py-2 rounded-lg bg-gradient-to-r from-cyan-950 via-slate-900 to-indigo-950 hover:border-cyan-500 text-xs font-bold text-cyan-300 border border-cyan-800/80 transition-all flex items-center justify-center space-x-1.5 shadow-sm shadow-cyan-950/40"
                      >
                        <Zap className={`w-3.5 h-3.5 text-cyan-400 ${isAnalyzing ? 'animate-bounce' : ''}`} />
                        <span>{isAnalyzing ? t('app.council.running') : t('app.council.run')}</span>
                      </button>

                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => setTradingSubTab('council')}
                          className="flex-1 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 border border-slate-700 transition-all flex items-center justify-center space-x-1"
                        >
                          <span>{t('app.council.viewAllSeats')}</span>
                          <ArrowRight className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={handleDraftIntent}
                          className={`flex-1 py-2 rounded-lg font-extrabold text-xs transition-all shadow-md flex items-center justify-center space-x-1 ${
                            targetDirection === 'SELL'
                              ? 'bg-rose-600 hover:bg-rose-500 text-white shadow-rose-600/30'
                              : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-cyan-600/20'
                          }`}
                          title={t('app.council.draftIntentTitle', { side: targetDirection })}
                        >
                          <span>{t('app.council.draftIntent', { side: targetDirection })}</span>
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Middle Column: Active Positions (OMS Truth) */}
                  <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between">
                    <div>
                      <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                        <div className="flex items-center space-x-2">
                          <ShieldCheck className="w-4 h-4 text-emerald-400" />
                          <h3 className="font-extrabold text-sm text-slate-100">{t('app.positions.title')}</h3>
                        </div>
                        <span className="text-xs font-mono text-cyan-400 font-bold">
                          {t('app.positions.openCount', { n: positions.length })}
                        </span>
                      </div>

                      <div className="my-3 space-y-2">
                        {positions.length === 0 ? (
                          <div className="py-8 text-center text-xs font-mono text-slate-400">
                            {t('app.positions.empty')}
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
                                  {t('app.positions.size', { size: formatUsdt(pos.sizeUsdt), price: formatUsdt(pos.entryPrice) })}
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
                                  {t('app.positions.close')}
                                </button>
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    </div>

                    <div className="pt-2">
                      <button
                        onClick={() => setTradingSubTab('execution')}
                        className="w-full py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 border border-slate-700 transition-all flex items-center justify-center space-x-1"
                      >
                        <span>{t('app.positions.openDesk')}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Right Column: Interactive CLI Console */}
                  <CommandConsole />
                </div>
              </div>
            )}

            {tradingSubTab === 'scanner' && (
              <UniverseScannerView onNavigateToExecution={() => setTradingSubTab('execution')} />
            )}

            {tradingSubTab === 'council' && (
              <DecisionCouncil onNavigateToExecution={() => setTradingSubTab('execution')} />
            )}

            {tradingSubTab === 'execution' && <ExecutionPanel />}
            {tradingSubTab === 'experimental' && <ExperimentalTradingView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 2: RESEARCH & HYPOTHESIS LAB                                    */}
        {/* ========================================================================= */}
        {activeTab === 'research' && (
          <div className="space-y-6">
            {/* Sub-workbench Switcher */}
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
              {[
                { id: 'evidence', label: t('app.research.evidence'), icon: BookOpen },
                { id: 'lifecycle', label: t('app.research.lifecycle'), icon: Layers },
                { id: 'radar', label: t('app.research.radar'), icon: Activity },
                { id: 'attribution', label: t('app.research.attribution'), icon: Layers },
                { id: 'literature', label: t('app.research.literature'), icon: BookOpen },
                { id: 'screening', label: t('app.research.screening'), icon: Layers },
              ].map(sub => {
                const Icon = sub.icon;
                const isSubActive = researchSubTab === sub.id;
                return (
                  <button
                    key={sub.id}
                    onClick={() => setResearchSubTab(sub.id as ResearchSub)}
                    className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                      isSubActive
                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800 shadow-md shadow-cyan-950/40'
                        : 'bg-slate-900/60 text-slate-400 hover:text-slate-200 border border-slate-800/80'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{sub.label}</span>
                  </button>
                );
              })}
            </div>

            {researchSubTab === 'evidence' && <ResearchEvidenceView />}
            {researchSubTab === 'lifecycle' && <StrategyLifecycleView />}
            {researchSubTab === 'radar' && (
              <>
                <RegimeBoardPanel />
                <MarketRadar />
              </>
            )}
            {researchSubTab === 'attribution' && <AttributionView />}
            {researchSubTab === 'literature' && <LiteratureLibraryView />}
            {researchSubTab === 'screening' && <ResearchScreeningView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 3: MODELS & COMPUTE ENGINE                                      */}
        {/* ========================================================================= */}
        {activeTab === 'models' && <AIModelRegistryView />}
        {activeTab === 'data-layers' && <DataLayersView />}

        {/* ========================================================================= */}
        {/* WORKBENCH 4: GOVERNANCE & AUDIT CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'governance' && (
          <div className="space-y-6">
            {/* Sub-workbench Switcher */}
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
              {[
                { id: 'simulation', label: t('app.governance.simulation'), icon: Sliders },
                { id: 'audit', label: t('app.governance.audit'), icon: Terminal },
                { id: 'scorecard', label: t('app.governance.scorecard'), icon: Award },
                { id: 'alerts', label: t('app.governance.alerts'), icon: Bell },
              ].map(sub => {
                const Icon = sub.icon;
                const isSubActive = governanceSubTab === sub.id;
                return (
                  <button
                    key={sub.id}
                    onClick={() => setGovernanceSubTab(sub.id as GovernanceSub)}
                    className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                      isSubActive
                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800 shadow-md shadow-cyan-950/40'
                        : 'bg-slate-900/60 text-slate-400 hover:text-slate-200 border border-slate-800/80'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{sub.label}</span>
                  </button>
                );
              })}
            </div>

            {governanceSubTab === 'simulation' && <ControlledSimulationView />}
            {governanceSubTab === 'audit' && <AuditTrail />}
            {governanceSubTab === 'scorecard' && <AlphaScorecardView />}
            {governanceSubTab === 'alerts' && <AlertsView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 5: SETTINGS & CHANNEL CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'settings' && <SettingsChannelCenter />}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/60 bg-[#0a0e19] px-6 py-4 text-xs font-mono text-slate-400">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <span className="font-extrabold text-slate-300">SigForge Alpha OS</span>
            <span>•</span>
            <span>{t('app.footer.workbenches')}</span>
            <span>•</span>
            <span className="text-cyan-400">{t('app.footer.tagline')}</span>
          </div>
          <div>
            <span>{t('app.footer.target')}</span>
          </div>
        </div>
      </footer>

      {/* Global Cognition Pipeline Modal */}
      <CognitionPipelineModal
        isOpen={showPipelineModal}
        onClose={() => setShowPipelineModal(false)}
        onNavigateToCouncil={() => setTradingSubTab('council')}
        onNavigateToExecution={() => setTradingSubTab('execution')}
        onNavigateToScanner={() => setTradingSubTab('scanner')}
      />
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
