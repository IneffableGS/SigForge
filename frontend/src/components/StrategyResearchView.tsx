import React, { useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useI18n } from '../i18n';
import { useStrategyTable } from '../hooks/useResearchObjects';
import { apiFetch } from '../utils/api';
import { ResearchViewContext } from '../utils/researchScope';
import { IndicatorCatalogPanel } from './indicators/IndicatorCatalogPanel';
import { GianlucaWaveConfigPanel } from './runs/GianlucaWaveConfigPanel';
import { IntradaySpecSection } from './runs/IntradaySpecSection';
import { ResearchDiagnosticsPanel } from './runs/ResearchDiagnosticsPanel';
import { StrategyInterview } from './runs/StrategyInterview';
import { StrategySpecSection } from './runs/StrategySpecSection';
import { SequenceModelsView } from './SequenceModelsView';
import {
  loadGuidedWorkflow,
  subscribeGuidedWorkflow,
  type GuidedWorkflowState,
} from '../utils/guidedWorkflow';
import { NO_DATA } from '../utils/researchObjects';
import { strategyCounts } from '../utils/strategyViews';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Strategy construction and backtests (#/models/backtests): the workbench for a new spec,
// plus a readout of the declared specs. Read-only (GET /api/research/strategies).
// A missing value is "--".

const TIER_ENVS = ['mainnet', 'demo'] as const;

type TierViews = Record<string, { strategies?: { id: string; tier?: number }[] } | null>;

const readTierView = async (env: string) => {
  try {
    const res = await apiFetch(`/api/experimental/${env}/strategies`);
    return res.ok ? ((await res.json()) as TierViews[string]) : null;
  } catch {
    return null;
  }
};

/** The experimental trader's strategies per environment; null where the read failed (no API key, backend down). */
function useTierViews(): { views: TierViews; done: boolean } {
  const [state, setState] = useState<{ views: TierViews; done: boolean }>({ views: {}, done: false });
  useEffect(() => {
    let alive = true;
    void Promise.all(TIER_ENVS.map(readTierView)).then(results => {
      if (!alive) return;
      const views: TierViews = {};
      TIER_ENVS.forEach((env, i) => {
        views[env] = results[i];
      });
      setState({ views, done: true });
    });
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

const Notice: React.FC<{ tone?: 'down' | 'warn'; children: React.ReactNode }> = ({ tone, children }) => (
  <div className="sf-notice" data-tone={tone} role={tone === 'down' ? 'alert' : undefined}>
    {tone && <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />}
    <span className="min-w-0 break-words">{children}</span>
  </div>
);

export const StrategyResearchView: React.FC<{ strategyId: string | null; onSelect: (strategyId: string | null) => void }> = () => {
  const { t } = useI18n();
  const researchView = useContext(ResearchViewContext);
  const table = useStrategyTable();
  const tiers = useTierViews();
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const [workbenchTab, setWorkbenchTab] = useState<'intraday' | 'weekly' | 'sequence' | 'gianluca_wave'>(() =>
    guided?.target === 'strategy_spec' ? 'weekly' : 'intraday',
  );
  useEffect(() => {
    if (guided?.target === 'strategy_spec') setWorkbenchTab('weekly');
    else if (guided?.target === 'intraday_spec') setWorkbenchTab('intraday');
  }, [guided]);
  const rows = (table.data?.strategies ?? []).filter(r => r.strategy_id !== 'S1-DYNEXIT');
  const counts = table.data ? strategyCounts(rows) : null;
  const liveStrategyIds = useMemo(() => {
    const set = new Set<string>();
    for (const r of rows) {
      const envs = r.scope?.environments ?? [];
      if (envs.some(e => e === 'mainnet' || e === 'live')) {
        set.add(r.strategy_id);
        if (r.scope?.sleeve_id) set.add(r.scope.sleeve_id);
      }
    }
    for (const m of tiers.views.mainnet?.strategies ?? []) {
      set.add(m.id);
    }
    return set;
  }, [rows, tiers.views.mainnet]);
  const reloadAll = () => {
    void table.refresh();
  };
  const loading = table.loading;
  const [recordsHost, setRecordsHost] = useState<HTMLDivElement | null>(null);
  const bindRecordsHost = useCallback((node: HTMLDivElement | null) => {
    setRecordsHost(prev => (prev === node ? prev : node));
  }, []);
  const workbenchTabs = (
    <div className="flex flex-nowrap gap-1.5" role="tablist" aria-label={t('backtests.workbench.tabsLabel')}>
      <button
        type="button"
        role="tab"
        aria-selected={workbenchTab === 'intraday'}
        className={`sf-btn sf-btn-sm ${workbenchTab === 'intraday' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setWorkbenchTab('intraday')}
      >
        {t('backtests.workbench.tabIntraday')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={workbenchTab === 'weekly'}
        className={`sf-btn sf-btn-sm ${workbenchTab === 'weekly' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setWorkbenchTab('weekly')}
      >
        {t('backtests.workbench.tabWeekly')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={workbenchTab === 'sequence'}
        className={`sf-btn sf-btn-sm ${workbenchTab === 'sequence' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setWorkbenchTab('sequence')}
      >
        {t('backtests.workbench.tabSequence')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={workbenchTab === 'gianluca_wave'}
        className={`sf-btn sf-btn-sm ${workbenchTab === 'gianluca_wave' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setWorkbenchTab('gianluca_wave')}
      >
        {t('backtests.workbench.tabGianlucaWave')}
      </button>
    </div>
  );

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('backtests.title')}
        actions={
          <button type="button" onClick={reloadAll} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        }
      >
        {table.error && <Notice tone="down">{t('backtests.errorLine', { error: table.error })}</Notice>}
        {table.loading && !table.data && <p className="text-[14px] text-ink-3">{t('common.research.reading')}</p>}
        <Readout label={t('backtests.title')}>
          <ReadoutItem lead label={t('backtests.rail.specs')} value={counts ? counts.specs : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.specsNote')} />
          <ReadoutItem label={t('backtests.rail.entered')} value={counts ? counts.entered : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.enteredNote')} />
          <ReadoutItem label={t('backtests.rail.inScope')} value={counts ? counts.inScope : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.inScopeNote')} />
        </Readout>
      </ScreenHead>

      {researchView === 'history' ? (
        <Panel title={t('backtests.interview.title')} meta={t('backtests.interview.meta')}>
          <StrategyInterview />
        </Panel>
      ) : (
        <details className="sf-panel">
          <summary className="cursor-pointer text-[13.5px] font-semibold text-ink-2">
            {t('csMaptWorkbench.hub.retainedInterviewToggle')}
          </summary>
          <div className="mt-4">
            <StrategyInterview />
          </div>
        </details>
      )}

      <Panel
        title={
          workbenchTab === 'gianluca_wave'
            ? t('gianlucaWave.title')
            : workbenchTab === 'sequence'
              ? t('sequence.title')
              : workbenchTab === 'weekly'
                ? t('specs.section.title')
                : t('intraday.section.title')
        }
        meta={
          workbenchTab === 'gianluca_wave'
            ? t('gianlucaWave.meta')
            : workbenchTab === 'sequence'
              ? t('sequence.lede')
              : workbenchTab === 'weekly'
                ? t('specs.section.meta')
                : undefined
        }
        badge={
          workbenchTab === 'weekly' || workbenchTab === 'gianluca_wave' ? (
            <Tag tone="sim">{t('common.research.exploratory')}</Tag>
          ) : undefined
        }
        actions={workbenchTabs}
        className="sf-tabs-inline min-w-0"
        marks
      >
        {workbenchTab === 'gianluca_wave' ? (
          <GianlucaWaveConfigPanel />
        ) : workbenchTab === 'intraday' ? (
          <IntradaySpecSection guided={guided} liveStrategyIds={liveStrategyIds} ledger recordsHost={recordsHost} />
        ) : workbenchTab === 'sequence' ? (
          <SequenceModelsView embedded ledger recordsHost={recordsHost} />
        ) : (
          <StrategySpecSection
            embedded
            guided={guided}
            liveStrategyIds={liveStrategyIds}
            ledger
            recordsHost={recordsHost}
          />
        )}
      </Panel>
      <div ref={bindRecordsHost} />

      <ResearchDiagnosticsPanel />

      <IndicatorCatalogPanel />
    </div>
  );
};
