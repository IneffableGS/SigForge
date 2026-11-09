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
import { WorkflowOverview } from './components/WorkflowOverview';
import { PageGrid } from './components/ui/PageGrid';
import { AlertsView } from './components/AlertsView';
import { ResearchScreeningView } from './components/ResearchScreeningView';
import { formatUsdt, formatBps, isNum } from './utils/math';
import { useI18n } from './i18n';
import { SubNav } from './components/ui/SubNav';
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

  return (
    <div className="relative isolate min-h-screen bg-canvas text-slate-300 flex flex-col">
      {/* The page grid behind every view (DESIGN.md "Background Grid") */}
      <PageGrid />
      <Header
        activeTab={activeTab}
        setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))}
        onNavigateToScanner={() => {
          setTradingSubTab('scanner');
        }}
      />

      <main className="flex-1 max-w-[1480px] w-full mx-auto px-[var(--page-gutter)] pt-5 pb-10 space-y-6">
        {/* Workflow overview: the read-only page of the main line (DESIGN.md "Workflow Overview") */}
        {activeTab === 'workflow' && <WorkflowOverview />}

        {/* ========================================================================= */}
        {/* WORKBENCH 1: TRADING & OMS COCKPIT                                        */}
        {/* ========================================================================= */}
        {activeTab === 'trading' && (
          <div className="space-y-6">
            <SubNav<TradingSub>
              items={[
                  { id: 'cockpit', label: t('app.trading.cockpit'), icon: BarChart3 },
                  { id: 'scanner', label: t('app.trading.scanner'), icon: TrendingUp },
                  { id: 'council', label: t('app.trading.council'), icon: Brain },
                  { id: 'execution', label: t('app.trading.execution'), icon: Sliders },
                  { id: 'experimental', label: t('app.trading.experimental'), icon: Activity },
              ]}
              active={tradingSubTab}
              onSelect={setTradingSubTab}
            />

            {tradingSubTab === 'cockpit' && (
              <div className="space-y-6">
                {/* Top: Candlestick & Volume chart with indicators */}
                <CandleChart />

                {/* Real-time Binance Funding Rates & Contract Settlement Monitoring */}
                <BinanceFundingRateWidget />

                {/* Middle Cockpit: 3 columns */}
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                  {/* Left Column: Decision Council Quick Stance */}
                  <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between">
                    <div>
                      <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                        <div className="flex items-center space-x-2">
                          <Brain className="w-4 h-4 text-cyan-400" />
                          <h3 className="font-extrabold text-sm text-slate-100">{t('app.council.title')}</h3>
                        </div>
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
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
                            {councilConsensus.source === 'backend' ? councilConsensus.overallStance : '--'}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.conviction')}</span>
                          <span className="text-sm font-bold font-mono text-cyan-400">
                            {councilConsensus.source === 'backend' ? `${councilConsensus.convictionPct}%` : '--'}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.regime')}</span>
                          <span className="text-xs font-mono uppercase font-bold text-slate-200">
                            {councilConsensus.source === 'backend' ? councilConsensus.regime.replace('_', ' ') : '--'}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.forecast12h')}</span>
                          <span className={`text-xs font-mono font-bold ${isNum(councilConsensus.horizonBpsExpected.h12) ? 'text-emerald-400' : 'text-slate-400'}`}>
                            {formatBps(councilConsensus.horizonBpsExpected.h12)}
                          </span>
                        </div>

                        <div className="flex items-baseline justify-between">
                          <span className="text-xs font-mono text-slate-400">{t('app.council.recommendedLev')}</span>
                          <span className="text-xs font-mono font-black text-indigo-400 bg-indigo-950/80 px-1.5 py-0.5 rounded border border-indigo-800/60">
                            {councilConsensus.recommendedLeverage ? `${councilConsensus.recommendedLeverage}x` : '--'}
                          </span>
                        </div>

                        <p className="text-xs text-slate-400 italic pt-2 border-t border-slate-800/80 line-clamp-3">
                          {councilConsensus.source === 'backend'
                            ? `"${councilConsensus.summaryRationale}"`
                            : t('council.noAnalysis', { symbol: currentSnapshot?.symbol ?? null })}
                        </p>
                      </div>
                    </div>

                    <div className="pt-3 space-y-2">
                      <button
                        onClick={() => runAnalysis(undefined, true)}
                        className="w-full py-2 rounded-lg bg-cyan-950 hover:border-cyan-500 text-xs font-bold text-cyan-300 border border-cyan-800/80 transition-all flex items-center justify-center space-x-1.5 shadow-sm"
                      >
                        <Zap className={`w-3.5 h-3.5 text-cyan-400 ${isAnalyzing ? '' : ''}`} />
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
                        {/* No analysis means no direction: the BUY fallback is never offered as a draft. */}
                        <button
                          onClick={handleDraftIntent}
                          disabled={councilConsensus.source !== 'backend'}
                          className={`flex-1 py-2 rounded-lg font-extrabold text-xs transition-all shadow-md flex items-center justify-center space-x-1 disabled:opacity-40 disabled:cursor-not-allowed ${
                            targetDirection === 'SELL'
                              ? 'bg-rose-600 hover:bg-rose-500 text-white'
                              : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950'
                          }`}
                          title={
                            councilConsensus.source === 'backend'
                              ? t('app.council.draftIntentTitle', { side: targetDirection })
                              : t('council.noAnalysis', { symbol: currentSnapshot?.symbol ?? null })
                          }
                        >
                          <span>
                            {councilConsensus.source === 'backend'
                              ? t('app.council.draftIntent', { side: targetDirection })
                              : t('app.council.draftIntent', { side: null })}
                          </span>
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Middle Column: Active Positions (OMS Truth) */}
                  <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between">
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
                                    className={`px-1 py-0.2 rounded text-[11px] font-bold ${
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
                                  className="text-[11px] text-slate-400 hover:text-rose-400 mt-0.5 underline block ml-auto"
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
            <SubNav<ResearchSub>
              items={[
                  { id: 'evidence', label: t('app.research.evidence'), icon: BookOpen },
                  { id: 'lifecycle', label: t('app.research.lifecycle'), icon: Layers },
                  { id: 'radar', label: t('app.research.radar'), icon: Activity },
                  { id: 'attribution', label: t('app.research.attribution'), icon: Layers },
                  { id: 'literature', label: t('app.research.literature'), icon: BookOpen },
                  { id: 'screening', label: t('app.research.screening'), icon: Layers },
              ]}
              active={researchSubTab}
              onSelect={setResearchSubTab}
            />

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
            <SubNav<GovernanceSub>
              items={[
                  { id: 'simulation', label: t('app.governance.simulation'), icon: Sliders },
                  { id: 'audit', label: t('app.governance.audit'), icon: Terminal },
                  { id: 'scorecard', label: t('app.governance.scorecard'), icon: Award },
                  { id: 'alerts', label: t('app.governance.alerts'), icon: Bell },
              ]}
              active={governanceSubTab}
              onSelect={setGovernanceSubTab}
            />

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
      <footer className="border-t border-slate-800 bg-surface/90 py-5 text-xs text-slate-400">
        <div className="max-w-[1480px] mx-auto px-[var(--page-gutter)] flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-semibold text-slate-200">SigForge Alpha OS</span>
            <span aria-hidden="true" className="w-1 h-1 rounded-full bg-slate-600" />
            <span>{t('app.footer.workbenches')}</span>
            <span aria-hidden="true" className="w-1 h-1 rounded-full bg-slate-600" />
            <span className="text-cyan-400">{t('app.footer.tagline')}</span>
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
