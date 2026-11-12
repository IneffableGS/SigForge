import React, { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useModelExperiments } from '../hooks/useResearchObjects';
import { CHART } from '../theme/chartPalette';
import {
  NO_DATA,
  decisionKind,
  decisionTone,
  isNum,
  isoDay,
  isoMinute,
  num,
  pct,
  shortHash,
  signClass,
  signed,
  summaryMean,
  type ModelExperiment,
  type ModelExperiments,
  type ModelTrial,
} from '../utils/researchObjects';
import {
  cumulativeSeries,
  experimentCounts,
  importanceBars,
  retrainSummary,
  specEntries,
  truncate,
  type SpecEntry,
} from '../utils/strategyViews';
import { FrozenModelRegistry } from './AIModelRegistryView';
import { Legend, LineChart } from './market/charts';
import { ModelExperimentSection } from './runs/ModelExperimentSection';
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

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <section className="min-w-0 space-y-3">
    <h4 className="sf-subhead">{title}</h4>
    {children}
  </section>
);

// --- one experiment ------------------------------------------------------------------------------------

const TrialChart: React.FC<{ trial: ModelTrial }> = ({ trial }) => {
  const { t } = useI18n();
  const series = cumulativeSeries(trial.series, trial.value_unit);
  const unit = trial.value_unit === 'usdt' ? t('experiments.experiment.unitUsdt') : t('experiments.experiment.unitReturn');
  if (!series.net.length) return <p className="sf-empty text-left">{t('experiments.experiment.chartNone')}</p>;
  const items = [
    { key: 'net', label: series.net2x ? t('experiments.experiment.line1x') : t('experiments.experiment.lineNet'), color: CHART.ma50, points: series.net },
    ...(series.net2x ? [{ key: 'net2x', label: t('experiments.experiment.line2x'), color: CHART.ma20, points: series.net2x }] : []),
  ];
  const yFormat = (v: number) => (trial.value_unit === 'usdt' ? v.toFixed(0) : `${v.toFixed(0)}%`);
  return (
    <div className="space-y-2">
      <p className="sf-subhead">{t('experiments.experiment.chartTitle', { trial: trial.trial, unit })}</p>
      <LineChart
        series={items}
        height={220}
        yFormat={yFormat}
        xFormat={ts => new Date(ts).toISOString().slice(0, 10)}
        ariaLabel={t('experiments.experiment.chartTitle', { trial: trial.trial, unit })}
      />
      {items.length > 1 && <Legend items={items.map(i => ({ label: i.label, color: i.color, kind: 'line' as const }))} />}
      <p className="text-[12px] text-ink-4">
        {series.net2x ? t('experiments.experiment.chartCaption') : t('experiments.experiment.chartCaptionOne')}
      </p>
    </div>
  );
};

const ImportanceBars: React.FC<{ trial: ModelTrial }> = ({ trial }) => {
  const { t } = useI18n();
  const bars = importanceBars(trial.importance_gain);
  if (!bars.length) return <p className="sf-notice !text-[13px]">{t('experiments.experiment.importanceNone')}</p>;
  return (
    <div className="space-y-1.5">
      {bars.map(b => (
        <div key={b.name} className="flex items-center gap-2 text-[13px]">
          <code className="font-code w-[7.5rem] shrink-0 truncate text-ink-2" title={b.name}>{b.name}</code>
          <span className="flex-1 min-w-0">
            <span className="block h-2 rounded-sm bg-tide" style={{ width: `${(b.share * 100).toFixed(1)}%` }} aria-hidden="true" />
          </span>
          <span className="w-16 shrink-0 text-right tabular-nums text-ink-3">{b.value.toFixed(0)}</span>
        </div>
      ))}
    </div>
  );
};

const ExperimentPanel: React.FC<{ exp: ModelExperiment }> = ({ exp }) => {
  const { t } = useI18n();
  const initial = exp.trials.find(x => x.trial === exp.chosen_trial)?.trial ?? exp.trials[0]?.trial ?? null;
  const [picked, setPicked] = useState<string | null>(initial);
  const trial = exp.trials.find(x => x.trial === picked) ?? exp.trials[0] ?? null;
  const dataset = specEntries(exp.dataset);
  const samples = (['weeks_with_rows', 'mean_symbols', 'oos_weeks', 'rows'] as const).filter(k => isNum(exp.samples[k]));
  const retrain = trial ? retrainSummary(trial.retrainings) : null;
  const corr = trial?.correlation ? Object.entries(trial.correlation) : [];

  return (
    <Panel
      title={`${exp.strategy_id}${exp.name ? ` · ${exp.name}` : ''}`}
      meta={t('experiments.experiment.meta', {
        spec: exp.spec,
        hash: shortHash(exp.spec_sha256),
        at: isoMinute(exp.evaluated_at),
      })}
      badge={
        exp.nature === 'exploratory' ? (
          <Tag tone="sim">{t('common.research.exploratory')}</Tag>
        ) : exp.nature === 'holdout' ? (
          <Tag>{t('experiments.nature.holdout')}</Tag>
        ) : undefined
      }
    >
      <div className="grid grid-cols-1 gap-x-8 gap-y-7 lg:grid-cols-3">
        <Section title={t('experiments.experiment.input')}>
          {samples.length > 0 && (
            <Facts
              rows={samples.map(k => [
                t(`experiments.experiment.samples.${k}` as MessageKey),
                k === 'mean_symbols' ? num(exp.samples[k], 1) : String(exp.samples[k]),
              ])}
            />
          )}
          {dataset.length ? <SpecFields entries={dataset} /> : <p className="sf-notice !text-[13px]">{t('experiments.experiment.noDataset')}</p>}
          {exp.feature_factor_ids.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-[13px] text-ink-4">{t('experiments.experiment.features')}</p>
              <div className="flex flex-wrap gap-x-3 gap-y-1">
                {exp.feature_factor_ids.map(id => (
                  <a key={id} href="#/research/factors" className="font-code text-[13px] text-tide hover:underline">{id}</a>
                ))}
              </div>
            </div>
          )}
        </Section>

        <Section title={t('experiments.experiment.process')}>
          {trial ? (
            <>
              <p className="text-[13px] text-ink-3">
                <Code>{trial.trial}</Code>
              </p>
              <p className="sf-subhead">{t('experiments.experiment.importanceTitle')}</p>
              <ImportanceBars trial={trial} />
              <p className="text-[13px] text-ink-3">
                {retrain
                  ? t('experiments.experiment.retrain', {
                      n: retrain.count,
                      firstOn: isoDay(retrain.first.on),
                      firstRows: retrain.first.rows ?? NO_DATA,
                      lastOn: isoDay(retrain.last.on),
                      lastRows: retrain.last.rows ?? NO_DATA,
                    })
                  : t('experiments.experiment.retrainNone')}
              </p>
            </>
          ) : (
            <p className="sf-empty text-left">{NO_DATA}</p>
          )}
        </Section>

        <Section title={t('experiments.experiment.output')}>
          <Facts
            rows={[
              [t('experiments.experiment.chosenTrial'), exp.chosen_trial ? <Code>{exp.chosen_trial}</Code> : NO_DATA],
              [
                t('experiments.experiment.decision'),
                <span key="d" className="flex flex-wrap items-center gap-2">
                  <DecisionTag decision={exp.decision} prefix="experiments" />
                  {exp.decision && <Code>{exp.decision}</Code>}
                </span>,
              ],
              [t('experiments.experiment.rule'), exp.decision_rule ? <Code>{exp.decision_rule}</Code> : NO_DATA],
              [
                t('experiments.experiment.correlation'),
                corr.length
                  ? corr
                      .map(([id, v]) =>
                        t('experiments.experiment.correlationItem', { id, r: signed(v.correlation, 2), weeks: v.weeks ?? NO_DATA }),
                      )
                      .join('; ')
                  : NO_DATA,
              ],
              [
                t('experiments.experiment.spec'),
                <span key="s">
                  <Code>{exp.spec}</Code> <span className="text-ink-4">{shortHash(exp.spec_sha256)}</span>
                </span>,
              ],
            ]}
          />
          {exp.spec_matches === false && <Tag tone="warn">{t('common.research.specMismatch')}</Tag>}
        </Section>
      </div>

      <div className="mt-7 pt-6 border-t border-line space-y-4">
        <div>
          <h4 className="sf-subhead">{t('experiments.experiment.trialsHead')}</h4>
          <p className="text-[13px] text-ink-4 mt-1">{t('experiments.experiment.trialsMeta')}</p>
        </div>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('experiments.col.trial')}</th>
                <th>{t('experiments.col.model')}</th>
                <th className="num">{t('experiments.col.weeks')}</th>
                <th className="num">{t('experiments.col.rankIc')}</th>
                <th className="num">{t('experiments.col.mean')}</th>
                <th className="num">{t('experiments.col.mean2x')}</th>
                <th className="num">{t('experiments.col.sharpe')}</th>
                <th className="num">{t('experiments.col.p')}</th>
                <th className="num">{t('experiments.col.turnover')}</th>
              </tr>
            </thead>
            <tbody>
              {exp.trials.map(tr => {
                const mean = summaryMean(tr.summary);
                const mean2x = tr.summary?.mean_weekly_2x_cost;
                const usdt = tr.value_unit === 'usdt' ? tr.summary?.mean_weekly_usdt : undefined;
                return (
                  <tr key={tr.trial} data-current={tr.trial === trial?.trial ? '' : undefined} onClick={() => setPicked(tr.trial)} className="cursor-pointer">
                    <td className="whitespace-nowrap">
                      <button type="button" onClick={() => setPicked(tr.trial)} className="font-code text-[13px] font-semibold text-ink text-left">
                        {tr.trial}
                      </button>
                      {tr.trial === exp.chosen_trial && <Tag tone="tide" className="ml-2">{t('experiments.chosen')}</Tag>}
                    </td>
                    <td className="text-[13px] text-ink-3 max-w-[16rem]" title={tr.model ?? undefined}>
                      {tr.model ? truncate(tr.model, 48) : NO_DATA}
                    </td>
                    <td className="num">{isNum(tr.summary?.weeks) ? tr.summary?.weeks : NO_DATA}</td>
                    <td className="num">{signed(tr.rank_ic_mean, 3)}</td>
                    <td className={`num ${signClass(mean)}`}>
                      {pct(mean)}
                      {isNum(usdt) && <span className="block text-[12px] text-ink-4">{t('experiments.usdtNote', { value: signed(usdt, 2) })}</span>}
                    </td>
                    <td className={`num ${signClass(mean2x)}`}>{pct(mean2x)}</td>
                    <td className="num">{num(tr.summary?.sharpe_annualized, 2)}</td>
                    <td className="num">{num(tr.summary?.p_positive_2x_cost, 3)}</td>
                    <td className="num">{num(tr.summary?.mean_turnover, 2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {trial && <TrialChart trial={trial} />}
      </div>
    </Panel>
  );
};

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

      <ModelExperimentSection />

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
            <div className="flex flex-wrap items-center gap-2">
              <Tag tone="warn">{t('common.research.notImplemented')}</Tag>
              <span className="text-[14px] text-ink">{t('experiments.missing.train.what')}</span>
            </div>
            <p className="text-[13px] text-ink-3">{t('experiments.missing.train.practice')}</p>
          </li>
        </ul>
      </Panel>
    </div>
  );
};
