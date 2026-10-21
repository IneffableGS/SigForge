import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Sparkles, RotateCcw } from 'lucide-react';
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
import { confirmDisabled, finalAnswerText, toolStatusStyle } from '../utils/copilotView';

export const COPILOT_FOOTER = 'Copilot 只读研究数据并起草待审假设；不能审批、晋级或下单。';

function describeError(status: number, detail: string): string {
  if (status === 503 && detail === 'LLM_NOT_CONFIGURED') return '未配置 LLM（LLM_NOT_CONFIGURED）';
  if (status === 0) return `无法连接后端：${detail}`;
  return `${status} ${detail}`;
}

function secondsLeft(expiresAt: string, nowMs: number): number {
  const t = Date.parse(expiresAt);
  if (Number.isNaN(t)) return 0;
  return Math.max(0, Math.ceil((t - nowMs) / 1000));
}

const RawText: React.FC<{ content: string }> = ({ content }) => (
  <details className="rounded border border-slate-800 bg-slate-950/60 p-2 text-xs text-slate-300">
    <summary className="cursor-pointer text-cyan-400">assistant（原始文本，默认折叠）</summary>
    <pre className="whitespace-pre-wrap font-sans mt-2">{content}</pre>
  </details>
);

const TurnView: React.FC<{ turn: Turn }> = ({ turn }) => {
  if (turn.role === 'assistant') {
    // Only a final turn's parsed answer is shown; React renders it as plain text.
    const answer = turn.status === 'final' ? finalAnswerText(turn.content) : null;
    if (answer === null) return <RawText content={turn.content} />;
    return (
      <div className="space-y-1" data-testid="copilot-answer">
        <div className="rounded border border-cyan-900 bg-slate-900/60 p-2 text-xs text-slate-100">
          <span className="text-cyan-400 mr-2">copilot</span>
          <span className="whitespace-pre-wrap font-sans">{answer}</span>
        </div>
        <RawText content={turn.content} />
      </div>
    );
  }
  if (turn.role === 'tool') {
    const style = toolStatusStyle(turn.status);
    return (
      <div className="rounded border border-slate-800 bg-slate-950/60 p-2 text-xs text-slate-300 space-y-1">
        <div className="flex items-center gap-2">
          <span className="font-bold text-cyan-400">tool: {turn.tool ?? '?'}</span>
          <span className={`px-1.5 py-0.5 rounded border text-[10px] ${style}`}>{turn.status ?? 'unknown'}</span>
        </div>
        <pre className="whitespace-pre-wrap font-mono text-[11px] text-slate-400">{turn.content}</pre>
      </div>
    );
  }
  const label = turn.role === 'user' ? 'you' : 'note';
  return (
    <div className="rounded border border-slate-800 bg-slate-900/60 p-2 text-xs text-slate-200">
      <span className="text-slate-500 mr-2">{label}</span>
      <span className="whitespace-pre-wrap">{turn.content}</span>
    </div>
  );
};

export const CopilotPanel: React.FC = () => {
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
    <div className="bg-[#0f172a] border border-cyan-900/60 rounded-xl p-5 shadow-2xl space-y-4" data-testid="copilot-panel">
      <div className="flex items-center gap-2 pb-3 border-b border-slate-800">
        <Sparkles className="w-5 h-5 text-cyan-400" />
        <h3 className="font-bold text-sm text-slate-100">Research Copilot</h3>
        {session && (
          <span className="ml-auto text-[10px] font-mono px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-700">
            {session.status}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 font-mono text-xs">
        <div>
          <label className="text-[11px] text-slate-400 block mb-1" htmlFor="copilot-skill">
            Skill
          </label>
          <select
            id="copilot-skill"
            value={skill}
            onChange={e => setSkill(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-200"
          >
            <option value="">（无 skill）</option>
            {skills.map(s => (
              <option key={s.name} value={s.name} title={s.description}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="text-[11px] text-slate-400 block mb-1" htmlFor="copilot-message">
            Message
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
            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-200 placeholder:text-slate-600"
            placeholder="例如：列出现有假设并建议下一步研究"
          />
        </div>
      </div>

      <button
        onClick={() => void handleStart()}
        disabled={busy || !message.trim()}
        className="w-full py-2 bg-cyan-700 hover:bg-cyan-600 disabled:opacity-50 text-slate-950 font-bold rounded-lg text-xs font-mono flex items-center justify-center gap-2"
      >
        {busy ? <RotateCcw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
        <span>{busy ? '处理中…' : '开始新会话'}</span>
      </button>

      {error && (
        <div role="alert" className="text-xs font-mono text-rose-300 bg-rose-950/40 border border-rose-900 rounded p-2">
          {error}
        </div>
      )}

      {session && (
        <div className="space-y-2">
          {session.turns.map((t, i) => (
            <TurnView key={`${t.at}-${i}`} turn={t} />
          ))}
          {session.failure && (
            <div className="text-xs font-mono text-rose-300">失败：{session.failure}</div>
          )}
        </div>
      )}

      {pending && session?.status === 'awaiting_confirmation' && (
        <div className="rounded-lg border border-amber-800 bg-amber-950/30 p-3 space-y-2 text-xs font-mono" data-testid="copilot-confirm">
          <div className="text-amber-300 font-bold">待确认：{pending.tool}</div>
          <div className="text-slate-200 whitespace-pre-wrap font-sans">{pending.description}</div>
          <div className="text-slate-400">
            {remaining > 0 ? `剩余 ${remaining} 秒` : '已过期，请重新发起'}
          </div>
          <input
            type="text"
            maxLength={64}
            value={operator}
            onChange={e => setOperator(e.target.value)}
            placeholder="操作员姓名（必填）"
            aria-label="operator"
            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-200"
          />
          <div className="flex gap-2">
            <button
              onClick={() => void handleConfirm(true)}
              disabled={confirmLocked}
              className="flex-1 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-slate-950 font-bold"
            >
              Approve
            </button>
            <button
              onClick={() => void handleConfirm(false)}
              disabled={confirmLocked}
              className="flex-1 py-1.5 rounded bg-slate-700 hover:bg-slate-600 disabled:opacity-50 text-slate-100 font-bold"
            >
              Reject
            </button>
          </div>
        </div>
      )}

      <p className="text-[11px] text-slate-500 border-t border-slate-800 pt-3">{COPILOT_FOOTER}</p>
    </div>
  );
};
