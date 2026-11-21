import React, { useEffect, useState } from 'react';

import { useHypothesisRecords } from '../../hooks/useResearchObjects';
import { useI18n } from '../../i18n';
import { apiFetch } from '../../utils/api';
import {
  buildBody,
  canCheck,
  canSubmit,
  emptyDraft,
  expressionSets,
  generateProposalIds,
  languageOf,
  pendingSubmission,
  readRefusal,
  type Draft,
  type FactorProposals,
  type Proposal,
  type ValidationReport,
} from '../../utils/factorProposals';
import { getRememberedAuthor } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { LanguageReference } from './LanguageReference';
import { ValidationReportView } from './ValidationReportView';
import { ErrorNotice, jsonBody, refusalText } from './shared';

type Busy = 'check' | 'submit' | null;

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

export interface ProposalPrefill {
  expression: string;
  direction: 'long' | 'short';
  nonce: number;
  rationale?: string;
  hypothesisId?: string;
  submittedBy?: string;
}

/** The proposal form with its reference list and the check's report. Writes only through POST /factor-proposals. */
export const ProposalForm: React.FC<{
  data: FactorProposals | null;
  onSubmitted: (p: Proposal) => void;
  prefill?: ProposalPrefill | null;
  existingEntryIds?: ReadonlySet<string>;
  existingFactorIds?: ReadonlySet<string>;
}> = ({ data, onSubmitted, prefill, existingEntryIds, existingFactorIds }) => {
  const { t } = useI18n();
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [manualIds, setManualIds] = useState(false);
  const [busy, setBusy] = useState<Busy>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft(prev => ({ ...prev, [key]: value }));

  const setExpression = (expr: string) => {
    setDraft(prev => {
      if (manualIds) return { ...prev, expression: expr };
      const ids = generateProposalIds(expr, existingEntryIds, existingFactorIds);
      return { ...prev, expression: expr, entryId: ids.entryId, factorId: ids.factorId };
    });
  };

  useEffect(() => {
    if (!prefill) return;
    setManualIds(false);
    setDraft(prev => {
      const expr = prefill.expression || prev.expression;
      const ids = generateProposalIds(expr, existingEntryIds, existingFactorIds);
      return {
        ...prev,
        expression: expr,
        entryId: ids.entryId,
        factorId: ids.factorId,
        direction: prefill.direction,
        rationale: prefill.rationale ?? prev.rationale,
        hypothesisId: prefill.hypothesisId ?? prev.hypothesisId,
        submittedBy: prefill.submittedBy ?? prev.submittedBy,
      };
    });
    setReport(null);
    setError(null);
  }, [prefill, existingEntryIds, existingFactorIds]);

  const sets = expressionSets(data);
  const expressionSet = sets.includes('v2') ? 'v2' : (sets[sets.length - 1] ?? 'v1');
  const literature = data?.literature ?? [];
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  // The id is kept, not the sentence: the notice follows the language and goes once the proposal is decided.
  const submitted = pendingSubmission(data?.proposals, done);

  const run = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'submit');
    setError(null);
    setDone(null);
    if (dryRun) setReport(null);
    try {
      const defaultAuthor = getRememberedAuthor() || 'owner';
      const res = await apiFetch('/api/research/factor-proposals', {
        method: 'POST',
        ...jsonBody(buildBody(draft, expressionSet, dryRun, defaultAuthor)),
      });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        const refusal = readRefusal(res.status, body);
        setError(t('proposals.form.refused', { what: refusalText(t, refusal) }));
        setReport(refusal.report);
        return;
      }
      const ok = body as { dry_run?: boolean; report?: ValidationReport; proposal?: Proposal };
      if (ok.dry_run && ok.report) {
        setReport(ok.report);
      } else if (ok.proposal) {
        setDone(ok.proposal.proposal_id);
        setReport(null);
        setManualIds(false);
        setDraft(emptyDraft);
        onSubmitted(ok.proposal);
      }
    } catch (exc) {
      setError(t('proposals.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel title={t('proposals.form.title')} meta={t('proposals.form.meta')} badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>} className="min-w-0">
      <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0 space-y-4">
          <div className="space-y-2">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <Field label={t('proposals.form.entryId')} hint={t('proposals.form.entryIdHint')}>
                <input
                  className="sf-field font-code"
                  value={draft.entryId}
                  onChange={e => {
                    setManualIds(true);
                    set('entryId', e.target.value);
                  }}
                />
              </Field>
              <Field label={t('proposals.form.factorId')} hint={t('proposals.form.factorIdHint')}>
                <input
                  className="sf-field font-code"
                  placeholder="x_"
                  value={draft.factorId}
                  onChange={e => {
                    setManualIds(true);
                    set('factorId', e.target.value);
                  }}
                />
              </Field>
            </div>
            <button
              type="button"
              className="sf-btn sf-btn-quiet sf-btn-sm"
              disabled={!draft.expression.trim()}
              onClick={() => {
                setManualIds(false);
                const ids = generateProposalIds(draft.expression, existingEntryIds, existingFactorIds);
                setDraft(prev => ({ ...prev, entryId: ids.entryId, factorId: ids.factorId }));
              }}
            >
              {t('proposals.form.regenerateIds')}
            </button>
          </div>
          <Field label={t('proposals.form.expressionSet')} hint={t('proposals.form.expressionSetHint')}>
            <div className="flex flex-wrap items-center gap-2 py-1 text-[13px] text-ink-2">
              <Tag tone="neutral">{expressionSet}</Tag>
              <span>{t('proposals.form.expressionSetUnified')}</span>
            </div>
          </Field>
          <Field label={t('proposals.form.expression')} hint={t('proposals.form.expressionHint')}>
            <textarea
              className="sf-field font-code text-[13px]"
              rows={4}
              spellCheck={false}
              value={draft.expression}
              onChange={e => setExpression(e.target.value)}
            />
          </Field>
          <Field label={t('proposals.form.direction')} hint={t('proposals.form.directionHint')}>
            <select className="sf-field" value={draft.direction} onChange={e => set('direction', e.target.value === 'short' ? 'short' : 'long')}>
              <option value="long">{t('factors.direction.long')}</option>
              <option value="short">{t('factors.direction.short')}</option>
            </select>
          </Field>
          <Field label={t('proposals.form.rationale')} hint={t('proposals.form.rationaleHint')}>
            <textarea className="sf-field" rows={2} value={draft.rationale} onChange={e => set('rationale', e.target.value)} />
          </Field>
          <Field label={t('proposals.form.source')}>
            <select className="sf-field" value={draft.literature} onChange={e => set('literature', e.target.value)} disabled={!literature.length}>
              <option value="">{literature.length ? t('proposals.form.literaturePick') : t('proposals.form.literatureNone')}</option>
              {literature.map(p => (
                <option key={p.paper_id} value={p.paper_id}>
                  {p.title} ({p.paper_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label={t('proposals.form.hypothesis')} hint={t('proposals.form.hypothesisHint')}>
            <select className="sf-field" value={draft.hypothesisId} onChange={e => set('hypothesisId', e.target.value)}>
              <option value="">{t('proposals.form.hypothesisNone')}</option>
              {hypotheses.map(h => (
                <option key={h.hypothesis_id} value={h.hypothesis_id}>
                  {h.hypothesis_id} · {h.statement.slice(0, 60)}
                </option>
              ))}
            </select>
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="sf-btn sf-btn-secondary" disabled={!canCheck(draft) || busy !== null || !data} onClick={() => void run(true)}>
              {busy === 'check' ? t('proposals.form.checking') : t('proposals.form.check')}
            </button>
            <button type="button" className="sf-btn sf-btn-action" disabled={!canSubmit(draft) || busy !== null || !data} onClick={() => void run(false)}>
              {busy === 'submit' ? t('proposals.form.submitting') : t('proposals.form.submit')}
            </button>
          </div>
          {busy && <p className="text-[13px] text-ink-3">{t('proposals.form.checkingNote')}</p>}
          {!canSubmit(draft) && !busy && <p className="text-[13px] text-ink-4">{t('proposals.form.needMore')}</p>}
          {error && <ErrorNotice>{error}</ErrorNotice>}
          {submitted && (
            <div className="sf-notice" data-tone="up" role="status">
              <span className="min-w-0 break-words">{t('proposals.form.submitted', { id: submitted })}</span>
            </div>
          )}
          {report && <ValidationReportView report={report} />}
        </div>

        <div className="min-w-0">
          <p className="sf-subhead">{t('proposals.reference.title')}</p>
          <LanguageReference language={languageOf(data, expressionSet)} />
        </div>
      </div>
    </Panel>
  );
};
