import React, { useEffect, useState } from 'react';

import { useHypothesisRecords, useMiningRuns } from '../../hooks/useResearchObjects';
import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { expressionSets, languageOf, readRefusal, type FactorProposals } from '../../utils/factorProposals';
import { getRememberedAuthor } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import {
  buildMiningBody,
  canCheckMining,
  canProposeMining,
  emptyMiningDraft,
  isMiningVerdict,
  type MiningCandidate,
  type MiningDraft,
  type MiningResult,
  type MiningRunView,
  type MiningSearcher,
  type MiningSpec,
  type MiningSummary,
} from '../../utils/miningRuns';
import { NO_DATA, num, pct } from '../../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord, type RunResult } from '../../utils/runRecords';
import { NextStepGuide } from '../proposals/NextStepGuide';
import { Code, ErrorNotice, Facts, jsonBody } from '../proposals/shared';
import { LanguageReference } from '../proposals/LanguageReference';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions, type RunViews } from './RunRecordList';

// Factor mining runs on the Factor discovery page: a pre-committed random search over the expression language,
// run once in a child process after the owner's approval. What it shows is an evidence package, never a factor.

const POLL_MS = 4000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/mining-runs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/mining-runs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/mining-runs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/mining-runs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/mining-runs/${encodeURIComponent(id)}`),
};

const searcherLabel = (t: TFunction, searcher?: string | null): string => {
  if (searcher === 'genetic') return t('mining.form.searcherGenetic');
  if (searcher === 'llm_guided') return t('mining.form.searcherLlm');
  return t('mining.form.searcherRandom');
};

const describeMining = (t: TFunction, spec: MiningSpec): string =>
  t('mining.describe', {
    engine: searcherLabel(t, spec.searcher),
    budget: spec.budget,
    seed: spec.seed,
    repeats: spec.placebo_repeats,
    size: spec.space_size,
    start: spec.start,
    end: spec.end,
  });

const MiningSummaryView: React.FC<{ summary: MiningSummary }> = ({ summary: s }) => {
  const { t } = useI18n();
  const verdict = isMiningVerdict(s.verdict) ? t(`mining.summary.${s.verdict}` as MessageKey, { n: s.survivors ?? null }) : (s.verdict ?? NO_DATA);
  const rows: [React.ReactNode, React.ReactNode][] = [
    [t('mining.summary.verdict'), <Tag tone={s.verdict === 'CANDIDATES_FOR_FORWARD' ? 'warn' : 'neutral'}>{verdict}</Tag>],
    [t('mining.summary.scored'), `${s.scored ?? NO_DATA} (${t('mining.summary.effective', { n: s.effective ?? null })})`],
    [t('mining.summary.bestT'), num(s.best_t, 2)],
    [t('mining.summary.placebo'), num(s.placebo_best_t_p95, 2)],
    [t('mining.summary.pOfBest'), num(s.p_of_best, 3)],
    [t('mining.summary.pbo'), num(s.overfit_probability, 2)],
    [t('mining.summary.weeks'), s.evaluation_weeks ?? NO_DATA],
  ];
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 gap-x-8 gap-y-2 md:grid-cols-2">
        <Facts rows={rows.slice(0, 4)} />
        <Facts rows={rows.slice(4)} />
      </div>
      <p className="text-[13px] text-ink-3">{t('mining.summary.reading')}</p>
      <p className="text-[13px] text-ink-3">{t('runs.summary.exploratory')}</p>
    </div>
  );
};

const CandidateTable: React.FC<{
  rows: MiningCandidate[];
  withBacktest?: boolean;
  onUseExpression?: (expression: string, direction: 'long' | 'short', rationale?: string) => void;
}> = ({ rows, withBacktest, onUseExpression }) => {
  const { t } = useI18n();
  const excluded = (reason: string | undefined) =>
    !reason ? '' : reason.includes('library') ? t('mining.result.excluded.library') : reason.includes('survivor') ? t('mining.result.excluded.survivor') : reason;
  return (
    <div className="sf-table-scroll">
      <table className="sf-table">
        <thead>
          <tr>
            <th>{t('mining.result.col.expression')}</th>
            <th>{t('mining.result.col.direction')}</th>
            <th>{t('mining.result.col.t')}</th>
            <th>{t('mining.result.col.ic')}</th>
            <th>{t('mining.result.col.p')}</th>
            <th>{t('mining.result.col.corr')}</th>
            <th>{t('mining.result.col.note')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={row.expression}>
              <td className="min-w-[18rem] align-top">
                <Code>{row.expression}</Code>
                {row.rationale && <div className="mt-1 text-[12px] text-ink-3">{row.rationale}</div>}
              </td>
              <td className="whitespace-nowrap align-top">{t(row.direction === 'short' ? 'mining.result.short' : 'mining.result.long')}</td>
              <td className="align-top">{num(row.t, 2)}</td>
              <td className="align-top">{num(row.ic_mean_evaluation, 4)}</td>
              <td className="align-top">{num(row.p_against_placebo_best, 3)}</td>
              <td className="align-top">{num(row.library_correlation, 2)}</td>
              <td className="min-w-[12rem] align-top text-[13px] text-ink-3 space-y-1">
                <div>
                  {excluded(row.excluded)}
                  {withBacktest && row.backtest
                    ? t('mining.result.backtest', {
                        mean: pct(row.backtest.mean_weekly, 3),
                        sharpe: num(row.backtest.sharpe_annualized, 2),
                        stressed: pct(row.backtest.mean_weekly_2x_cost, 3),
                        weeks: row.backtest.weeks ?? null,
                      })
                    : ''}
                </div>
                {onUseExpression && !row.excluded && (
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary sf-btn-sm"
                    onClick={() => onUseExpression(row.expression, row.direction === 'short' ? 'short' : 'long', row.rationale)}
                  >
                    {t('mining.result.proposeAction')}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

const EvidencePackage: React.FC<{
  result: MiningResult;
  onUseExpression?: (expression: string, direction: 'long' | 'short', rationale?: string) => void;
}> = ({ result: r, onUseExpression }) => {
  const { t } = useI18n();
  return (
    <div className="space-y-3 text-[13px] leading-relaxed text-ink-2">
      <div className="flex flex-wrap items-center gap-2">
        <Tag tone="tide">{searcherLabel(t, r.searcher)}</Tag>
      </div>
      <p className="m-0">
        {t('mining.result.counts', { space: r.counts.space, drawn: r.counts.drawn, scored: r.counts.scored, notScored: r.counts.not_scored, effective: r.counts.effective })}
      </p>
      <p className="m-0">{t('mining.result.weeks', { total: r.weeks.total, head: r.weeks.direction_setting, tail: r.weeks.evaluation, first: r.weeks.first_evaluation_week })}</p>
      <p className="m-0">
        {t('mining.result.placebo', { repeats: r.placebo.repeats, median: num(r.placebo.best_t_median, 2), p95: num(r.placebo.best_t_p95, 2), max: num(r.placebo.best_t_max, 2) })}
      </p>
      <p className="m-0 text-ink-3">{t('mining.result.controls', { controls: r.controls_used.join(', ') || NO_DATA })}</p>
      {r.llm && (
        <div className="rounded border border-border-1 bg-inset p-3 space-y-1">
          <p className="m-0 font-medium text-ink">{t('mining.result.llmTitle', { model: r.llm.model ?? 'fallback' })}</p>
          {r.llm.fallback && r.llm.reason && (
            <p className="m-0 text-[12px] text-warn">{t('mining.result.llmFallback', { reason: r.llm.reason })}</p>
          )}
          {r.llm.rounds.map(rd => (
            <p key={rd.round} className="m-0 text-[12px] text-ink-3">
              {t('mining.result.llmRound', { round: rd.round, proposed: rd.proposed, accepted: rd.accepted, errors: rd.syntax_errors })}
            </p>
          ))}
        </div>
      )}
      {r.evolution && r.evolution.length > 0 && (
        <div className="rounded border border-border-1 bg-inset p-3 space-y-1">
          <p className="m-0 font-medium text-ink">{t('mining.result.evolutionTitle')}</p>
          {r.evolution.map(ev => (
            <p key={ev.generation} className="m-0 font-code text-[12px] text-ink-3">
              {t('mining.result.evolutionRow', { gen: ev.generation, n: ev.evaluated, fit: num(ev.best_train_fitness, 2), expr: ev.best_expression })}
            </p>
          ))}
        </div>
      )}
      <h4 className="sf-subhead">{t('mining.result.survivorsTitle')}</h4>
      {r.survivors.length === 0 ? <p className="m-0 text-ink-3">{t('mining.result.noSurvivors')}</p> : <CandidateTable rows={r.survivors} withBacktest onUseExpression={onUseExpression} />}
      <h4 className="sf-subhead">{t('mining.result.topTitle')}</h4>
      <CandidateTable rows={r.top} onUseExpression={onUseExpression} />
    </div>
  );
};

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

const MiningForm: React.FC<{ view: MiningRunView | null; onProposed: () => void }> = ({ view, onProposed }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<MiningDraft>(emptyMiningDraft);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof MiningDraft>(key: K, value: MiningDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
  };

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    setChecked(null);
    try {
      const author = getRememberedAuthor() || 'owner';
      const res = await apiFetch('/api/research/mining-runs', {
        method: 'POST',
        ...jsonBody(buildMiningBody(draft, form, dryRun, author)),
      });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('mining.form.refused', { what: runRefusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      const ok = body as { dry_run?: boolean; report?: RunChecks; record?: RunRecord };
      if (ok.dry_run && ok.report) {
        setChecked(ok.report);
      } else if (ok.record) {
        setDone(ok.record.record_id);
        setDraft(prev => ({ ...emptyMiningDraft, submittedBy: prev.submittedBy }));
        onProposed();
      }
    } catch (exc) {
      setError(t('mining.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(null);
    }
  };

  const activeSet = draft.searcher === 'random' ? (form?.expression_set ?? 'v1') : 'v2';
  const activeFields = draft.searcher === 'random' ? form?.fields : (form?.v2_fields ?? form?.fields);

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="min-w-0 space-y-4">
        <Field label={t('mining.form.searcher')}>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="sf-field"
              value={draft.searcher}
              onChange={e => set('searcher', e.target.value as MiningSearcher)}
            >
              <option value="genetic">{t('mining.form.searcherGenetic')}</option>
              <option value="llm_guided">{t('mining.form.searcherLlm')}</option>
              <option value="random">{t('mining.form.searcherRandom')}</option>
            </select>
            {draft.searcher === 'llm_guided' && (
              <Tag tone={form?.llm_configured ? 'up' : 'warn'}>
                {form?.llm_configured ? t('mining.form.llmReady') : t('mining.form.llmFallbackHint')}
              </Tag>
            )}
          </div>
        </Field>
        <Field label={t('mining.form.name')} hint={t('mining.form.nameHint')}>
          <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
        </Field>
        {draft.searcher === 'llm_guided' && (
          <Field label={t('mining.form.prompt')}>
            <textarea
              className="sf-field text-[13px]"
              rows={2}
              placeholder={t('mining.form.promptPlaceholder')}
              value={draft.prompt}
              onChange={e => set('prompt', e.target.value)}
            />
          </Field>
        )}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('mining.form.budget')}>
            <select className="sf-field" value={String(draft.budget)} onChange={e => set('budget', Number(e.target.value))}>
              {(form?.budgets ?? [50]).map(n => (
                <option key={n} value={String(n)}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t('mining.form.placebo')}>
            <select className="sf-field" value={String(draft.placeboRepeats)} onChange={e => set('placeboRepeats', Number(e.target.value))}>
              {(form?.placebo_repeats ?? [20]).map(n => (
                <option key={n} value={String(n)}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
          {draft.searcher === 'genetic' && (
            <Field label={t('mining.form.generations')}>
              <select className="sf-field" value={String(draft.generations)} onChange={e => set('generations', Number(e.target.value))}>
                {(form?.generations ?? [3, 4, 6]).map(n => (
                  <option key={n} value={String(n)}>
                    {n}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label={t('mining.form.seed', { max: form?.max_seed ?? null })}>
            <input className="sf-field font-code" inputMode="numeric" value={draft.seed} onChange={e => set('seed', e.target.value)} />
          </Field>
        </div>
        <Field label={t('mining.form.hypothesis')}>
          <select className="sf-field" value={draft.hypothesisId} onChange={e => set('hypothesisId', e.target.value)}>
            <option value="">{t('mining.form.hypothesisNone')}</option>
            {hypotheses.map(h => (
              <option key={h.hypothesis_id} value={h.hypothesis_id}>
                {h.hypothesis_id} · {h.statement.slice(0, 60)}
              </option>
            ))}
          </select>
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="sf-btn sf-btn-secondary" disabled={!canCheckMining(draft, form) || busy !== null || !view} onClick={() => void send(true)}>
            {busy === 'check' ? t('mining.form.checking') : t('mining.form.check')}
          </button>
          <button type="button" className="sf-btn sf-btn-action" disabled={!canProposeMining(draft, form) || busy !== null || !view} onClick={() => void send(false)}>
            {busy === 'propose' ? t('mining.form.proposing') : t('mining.form.propose')}
          </button>
        </div>
        {!canProposeMining(draft, form) && !busy && <p className="m-0 text-[13px] text-ink-4">{t('mining.form.needMore')}</p>}
        {error && <ErrorNotice>{error}</ErrorNotice>}
        {checked && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">
              {t('mining.form.checked', {
                trials: typeof checked.trials_at_most === 'number' ? checked.trials_at_most : null,
                now: checked.cost?.trials_now ?? null,
                after: checked.cost?.trials_after ?? null,
                controls: Array.isArray(checked.controls_available) ? (checked.controls_available as string[]).join(', ') : null,
                sha: (checked.spec_sha256 ?? '').slice(0, 12),
              })}
            </span>
          </div>
        )}
        {done && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">{t('mining.form.proposed', { id: done })}</span>
          </div>
        )}
        <RunCostNotice view={view} />
      </div>

      <div className="min-w-0 space-y-2 text-[13px] leading-relaxed text-ink-2">
        <p className="sf-subhead">{t('mining.protocol.title')}</p>
        <p className="m-0">
          {t('mining.protocol.space', {
            size: form?.space_size ?? null,
            set: activeSet,
            fields: activeFields?.join(', ') ?? null,
            windows: form?.windows.join(' / ') ?? null,
          })}
        </p>
        {form && form.examples.length > 0 && (
          <details>
            <summary className="cursor-pointer text-ink-3">{t('mining.protocol.examples')}</summary>
            <ul className="m-0 mt-1 list-none space-y-0.5 p-0">
              {form.examples.map(e => (
                <li key={e}>
                  <Code>{e}</Code>
                </li>
              ))}
            </ul>
          </details>
        )}
        <p className="m-0">{t('mining.protocol.score', { controls: form?.controls.join(', ') ?? null, start: form?.window.start ?? null, end: form?.window.end ?? null })}</p>
        <p className="m-0">{t('mining.protocol.placebo')}</p>
        <p className="m-0">
          {t('mining.protocol.survivors', {
            max: form?.survivors.max ?? null,
            pct: form ? Math.round((1 - form.survivors.p) * 100) : null,
            cap: form?.survivors.correlation_cap ?? null,
            q: form ? Math.round(form.survivors.quantile * 100) : null,
          })}
        </p>
        <p className="m-0 text-warn">{t('mining.protocol.next')}</p>
        <p className="m-0 text-ink-3">{t('mining.protocol.searcher')}</p>
      </div>
    </div>
  );
};

/** The mining form (collapsed until asked for) and the runs. */
export const MiningSection: React.FC<{
  proposals?: FactorProposals | null;
  onUseExpression?: (expression: string, direction: 'long' | 'short', rationale?: string) => void;
}> = ({ proposals = null, onUseExpression }) => {
  const { t } = useI18n();
  const mining = useMiningRuns();
  const [formOpen, setFormOpen] = useState(false);
  const [opsOpen, setOpsOpen] = useState(false);
  const view = mining.data;
  const sets = expressionSets(proposals);
  const defaultSet = sets.includes('v2')
    ? 'v2'
    : (view?.form?.expression_set && sets.includes(view.form.expression_set) ? view.form.expression_set : (sets[0] ?? 'v1'));
  const [opSet, setOpSet] = useState<string>(defaultSet);
  const activeOpSet = sets.includes(opSet) ? opSet : defaultSet;
  const refresh = mining.refresh;
  const busy = anyBusy(view);

  useEffect(() => {
    if (!busy) return undefined;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, refresh]);

  const views: RunViews = {
    summary: record => <MiningSummaryView summary={(record.summary ?? {}) as MiningSummary} />,
    result: (result: RunResult) => <EvidencePackage result={result as unknown as MiningResult} onUseExpression={onUseExpression} />,
    resultLabel: { show: t('mining.result.show'), hide: t('mining.result.hide') },
    nextStep: record => {
      const s = (record.summary ?? {}) as MiningSummary;
      const found = s.verdict === 'CANDIDATES_FOR_FORWARD' && (s.survivors ?? 0) > 0;
      return (
        <NextStepGuide
          badge={t('mining.result.guideBadge')}
          tone={found ? 'up' : 'warn'}
          diagnosis={found ? t('mining.result.guideFound', { n: s.survivors ?? 0 }) : t('mining.result.guideNone')}
          actions={[
            {
              label: t('mining.result.guideToHypotheses'),
              onClick: () => {
                window.location.hash = '#/research/validation';
              },
            },
          ]}
        />
      );
    },
  };

  return (
    <>
      <Panel
        title={t('mining.section.title')}
        meta={t('mining.section.meta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        actions={
          <div className="flex flex-wrap gap-2">
            <button type="button" className="sf-btn sf-btn-quiet" aria-expanded={opsOpen} onClick={() => setOpsOpen(v => !v)}>
              {opsOpen ? t('mining.section.operatorsClose') : t('mining.section.operatorsOpen')}
            </button>
            <button type="button" className="sf-btn sf-btn-secondary" aria-expanded={formOpen} onClick={() => setFormOpen(v => !v)}>
              {formOpen ? t('mining.section.close') : t('mining.section.open')}
            </button>
          </div>
        }
        className="min-w-0"
      >
        <p className="m-0 text-[13px] leading-relaxed text-ink-3">{t('mining.section.operatorsIntro')}</p>
        {opsOpen && (
          <div className="mt-4 space-y-3 rounded border border-border-1 bg-surface-2/40 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[12px] text-ink-3">
                {t('mining.section.operatorsMiningNote', { set: view?.form?.expression_set ?? 'v1' })}
              </span>
              {sets.length > 1 && (
                <div className="sf-seg" role="group" aria-label={t('mining.section.operatorsActiveSet')}>
                  {sets.map(s => (
                    <button key={s} type="button" aria-pressed={activeOpSet === s} onClick={() => setOpSet(s)}>
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <LanguageReference language={languageOf(proposals, activeOpSet)} />
          </div>
        )}
        {formOpen && (
          <div className="mt-4">
            <MiningForm view={view} onProposed={() => void refresh()} />
          </div>
        )}
      </Panel>
      <Panel title={t('mining.section.recordsTitle')} meta={t('mining.section.recordsMeta')} className="min-w-0">
        <RunRecordList
          view={view}
          error={mining.error}
          describe={record => describeMining(t, record.spec as MiningSpec)}
          actions={actions}
          onChanged={() => void refresh()}
          views={views}
        />
      </Panel>
    </>
  );
};
