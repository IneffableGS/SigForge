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
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { AttributionView } from './components/AttributionView';
import { ControlledSimulationView } from './components/ControlledSimulationView';
import { AIModelRegistryView } from './components/AIModelRegistryView';
import { StrategyLifecycleView } from './components/StrategyLifecycleView';
import { LiteratureLibraryView } from './components/LiteratureLibraryView';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { UniverseScannerView } from './components/UniverseScannerView';
import { MarketOverviewView } from './components/MarketOverviewView';
import { ExperimentalTradingView } from './components/ExperimentalTradingView';
import { WorkflowOverview } from './components/WorkflowOverview';
import { PageGrid, Ruler } from './components/ui/PageGrid';
import { AlertsView } from './components/AlertsView';
import { ResearchScreeningView } from './components/ResearchScreeningView';
import { ResearchPipelineView } from './components/ResearchPipelineView';
import { StrategyDeskView } from './components/StrategyDeskView';
import { ExecutionChannelsView } from './components/ExecutionChannelsView';
import { CopilotPanel } from './components/CopilotPanel';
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
  type ModelsSub,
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
  Workflow,
  ScanSearch,
  Bot,
  Cpu,
  ShieldCheck,
} from 'lucide-react';
import { Panel } from './components/ui/Panel';
import { Tag } from './components/ui/Tag';
import { Readout, ReadoutItem } from './components/ui/Readout';

const MainAppContent: React.FC = () => {
  const [route, setRoute] = useHashRoute();
  const { t } = useI18n();
  const activeTab = route.tab;
  const tradingSubTab = (route.tab === 'trading' ? route.sub : DEFAULT_SUB.trading) as TradingSub;
  const researchSubTab = (route.tab === 'research' ? route.sub : DEFAULT_SUB.research) as ResearchSub;
  const governanceSubTab = (route.tab === 'governance' ? route.sub : DEFAULT_SUB.governance) as GovernanceSub;
  const modelsSubTab = (route.tab === 'models' ? route.sub : DEFAULT_SUB.models) as ModelsSub;
  const setTradingSubTab = (sub: TradingSub) => setRoute({ tab: 'trading', sub });
  const setResearchSubTab = (sub: ResearchSub) => setRoute({ tab: 'research', sub });
  const setGovernanceSubTab = (sub: GovernanceSub) => setRoute({ tab: 'governance', sub });
  const setModelsSubTab = (sub: ModelsSub) => setRoute({ tab: 'models', sub });

  const {
    currentSnapshot,
    councilConsensus,
    positions,
    generateTradeIntent,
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
  // Readout labels drop the trailing colon the inline strings carry ("信心水平：" reads "信心水平").
  const bareLabel = (label: string) => label.replace(/[：:]\s*$/, '');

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

      <main className="flex-1 max-w-[1480px] w-full mx-auto px-[var(--page-gutter)] pt-8 pb-16 space-y-7">
        {/* Workflow overview: the read-only page of the main line (DESIGN.md "Workflow Overview") */}
        {activeTab === 'workflow' && <WorkflowOverview />}

        {/* ========================================================================= */}
        {/* WORKBENCH 1: TRADING & OMS COCKPIT                                        */}
        {/* ========================================================================= */}
        {activeTab === 'trading' && (
          <div className="space-y-7">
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
              <div className="space-y-7">
                {/* Top: Candlestick & Volume chart with indicators */}
                <CandleChart />

                {/* Real-time Binance Funding Rates & Contract Settlement Monitoring */}
                <BinanceFundingRateWidget />

                {/* Council: one wide section. The stance leads a readout rail; the actions sit in its head. */}
                <Panel
                  title={t('app.council.title')}
                  actions={
                    <>
                      {/* Without a backend execution intent (no analysis, or HOLD) nothing can be drafted. */}
                      <button
                        type="button"
                        onClick={handleDraftIntent}
                        disabled={!backendIntent}
                        className={`sf-btn ${!backendIntent ? 'sf-btn-secondary' : backendIntent.side === 'SELL' ? 'sf-btn-danger' : 'sf-btn-action'}`}
                        title={backendIntent ? t('app.council.draftIntentTitle', { side: backendIntent.side }) : draftBlockedTitle}
                      >
                        <span>{t('app.council.draftIntent', { side: backendIntent?.side ?? null })}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => runAnalysis(undefined, true)}
                        className={`sf-btn ${backendIntent ? 'sf-btn-secondary' : 'sf-btn-action'}`}
                      >
                        <Zap className={`w-3.5 h-3.5 ${backendIntent ? 'text-tide' : ''}`} aria-hidden="true" />
                        <span>{isAnalyzing ? t('app.council.running') : t('app.council.run')}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setTradingSubTab('council')}
                        className="sf-btn sf-btn-quiet"
                      >
                        <span>{t('app.council.viewAllSeats')}</span>
                      </button>
                    </>
                  }
                >
                  <Readout label={t('app.council.title')}>
                    <ReadoutItem
                      lead
                      label={bareLabel(t('app.council.consensusStance'))}
                      value={councilConsensus.source === 'backend' ? councilConsensus.overallStance : '--'}
                      tone={
                        councilConsensus.source !== 'backend'
                          ? 'muted'
                          : councilConsensus.overallStance === 'LONG'
                          ? 'up'
                          : councilConsensus.overallStance === 'SHORT'
                          ? 'down'
                          : undefined
                      }
                    />
                    <ReadoutItem
                      label={bareLabel(t('app.council.conviction'))}
                      value={councilConsensus.source === 'backend' ? `${councilConsensus.convictionPct}%` : '--'}
                    />
                    <ReadoutItem
                      label={bareLabel(t('app.council.regime'))}
                      value={councilConsensus.source === 'backend' ? councilConsensus.regime.replace('_', ' ') : '--'}
                    />
                    <ReadoutItem
                      label={bareLabel(t('app.council.forecastReturn'))}
                      value={formatBps(councilConsensus.forecast?.returnBps)}
                      tone={
                        !isNum(councilConsensus.forecast?.returnBps)
                          ? 'muted'
                          : councilConsensus.forecast.returnBps >= 0
                          ? 'up'
                          : 'down'
                      }
                      note={
                        councilConsensus.forecast && isNum(councilConsensus.forecast.horizonBars)
                          ? t('app.council.forecastHorizon', {
                              bars: councilConsensus.forecast.horizonBars,
                              tf: councilConsensus.forecast.timeframe ?? '--',
                              conf: isNum(councilConsensus.forecast.confidence)
                                ? `${(councilConsensus.forecast.confidence * 100).toFixed(0)}%`
                                : '--',
                            })
                          : undefined
                      }
                    />
                    <ReadoutItem
                      label={bareLabel(t('app.council.recommendedLev'))}
                      value={councilConsensus.recommendedLeverage ? `${councilConsensus.recommendedLeverage}x` : '--'}
                      tone="sim"
                    />
                  </Readout>

                  <div className="mt-6 pt-5 border-t border-line">
                    <p className="text-[14px] leading-relaxed text-ink-3 italic max-w-[90ch]">
                      {councilConsensus.source === 'backend'
                        ? `"${councilConsensus.summaryRationale}"`
                        : t('council.noAnalysis', { symbol: currentSnapshot?.symbol ?? null })}
                    </p>
                  </div>
                </Panel>

                {/* Positions (OMS truth on mainnet, the simulated account otherwise): one wide section, one row each */}
                <Panel
                  title={t(environment === 'mainnet' ? 'app.positions.titleMainnet' : 'app.positions.titleSim')}
                  badge={<Tag>{mainnetUnreadable ? '--' : t('app.positions.openCount', { n: positions.length })}</Tag>}
                  actions={
                    <button
                      type="button"
                      onClick={() => setTradingSubTab('execution')}
                      className="sf-btn sf-btn-secondary"
                    >
                      <span>{t('app.positions.openDesk')}</span>
                    </button>
                  }
                >
                  {positions.length === 0 ? (
                    <p className="sf-empty text-left">
                      {mainnetUnreadable ? t('app.positions.unreadable') : t('app.positions.empty')}
                    </p>
                  ) : (
                    <ul className="sf-rows text-xs">
                      {positions.map(pos => (
                        <li
                          key={pos.id}
                          className="py-3 first:pt-0 grid grid-cols-2 md:grid-cols-[minmax(0,1.2fr)_minmax(0,2.4fr)_minmax(0,1fr)_auto] items-baseline gap-x-6 gap-y-1"
                        >
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <span className="font-semibold text-ink">{pos.symbol}</span>
                            <Tag tone={pos.side === 'LONG' ? 'up' : 'down'}>
                              {pos.side} {isNum(pos.leverage) ? `${pos.leverage}x` : '--'}
                            </Tag>
                          </div>
                          <div className="text-[13px] text-ink-3 tabular-nums">
                            {t('app.positions.size', { size: formatUsdt(pos.sizeUsdt), price: formatUsdt(pos.entryPrice) })}
                          </div>
                          <div
                            className={`font-semibold tabular-nums ${
                              !isNum(pos.unrealizedPnlUsdt) ? 'text-ink-4' : pos.unrealizedPnlUsdt >= 0 ? 'text-up' : 'text-down'
                            }`}
                          >
                            {formatUsdt(pos.unrealizedPnlUsdt)}
                          </div>
                          <button
                            type="button"
                            // Closing needs the OMS page's confirmation step; the cockpit only links there.
                            onClick={() => setTradingSubTab('execution')}
                            className="justify-self-start md:justify-self-end text-[13px] text-ink-3 underline hover:text-down transition-colors"
                          >
                            {t('app.positions.close')}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </Panel>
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
          <div className="space-y-7">
            {/* Ordered along the workflow: discover, decide candidates, validate, lifecycle, feedback, priors, market */}
            <SubNav<ResearchSub>
              items={[
                  { id: 'pipeline', label: t('app.research.pipeline'), icon: Workflow },
                  { id: 'screening', label: t('app.research.screening'), icon: ScanSearch },
                  { id: 'evidence', label: t('app.research.evidence'), icon: BookOpen },
                  { id: 'lifecycle', label: t('app.research.lifecycle'), icon: Layers },
                  { id: 'attribution', label: t('app.research.attribution'), icon: BarChart3 },
                  { id: 'literature', label: t('app.research.literature'), icon: BookOpen },
                  { id: 'radar', label: t('app.research.radar'), icon: Activity },
              ]}
              active={researchSubTab}
              onSelect={setResearchSubTab}
            />

            {researchSubTab === 'pipeline' && <ResearchPipelineView />}
            {researchSubTab === 'evidence' && <ResearchEvidenceView />}
            {researchSubTab === 'lifecycle' && (
              <>
                <StrategyLifecycleView />
                {/* The copilot only drafts hypotheses for review (an LLM component under the evidence freeze) */}
                <CopilotPanel />
              </>
            )}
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
        {activeTab === 'models' && (
          <div className="space-y-7">
            {/* Along the workflow: the running strategies, the model evidence, the channels an order can take */}
            <SubNav<ModelsSub>
              items={[
                  { id: 'strategies', label: t('app.models.strategies'), icon: Bot },
                  { id: 'evaluation', label: t('app.models.evaluation'), icon: Cpu },
                  { id: 'channels', label: t('app.models.channels'), icon: ShieldCheck },
              ]}
              active={modelsSubTab}
              onSelect={setModelsSubTab}
            />
            {modelsSubTab === 'strategies' && <StrategyDeskView onOpenDetail={() => setTradingSubTab('experimental')} />}
            {modelsSubTab === 'evaluation' && <AIModelRegistryView />}
            {modelsSubTab === 'channels' && <ExecutionChannelsView />}
          </div>
        )}
        {activeTab === 'data-layers' && <MarketOverviewView />}

        {/* ========================================================================= */}
        {/* WORKBENCH 4: GOVERNANCE & AUDIT CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'governance' && (
          <div className="space-y-7">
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
      <footer className="relative py-6 text-xs text-ink-4">
        <Ruler edge="top" />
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
