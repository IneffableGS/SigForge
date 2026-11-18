import React, { useState } from 'react';
import { ChevronDown } from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { useHypothesisRecords } from '../../hooks/useResearchObjects';
import { apiFetch } from '../../utils/api';
import { readRefusal, type Refusal } from '../../utils/factorProposals';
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
  isFrequency,
  isLinkType,
  isPlanPath,
  isShape,
  missingHypothesisFields,
  toggle,
  type Fit,
  type HypothesisDraft,
  type HypothesisRecord,
  type HypothesisView,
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
  'DROP', 'NOT_OPEN', 'UNKNOWN_RECORD', 'STORE_UNREADABLE',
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

const HypothesisForm: React.FC<{ view: HypothesisView | null; onRecorded: () => void }> = ({ view, onRecorded }) => {
  const { t } = useI18n();
  const [draft, setDraft] = useState<HypothesisDraft>(emptyHypothesisDraft);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof HypothesisDraft>(key: K, value: HypothesisDraft[K]) => setDraft(prev => ({ ...prev, [key]: value }));
  const literature = view?.literature ?? [];
  const familyFacts = (family: string) => view?.families.find(f => f.family === family);
  const fit = fitOf(view, draft);
  const missing = missingHypothesisFields(draft, fit);
  const directions = DIRECTIONS_BY_KIND[draft.kind] as readonly string[];
  const setSource = (i: number, key: 'note' | 'url', value: string) =>
    set('otherSources', draft.otherSources.map((s, k) => (k === i ? { ...s, [key]: value } : s)));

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
      setDone((body as { hypothesis?: { hypothesis_id?: string } } | null)?.hypothesis?.hypothesis_id ?? null);
      setDraft(prev => ({ ...emptyHypothesisDraft, createdBy: prev.createdBy }));
      onRecorded();
    } catch (exc) {
      setError(t('hypotheses.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-2">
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
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('hypotheses.form.supersedes')} hint={t('hypotheses.form.supersedesHint')} optional>
            <input className="sf-field font-code" placeholder="HY-" value={draft.supersedes} onChange={e => set('supersedes', e.target.value)} />
          </Field>
          <Field label={t('hypotheses.form.author')} hint={t('hypotheses.form.authorHint')} required>
            <input className="sf-field" value={draft.createdBy} onChange={e => set('createdBy', e.target.value)} />
          </Field>
        </div>
      </div>

      <div className="min-w-0 space-y-2 lg:col-span-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={!canRecord(draft, fit) || busy || !view} onClick={() => void record()}>
          {busy ? t('hypotheses.form.recording') : t('hypotheses.form.record')}
        </button>
        {!canRecord(draft, fit) && !busy && (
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
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">{t('hypotheses.form.recorded', { id: done })}</span>
          </div>
        )}
      </div>
    </div>
  );
};

const DropControl: React.FC<{ record: HypothesisRecord; onDropped: () => void }> = ({ record, onDropped }) => {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [by, setBy] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = encodeURIComponent(record.hypothesis_id);

  const drop = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/research/hypotheses/${id}/drop`, { method: 'POST', ...jsonBody({ by: by.trim(), reason: reason.trim() }) });
      if (!res.ok) {
        setError(t('hypotheses.drop.refused', { what: refusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      setOpen(false);
      onDropped();
    } catch (exc) {
      setError(t('hypotheses.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(true)}>
        {t('hypotheses.drop.open')}
      </button>
    );
  }
  return (
    <div className="min-w-[14rem] space-y-2">
      <p className="text-[13px] text-ink-3">{t('hypotheses.drop.body')}</p>
      <input className="sf-field" placeholder={t('hypotheses.drop.by')} aria-label={t('hypotheses.drop.by')} value={by} onChange={e => setBy(e.target.value)} />
      <input className="sf-field" placeholder={t('hypotheses.drop.reason')} aria-label={t('hypotheses.drop.reason')} value={reason} onChange={e => setReason(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={busy || !by.trim() || !reason.trim()} onClick={() => void drop()}>
          {busy ? t('hypotheses.drop.working') : t('hypotheses.drop.confirm')}
        </button>
        <button type="button" className="sf-btn sf-btn-secondary" disabled={busy} onClick={() => setOpen(false)}>
          {t('hypotheses.drop.cancel')}
        </button>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}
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

/** The form (collapsed until asked for) and the recorded hypotheses. `onChanged` lets the page re-read its table. */
export const HypothesisSection: React.FC<{ onChanged: () => void }> = ({ onChanged }) => {
  const { t } = useI18n();
  const records = useHypothesisRecords();
  const [formOpen, setFormOpen] = useState(false);
  const view = records.data;
  const live = (view?.hypotheses ?? []).filter(h => h.status !== 'DROPPED');
  const dropped = (view?.hypotheses ?? []).filter(h => h.status === 'DROPPED');
  const changed = () => {
    void records.refresh();
    onChanged();
  };
  const unreadable = records.error ?? view?.detail ?? null;

  return (
    <>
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
        {formOpen && <HypothesisForm view={view} onRecorded={changed} />}
      </Panel>

      <Panel title={t('hypotheses.list.title')} meta={t('hypotheses.list.meta')} className="min-w-0">
        {unreadable && <ErrorNotice>{t('hypotheses.list.unreadable', { detail: unreadable })}</ErrorNotice>}
        {view && !unreadable && live.length === 0 && dropped.length === 0 && <p className="sf-empty">{t('hypotheses.list.empty')}</p>}
        {live.length > 0 && (
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('hypotheses.list.col.id')}</th>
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
                    <td className="whitespace-nowrap align-top font-code text-ink">{h.hypothesis_id}</td>
                    <td className="min-w-[16rem] align-top">
                      <p className="m-0 text-ink">{h.statement}</p>
                      <p className="m-0 text-[13px] text-ink-3">{t('hypotheses.list.falsification', { text: h.falsification })}</p>
                      {h.other_sources.length > 0 && (
                        <p className="m-0 break-words text-[12px] text-ink-4">
                          {t('hypotheses.list.otherSources', { text: h.other_sources.map(s => (s.url ? `${s.note} (${s.url})` : s.note)).join('; ') })}
                        </p>
                      )}
                      <p className="m-0 text-[12px] text-ink-4">
                        {t('hypotheses.list.by', { by: h.created_by, at: isoDay(h.created_at) })}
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
                      <DropControl record={h} onDropped={changed} />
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
                  <div className="flex flex-wrap items-baseline gap-x-3">
                    <code className="font-code text-ink">{h.hypothesis_id}</code>
                    <span className="min-w-0 text-ink-2">{h.statement}</span>
                  </div>
                  <p className="m-0 text-ink-3">
                    {t('hypotheses.list.dropReason', { by: h.dropped_by, at: h.dropped_at ? isoDay(h.dropped_at) : null, reason: h.drop_reason })}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        )}
      </Panel>
    </>
  );
};
