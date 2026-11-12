import React, { useEffect, useState } from 'react';

import { useHypothesisRecords, useStrategySpecs } from '../../hooks/useResearchObjects';
import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { openHypotheses } from '../../utils/hypothesisRecords';
import { anyBusy, type RunChecks, type RunRecord } from '../../utils/runRecords';
import {
  buildSpecBody,
  canCheckSpec,
  canProposeSpec,
  emptySpecDraft,
  isRuleKind,
  universeFor,
  windowFloor,
  type SpecDraft,
  type StrategySpec,
  type StrategySpecView,
} from '../../utils/strategySpecs';
import { toggle } from '../../utils/hypothesisRecords';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions } from './RunRecordList';

// Strategy specs on the Strategy build & backtest page: the form, the owner's approval and the one exploration
// backtest each approved spec runs (the weekly backtest engine, in a child process of the backend).

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}`),
};

const universeName = (t: TFunction, u: string): string => (u === 'u100' || u === 'index20' ? t(`specs.universe.${u}` as MessageKey) : u);

/** One line that says what a spec is, in the reader's language. */
export function describeSpec(t: TFunction, spec: StrategySpec): string {
  const universe = universeName(t, spec.universe);
  const window = t('specs.describe.window', { start: spec.start, end: spec.end });
  if (spec.rule.kind === 'trend_sign') {
    return `${t('specs.describe.trend', { universe, days: (spec.rule.lookbacks_days ?? []).join(' / ') })} · ${window}`;
  }
  const signal =
    spec.signal?.source === 'panel_factor'
      ? t('specs.describe.panel', { factor: spec.signal.factor })
      : spec.signal?.source === 'model_experiment'
      ? t('specs.describe.model', { id: spec.signal.record_id })
      : '--';
  const direction = t(spec.rule.direction === 'short' ? 'specs.describe.short' : 'specs.describe.long');
  const body =
    spec.rule.kind === 'quantile_long_short'
      ? t('specs.describe.quantile', { universe, signal, q: `${Math.round((spec.rule.quantile ?? 0) * 100)}%`, direction })
      : t('specs.describe.count', { universe, signal, n: spec.rule.per_leg ?? null, direction });
  return `${body} · ${window}`;
}

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

const SpecForm: React.FC<{ view: StrategySpecView | null; onProposed: () => void }> = ({ view, onProposed }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<SpecDraft>(emptySpecDraft);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof SpecDraft>(key: K, value: SpecDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
  };
  const cross = draft.rule !== 'trend_sign';
  const floor = windowFloor(draft, form);

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    setChecked(null);
    try {
      const res = await apiFetch('/api/research/strategy-specs', { method: 'POST', ...jsonBody(buildSpecBody(draft, form, dryRun)) });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('specs.form.refused', { what: runRefusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      const ok = body as { dry_run?: boolean; report?: RunChecks; record?: RunRecord };
      if (ok.dry_run && ok.report) {
        setChecked(ok.report);
      } else if (ok.record) {
        setDone(ok.record.record_id);
        setDraft(prev => ({ ...emptySpecDraft, submittedBy: prev.submittedBy }));
        onProposed();
      }
    } catch (exc) {
      setError(t('specs.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="min-w-0 space-y-4">
        <Field label={t('specs.form.name')} hint={t('specs.form.nameHint')}>
          <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
        </Field>
        <Field label={t('specs.form.rule')} hint={t('specs.form.ruleHint')}>
          <select className="sf-field" value={draft.rule} onChange={e => isRuleKind(e.target.value) && set('rule', e.target.value)}>
            {(form?.rules.kinds ?? ['quantile_long_short', 'count_long_short', 'trend_sign']).filter(isRuleKind).map(k => (
              <option key={k} value={k}>
                {t(`specs.rule.${k}` as MessageKey)}
              </option>
            ))}
          </select>
        </Field>

        {cross ? (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <Field label={t('specs.form.direction')}>
                <select className="sf-field" value={draft.direction} onChange={e => set('direction', e.target.value === 'short' ? 'short' : 'long')}>
                  <option value="long">{t('specs.form.directionLong')}</option>
                  <option value="short">{t('specs.form.directionShort')}</option>
                </select>
              </Field>
              {draft.rule === 'quantile_long_short' ? (
                <Field label={t('specs.form.quantile')}>
                  <select className="sf-field" value={String(draft.quantile)} onChange={e => set('quantile', Number(e.target.value))}>
                    {(form?.rules.quantiles ?? [0.3]).map(q => (
                      <option key={q} value={String(q)}>
                        {Math.round(q * 100)}%
                      </option>
                    ))}
                  </select>
                </Field>
              ) : (
                <Field label={t('specs.form.perLeg')}>
                  <select className="sf-field" value={String(draft.perLeg)} onChange={e => set('perLeg', Number(e.target.value))}>
                    {(form?.rules.per_leg ?? [10]).map(n => (
                      <option key={n} value={String(n)}>
                        {n}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
            </div>
            <fieldset className="m-0 min-w-0 space-y-2 border-0 p-0">
              <legend className="p-0 text-[13px] text-ink-2">{t('specs.form.signalSource')}</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-ink-2">
                <label className="inline-flex items-center gap-2">
                  <input type="radio" name="spec-signal" checked={draft.signalSource === 'panel_factor'} onChange={() => set('signalSource', 'panel_factor')} />
                  {t('specs.form.sourcePanel')}
                </label>
                <label className="inline-flex items-center gap-2">
                  <input type="radio" name="spec-signal" checked={draft.signalSource === 'model_experiment'} onChange={() => set('signalSource', 'model_experiment')} />
                  {t('specs.form.sourceModel')}
                </label>
              </div>
              {draft.signalSource === 'panel_factor' ? (
                <select className="sf-field" aria-label={t('specs.form.factor')} value={draft.factor} disabled={!form?.panel_factors.length} onChange={e => set('factor', e.target.value)}>
                  <option value="">{form?.panel_factors.length ? t('specs.form.factorPick') : t('specs.form.factorNone')}</option>
                  {(form?.panel_factors ?? []).map(f => (
                    <option key={f.factor} value={f.factor}>
                      {f.factor} ({f.family})
                    </option>
                  ))}
                </select>
              ) : (
                <select className="sf-field" aria-label={t('specs.form.experiment')} value={draft.experiment} disabled={!form?.model_experiments.length} onChange={e => set('experiment', e.target.value)}>
                  <option value="">{form?.model_experiments.length ? t('specs.form.experimentPick') : t('specs.form.experimentNone')}</option>
                  {(form?.model_experiments ?? []).map(m => (
                    <option key={m.record_id} value={m.record_id}>
                      {m.record_id}
                    </option>
                  ))}
                </select>
              )}
              <span className="block text-[12px] text-ink-4">{t('specs.form.universeFixed')}</span>
            </fieldset>
          </>
        ) : (
          <>
            <fieldset className="m-0 min-w-0 space-y-1.5 border-0 p-0">
              <legend className="p-0 text-[13px] text-ink-2">{t('specs.form.lookbacks', { max: form?.rules.max_lookbacks ?? 3 })}</legend>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-[14px] text-ink-2">
                {(form?.rules.lookbacks_days ?? [28, 84]).map(days => (
                  <label key={days} className="inline-flex items-center gap-1.5">
                    <input type="checkbox" checked={draft.lookbacks.includes(days)} onChange={() => set('lookbacks', toggle(draft.lookbacks, days))} />
                    {days}
                  </label>
                ))}
              </div>
            </fieldset>
            <Field label={t('specs.form.universe')}>
              <select className="sf-field" value={draft.universe} onChange={e => set('universe', e.target.value)}>
                {(form?.universes ?? ['u100']).map(u => (
                  <option key={u} value={u}>
                    {universeName(t, u)}
                  </option>
                ))}
              </select>
            </Field>
          </>
        )}

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('specs.form.start')}>
            <input type="date" className="sf-field" value={draft.start} onChange={e => set('start', e.target.value)} />
          </Field>
          <Field label={t('specs.form.end')}>
            <input type="date" className="sf-field" value={draft.end} onChange={e => set('end', e.target.value)} />
          </Field>
        </div>
        <p className="m-0 text-[12px] text-ink-4">
          {t('specs.form.windowHint', { floor, ceiling: form?.window.last_complete_monday ?? null, weeks: form?.window.min_weeks ?? null })}
        </p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('specs.form.hypothesis')}>
            <select className="sf-field" value={draft.hypothesisId} onChange={e => set('hypothesisId', e.target.value)}>
              <option value="">{t('specs.form.hypothesisNone')}</option>
              {hypotheses.map(h => (
                <option key={h.hypothesis_id} value={h.hypothesis_id}>
                  {h.hypothesis_id} · {h.statement.slice(0, 60)}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t('specs.form.submitter')}>
            <input className="sf-field" value={draft.submittedBy} onChange={e => set('submittedBy', e.target.value)} />
          </Field>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="sf-btn sf-btn-secondary" disabled={!canCheckSpec(draft) || busy !== null || !view} onClick={() => void send(true)}>
            {busy === 'check' ? t('specs.form.checking') : t('specs.form.check')}
          </button>
          <button type="button" className="sf-btn sf-btn-action" disabled={!canProposeSpec(draft) || busy !== null || !view} onClick={() => void send(false)}>
            {busy === 'propose' ? t('specs.form.proposing') : t('specs.form.propose')}
          </button>
        </div>
        {!canProposeSpec(draft) && !busy && <p className="m-0 text-[13px] text-ink-4">{t('specs.form.needMore')}</p>}
        {error && <ErrorNotice>{error}</ErrorNotice>}
        {checked && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">
              {checked.coverage
                ? t('specs.form.checked', {
                    withSignal: checked.coverage.weeks_with_signal,
                    weeks: checked.coverage.weeks_in_window,
                    median: checked.coverage.median_symbols,
                    sha: (checked.spec_sha256 ?? '').slice(0, 12),
                  })
                : t('specs.form.checkedNoSignal', { sha: (checked.spec_sha256 ?? '').slice(0, 12) })}
            </span>
          </div>
        )}
        {done && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">{t('specs.form.proposed', { id: done })}</span>
          </div>
        )}
      </div>

      <div className="min-w-0 space-y-4">
        <RunCostNotice view={view} />
        <div className="space-y-1.5 text-[13px] leading-relaxed text-ink-3">
          <p className="m-0">
            {t('specs.form.fixed', {
              bps: form?.cost_bps_per_side ?? null,
              boot: form?.statistics.n_boot ?? null,
              block: form?.statistics.block_weeks ?? null,
            })}
          </p>
          <p className="m-0">{t('specs.form.weights')}</p>
          <p className="m-0 font-code text-[12px] text-ink-4">{universeName(t, universeFor(draft, form))}</p>
        </div>
      </div>
    </div>
  );
};

/** The spec form (collapsed until asked for) and the specs started in the interface. */
export const StrategySpecSection: React.FC<{}> = () => {
  const { t } = useI18n();
  const specs = useStrategySpecs();
  const [formOpen, setFormOpen] = useState(false);
  const view = specs.data;
  const refresh = specs.refresh;
  const busy = anyBusy(view);

  useEffect(() => {
    if (!busy) return undefined;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, refresh]);

  return (
    <>
      <Panel
        title={t('specs.section.title')}
        meta={t('specs.section.meta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" aria-expanded={formOpen} onClick={() => setFormOpen(v => !v)}>
            {formOpen ? t('specs.section.close') : t('specs.section.open')}
          </button>
        }
        className="min-w-0"
      >
        {formOpen && <SpecForm view={view} onProposed={() => void refresh()} />}
      </Panel>
      <Panel title={t('specs.section.recordsTitle')} meta={t('specs.section.recordsMeta')} className="min-w-0">
        <RunRecordList
          view={view}
          error={specs.error}
          describe={record => describeSpec(t, record.spec as StrategySpec)}
          actions={actions}
          onChanged={() => void refresh()}
        />
      </Panel>
    </>
  );
};
