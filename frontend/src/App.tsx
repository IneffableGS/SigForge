import React from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AuditTrail } from './components/AuditTrail';
import { ResearchEvidenceView } from './components/ResearchEvidenceView';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { SystemHomeView } from './components/SystemHomeView';
import { AlertsView } from './components/AlertsView';
import { FactorLibraryView } from './components/FactorLibraryView';
import { FactorDiscoveryView } from './components/FactorDiscoveryView';
import { HypothesisValidationView } from './components/HypothesisValidationView';
import { ModelExperimentsView } from './components/ModelExperimentsView';
import { StrategyResearchView } from './components/StrategyResearchView';
import { IncubationSuiteView } from './components/IncubationSuiteView';
import { useI18n } from './i18n';
import { BackToTopButton } from './components/ui/BackToTopButton';
import { useRailMarkSync } from './components/ui/CrosshairCorners';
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
const MarketObserver = React.lazy(() => import('./components/MarketObserver'));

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

  useRailMarkSync([activeTab, tradingSubTab, researchSubTab, governanceSubTab, modelsSubTab, route.item]);

  return (
    <div className="relative isolate min-h-screen bg-canvas text-ink-2 flex flex-col px-[var(--page-gutter)]">
      <div className="mx-auto flex w-full max-w-[1480px] min-h-screen flex-1 flex-col border-x border-line">
      <Header
        activeTab={activeTab}
        activeSub={route.sub}
        setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))}
      />

      <main className="flex-1 w-full pt-6 pb-12 space-y-6">
        {/* Unified home overview: orientation guide, live research mainline, and collapsible system diagram */}
        {activeTab === 'workflow' && <SystemHomeView />}

        {/* ========================================================================= */}
        {/* WORKBENCH 1: TRADING & OMS COCKPIT                                        */}
        {/* ========================================================================= */}
        {activeTab === 'trading' && (
          <div className="space-y-6">
            <SubNav<TradingSub>
              items={[
                  { id: 'cockpit', label: t('app.trading.cockpit') },
                  { id: 'observe', label: t('app.trading.observe') },
                  { id: 'council', label: t('app.trading.council') },
              ]}
              active={tradingSubTab}
              onSelect={setTradingSubTab}
            />

            {tradingSubTab === 'cockpit' && <ExecutionPanel />}
            {tradingSubTab === 'observe' && (
              <React.Suspense fallback={<p className="sf-empty" role="status">{t('app.trading.observe')}…</p>}>
                <MarketObserver key={environment} />
              </React.Suspense>
            )}

            {tradingSubTab === 'council' && (
              <DecisionCouncil />
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 2: FACTOR RESEARCH                                              */}
        {/* ========================================================================= */}
        {activeTab === 'research' && (
          <div className="space-y-6">
            <SubNav<ResearchSub>
              items={[
                  { id: 'validation', label: t('app.research.validation') },
                  { id: 'discovery', label: t('app.research.discovery') },
                  { id: 'experiments', label: t('app.research.experiments') },
                  { id: 'factors', label: t('app.research.factors') },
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
          <div className="space-y-6">
            <SubNav<ModelsSub>
              items={[
                  { id: 'backtests', label: t('app.models.backtests') },
                  {
                    id: 'strategies',
                    label: t(environment === 'mainnet' ? 'app.models.strategiesMainnet' : 'app.models.strategiesDemo'),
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
            {modelsSubTab === 'strategies' && <IncubationSuiteView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 4: GOVERNANCE & AUDIT CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'governance' && (
          <div className="space-y-6">
            <SubNav<GovernanceSub>
              items={[
                  { id: 'audit', label: t('app.governance.audit') },
                  { id: 'alerts', label: t('app.governance.alerts') },
                  { id: 'evidence', label: t('app.governance.evidence') },
              ]}
              active={governanceSubTab}
              onSelect={setGovernanceSubTab}
            />

            {governanceSubTab === 'audit' && <AuditTrail />}
            {governanceSubTab === 'alerts' && <AlertsView />}
            {governanceSubTab === 'evidence' && <ResearchEvidenceView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 5: SETTINGS & CHANNEL CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'settings' && <SettingsChannelCenter />}
      </main>

      <footer className="border-t border-line py-6 text-xs text-ink-4">
        <div className="px-[var(--space-section)] flex flex-wrap items-baseline gap-x-8 gap-y-1">
          <span className="font-semibold text-ink-2">SigForge Alpha OS</span>
          <span>{t('app.footer.workbenches')}</span>
          <span className="text-ink-3">{t('app.footer.tagline')}</span>
        </div>
      </footer>
      </div>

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
