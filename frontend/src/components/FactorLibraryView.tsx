import React, { useMemo, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, Play, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { apiFetch } from '../utils/api';
import { useFactorCatalog, useFactorDetail, type ReadState } from '../hooks/useResearchObjects';
import { useScreening } from '../hooks/useScreening';
import { LiteratureLibraryView } from './LiteratureLibraryView';
import {
  NO_DATA,
  cumulative,
  entryStatusTone,
  factorUseHref,
  isNum,
  isoDay,
  isoMinute,
  num,
  signClass,
  directional,
  signed,
  shortHash,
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
import { Tag } from './ui/Tag';
import { jumpGuidedWorkflow } from '../utils/guidedWorkflow';

// Factor library (#/research/factors[/<entry>]): the library entries as factor hypotheses, one exploration card
// each, the diagnostics of the recorded trial, the entry-to-entry correlation and the research universe.
// Supports both host Python catalog and standalone M1 unified factor research kernel (1D / 4H). Missing value = "--".

const FAMILIES = ['price', 'funding', 'derivative_metrics', 'momentum', 'trend', 'volume_flow', 'volatility', 'derivatives', 'liquidity'];
const STATUSES = ['IN_LIBRARY', 'SCREENED', 'PENDING_PREREGISTRATION', 'PREREGISTERED', 'LAPSED', 'DECLINED'];
const WINDOW_REASONS = ['PRICE_FULLY_USED', 'EARLIER_HISTORY_RESERVED'];
const DIAG_STATUSES = ['RECONCILED', 'NOT_RECONCILED', 'NOT_AVAILABLE'];
const VIAS = ['discovered_unit', 'declared_factor'];
const BUCKET_LABELS = ['1', '2', '3', '4', '5'];
const DECILE_LABELS = ['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8', 'D9', 'D10'];
const ROLE_FILTERS = ['ALL', 'ALPHA', 'CONFIRMATION', 'RISK_PENALTY', 'HARD_GATE', 'CONTROL'] as const;

type T = ReturnType<typeof useI18n>['t'];

/** A translated label of a known backend code; an unknown code is shown as sent, a missing one as "--". */
function codeLabel(t: T, prefix: string, known: readonly string[], code: string | null | undefined): string {
  if (!code) return NO_DATA;
  const legacyKnown = prefix === 'factors.family' ? ['price', 'funding', 'derivative_metrics'] : known;
  return legacyKnown.includes(code) ? t(`${prefix}.${code}` as MessageKey) : code;
}

const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => <code className="font-code text-[13px] text-ink-2 break-all">{children}</code>;

const Facts: React.FC<{ rows: [React.ReactNode, React.ReactNode][] }> = ({ rows }) => (
  <dl className="m-0 grid grid-cols-[6.75rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-[14px]">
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

function gateTone(status: string | null | undefined): 'up' | 'down' | 'warn' | 'neutral' | 'tide' {
  if (status === 'EXPLORATORY_PASS') return 'up';
  if (status === 'EXPLORATORY_FAIL') return 'warn';
  if (status === 'CONTROL_ONLY') return 'tide';
  return 'neutral';
}

/** Paper source only: a link to the literature library. Non-paper records are not shown here. */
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
  if (entry.reference_title) {
    return (
      <div>
        <div className="text-[13px] text-ink-2">{entry.reference_title}</div>
        {entry.role && (
          <div className="pt-0.5">
            <Tag tone={entry.role === 'ALPHA' ? 'tide' : entry.role === 'CONTROL' ? 'neutral' : 'warn'}>{entry.role}</Tag>
          </div>
        )}
      </div>
    );
  }
  return <span className="text-ink-4">{NO_DATA}</span>;
};

const StatusCell: React.FC<{ entry: FactorEntry }> = ({ entry }) => {
  const { t } = useI18n();
  const cardStatus = entry.latest_screen?.status;
  const m1Gate = entry.m1_audit?.gateStatus;
  return (
    <div className="flex flex-col items-start gap-1">
      {m1Gate ? (
        <Tag tone={gateTone(m1Gate)}>{m1Gate}</Tag>
      ) : (
        <Tag tone={entryStatusTone(entry.status)}>{codeLabel(t, 'factors.status', STATUSES, entry.status)}</Tag>
      )}
      {entry.m1_audit?.redundantFlag && <Tag tone="warn">VIF/REDUNDANT</Tag>}
      {entry.retired && <Tag tone="neutral" title={entry.retired.reason}>{t('factors.retired.tag')}</Tag>}
      {entry.in_panel === false && !entry.retired && <span className="text-[12px] text-ink-4">{t('factors.expr.waitingPanel')}</span>}
      {!m1Gate && cardStatus && cardStatus !== 'OK' && <Tag tone="warn">{cardStatus}</Tag>}
      {!m1Gate && entry.status === 'SCREENED' && entry.passed === false && <span className="text-[12px] text-ink-4">{t('factors.table.notPassed')}</span>}
    </div>
  );
};

const FactorTable: React.FC<{ catalog: FactorCatalog; selected: string | null; onSelect: (id: string | null) => void }> = ({
  catalog,
  selected,
  onSelect,
}) => {
  const { t } = useI18n();
  const [roleFilter, setRoleFilter] = useState<(typeof ROLE_FILTERS)[number]>('ALL');
  const hasM1Audit = useMemo(() => catalog.entries.some(e => Boolean(e.m1_audit)), [catalog.entries]);
  const visibleEntries = useMemo(
    () => (roleFilter === 'ALL' ? catalog.entries : catalog.entries.filter(e => (e.role ?? e.m1_audit?.role) === roleFilter)),
    [catalog.entries, roleFilter],
  );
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
    <Panel
      title={t('factors.table.title')}
      meta={meta}
      marks
      actions={
        hasM1Audit ? (
          <div className="flex flex-wrap items-center gap-1" role="group" aria-label={t('factors.m1.roleFilterAria')}>
            {ROLE_FILTERS.map(role => (
              <button
                key={role}
                type="button"
                onClick={() => setRoleFilter(role)}
                className={`sf-btn sf-btn-sm ${roleFilter === role ? 'sf-btn-primary' : 'sf-btn-secondary'}`}
              >
                {role === 'ALL' ? t('factors.m1.roleAll', { n: catalog.entries.length }) : role}
              </button>
            ))}
          </div>
        ) : undefined
      }
    >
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
              {hasM1Audit && <th className="num">HAC t / q</th>}
              {hasM1Audit && <th className="num">{t('multifactor.m1r.colGlobalFdr')}</th>}
              {hasM1Audit && <th className="num">{t('multifactor.m1r.colPriceFunding')}</th>}
              {hasM1Audit && <th className="num">{t('factors.m1.colMonoVif')}</th>}
              <th className="num">{hasM1Audit ? t('multifactor.m1r.colNetAllPhase') : t('factors.table.col.net')}</th>
              <th className="num">{t('factors.table.col.interval')}</th>
              <th className="num">{t('factors.table.col.turnover')}</th>
              {!hasM1Audit && <th className="num">{t('factors.table.col.dsr')}</th>}
              <th className="num">{t('factors.table.col.periods')}</th>
              <th>{t('factors.table.col.status')}</th>
            </tr>
          </thead>
          <tbody>
            {visibleEntries.map(e => {
              const k = e.latest_screen;
              const m1 = e.m1_audit;
              const current = e.id === selected;
              const phaseShare = m1?.phaseStats?.positiveNetPhaseShare;
              const pitTax = m1?.pitTaxonomyStatus ?? e.pit_taxonomy_status;
              return (
                <tr key={e.id} data-current={current ? '' : undefined} className="cursor-pointer hover:bg-hover" onClick={() => onSelect(e.id)}>
                  <td>
                    <button type="button" className="text-left font-medium text-ink hover:underline" aria-pressed={current} onClick={ev => { ev.stopPropagation(); onSelect(e.id); }}>
                      {e.id}
                    </button>
                    {pitTax && pitTax !== 'MARKET_DATA_DERIVED' && (
                      <div className="text-[10px] font-code text-warn mt-0.5">{pitTax}</div>
                    )}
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
                  <td className="num">{signed(m1 ? k?.incremental_rank_ic_mean : directional(k?.incremental_rank_ic_mean, e.direction), 3)}</td>
                  {hasM1Audit && (
                    <td className="num tabular-nums">
                      <span className={signClass(m1?.hacTStat)}>{signed(m1?.hacTStat, 2)}</span>
                      <span className="text-ink-4"> / {num(m1?.bhFdrQValue, 3)}</span>
                    </td>
                  )}
                  {hasM1Audit && (
                    <td className="num tabular-nums text-ink-3">
                      {num(m1?.globalFamilyBhFdrQValue, 3)}
                    </td>
                  )}
                  {hasM1Audit && (
                    <td className="num tabular-nums whitespace-nowrap">
                      <span className={signClass(m1?.priceSpreadBps)}>{signed(m1?.priceSpreadBps, 1)}</span>
                      <span className="text-ink-4"> / </span>
                      <span className={signClass(m1?.fundingSpreadBps)}>{signed(m1?.fundingSpreadBps, 1)}</span>
                    </td>
                  )}
                  {hasM1Audit && (
                    <td className="num tabular-nums">
                      <span className={signClass(m1?.quantileMonotonicity)}>{num(m1?.quantileMonotonicity, 2)}</span>
                      <span className="text-ink-4"> / {num(m1?.vif, 1)}</span>
                    </td>
                  )}
                  <td className={`num tabular-nums whitespace-nowrap ${signClass(k?.net_turnover_scaled_bps)}`}>
                    <span>{signed(k?.net_turnover_scaled_bps)}</span>
                    {hasM1Audit && isNum(phaseShare) && (
                      <span className="text-ink-4 text-[11px] ml-1">({Math.round(phaseShare * 100)}%)</span>
                    )}
                  </td>
                  <td className="num text-ink-4">{`[${signed(k?.scaled_net_boot_lo_bps, 0)}, ${signed(k?.scaled_net_boot_hi_bps, 0)}]`}</td>
                  <td className="num">{num(k?.mean_turnover, 2)}</td>
                  {!hasM1Audit && <td className="num">{num(k?.deflated_sharpe_probability, 2)}</td>}
                  <td className="num">{k?.n_periods ?? NO_DATA}</td>
                  <td>
                    <StatusCell entry={e} />
                  </td>
                </tr>
              );
            })}
            {!visibleEntries.length && (
              <tr>
                <td colSpan={hasM1Audit ? 17 : 13} className="text-ink-3">
                  {t('factors.table.empty')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {catalog.selection_rule && (
        <p className="pt-3 text-[13px] text-ink-3 break-words">{catalog.selection_rule}</p>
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

  const m1 = entry.m1_audit;
  const decayCurve = diag?.decay_curve ?? [];
  const decileBuckets = diag?.decile_buckets_bps ?? null;
  const regimeRows = diag?.regime_breakdown ?? [];
  const expSplit = diag?.exploratory_split ?? null;
  const oosSplit = diag?.internal_oos_split ?? null;

  const cardRows: [React.ReactNode, React.ReactNode][] = latest
    ? [
        ...(latest.status && latest.status !== 'OK'
          ? ([[t('factors.detail.cardStatus'), <Tag tone={gateTone(latest.status)}>{latest.status}</Tag>]] as [React.ReactNode, React.ReactNode][])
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
        [t('factors.detail.rankIc'), t('factors.detail.rankIcValue', { ic: signed(latest.direction_rank_ic_mean, 3), t: num(m1 ? m1.hacTStat : directional(latest.rank_ic_t, entry.direction), 2) })],
        [t('factors.detail.incrementalIc'), t('factors.detail.rankIcValue', { ic: signed(m1 ? latest.incremental_rank_ic_mean : directional(latest.incremental_rank_ic_mean, entry.direction), 3), t: num(m1 ? latest.incremental_rank_ic_t : directional(latest.incremental_rank_ic_t, entry.direction), 2) })],
        ...(m1
          ? ([
              [t('factors.m1.factFdrIcir'), `${num(m1.bhFdrQValue, 4)} · ICIR ${signed(m1.nonOverlappingIcirAnn, 2)}`],
              [
                t('factors.m1.factMonoVif'),
                `${num(m1.quantileMonotonicity, 2)} · VIF ${num(m1.vif, 2)}${
                  m1.maxAbsCorrPeer ? ` (${t('factors.m1.factMaxPeer', { id: m1.maxAbsCorrPeer.factorId, corr: signed(m1.maxAbsCorrPeer.corr, 2) })})` : ''
                }`,
              ],
              [t('factors.m1.factCoverage'), `${num(m1.coveragePct, 1)}% · N=${num(m1.meanCrossSectionN, 1)} · Lag-1 AC ${num(m1.lag1Autocorr, 2)}`],
              [t('factors.m1.factDirectionNote'), m1.empiricalDirectionNote ?? NO_DATA],
            ] as [React.ReactNode, React.ReactNode][])
          : [[t('factors.detail.dsr'), num(latest.deflated_sharpe_probability, 3)] as [React.ReactNode, React.ReactNode]]),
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
    <Panel title={entry.id} meta={entry.name ? `${entry.name} · ${t('factors.detail.subtitle')}` : t('factors.detail.subtitle')} badge={<ExploratoryTag />} marks>
      <div className="space-y-6">
        {detail.error && <Notice tone="down">{t('factors.detail.readFailed', { error: detail.error })}</Notice>}
        {entry.in_panel === false && !entry.retired && <Notice tone="warn">{t('factors.expr.waitingPanel')}</Notice>}
        {!entry.retired && !m1 && <FactorRetirePanel entryId={entry.id} onDone={onChanged} />}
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

            {decayCurve.length > 0 && (
              <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
                <div className="min-w-0 space-y-2">
                  <p className="sf-subhead">{t('factors.m1.decayChartTitle')}</p>
                  <SignedColumns
                    categories={decayCurve.map(pt => `${pt.horizonDays}d`)}
                    values={decayCurve.map(pt => pt.signedRankIcMean)}
                    height={190}
                    yFormat={v => v.toFixed(3)}
                    valueFormat={v => v.toFixed(4)}
                    direct
                    ariaLabel={t('factors.m1.decayChartAria')}
                  />
                </div>
                <div className="min-w-0 space-y-2">
                  <p className="sf-subhead">{t('factors.m1.decayTableTitle')}</p>
                  <div className="sf-table-scroll">
                    <table className="sf-table text-[13px]">
                      <thead>
                        <tr>
                          <th>{t('factors.m1.colHorizon')}</th>
                          <th className="num">Signed IC</th>
                          <th className="num">HAC t</th>
                          <th className="num">{t('factors.m1.colIcirAnn')}</th>
                          <th className="num">{t('factors.m1.colNetBps')}</th>
                          <th className="num">{t('factors.m1.colTurnover')}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {decayCurve.map(pt => (
                          <tr key={pt.horizonBars}>
                            <td className="tabular-nums">{pt.horizonDays}d ({pt.horizonBars}b)</td>
                            <td className={`num ${signClass(pt.signedRankIcMean)}`}>{signed(pt.signedRankIcMean, 4)}</td>
                            <td className={`num ${signClass(pt.hacTStat)}`}>{signed(pt.hacTStat, 2)}</td>
                            <td className={`num ${signClass(pt.nonOverlappingIcirAnn)}`}>{signed(pt.nonOverlappingIcirAnn, 2)}</td>
                            <td className={`num ${signClass(pt.netSpreadBps)}`}>{signed(pt.netSpreadBps, 1)}</td>
                            <td className="num">{num(pt.meanTurnover, 2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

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
              {decileBuckets && decileBuckets.length === 10 ? (
                <div className="min-w-0 space-y-2">
                  <p className="sf-subhead">{t('factors.m1.decileTitle')}</p>
                  <SignedColumns
                    categories={DECILE_LABELS}
                    values={decileBuckets}
                    height={190}
                    yFormat={v => v.toFixed(0)}
                    direct
                    ariaLabel={t('factors.m1.decileAria')}
                  />
                  <p className="text-[13px] text-ink-3">{t('factors.m1.decileNote')}</p>
                </div>
              ) : (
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
              )}
              <Leads entry={entry} detail={d} />
            </div>

            {(regimeRows.length > 0 || expSplit || oosSplit) && (
              <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-3">
                {decileBuckets && decileBuckets.length === 10 && (
                  <div className="min-w-0 space-y-2">
                    <p className="sf-subhead">{t('factors.detail.charts.byYear')}</p>
                    <div className="sf-table-scroll">
                      <table className="sf-table text-[13px]">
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
                )}

                {regimeRows.length > 0 && (
                  <div className="min-w-0 space-y-2">
                    <p className="sf-subhead">{t('factors.m1.regimeTitle')}</p>
                    <div className="sf-table-scroll">
                      <table className="sf-table text-[13px]">
                        <thead>
                          <tr>
                            <th>Regime</th>
                            <th className="num">{t('factors.m1.colPeriods')}</th>
                            <th className="num">Signed IC</th>
                            <th className="num">{t('factors.m1.colNetBps')}</th>
                          </tr>
                        </thead>
                        <tbody>
                          {regimeRows.map(r => (
                            <tr key={r.regime}>
                              <td>{r.regime}</td>
                              <td className="num">{r.periods}</td>
                              <td className={`num ${signClass(r.signedRankIcMean)}`}>{signed(r.signedRankIcMean, 4)}</td>
                              <td className={`num ${signClass(r.netSpreadBps)}`}>{signed(r.netSpreadBps, 1)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {(expSplit || oosSplit) && (
                  <div className="min-w-0 space-y-2">
                    <p className="sf-subhead">{t('factors.m1.splitTitle')}</p>
                    <div className="sf-table-scroll">
                      <table className="sf-table text-[13px]">
                        <thead>
                          <tr>
                            <th>{t('factors.m1.colWindow')}</th>
                            <th className="num">{t('factors.m1.colPeriods')}</th>
                            <th className="num">Signed IC</th>
                            <th className="num">{t('factors.m1.colNetBps')}</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[expSplit, oosSplit].filter((s): s is NonNullable<typeof s> => Boolean(s)).map(s => (
                            <tr key={s.label}>
                              <td>
                                <div className="text-ink-2">
                                  {s.label === 'EXPLORATORY_TRAIN_VALID' ? t('factors.m1.splitExploratory') : t('factors.m1.splitInternalOos')}
                                </div>
                                <div className="text-[11px] text-ink-4">{isoDay(s.startUtc)} ~ {isoDay(s.endUtc)}</div>
                              </td>
                              <td className="num">{s.periods}</td>
                              <td className={`num ${signClass(s.signedRankIcMean)}`}>{signed(s.signedRankIcMean, 4)}</td>
                              <td className={`num ${signClass(s.netSpreadBps)}`}>{signed(s.netSpreadBps, 1)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-[12px] text-ink-4">{t('factors.m1.splitHoldoutNote')}</p>
                  </div>
                )}
              </div>
            )}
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
          {c.high_corr_pairs && c.high_corr_pairs.length > 0 && (
            <div className="pt-2 text-[12px] text-ink-3">
              <span className="font-medium text-ink-2">{t('factors.m1.highCorrAlert')}</span>
              {c.high_corr_pairs.slice(0, 8).map((p, idx) => (
                <span key={`${p.a}-${p.b}`}>
                  {idx > 0 && ' · '}
                  <Code>{p.a}</Code>/<Code>{p.b}</Code> ({signed(p.corr, 2)})
                </span>
              ))}
            </div>
          )}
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
  const fourHour = p?.panels?.['4h'];
  const pool = screening?.research_universe;
  const index = screening?.index;
  const rt = catalog.runtime_meta;
  const panelText = (s: typeof weekly) =>
    s ? t('factors.universe.panelValue', { n: s.timestamps, first: isoDay(s.first), last: isoDay(s.last), rows: s.forward_rows }) : NO_DATA;
  const poolText = rt?.universe_summary
    ? t('factors.m1.archivePoolSummary', {
        total: rt.universe_summary.totalContracts,
        active: rt.universe_summary.activeContracts,
        delisted: rt.universe_summary.delistedContracts,
        status: rt.pit_status,
      })
    : !pool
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
            ...(fourHour ? ([[t('factors.m1.panel4h'), panelText(fourHour)]] as [React.ReactNode, React.ReactNode][]) : []),
            ...(rt?.archive_root_sha256 ? ([[t('factors.m1.archiveSha'), <Code>{shortHash(rt.archive_root_sha256, 20)}</Code>]] as [React.ReactNode, React.ReactNode][]) : []),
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
  const [interval, setInterval] = useState<'1w' | '1d' | '4h'>('1d');
  const [evaluating, setEvaluating] = useState(false);
  const [evalMessage, setEvalMessage] = useState<string | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);
  const catalog = useFactorCatalog(interval);
  const screening = useScreening();
  const [litOpen, setLitOpen] = useState(false);
  const data = catalog.data;
  const entry = entryId && data ? (data.entries.find(e => e.id === entryId) ?? null) : null;
  const detail = useFactorDetail(entry ? entry.id : null, interval);
  const families = data ? familyCounts(data.entries) : [];
  const activePanel = data?.panels?.panels?.[interval];
  const pool = screening.data?.research_universe;
  const rt = data?.runtime_meta;
  const panelCount = data ? (panelFactorCount(data.panels) ?? data.entries.filter(e => e.in_panel).length) : null;

  const refreshAll = () => {
    void catalog.refresh();
    void screening.refresh();
    void detail.refresh();
  };

  const runEvaluation = async (asAsyncJob = false) => {
    if (interval === '1w') return;
    setEvaluating(true);
    setEvalError(null);
    setEvalMessage(null);
    try {
      const res = await apiFetch('/api/research/factors/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ interval, async: asAsyncJob }),
      });
      const body = (await res.json().catch(() => ({}))) as {
        error?: string;
        job?: { jobId?: string };
        report?: { studyId?: string; elapsedMs?: number };
      };
      if (!res.ok) {
        setEvalError(body.error ?? `HTTP ${res.status}`);
      } else if (body.job?.jobId) {
        setEvalMessage(t('multifactor.m1r.asyncJobQueued', { id: body.job.jobId }));
      } else {
        setEvalMessage(
          t('factors.m1.evalDone', {
            tf: interval.toUpperCase(),
            studyId: body.report?.studyId ?? 'ok',
            ms: body.report?.elapsedMs ?? NO_DATA,
          }),
        );
        await Promise.all([catalog.refresh(), detail.refresh()]);
      }
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('factors.title')}
        lede={t('factors.lede')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex border border-line bg-surface" role="group" aria-label={t('factors.m1.timeframeAria')}>
              {(['1w', '1d', '4h'] as const).map(tf => (
                <button
                  key={tf}
                  type="button"
                  onClick={() => setInterval(tf)}
                  aria-pressed={interval === tf}
                  className={`px-2.5 py-1 text-[12px] font-medium transition-colors ${
                    interval === tf ? 'bg-tide text-white' : 'text-ink-3 hover:text-ink'
                  }`}
                >
                  {tf.toUpperCase()}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void runEvaluation(false)}
              disabled={interval === '1w' || evaluating || catalog.loading}
              className="sf-btn sf-btn-primary"
            >
              <Play className="w-3.5 h-3.5" aria-hidden="true" />
              <span>
                {evaluating
                  ? t('factors.m1.evaluatingBtn', { tf: interval.toUpperCase() })
                  : t('factors.m1.evaluateBtn', { tf: interval.toUpperCase() })}
              </span>
            </button>
            <button
              type="button"
              onClick={() => void runEvaluation(true)}
              disabled={interval === '1w' || evaluating || catalog.loading}
              className="sf-btn sf-btn-secondary"
            >
              <span>{t('multifactor.m1r.asyncJobBtn', { tf: interval.toUpperCase() })}</span>
            </button>
            <button type="button" onClick={refreshAll} disabled={catalog.loading} className="sf-btn sf-btn-secondary">
              <RefreshCw className={`w-3.5 h-3.5 ${catalog.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.research.reload')}</span>
            </button>
          </div>
        }
      >
        {catalog.error && <Notice tone="down">{t('factors.errorLine', { error: catalog.error })}</Notice>}
        {evalError && <Notice tone="down">{t('factors.m1.evalFailed', { error: evalError })}</Notice>}
        {evalMessage && <Notice>{evalMessage}</Notice>}
        {rt && (
          <Notice tone="warn">
            {t('factors.m1.runtimeModePrefix')}
            <Code>{rt.runtime_mode}</Code>
            {t('factors.m1.runtimeModeSuffix')}
            <strong>{rt.authoritative_kernel_attached ? t('factors.m1.attachedYes') : t('factors.m1.attachedNo')}</strong>
            {t('factors.m1.runtimeUniversePrefix')}
            {rt.universe_summary
              ? t('factors.m1.runtimeUniverseValue', {
                  total: rt.universe_summary.totalContracts,
                  active: rt.universe_summary.activeContracts,
                  delisted: rt.universe_summary.delistedContracts,
                })
              : NO_DATA}
            {t('factors.m1.runtimeHoldoutPrefix')}
            <Code>{rt.holdout_governance?.prospectiveHoldoutLock?.lockedFromUtc ?? '2026-12-01T00:00:00Z'}</Code>
          </Notice>
        )}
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
            note={data?.unlisted_factors.length ? t('factors.m1.u100ReadOnlyNote', { n: data.unlisted_factors.length }) : undefined}
          />
          <ReadoutItem
            label={t('factors.rail.universe')}
            value={rt?.universe_summary ? rt.universe_summary.totalContracts : pool?.status === 'OK' ? (pool.members?.length ?? NO_DATA) : NO_DATA}
            tone={rt?.universe_summary || pool?.status === 'OK' ? undefined : 'muted'}
            note={
              rt?.universe_summary
                ? t('factors.m1.universeActiveDelisted', {
                    active: rt.universe_summary.activeContracts,
                    delisted: rt.universe_summary.delistedContracts,
                  })
                : pool?.status === 'OK'
                  ? t('factors.rail.universeNote', { month: pool.month, members: pool.members?.length ?? null, planned: pool.planned_size })
                  : undefined
            }
          />
          <ReadoutItem
            label={t('factors.rail.panelEnd')}
            value={activePanel?.last ? isoDay(activePanel.last) : NO_DATA}
            tone={activePanel?.last ? undefined : 'muted'}
            note={
              activePanel
                ? t('factors.m1.panelMeta', {
                    tf: interval.toUpperCase(),
                    rows: activePanel.timestamps ?? NO_DATA,
                    built: isoMinute(data?.panels?.finished_utc),
                  })
                : undefined
            }
          />
          <ReadoutItem
            label={rt?.trial_accounting?.eigenvalueEffectiveDof ? t('multifactor.m1r.railNeff') : t('factors.rail.trials')}
            value={
              rt?.trial_accounting?.eigenvalueEffectiveDof
                ? num(rt.trial_accounting.eigenvalueEffectiveDof, 2)
                : data
                  ? data.trials_total
                  : NO_DATA
            }
            tone={data ? undefined : 'muted'}
            note={
              rt?.trial_accounting?.globalFamilyTestsCount
                ? t('multifactor.m1r.railNeffNote', {
                    tests: rt.trial_accounting.globalFamilyTestsCount,
                    alpha: rt.trial_accounting.fdrAlpha,
                  })
                : rt?.trial_accounting
                  ? t('factors.m1.trialsEffective', { alpha: rt.trial_accounting.fdrAlpha })
                  : t('factors.rail.trialsNote')
            }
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
      {data && !entry && entryId && (
        <div className="sf-empty">{t('factors.unknownEntry', { id: entryId })}</div>
      )}

      {data?.reversal_hypotheses && data.reversal_hypotheses.length > 0 && (
        <Panel title={t('multifactor.m1r.reversalTitle')} meta={t('multifactor.m1r.reversalMeta')} badge={<ExploratoryTag />}>
          <div className="sf-table-scroll">
            <table className="sf-table text-[12px]">
              <thead>
                <tr>
                  <th>{t('multifactor.m1r.reversalColId')}</th>
                  <th>{t('multifactor.m1r.reversalColSource')}</th>
                  <th className="num">{t('multifactor.m1r.reversalColIc')}</th>
                  <th className="num">{t('multifactor.m1r.reversalColPriceFund')}</th>
                  <th className="num">{t('multifactor.m1r.reversalColNet')}</th>
                  <th className="num">{t('multifactor.m1r.reversalColPhase')}</th>
                  <th>{t('multifactor.m1r.reversalColVerdict')}</th>
                </tr>
              </thead>
              <tbody>
                {data.reversal_hypotheses.map(rev => (
                  <tr key={rev.factorId}>
                    <td className="font-code font-medium text-ink">{rev.factorId}</td>
                    <td className="font-code text-ink-3">{rev.sourceFactorId ?? rev.name}</td>
                    <td className="num tabular-nums">
                      <span className={signClass(rev.signedRankIcMean)}>{signed(rev.signedRankIcMean, 4)}</span>
                      <span className="text-ink-4"> ({signed(rev.hacTStat, 2)})</span>
                    </td>
                    <td className="num tabular-nums whitespace-nowrap">
                      <span className={signClass(rev.priceSpreadBps)}>{signed(rev.priceSpreadBps, 1)}</span>
                      <span className="text-ink-4"> / </span>
                      <span className={signClass(rev.fundingSpreadBps)}>{signed(rev.fundingSpreadBps, 1)}</span>
                    </td>
                    <td className={`num tabular-nums font-semibold ${signClass(rev.netEconomicSpreadBps)}`}>
                      {signed(rev.netEconomicSpreadBps, 2)}
                    </td>
                    <td className="num tabular-nums text-ink-3">
                      {isNum(rev.phaseStats?.positiveNetPhaseShare)
                        ? `${Math.round(rev.phaseStats.positiveNetPhaseShare * 100)}%`
                        : NO_DATA}
                    </td>
                    <td>
                      <Tag tone={gateTone(rev.gateStatus)}>{rev.gateStatus}</Tag>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="pt-3 text-xs text-ink-3">{t('multifactor.m1r.reversalDivergenceNote')}</p>
        </Panel>
      )}

      {data?.m1_baseline_diff?.entries && data.m1_baseline_diff.entries.length > 0 && (
        <Panel title={t('multifactor.m1r.diffTitle')} meta={t('multifactor.m1r.diffMeta')}>
          <div className="sf-table-scroll">
            <table className="sf-table text-[12px]">
              <thead>
                <tr>
                  <th>{t('multifactor.m1r.diffColFactor')}</th>
                  <th className="num">{t('multifactor.m1r.diffColM1Net')}</th>
                  <th className="num">{t('multifactor.m1r.diffColM1rNet')}</th>
                  <th className="num">{t('multifactor.m1r.diffColDelta')}</th>
                  <th>{t('multifactor.m1r.diffColGate')}</th>
                </tr>
              </thead>
              <tbody>
                {data.m1_baseline_diff.entries.map(row => (
                  <tr key={row.factorId}>
                    <td className="font-code text-ink">{row.factorId}</td>
                    <td className={`num tabular-nums ${signClass(row.m1NetBps)}`}>{signed(row.m1NetBps, 2)}</td>
                    <td className={`num tabular-nums ${signClass(row.m1rNetBps)}`}>{signed(row.m1rNetBps, 2)}</td>
                    <td className={`num tabular-nums font-semibold ${signClass(row.deltaNetBps)}`}>{signed(row.deltaNetBps, 2)}</td>
                    <td className="font-code text-xs text-ink-3">
                      {row.m1Gate ?? NO_DATA} → <span className="text-ink font-medium">{row.m1rGate}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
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
