import React, { useState } from 'react';
import { CheckCircle2, XCircle } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import type { AlphaHypothesis } from '../types';
import { apiFetch } from '../utils/api';
import {
  DRAFT_DIRECTIONS,
  DRAFT_REGIMES,
  EMPTY_DRAFT,
  draftBody,
  errorDetail,
  parseDraftResult,
  type DraftForm,
  type DraftResult,
} from '../utils/alphaDrafts';
import { CliCommand } from './ui/CliCommand';

/**
 * "Register a hypothesis draft": the five pre-registration elements plus authorship, posted to
 * POST /api/lifecycle/drafts (the same contract and falsification-memory checks as `sf alpha draft`).
 * "Check" is a dry run; "Submit" files a PENDING draft. Approval stays `sf alpha approve` on the CLI.
 */
export const AlphaDraftDialog: React.FC<{
  hypotheses: AlphaHypothesis[];
  onClose: () => void;
  onSaved: (draftId: string) => void;
}> = ({ hypotheses, onClose, onSaved }) => {
  const { t } = useI18n();
  const [form, setForm] = useState<DraftForm>(EMPTY_DRAFT);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<DraftResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof DraftForm>(key: K, value: DraftForm[K]) => setForm(prev => ({ ...prev, [key]: value }));

  const sources = Array.from(new Set(hypotheses.map(h => h.source).filter((s): s is string => !!s))).sort();
  const killed = hypotheses.filter(h => h.status === 'killed');

  const send = async (dryRun: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch('/api/lifecycle/drafts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draftBody(form, dryRun)),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        setResult(null);
        setError(errorDetail(res.status, body));
        return;
      }
      const parsed = parseDraftResult(body);
      setResult(parsed);
      if (!parsed) setError(t('scorecard.modal.result.unreadable'));
      else if (parsed.saved && parsed.draftId) onSaved(parsed.draftId);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const fieldLabel = (f: string) => t(`scorecard.modal.fields.${f}` as MessageKey);
  const blockedLabel = (b: string) => t(`scorecard.modal.blocked.${b}` as MessageKey);

  return (
    <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
      <div role="dialog" aria-modal="true" aria-label={t('scorecard.modal.title')} className="sf-panel max-w-2xl w-full max-h-full overflow-y-auto">
        <div className="flex items-center justify-between gap-3 mb-3">
          <h3>{t('scorecard.modal.title')}</h3>
          <button onClick={onClose} title={t('common.actions.close')} aria-label={t('common.actions.close')} className="sf-btn sf-btn-quiet sf-btn-sm">
            <XCircle className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>
        <p className="text-xs text-ink-3 leading-relaxed mb-4">{t('scorecard.modal.intro')}</p>

        <form
          onSubmit={e => {
            e.preventDefault();
            void send(false);
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="sf-label" htmlFor="draft-name">{t('scorecard.modal.name')}</label>
              <input id="draft-name" type="text" value={form.name} placeholder={t('scorecard.modal.namePlaceholder')} onChange={e => set('name', e.target.value)} className="sf-field" />
            </div>
            <div>
              <label className="sf-label" htmlFor="draft-author">{t('scorecard.modal.author')}</label>
              <input id="draft-author" type="text" value={form.author} placeholder={t('scorecard.modal.authorPlaceholder')} onChange={e => set('author', e.target.value)} className="sf-field" />
            </div>
          </div>

          <div>
            <label className="sf-label" htmlFor="draft-source">{t('scorecard.modal.source')}</label>
            <input id="draft-source" type="text" list="draft-source-options" value={form.source} placeholder={t('scorecard.modal.sourcePlaceholder')} onChange={e => set('source', e.target.value)} className="sf-field font-code" />
            <datalist id="draft-source-options">
              {sources.map(s => <option key={s} value={s} />)}
            </datalist>
            <p className="text-[12px] text-ink-4 mt-1">{t('scorecard.modal.sourceHint')}</p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="sf-label" htmlFor="draft-direction">{t('scorecard.modal.direction')}</label>
              <select id="draft-direction" value={form.direction} onChange={e => set('direction', e.target.value)} className="sf-field">
                {DRAFT_DIRECTIONS.map(d => <option key={d} value={d}>{t(`scorecard.dir.${d}` as MessageKey)}</option>)}
              </select>
            </div>
            <div>
              <label className="sf-label" htmlFor="draft-regime">{t('scorecard.modal.regime')}</label>
              <select id="draft-regime" value={form.regime} onChange={e => set('regime', e.target.value)} className="sf-field">
                {DRAFT_REGIMES.map(r => <option key={r} value={r}>{t(`scorecard.regime.${r}` as MessageKey)}</option>)}
              </select>
            </div>
            <div>
              <label className="sf-label" htmlFor="draft-symbol">{t('scorecard.modal.symbol')}</label>
              <input id="draft-symbol" type="text" value={form.symbol} onChange={e => set('symbol', e.target.value)} className="sf-field font-code" />
            </div>
          </div>

          <fieldset>
            <legend className="sf-label">{t('scorecard.modal.icRange')}</legend>
            <div className="grid grid-cols-2 gap-4">
              <input type="number" step="0.001" value={form.icLo} placeholder={t('scorecard.modal.icLo')} aria-label={t('scorecard.modal.icLo')} onChange={e => set('icLo', e.target.value)} className="sf-field tabular-nums" />
              <input type="number" step="0.001" value={form.icHi} placeholder={t('scorecard.modal.icHi')} aria-label={t('scorecard.modal.icHi')} onChange={e => set('icHi', e.target.value)} className="sf-field tabular-nums" />
            </div>
            <p className="text-[12px] text-ink-4 mt-1">{t('scorecard.modal.icHint')}</p>
          </fieldset>

          <div>
            <label className="sf-label" htmlFor="draft-invalidation">{t('scorecard.modal.invalidation')}</label>
            <textarea id="draft-invalidation" rows={2} value={form.invalidation} placeholder={t('scorecard.modal.invalidationPlaceholder')} onChange={e => set('invalidation', e.target.value)} className="sf-field" />
          </div>

          <div>
            <label className="sf-label" htmlFor="draft-rationale">{t('scorecard.modal.rationale')}</label>
            <textarea id="draft-rationale" rows={3} value={form.rationale} placeholder={t('scorecard.modal.rationalePlaceholder')} onChange={e => set('rationale', e.target.value)} className="sf-field" />
          </div>

          <div>
            <label className="sf-label" htmlFor="draft-extends">{t('scorecard.modal.extendsPrior')}</label>
            <select id="draft-extends" value={form.extendsPrior} onChange={e => set('extendsPrior', e.target.value)} className="sf-field">
              <option value="">{t('scorecard.modal.extendsNone')}</option>
              {killed.map(h => <option key={h.id} value={h.id}>{`${h.id} · ${h.source ?? '--'} · ${h.name}`}</option>)}
            </select>
          </div>

          {error && (
            <div className="sf-notice" data-tone="down" role="alert">
              <span className="break-words min-w-0">{error}</span>
            </div>
          )}

          {result && (
            <div className="sf-well space-y-2 text-[13px]" role="status">
              <ResultLine ok={result.contractOk}>
                {result.contractOk
                  ? t('scorecard.modal.result.contractOk')
                  : t('scorecard.modal.result.contractFailed', { fields: result.contractFailed.map(fieldLabel).join('、') })}
              </ResultLine>
              <ResultLine ok={result.memory.allowed}>
                {!result.memory.collides
                  ? t('scorecard.modal.result.memoryClear', { n: result.memoryHypotheses ?? '--' })
                  : result.memory.allowed
                  ? t('scorecard.modal.result.memoryAllowed', { ids: result.memory.killedIds.join(', '), reason: result.memory.reason ?? '--' })
                  : t('scorecard.modal.result.memoryBlocked', { ids: result.memory.killedIds.join(', ') })}
              </ResultLine>
              {result.blockedBy.includes('author_of_record') && <ResultLine ok={false}>{t('scorecard.modal.result.authorMissing')}</ResultLine>}
              {result.saved && result.draftId ? (
                <div className="space-y-2 pt-1">
                  <p className="text-ink">{t('scorecard.modal.result.saved', { id: result.draftId, path: result.savedTo ?? '--' })}</p>
                  {result.nextSteps.map(step => <CliCommand key={step} command={step} />)}
                </div>
              ) : result.blockedBy.length ? (
                <p className="text-ink-2">{t('scorecard.modal.result.notSaved', { reasons: result.blockedBy.map(blockedLabel).join('、') })}</p>
              ) : (
                <p className="text-ink-2">{t('scorecard.modal.result.checkedOnly')}</p>
              )}
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="sf-btn sf-btn-quiet">{t('scorecard.modal.cancel')}</button>
            <button type="button" onClick={() => void send(true)} disabled={busy} className="sf-btn sf-btn-secondary">
              {busy ? t('scorecard.modal.checking') : t('scorecard.modal.check')}
            </button>
            <button type="submit" disabled={busy || result?.saved === true} className="sf-btn sf-btn-action">
              {t('scorecard.modal.submit')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

const ResultLine: React.FC<{ ok: boolean; children: React.ReactNode }> = ({ ok, children }) => (
  <div className={`flex items-start gap-1.5 ${ok ? 'text-up' : 'text-down'}`}>
    {ok ? <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" /> : <XCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />}
    <span className="break-words min-w-0">{children}</span>
  </div>
);
