import React, { useEffect, useState } from 'react';
import { ArrowRight, ArrowUpRight } from 'lucide-react';

import { useI18n, type MessageKey } from '../../i18n';
import { loadGuidedWorkflow, subscribeGuidedWorkflow } from '../../utils/guidedWorkflow';
import {
  candidateIds, defaultResearchView, profile, ResearchViewContext, resolveResearchScope, type ResearchView,
} from '../../utils/researchScope';
import { formatRoute } from '../../utils/routes';
import { Panel, ScreenHead } from '../ui/Panel';
import { Tag } from '../ui/Tag';

const labels: Record<string, [MessageKey, MessageKey]> = {
  'CS-MAPT-EVT': ['app.scope.portfolio', 'app.scope.portfolioDetail'],
  'CS-MAPT-CS': ['app.scope.crossSection', 'app.scope.crossSectionDetail'],
  'CS-MAPT-INTRA': ['app.scope.intraday', 'app.scope.intradayDetail'],
};

export function ResearchScopeLink() {
  const { t } = useI18n();
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-[var(--space-section)] text-[13px] text-ink-3">
      <span>{t('app.scope.linkNote')}</span>
      <a className="sf-btn sf-btn-secondary sf-btn-sm" href={formatRoute({ tab: 'models', sub: 'backtests', item: profile.evidence_ref.research_id })}>
        {t('app.scope.link')} <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
      </a>
    </div>
  );
}

function CandidateStatus({ item }: { item?: string }) {
  const { t } = useI18n();
  const { candidate_evidence: evidence, evidence_ref: ref } = profile;
  return (
    <Panel title={t('app.scope.candidates')} badge={<Tag tone="warn">{evidence.research}</Tag>}>
      <div className="sf-rows">
        {candidateIds.map(id => {
          const [name, detail] = labels[id];
          return (
            <details key={id} open={item === id} className="py-3 text-[14px]">
              <summary className="cursor-pointer text-ink">
                <span className="font-semibold">{t(name)}</span>{' '}
                <span className="ml-2 font-code text-[12px] text-ink-3">{id}</span>
              </summary>
              <p className="mt-2 max-w-[56em] text-ink-2">{t(detail)}</p>
            </details>
          );
        })}
      </div>
      <div className="sf-well mt-3 space-y-3 text-[13px]">
        <dl className="flex flex-wrap gap-x-6 gap-y-2">
          <div className="flex items-center gap-2">
            <dt>{t('app.scope.backtest')}</dt><dd><Tag tone="warn">{evidence.backtest}</Tag></dd>
          </div>
          <div className="flex items-center gap-2">
            <dt>{t('app.scope.qualification')}</dt><dd><Tag tone="sim">{evidence.qualification}</Tag></dd>
          </div>
        </dl>
        <p>{t('app.scope.blocked')}</p>
      </div>
      <div className="mt-4 flex flex-wrap justify-between gap-2 text-[12px] text-ink-3 [overflow-wrap:anywhere]">
        <span>{t('app.scope.source')} · {profile.as_of_date_utc} UTC · config/research/cs_mapt_scope.json</span>
        <span>{t('app.scope.reference')} · {ref.path} · v{ref.revision} · {ref.stage}</span>
      </div>
    </Panel>
  );
}

export function ResearchScopeWorkbench({ item, onSelect, children }: React.PropsWithChildren<{
  item?: string;
  onSelect: (id: string | null) => void;
}>) {
  const { t } = useI18n();
  const [guided, setGuided] = useState(loadGuidedWorkflow);
  const [view, setView] = useState<ResearchView>(defaultResearchView);
  useEffect(() => subscribeGuidedWorkflow(next => {
    setGuided(next);
    setView(defaultResearchView);
  }), []);
  const selection = resolveResearchScope(item, guided, view);
  const overview = selection === 'overview';
  const history = selection === 'history';
  const { strategy_id: retained, version } = profile.retained;
  const openHistory = () => {
    setView('history');
    onSelect(null);
  };
  const openOverview = () => {
    setView('core');
    onSelect(profile.evidence_ref.research_id);
  };
  return (
    <>
      {overview ? (
        <ScreenHead
          title={t('app.scope.title')}
          lede={t('app.scope.lede')}
          actions={<button type="button" className="sf-btn sf-btn-secondary" onClick={openHistory}>{t('app.scope.history')}</button>}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3>{t('app.scope.retained')} <span className="font-code text-[13px] text-ink-3">{retained}/{version}</span></h3>
              <p className="sf-panel-meta">{t('app.scope.retainedNote')}</p>
            </div>
            <button type="button" className="sf-btn sf-btn-action" onClick={() => onSelect(retained)}>
              {t('app.scope.open')} <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </ScreenHead>
      ) : (
        <Panel
          title={t(history ? 'app.scope.history' : 'app.scope.retained')}
          meta={t(history ? 'app.scope.historyView' : 'app.scope.retainedView')}
          actions={
            <>
              {!history && <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={openHistory}>{t('app.scope.history')}</button>}
              <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={openOverview}>{t('app.scope.return')}</button>
            </>
          }
        >
          {history && (
            <p className="text-[13px] text-ink-2">
              <strong>{t('app.scope.controls')}</strong> · {profile.controls.join(' / ')} · {t('app.scope.controlsNote')}
            </p>
          )}
        </Panel>
      )}
      {overview && <CandidateStatus item={item} />}
      {/* Preserve drafts and suspend the original workbench's effects while inspecting the snapshot. */}
      <React.Activity mode={overview ? 'hidden' : 'visible'}>
        <ResearchViewContext.Provider value={history ? 'history' : 'core'}>
          {children}
        </ResearchViewContext.Provider>
      </React.Activity>
    </>
  );
}
