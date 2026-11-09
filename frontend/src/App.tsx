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
import { backendIntentFor } from './utils/draftIntent';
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
  TrendingUp,
  Activity,
  Sliders,
  Award,
  BookOpen,
  Layers,
  Terminal,
  BarChart3,
  Bell,
  Zap,
} from 'lucide-react';
import { Panel } from './components/ui/Panel';
import { Tag } from './components/ui/Tag';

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
    closePosition,
    showPipelineModal,
    setShowPipelineModal,
    runAnalysis,
    isAnalyzing,
    latestAnalysis,
    selectedSymbol,
    environment,
    binanceAccount,
  } = useSigForge();

  // Only the backend's execution intent gives a direction to draft; HOLD (no intent) drafts nothing.
  const backendIntent = useMemo(() => backendIntentFor(latestAnalysis, selectedSymbol), [latestAnalysis, selectedSymbol]);
  const draftBlockedTitle =
    councilConsensus.source !== 'backend'
      ? t('council.noAnalysis', { symbol: currentSnapshot?.symbol ?? null })
      : t('app.council.noIntent');
  const mainnetUnreadable = environment === 'mainnet' && !binanceAccount?.authenticated;

  const handleDraftIntent = () => {
    if (!backendIntent) return;
    const intent = generateTradeIntent(backendIntent.side, { backend: backendIntent });
    if (intent) setTradingSubTab('execution');
  };

  return (
    <div className="relative isolate min-h-screen bg-canvas text-ink-2 flex flex-col">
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
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-stretch">
                  {/* Council: the stance is the figure; drafting the backend's intent is the next step */}
                  <Panel title={t('app.council.title')} className="flex flex-col">
                    <div>
                      <p className="sf-readout-label">{t('app.council.consensusStance')}</p>
                      <p
                        className={`mt-1 text-[28px] leading-none font-semibold tabular-nums ${
                          councilConsensus.source !== 'backend'
                            ? 'text-ink-4'
                            : councilConsensus.overallStance === 'LONG'
                            ? 'text-up'
                            : councilConsensus.overallStance === 'SHORT'
                            ? 'text-down'
                            : 'text-ink'
                        }`}
                      >
                        {councilConsensus.source === 'backend' ? councilConsensus.overallStance : '--'}
                      </p>
                    </div>

                    <dl className="sf-kv mt-4 pt-4 border-t border-line text-xs">
                      <dt>{t('app.council.conviction')}</dt>
                      <dd>{councilConsensus.source === 'backend' ? `${councilConsensus.convictionPct}%` : '--'}</dd>
                      <dt>{t('app.council.regime')}</dt>
                      <dd>{councilConsensus.source === 'backend' ? councilConsensus.regime.replace('_', ' ') : '--'}</dd>
                      <dt>{t('app.council.forecast12h')}</dt>
                      <dd className={isNum(councilConsensus.horizonBpsExpected.h12) ? 'text-up' : 'text-ink-4'}>
                        {formatBps(councilConsensus.horizonBpsExpected.h12)}
                      </dd>
                      <dt>{t('app.council.recommendedLev')}</dt>
                      <dd className="text-sim">
                        {councilConsensus.recommendedLeverage ? `${councilConsensus.recommendedLeverage}x` : '--'}
                      </dd>
                    </dl>

                    <p className="mt-4 text-xs text-ink-3 italic line-clamp-3">
                      {councilConsensus.source === 'backend'
                        ? `"${councilConsensus.summaryRationale}"`
                        : t('council.noAnalysis', { symbol: currentSnapshot?.symbol ?? null })}
                    </p>

                    <div className="mt-auto pt-5 flex flex-wrap gap-2">
                      {/* Without a backend execution intent (no analysis, or HOLD) nothing can be drafted. */}
                      <button
                        type="button"
                        onClick={handleDraftIntent}
                        disabled={!backendIntent}
                        className={`sf-btn flex-1 ${!backendIntent ? 'sf-btn-secondary' : backendIntent.side === 'SELL' ? 'sf-btn-danger' : 'sf-btn-action'}`}
                        title={backendIntent ? t('app.council.draftIntentTitle', { side: backendIntent.side }) : draftBlockedTitle}
                      >
                        <span>{t('app.council.draftIntent', { side: backendIntent?.side ?? null })}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => runAnalysis(undefined, true)}
                        className={`sf-btn flex-1 ${backendIntent ? 'sf-btn-secondary' : 'sf-btn-action'}`}
                      >
                        <Zap className={`w-3.5 h-3.5 ${backendIntent ? 'text-tide' : ''}`} aria-hidden="true" />
                        <span>{isAnalyzing ? t('app.council.running') : t('app.council.run')}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setTradingSubTab('council')}
                        className="sf-btn sf-btn-quiet w-full"
                      >
                        <span>{t('app.council.viewAllSeats')}</span>
                      </button>
                    </div>
                  </Panel>

                  {/* Positions (OMS truth on mainnet, the simulated account otherwise): one ruled row each */}
                  <Panel
                    title={t(environment === 'mainnet' ? 'app.positions.titleMainnet' : 'app.positions.titleSim')}
                    badge={<Tag>{mainnetUnreadable ? '--' : t('app.positions.openCount', { n: positions.length })}</Tag>}
                    className="flex flex-col"
                  >
                    {positions.length === 0 ? (
                      <p className="sf-empty">
                        {mainnetUnreadable ? t('app.positions.unreadable') : t('app.positions.empty')}
                      </p>
                    ) : (
                      <ul className="sf-rows text-xs">
                        {positions.map(pos => (
                          <li key={pos.id} className="py-2.5 first:pt-0 flex items-start justify-between gap-3">
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-ink">{pos.symbol}</span>
                                <Tag tone={pos.side === 'LONG' ? 'up' : 'down'}>
                                  {pos.side} {isNum(pos.leverage) ? `${pos.leverage}x` : '--'}
                                </Tag>
                              </div>
                              <div className="mt-1 text-[12px] text-ink-4 tabular-nums">
                                {t('app.positions.size', { size: formatUsdt(pos.sizeUsdt), price: formatUsdt(pos.entryPrice) })}
                              </div>
                            </div>

                            <div className="text-right shrink-0">
                              <div
                                className={`font-semibold tabular-nums ${
                                  !isNum(pos.unrealizedPnlUsdt) ? 'text-ink-4' : pos.unrealizedPnlUsdt >= 0 ? 'text-up' : 'text-down'
                                }`}
                              >
                                {formatUsdt(pos.unrealizedPnlUsdt)}
                              </div>
                              <button
                                type="button"
                                onClick={() => closePosition(pos.id)}
                                className="mt-1 text-[12px] text-ink-3 underline hover:text-down transition-colors"
                              >
                                {t('app.positions.close')}
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}

                    <div className="mt-auto pt-5">
                      <button
                        type="button"
                        onClick={() => setTradingSubTab('execution')}
                        className="sf-btn sf-btn-secondary w-full"
                      >
                        <span>{t('app.positions.openDesk')}</span>
                      </button>
                    </div>
                  </Panel>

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
      <footer className="border-t border-line bg-surface py-5 text-xs text-ink-4">
        <div className="max-w-[1480px] mx-auto px-[var(--page-gutter)] flex flex-wrap items-baseline gap-x-8 gap-y-1">
          <span className="font-semibold text-ink-2">SigForge Alpha OS</span>
          <span>{t('app.footer.workbenches')}</span>
          <span className="text-ink-3">{t('app.footer.tagline')}</span>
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
