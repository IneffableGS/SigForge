import React, { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useFactorCatalog, useFactorDetail, type ReadState } from '../hooks/useResearchObjects';
import { useScreening } from '../hooks/useScreening';
import { LiteratureLibraryView } from './LiteratureLibraryView';
import {
  NO_DATA,
  cumulative,
  entryStatusTone,
  factorHref,
  factorUseHref,
  isNum,
  isoDay,
  isoMinute,
  num,
  shortHash,
  signClass,
  directional,
  signed,
  usdtCompact,
  type FactorCatalog,
  type FactorDetail,
  type FactorEntry,
} from '../utils/researchObjects';
import {
  correlationTint,
  diagnosticsDrawable,
  familyCounts,
  panelFactorCount,
  strongestPair,
  yearRows,
} from '../utils/factorViews';
import type { Screening } from '../utils/screening';

import { SignedColumns } from './charts/SignedColumns';
import { LineChart } from './market/charts';
import { CHART } from '../theme/chartPalette';
import { FactorRetirePanel } from './FactorRetirePanel';
import { NextStepGuide } from './proposals/NextStepGuide';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { StageLine } from './ui/StageLine';
import { Tag } from './ui/Tag';
import { jumpGuidedWorkflow } from '../utils/guidedWorkflow';

// Factor library (#/research/factors[/<entry>]): the library entries as factor hypotheses, one exploration card
// each, the diagnostics of the recorded trial, the entry-to-entry correlation and the research universe.
// Read-only (GET /api/research/factors, /factors/{entry}, /screening for the member lists). A missing value is "--".

const FAMILIES = ['price', 'funding', 'derivative_metrics'];
const STATUSES = ['IN_LIBRARY', 'SCREENED', 'PENDING_PREREGISTRATION', 'PREREGISTERED', 'LAPSED', 'DECLINED'];
const WINDOW_REASONS = ['PRICE_FULLY_USED', 'EARLIER_HISTORY_RESERVED'];
const DIAG_STATUSES = ['RECONCILED', 'NOT_RECONCILED', 'NOT_AVAILABLE'];
const VIAS = ['discovered_unit', 'declared_factor'];
const BUCKET_LABELS = ['1', '2', '3', '4', '5'];

type T = ReturnType<typeof useI18n>['t'];

/** A translated label of a known backend code; an unknown code is shown as sent, a missing one as "--". */
function codeLabel(t: T, prefix: string, known: readonly string[], code: string | null | undefined): string {
  if (!code) return NO_DATA;
  return known.includes(code) ? t(`${prefix}.${code}` as MessageKey) : code;
}

const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => <code className="font-code text-[13px] text-ink-2 break-all">{children}</code>;

const Facts: React.FC<{ rows: [React.ReactNode, React.ReactNode][] }> = ({ rows }) => (
  <dl className="m-0 grid grid-cols-[5.75rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-[14px]">
    {rows.map(([label, value], i) => (
      <React.Fragment key={i}>
        <dt className="text-ink-4">{label}</dt>
        <dd className="m-0 min-w-0 break-words text-ink-2">{value}</dd>
      </React.Fragment>
    ))}
  </dl>
);

const Notice: React.FC<{ tone?: 'down' | 'warn'; children: React.ReactNode }> = ({ tone, children }) => (
  <div className="sf-notice" data-tone={tone} role={tone === 'down' ? 'alert' : undefined}>
    {tone && <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />}
    <span className="min-w-0 break-words">{children}</span>
  </div>
);

const ExploratoryTag: React.FC = () => {
  const { t } = useI18n();
  return <Tag tone="sim">{t('common.research.exploratory')}</Tag>;
};

/** The source of an entry: a link to the literature library, or the research record it rests on. */
const Reference: React.FC<{ entry: FactorEntry }> = ({ entry }) => {
  const lit = entry.reference?.literature;
  if (lit) {
    return (
      <>
        <Go to="#/research/literature" arrow={false} wrap>
          {entry.reference_title ?? lit}
        </Go>
        <div className="text-[12px] text-ink-4">
          <Code>{lit}</Code>
        </div>
      </>
    );
  }
  return entry.reference?.record ? <Code>{entry.reference.record}</Code> : <span className="text-ink-4">{NO_DATA}</span>;
};

const StatusCell: React.FC<{ entry: FactorEntry }> = ({ entry }) => {
  const { t } = useI18n();
  const cardStatus = entry.latest_screen?.status;
  return (
    <div className="flex flex-col items-start gap-1">
      <Tag tone={entryStatusTone(entry.status)}>{codeLabel(t, 'factors.status', STATUSES, entry.status)}</Tag>
      {entry.retired && <Tag tone="neutral" title={entry.retired.reason}>{t('factors.retired.tag')}</Tag>}
      {entry.in_panel === false && !entry.retired && <span className="text-[12px] text-ink-4">{t('factors.expr.waitingPanel')}</span>}
      {cardStatus && cardStatus !== 'OK' && <Tag tone="warn">{cardStatus}</Tag>}
      {entry.status === 'SCREENED' && entry.passed === false && <span className="text-[12px] text-ink-4">{t('factors.table.notPassed')}</span>}
    </div>
  );
};

const FactorTable: React.FC<{ catalog: FactorCatalog; selected: string | null; onSelect: (id: string | null) => void }> = ({
  catalog,
  selected,
  onSelect,
}) => {
  const { t } = useI18n();
  const first = catalog.entries.map(e => e.latest_screen).find(s => s !== null) ?? null;
  const meta = first
    ? t('factors.table.meta', {
        batch: first.batch_id,
        quantile: isNum(first.quantile) ? `${(first.quantile * 100).toFixed(0)}%` : null,
        weighting: first.weighting,
        cost: num(first.cost_bps_round_trip, 0),
      })
    : t('factors.table.metaNone');
  return (
    <Panel title={t('factors.table.title')} meta={meta} badge={<ExploratoryTag />}>
      <div className="sf-table-scroll">
        <table className="sf-table">
          <thead>
            <tr>
              <th>{t('factors.table.col.entry')}</th>
              <th>{t('factors.table.col.reference')}</th>
              <th>{t('factors.table.col.factor')}</th>
              <th>{t('factors.table.col.family')}</th>
              <th>{t('factors.table.col.direction')}</th>
              <th className="num">{t('factors.table.col.rankIc')}</th>
              <th className="num">{t('factors.table.col.incrementalIc')}</th>
              <th className="num">{t('factors.table.col.net')}</th>
              <th className="num">{t('factors.table.col.interval')}</th>
              <th className="num">{t('factors.table.col.turnover')}</th>
              <th className="num">{t('factors.table.col.dsr')}</th>
              <th className="num">{t('factors.table.col.periods')}</th>
              <th>{t('factors.table.col.status')}</th>
            </tr>
          </thead>
          <tbody>
            {catalog.entries.map(e => {
              const k = e.latest_screen;
              const current = e.id === selected;
              return (
                <tr key={e.id} data-current={current ? '' : undefined} className="cursor-pointer hover:bg-hover" onClick={() => onSelect(e.id)}>
                  <td>
                    <button type="button" className="text-left text-ink hover:underline" aria-pressed={current} onClick={ev => { ev.stopPropagation(); onSelect(e.id); }}>
                      {e.id}
                    </button>
                  </td>
                  <td className="min-w-[10rem] max-w-[16rem]" onClick={ev => ev.stopPropagation()}>
                    <Reference entry={e} />
                  </td>
                  <td className="min-w-[12rem] max-w-[20rem]">
                    <div className="text-[13px] text-ink-2">{e.definition?.formula ?? NO_DATA}</div>
                    <div className="text-[12px] text-ink-4">
                      <Code>{e.factor}</Code>
                    </div>
                  </td>
                  <td>{codeLabel(t, 'factors.family', FAMILIES, e.family)}</td>
                  <td>{codeLabel(t, 'factors.direction', ['long', 'short'], e.direction)}</td>
                  <td className={`num ${signClass(k?.direction_rank_ic_mean)}`}>{signed(k?.direction_rank_ic_mean, 3)}</td>
                  <td className="num">{signed(directional(k?.incremental_rank_ic_mean, e.direction), 3)}</td>
                  <td className={`num ${signClass(k?.net_turnover_scaled_bps)}`}>{signed(k?.net_turnover_scaled_bps)}</td>
                  <td className="num text-ink-4">{`[${signed(k?.scaled_net_boot_lo_bps, 0)}, ${signed(k?.scaled_net_boot_hi_bps, 0)}]`}</td>
                  <td className="num">{num(k?.mean_turnover, 2)}</td>
                  <td className="num">{num(k?.deflated_sharpe_probability, 2)}</td>
                  <td className="num">{k?.n_periods ?? NO_DATA}</td>
                  <td>
                    <StatusCell entry={e} />
                  </td>
                </tr>
              );
            })}
            {!catalog.entries.length && (
              <tr>
                <td colSpan={13} className="text-ink-3">
                  {t('factors.table.empty')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {catalog.selection_rule && (
        <p className="pt-3 text-[13px] text-ink-3 break-words">
          {t('factors.table.rule', { rule: catalog.selection_rule })}
        </p>
      )}
      {!!catalog.unlisted_factors.length && (
        <div className="pt-3 text-[13px] text-ink-3">
          <p>{t('factors.table.unlisted')}</p>
          <ul className="m-0 mt-1 list-none space-y-0.5 p-0">
            {catalog.unlisted_factors.map(f => (
              <li key={f.factor_id} className="break-words">
                <Code>{f.factor_id}</Code> <span className="text-ink-4">{f.formula}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Panel>
  );
};

const EntryDetail: React.FC<{ entry: FactorEntry; detail: ReadState<FactorDetail>; onChanged: () => void }> = ({ entry, detail, onChanged }) => {
  const { t } = useI18n();
  const d = detail.data;
  const diag = d?.diagnostics ?? null;
  const drawable = diagnosticsDrawable(diag);
  const latest = d?.screens?.[0] ?? entry.latest_screen;
  const def = entry.definition;
  const series = drawable && diag?.series ? diag.series : [];
  const cumulativeNet = cumulative(series.map(p => p.net_bps));
  const netPoints = series.flatMap((p, i) => {
    const v = cumulativeNet[i];
    return isNum(v) ? [{ t: Date.parse(p.ts), v }] : [];
  });
  const days = series.map(p => isoDay(p.ts));
  const years = yearRows(diag?.by_year);
  const buckets = diag?.buckets_bps ?? [];
  const reason = d ? d.data_window.reason : null;

  const expr = entry.expression;
  const retiredRows: [React.ReactNode, React.ReactNode][] = entry.retired
    ? [[t('factors.detail.retired'), <><Tag tone="neutral">{t('factors.retired.tag')}</Tag> {t('factors.retired.value', { by: entry.retired.by, day: isoDay(entry.retired.at), reason: entry.retired.reason })}</>]]
    : [];
  const exprRows: [React.ReactNode, React.ReactNode][] = expr
    ? [
        [t('factors.expr.operatorSet'), <Code>{expr.expression_set}</Code>],
        [t('factors.expr.hash'), <Code>{shortHash(expr.sha256)}</Code>],
        [
          t('factors.expr.families'),
          expr.families.length ? (
            <span className="flex flex-col">
              {expr.families.map(f => (
                <span key={f}>{t('factors.expr.familyValue', { family: codeLabel(t, 'factors.family', FAMILIES, f), start: expr.family_start[f] ? isoDay(expr.family_start[f]) : null })}</span>
              ))}
            </span>
          ) : (
            NO_DATA
          ),
        ],
        ...(expr.proposal
          ? ([[t('factors.expr.proposal'), t('factors.expr.proposalValue', { id: expr.proposal.id, by: expr.proposal.approved_by, day: isoDay(expr.proposal.approved_at) })]] as [React.ReactNode, React.ReactNode][])
          : []),
      ]
    : [];

  const inputRows: [React.ReactNode, React.ReactNode][] = [
    ...retiredRows,
    [t('factors.detail.rationale'), entry.rationale ?? NO_DATA],
    [t('factors.detail.direction'), <>{codeLabel(t, 'factors.direction', ['long', 'short'], entry.direction)} (<Code>{entry.direction}</Code>)</>],
    [t('factors.detail.reference'), <Reference entry={entry} />],
    [t('factors.detail.factor'), <Code>{entry.factor}</Code>],
    [t('factors.detail.formula'), def?.formula ?? NO_DATA],
    [t('factors.detail.inputs'), def ? t('factors.detail.inputsValue', { inputs: def.inputs.join(', '), days: def.lookback_days }) : NO_DATA],
    ...exprRows,
    [t('factors.detail.minData'), def?.min_data ?? NO_DATA],
    [t('factors.detail.forwardReturn'), d?.forward_return ?? NO_DATA],
    [
      t('factors.detail.dataWindow'),
      d ? t('factors.detail.dataWindowValue', { start: isoDay(d.data_window.start), reason: codeLabel(t, 'factors.detail.windowReason', WINDOW_REASONS, reason) }) : NO_DATA,
    ],
  ];

  const cardRows: [React.ReactNode, React.ReactNode][] = latest
    ? [
        ...(latest.status && latest.status !== 'OK'
          ? ([[t('factors.detail.cardStatus'), <Tag tone="warn">{latest.status}</Tag>]] as [React.ReactNode, React.ReactNode][])
          : []),
        [
          t('factors.detail.net'),
          <span className={signClass(latest.net_turnover_scaled_bps)}>
            {t('factors.detail.netValue', {
              net: signed(latest.net_turnover_scaled_bps),
              lo: signed(latest.scaled_net_boot_lo_bps, 0),
              hi: signed(latest.scaled_net_boot_hi_bps, 0),
            })}
          </span>,
        ],
        [t('factors.detail.rankIc'), t('factors.detail.rankIcValue', { ic: signed(latest.direction_rank_ic_mean, 3), t: num(directional(latest.rank_ic_t, entry.direction), 2) })],
        [t('factors.detail.incrementalIc'), t('factors.detail.rankIcValue', { ic: signed(directional(latest.incremental_rank_ic_mean, entry.direction), 3), t: num(directional(latest.incremental_rank_ic_t, entry.direction), 2) })],
        [t('factors.detail.dsr'), num(latest.deflated_sharpe_probability, 3)],
        [t('factors.detail.turnover'), num(latest.mean_turnover, 2)],
      ]
    : [];

  const processRows: [React.ReactNode, React.ReactNode][] = latest
    ? [
        [
          t('factors.detail.sample'),
          t('factors.detail.sampleValue', { n: latest.n_periods, first: isoDay(latest.first_ts), last: isoDay(latest.last_ts) }),
        ],
        [
          t('factors.detail.baselines'),
          latest.baselines?.length ? (
            <>
              {latest.baselines.map((b, i) => (
                <React.Fragment key={b}>{i > 0 && ', '}<Code>{b}</Code></React.Fragment>
              ))}
              <div className="text-[12px] text-ink-4">{t('factors.detail.baselinesNote')}</div>
            </>
          ) : (
            NO_DATA
          ),
        ],
        [t('factors.detail.capacity'), isNum(latest.leg_liquidity_usdt) ? t('factors.detail.capacityValue', { value: usdtCompact(latest.leg_liquidity_usdt) }) : NO_DATA],
        [t('factors.detail.cost'), isNum(latest.cost_bps_round_trip) ? t('factors.detail.costValue', { cost: num(latest.cost_bps_round_trip, 0) }) : NO_DATA],
      ]
    : [];

  return (
    <Panel title={entry.id} meta={t('factors.detail.subtitle')} badge={<ExploratoryTag />}>
      <div className="space-y-6">
        {detail.error && <Notice tone="down">{t('factors.detail.readFailed', { error: detail.error })}</Notice>}
        {entry.in_panel === false && !entry.retired && <Notice tone="warn">{t('factors.expr.waitingPanel')}</Notice>}
        {!entry.retired && <FactorRetirePanel entryId={entry.id} onDone={onChanged} />}
        <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-3">
          <section className="min-w-0 space-y-3">
            <p className="sf-subhead">{t('factors.detail.input')}</p>
            <Facts rows={inputRows} />
          </section>

          <section className="min-w-0 space-y-3">
            <p className="sf-subhead">{t('factors.detail.process')}</p>
            {detail.loading && !d && <p className="text-[13px] text-ink-3">{t('factors.detail.reading')}</p>}
            {d && !d.screens.length && <p className="text-[13px] text-ink-3">{t('factors.detail.noScreens')}</p>}
            {!!d?.screens.length && (
              <div className="sf-table-scroll">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('factors.detail.screenCol.batch')}</th>
                      <th>{t('factors.detail.screenCol.quarter')}</th>
                      <th>{t('factors.detail.screenCol.spec')}</th>
                      <th className="num">{t('factors.detail.screenCol.trials')}</th>
                      <th className="num">{t('factors.detail.screenCol.periods')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.screens.map(s => (
                      <tr key={`${s.batch_id}-${s.generated_at}`}>
                        <td className="text-ink">{s.batch_id ?? NO_DATA}</td>
                        <td>{s.quarter ?? NO_DATA}</td>
                        <td>
                          <Code>{shortHash(s.spec_sha256)}</Code>
                        </td>
                        <td className="num">{s.number_of_trials ?? NO_DATA}</td>
                        <td className="num">{s.n_periods ?? NO_DATA}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!!processRows.length && <Facts rows={processRows} />}
          </section>

          <section className="min-w-0 space-y-3">
            <p className="sf-subhead">{t('factors.detail.output')}</p>
            {cardRows.length ? <Facts rows={cardRows} /> : <p className="text-[13px] text-ink-3">{t('factors.detail.noScreens')}</p>}
            <p className="text-[13px] text-ink-3">{t('factors.detail.cardNote')}</p>
          </section>
        </div>

        {d && diag && !drawable && (
          <Notice tone="warn">
            {t('factors.detail.diag.status', {
              status: codeLabel(t, 'factors.detail.diag.statusName', DIAG_STATUSES, diag.status),
              reason: diag.reason ?? NO_DATA,
            })}
            {diag.status === 'NOT_RECONCILED' && isNum(diag.recorded_net_bps) && isNum(diag.recomputed_net_bps) && (
              <> {t('factors.detail.diag.notReconciled', { recorded: num(diag.recorded_net_bps, 4), recomputed: num(diag.recomputed_net_bps, 4) })}</>
            )}
          </Notice>
        )}

        {d && drawable && (
          <>
            <p className="text-[13px] text-ink-3">
              {t('factors.detail.diag.reconciled', { recomputed: num(diag?.recomputed_net_bps, 4), recorded: num(diag?.recorded_net_bps, 4) })}
            </p>
            <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
              <div className="min-w-0 space-y-2">
                <p className="sf-subhead">{t('factors.detail.charts.cumulative')}</p>
                <LineChart
                  series={[{ key: 'net', label: t('factors.detail.charts.cumulativeAria'), color: CHART.ma50, points: netPoints }]}
                  height={200}
                  yFormat={v => v.toFixed(0)}
                  xFormat={ts => new Date(ts).toISOString().slice(0, 10)}
                  ariaLabel={t('factors.detail.charts.cumulativeAria')}
                />
              </div>
              <div className="min-w-0 space-y-2">
                <p className="sf-subhead">{t('factors.detail.charts.rankIc')}</p>
                <SignedColumns
                  categories={days}
                  values={series.map(p => p.rank_ic)}
                  height={200}
                  yFormat={v => v.toFixed(1)}
                  valueFormat={v => v.toFixed(3)}
                  xLabel={c => c.slice(0, 4)}
                  ariaLabel={t('factors.detail.charts.rankIcAria')}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-3">
              <div className="min-w-0 space-y-2">
                <p className="sf-subhead">{t('factors.detail.charts.buckets')}</p>
                <SignedColumns
                  categories={BUCKET_LABELS}
                  values={BUCKET_LABELS.map((_, i) => buckets[i] ?? null)}
                  height={190}
                  yFormat={v => v.toFixed(0)}
                  direct
                  ariaLabel={t('factors.detail.charts.bucketsAria')}
                />
                <p className="text-[13px] text-ink-3">{t('factors.detail.charts.bucketsNote')}</p>
              </div>
              <div className="min-w-0 space-y-2">
                <p className="sf-subhead">{t('factors.detail.charts.byYear')}</p>
                <div className="sf-table-scroll">
                  <table className="sf-table">
                    <thead>
                      <tr>
                        <th>{t('factors.detail.charts.year')}</th>
                        <th className="num">{t('factors.detail.charts.periods')}</th>
                        <th className="num">{t('factors.detail.charts.mean')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {years.map(y => (
                        <tr key={y.year}>
                          <td>{y.year}</td>
                          <td className="num">{y.periods}</td>
                          <td className={`num ${signClass(y.mean)}`}>{signed(y.mean)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <Leads entry={entry} detail={d} />
            </div>
          </>
        )}

        {d && !drawable && <Leads entry={entry} detail={d} />}
        {!entry.retired && (
          <NextStepGuide
            badge={t('factors.detail.guide.badge')}
            tone={entry.in_panel === false ? 'warn' : 'tide'}
            diagnosis={
              entry.in_panel === false
                ? t('factors.detail.guide.diagWaiting')
                : t('factors.detail.guide.diagReady', { status: codeLabel(t, 'factors.status', STATUSES, entry.status) })
            }
            note={t('factors.detail.guide.note')}
            actions={
              entry.in_panel === false
                ? [
                    {
                      label: t('factors.detail.guide.toDiscovery'),
                      primary: true,
                      onClick: () => {
                        window.location.hash = '#/research/discovery';
                      },
                    },
                  ]
                : [
                    {
                      label: t('factors.detail.guide.toStrategy'),
                      primary: true,
                      onClick: () =>
                        jumpGuidedWorkflow(
                          {
                            ideaText: entry.rationale ?? entry.id,
                            hypothesisId: null,
                            statement: t('factors.detail.guide.strategyStatement', { id: entry.id }),
                            direction: entry.direction === 'short' ? 'short' : 'long',
                            target: 'strategy_spec',
                            rationale: t('factors.detail.guide.diagReady', { status: codeLabel(t, 'factors.status', STATUSES, entry.status) }),
                            missingItems: [],
                            suggestions: [],
                            prefill: {
                              name: t('factors.detail.guide.strategyName', { id: entry.id }),
                              signalSource: 'panel_factor',
                              factor: entry.factor,
                              direction: entry.direction === 'short' ? 'short' : 'long',
                              rule: 'quantile_long_short',
                            },
                            mode: 'rule_fallback',
                            model: null,
                            updatedAt: new Date().toISOString(),
                            sourceRecord: { id: entry.id, stage: 'factor', verdict: entry.status },
                          },
                          '#/models/backtests',
                        ),
                    },
                    {
                      label: t('factors.detail.guide.toModel'),
                      onClick: () =>
                        jumpGuidedWorkflow(
                          {
                            ideaText: entry.rationale ?? entry.id,
                            hypothesisId: null,
                            statement: t('factors.detail.guide.modelStatement', { id: entry.id }),
                            direction: entry.direction === 'short' ? 'short' : 'long',
                            target: 'model_experiment',
                            rationale: t('factors.detail.guide.diagReady', { status: codeLabel(t, 'factors.status', STATUSES, entry.status) }),
                            missingItems: [],
                            suggestions: [],
                            prefill: {
                              name: t('factors.detail.guide.modelName', { id: entry.id }),
                              panelFactor: entry.factor,
                              family: 'ridge',
                            },
                            mode: 'rule_fallback',
                            model: null,
                            updatedAt: new Date().toISOString(),
                            sourceRecord: { id: entry.id, stage: 'factor', verdict: entry.status },
                          },
                          '#/research/experiments',
                        ),
                    },
                  ]
            }
          />
        )}
      </div>
    </Panel>
  );
};

/** Where the entry leads: the candidate state, the validation units, the models and the strategies that use it. */
const Leads: React.FC<{ entry: FactorEntry; detail: FactorDetail }> = ({ entry, detail }) => {
  const { t } = useI18n();
  const none = <span className="text-ink-4">{NO_DATA}</span>;
  const list = (ids: string[]) =>
    ids.length ? (
      <span className="flex flex-wrap gap-x-3 gap-y-1">
        {ids.map(id => (
          <Go key={id} to={factorUseHref(id)} arrow={false}>
            {id}
          </Go>
        ))}
      </span>
    ) : (
      none
    );
  return (
    <div className="min-w-0 space-y-2">
      <p className="sf-subhead">{t('factors.detail.leads.title')}</p>
      <Facts
        rows={[
          [
            t('factors.detail.leads.candidate'),
            entry.status === 'PENDING_PREREGISTRATION' || entry.status === 'PREREGISTERED' ? (
              <Tag tone={entryStatusTone(entry.status)}>{codeLabel(t, 'factors.status', STATUSES, entry.status)}</Tag>
            ) : entry.passed === false ? (
              t('factors.detail.leads.candidateNo')
            ) : (
              none
            ),
          ],
          [
            t('factors.detail.leads.unit'),
            detail.links.units.length ? (
              <span className="flex flex-col gap-1">
                {detail.links.units.map(u => (
                  <span key={`${u.unit_id}-${u.via}`}>
                    <Go to="#/research/validation" arrow={false}>
                      {u.unit_id}
                    </Go>{' '}
                    <span className="text-[12px] text-ink-4">{codeLabel(t, 'factors.detail.leads.via', VIAS, u.via)}</span>
                  </span>
                ))}
              </span>
            ) : (
              none
            ),
          ],
          [t('factors.detail.leads.model'), list(detail.links.models)],
          [t('factors.detail.leads.strategy'), list(detail.links.strategies)],
        ]}
      />
    </div>
  );
};

const CorrelationMatrix: React.FC<{ catalog: FactorCatalog }> = ({ catalog }) => {
  const { t } = useI18n();
  const c = catalog.correlation;
  const pair = strongestPair(c);
  return (
    <Panel title={t('factors.correlation.title')} meta={t('factors.correlation.meta')}>
      {!c ? (
        <p className="text-[14px] text-ink-3">{t('factors.correlation.none')}</p>
      ) : (
        <>
          <div className="sf-table-scroll">
            <table className="sf-table text-[13px]" aria-label={t('factors.correlation.aria')}>
              <thead>
                <tr>
                  <th />
                  {c.ids.map(id => (
                    <th key={id} className="align-bottom px-1">
                      <span className="inline-block rotate-180 [writing-mode:vertical-rl]">{id}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.matrix.map((row, i) => (
                  <tr key={c.ids[i]}>
                    <th scope="row" className="pr-2 text-left font-normal text-ink-3">
                      {c.ids[i]}
                    </th>
                    {row.map((v, j) => (
                      <td
                        key={c.ids[j]}
                        className={`min-w-[2.75rem] px-1 text-center tabular-nums text-ink ${i === j ? 'bg-inset' : ''}`}
                        style={i === j ? undefined : { background: correlationTint(v) ?? undefined }}
                      >
                        {num(v, 2)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="pt-3 text-[13px] text-ink-3">
            {t('factors.correlation.caption', { batch: c.batch_id })}
            {pair && ` ${t('factors.correlation.strongest', { a: pair.a, b: pair.b, value: pair.value.toFixed(2) })}`}
          </p>
        </>
      )}
    </Panel>
  );
};

const MemberList: React.FC<{ members: string[]; coreCount: number }> = ({ members, coreCount }) => (
  <ol className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-[14px] tabular-nums">
    {members.map((s, i) => (
      <li key={s} className={i < coreCount ? 'font-semibold text-ink' : 'text-ink-3'}>
        {i + 1}. {s}
      </li>
    ))}
    {!members.length && <li className="text-ink-3">{NO_DATA}</li>}
  </ol>
);

const UniversePanel: React.FC<{ catalog: FactorCatalog; screening: Screening | null; screeningError: string | null }> = ({
  catalog,
  screening,
  screeningError,
}) => {
  const { t } = useI18n();
  const p = catalog.panels;
  const weekly = p?.panels?.['1w'];
  const daily = p?.panels?.['1d'];
  const pool = screening?.research_universe;
  const index = screening?.index;
  const panelText = (s: typeof weekly) =>
    s ? t('factors.universe.panelValue', { n: s.timestamps, first: isoDay(s.first), last: isoDay(s.last), rows: s.forward_rows }) : NO_DATA;
  const poolText = !pool
    ? NO_DATA
    : pool.status === 'OK'
      ? `${t('factors.universe.poolOk', { month: pool.month, members: pool.members?.length ?? null, planned: pool.planned_size })}${pool.flags?.length ? t('factors.universe.poolFlags', { flags: pool.flags.join(', ') }) : ''}`
      : pool.status === 'NOT_BUILT'
        ? t('factors.universe.poolNotBuilt', { decision: pool.decision, planned: pool.planned_size })
        : t('factors.universe.poolUnavailable', { detail: pool.detail });
  const derivative = Object.entries(p?.derivative_start ?? {});
  return (
    <Panel title={t('factors.universe.title')} meta={t('factors.universe.meta')}>
      <div className="space-y-4">
        {!p && <p className="text-[14px] text-ink-3">{t('factors.universe.none', { detail: catalog.source })}</p>}
        <Facts
          rows={[
            [t('factors.universe.pool'), poolText],
            [t('factors.universe.weeklyPanel'), panelText(weekly)],
            [t('factors.universe.dailyPanel'), panelText(daily)],
            [t('factors.universe.priceStart'), p?.price_start ? t('factors.universe.priceStartValue', { start: isoDay(p.price_start) }) : NO_DATA],
            [
              t('factors.universe.derivative'),
              derivative.length ? (
                <span className="flex flex-col">
                  {derivative.map(([family, start]) => (
                    <span key={family}>{t('factors.universe.derivativeValue', { family, start: isoDay(start) })}</span>
                  ))}
                </span>
              ) : (
                NO_DATA
              ),
            ],
            [t('factors.universe.built'), p?.finished_utc ? t('factors.universe.builtValue', { built: isoMinute(p.finished_utc) }) : NO_DATA],
          ]}
        />
        {screeningError && <Notice tone="warn">{t('factors.universe.screeningFailed', { error: screeningError })}</Notice>}
        {index && (
          <details className="group">
            <summary className="cursor-pointer text-[14px] text-tide">
              {index.status === 'OK' ? t('factors.universe.tradingMembers') : t('factors.universe.tradingMembersUnavailable', { detail: index.detail })}
            </summary>
            {index.status === 'OK' && (
              <div className="pt-2">
                <MemberList members={index.members} coreCount={index.core.length} />
              </div>
            )}
          </details>
        )}
        {pool?.status === 'OK' && (
          <details className="group">
            <summary className="cursor-pointer text-[14px] text-tide">
              {t('factors.universe.researchMembers', { month: pool.month, core: pool.core?.length ?? 0 })}
            </summary>
            <div className="pt-2">
              <MemberList members={pool.members ?? []} coreCount={pool.core?.length ?? 0} />
            </div>
          </details>
        )}
      </div>
    </Panel>
  );
};

export const FactorLibraryView: React.FC<{ entryId: string | null; onSelect: (id: string | null) => void }> = ({ entryId, onSelect }) => {
  const { t } = useI18n();
  const catalog = useFactorCatalog();
  const screening = useScreening();
  const [litOpen, setLitOpen] = useState(false);
  const data = catalog.data;
  const entry = entryId && data ? (data.entries.find(e => e.id === entryId) ?? null) : null;
  const detail = useFactorDetail(entry ? entry.id : null);
  const families = data ? familyCounts(data.entries) : [];
  const weekly = data?.panels?.panels?.['1w'];
  const pool = screening.data?.research_universe;
  const panelCount = data ? panelFactorCount(data.panels) : null;
  const refreshAll = () => {
    void catalog.refresh();
    void screening.refresh();
    void detail.refresh();
  };

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('factors.title')}
        lede={t('factors.lede')}
        actions={
          <button type="button" onClick={refreshAll} disabled={catalog.loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${catalog.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        }
      >
        <StageLine stage={t('factors.stage.name')} input={t('factors.stage.input')} output={t('factors.stage.output')} />
        {catalog.error && <Notice tone="down">{t('factors.errorLine', { error: catalog.error })}</Notice>}
        {catalog.loading && !data && <p className="text-[14px] text-ink-3">{t('common.research.reading')}</p>}
        <Readout label={t('factors.title')}>
          <ReadoutItem
            lead
            label={t('factors.rail.entries')}
            value={data ? data.entries.length : NO_DATA}
            tone={data ? undefined : 'muted'}
            note={
              families.length
                ? [...families.map(f => `${codeLabel(t, 'factors.family', FAMILIES, f.family)} ${f.count}`), ...(data?.retired ? [t('factors.retired.railNote', { n: data.retired })] : [])].join(' · ')
                : undefined
            }
          />
          <ReadoutItem
            label={t('factors.rail.panelFactors')}
            value={panelCount ?? NO_DATA}
            tone={panelCount === null ? 'muted' : undefined}
            note={data?.unlisted_factors.length ? t('factors.rail.panelFactorsNote', { n: data.unlisted_factors.length, ids: data.unlisted_factors.map(f => f.factor_id).join(', ') }) : undefined}
          />
          <ReadoutItem
            label={t('factors.rail.universe')}
            value={pool?.status === 'OK' ? (pool.members?.length ?? NO_DATA) : NO_DATA}
            tone={pool?.status === 'OK' ? undefined : 'muted'}
            note={pool?.status === 'OK' ? t('factors.rail.universeNote', { month: pool.month, members: pool.members?.length ?? null, planned: pool.planned_size }) : undefined}
          />
          <ReadoutItem
            label={t('factors.rail.panelEnd')}
            value={weekly?.last ? isoDay(weekly.last) : NO_DATA}
            tone={weekly?.last ? undefined : 'muted'}
            note={weekly ? t('factors.rail.panelEndNote', { weeks: weekly.timestamps, built: isoMinute(data?.panels?.finished_utc) }) : undefined}
          />
          <ReadoutItem
            label={t('factors.rail.trials')}
            value={data ? data.trials_total : NO_DATA}
            tone={data ? undefined : 'muted'}
            note={t('factors.rail.trialsNote')}
          />
        </Readout>
      </ScreenHead>

      {data && <FactorTable catalog={data} selected={entry ? entry.id : null} onSelect={onSelect} />}

      {data && entry && (
        <EntryDetail
          entry={entry}
          detail={detail}
          onChanged={() => {
            void catalog.refresh();
            void detail.refresh();
          }}
        />
      )}
      {data && !entry && (
        <div className="sf-empty">{entryId ? t('factors.unknownEntry', { id: entryId }) : t('factors.pick')}</div>
      )}

      {data && <CorrelationMatrix catalog={data} />}
      {data && <UniversePanel catalog={data} screening={screening.data} screeningError={screening.error} />}

      <Panel
        title={t('factors.literature.title')}
        meta={t('factors.literature.meta')}
        actions={
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-expanded={litOpen}
            onClick={() => setLitOpen(v => !v)}
          >
            {litOpen ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
            <span>{litOpen ? t('factors.literature.close') : t('factors.literature.open')}</span>
          </button>
        }
        className="min-w-0"
      >
        {litOpen && <LiteratureLibraryView />}
      </Panel>
    </div>
  );
};
