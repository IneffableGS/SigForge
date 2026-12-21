import React, { useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useExploratoryModelExperiments, useModelExperiments } from '../hooks/useResearchObjects';
import {
  clearGuidedWorkflow,
  loadGuidedWorkflow,
  subscribeGuidedWorkflow,
  type GuidedWorkflowState,
} from '../utils/guidedWorkflow';
import { GuidedWorkflowBanner } from './proposals/GuidedWorkflowBanner';
import {
  NO_DATA,
  decisionKind,
  decisionTone,
  isNum,
  isoMinute,
  num,
  shortHash,
  type ModelExperiment,
  type ModelExperiments,
} from '../utils/researchObjects';
import {
  experimentCounts,
  type SpecEntry,
} from '../utils/strategyViews';
import { ModelExperimentSection } from './runs/ModelExperimentSection';
import { ModelShowcasePanel, showcaseFromExperiment } from './runs/ModelShowcasePanel';
import { ResearchDiagnosticsPanel } from './runs/ResearchDiagnosticsPanel';
import { ProbabilisticForecastPanel } from './visualizations/ProbabilisticForecastPanel';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { PortfolioSuiteSection } from './research/PortfolioSuiteSection';

// Model experiments (#/models/experiments): the model specs the research scripts ran once, one panel per
// experiment (dataset -> trials and retraining -> decision), the volatility model and the frozen direction models.
// Read-only (GET /api/models/experiments). A missing value is "--"; a curve is drawn only from the series sent.

type T = ReturnType<typeof useI18n>['t'];

const DECISION_KINDS = ['entered', 'notEntered', 'adopted', 'notAdopted', 'kept', 'other'];

export const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <code className="font-code text-[13px] text-ink-2 [overflow-wrap:anywhere]">{children}</code>
);

export const Facts: React.FC<{ rows: [React.ReactNode, React.ReactNode][] }> = ({ rows }) => (
  <dl className="m-0 grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-[14px]">
    {rows.map(([label, value], i) => (
      <React.Fragment key={i}>
        <dt className="text-ink-4">{label}</dt>
        <dd className="m-0 min-w-0 break-words text-ink-2">{value}</dd>
      </React.Fragment>
    ))}
  </dl>
);

const SpecValueView: React.FC<{ entry: SpecEntry; t: T }> = ({ entry, t }) => {
  const v = entry.value;
  if (v.kind === 'text') return <span className="[overflow-wrap:anywhere]">{v.text}</span>;
  if (v.kind === 'list') {
    return (
      <span className="flex flex-wrap gap-1.5">
        {v.items.map((item, i) => (
          <code key={i} className="font-code text-[12px] text-ink-2 [overflow-wrap:anywhere]">{item}</code>
        ))}
        {v.more > 0 && <span className="text-ink-4">{t('experiments.specMore', { n: v.more })}</span>}
      </span>
    );
  }
  return <SpecFields entries={v.entries} nested />;
};

/** A spec object field by field: strings as text, lists as chips, nested objects as small key-value groups. */
export const SpecFields: React.FC<{ entries: SpecEntry[]; nested?: boolean }> = ({ entries, nested }) => {
  const { t } = useI18n();
  if (!entries.length) return <span className="text-ink-4">{NO_DATA}</span>;
  return (
    <dl
      className={`m-0 grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px] ${
        nested ? 'border-l border-line pl-3 mt-1' : ''
      }`}
    >
      {entries.map(e => (
        <React.Fragment key={e.key}>
          <dt className="font-code text-[12px] text-ink-4 [overflow-wrap:anywhere]">{e.key}</dt>
          <dd className="m-0 min-w-0 text-ink-2">
            <SpecValueView entry={e} t={t} />
          </dd>
        </React.Fragment>
      ))}
    </dl>
  );
};

export const DecisionTag: React.FC<{ decision: string | null; prefix: 'experiments' | 'backtests' }> = ({ decision, prefix }) => {
  const { t } = useI18n();
  const kind = decisionKind(decision);
  if (!kind) return <span className="text-ink-4">{NO_DATA}</span>;
  const key = (DECISION_KINDS.includes(kind) ? kind : 'other') as string;
  return <Tag tone={decisionTone(kind)}>{t(`${prefix}.decision.${key}` as MessageKey)}</Tag>;
};

const Notice: React.FC<{ tone?: 'down' | 'warn'; children: React.ReactNode }> = ({ tone, children }) => (
  <div className="sf-notice" data-tone={tone} role={tone === 'down' ? 'alert' : undefined}>
    {tone && <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />}
    <span className="min-w-0 break-words">{children}</span>
  </div>
);

// --- one experiment ------------------------------------------------------------------------------------

const ExperimentPanel: React.FC<{ exp: ModelExperiment }> = ({ exp }) => (
  <ModelShowcasePanel data={showcaseFromExperiment(exp)} />
);

// --- page --------------------------------------------------------------------------------------------------

export const ModelExperimentsView: React.FC<{}> = () => {
  const { t } = useI18n();
  const { data, error, loading, refresh } = useModelExperiments();
  const nodeExperiments = useExploratoryModelExperiments();
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const visibleExperiments = (data?.experiments ?? []).filter(exp => exp.strategy_id !== 'S1-DYNEXIT');
  const counts = data ? experimentCounts(visibleExperiments) : null;

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('experiments.title')}
        actions={
          <button type="button" onClick={() => void Promise.all([refresh(), nodeExperiments.refresh()])} disabled={loading || nodeExperiments.loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        }
      >
        {error && <Notice tone="down">{t('experiments.errorLine', { error })}</Notice>}
        {loading && !data && <p className="text-[14px] text-ink-3">{t('common.research.reading')}</p>}
        <Readout label={t('experiments.title')}>
          <ReadoutItem
            lead
            label={t('experiments.rail.experiments')}
            value={counts ? counts.experiments : NO_DATA}
            tone={counts ? undefined : 'muted'}
            note={t('experiments.rail.experimentsNote')}
          />
          <ReadoutItem
            label={t('experiments.rail.trials')}
            value={counts ? counts.trials : NO_DATA}
            tone={counts ? undefined : 'muted'}
            note={t('experiments.rail.trialsNote')}
          />
          <ReadoutItem
            label={t('experiments.rail.entered')}
            value={counts ? counts.entered : NO_DATA}
            tone={counts ? undefined : 'muted'}
            note={t('experiments.rail.enteredNote')}
          />
        </Readout>
      </ScreenHead>

      <GuidedWorkflowBanner
        state={guided}
        expectedTargets={['model_experiment']}
        onClear={() => clearGuidedWorkflow()}
      />

      <PortfolioSuiteSection />

      <ProbabilisticForecastPanel />

      <ModelExperimentSection guided={guided} />

      <ResearchDiagnosticsPanel initialTab="benchmark" />

      {data && visibleExperiments.length === 0 && (
        <Panel>
          <p className="sf-empty text-left">{t('experiments.noExperiments')}</p>
        </Panel>
      )}
      {visibleExperiments.map(exp => <ExperimentPanel key={exp.strategy_id} exp={exp} />)}
      {Boolean(nodeExperiments.data?.experiments.length) && (
        <section aria-labelledby="node-experiments-heading">
          <h2 id="node-experiments-heading" className="mb-3 text-[14px] font-medium">
            {t('multifactor.nodeExperiments')}
          </h2>
          {nodeExperiments.data?.experiments.map((exp, index) => (
            <ExperimentPanel key={exp.strategy_id + ':' + (exp.evaluated_at ?? '') + ':' + index} exp={exp} />
          ))}
        </section>
      )}
    </div>
  );
};
