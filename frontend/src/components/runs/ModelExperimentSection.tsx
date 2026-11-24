import React, { useEffect, useState } from 'react';

import { useHypothesisRecords, useModelExperimentRuns } from '../../hooks/useResearchObjects';
import { useI18n, type TFunction } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { getRememberedAuthor, jumpGuidedWorkflow, saveGuidedWorkflow, type GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { openHypotheses, toggle } from '../../utils/hypothesisRecords';
import {
  buildModelBody,
  canCheckModel,
  canProposeModel,
  checkedFeatures,
  coverageText,
  isDescribedFeatureSet,
  emptyModelDraft,
  featureCount,
  modelFacts,
  specFeatures,
  totalFeatures,
  type ModelDraft,
  type ModelExperimentSpec,
  type ModelExperimentView,
} from '../../utils/modelExperimentRuns';
import { NO_DATA, num } from '../../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord } from '../../utils/runRecords';
import { NextStepGuide } from '../proposals/NextStepGuide';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions } from './RunRecordList';

// Model experiments started in the interface: features and a whitelisted model on the fixed walk-forward protocol,
// trained once in a child process of the backend after the owner's approval.

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}`),
  delete: id => apiFetch(`/api/research/model-experiments/${encodeURIComponent(id)}/delete`, { method: 'POST', ...jsonBody({ by: 'owner' }) }),
};

/** What an experiment is, in the reader's language. */
export function describeModelSpec(t: TFunction, spec: ModelExperimentSpec): string {
  const facts = modelFacts(spec);
  const model =
    facts.family === 'ridge'
      ? t('mxruns.describe.ridge', { alpha: facts.parts[0] })
      : t('mxruns.describe.gbm', { depth: facts.parts[0], trees: facts.parts[1], rate: facts.parts[2], leaf: facts.parts[3] });
  const rest = t('mxruns.describe.rest', { seed: spec.seed, perLeg: spec.book.rule.per_leg, features: specFeatures(spec).join(', ') });
  const window = t('mxruns.describe.window', { start: spec.walk_forward.oos_start, end: spec.walk_forward.oos_end });
  return `${model} · ${rest} · ${window}`;
}

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

const Checks: React.FC<{ legend: string; options: string[]; picked: string[]; onToggle: (value: string) => void; empty?: string }> = ({
  legend,
  options,
  picked,
  onToggle,
  empty,
}) => (
  <div className="space-y-1">
    <span className="block text-[13px] text-ink-3">{legend}</span>
    {options.length === 0 && empty && <span className="block text-[13px] text-ink-4">{empty}</span>}
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[14px] text-ink-2">
      {options.map(o => (
        <label key={o} className="inline-flex items-center gap-1.5 font-code text-[13px]">
          <input type="checkbox" checked={picked.includes(o)} onChange={() => onToggle(o)} />
          {o}
        </label>
      ))}
    </div>
  </div>
);

const NumberSelect: React.FC<{ label: string; value: number; options: number[]; onPick: (v: number) => void }> = ({ label, value, options, onPick }) => (
  <Field label={label}>
    <select className="sf-field" value={String(value)} onChange={e => onPick(Number(e.target.value))}>
      {options.map(o => (
        <option key={o} value={String(o)}>
          {o}
        </option>
      ))}
    </select>
  </Field>
);

const ModelForm: React.FC<{
  view: ModelExperimentView | null;
  onProposed: () => void;
  guided?: GuidedWorkflowState | null;
}> = ({ view, onProposed, guided }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<ModelDraft>(() => ({ ...emptyModelDraft, submittedBy: getRememberedAuthor() }));
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof ModelDraft>(key: K, value: ModelDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
  };
  const looks = form?.prior_looks ?? null;

  useEffect(() => {
    if (!guided || guided.target !== 'model_experiment') return;
    const key = `${guided.updatedAt}:${guided.hypothesisId ?? ''}`;
    if (appliedGuideKey === key) return;
    const p = guided.prefill ?? {};
    const panelSingle = typeof p.panelFactor === 'string' && p.panelFactor ? [p.panelFactor] : null;
    const panelList = Array.isArray(p.panel) ? p.panel.map(v => String(v)) : null;
    const fundingList = Array.isArray(p.funding) ? p.funding.map(v => String(v)) : null;
    const closesList = Array.isArray(p.fromCloses) ? p.fromCloses.map(v => String(v)) : null;
    setDraft(prev => ({
      ...prev,
      name: typeof p.name === 'string' && p.name.trim() ? p.name : prev.name,
      panel: panelList ?? (panelSingle ? (prev.panel.includes(panelSingle[0]) ? prev.panel : [...prev.panel, ...panelSingle]) : prev.panel),
      funding: fundingList ?? prev.funding,
      fromCloses: closesList ?? prev.fromCloses,
      family: p.family === 'gbm' || p.family === 'ridge' ? p.family : prev.family,
      perLeg: typeof p.perLeg === 'number' ? p.perLeg : prev.perLeg,
      seed: typeof p.seed === 'string' && p.seed ? p.seed : prev.seed,
      hypothesisId: guided.hypothesisId ?? prev.hypothesisId,
      submittedBy: prev.submittedBy || getRememberedAuthor(),
    }));
    setAppliedGuideKey(key);
    setChecked(null);
    setError(null);
    setDone(null);
  }, [guided, appliedGuideKey]);

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    setChecked(null);
    try {
      const author = getRememberedAuthor() || 'owner';
      const res = await apiFetch('/api/research/model-experiments', {
        method: 'POST',
        ...jsonBody(buildModelBody(draft, form, dryRun, author)),
      });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('mxruns.form.refused', { what: runRefusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      const ok = body as { dry_run?: boolean; report?: RunChecks; record?: RunRecord };
      if (ok.dry_run && ok.report) {
        setChecked(ok.report);
      } else if (ok.record) {
        setDone(ok.record.record_id);
        setDraft(prev => ({ ...emptyModelDraft, submittedBy: prev.submittedBy }));
        onProposed();
      }
    } catch (exc) {
      setError(t('mxruns.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="min-w-0 space-y-4">
        <Field label={t('mxruns.form.name')} hint={t('mxruns.form.nameHint')}>
          <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
        </Field>
        <fieldset className="m-0 min-w-0 space-y-2 border-0 p-0">
          <legend className="p-0 text-[13px] text-ink-2">
            {t('mxruns.form.features', { min: form?.features.min ?? null, max: form?.features.max ?? null, n: featureCount(draft), total: totalFeatures(draft, form) })}
          </legend>
          <Checks legend={t('mxruns.form.panel')} options={form?.features.panel ?? []} picked={draft.panel} onToggle={v => set('panel', toggle(draft.panel, v))} empty={t('mxruns.form.panelNone')} />
          <Checks legend={t('mxruns.form.funding')} options={form?.features.funding ?? []} picked={draft.funding} onToggle={v => set('funding', toggle(draft.funding, v))} />
          <Checks legend={t('mxruns.form.fromCloses')} options={form?.features.from_closes ?? []} picked={draft.fromCloses} onToggle={v => set('fromCloses', toggle(draft.fromCloses, v))} />
          {(form?.features.feature_sets ?? []).length > 0 && (
            <div className="space-y-1">
              <span className="block text-[13px] text-ink-3">{t('mxruns.form.featureSets')}</span>
              {(form?.features.feature_sets ?? []).map(fs => (
                <label key={fs.name} className="flex items-start gap-2 text-[14px] text-ink-2">
                  <input type="checkbox" className="mt-1" checked={draft.featureSets.includes(fs.name)} onChange={() => set('featureSets', toggle(draft.featureSets, fs.name))} />
                  <span className="min-w-0">
                    <code className="font-code text-[13px]">{fs.name}</code> {t('mxruns.form.featureSetCount', { n: fs.features })}
                    <span className="block text-[12px] text-ink-4">{isDescribedFeatureSet(fs.name) ? t(`mxruns.form.featureSetNotes.${fs.name}`) : fs.description}</span>
                  </span>
                </label>
              ))}
              <span className={`block text-[12px] ${form?.features.bar_store?.available ? 'text-ink-4' : 'text-warn'}`}>
                {!form?.features.bar_store?.available
                  ? t('mxruns.form.barStoreMissing')
                  : coverageText(form.features.bar_store.coverage) === null
                    ? t('mxruns.form.barStoreReady')
                    : t('mxruns.form.barStore', { coverage: coverageText(form.features.bar_store.coverage) })}
              </span>
            </div>
          )}
          <span className="block text-[12px] text-ink-4">{t('mxruns.form.featuresHint')}</span>
        </fieldset>
        <Field label={t('mxruns.form.family')}>
          <select className="sf-field" value={draft.family} onChange={e => set('family', e.target.value === 'gbm' ? 'gbm' : 'ridge')}>
            <option value="ridge">{t('mxruns.form.ridge')}</option>
            <option value="gbm">{t('mxruns.form.gbm')}</option>
          </select>
        </Field>
        {draft.family === 'ridge' ? (
          <NumberSelect label={t('mxruns.form.alpha')} value={draft.alpha} options={form?.models.ridge_alphas ?? [1]} onPick={v => set('alpha', v)} />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <NumberSelect label={t('mxruns.form.maxDepth')} value={draft.maxDepth} options={form?.models.gbm.max_depth ?? [3]} onPick={v => set('maxDepth', v)} />
              <NumberSelect label={t('mxruns.form.nEstimators')} value={draft.nEstimators} options={form?.models.gbm.n_estimators ?? [300]} onPick={v => set('nEstimators', v)} />
              <NumberSelect label={t('mxruns.form.learningRate')} value={draft.learningRate} options={form?.models.gbm.learning_rate ?? [0.03]} onPick={v => set('learningRate', v)} />
              <NumberSelect label={t('mxruns.form.minChildSamples')} value={draft.minChildSamples} options={form?.models.gbm.min_child_samples ?? [200]} onPick={v => set('minChildSamples', v)} />
            </div>
            <p className="m-0 text-[12px] text-ink-4">{t('mxruns.form.gbmFixed')}</p>
          </>
        )}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('mxruns.form.seed', { max: form?.models.max_seed ?? null })}>
            <input className="sf-field font-code" inputMode="numeric" value={draft.seed} onChange={e => set('seed', e.target.value)} />
          </Field>
          <NumberSelect label={t('mxruns.form.perLeg')} value={draft.perLeg} options={form?.per_leg ?? [10]} onPick={v => set('perLeg', v)} />
          <Field label={t('mxruns.form.hypothesis')}>
            <select className="sf-field" value={draft.hypothesisId} onChange={e => set('hypothesisId', e.target.value)}>
              <option value="">{t('mxruns.form.hypothesisNone')}</option>
              {hypotheses.map(h => (
                <option key={h.hypothesis_id} value={h.hypothesis_id}>
                  {h.hypothesis_id} · {h.statement.slice(0, 60)}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="sf-btn sf-btn-secondary" disabled={!canCheckModel(draft, form) || busy !== null || !view} onClick={() => void send(true)}>
            {busy === 'check' ? t('mxruns.form.checking') : t('mxruns.form.check')}
          </button>
          <button type="button" className="sf-btn sf-btn-action" disabled={!canProposeModel(draft, form) || busy !== null || !view} onClick={() => void send(false)}>
            {busy === 'propose' ? t('mxruns.form.proposing') : t('mxruns.form.propose')}
          </button>
        </div>
        {!canProposeModel(draft, form) && !busy && <p className="m-0 text-[13px] text-ink-4">{t('mxruns.form.needMore')}</p>}
        {error && <ErrorNotice>{error}</ErrorNotice>}
        {checked && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">
              {(() => {
                const { names, count } = checkedFeatures(checked);
                const sha = (checked.spec_sha256 ?? '').slice(0, 12);
                return count > names.length
                  ? t('mxruns.form.checkedMore', { count, shown: names.length, features: names.join(', '), sha })
                  : t('mxruns.form.checked', { features: names.length ? names.join(', ') : null, sha });
              })()}
            </span>
          </div>
        )}
        {done && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">{t('mxruns.form.proposed', { id: done })}</span>
          </div>
        )}
      </div>

      <div className="min-w-0 space-y-4">
        <div className="space-y-1.5 text-[13px] leading-relaxed text-ink-2">
          <p className="sf-subhead">{t('mxruns.protocol.title')}</p>
          <p className="m-0">
            {t('mxruns.protocol.body', {
              first: form?.walk_forward.first_training_week ?? null,
              every: form?.walk_forward.retrain_every_weeks ?? null,
              oosStart: form?.walk_forward.oos_start ?? null,
              oosEnd: form?.walk_forward.oos_end ?? null,
              bps: form?.cost_bps_per_side ?? null,
            })}
          </p>
          <p className="m-0 text-warn">
            {looks && looks.total !== null
              ? t('mxruns.protocol.looks', { total: looks.total, earlier: looks.s5_configurations, here: looks.approved_here })
              : t('mxruns.protocol.looksUnknown', { here: looks?.approved_here ?? null })}
          </p>
          <p className="m-0 text-ink-3">{t('mxruns.protocol.artifact')}</p>
          <p className="m-0 text-ink-3">{t('mxruns.protocol.anchors')}</p>
        </div>
        <RunCostNotice view={view} />
      </div>
    </div>
  );
};

const ModelNextStepGuide: React.FC<{ record: RunRecord<ModelExperimentSpec>; benchmark: number | null }> = ({
  record,
  benchmark,
}) => {
  const { t } = useI18n();
  const spec = record.spec;
  const sum = record.summary;
  const sharpe = sum?.sharpe_annualized ?? null;
  const beatsBench = sharpe !== null && benchmark !== null ? sharpe > benchmark : sharpe !== null && sharpe > 0;
  const altFamily = spec.model.family === 'ridge' ? 'gbm' : 'ridge';
  const altLabel = altFamily === 'gbm' ? 'LightGBM' : 'Ridge';
  const window = `${spec.walk_forward.oos_start} → ${spec.walk_forward.oos_end}`;
  const diagnosis = beatsBench
    ? t('mxruns.guide.diagPositive', { window })
    : t('mxruns.guide.diagNegative', { sharpe: num(sharpe, 2) });

  return (
    <NextStepGuide
      badge={t('mxruns.guide.badge')}
      tone={beatsBench ? 'up' : 'warn'}
      diagnosis={diagnosis}
      note={t('mxruns.guide.note')}
      actions={[
        {
          label: t('mxruns.guide.toStrategy'),
          primary: true,
          onClick: () =>
            jumpGuidedWorkflow(
              {
                ideaText: record.name,
                hypothesisId: record.hypothesis_id ?? null,
                statement: t('mxruns.guide.strategyStatement', { name: record.name }),
                direction: 'long',
                target: 'strategy_spec',
                rationale: diagnosis,
                missingItems: [],
                suggestions: [],
                prefill: {
                  name: t('mxruns.guide.strategyName', { id: record.record_id }),
                  signalSource: 'model_experiment',
                  experiment: record.record_id,
                  rule: 'count_long_short',
                  perLeg: spec.book.rule.per_leg,
                  direction: 'long',
                },
                mode: 'rule_fallback',
                model: null,
                updatedAt: new Date().toISOString(),
                sourceRecord: { id: record.record_id, stage: 'model', verdict: `Sharpe ${num(sharpe, 2)}` },
              },
              '#/models/backtests',
            ),
        },
        {
          label: t('mxruns.guide.swapFamily', { family: altLabel }),
          onClick: () => {
            saveGuidedWorkflow({
              ideaText: record.name,
              hypothesisId: record.hypothesis_id ?? null,
              statement: t('mxruns.guide.swapTitle', { name: record.name, family: altLabel }),
              direction: 'long',
              target: 'model_experiment',
              rationale: diagnosis,
              missingItems: [],
              suggestions: [],
              prefill: {
                name: `${record.name} · ${altLabel}`,
                panel: spec.features.panel,
                funding: spec.features.funding,
                fromCloses: spec.features.from_closes,
                family: altFamily,
                perLeg: spec.book.rule.per_leg,
                seed: String(spec.seed),
              },
              mode: 'rule_fallback',
              model: null,
              updatedAt: new Date().toISOString(),
              sourceRecord: { id: record.record_id, stage: 'model', verdict: `Sharpe ${num(sharpe, 2)}` },
            });
            document.getElementById('model-exp-form-anchor')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          },
        },
        {
          label: t('mxruns.guide.toHypothesis'),
          onClick: () =>
            jumpGuidedWorkflow(
              {
                ideaText: record.name,
                hypothesisId: record.hypothesis_id ?? null,
                statement: t('mxruns.guide.revStatement', { name: record.name }),
                direction: 'long',
                target: 'hypothesis_revision',
                rationale: diagnosis,
                missingItems: [],
                suggestions: [],
                prefill: {
                  kind: 'factor',
                  frequency: 'weekly',
                  shape: 'cross_section',
                  direction: 'long',
                  statement: t('mxruns.guide.revStatement', { name: record.name }),
                  mechanism: t('mxruns.guide.revMechanism', {
                    id: record.record_id,
                    features: specFeatures(spec).join(', '),
                    sharpe: num(sharpe, 2),
                  }),
                  falsification: t('mxruns.guide.revFalsification'),
                  supersedes: record.hypothesis_id ?? '',
                },
                mode: 'rule_fallback',
                model: null,
                updatedAt: new Date().toISOString(),
                sourceRecord: { id: record.record_id, stage: 'model', verdict: `Sharpe ${num(sharpe, 2)}` },
                supersedesHypothesisId: record.hypothesis_id ?? null,
              },
              '#/research/validation',
            ),
        },
      ]}
    />
  );
};

type StatusFilter = 'all' | 'pending' | 'running' | 'done';

/** Unified composite-factor model experiments panel: inline creation drawer + filtered run records. */
export const ModelExperimentSection: React.FC<{ guided?: GuidedWorkflowState | null }> = ({ guided }) => {
  const { t } = useI18n();
  const experiments = useModelExperimentRuns();
  const [formOpen, setFormOpen] = useState(() => guided?.target === 'model_experiment');
  const [filter, setFilter] = useState<StatusFilter>('all');
  const view = experiments.data;
  const refresh = experiments.refresh;
  const busy = anyBusy(view);

  useEffect(() => {
    if (guided?.target === 'model_experiment') setFormOpen(true);
  }, [guided]);

  useEffect(() => {
    if (!busy) return undefined;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, refresh]);

  const records = view?.records ?? [];
  const pendingCount = records.filter(r => r.state === 'PROPOSED').length;
  const runningCount = records.filter(r => r.state === 'QUEUED' || r.state === 'RUNNING').length;
  const doneCount = records.filter(r => r.state === 'DONE').length;

  const filteredRecords = records.filter(r => {
    if (filter === 'pending') return r.state === 'PROPOSED';
    if (filter === 'running') return r.state === 'QUEUED' || r.state === 'RUNNING';
    if (filter === 'done') return r.state === 'DONE';
    return true;
  });

  const filteredView = view ? { ...view, records: filteredRecords } : null;

  return (
    <div id="model-exp-form-anchor">
      <Panel
        title={t('mxruns.section.title')}
        meta={t('mxruns.section.meta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        actions={
          <button
            type="button"
            className={`sf-btn ${formOpen ? 'sf-btn-secondary' : 'sf-btn-action'}`}
            aria-expanded={formOpen}
            onClick={() => setFormOpen(v => !v)}
          >
            {formOpen ? t('mxruns.section.close') : t('mxruns.section.open')}
          </button>
        }
        className="min-w-0"
      >
        <div className="space-y-5">
          {formOpen && (
            <div className="rounded-lg border border-border-1 bg-inset/60 p-4">
              <ModelForm
                view={view}
                onProposed={() => {
                  setFormOpen(false);
                  void refresh();
                }}
                guided={guided}
              />
            </div>
          )}

          {records.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ['all', t('mxruns.section.filterAll', { n: records.length })],
                  ['pending', t('mxruns.section.filterPending', { n: pendingCount })],
                  ['running', t('mxruns.section.filterRunning', { n: runningCount })],
                  ['done', t('mxruns.section.filterDone', { n: doneCount })],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`sf-btn sf-btn-sm ${filter === key ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                  onClick={() => setFilter(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          )}

          {records.length > 0 && filteredRecords.length === 0 ? (
            <p className="sf-empty text-left">{t('mxruns.section.filterEmpty')}</p>
          ) : (
            <RunRecordList
              view={filteredView}
              error={experiments.error}
              describe={record => describeModelSpec(t, record.spec as ModelExperimentSpec)}
              actions={actions}
              onChanged={() => void refresh()}
              views={{
                nextStep: (record, benchmark) => (
                  <ModelNextStepGuide record={record as RunRecord<ModelExperimentSpec>} benchmark={benchmark} />
                ),
              }}
            />
          )}
        </div>
      </Panel>
    </div>
  );
};
