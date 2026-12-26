import React from 'react';
import { SigForgeProvider, useSigForge } from './context/SigForgeContext';
import { Header } from './components/Header';
import { DecisionCouncil } from './components/DecisionCouncil';
import { ExecutionPanel } from './components/ExecutionPanel';
import { AuditTrail } from './components/AuditTrail';
import { SettingsChannelCenter } from './components/SettingsChannelCenter';
import { CognitionPipelineModal } from './components/CognitionPipelineModal';
import { SystemHomeView } from './components/SystemHomeView';
import { AlertsView } from './components/AlertsView';
import { AmbientObservatoryOverlay, type AmbientSceneId } from './components/observatory/AmbientObservatoryOverlay';
import { useI18n } from './i18n';
import { BackToTopButton } from './components/ui/BackToTopButton';
import { SubNav } from './components/ui/SubNav';
import { ResearchScopeLink, ResearchScopeWorkbench } from './components/research/ResearchScopeWorkbench';
import { useHashRoute } from './hooks/useHashRoute';
import {
  DEFAULT_SUB,
  parseRoute,
  type TradingSub,
  type ResearchSub,
  type GovernanceSub,
  type ModelsSub,
} from './utils/routes';
const FactorLibraryView = React.lazy(() => import('./components/FactorLibraryView').then(m => ({ default: m.FactorLibraryView })));
const FactorDiscoveryView = React.lazy(() => import('./components/FactorDiscoveryView').then(m => ({ default: m.FactorDiscoveryView })));
const HypothesisValidationView = React.lazy(() => import('./components/HypothesisValidationView').then(m => ({ default: m.HypothesisValidationView })));
const ModelExperimentsView = React.lazy(() => import('./components/ModelExperimentsView').then(m => ({ default: m.ModelExperimentsView })));
const StrategyResearchView = React.lazy(() => import('./components/StrategyResearchView').then(m => ({ default: m.StrategyResearchView })));
const IncubationSuiteView = React.lazy(() => import('./components/IncubationSuiteView').then(m => ({ default: m.IncubationSuiteView })));
const ResearchEvidenceView = React.lazy(() => import('./components/ResearchEvidenceView').then(m => ({ default: m.ResearchEvidenceView })));
const ChangelogView = React.lazy(() => import('./components/ChangelogView').then(m => ({ default: m.ChangelogView })));
const PitObservatoryView = React.lazy(() => import('./components/research/PitObservatoryView').then(m => ({ default: m.PitObservatoryView })));
const PortfolioRiskObservatoryView = React.lazy(() => import('./components/research/PortfolioRiskObservatoryView').then(m => ({ default: m.PortfolioRiskObservatoryView })));

class ViewBoundary extends React.Component<React.PropsWithChildren<{ fallback: React.ReactNode }>> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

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
  const selectStrategy = (id: string | null) => setRoute({ tab: 'models', sub: 'backtests', ...(id ? { item: id } : {}) });

  const {
    showPipelineModal,
    setShowPipelineModal,
    environment,
  } = useSigForge();
  const [ambientOpen, setAmbientOpen] = React.useState(false);
  const [ambientScene, setAmbientScene] = React.useState<AmbientSceneId>('topology');
  const openAmbient = React.useCallback((scene?: AmbientSceneId) => {
    if (scene) setAmbientScene(scene);
    setAmbientOpen(true);
  }, []);

  const isBacktestsRoute = activeTab === 'models' && modelsSubTab === 'backtests';
  const isObservatoryRoute =
    (activeTab === 'research' && researchSubTab === 'pit') ||
    (activeTab === 'models' && modelsSubTab === 'risk') ||
    (activeTab === 'governance' && governanceSubTab === 'evidence') ||
    (activeTab === 'trading' && tradingSubTab === 'observe');

  return (
    <div className={`relative isolate min-h-screen bg-canvas text-ink-2 flex flex-col ${isBacktestsRoute ? 'sf-backtests-track' : 'px-[var(--page-gutter)]'}`}>
      <div className={`mx-auto flex w-full ${isBacktestsRoute ? 'max-w-[1680px]' : isObservatoryRoute ? 'max-w-[1620px]' : 'max-w-[1480px]'} min-h-screen flex-1 flex-col border-x border-line`}>
      <Header
        activeTab={activeTab}
        activeSub={route.sub}
        setActiveTab={(tab: string) => setRoute(parseRoute('#/' + tab))}
        onOpenAmbient={() =>
          openAmbient(
            activeTab === 'research' && researchSubTab === 'pit'
              ? 'pit'
              : activeTab === 'models' && modelsSubTab === 'risk'
                ? 'risk'
                : activeTab === 'governance' && governanceSubTab === 'evidence'
                  ? 'evidence'
                  : activeTab === 'trading' && tradingSubTab === 'observe'
                    ? 'live_market'
                    : 'topology',
          )
        }
      />

      <main className="flex-1 w-full pt-6 pb-12 space-y-6">
        <ViewBoundary key={activeTab + '/' + route.sub} fallback={
          <p className="sf-empty" role="alert">{t('common.status.unavailable')} ·{' '}
            <button className="sf-btn sf-btn-secondary" onClick={() => window.location.reload()}>
              {t('common.actions.refresh')}
            </button>
          </p>
        }>
          <React.Suspense fallback={<p className="sf-empty" role="status">{t('common.status.loading')}</p>}>
        {/* Unified home overview: orientation guide, live research mainline, and collapsible system diagram */}
        {activeTab === 'workflow' && <SystemHomeView onOpenAmbient={() => openAmbient('topology')} />}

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
                  { id: 'pit', label: t('app.research.pit') },
              ]}
              active={researchSubTab}
              onSelect={setResearchSubTab}
            />

            {(researchSubTab === 'factors' || researchSubTab === 'experiments') && <ResearchScopeLink />}
            {researchSubTab === 'validation' && <HypothesisValidationView />}
            {researchSubTab === 'discovery' && <FactorDiscoveryView />}
            {researchSubTab === 'experiments' && <ModelExperimentsView />}
            {researchSubTab === 'factors' && (
              <FactorLibraryView
                entryId={route.item ?? null}
                onSelect={id => setRoute({ tab: 'research', sub: 'factors', ...(id ? { item: id } : {}) })}
              />
            )}
            {researchSubTab === 'pit' && <PitObservatoryView />}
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
                  { id: 'risk', label: t('app.models.risk') },
              ]}
              active={modelsSubTab}
              onSelect={setModelsSubTab}
            />
            {modelsSubTab === 'backtests' && (
              <ResearchScopeWorkbench item={route.item} onSelect={selectStrategy}>
                <StrategyResearchView strategyId={route.item ?? null} onSelect={selectStrategy} />
              </ResearchScopeWorkbench>
            )}
            {modelsSubTab === 'strategies' && <IncubationSuiteView />}
            {modelsSubTab === 'risk' && <PortfolioRiskObservatoryView />}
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
                  { id: 'changelog', label: t('app.governance.changelog') },
              ]}
              active={governanceSubTab}
              onSelect={setGovernanceSubTab}
            />

            {governanceSubTab === 'audit' && <AuditTrail />}
            {governanceSubTab === 'alerts' && <AlertsView />}
            {governanceSubTab === 'evidence' && <ResearchEvidenceView />}
            {governanceSubTab === 'changelog' && <ChangelogView />}
          </div>
        )}

        {/* ========================================================================= */}
        {/* WORKBENCH 5: SETTINGS & CHANNEL CENTER                                    */}
        {/* ========================================================================= */}
        {activeTab === 'settings' && <SettingsChannelCenter />}
          </React.Suspense>
        </ViewBoundary>
      </main>

      <footer className="border-t border-line py-6 text-xs text-ink-4">
        <div className="px-[var(--space-section)] flex flex-wrap items-baseline justify-between gap-x-8 gap-y-1">
          <div className="flex flex-wrap items-baseline gap-x-8 gap-y-1">
            <span className="font-semibold text-ink-2">SigForge Alpha OS</span>
            <span>{t('app.footer.workbenches')}</span>
            <span className="text-ink-3">{t('app.footer.tagline')}</span>
          </div>
          <a
            href="#/governance/changelog"
            onClick={e => {
              e.preventDefault();
              setRoute({ tab: 'governance', sub: 'changelog' });
            }}
            className="text-ink-3 hover:text-ink underline underline-offset-4"
          >
            {t('app.footer.changelog')}
          </a>
        </div>
      </footer>
      </div>

      {/* Global Cognition Pipeline Modal */}
      <CognitionPipelineModal
        isOpen={showPipelineModal}
        onClose={() => setShowPipelineModal(false)}
        onNavigateToCouncil={() => setTradingSubTab('council')}
      />
      <AmbientObservatoryOverlay
        open={ambientOpen}
        initialScene={ambientScene}
        onClose={() => setAmbientOpen(false)}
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
