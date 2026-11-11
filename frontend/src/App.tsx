import React from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { CandleChart } from './components/CandleChart';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AuditTrail } from './components/AuditTrail';
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { AttributionView } from './components/AttributionView';
import { ControlledSimulationView } from './components/ControlledSimulationView';
import { LiteratureLibraryView } from './components/LiteratureLibraryView';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { MarketOverviewView } from './components/MarketOverviewView';
import { ExperimentalTradingView } from './components/ExperimentalTradingView';
import { WorkflowOverview } from './components/WorkflowOverview';
import { PageGrid, Ruler } from './components/ui/PageGrid';
import { AlertsView } from './components/AlertsView';
import { ResearchOverviewView } from './components/ResearchOverviewView';
import { FactorLibraryView } from './components/FactorLibraryView';
import { FactorDiscoveryView } from './components/FactorDiscoveryView';
import { HypothesisValidationView } from './components/HypothesisValidationView';
import { ModelExperimentsView } from './components/ModelExperimentsView';
import { StrategyResearchView } from './components/StrategyResearchView';
import { StrategyDeskView } from './components/StrategyDeskView';
import { ExecutionChannelsView } from './components/ExecutionChannelsView';
import { formatUsdt, isNum } from './utils/math';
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
  Activity,
  Sliders,
  Award,
  BookOpen,
  Terminal,
  BarChart3,
  Bell,
  Workflow,
  ScanSearch,
  Bot,
  Cpu,
  ShieldCheck,
  Sigma,
  FlaskConical,
  LineChart,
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
  const modelsSubTab = (route.tab === 'models' ? route.sub : DEFAULT_SUB.models) as ModelsSub;
  const setTradingSubTab = (sub: TradingSub) => setRoute({ tab: 'trading', sub });
  const setResearchSubTab = (sub: ResearchSub) => setRoute({ tab: 'research', sub });
  const setGovernanceSubTab = (sub: GovernanceSub) => setRoute({ tab: 'governance', sub });
  const setModelsSubTab = (sub: ModelsSub) => setRoute({ tab: 'models', sub });

  const {
    positions,
    positionsReadable,
    showPipelineModal,
    setShowPipelineModal,
    environment,
  } = useSigForge();

  return (
    <div className="relative isolate min-h-screen bg-canvas text-ink-2 flex flex-col">
      {/* The page grid behind every view (DESIGN.md "Background Grid") */}
      <PageGrid />
      <Header activeTab={activeTab} setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))} />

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
                  { id: 'council', label: t('app.trading.council'), icon: Brain },
                  { id: 'execution', label: t('app.trading.execution'), icon: Sliders },
              ]}
              active={tradingSubTab}
              onSelect={setTradingSubTab}
            />

            {tradingSubTab === 'cockpit' && (
              <div className="space-y-7">
                {/* Top: Candlestick & Volume chart with indicators */}
                <CandleChart />

                {/* Positions (OMS truth: the mainnet account, or the experimental trader's demo account): one wide section, one row each */}
                <Panel
                  title={t(environment === 'mainnet' ? 'app.positions.titleMainnet' : 'app.positions.titleDemo')}
                  badge={<Tag>{!positionsReadable ? '--' : t('app.positions.openCount', { n: positions.length })}</Tag>}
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
                  {positions.length === 0 || !positionsReadable ? (
                    <p className="sf-empty text-left">
                      {!positionsReadable ? t('app.positions.unreadable') : t('app.positions.empty')}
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

            {tradingSubTab === 'council' && (
              <DecisionCouncil />
            )}

            {tradingSubTab === 'execution' && <ExecutionPanel />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 2: RESEARCH & HYPOTHESIS LAB                                    */}
        {/* ========================================================================= */}
        {activeTab === 'research' && (
          <div className="space-y-7">
            {/* Along the research main line: what has predictive power (hypothesis, factor, evaluation, validation) */}
            <SubNav<ResearchSub>
              items={[
                  { id: 'overview', label: t('app.research.overview'), icon: Workflow },
                  { id: 'factors', label: t('app.research.factors'), icon: Sigma },
                  { id: 'discovery', label: t('app.research.discovery'), icon: ScanSearch },
                  { id: 'validation', label: t('app.research.validation'), icon: FlaskConical },
                  { id: 'evidence', label: t('app.research.evidence'), icon: Award },
                  { id: 'literature', label: t('app.research.literature'), icon: BookOpen },
              ]}
              active={researchSubTab}
              onSelect={setResearchSubTab}
            />

            {researchSubTab === 'overview' && <ResearchOverviewView />}
            {researchSubTab === 'factors' && (
              <FactorLibraryView
                entryId={route.item ?? null}
                onSelect={id => setRoute({ tab: 'research', sub: 'factors', ...(id ? { item: id } : {}) })}
              />
            )}
            {researchSubTab === 'discovery' && <FactorDiscoveryView />}
            {researchSubTab === 'validation' && <HypothesisValidationView />}
            {researchSubTab === 'evidence' && <ResearchEvidenceView />}
            {researchSubTab === 'literature' && <LiteratureLibraryView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 3: MODELS & COMPUTE ENGINE                                      */}
        {/* ========================================================================= */}
        {activeTab === 'models' && (
          <div className="space-y-7">
            {/* Along the research main line: how it becomes a book that runs (model, strategy, backtest), then
                the incubation exit and the execution feedback */}
            <SubNav<ModelsSub>
              items={[
                  { id: 'experiments', label: t('app.models.experiments'), icon: Cpu },
                  { id: 'backtests', label: t('app.models.backtests'), icon: LineChart },
                  { id: 'strategies', label: t('app.models.strategies'), icon: Bot },
                  { id: 'runs', label: t('app.models.runs'), icon: Activity },
                  { id: 'attribution', label: t('app.models.attribution'), icon: BarChart3 },
                  { id: 'channels', label: t('app.models.channels'), icon: ShieldCheck },
              ]}
              active={modelsSubTab}
              onSelect={setModelsSubTab}
            />
            {modelsSubTab === 'experiments' && <ModelExperimentsView />}
            {modelsSubTab === 'backtests' && (
              <StrategyResearchView
                strategyId={route.item ?? null}
                onSelect={id => setRoute({ tab: 'models', sub: 'backtests', ...(id ? { item: id } : {}) })}
              />
            )}
            {modelsSubTab === 'strategies' && <StrategyDeskView onOpenDetail={() => setModelsSubTab('runs')} />}
            {modelsSubTab === 'runs' && <ExperimentalTradingView />}
            {modelsSubTab === 'attribution' && <AttributionView />}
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
                  { id: 'alerts', label: t('app.governance.alerts'), icon: Bell },
              ]}
              active={governanceSubTab}
              onSelect={setGovernanceSubTab}
            />

            {governanceSubTab === 'simulation' && <ControlledSimulationView />}
            {governanceSubTab === 'audit' && <AuditTrail />}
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
