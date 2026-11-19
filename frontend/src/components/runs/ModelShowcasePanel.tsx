import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Layers, TrendingUp } from 'lucide-react';

import { useI18n, type MessageKey } from '../../i18n';
import { CHART } from '../../theme/chartPalette';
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
  type ModelTrial,
  type SeriesPoint,
  type Summary,
} from '../../utils/researchObjects';
import {
  cumulativeSeries,
  importanceBars,
  retrainSummary,
  specEntries,
} from '../../utils/strategyViews';
import { Legend, LineChart } from '../market/charts';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';

const DECISION_KINDS = ['entered', 'notEntered', 'adopted', 'notAdopted', 'kept', 'other'];

export interface ParsedModelConfig {
  family: string;
  params: { key: string; val: string }[];
}

/** Turn e.g. `lightgbm.LGBMRegressor(n_estimators=300, max_depth=3, ...)` into compact chips. */
export function parseModelConfig(raw: string | null | undefined): ParsedModelConfig {
  if (!raw) return { family: NO_DATA, params: [] };
  const idx = raw.indexOf('(');
  if (idx === -1) return { family: raw.split('.').pop() ?? raw, params: [] };
  const fullName = raw.slice(0, idx).trim();
  const family = fullName.includes('LGBM')
    ? 'LightGBM'
    : fullName.includes('Ridge')
    ? 'Ridge'
    : fullName.split('.').pop() ?? fullName;
  const inner = raw.slice(idx + 1, raw.endsWith(')') ? -1 : undefined);
  const skip = new Set(['random_state', 'n_jobs', 'verbose']);
  const shortKey: Record<string, string> = {
    n_estimators: 'trees',
    learning_rate: 'lr',
    max_depth: 'depth',
    num_leaves: 'leaves',
    min_child_samples: 'min_child',
    colsample_bytree: 'colsample',
  };
  const params: { key: string; val: string }[] = [];
  for (const part of inner.split(',')) {
    const eq = part.indexOf('=');
    if (eq === -1) continue;
    const k = part.slice(0, eq).trim();
    const v = part.slice(eq + 1).trim();
    if (!k || !v || skip.has(k)) continue;
    params.push({ key: shortKey[k] ?? k, val: v });
  }
  return { family, params };
}

const ModelDecisionTag: React.FC<{ decision: string | null }> = ({ decision }) => {
  const { t } = useI18n();
  const kind = decisionKind(decision);
  if (!kind) return <span className="text-ink-4">{NO_DATA}</span>;
  const key = (DECISION_KINDS.includes(kind) ? kind : 'other') as string;
  return <Tag tone={decisionTone(kind)}>{t(`experiments.decision.${key}` as MessageKey)}</Tag>;
};

export interface ModelShowcaseData {
  strategy_id: string;
  name: string | null;
  spec: string | null;
  spec_sha256: string | null;
  evaluated_at: string | null;
  nature: 'holdout' | 'exploratory' | null;
  spec_matches: boolean | null;
  decision: string | null;
  decision_rule: string | null;
  chosen_trial: string | null;
  literature: string[];
  feature_factor_ids: string[];
  samples?: { weeks_with_rows: number | null; mean_symbols: number | null; oos_weeks: number | null; rows: number | null };
  specFields: Record<string, unknown>;
  trials: {
    trial: string;
    model: string | null;
    role: string | null;
    summary: Summary | null;
    rank_ic_mean: number | null;
    rank_ic_weeks: number | null;
    per_year_net: Record<string, { weeks?: number; mean?: number }> | null;
    correlation?: Record<string, { weeks?: number; correlation?: number }> | null;
    importance_gain?: Record<string, number> | null;
    retrainings?: { retrained_on?: string; training_weeks?: number; training_rows?: number }[] | null;
    value_unit?: 'return' | 'usdt';
    series?: SeriesPoint[];
  }[];
  fallbackSeries?: { value_unit: 'return' | 'usdt'; trial: string | null; points: SeriesPoint[] } | null;
  scopeNote?: string | null;
}

export function showcaseFromExperiment(exp: ModelExperiment): ModelShowcaseData {
  return {
    strategy_id: exp.strategy_id,
    name: exp.name,
    spec: exp.spec,
    spec_sha256: exp.spec_sha256,
    evaluated_at: exp.evaluated_at,
    nature: exp.nature,
    spec_matches: exp.spec_matches,
    decision: exp.decision,
    decision_rule: exp.decision_rule,
    chosen_trial: exp.chosen_trial,
    literature: exp.literature,
    feature_factor_ids: exp.feature_factor_ids,
    samples: exp.samples,
    specFields: exp.dataset,
    trials: exp.trials,
  };
}

export const ModelShowcasePanel: React.FC<{ data: ModelShowcaseData }> = ({ data }) => {
  const { t } = useI18n();
  const initial = data.trials.find(x => x.trial === data.chosen_trial)?.trial ?? data.trials[0]?.trial ?? null;
  const [picked, setPicked] = useState<string | null>(initial);
  const [rawOpen, setRawOpen] = useState(false);

  const activeTrial = data.trials.find(x => x.trial === picked) ?? data.trials[0] ?? null;
  const headlineTrial = data.trials.find(x => x.trial === data.chosen_trial) ?? activeTrial;
  const hSummary = headlineTrial?.summary ?? null;
  const hMean1x = summaryMean(hSummary);
  const hMean2x = hSummary?.mean_weekly_2x_cost ?? null;
  const drag = isNum(hMean1x) && isNum(hMean2x) ? hMean2x - hMean1x : null;

  const wf = (data.specFields.walk_forward as Record<string, unknown> | undefined) ?? undefined;
  const featObj = (data.specFields.features as Record<string, unknown> | undefined) ?? undefined;
  const bookObj = ((data.specFields.book ?? data.specFields.book_spec) as Record<string, unknown> | undefined) ?? undefined;
  const closesFeats = featObj?.from_closes && typeof featObj.from_closes === 'object' ? Object.keys(featObj.from_closes as object) : [];
  const fundingFeats = Array.isArray(featObj?.funding) ? (featObj.funding as string[]) : [];
  const panelFeats = Array.isArray(featObj?.panel) ? (featObj.panel as string[]) : [];
  const allFeats = Array.from(new Set([...data.feature_factor_ids, ...panelFeats, ...fundingFeats, ...closesFeats]));

  const seriesPoints = activeTrial?.series?.length ? activeTrial.series : data.fallbackSeries?.points ?? [];
  const seriesUnit = activeTrial?.series?.length ? (activeTrial.value_unit ?? 'return') : (data.fallbackSeries?.value_unit ?? 'return');
  const cumSeries = cumulativeSeries(seriesPoints, seriesUnit);
  const chartItems = [
    { key: 'net', label: cumSeries.net2x ? t('experiments.experiment.line1x') : t('experiments.experiment.lineNet'), color: CHART.ma50, points: cumSeries.net },
    ...(cumSeries.net2x ? [{ key: 'net2x', label: t('experiments.experiment.line2x'), color: CHART.ma20, points: cumSeries.net2x }] : []),
  ];

  const bars = activeTrial?.importance_gain ? importanceBars(activeTrial.importance_gain) : [];
  const retrain = activeTrial?.retrainings ? retrainSummary(activeTrial.retrainings) : null;
  const corr = activeTrial?.correlation ? Object.entries(activeTrial.correlation) : [];
  const perYearEntries = activeTrial?.per_year_net ? Object.entries(activeTrial.per_year_net) : [];
  const rawSpecList = specEntries(data.specFields);

  return (
    <Panel
      title={`${data.strategy_id}${data.name ? ` · ${data.name}` : ''}`}
      meta={t('experiments.experiment.meta', {
        spec: data.spec ?? NO_DATA,
        hash: shortHash(data.spec_sha256),
        at: isoMinute(data.evaluated_at),
      })}
      badge={
        <div className="flex flex-wrap items-center gap-2">
          <ModelDecisionTag decision={data.decision} />
          {data.nature === 'exploratory' && <Tag tone="sim">{t('common.research.exploratory')}</Tag>}
          {data.nature === 'holdout' && <Tag>{t('experiments.nature.holdout')}</Tag>}
          {data.spec_matches === false && <Tag tone="warn">{t('common.research.specMismatch')}</Tag>}
        </div>
      }
    >
      <div className="space-y-6">
        {/* 1. Headline KPI Strip */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="border border-line bg-inset/50 p-3.5 space-y-1">
            <div className="flex items-center justify-between text-[12px] text-ink-4">
              <span>{t('experiments.showcase.kpiSharpe')}</span>
              <TrendingUp className="w-3.5 h-3.5 text-tide" aria-hidden="true" />
            </div>
            <div className="text-[24px] font-semibold tabular-nums text-ink leading-tight">
              {num(hSummary?.sharpe_annualized, 2)}
            </div>
            <div className="text-[12px] text-ink-3 font-code">
              {t('experiments.showcase.kpiSharpeNote', {
                trial: headlineTrial?.trial ?? NO_DATA,
                ic: signed(headlineTrial?.rank_ic_mean, 3),
              })}
            </div>
          </div>

          <div className="border border-line bg-inset/50 p-3.5 space-y-1">
            <div className="text-[12px] text-ink-4">{t('experiments.showcase.kpiMean1x')}</div>
            <div className="flex items-baseline gap-2.5">
              <span className={`text-[24px] font-semibold tabular-nums leading-tight ${signClass(hMean1x)}`}>{pct(hMean1x)}</span>
              <span className="text-[12px] text-ink-4">→ 2x:</span>
              <span className={`text-[15px] font-semibold tabular-nums ${signClass(hMean2x)}`}>{pct(hMean2x)}</span>
            </div>
            <div className="text-[12px] text-ink-3">
              {t('experiments.showcase.kpiCostDrag', {
                drag: pct(drag),
                turn: num(hSummary?.mean_turnover, 2),
              })}
            </div>
          </div>

          <div className="border border-line bg-inset/50 p-3.5 space-y-1">
            <div className="text-[12px] text-ink-4">{t('experiments.showcase.kpiPval')}</div>
            <div className="text-[24px] font-semibold tabular-nums text-ink leading-tight">
              {num(hSummary?.p_positive_2x_cost, 3)}
            </div>
            <div className="text-[12px] text-ink-3">{t('experiments.showcase.kpiPvalGate')}</div>
          </div>

          <div className="border border-line bg-inset/50 p-3.5 space-y-1">
            <div className="text-[12px] text-ink-4">{t('experiments.showcase.kpiSample')}</div>
            <div className="flex items-center gap-2 pt-0.5">
              <ModelDecisionTag decision={data.decision} />
              {data.decision && <code className="font-code text-[12px] text-ink-3">{data.decision}</code>}
            </div>
            <div className="text-[12px] text-ink-3 pt-0.5">
              {t('experiments.showcase.kpiSampleSub', {
                weeks: isNum(data.samples?.oos_weeks)
                  ? data.samples.oos_weeks
                  : isNum(hSummary?.weeks)
                  ? hSummary.weeks
                  : NO_DATA,
                syms: isNum(data.samples?.mean_symbols) ? num(data.samples.mean_symbols, 1) : NO_DATA,
              })}
            </div>
          </div>
        </div>

        {/* 2. Architecture & Features Blueprint */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="border border-line p-4 space-y-3.5 bg-surface/60">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-tide" aria-hidden="true" />
                <h4 className="sf-subhead m-0">{t('experiments.showcase.blueprintTitle')}</h4>
              </div>
              <span className="text-[12px] text-ink-4">{t('experiments.showcase.featuresCount', { n: allFeats.length })}</span>
            </div>

            {wf && (
              <div className="grid grid-cols-3 gap-2 border border-line bg-inset/60 p-2.5 text-[12px]">
                <div>
                  <div className="text-ink-4">{t('experiments.showcase.trainFrom')}</div>
                  <div className="font-code text-ink font-medium mt-0.5">{String(wf.first_training_week ?? NO_DATA)}</div>
                </div>
                <div>
                  <div className="text-ink-4">{t('experiments.showcase.oosWindow')}</div>
                  <div className="font-code text-ink font-medium mt-0.5">
                    {`${String(wf.oos_start ?? NO_DATA)} → ${String(wf.oos_end ?? NO_DATA)}`}
                  </div>
                </div>
                <div>
                  <div className="text-ink-4">{t('experiments.showcase.retrainCadence')}</div>
                  <div className="text-ink font-medium mt-0.5">
                    {t('experiments.showcase.retrainEvery', { n: isNum(wf.retrain_every_weeks) ? wf.retrain_every_weeks : NO_DATA })}
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <div className="text-[12px] font-medium text-ink-3">{t('experiments.showcase.featuresLabel')}</div>
              <div className="flex flex-wrap gap-1.5">
                {allFeats.map(id => (
                  <a
                    key={id}
                    href="#/research/factors"
                    className="inline-flex items-center px-2 py-0.5 border border-line bg-inset font-code text-[12px] text-tide hover:border-tide transition-colors"
                  >
                    {id}
                  </a>
                ))}
              </div>
              <p className="text-[12px] text-ink-4 m-0">{t('experiments.showcase.featureTransform')}</p>
            </div>
          </div>

          <div className="border border-line p-4 space-y-3 bg-surface/60">
            <h4 className="sf-subhead m-0">{t('experiments.showcase.bookLabel')}</h4>
            {bookObj && (
              <div className="text-[12px] leading-relaxed text-ink-2 space-y-1.5">
                {typeof bookObj.rule === 'string' && <p className="m-0 text-ink-3">{bookObj.rule}</p>}
                <div className="flex flex-wrap gap-2 pt-0.5">
                  {typeof bookObj.rebalance === 'string' && <Tag>{bookObj.rebalance}</Tag>}
                  {bookObj.cost_bps_per_side != null && <Tag>{`${String(bookObj.cost_bps_per_side)} bps / side`}</Tag>}
                  {typeof bookObj.why_10 === 'string' && <Tag tone="tide">Top 10 / Bot 10</Tag>}
                </div>
              </div>
            )}
            <div className="border-t border-line pt-2.5 space-y-1">
              <div className="text-[12px] font-medium text-ink-3">{t('experiments.showcase.ruleLabel')}</div>
              <p className="font-code text-[12px] text-ink-2 [overflow-wrap:anywhere] m-0">
                {data.decision_rule ?? NO_DATA}
              </p>
            </div>
            {(data.literature.length > 0 || data.scopeNote) && (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-2 text-[12px] text-ink-4">
                {data.literature.map(id => (
                  <a key={id} href="#/research/literature" className="font-code text-tide hover:underline">
                    {id}
                  </a>
                ))}
                {data.scopeNote && <span>{data.scopeNote}</span>}
              </div>
            )}
          </div>
        </div>

        {/* 3. Model Trial Comparison Table with Parsed Hyperparameters */}
        {data.trials.length > 0 && (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead m-0">{t('experiments.experiment.trialsHead')}</h4>
              <span className="text-[12px] text-ink-4">{t('experiments.experiment.trialsMeta')}</span>
            </div>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('experiments.col.trial')}</th>
                    <th>{t('experiments.showcase.modelFamily')} & {t('experiments.showcase.hyperparams')}</th>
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
                  {data.trials.map(tr => {
                    const mean = summaryMean(tr.summary);
                    const mean2x = tr.summary?.mean_weekly_2x_cost;
                    const usdt = tr.value_unit === 'usdt' ? tr.summary?.mean_weekly_usdt : undefined;
                    const cfg = parseModelConfig(tr.model);
                    const isPicked = tr.trial === activeTrial?.trial;
                    return (
                      <tr
                        key={tr.trial}
                        data-current={isPicked ? '' : undefined}
                        onClick={() => setPicked(tr.trial)}
                        className="cursor-pointer hover:bg-hover align-top"
                      >
                        <td className="whitespace-nowrap">
                          <div className="flex items-center gap-1.5">
                            <button type="button" onClick={() => setPicked(tr.trial)} className="font-code text-[13px] font-semibold text-ink text-left">
                              {tr.trial}
                            </button>
                            {tr.trial === data.chosen_trial && <Tag tone="tide">{t('experiments.chosen')}</Tag>}
                          </div>
                          {tr.role && <div className="text-[12px] text-ink-4 mt-0.5">{tr.role}</div>}
                        </td>
                        <td className="min-w-[16rem] max-w-[26rem]" title={tr.model ?? undefined}>
                          <div className="flex flex-wrap items-center gap-1">
                            <Tag tone={cfg.family === 'LightGBM' ? 'tide' : 'neutral'}>{cfg.family}</Tag>
                            {cfg.params.map(p => (
                              <span key={p.key} className="inline-flex items-center px-1.5 py-0.5 border border-line bg-inset font-code text-[11px] text-ink-2">
                                {`${p.key}=${p.val}`}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="num">{isNum(tr.summary?.weeks) ? tr.summary?.weeks : NO_DATA}</td>
                        <td className="num">{signed(tr.rank_ic_mean, 3)}</td>
                        <td className={`num ${signClass(mean)}`}>
                          {pct(mean)}
                          {isNum(usdt) && <span className="block text-[12px] text-ink-4">{t('experiments.usdtNote', { value: signed(usdt, 2) })}</span>}
                        </td>
                        <td className={`num ${signClass(mean2x)}`}>{pct(mean2x)}</td>
                        <td className="num font-semibold">{num(tr.summary?.sharpe_annualized, 2)}</td>
                        <td className="num">{num(tr.summary?.p_positive_2x_cost, 3)}</td>
                        <td className="num">{num(tr.summary?.mean_turnover, 2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* 4. Interactive Chart + Feature Gain / Per-Year Analytics */}
        {(cumSeries.net.length > 0 || bars.length > 0 || perYearEntries.length > 0) && (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 pt-2 border-t border-line">
            <div className="xl:col-span-7 space-y-2 min-w-0">
              <p className="sf-subhead">
                {t('experiments.experiment.chartTitle', {
                  trial: activeTrial?.trial ?? data.fallbackSeries?.trial ?? data.strategy_id,
                  unit: seriesUnit === 'usdt' ? t('experiments.experiment.unitUsdt') : t('experiments.experiment.unitReturn'),
                })}
              </p>
              {cumSeries.net.length > 0 ? (
                <>
                  <LineChart
                    series={chartItems}
                    height={230}
                    yFormat={v => (seriesUnit === 'usdt' ? v.toFixed(0) : `${v.toFixed(0)}%`)}
                    xFormat={ts => new Date(ts).toISOString().slice(0, 10)}
                    ariaLabel={data.strategy_id}
                  />
                  {chartItems.length > 1 && (
                    <Legend items={chartItems.map(i => ({ label: i.label, color: i.color, kind: 'line' as const }))} />
                  )}
                  <p className="text-[12px] text-ink-4">
                    {cumSeries.net2x ? t('experiments.experiment.chartCaption') : t('experiments.experiment.chartCaptionOne')}
                  </p>
                </>
              ) : (
                <p className="sf-empty text-left">{t('experiments.experiment.chartNone')}</p>
              )}
            </div>

            <div className="xl:col-span-5 space-y-4 min-w-0">
              {bars.length > 0 && (
                <div className="space-y-2">
                  <p className="sf-subhead m-0">{t('experiments.experiment.importanceTitle')}</p>
                  <div className="space-y-1.5">
                    {bars.map(b => (
                      <div key={b.name} className="flex items-center gap-2 text-[12px]">
                        <code className="font-code w-[6.5rem] shrink-0 truncate text-ink-2" title={b.name}>{b.name}</code>
                        <span className="flex-1 min-w-0 bg-inset h-2">
                          <span className="block h-2 bg-tide" style={{ width: `${(b.share * 100).toFixed(1)}%` }} aria-hidden="true" />
                        </span>
                        <span className="w-12 shrink-0 text-right tabular-nums text-ink-3">{b.value.toFixed(0)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {perYearEntries.length > 0 && (
                <div className="space-y-2">
                  <p className="sf-subhead m-0">{t('experiments.showcase.yearlyTitle')}</p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-2 gap-2">
                    {perYearEntries.map(([yr, stat]) => {
                      const val = stat?.mean ?? (stat as Record<string, unknown> | undefined)?.mean_weekly;
                      return (
                        <div key={yr} className="border border-line bg-inset/40 px-2.5 py-1.5 text-[12px]">
                          <div className="text-ink-4">{t('experiments.showcase.yearlyWeeks', { year: yr, n: stat?.weeks ?? '--' })}</div>
                          <div className={`font-semibold tabular-nums ${signClass(val)}`}>{pct(val)}</div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {retrain && (
                <p className="text-[12px] text-ink-3 m-0">
                  {t('experiments.experiment.retrain', {
                    n: retrain.count,
                    firstOn: isoDay(retrain.first.on),
                    firstRows: retrain.first.rows ?? NO_DATA,
                    lastOn: isoDay(retrain.last.on),
                    lastRows: retrain.last.rows ?? NO_DATA,
                  })}
                </p>
              )}

              {corr.length > 0 && (
                <p className="text-[12px] text-ink-4 m-0">
                  {t('experiments.experiment.correlation')}:{' '}
                  {corr.map(([id, v]) => t('experiments.experiment.correlationItem', { id, r: signed(v.correlation, 2), weeks: v.weeks ?? NO_DATA })).join('; ')}
                </p>
              )}
            </div>
          </div>
        )}

        {/* 5. Collapsible Complete Spec Fields */}
        {rawSpecList.length > 0 && (
          <div className="border-t border-line pt-3">
            <button
              type="button"
              onClick={() => setRawOpen(v => !v)}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-ink-3 hover:text-ink"
            >
              {rawOpen ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
              <span>{t('experiments.showcase.showRawSpec')}</span>
            </button>
            {rawOpen && (
              <pre className="mt-2 p-3 bg-inset border border-line font-code text-[12px] text-ink-2 whitespace-pre-wrap [overflow-wrap:anywhere]">
                {JSON.stringify(data.specFields, null, 2)}
              </pre>
            )}
          </div>
        )}
      </div>
    </Panel>
  );
};
