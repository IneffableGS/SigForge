import React, { useEffect, useState } from 'react';
import { ChevronDown, RefreshCw, Sparkles } from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { useHypothesisRecords } from '../../hooks/useResearchObjects';
import { apiFetch } from '../../utils/api';
import { readRefusal, type Refusal } from '../../utils/factorProposals';
import {
  clearGuidedWorkflow,
  loadGuidedWorkflow,
  saveGuidedWorkflow,
  subscribeGuidedWorkflow,
  type GuidedTarget,
  type GuidedWorkflowState,
} from '../../utils/guidedWorkflow';
import { GuidedWorkflowBanner } from '../proposals/GuidedWorkflowBanner';
import {
  DATA_FAMILIES,
  DIRECTIONS_BY_KIND,
  EXTRA_DATA,
  FREQUENCIES,
  MAX_OTHER_SOURCES,
  PLAN_PATHS,
  SHAPES,
  buildHypothesisBody,
  canRecord,
  emptyHypothesisDraft,
  fitOf,
  isCapabilityId,
  isDataFamily,
  isFrequency,
  isLinkType,
  isPlanPath,
  isShape,
  missingHypothesisFields,
  toggle,
  type DataFamily,
  type ExtraData,
  type Fit,
  type HypothesisDraft,
  type HypothesisRecord,
  type HypothesisView,
  type PlanPath,
} from '../../utils/hypothesisRecords';
import { NO_DATA, factorHref, isoDay, linkedObjectHref } from '../../utils/researchObjects';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Go } from '../ui/Go';
import { Panel } from '../ui/Panel';
import { Tag, type TagTone } from '../ui/Tag';

// Hypothesis records on the Hypotheses & validation page: the form (POST /api/research/hypotheses), the list
// (GET) and "drop" (POST .../drop). There is no edit: a record is never changed after it is written.

const CODES = [
  'INCOMPLETE', 'KIND', 'DIRECTION', 'SOURCE', 'CREATED_BY', 'DATA_FAMILIES', 'FIT', 'PLAN', 'LITERATURE', 'OTHER_SOURCES',
  'DROP', 'HYPOTHESIS_LINKED', 'NOT_OPEN', 'UNKNOWN_RECORD', 'STORE_UNREADABLE',
];

/** A refusal in words: the label of its code when the page has one, then the backend's own wording. */
function refusalText(t: TFunction, r: Refusal): string {
  const label = r.code && CODES.includes(r.code) ? t(`hypotheses.code.${r.code}` as MessageKey) : (r.code ?? `HTTP ${r.status}`);
  return r.message && r.message !== label ? `${label} (${r.message})` : label;
}

const STAGE_TONE: Record<string, TagTone> = { OPEN: 'neutral', QUANTIFIED: 'sim', NO_PATH: 'warn', DROPPED: 'warn' };

/** The capabilities an idea waits for, in words; an id this page has no text for is shown as it is. */
const missingText = (t: TFunction, missing: readonly string[]): string =>
  missing.map(id => (isCapabilityId(id) ? t(`hypotheses.capability.${id}` as MessageKey) : id)).join(t('hypotheses.fit.separator'));

/** What the two fit questions leave open: nothing yet, the paths that can take the idea, or what it waits for. */
const FitNotice: React.FC<{ fit: Fit | null }> = ({ fit }) => {
  const { t } = useI18n();
  if (!fit) return <p className="m-0 text-[13px] text-ink-4">{t('hypotheses.fit.unanswered')}</p>;
  if (fit.paths.length > 0) {
    return <p className="m-0 text-[13px] text-ink-3">{t('hypotheses.fit.paths', { paths: planText(t, fit.paths) })}</p>;
  }
  return (
    <div className="sf-notice" data-tone="warn" role="status">
      <span className="min-w-0 break-words">{t('hypotheses.fit.none', { missing: missingText(t, fit.missing) })}</span>
    </div>
  );
};

const RequiredBadge: React.FC<{ optional?: boolean }> = ({ optional = false }) => {
  const { t } = useI18n();
  return optional ? (
    <span className="ml-1.5 rounded bg-surface-2 px-1.5 py-0.5 text-[11px] font-normal text-ink-4">
      {t('hypotheses.form.optionalBadge')}
    </span>
  ) : (
    <span className="ml-1.5 rounded bg-warn/15 px-1.5 py-0.5 text-[11px] font-medium text-warn">
      * {t('hypotheses.form.requiredBadge')}
    </span>
  );
};

const Field: React.FC<{
  label: string;
  hint?: string;
  required?: boolean;
  optional?: boolean;
  children: React.ReactNode;
}> = ({ label, hint, required = false, optional = false, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">
      {label}
      {required && <RequiredBadge />}
      {!required && optional && <RequiredBadge optional />}
    </span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

function planText(t: TFunction, plan: readonly string[]): string {
  return plan.map(p => (isPlanPath(p) ? t(`hypotheses.path.${p}` as MessageKey) : p)).join(' → ');
}

interface AssistResponse {
  mode: 'llm' | 'rule_fallback';
  llm_configured: boolean;
  model: string | null;
  provider: string | null;
  llm_error: string | null;
  draft: {
    kind: 'factor' | 'strategy';
    direction: string;
    statement: string;
    mechanism: string;
    falsification: string;
    frequency: string;
    shape: string;
    extra_data: string[];
    data_families: string[];
    plan: string[];
    other_sources: { note: string; url?: string | null }[];
  };
  missing_items: string[];
  suggestions: string[];
  next_step: {
    target: GuidedTarget;
    rationale: string;
    prefill: Record<string, unknown>;
  };
}

function targetRoute(target: GuidedTarget): string | null {
  if (target === 'intraday_spec' || target === 'strategy_spec') return '#/models/backtests';
  if (target === 'factor_proposal') return '#/research/discovery';
  return null;
}

function targetLabel(t: TFunction, target: GuidedTarget): string {
  if (target === 'intraday_spec') return t('hypotheses.form.assist.guidedTargetIntraday');
  if (target === 'strategy_spec') return t('hypotheses.form.assist.guidedTargetWeekly');
  return t('hypotheses.form.assist.guidedTargetFactor');
}

const HypothesisForm: React.FC<{
  view: HypothesisView | null;
  onRecorded: () => void;
  guided?: GuidedWorkflowState | null;
}> = ({ view, onRecorded, guided }) => {
  const { t, locale } = useI18n();
  const [draft, setDraft] = useState<HypothesisDraft>(emptyHypothesisDraft);
  const [ideaText, setIdeaText] = useState('');
  const [appliedRevisionKey, setAppliedRevisionKey] = useState<string | null>(null);
  const [assistBusy, setAssistBusy] = useState(false);
  const [assistError, setAssistError] = useState<string | null>(null);
  const [assistResult, setAssistResult] = useState<AssistResponse | null>(null);
  const [guidedDone, setGuidedDone] = useState<(GuidedWorkflowState & { noPath?: boolean }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof HypothesisDraft>(key: K, value: HypothesisDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setDone(null);
  };

  useEffect(() => {
    if (!guided || guided.target !== 'hypothesis_revision') return;
    const key = `${guided.updatedAt}:${guided.sourceRecord?.id ?? ''}`;
    if (appliedRevisionKey === key) return;
    const p = guided.prefill ?? {};
    const kind = p.kind === 'factor' ? 'factor' : 'strategy';
    const allowed = DIRECTIONS_BY_KIND[kind] as readonly string[];
    const direction = (allowed.includes(String(p.direction ?? '')) ? String(p.direction) : allowed[0]) as HypothesisDraft['direction'];
    const freq = isFrequency(String(p.frequency ?? '')) ? (String(p.frequency) as HypothesisDraft['frequency']) : 'intraday';
    const shp = isShape(String(p.shape ?? '')) ? (String(p.shape) as HypothesisDraft['shape']) : 'event';
    setIdeaText(guided.ideaText || '');
    setDraft(prev => ({
      ...prev,
      kind,
      direction,
      frequency: freq,
      shape: shp,
      families: prev.families.length > 0 ? prev.families : ['price'],
      extraData: freq === 'intraday' && shp !== 'cross_section' ? ['intraday_bars'] : [],
      plan: kind === 'factor' ? ['factor_screen'] : ['exploration_backtest'],
      statement: typeof p.statement === 'string' ? p.statement : guided.statement || prev.statement,
      mechanism: typeof p.mechanism === 'string' ? p.mechanism : guided.rationale || prev.mechanism,
      falsification: typeof p.falsification === 'string' ? p.falsification : prev.falsification,
      supersedes: typeof p.supersedes === 'string' ? p.supersedes : (guided.supersedesHypothesisId ?? prev.supersedes),
    }));
    setAppliedRevisionKey(key);
    setDone(null);
    setError(null);
  }, [guided, appliedRevisionKey]);
  const literature = view?.literature ?? [];
  const familyFacts = (family: string) => view?.families.find(f => f.family === family);
  const fit = fitOf(view, draft);
  const missing = missingHypothesisFields(draft, fit);
  const directions = DIRECTIONS_BY_KIND[draft.kind] as readonly string[];
  const setSource = (i: number, key: 'note' | 'url', value: string) =>
    set('otherSources', draft.otherSources.map((s, k) => (k === i ? { ...s, [key]: value } : s)));

  const analyzeIdea = async () => {
    if (!ideaText.trim()) {
      setAssistError(t('hypotheses.form.assist.emptyError'));
      return;
    }
    setAssistBusy(true);
    setAssistError(null);
    setDone(null);
    setGuidedDone(null);
    try {
      const res = await apiFetch('/api/research/hypotheses/assist', {
        method: 'POST',
        ...jsonBody({ idea_text: ideaText.trim(), locale: locale.startsWith('en') ? 'en' : 'zh' }),
      });
      const data = (await res.json().catch(() => null)) as AssistResponse | { detail?: string } | null;
      if (!res.ok || !data || !('draft' in data)) {
        const msg = data && 'detail' in data && data.detail ? String(data.detail) : `HTTP ${res.status}`;
        setAssistError(t('hypotheses.form.assist.failed', { error: msg }));
        return;
      }
      setAssistResult(data);
      const d = data.draft;
      const kind = d.kind === 'factor' ? 'factor' : 'strategy';
      const allowed = DIRECTIONS_BY_KIND[kind] as readonly string[];
      const direction = (allowed.includes(d.direction) ? d.direction : allowed[0]) as HypothesisDraft['direction'];
      const extraData = d.extra_data.filter((x): x is ExtraData => (EXTRA_DATA as readonly string[]).includes(x));
      const families = d.data_families.filter((f): f is DataFamily => isDataFamily(f));
      const plan = d.plan.filter((p): p is PlanPath => isPlanPath(p));
      const otherSources = d.other_sources
        .filter(s => s && typeof s.note === 'string' && s.note.trim())
        .map(s => ({ note: s.note, url: typeof s.url === 'string' ? s.url : '' }));

      setDraft(prev => ({
        ...prev,
        kind,
        direction,
        statement: d.statement || prev.statement,
        mechanism: d.mechanism || prev.mechanism,
        falsification: d.falsification || prev.falsification,
        frequency: isFrequency(d.frequency) ? d.frequency : prev.frequency,
        shape: isShape(d.shape) ? d.shape : prev.shape,
        extraData,
        families: families.length > 0 ? families : prev.families,
        plan,
        otherSources,
      }));
      saveGuidedWorkflow({
        ideaText: ideaText.trim(),
        hypothesisId: null,
        statement: d.statement,
        direction,
        target: data.next_step.target,
        rationale: data.next_step.rationale,
        missingItems: data.missing_items,
        suggestions: data.suggestions,
        prefill: data.next_step.prefill ?? {},
        mode: data.mode,
        model: data.model,
        updatedAt: new Date().toISOString(),
      });
    } catch (exc) {
      setAssistError(t('hypotheses.form.assist.failed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setAssistBusy(false);
    }
  };

  const record = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const res = await apiFetch('/api/research/hypotheses', { method: 'POST', ...jsonBody(buildHypothesisBody(draft, fit)) });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('hypotheses.form.refused', { what: refusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      const createdId = (body as { hypothesis?: { hypothesis_id?: string } } | null)?.hypothesis?.hypothesis_id ?? null;
      setDone(createdId);
      const draftTarget: GuidedTarget =
        draft.kind === 'factor'
          ? 'factor_proposal'
          : draft.frequency === 'intraday'
          ? 'intraday_spec'
          : 'strategy_spec';
      const assistTarget = assistResult?.next_step.target;
      const inferredTarget: GuidedTarget =
        assistTarget && assistTarget !== 'none'
          ? assistTarget
          : draftTarget;
      if (createdId) {
        const noPath = !!fit && fit.paths.length === 0;
        const state: GuidedWorkflowState = {
          ideaText: ideaText.trim(),
          hypothesisId: createdId,
          statement: draft.statement.trim(),
          direction: draft.direction,
          target: inferredTarget,
          rationale:
            (assistResult?.next_step.rationale && assistTarget !== 'none' ? assistResult.next_step.rationale : null) ??
            draft.statement.trim(),
          missingItems: assistResult?.missing_items ?? [],
          suggestions: assistResult?.suggestions ?? [],
          prefill: {
            ...(assistResult?.next_step.prefill ?? {}),
            name: (assistResult?.next_step.prefill?.name as string | undefined) || draft.statement.trim().slice(0, 64),
          },
          mode: assistResult?.mode ?? 'rule_fallback',
          model: assistResult?.model ?? null,
          updatedAt: new Date().toISOString(),
        };
        saveGuidedWorkflow(state);
        setGuidedDone({ ...state, noPath });
      }
      setDraft(emptyHypothesisDraft);
      onRecorded();
    } catch (exc) {
      setError(t('hypotheses.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-2">
      <div className="min-w-0 space-y-3 rounded-lg border border-tide/35 bg-tide/5 p-4 lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-ink">
            <span>{t('hypotheses.form.assist.title')}</span>
          </div>
          {assistResult && (
            <Tag tone={assistResult.mode === 'llm' ? 'up' : assistResult.llm_configured ? 'warn' : 'sim'}>
              {assistResult.mode === 'llm'
                ? t('hypotheses.form.assist.modeLlm', { model: assistResult.model ?? 'LLM' })
                : assistResult.llm_configured
                ? t('hypotheses.form.assist.modeLlmFailed', { model: assistResult.model ?? 'LLM' })
                : t('hypotheses.form.assist.modeFallback')}
            </Tag>
          )}
        </div>
        <p className="m-0 text-[12px] text-ink-3">{t('hypotheses.form.assist.hint')}</p>
        <textarea
          className="sf-field text-[13px]"
          rows={4}
          placeholder={t('hypotheses.form.assist.placeholder')}
          value={ideaText}
          onChange={e => setIdeaText(e.target.value)}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="sf-btn sf-btn-action" disabled={assistBusy || !ideaText.trim()} onClick={() => void analyzeIdea()}>
            <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{assistBusy ? t('hypotheses.form.assist.running') : t('hypotheses.form.assist.run')}</span>
          </button>
          {ideaText && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary"
              disabled={assistBusy}
              onClick={() => {
                setIdeaText('');
                setAssistResult(null);
                setAssistError(null);
              }}
            >
              {t('hypotheses.form.assist.clear')}
            </button>
          )}
        </div>
        {assistError && <ErrorNotice>{assistError}</ErrorNotice>}
        {assistResult?.llm_error && (
          <div className="sf-notice text-[12px]" data-tone="warn" role="status">
            <span className="min-w-0 break-all">{assistResult.llm_error}</span>
          </div>
        )}
        {assistResult && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 rounded border border-border-1 bg-surface-1 p-3 text-[12px]">
            <div className="space-y-1">
              <div className="font-semibold text-warn">{t('hypotheses.form.assist.missingTitle')}</div>
              <ul className="m-0 pl-4 space-y-0.5 text-ink-2">
                {assistResult.missing_items.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
            <div className="space-y-1.5">
              <div className="font-semibold text-tide">{t('hypotheses.form.assist.suggestionsTitle')}</div>
              <ul className="m-0 pl-4 space-y-0.5 text-ink-3">
                {assistResult.suggestions.map((s, idx) => (
                  <li key={idx}>{s}</li>
                ))}
              </ul>
              {assistResult.next_step.rationale && (
                <p className="m-0 pt-1 text-ink font-medium">
                  {t('hypotheses.form.assist.nextStepPreview', { rationale: assistResult.next_step.rationale })}
                </p>
              )}
            </div>
          </div>
        )}
      </div>

      <div className="min-w-0 space-y-3 rounded border border-border-1 bg-surface-2/40 p-3.5 lg:col-span-2">
        <div className="text-[13px] font-semibold text-ink">{t('hypotheses.form.compare.title')}</div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="rounded border border-border-1 bg-surface-1 p-2.5 text-[12px] leading-relaxed text-ink-3">
            <div className="mb-1 font-medium text-ink">{t('hypotheses.form.compare.factorTitle')}</div>
            <p className="m-0">{t('hypotheses.form.compare.factorDesc')}</p>
          </div>
          <div className="rounded border border-border-1 bg-surface-1 p-2.5 text-[12px] leading-relaxed text-ink-3">
            <div className="mb-1 font-medium text-ink">{t('hypotheses.form.compare.strategyTitle')}</div>
            <p className="m-0">{t('hypotheses.form.compare.strategyDesc')}</p>
          </div>
        </div>
        <p className="m-0 text-[12px] text-ink-3">{t('hypotheses.form.compare.howTo')}</p>
        <p className="m-0 text-[12px] text-warn">{t('hypotheses.form.requiredGuide')}</p>
      </div>

      <div className="min-w-0 space-y-4">
        <Field label={t('hypotheses.form.kind')} required>
          <select
            className="sf-field"
            value={draft.kind}
            onChange={e => {
              // the two kinds speak of direction differently: the choice starts over with the kind
              const kind = e.target.value === 'strategy' ? 'strategy' : 'factor';
              setDraft(prev => ({ ...prev, kind, direction: DIRECTIONS_BY_KIND[kind][0] }));
            }}
          >
            <option value="factor">{t('hypotheses.form.kindFactor')}</option>
            <option value="strategy">{t('hypotheses.form.kindStrategy')}</option>
          </select>
        </Field>
        <Field label={t('hypotheses.form.statement')} hint={t('hypotheses.form.statementHint')} required>
          <textarea className="sf-field" rows={2} value={draft.statement} onChange={e => set('statement', e.target.value)} />
        </Field>
        <Field label={t('hypotheses.form.mechanism')} hint={t('hypotheses.form.mechanismHint')} required>
          <textarea className="sf-field" rows={2} value={draft.mechanism} onChange={e => set('mechanism', e.target.value)} />
        </Field>
        <Field label={t('hypotheses.form.direction')} hint={t(`hypotheses.form.directionHint.${draft.kind}` as MessageKey)} required>
          <select
            className="sf-field"
            value={draft.direction}
            onChange={e => {
              const picked = directions.find(d => d === e.target.value);
              if (picked) set('direction', picked as HypothesisDraft['direction']);
            }}
          >
            {directions.map(d => (
              <option key={d} value={d}>
                {t(`hypotheses.direction.${d}` as MessageKey)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('hypotheses.form.falsification')} hint={t('hypotheses.form.falsificationHint')} required>
          <textarea className="sf-field" rows={2} value={draft.falsification} onChange={e => set('falsification', e.target.value)} />
        </Field>
      </div>

      <div className="min-w-0 space-y-4">
        <fieldset className="m-0 min-w-0 space-y-2 border-0 p-0">
          <legend className="p-0 text-[13px] text-ink-2">
            {t('hypotheses.fit.title')}
            <RequiredBadge />
          </legend>
          <span className="block text-[12px] text-ink-4">{t('hypotheses.fit.hint')}</span>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Field label={t('hypotheses.fit.frequency')} required>
              <select className="sf-field" value={draft.frequency} onChange={e => set('frequency', isFrequency(e.target.value) ? e.target.value : '')}>
                <option value="">{t('hypotheses.fit.choose')}</option>
                {FREQUENCIES.map(f => (
                  <option key={f} value={f}>
                    {t(`hypotheses.frequency.${f}` as MessageKey)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t('hypotheses.fit.shape')} required>
              <select className="sf-field" value={draft.shape} onChange={e => set('shape', isShape(e.target.value) ? e.target.value : '')}>
                <option value="">{t('hypotheses.fit.choose')}</option>
                {SHAPES.map(s => (
                  <option key={s} value={s}>
                    {t(`hypotheses.shape.${s}` as MessageKey)}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <div className="space-y-1">
            <span className="block text-[13px] text-ink-2">
              {t('hypotheses.fit.extra')}
              <RequiredBadge optional />
            </span>
            {EXTRA_DATA.map(x => (
              <label key={x} className="flex items-start gap-2 text-[14px] text-ink-2">
                <input type="checkbox" className="mt-1" checked={draft.extraData.includes(x)} onChange={() => set('extraData', toggle(draft.extraData, x))} />
                <span className="min-w-0">{t(`hypotheses.extra.${x}` as MessageKey)}</span>
              </label>
            ))}
          </div>
          <FitNotice fit={fit} />
        </fieldset>
        <fieldset className="m-0 min-w-0 space-y-1.5 border-0 p-0">
          <legend className="p-0 text-[13px] text-ink-2">
            {t('hypotheses.form.families')}
            <RequiredBadge />
          </legend>
          {DATA_FAMILIES.map(family => {
            const facts = familyFacts(family);
            return (
              <label key={family} className="flex items-start gap-2 text-[14px] text-ink-2">
                <input type="checkbox" className="mt-1" checked={draft.families.includes(family)} onChange={() => set('families', toggle(draft.families, family))} />
                <span className="min-w-0">
                  {t(`hypotheses.family.${family}` as MessageKey)}
                  <span className="block text-[12px] text-ink-4">
                    {t('hypotheses.form.familiesHint', {
                      family: t(`hypotheses.family.${family}` as MessageKey),
                      start: facts?.discovery_start ?? null,
                      rows: facts?.usage_rows ?? null,
                    })}
                  </span>
                </span>
              </label>
            );
          })}
        </fieldset>
        <fieldset className="m-0 min-w-0 space-y-1.5 border-0 p-0">
          <legend className="p-0 text-[13px] text-ink-2">
            {t('hypotheses.form.plan')}
            {(!fit || fit.paths.length > 0) && <RequiredBadge />}
          </legend>
          <span className="block text-[12px] text-ink-4">{t('hypotheses.form.planHint')}</span>
          {PLAN_PATHS.map(path => {
            const offered = !!fit && fit.paths.includes(path);
            return (
              <label key={path} className={`flex items-start gap-2 text-[14px] ${offered ? 'text-ink-2' : 'text-ink-4'}`}>
                <input
                  type="checkbox"
                  className="mt-1"
                  disabled={!offered}
                  checked={offered && draft.plan.includes(path)}
                  onChange={() => set('plan', toggle(draft.plan, path))}
                />
                <span className="min-w-0">
                  {t(`hypotheses.path.${path}` as MessageKey)}
                  <span className="block text-[12px] text-ink-4">{t(`hypotheses.pathRule.${path}` as MessageKey)}</span>
                </span>
              </label>
            );
          })}
          <span className="block text-[13px] text-ink-3">
            {fit && fit.paths.length === 0
              ? t('hypotheses.form.planEmpty')
              : t('hypotheses.form.planOrder', {
                  order: draft.plan.some(p => fit?.paths.includes(p))
                    ? planText(t, draft.plan.filter(p => fit?.paths.includes(p)))
                    : t('hypotheses.form.planNone'),
                })}
          </span>
        </fieldset>
        <Field label={t('hypotheses.form.literature')} hint={literature.length ? t('hypotheses.form.literatureHint') : t('hypotheses.form.literatureNone')}>
          <select
            multiple
            size={5}
            className="sf-field"
            value={draft.literature}
            disabled={!literature.length}
            onChange={e => set('literature', Array.from(e.target.selectedOptions, o => o.value))}
          >
            {literature.map(p => (
              <option key={p.paper_id} value={p.paper_id}>
                {p.title} ({p.paper_id})
              </option>
            ))}
          </select>
        </Field>
        <fieldset className="m-0 min-w-0 space-y-1.5 border-0 p-0">
          <legend className="p-0 text-[13px] text-ink-2">{t('hypotheses.form.otherSources')}</legend>
          <span className="block text-[12px] text-ink-4">{t('hypotheses.form.otherSourcesHint')}</span>
          {draft.otherSources.map((s, i) => (
            <div key={i} className="grid grid-cols-1 gap-2 md:grid-cols-[2fr_2fr_auto]">
              <input
                className="sf-field"
                placeholder={t('hypotheses.form.sourceNote')}
                aria-label={t('hypotheses.form.sourceNote')}
                value={s.note}
                onChange={e => setSource(i, 'note', e.target.value)}
              />
              <input
                className="sf-field"
                placeholder="https://"
                aria-label={t('hypotheses.form.sourceUrl')}
                value={s.url}
                onChange={e => setSource(i, 'url', e.target.value)}
              />
              <button type="button" className="sf-btn sf-btn-secondary" onClick={() => set('otherSources', draft.otherSources.filter((_, k) => k !== i))}>
                {t('hypotheses.form.sourceRemove')}
              </button>
            </div>
          ))}
          {draft.otherSources.length < MAX_OTHER_SOURCES && (
            <button type="button" className="sf-btn sf-btn-secondary" onClick={() => set('otherSources', [...draft.otherSources, { note: '', url: '' }])}>
              {t('hypotheses.form.sourceAdd')}
            </button>
          )}
        </fieldset>
        <Field label={t('hypotheses.form.supersedes')} hint={t('hypotheses.form.supersedesHint')} optional>
          <input className="sf-field font-code" placeholder="HY-" value={draft.supersedes} onChange={e => set('supersedes', e.target.value)} />
        </Field>
      </div>

      <div className="min-w-0 space-y-2 lg:col-span-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={!canRecord(draft, fit) || busy || !view} onClick={() => void record()}>
          {busy ? t('hypotheses.form.recording') : t('hypotheses.form.record')}
        </button>
        {!canRecord(draft, fit) && !busy && !done && (
          <p className="text-[13px] text-warn">
            {missing.length > 0
              ? t('hypotheses.form.missingPrefix', {
                  fields: missing.map(k => t(`hypotheses.form.missingLabel.${k}` as MessageKey)).join(t('hypotheses.form.missingSeparator')),
                })
              : t('hypotheses.form.needMore')}
          </p>
        )}
        {error && <ErrorNotice>{error}</ErrorNotice>}
        {done && (
          <div className="space-y-3">
            <div className="sf-notice" data-tone="up" role="status">
              <span className="min-w-0 break-words">{t('hypotheses.form.recorded', { id: done })}</span>
            </div>
            {guidedDone && targetRoute(guidedDone.target) && (
              <div className="rounded-lg border border-up/40 bg-up/5 p-3.5 space-y-2">
                <div className="text-[13px] font-semibold text-ink">{t('hypotheses.form.assist.guidedTitle')}</div>
                <p className="m-0 text-[12px] text-ink-2">
                  {t('hypotheses.form.assist.guidedBody', { id: done, target: targetLabel(t, guidedDone.target) })}
                </p>
                {guidedDone.noPath && (
                  <p className="m-0 text-[12px] text-warn">{t('hypotheses.form.assist.guidedNoPathHint')}</p>
                )}
                <div className="pt-0.5">
                  <Go
                    to={targetRoute(guidedDone.target)!}
                    arrow={false}
                    className="sf-btn sf-btn-action inline-flex items-center no-underline"
                  >
                    {t('hypotheses.form.assist.guidedCta')}
                  </Go>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

const DropControl: React.FC<{
  record: HypothesisRecord;
  onDropped: () => void;
  initiallyConfirming?: boolean;
  onDismiss?: () => void;
}> = ({ record, onDropped, initiallyConfirming = false, onDismiss }) => {
  const { t } = useI18n();
  const [confirming, setConfirming] = useState(initiallyConfirming);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = encodeURIComponent(record.hypothesis_id);

  const drop = async () => {
    setBusy(true);
    setError(null);
    try {
      const by = record.created_by || 'owner';
      const reason = t('hypotheses.drop.defaultReason');
      const res = await apiFetch(`/api/research/hypotheses/${id}/drop`, { method: 'POST', ...jsonBody({ by, reason }) });
      if (!res.ok) {
        setError(t('hypotheses.drop.refused', { what: refusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      setConfirming(false);
      onDropped();
    } catch (exc) {
      setError(t('hypotheses.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  if (!confirming) {
    return (
      <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setConfirming(true)}>
        {t('hypotheses.drop.open')}
      </button>
    );
  }
  return (
    <div className="min-w-[12rem] space-y-2 rounded border border-warn/40 bg-warn/5 p-2">
      <p className="m-0 text-[12px] text-ink-2">{t('hypotheses.drop.confirmPrompt')}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="sf-btn sf-btn-action sf-btn-sm" disabled={busy} onClick={() => void drop()}>
          {busy ? t('hypotheses.drop.working') : t('hypotheses.drop.confirm')}
        </button>
        <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" disabled={busy} onClick={() => (onDismiss ? onDismiss() : setConfirming(false))}>
          {t('hypotheses.drop.cancel')}
        </button>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}
    </div>
  );
};

const DeleteHypothesisModal: React.FC<{
  record: HypothesisRecord | null;
  onClose: () => void;
  onDeleted: () => void;
}> = ({ record, onClose, onDeleted }) => {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!record) return null;
  const id = encodeURIComponent(record.hypothesis_id);

  const confirmDelete = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/research/hypotheses/${id}`, { method: 'DELETE' });
      if (!res.ok) {
        setError(t('hypotheses.del.refused', { what: refusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      onClose();
      onDeleted();
    } catch (exc) {
      setError(t('hypotheses.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sf-delete-hypothesis-title"
    >
      <div className="w-full max-w-md rounded-lg border border-border-1 bg-surface-1 p-5 shadow-xl space-y-4">
        <h3 id="sf-delete-hypothesis-title" className="m-0 text-[16px] font-semibold text-ink">
          {t('hypotheses.del.title', { id: record.hypothesis_id })}
        </h3>
        <div className="rounded border border-border-1 bg-inset p-3 text-[13px] text-ink-2 break-words">
          {record.statement}
        </div>
        <p className="m-0 text-[13px] leading-relaxed text-warn">{t('hypotheses.del.body')}</p>
        {error && <ErrorNotice>{error}</ErrorNotice>}
        <div className="flex flex-wrap justify-end gap-2 pt-1">
          <button type="button" className="sf-btn sf-btn-secondary" disabled={busy} onClick={onClose}>
            {t('hypotheses.del.cancel')}
          </button>
          <button type="button" className="sf-btn sf-btn-action" disabled={busy} onClick={() => void confirmDelete()}>
            {busy ? t('hypotheses.del.working') : t('hypotheses.del.confirm')}
          </button>
        </div>
      </div>
    </div>
  );
};

const HypothesisActions: React.FC<{
  record: HypothesisRecord;
  onCarry: () => void;
  onDelete: () => void;
  onDropped: () => void;
}> = ({ record, onCarry, onDelete, onDropped }) => {
  const { t } = useI18n();
  const [mode, setMode] = useState<'idle' | 'menu' | 'drop'>('idle');
  const linked = record.links.length > 0;
  return (
    <div className="flex min-w-[11rem] flex-col items-stretch gap-2">
      <button type="button" className="sf-btn sf-btn-action sf-btn-sm" onClick={onCarry}>
        {t('hypotheses.list.carryNext')}
      </button>
      {mode === 'idle' && (
        <button type="button" className="sf-btn sf-btn-quiet sf-btn-sm self-start" onClick={() => setMode('menu')}>
          {t('hypotheses.list.more')}
        </button>
      )}
      {mode === 'menu' && (
        <div className="sf-well space-y-2">
          <p className="m-0 text-[12px] leading-relaxed text-ink-3">{t('hypotheses.list.moreHint')}</p>
          <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm w-full" onClick={() => setMode('drop')}>
            {t('hypotheses.drop.open')}
          </button>
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm w-full text-down"
            disabled={linked}
            title={linked ? t('hypotheses.del.linkedHint') : undefined}
            onClick={onDelete}
          >
            {t('hypotheses.del.open')}
          </button>
          <button type="button" className="sf-btn sf-btn-quiet sf-btn-sm w-full" onClick={() => setMode('idle')}>
            {t('hypotheses.drop.cancel')}
          </button>
        </div>
      )}
      {mode === 'drop' && (
        <DropControl record={record} onDropped={onDropped} initiallyConfirming onDismiss={() => setMode('idle')} />
      )}
    </div>
  );
};

const LinkList: React.FC<{ record: HypothesisRecord }> = ({ record }) => {
  const { t } = useI18n();
  if (record.links.length === 0) return <span className="text-ink-4">{t('hypotheses.list.noLinks')}</span>;
  return (
    <ul className="m-0 list-none space-y-0.5 p-0">
      {record.links.map((link, i) => {
        const href = linkedObjectHref(link.type, link.id);
        return (
          <li key={`${link.type}:${link.id ?? i}`} className="break-all">
            <span className="text-ink-3">{isLinkType(link.type) ? t(`hypotheses.list.link.${link.type}` as MessageKey) : link.type} </span>
            {href && link.id ? (
              <Go to={href} arrow={false} className="font-code">{link.id}</Go>
            ) : (
              <code className="font-code">{link.id ?? NO_DATA}</code>
            )}
            {link.status && <span className="text-ink-4"> · {link.status}</span>}
            {link.entry_id && link.status === 'APPROVED' && (
              <>
                {' '}
                <Go to={factorHref(link.entry_id)} arrow={false} className="font-code">
                  {link.entry_id}
                </Go>
              </>
            )}
          </li>
        );
      })}
    </ul>
  );
};

/** The form (collapsed until asked for) and the recorded hypotheses. `onChanged` lets the page re-read anything else it shows. */
export const HypothesisSection: React.FC<{ onChanged: () => void }> = ({ onChanged }) => {
  const { t } = useI18n();
  const records = useHypothesisRecords();
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const [formOpen, setFormOpen] = useState(() => guided?.target === 'hypothesis_revision');
  useEffect(() => {
    if (guided?.target === 'hypothesis_revision') setFormOpen(true);
  }, [guided]);
  const [deleting, setDeleting] = useState<HypothesisRecord | null>(null);
  const view = records.data;
  const live = (view?.hypotheses ?? []).filter(h => h.status !== 'DROPPED');
  const stageCounts = { OPEN: 0, QUANTIFIED: 0, NO_PATH: 0 };
  for (const h of live) {
    if (h.stage === 'QUANTIFIED') stageCounts.QUANTIFIED += 1;
    else if (h.stage === 'NO_PATH') stageCounts.NO_PATH += 1;
    else if (h.stage === 'OPEN') stageCounts.OPEN += 1;
  }
  const dropped = (view?.hypotheses ?? []).filter(h => h.status === 'DROPPED');
  const changed = () => {
    void records.refresh();
    onChanged();
  };
  const unreadable = records.error ?? view?.detail ?? null;
  const carryRowToNext = (h: HypothesisRecord) => {
    const target: GuidedTarget =
      h.kind === 'factor'
        ? 'factor_proposal'
        : h.frequency === 'intraday'
        ? 'intraday_spec'
        : 'strategy_spec';
    const text = `${h.statement} ${h.mechanism}`.toUpperCase();
    const symMatch = text.match(/\b(BTC|ETH|SOL|BNB|XRP|DOGE|ADA|AVAX|LINK|DOT)(USDT)?\b/);
    const sym = symMatch ? `${symMatch[1]}USDT` : undefined;
    const isDiv = /\u80cc\u79bb|DIVERGENCE|FIB|23\.6/.test(text);
    const isMa = /\u5747\u7ebf|MA20|MA50|\u91d1\u53c9|\u6b7b\u53c9|EMA|SMA/.test(text);
    const strategyId = isDiv ? 'divergence_reversal' : isMa ? 'ma_crossover_intraday' : 'configurable_ta_rule';
    const tf = /\b1M\b|1\u5206\u949f/.test(text) ? 1 : /\b15M\b|15\u5206\u949f/.test(text) ? 15 : 5;
    saveGuidedWorkflow({
      ideaText: h.statement,
      hypothesisId: h.hypothesis_id,
      statement: h.statement,
      direction: h.direction,
      target,
      rationale: h.statement,
      missingItems: [],
      suggestions: [],
      prefill: {
        name: h.statement.slice(0, 64),
        ...(sym ? { symbol: sym } : {}),
        ...(target === 'intraday_spec'
          ? { strategy_id: strategyId, exec_timeframe_minutes: tf, divergence_timeframe_minutes: tf }
          : {}),
      },
      mode: 'rule_fallback',
      model: null,
      updatedAt: new Date().toISOString(),
    });
  };

  return (
    <>
      <GuidedWorkflowBanner
        state={guided}
        expectedTargets={['hypothesis_revision']}
        onClear={() => clearGuidedWorkflow()}
      />

      <Panel
        title={t('hypotheses.form.title')}
        meta={t('hypotheses.form.meta')}
        className="min-w-0"
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" aria-expanded={formOpen} onClick={() => setFormOpen(v => !v)}>
            {formOpen ? t('hypotheses.form.close') : t('hypotheses.form.open')}
          </button>
        }
      >
        {formOpen && <HypothesisForm view={view} onRecorded={changed} guided={guided} />}
      </Panel>

      <Panel
        title={t('hypotheses.list.title')}
        marks
        badge={
          <>
            {stageCounts.OPEN > 0 && <Tag>{t('hypotheses.list.metaOpen', { n: stageCounts.OPEN })}</Tag>}
            {stageCounts.QUANTIFIED > 0 && <Tag tone="sim">{t('hypotheses.list.metaQuantified', { n: stageCounts.QUANTIFIED })}</Tag>}
            {stageCounts.NO_PATH > 0 && <Tag tone="warn">{t('hypotheses.list.metaNoPath', { n: stageCounts.NO_PATH })}</Tag>}
          </>
        }
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" onClick={() => void records.refresh()} disabled={records.loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${records.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            {records.loading ? t('common.research.reading') : t('common.research.reload')}
          </button>
        }
        className="min-w-0"
      >
        {unreadable && <ErrorNotice>{t('hypotheses.list.unreadable', { detail: unreadable })}</ErrorNotice>}
        {view && !unreadable && live.length === 0 && dropped.length === 0 && <p className="sf-empty">{t('hypotheses.list.empty')}</p>}
        {live.length > 0 && (
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('hypotheses.list.col.statement')}</th>
                  <th>{t('hypotheses.list.col.plan')}</th>
                  <th>{t('hypotheses.list.col.links')}</th>
                  <th>{t('hypotheses.list.col.stage')}</th>
                  <th>{t('hypotheses.list.col.action')}</th>
                </tr>
              </thead>
              <tbody>
                {live.map(h => (
                  <tr key={h.hypothesis_id}>
                    <td className="min-w-[16rem] align-top">
                      <p className="m-0 text-ink">{h.statement}</p>
                      {h.falsification.trim() !== '' && (
                        <p className="m-0 text-[13px] text-ink-3">{t('hypotheses.list.falsification', { text: h.falsification })}</p>
                      )}
                      {h.other_sources.length > 0 && (
                        <p className="m-0 break-words text-[12px] text-ink-4">
                          {t('hypotheses.list.otherSources', { text: h.other_sources.map(s => (s.url ? `${s.note} (${s.url})` : s.note)).join('; ') })}
                        </p>
                      )}
                      <p className="m-0 text-[12px] text-ink-4">
                        {h.hypothesis_id}
                        {' · '}
                        {t('hypotheses.list.recordedAt', { at: isoDay(h.created_at) })}
                        {h.supersedes ? ` · ${t('hypotheses.list.supersedes', { id: h.supersedes })}` : ''}
                      </p>
                    </td>
                    <td className="min-w-[10rem] align-top text-[13px]">
                      {h.plan.length > 0 ? planText(t, h.plan) : <span className="text-ink-4">{NO_DATA}</span>}
                      {h.fit && h.fit.missing.length > 0 && (
                        <p className="m-0 text-[12px] text-ink-3">{t('hypotheses.list.waitsFor', { missing: missingText(t, h.fit.missing) })}</p>
                      )}
                    </td>
                    <td className="min-w-[12rem] align-top text-[13px]">
                      <LinkList record={h} />
                    </td>
                    <td className="whitespace-nowrap align-top">
                      <Tag tone={STAGE_TONE[h.stage] ?? 'neutral'}>
                        {h.stage in STAGE_TONE ? t(`hypotheses.list.stage.${h.stage}` as MessageKey) : h.stage}
                      </Tag>
                    </td>
                    <td className="align-top">
                      <HypothesisActions
                        record={h}
                        onCarry={() => {
                          carryRowToNext(h);
                          window.location.hash = h.kind === 'factor' ? '#/research/discovery' : '#/models/backtests';
                        }}
                        onDelete={() => setDeleting(h)}
                        onDropped={changed}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {dropped.length > 0 && (
          <details className="group mt-4">
            <summary className="flex cursor-pointer list-none items-center gap-1.5 [&::-webkit-details-marker]:hidden">
              <ChevronDown className="h-3.5 w-3.5 text-ink-4 transition-transform group-open:rotate-180" aria-hidden="true" />
              <h4 className="sf-subhead">{t('hypotheses.list.dropped', { n: dropped.length })}</h4>
            </summary>
            <ul className="sf-rows mt-2">
              {dropped.map(h => (
                <li key={h.hypothesis_id} className="space-y-1 py-3 text-[13px] first:pt-0">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <div className="flex flex-wrap items-baseline gap-x-3 min-w-0">
                      <code className="font-code text-ink">{h.hypothesis_id}</code>
                      <span className="min-w-0 text-ink-2">{h.statement}</span>
                    </div>
                    <button
                      type="button"
                      className="sf-btn sf-btn-secondary sf-btn-sm text-down shrink-0"
                      disabled={h.links.length > 0}
                      title={h.links.length > 0 ? t('hypotheses.del.linkedHint') : undefined}
                      onClick={() => setDeleting(h)}
                    >
                      {t('hypotheses.del.open')}
                    </button>
                  </div>
                  <p className="m-0 text-ink-3">
                    {t('hypotheses.list.dropReasonAt', { at: h.dropped_at ? isoDay(h.dropped_at) : null, reason: h.drop_reason })}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        )}
      </Panel>

      <DeleteHypothesisModal record={deleting} onClose={() => setDeleting(null)} onDeleted={changed} />
    </>
  );
};
