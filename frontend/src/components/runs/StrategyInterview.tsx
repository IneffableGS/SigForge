import { useState } from 'react';

import { useStrategySpecs } from '../../hooks/useResearchObjects';
import { useI18n, type MessageKey } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { buildSpecBody, canCheckSpec, type SpecDraft } from '../../utils/strategySpecs';
import { interviewDraftToSpec, type InterviewReply } from '../../utils/strategyInterview';
import { ErrorNotice, jsonBody } from '../proposals/shared';

type Turn = { role: 'user' | 'assistant'; content: string };

const ASSUMPTIONS: Record<string, MessageKey> = {
  universe: 'backtests.interview.assumeUniverse',
  direction: 'backtests.interview.assumeDirection',
  quantile: 'backtests.interview.assumeQuantile',
  per_leg: 'backtests.interview.assumePerLeg',
};

async function failureText(res: Response): Promise<string> {
  const body = await res.json().catch(() => null) as { detail?: { message?: string } | string } | null;
  const detail = body?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (detail && typeof detail === 'object' && detail.message) return detail.message;
  return `HTTP ${res.status}`;
}

export function StrategyInterview({
  onApply,
  onRan,
}: {
  onApply: (draft: SpecDraft) => void;
  onRan: () => void;
}) {
  const { t, locale } = useI18n();
  const specs = useStrategySpecs();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState('');
  const [reply, setReply] = useState<InterviewReply | null>(null);
  const [busy, setBusy] = useState<'ask' | 'run' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ran, setRan] = useState<string | null>(null);

  const ask = async (next: Turn[]) => {
    setBusy('ask');
    setError(null);
    setRan(null);
    try {
      const res = await apiFetch('/api/research/strategy-interview', {
        method: 'POST',
        ...jsonBody({ messages: next, locale: locale.startsWith('en') ? 'en' : 'zh' }),
      });
      if (!res.ok) {
        setError(t('backtests.interview.failed', { error: await failureText(res) }));
        return;
      }
      const data = await res.json() as InterviewReply;
      setReply(data);
      const line = data.status === 'ready' ? data.summary : data.question;
      setTurns(line ? [...next, { role: 'assistant', content: line }] : next);
    } catch (exc) {
      setError(t('backtests.interview.failed', { error: exc instanceof Error ? exc.message : String(exc) }));
    } finally {
      setBusy(null);
    }
  };

  const send = (value: string) => {
    const content = value.trim();
    if (!content || busy) return;
    setText('');
    const next: Turn[] = [...turns.filter(turn => turn.role === 'user' || turn.role === 'assistant'), { role: 'user', content }];
    // Keep the visible transcript, including the new user line, before the reply arrives.
    setTurns(next);
    void ask(next);
  };

  const run = async () => {
    if (!reply || reply.status !== 'ready') return;
    const spec = interviewDraftToSpec(reply.draft);
    if (!canCheckSpec(spec)) {
      setError(t('backtests.interview.failed', { error: 'incomplete spec' }));
      return;
    }
    setBusy('run');
    setError(null);
    try {
      const form = specs.data?.form ?? null;
      const checked = await apiFetch('/api/research/strategy-specs', { method: 'POST', ...jsonBody(buildSpecBody(spec, form, true)) });
      if (!checked.ok) {
        setError(t('backtests.interview.failed', { error: await failureText(checked) }));
        return;
      }
      const proposed = await apiFetch('/api/research/strategy-specs', { method: 'POST', ...jsonBody(buildSpecBody(spec, form, false)) });
      if (!proposed.ok) {
        setError(t('backtests.interview.failed', { error: await failureText(proposed) }));
        return;
      }
      const record = ((await proposed.json()) as { record?: { record_id?: string } }).record;
      const id = record?.record_id;
      if (!id) {
        setError(t('backtests.interview.failed', { error: 'no record' }));
        return;
      }
      const approved = await apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/approve`, {
        method: 'POST',
        ...jsonBody({ confirm: id, approved_by: 'owner', note: 'strategy-interview' }),
      });
      if (!approved.ok) {
        setError(t('backtests.interview.failed', { error: await failureText(approved) }));
        return;
      }
      setRan(id);
      onRan();
    } catch (exc) {
      setError(t('backtests.interview.failed', { error: exc instanceof Error ? exc.message : String(exc) }));
    } finally {
      setBusy(null);
    }
  };

  const ready = reply?.status === 'ready' ? reply : null;
  return (
    <div className="space-y-4">
      {turns.length === 0 && (
        <div className="flex flex-wrap gap-2">
          {[t('backtests.interview.starterTrend'), t('backtests.interview.starterFactor')].map(prompt => (
            <button key={prompt} type="button" className="sf-btn sf-btn-secondary sf-btn-sm" disabled={busy !== null} onClick={() => send(prompt)}>
              {prompt}
            </button>
          ))}
        </div>
      )}
      {turns.length > 0 && (
        <ol className="sf-rows">
          {turns.map((turn, index) => (
            <li key={`${index}-${turn.role}`} className="py-2 text-[13px]">
              <span className="text-ink-4">{turn.role === 'user' ? t('backtests.interview.you') : t('backtests.interview.system')}</span>
              <p className="m-0 mt-1 whitespace-pre-wrap text-ink">{turn.content}</p>
            </li>
          ))}
        </ol>
      )}
      {reply?.mode === 'rule_fallback' && reply.llm_error && <p className="m-0 text-[12px] text-warn">{t('backtests.interview.fallback')}</p>}
      {ready && (
        <div className="sf-well space-y-3">
          <p className="m-0 text-[13px] text-ink">{ready.summary}</p>
          {ready.assumptions.length > 0 && (
            <p className="m-0 text-[12px] text-ink-3">
              {t('backtests.interview.assumptions')}
              {': '}
              {ready.assumptions.map(key => (key in ASSUMPTIONS ? t(ASSUMPTIONS[key]) : key)).join(' · ')}
            </p>
          )}
          <p className="m-0 text-[12px] text-ink-3">{t('backtests.interview.runNote')}</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={() => onApply(interviewDraftToSpec(ready.draft))}
            >
              {t('backtests.interview.fill')}
            </button>
            <button type="button" className="sf-btn sf-btn-action sf-btn-sm" disabled={busy !== null} onClick={() => void run()}>
              {busy === 'run' ? t('backtests.interview.running') : t('backtests.interview.run')}
            </button>
          </div>
          {ran && <p className="m-0 text-[13px] text-up">{t('backtests.interview.ran', { id: ran })}</p>}
        </div>
      )}
      {error && <ErrorNotice>{error}</ErrorNotice>}
      <form className="flex flex-wrap items-end gap-2" onSubmit={event => { event.preventDefault(); send(text); }}>
        <label className="min-w-[16rem] flex-1 text-[13px] text-ink-3">
          <span className="sr-only">{t('backtests.interview.title')}</span>
          <textarea
            className="sf-field mt-1 min-h-20 w-full"
            value={text}
            placeholder={t('backtests.interview.placeholder')}
            onChange={event => setText(event.target.value)}
            disabled={busy !== null}
          />
        </label>
        <button type="submit" className="sf-btn sf-btn-primary sf-btn-sm" disabled={busy !== null || !text.trim()}>
          {busy === 'ask' ? t('backtests.interview.sending') : t('backtests.interview.send')}
        </button>
      </form>
    </div>
  );
}
