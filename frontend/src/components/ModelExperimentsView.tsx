import React, { useEffect, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useModelExperiments } from '../hooks/useResearchObjects';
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
import { FrozenModelRegistry } from './AIModelRegistryView';
import { ModelExperimentSection } from './runs/ModelExperimentSection';
import { ModelShowcasePanel, showcaseFromExperiment } from './runs/ModelShowcasePanel';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { StageLine } from './ui/StageLine';
import { Tag } from './ui/Tag';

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

// --- volatility model ------------------------------------------------------------------------------------

const VOLATILITY_KEYS = [
  'symbols',
  'har_beats_naive_qlike',
  'har_beats_naive_mse',
  'dm_mse_significant_better',
  'har_beats_monthly_qlike',
  'har_beats_monthly_mse',
  'dm_mse_significant_better_vs_monthly',
  'median_qlike_har',
  'median_qlike_naive',
  'median_qlike_monthly',
  'median_mse_log_har',
  'median_mse_log_naive',
  'median_mse_log_monthly',
];

const VolatilityPanel: React.FC<{ vol: ModelExperiments['volatility'] }> = ({ vol }) => {
  const { t } = useI18n();
  if (!vol) {
    return (
      <Panel title={t('experiments.volatility.title')} meta={t('experiments.volatility.meta')}>
        <p className="sf-empty text-left">{t('experiments.volatility.none')}</p>
      </Panel>
    );
  }
  const summary = vol.summary ?? {};
  const symbols = summary.symbols;
  const keys = Object.keys(summary);
  const ordered = [...VOLATILITY_KEYS.filter(k => k in summary), ...keys.filter(k => !VOLATILITY_KEYS.includes(k))];
  const label = (k: string) => (VOLATILITY_KEYS.includes(k) ? t(`experiments.volatility.keys.${k}` as MessageKey) : k);
  const value = (k: string) => {
    const v = summary[k];
    if (!isNum(v)) return NO_DATA;
    if (k === 'symbols') return String(v);
    // Counts out of the symbols; the medians are plain figures.
    if (Number.isInteger(v) && !k.startsWith('median') && isNum(symbols)) return t('experiments.volatility.of', { n: v, total: symbols });
    return v.toFixed(3);
  };
  const notWired = (vol.kind ?? '').includes('not wired into sizing');
  return (
    <Panel title={t('experiments.volatility.title')} meta={t('experiments.volatility.meta')} badge={notWired ? <Tag tone="warn">{t('experiments.volatility.notWired')}</Tag> : undefined}>
      <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-2">
        <Facts
          rows={[
            [t('experiments.volatility.file'), <Code key="f">{vol.file}</Code>],
            [t('experiments.volatility.generated'), isoMinute(vol.generated_at)],
            [t('experiments.volatility.kind'), vol.kind ? <Code>{vol.kind}</Code> : NO_DATA],
          ]}
        />
        <div className="space-y-2">
          <p className="sf-subhead">{t('experiments.volatility.summary')}</p>
          {ordered.length ? (
            <Facts rows={ordered.map(k => [label(k), <span key={k} className="tabular-nums">{value(k)}</span>])} />
          ) : (
            <p className="text-[13px] text-ink-4">{NO_DATA}</p>
          )}
        </div>
      </div>
      {notWired && <p className="mt-4 text-[13px] text-ink-3">{t('experiments.volatility.notWiredNote')}</p>}
    </Panel>
  );
};

// --- page --------------------------------------------------------------------------------------------------

export const ModelExperimentsView: React.FC<{}> = () => {
  const { t } = useI18n();
  const { data, error, loading, refresh } = useModelExperiments();
  const [frozenOpen, setFrozenOpen] = useState(false);
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const counts = data ? experimentCounts(data.experiments) : null;

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('experiments.title')}
        lede={t('experiments.lede')}
        actions={
          <button type="button" onClick={() => void refresh()} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        }
      >
        <StageLine stage={t('experiments.stage.name')} input={t('experiments.stage.input')} output={t('experiments.stage.output')} />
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
          <ReadoutItem
            label={t('experiments.rail.volatility')}
            value={data ? (data.volatility ? t('experiments.rail.volatilityHas') : t('experiments.rail.volatilityNone')) : NO_DATA}
            tone={data ? undefined : 'muted'}
            note={t('experiments.rail.volatilityNote')}
          />
          <ReadoutItem
            label={t('experiments.rail.frozen')}
            value={t('experiments.rail.frozenValue')}
            tone="warn"
            note={t('experiments.rail.frozenNote')}
          />
        </Readout>
      </ScreenHead>

      <GuidedWorkflowBanner
        state={guided}
        expectedTargets={['model_experiment']}
        onClear={() => clearGuidedWorkflow()}
      />

      <ModelExperimentSection guided={guided} />

      {data && data.experiments.length === 0 && (
        <Panel>
          <p className="sf-empty text-left">{t('experiments.noExperiments')}</p>
        </Panel>
      )}
      {data?.experiments.map(exp => <ExperimentPanel key={exp.strategy_id} exp={exp} />)}

      {data && <VolatilityPanel vol={data.volatility} />}

      <Panel title={t('experiments.frozen.title')} meta={t('experiments.frozen.meta')} badge={<Tag tone="warn">{t('common.research.frozen')}</Tag>}>
        <button
          type="button"
          className="sf-btn sf-btn-secondary"
          aria-expanded={frozenOpen}
          onClick={() => setFrozenOpen(o => !o)}
        >
          {frozenOpen ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
          <span>{frozenOpen ? t('experiments.frozen.close') : t('experiments.frozen.open')}</span>
        </button>
        {frozenOpen && (
          <div className="mt-6">
            <FrozenModelRegistry />
          </div>
        )}
      </Panel>

      <Panel title={t('experiments.missing.title')}>
        <ul className="sf-rows">
          <li className="py-3 first:pt-0 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Tag tone="tide">{t('app.models.sequence')}</Tag>
                <span className="text-[14px] text-ink">{t('experiments.missing.train.what')}</span>
              </div>
              <Go to="#/models/sequence">{t('experiments.missing.train.cta')}</Go>
            </div>
            <p className="text-[13px] text-ink-3">{t('experiments.missing.train.practice')}</p>
          </li>
        </ul>
      </Panel>
    </div>
  );
};
