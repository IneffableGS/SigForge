import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useStrategyDetail, useStrategyTable } from '../hooks/useResearchObjects';
import { CHART } from '../theme/chartPalette';
import { apiFetch } from '../utils/api';
import { IndicatorCatalogPanel } from './indicators/IndicatorCatalogPanel';
import { IntradaySpecSection } from './runs/IntradaySpecSection';
import { ModelShowcasePanel } from './runs/ModelShowcasePanel';
import { StrategySpecSection } from './runs/StrategySpecSection';
import { SequenceModelsView } from './SequenceModelsView';
import {
  loadGuidedWorkflow,
  subscribeGuidedWorkflow,
  type GuidedWorkflowState,
} from '../utils/guidedWorkflow';
import {
  NO_DATA,
  isNum,
  isoMinute,
  num,
  pct,
  shortHash,
  signClass,
  signed,
  summaryMean,
  type StrategyDetail,
  type StrategyRow,
} from '../utils/researchObjects';
import {
  cumulativeSeries,
  groupRows,
  seriesRange,
  specEntries,
  strategyCounts,
  tierReadings,
  truncate,
} from '../utils/strategyViews';
import { Code, DecisionTag, Facts, SpecFields } from './ModelExperimentsView';
import { Legend, LineChart } from './market/charts';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Strategy construction and backtests (#/models/backtests[/<strategy>]): every declared strategy spec with its
// evidence and decision, and the selected strategy as spec -> data and constraints -> evidence. Read-only
// (GET /api/research/strategies[/{id}]). The tier of an in-scope strategy comes from the key-protected
// /api/experimental/{env}/strategies read; without the key the cell is "--". A missing value is "--".

const KINDS = ['weekly_book', 'event', 'model', 'exit_rule'];
const TIER_ENVS = ['mainnet', 'demo'] as const;
// Fields of a spec that the detail shows in their own place, not in the field list.
const SPEC_FIELDS_ELSEWHERE = ['decision_rule', 'stage', 'one_shot'];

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

const share = (v: unknown) => (isNum(v) ? `${(v * 100).toFixed(1)}%` : NO_DATA);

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

const LiteratureLinks: React.FC<{ ids: string[] }> = ({ ids }) =>
  ids.length ? (
    <span className="flex flex-wrap gap-x-3 gap-y-1">
      {ids.map(id => (
        <a key={id} href="#/research/literature" className="font-code text-[13px] text-tide hover:underline">{id}</a>
      ))}
    </span>
  ) : (
    <span>{NO_DATA}</span>
  );

const FactorLinks: React.FC<{ ids: string[] }> = ({ ids }) => (
  <span className="flex flex-wrap gap-x-3 gap-y-1">
    {ids.map(id => (
      <a key={id} href="#/research/factors" className="font-code text-[13px] text-tide hover:underline">{id}</a>
    ))}
  </span>
);

// --- the strategy table --------------------------------------------------------------------------------

const StrategyTableRow: React.FC<{
  row: StrategyRow;
  current: boolean;
  tiers: { views: TierViews; done: boolean };
  onSelect: (id: string) => void;
}> = ({ row, current, tiers, onSelect }) => {
  const { t } = useI18n();
  const ev = row.evidence;
  const h = ev?.headline ?? null;
  const readings = tierReadings(row.scope, tiers.views);
  const isUnit = !!row.unit_id;
  const kindLabel = KINDS.includes(row.kind) ? t(`backtests.kind.${row.kind}` as MessageKey) : row.kind;
  const select = () => {
    if (!isUnit) onSelect(row.strategy_id);
  };
  return (
    <tr data-current={current ? '' : undefined} onClick={select} className={isUnit ? undefined : 'cursor-pointer'}>
      <td className="min-w-[12rem]">
        {isUnit ? (
          <>
            <span className="font-code text-[13px] font-semibold text-ink">{row.unit_id}</span>
            <div className="text-[12px] text-ink-4">{t('backtests.table.unitRow', { id: row.unit_id ?? NO_DATA })}</div>
            <Go to="#/research/validation" className="text-[12px]">{t('backtests.table.unitLink')}</Go>
          </>
        ) : (
          <>
            <button type="button" onClick={select} className="font-code text-[13px] font-semibold text-ink text-left">
              {row.strategy_id}
            </button>
            <div className="text-[12px] text-ink-4 [overflow-wrap:anywhere]">{row.name ?? NO_DATA}</div>
          </>
        )}
      </td>
      <td className="text-[13px] text-ink-3 whitespace-nowrap">{kindLabel}</td>
      <td className="text-[13px] text-ink-3 max-w-[16rem]">
        {row.factor_ids.length ? (
          <FactorLinks ids={row.factor_ids} />
        ) : row.signal ? (
          <span title={row.signal}>{truncate(row.signal, 60)}</span>
        ) : (
          NO_DATA
        )}
      </td>
      <td className="whitespace-nowrap">
        {ev?.nature === 'exploratory' ? (
          <Tag tone="sim" title={t('common.research.exploratory')}>{t('backtests.nature.exploratory')}</Tag>
        ) : ev?.nature === 'holdout' ? (
          <Tag>{t('backtests.nature.holdout')}</Tag>
        ) : (
          NO_DATA
        )}
      </td>
      <td className="num whitespace-nowrap">
        {ev?.sample
          ? t(ev.sample.unit === 'event' ? 'backtests.table.sampleEvents' : 'backtests.table.sampleWeeks', { n: ev.sample.n })
          : NO_DATA}
      </td>
      <td className={`num ${signClass(h?.mean)}`}>{pct(h?.mean)}</td>
      <td className={`num ${signClass(h?.mean_2x_cost)}`}>{pct(h?.mean_2x_cost)}</td>
      <td className="num">{num(h?.sharpe_annualized, 2)}</td>
      <td className="num">{num(h?.p_positive_2x_cost, 3)}</td>
      <td className="whitespace-nowrap">
        <DecisionTag decision={ev?.decision ?? null} prefix="backtests" />
        {ev?.spec_matches === false && <Tag tone="warn" className="ml-1.5">{t('common.research.specMismatch')}</Tag>}
      </td>
      <td className="text-[13px] whitespace-nowrap">
        {row.scope ? (
          <>
            <span className="font-semibold text-ink">{row.scope.sleeve_id}</span>
            <div className="text-[12px] text-ink-4">{row.scope.environments.join(' / ')}</div>
          </>
        ) : (
          NO_DATA
        )}
      </td>
      <td className="text-[13px] whitespace-nowrap">
        {readings.length
          ? readings.map(r => (
              <div key={r.env}>
                {t('backtests.table.tierEnv', { env: r.env, tier: r.tier === null ? NO_DATA : t('backtests.table.tier', { n: r.tier }) })}
              </div>
            ))
          : NO_DATA}
      </td>
    </tr>
  );
};

// --- the selected strategy ------------------------------------------------------------------------------

const SeriesChart: React.FC<{ detail: StrategyDetail }> = ({ detail }) => {
  const { t } = useI18n();
  const s = detail.series;
  if (!s) {
    return <p className="sf-notice !text-[13px]">{t(detail.kind === 'event' ? 'backtests.detail.noSeriesEvent' : 'backtests.detail.noSeries')}</p>;
  }
  const series = cumulativeSeries(s.points, s.value_unit);
  if (!series.net.length) return <p className="sf-notice !text-[13px]">{t('backtests.detail.noSeries')}</p>;
  const unit = s.value_unit === 'usdt' ? t('backtests.detail.unitUsdt') : t('backtests.detail.unitReturn');
  const title = t('backtests.detail.chartTitle', { unit, trial: s.trial ? `· ${s.trial}` : '' });
  const items = [
    { key: 'net', label: series.net2x ? t('backtests.detail.line1x') : t('backtests.detail.lineNet'), color: CHART.ma50, points: series.net },
    ...(series.net2x ? [{ key: 'net2x', label: t('backtests.detail.line2x'), color: CHART.ma20, points: series.net2x }] : []),
  ];
  return (
    <div className="space-y-2">
      <p className="sf-subhead">{title}</p>
      <LineChart
        series={items}
        height={220}
        yFormat={v => (s.value_unit === 'usdt' ? v.toFixed(0) : `${v.toFixed(0)}%`)}
        xFormat={ts => new Date(ts).toISOString().slice(0, 10)}
        ariaLabel={title}
      />
      {items.length > 1 && <Legend items={items.map(i => ({ label: i.label, color: i.color, kind: 'line' as const }))} />}
      <p className="text-[12px] text-ink-4">{series.net2x ? t('backtests.detail.chartCaption') : t('backtests.detail.chartCaptionOne')}</p>
    </div>
  );
};

const GroupTable: React.FC<{ title: string; group: unknown }> = ({ title, group }) => {
  const { t } = useI18n();
  const rows = groupRows(group);
  if (!rows.length) return null;
  return (
    <div className="space-y-1.5 min-w-0">
      <p className="sf-subhead">{title}</p>
      <div className="sf-table-scroll">
        <table className="sf-table">
          <thead>
            <tr>
              <th>{t('backtests.detail.events.group')}</th>
              <th className="num">{t('backtests.detail.events.n')}</th>
              <th className="num">{t('backtests.detail.events.mean2x')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.key}>
                <td className="font-code text-[13px]">{r.key}</td>
                <td className="num">{r.n ?? NO_DATA}</td>
                <td className={`num ${signClass(r.mean)}`}>{pct(r.mean)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

const stringField = (fields: Record<string, unknown>, key: string): string | null => {
  const v = fields[key];
  return typeof v === 'string' ? v : null;
};

const DetailPanel: React.FC<{ d: StrategyDetail }> = ({ d }) => {
  const { t } = useI18n();
  const ev = d.evidence;
  const fields = d.spec_fields ?? {};

  if (d.kind === 'model') {
    const scopeNote = d.scope
      ? t('backtests.detail.scopeItem', { id: d.scope.sleeve_id, envs: d.scope.environments.join(' / ') })
      : t('backtests.detail.notInScope');
    return (
      <ModelShowcasePanel
        data={{
          strategy_id: d.strategy_id,
          name: d.name,
          spec: d.spec,
          spec_sha256: d.spec_sha256,
          evaluated_at: ev?.evaluated_at ?? null,
          nature: ev?.nature ?? null,
          spec_matches: ev?.spec_matches ?? null,
          decision: ev?.decision ?? null,
          decision_rule: ev?.decision_rule ?? stringField(fields, 'decision_rule'),
          chosen_trial: ev?.chosen_trial ?? null,
          literature: d.literature,
          feature_factor_ids: d.factor_ids,
          samples: ev?.sample ? { weeks_with_rows: ev.sample.n, mean_symbols: null, oos_weeks: ev.sample.n, rows: null } : undefined,
          specFields: fields,
          trials: d.trials.map(tr => ({
            ...tr,
            correlation: null,
            importance_gain: null,
            retrainings: null,
            value_unit: d.series?.value_unit ?? 'return',
            series: d.series?.trial === tr.trial ? d.series.points : [],
          })),
          fallbackSeries: d.series,
          scopeNote,
        }}
      />
    );
  }

  const h = ev?.headline ?? null;
  const holdout = fields.holdout && typeof fields.holdout === 'object' ? (fields.holdout as Record<string, unknown>) : null;
  const range = seriesRange(d.series?.points);
  const holdoutRange =
    holdout && typeof holdout.start === 'string' && typeof holdout.end === 'string' ? { first: holdout.start, last: holdout.end } : null;
  const shownRange = holdoutRange ?? range;
  const specList = specEntries(Object.fromEntries(Object.entries(fields).filter(([k]) => !SPEC_FIELDS_ELSEWHERE.includes(k))));
  const rule = ev?.decision_rule ?? stringField(fields, 'decision_rule');
  const expectation = d.expectation ? specEntries(d.expectation) : [];
  const events = d.events;

  return (
    <Panel
      title={`${d.strategy_id}${d.name ? ` · ${d.name}` : ''}`}
      meta={t('backtests.detail.meta', { spec: d.spec ?? NO_DATA, hash: shortHash(d.spec_sha256), at: isoMinute(ev?.evaluated_at) })}
      badge={
        <span className="flex flex-wrap items-center gap-2">
          {ev?.nature === 'exploratory' && <Tag tone="sim">{t('common.research.exploratory')}</Tag>}
          {ev?.spec_matches === false && <Tag tone="warn">{t('common.research.specMismatch')}</Tag>}
        </span>
      }
    >
      <div className="grid grid-cols-1 gap-x-8 gap-y-7 lg:grid-cols-3">
        <Section title={t('backtests.detail.input')}>
          <Facts
            rows={[
              [t('backtests.detail.signal'), d.signal ? <span key="s" className="[overflow-wrap:anywhere]">{d.signal}</span> : NO_DATA],
              ...(d.factor_ids.length ? ([[t('backtests.detail.factors'), <FactorLinks key="f" ids={d.factor_ids} />]] as [React.ReactNode, React.ReactNode][]) : []),
              [t('backtests.detail.literature'), <LiteratureLinks key="l" ids={d.literature} />],
              [
                t('backtests.detail.spec'),
                d.spec ? (
                  <span key="p">
                    <Code>{d.spec}</Code> <span className="text-ink-4">{shortHash(d.spec_sha256)}</span>
                  </span>
                ) : (
                  NO_DATA
                ),
              ],
              [t('backtests.detail.rule'), rule ? <Code key="r">{rule}</Code> : NO_DATA],
            ]}
          />
          <p className="sf-subhead">{t('backtests.detail.fields')}</p>
          <SpecFields entries={specList} />
        </Section>

        <Section title={t('backtests.detail.process')}>
          <Facts
            rows={[
              [
                t('backtests.detail.nature'),
                ev?.nature ? t(`backtests.nature.${ev.nature}` as MessageKey) : NO_DATA,
              ],
              [t('backtests.detail.stage'), stringField(fields, 'stage') ?? NO_DATA],
              [
                t('backtests.detail.range'),
                shownRange ? t('backtests.detail.rangeTo', { from: shownRange.first, to: shownRange.last }) : NO_DATA,
              ],
              [t('backtests.detail.oneShot'), stringField(fields, 'one_shot') ?? NO_DATA],
              [t('backtests.detail.evaluated'), ev ? `${isoMinute(ev.evaluated_at)} UTC` : NO_DATA],
            ]}
          />
          {expectation.length > 0 && (
            <>
              <p className="sf-subhead">{t('backtests.detail.expectation')}</p>
              <SpecFields entries={expectation} />
            </>
          )}
        </Section>

        <Section title={t('backtests.detail.output')}>
          <Facts
            rows={[
              [t('backtests.detail.mean'), <span key="m" className={signClass(h?.mean)}>{pct(h?.mean)}</span>],
              [t('backtests.detail.mean2x'), <span key="m2" className={signClass(h?.mean_2x_cost)}>{pct(h?.mean_2x_cost)}</span>],
              [t('backtests.detail.sharpe'), num(h?.sharpe_annualized, 2)],
              [t('backtests.detail.p'), num(h?.p_positive_2x_cost, 3)],
              ...(h?.trial ? ([[t('backtests.detail.headlineTrial'), <Code key="t">{h.trial}</Code>]] as [React.ReactNode, React.ReactNode][]) : []),
              [
                t('backtests.detail.decision'),
                <span key="d" className="flex flex-wrap items-center gap-2">
                  <DecisionTag decision={ev?.decision ?? null} prefix="backtests" />
                  {ev?.decision && <Code>{ev.decision}</Code>}
                </span>,
              ],
              ...(d.confirmatory
                ? ([[
                    t('backtests.detail.confirmatory'),
                    t('backtests.detail.confirmatoryItem', { verdict: d.confirmatory.verdict ?? NO_DATA, at: d.confirmatory.evaluated ?? NO_DATA }),
                  ]] as [React.ReactNode, React.ReactNode][])
                : []),
              [
                t('backtests.detail.scope'),
                d.scope ? (
                  <span key="sc" className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span>{t('backtests.detail.scopeItem', { id: d.scope.sleeve_id, envs: d.scope.environments.join(' / ') })}</span>
                    <Go to="#/models/strategies">{t('backtests.detail.scopeLink')}</Go>
                  </span>
                ) : (
                  t('backtests.detail.notInScope')
                ),
              ],
            ]}
          />
        </Section>
      </div>

      <div className="mt-7 pt-6 border-t border-line space-y-6">
        <SeriesChart detail={d} />

        {events && (
          <div className="space-y-3">
            <h4 className="sf-subhead">{t('backtests.detail.events.title')}</h4>
            <Facts
              rows={[
                [t('backtests.detail.events.funding'), share(events.funding_coverage)],
                [t('backtests.detail.events.hit'), share(events.hit_rate_2x_cost)],
              ]}
            />
            <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-2">
              <GroupTable title={t('backtests.detail.events.byYear')} group={events.by_year} />
              <GroupTable title={t('backtests.detail.events.byKind')} group={events.by_kind} />
            </div>
          </div>
        )}

        {d.trials.length > 0 && (
          <div className="space-y-2">
            <h4 className="sf-subhead">{t('backtests.detail.trials')}</h4>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('backtests.detail.col.trial')}</th>
                    <th>{t('backtests.detail.col.model')}</th>
                    <th className="num">{t('backtests.detail.col.weeks')}</th>
                    <th className="num">{t('backtests.detail.col.rankIc')}</th>
                    <th className="num">{t('backtests.detail.col.mean')}</th>
                    <th className="num">{t('backtests.detail.col.mean2x')}</th>
                    <th className="num">{t('backtests.detail.col.sharpe')}</th>
                    <th className="num">{t('backtests.detail.col.p')}</th>
                  </tr>
                </thead>
                <tbody>
                  {d.trials.map(tr => {
                    const mean = summaryMean(tr.summary);
                    return (
                      <tr key={tr.trial}>
                        <td className="font-code text-[13px] font-semibold whitespace-nowrap">{tr.trial}</td>
                        <td className="text-[13px] text-ink-3 max-w-[16rem]" title={tr.model ?? undefined}>{tr.model ? truncate(tr.model, 48) : NO_DATA}</td>
                        <td className="num">{isNum(tr.summary?.weeks) ? tr.summary?.weeks : NO_DATA}</td>
                        <td className="num">{signed(tr.rank_ic_mean, 3)}</td>
                        <td className={`num ${signClass(mean)}`}>{pct(mean)}</td>
                        <td className={`num ${signClass(tr.summary?.mean_weekly_2x_cost)}`}>{pct(tr.summary?.mean_weekly_2x_cost)}</td>
                        <td className="num">{num(tr.summary?.sharpe_annualized, 2)}</td>
                        <td className="num">{num(tr.summary?.p_positive_2x_cost, 3)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {d.variants.length > 0 && (
          <div className="space-y-2">
            <h4 className="sf-subhead">{t('backtests.detail.variants')}</h4>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('backtests.detail.col.variant')}</th>
                    <th className="num">{t('backtests.detail.col.weeks')}</th>
                    <th className="num">{t('backtests.detail.col.meanUsdt')}</th>
                    <th className="num">{t('backtests.detail.col.meanReturn')}</th>
                    <th className="num">{t('backtests.detail.col.sharpe')}</th>
                  </tr>
                </thead>
                <tbody>
                  {d.variants.map(v => (
                    <tr key={v.variant}>
                      <td className="font-code text-[13px] font-semibold whitespace-nowrap">{v.variant}</td>
                      <td className="num">{isNum(v.summary?.weeks) ? v.summary?.weeks : NO_DATA}</td>
                      <td className={`num ${signClass(v.summary?.mean_weekly_usdt)}`}>{signed(v.summary?.mean_weekly_usdt, 2)}</td>
                      <td className={`num ${signClass(summaryMean(v.summary))}`}>{pct(summaryMean(v.summary))}</td>
                      <td className="num">{num(v.summary?.sharpe_annualized, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
};

// --- page ------------------------------------------------------------------------------------------------

export const StrategyResearchView: React.FC<{ strategyId: string | null; onSelect: (strategyId: string | null) => void }> = ({
  strategyId,
  onSelect,
}) => {
  const { t } = useI18n();
  const table = useStrategyTable();
  const detail = useStrategyDetail(strategyId);
  const tiers = useTierViews();
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const [workbenchTab, setWorkbenchTab] = useState<'intraday' | 'weekly' | 'sequence'>(() =>
    guided?.target === 'strategy_spec' ? 'weekly' : 'intraday',
  );
  useEffect(() => {
    if (guided?.target === 'strategy_spec') setWorkbenchTab('weekly');
    else if (guided?.target === 'intraday_spec') setWorkbenchTab('intraday');
  }, [guided]);
  const [legacyOpen, setLegacyOpen] = useState(() => strategyId !== null);
  useEffect(() => {
    if (strategyId !== null) setLegacyOpen(true);
  }, [strategyId]);
  const rows = (table.data?.strategies ?? []).filter(r => r.strategy_id !== 'S1-DYNEXIT');
  const counts = table.data ? strategyCounts(rows) : null;
  const anyTierMissing = tiers.done && TIER_ENVS.some(env => !tiers.views[env]);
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
    void detail.refresh();
  };
  const loading = table.loading || detail.loading;
  const detailNotFound = strategyId !== null && detail.error === 'HTTP 404';
  const workbenchTabs = (
    <div className="flex flex-wrap gap-1.5" role="tablist" aria-label={t('backtests.workbench.tabsLabel')}>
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
    </div>
  );

  return (
    <div className="space-y-7">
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
          <ReadoutItem label={t('backtests.rail.notEntered')} value={counts ? counts.notEntered : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.notEnteredNote')} />
          <ReadoutItem label={t('backtests.rail.exits')} value={counts ? counts.exitRules : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.exitsNote')} />
          <ReadoutItem label={t('backtests.rail.inScope')} value={counts ? counts.inScope : NO_DATA} tone={counts ? undefined : 'muted'} note={t('backtests.rail.inScopeNote')} />
        </Readout>
      </ScreenHead>

      {workbenchTab === 'intraday' ? (
        <IntradaySpecSection guided={guided} liveStrategyIds={liveStrategyIds} panelActions={workbenchTabs} />
      ) : (
        <Panel
          title={workbenchTab === 'sequence' ? t('sequence.title') : t('specs.section.title')}
          meta={workbenchTab === 'sequence' ? t('sequence.lede') : t('specs.section.meta')}
          badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
          actions={workbenchTabs}
          className="min-w-0"
        >
          {workbenchTab === 'sequence' ? (
            <SequenceModelsView embedded />
          ) : (
            <StrategySpecSection embedded guided={guided} liveStrategyIds={liveStrategyIds} />
          )}
        </Panel>
      )}

      <IndicatorCatalogPanel />

      <Panel
        title={t('backtests.table.title')}
        meta={t('backtests.table.drawerHint')}
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setLegacyOpen(v => !v)}>
            {legacyOpen ? t('backtests.table.drawerClose') : t('backtests.table.drawerOpen', { n: rows.length })}
          </button>
        }
      >
        {legacyOpen && (
          <div className="space-y-5">
            {table.data && rows.length === 0 ? (
              <p className="sf-empty text-left">{t('backtests.table.empty')}</p>
            ) : (
              <div className="sf-table-scroll">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('backtests.table.col.strategy')}</th>
                      <th>{t('backtests.table.col.kind')}</th>
                      <th>{t('backtests.table.col.signal')}</th>
                      <th>{t('backtests.table.col.nature')}</th>
                      <th className="num">{t('backtests.table.col.sample')}</th>
                      <th className="num">{t('backtests.table.col.mean')}</th>
                      <th className="num">{t('backtests.table.col.mean2x')}</th>
                      <th className="num">{t('backtests.table.col.sharpe')}</th>
                      <th className="num">{t('backtests.table.col.p')}</th>
                      <th>{t('backtests.table.col.decision')}</th>
                      <th>{t('backtests.table.col.scope')}</th>
                      <th>{t('backtests.table.col.tier')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(row => (
                      <StrategyTableRow key={row.strategy_id} row={row} current={row.strategy_id === strategyId} tiers={tiers} onSelect={id => onSelect(id)} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {anyTierMissing && <p className="mt-3 text-[13px] text-ink-4">{t('backtests.table.tierNeedsKey')}</p>}
            <p className="mt-3 text-[13px] text-ink-4">{t('backtests.table.caption')}</p>

            {strategyId === null && table.data && (
              <p className="text-[14px] text-ink-3">{t('backtests.pick')}</p>
            )}
            {strategyId !== null && detailNotFound && (
              <p className="text-[14px] text-ink-3">{t('backtests.notDeclared', { id: strategyId })}</p>
            )}
            {strategyId !== null && !detailNotFound && detail.error && (
              <Notice tone="down">{t('backtests.errorLine', { error: detail.error })}</Notice>
            )}
            {strategyId !== null && detail.loading && !detail.data && <p className="text-[14px] text-ink-3">{t('common.research.reading')}</p>}
            {strategyId !== null && detail.data && detail.data.strategy_id === strategyId && <DetailPanel d={detail.data} />}
          </div>
        )}
      </Panel>
    </div>
  );
};
