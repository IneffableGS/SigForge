import React, { useState } from 'react';

import { useI18n } from '../i18n';
import { apiFetch } from '../utils/api';
import { readRefusal, retireBody, retireReady } from '../utils/factorProposals';
import { ErrorNotice, jsonBody, refusalText } from './proposals/shared';

/**
 * The owner's retirement of a library entry (POST /api/research/factors/{id}/retire): the entry id retyped, a name
 * and a reason. The entry and its records stay; later weekly discoveries skip it.
 */
export const FactorRetirePanel: React.FC<{ entryId: string; onDone: () => void }> = ({ entryId, onDone }) => {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState('');
  const [name, setName] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = retireReady(entryId, typed, name, reason) && !busy;

  const submit = async () => {
    setBusy(true);
    setError(null);
    const id = encodeURIComponent(entryId);
    try {
      const res = await apiFetch(`/api/research/factors/${id}/retire`, {
        method: 'POST',
        ...jsonBody(retireBody(typed, name, reason)),
      });
      if (!res.ok) {
        const body: unknown = await res.json().catch(() => null);
        setError(t('factors.retire.failed', { what: refusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      setOpen(false);
      setTyped('');
      setName('');
      setReason('');
      onDone();
    } catch (exc) {
      setError(t('factors.retire.failed', { what: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <div>
        <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => setOpen(true)}>
          {t('factors.retire.open')}
        </button>
      </div>
    );
  }
  return (
    <div className="sf-notice space-y-2" data-tone="warn">
      <p className="m-0 font-semibold text-ink">{t('factors.retire.title')}</p>
      <p className="m-0 break-words">{t('factors.retire.body')}</p>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
        <input className="sf-field" placeholder={t('factors.retire.typeToConfirm', { id: entryId })} value={typed} onChange={e => setTyped(e.target.value)} />
        <input className="sf-field" placeholder={t('factors.retire.name')} value={name} onChange={e => setName(e.target.value)} />
        <input className="sf-field" placeholder={t('factors.retire.reason')} value={reason} onChange={e => setReason(e.target.value)} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={!ready} onClick={() => void submit()}>
          {busy ? t('factors.retire.submitting') : t('factors.retire.confirm')}
        </button>
        <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(false)}>
          {t('factors.retire.cancel')}
        </button>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}
    </div>
  );
};
