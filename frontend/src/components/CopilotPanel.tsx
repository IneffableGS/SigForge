import React, { useCallback, useEffect, useRef, useState } from 'react';
import { RotateCcw } from 'lucide-react';
import { Panel } from './ui/Panel';
import { Tag, type TagTone } from './ui/Tag';
import {
  confirm,
  getSession,
  lastSessionId,
  listSkills,
  rememberSessionId,
  startSession,
  type ApiResult,
  type CopilotSession,
  type CopilotSkill,
  type Turn,
} from '../utils/copilotApi';
import { confirmDisabled, finalAnswerText } from '../utils/copilotView';
import copilotMessages from '../i18n/messages/copilot';
import { translate, useI18n } from '../i18n';

/** Canonical (zh-CN) footer; the panel renders the active-language text. */
export const COPILOT_FOOTER = copilotMessages.zh.footer;

function describeError(status: number, detail: string): string {
  if (status === 503 && detail === 'LLM_NOT_CONFIGURED') return translate('copilot.llmNotConfigured');
  if (status === 0) return translate('copilot.cannotConnect', { detail });
  return `${status} ${detail}`;
}

const TOOL_STATUS_TONE: Record<string, TagTone> = {
  ok: 'up',
  blocked: 'warn',
  domain_error: 'warn',
  infra_error: 'down',
};

function secondsLeft(expiresAt: string, nowMs: number): number {
  const t = Date.parse(expiresAt);
  if (Number.isNaN(t)) return 0;
  return Math.max(0, Math.ceil((t - nowMs) / 1000));
}

const RawText: React.FC<{ content: string }> = ({ content }) => {
  const { t } = useI18n();
  return (
    <details className="text-xs text-ink-2">
      <summary className="cursor-pointer text-tide">{t('copilot.rawText')}</summary>
      <pre className="sf-well whitespace-pre-wrap font-sans mt-2 p-3 [overflow-wrap:anywhere]">{content}</pre>
    </details>
  );
};

const TurnView: React.FC<{ turn: Turn }> = ({ turn }) => {
  const { t } = useI18n();
  if (turn.role === 'assistant') {
    // Only a final turn's parsed answer is shown; React renders it as plain text.
    const answer = turn.status === 'final' ? finalAnswerText(turn.content) : null;
    if (answer === null) return <RawText content={turn.content} />;
    return (
      <div className="space-y-1" data-testid="copilot-answer">
        <div className="sf-well p-3 text-xs text-ink">
          <span className="text-sim font-medium mr-2">copilot</span>
          <span className="whitespace-pre-wrap font-sans">{answer}</span>
        </div>
        <RawText content={turn.content} />
      </div>
    );
  }
  if (turn.role === 'tool') {
    const statusTone: TagTone = (turn.status && TOOL_STATUS_TONE[turn.status]) || 'neutral';
    return (
      <div className="py-3 text-xs text-ink-2 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-ink">{t('copilot.tool', { name: turn.tool ?? '?' })}</span>
          <Tag tone={statusTone}>{turn.status ?? t('copilot.unknownStatus')}</Tag>
        </div>
        <pre className="whitespace-pre-wrap font-code text-[12px] text-ink-3 [overflow-wrap:anywhere]">{turn.content}</pre>
      </div>
    );
  }
  const label = turn.role === 'user' ? t('copilot.you') : t('copilot.note');
  return (
    <div className="py-3 text-xs text-ink">
      <span className="text-ink-4 mr-2">{label}</span>
      <span className="whitespace-pre-wrap">{turn.content}</span>
    </div>
  );
};

export const CopilotPanel: React.FC = () => {
  const { t } = useI18n();
  const [skills, setSkills] = useState<CopilotSkill[]>([]);
  const [skill, setSkill] = useState<string>('');
  const [message, setMessage] = useState('');
  const [session, setSession] = useState<CopilotSession | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [operator, setOperator] = useState('');
  const [now, setNow] = useState<number>(() => Date.now());
  const mounted = useRef(true);

  const apply = useCallback((r: ApiResult<CopilotSession>): boolean => {
    if (!mounted.current) return false;
    if (r.ok) {
      setSession(r.data);
      rememberSessionId(r.data.session_id);
      setError(null);
      return true;
    }
    setError(describeError(r.status, r.detail));
    return false;
  }, []);

  useEffect(() => {
    mounted.current = true;
    (async () => {
      const sk = await listSkills();
      if (mounted.current && sk.ok) setSkills(sk.data.skills);
      const id = lastSessionId();
      if (id) {
        const r = await getSession(id);
        // A stale remembered id (404) is not worth an error banner.
        if (r.ok) apply(r);
        else if (r.status !== 404 && mounted.current) setError(describeError(r.status, r.detail));
      }
    })();
    return () => {
      mounted.current = false;
    };
  }, [apply]);

  const pending = session?.pending ?? null;
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [pending]);

  const handleStart = async () => {
    const text = message.trim();
    if (!text) return;
    setBusy(true);
    try {
      if (apply(await startSession(text, skill || null))) setMessage('');
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  const remaining = pending ? secondsLeft(pending.expires_at, now) : 0;
  const confirmLocked = confirmDisabled({ busy, operator, remaining });

  const handleConfirm = async (approve: boolean) => {
    if (!session || !pending || confirmLocked) return;
    setBusy(true);
    try {
      apply(await confirm(session.session_id, pending.confirmation_id, approve, operator.trim()));
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  return (
    <Panel
      title={t('copilot.title')}
      badge={session ? <Tag>{session.status}</Tag> : undefined}
      className="space-y-4"
    >
      <div data-testid="copilot-panel" className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-[14rem_minmax(0,1fr)_auto] gap-4 md:items-end">
          <div>
            <label className="sf-label" htmlFor="copilot-skill">
              {t('copilot.skill')}
            </label>
            <select
              id="copilot-skill"
              value={skill}
              onChange={e => setSkill(e.target.value)}
              className="sf-field w-full"
            >
              <option value="">{t('copilot.noSkill')}</option>
              {skills.map(s => (
                <option key={s.name} value={s.name} title={s.description}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="sf-label" htmlFor="copilot-message">
              {t('copilot.message')}
            </label>
            <input
              id="copilot-message"
              type="text"
              maxLength={4000}
              value={message}
              onChange={e => setMessage(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') void handleStart();
              }}
              className="sf-field w-full"
              placeholder={t('copilot.placeholder')}
            />
          </div>
          <button
            onClick={() => void handleStart()}
            disabled={busy || !message.trim()}
            className="sf-btn sf-btn-action"
          >
            {busy && <RotateCcw className="w-4 h-4 motion-safe:animate-spin" />}
            <span>{busy ? t('copilot.busy') : t('copilot.start')}</span>
          </button>
        </div>

        {error && (
          <div role="alert" className="sf-notice font-code" data-tone="down">
            {error}
          </div>
        )}

        {session && (
          <div className="divide-y divide-line border-t border-line">
            {session.turns.map((turn, i) => (
              <TurnView key={`${turn.at}-${i}`} turn={turn} />
            ))}
            {session.failure && (
              <div className="py-3 text-xs text-down">{t('copilot.failure', { reason: session.failure })}</div>
            )}
          </div>
        )}

        {pending && session?.status === 'awaiting_confirmation' && (
          <div className="sf-notice space-y-3 text-xs" data-tone="warn" data-testid="copilot-confirm">
            <div className="text-ink font-semibold">{t('copilot.pending', { tool: pending.tool })}</div>
            <div className="text-ink whitespace-pre-wrap">{pending.description}</div>
            <div className="text-ink-3">
              {remaining > 0 ? t('copilot.remaining', { n: remaining }) : t('copilot.expired')}
            </div>
            <input
              type="text"
              maxLength={64}
              value={operator}
              onChange={e => setOperator(e.target.value)}
              placeholder={t('copilot.operatorPlaceholder')}
              aria-label={t('copilot.operatorLabel')}
              className="sf-field w-full"
            />
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => void handleConfirm(true)}
                disabled={confirmLocked}
                className="sf-btn sf-btn-action"
              >
                {t('copilot.approve')}
              </button>
              <button
                onClick={() => void handleConfirm(false)}
                disabled={confirmLocked}
                className="sf-btn sf-btn-secondary"
              >
                {t('copilot.reject')}
              </button>
            </div>
          </div>
        )}

        <p className="text-[12px] text-ink-3 border-t border-line pt-4">{t('copilot.footer')}</p>
      </div>
    </Panel>
  );
};
