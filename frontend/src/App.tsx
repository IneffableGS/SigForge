import React from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { CandleChart } from './components/CandleChart';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AuditTrail } from './components/AuditTrail';
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { SystemHomeView } from './components/SystemHomeView';
import { PageGrid, Ruler } from './components/ui/PageGrid';
import { AlertsView } from './components/AlertsView';
import { DataUsageRegistryView } from './components/DataUsageRegistryView';
import { FactorLibraryView } from './components/FactorLibraryView';
import { FactorDiscoveryView } from './components/FactorDiscoveryView';
import { HypothesisValidationView } from './components/HypothesisValidationView';
import { ModelExperimentsView } from './components/ModelExperimentsView';
import { SequenceModelsView } from './components/SequenceModelsView';
import { StrategyResearchView } from './components/StrategyResearchView';
import { IncubationSuiteView } from './components/IncubationSuiteView';
import { useI18n } from './i18n';
import { BackToTopButton } from './components/ui/BackToTopButton';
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
  Sliders,
  BarChart3,
  Bell,
  ScanSearch,
  Bot,
  Cpu,
  Database,
  Sigma,
  FlaskConical,
  LineChart,
  Award,
  Terminal,
} from 'lucide-react';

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
    showPipelineModal,
    setShowPipelineModal,
    environment,
  } = useSigForge();

  return (
    <div className="relative isolate min-h-screen bg-canvas text-ink-2 flex flex-col">
      {/* The page grid behind every view (DESIGN.md "Background Grid") */}
      <PageGrid />
      <Header
        activeTab={activeTab}
        activeSub={route.sub}
        setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))}
      />

      <main className="flex-1 max-w-[1480px] w-full mx-auto px-[var(--page-gutter)] pt-8 pb-16 space-y-7">
        {/* Unified home overview: orientation guide, live research mainline, and collapsible system diagram */}
        {activeTab === 'workflow' && <SystemHomeView />}

        {/* ========================================================================= */}
        {/* WORKBENCH 1: TRADING & OMS COCKPIT                                        */}
        {/* ========================================================================= */}
        {activeTab === 'trading' && (
          <div className="space-y-7">
            <SubNav<TradingSub>
              items={[
                  { id: 'cockpit', label: t('app.trading.cockpit'), icon: BarChart3 },
                  { id: 'execution', label: t('app.trading.execution'), icon: Sliders },
                  { id: 'council', label: t('app.trading.council'), icon: Brain },
              ]}
              active={tradingSubTab}
              onSelect={setTradingSubTab}
            />

            {tradingSubTab === 'cockpit' && <CandleChart />}

            {tradingSubTab === 'execution' && <ExecutionPanel />}

            {tradingSubTab === 'council' && (
              <DecisionCouncil />
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 2: FACTOR RESEARCH                                              */}
        {/* ========================================================================= */}
        {activeTab === 'research' && (
          <div className="space-y-7">
            <SubNav<ResearchSub>
              items={[
                  { id: 'validation', label: t('app.research.validation'), icon: FlaskConical },
                  { id: 'discovery', label: t('app.research.discovery'), icon: ScanSearch },
                  { id: 'experiments', label: t('app.research.experiments'), icon: Cpu },
                  { id: 'factors', label: t('app.research.factors'), icon: Sigma },
              ]}
              active={researchSubTab}
              onSelect={setResearchSubTab}
            />

            {researchSubTab === 'validation' && <HypothesisValidationView />}
            {researchSubTab === 'discovery' && <FactorDiscoveryView />}
            {researchSubTab === 'experiments' && <ModelExperimentsView />}
            {researchSubTab === 'factors' && (
              <FactorLibraryView
                entryId={route.item ?? null}
                onSelect={id => setRoute({ tab: 'research', sub: 'factors', ...(id ? { item: id } : {}) })}
              />
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 3: STRATEGIES & INCUBATION                                      */}
        {/* ========================================================================= */}
        {activeTab === 'models' && (
          <div className="space-y-7">
            <SubNav<ModelsSub>
              items={[
                  { id: 'backtests', label: t('app.models.backtests'), icon: LineChart },
                  { id: 'sequence', label: t('app.models.sequence'), icon: Cpu },
                  {
                    id: 'strategies',
                    label: t(environment === 'mainnet' ? 'app.models.strategiesMainnet' : 'app.models.strategiesDemo'),
                    icon: Bot,
                  },
              ]}
              active={modelsSubTab}
              onSelect={setModelsSubTab}
            />
            {modelsSubTab === 'backtests' && (
              <StrategyResearchView
                strategyId={route.item ?? null}
                onSelect={id => setRoute({ tab: 'models', sub: 'backtests', ...(id ? { item: id } : {}) })}
              />
            )}
            {modelsSubTab === 'sequence' && <SequenceModelsView />}
            {modelsSubTab === 'strategies' && <IncubationSuiteView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 4: GOVERNANCE & AUDIT CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'governance' && (
          <div className="space-y-7">
            <SubNav<GovernanceSub>
              items={[
                  { id: 'audit', label: t('app.governance.audit'), icon: Terminal },
                  { id: 'alerts', label: t('app.governance.alerts'), icon: Bell },
                  { id: 'evidence', label: t('app.governance.evidence'), icon: Award },
                  { id: 'usage', label: t('app.governance.usage'), icon: Database },
              ]}
              active={governanceSubTab}
              onSelect={setGovernanceSubTab}
            />

            {governanceSubTab === 'audit' && <AuditTrail />}
            {governanceSubTab === 'alerts' && <AlertsView />}
            {governanceSubTab === 'evidence' && <ResearchEvidenceView />}
            {governanceSubTab === 'usage' && <DataUsageRegistryView />}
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
      <BackToTopButton />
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
