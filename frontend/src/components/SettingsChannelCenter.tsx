import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Eye, EyeOff, Mail, Plus, RefreshCw, Trash2 } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { apiFetch } from '../utils/api';
import { parseRulesApplied, shouldShowUnappliedRulesNotice } from '../utils/notificationSettings';
import { useI18n } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Settings: the e-mail channel (GET/POST /api/notifications/config, POST /api/notifications/test), the
// stored reminder rules and connection diagnostics. The Feishu section is gone from the page; a POST
// without a `feishu` block leaves the stored one untouched (bridge_notifications.merge_update).

interface SmtpConfig {
  enabled: boolean;
  host: string;
  port: number;
  secure: boolean;
  auth_user: string;
  auth_pass: string;
  sender_address: string;
  recipient_emails: string[];
}

interface RulesConfig {
  aggregate_5m_window: boolean;
  aggregation_window_minutes?: number;
  notify_on_kill_switch: boolean;
  notify_on_gate_violation: boolean;
  notify_on_execution: boolean;
  notify_on_model_falsification: boolean;
  notify_daily_summary: boolean;
}

const DEFAULT_SMTP: SmtpConfig = {
  enabled: false,
  // QQ Mail: user name = full QQ address, password = authorization code (授权码).
  host: 'smtp.qq.com',
  port: 465,
  secure: true,
  auth_user: '',
  auth_pass: '',
  sender_address: '',
  recipient_emails: [],
};

const DEFAULT_RULES: RulesConfig = {
  aggregate_5m_window: true,
  notify_on_kill_switch: true,
  notify_on_gate_violation: true,
  notify_on_execution: true,
  notify_on_model_falsification: true,
  notify_daily_summary: false,
};

type RuleKey = 'notify_on_kill_switch' | 'notify_on_gate_violation' | 'notify_on_execution' | 'notify_on_model_falsification';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function cleanRecipients(values: readonly string[]): string[] {
  const seen = new Set<string>();
  const cleaned: string[] = [];
  for (const raw of values) {
    const email = raw.trim();
    const key = email.toLowerCase();
    if (!email || seen.has(key)) continue;
    seen.add(key);
    cleaned.push(email);
  }
  return cleaned;
}

export const SettingsChannelCenter: React.FC = () => {
  const { backendConnected, safetyState, binanceAccount } = useSigForge();
  const { t, formatTime } = useI18n();

  const [smtp, setSmtp] = useState<SmtpConfig>(DEFAULT_SMTP);
  const [rules, setRules] = useState<RulesConfig>(DEFAULT_RULES);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [recipients, setRecipients] = useState<string[]>([]);
  const [draftRecipient, setDraftRecipient] = useState('');
  const [windowInput, setWindowInput] = useState<string>('5');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null);
  const [saveState, setSaveState] = useState<{ ok: boolean; error?: string } | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [ping, setPing] = useState<{ ms: number | null; status: string; at: string | null }>({ ms: null, status: '--', at: null });
  const [pingLoading, setPingLoading] = useState(false);
  const [rulesApplied, setRulesApplied] = useState<boolean | null>(null);

  useEffect(() => {
    apiFetch('/api/notifications/config')
      .then(res => res.json())
      .then(data => {
        if (data?.smtp) {
          const incoming = { ...DEFAULT_SMTP, ...data.smtp };
          setSmtp({ ...incoming, auth_pass: '' });
          setRecipients(cleanRecipients(data.smtp.recipient_emails ?? []));
        }
        if (data?.rules) {
          setRules({ ...DEFAULT_RULES, ...data.rules });
          if (data.rules.aggregation_window_minutes) setWindowInput(String(data.rules.aggregation_window_minutes));
        }
        setRulesApplied(parseRulesApplied(data));
        setUpdatedAt(typeof data?.last_updated_utc === 'string' ? data.last_updated_utc : null);
        setLoaded(Boolean(data?.smtp));
      })
      .catch(err => console.warn('Failed to fetch notification config:', err));
  }, []);

  const savedRecipients = cleanRecipients(recipients);

  const addRecipient = () => {
    const email = draftRecipient.trim();
    if (!EMAIL_RE.test(email)) return;
    setRecipients(cleanRecipients([...recipients, email]));
    setDraftRecipient('');
  };

  const handleSave = async () => {
    setSaveState(null);
    try {
      // No `feishu` block: the backend keeps whatever it has stored for it.
      const res = await apiFetch('/api/notifications/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ smtp: { ...smtp, recipient_emails: savedRecipients }, rules }),
      });
      const updated = await res.json().catch(() => null);
      if (!res.ok || !updated?.smtp) {
        setSaveState({ ok: false, error: typeof updated?.detail === 'string' ? updated.detail : `HTTP ${res.status}` });
        return;
      }
      const saved = { ...DEFAULT_SMTP, ...updated.smtp };
      setShowPassword(false);
      setSmtp({ ...saved, auth_pass: '' });
      setRecipients(cleanRecipients(updated.smtp.recipient_emails ?? []));
      if (updated.rules) setRules({ ...DEFAULT_RULES, ...updated.rules });
      setRulesApplied(parseRulesApplied(updated));
      setUpdatedAt(typeof updated.last_updated_utc === 'string' ? updated.last_updated_utc : null);
      setSaveState({ ok: true });
      window.setTimeout(() => setSaveState(null), 3000);
    } catch (err) {
      setSaveState({ ok: false, error: err instanceof Error ? err.message : String(err) });
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await apiFetch('/api/notifications/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ channel: 'EMAIL' }),
      });
      const data = await res.json();
      setTestResult({
        success: Boolean(data.success),
        message: data.success
          ? data.message_sent === false
            ? t('settings.test.smtpVerified')
            : t('settings.test.dispatched', { target: data.target || 'EMAIL', id: data.message_id || 'OK' })
          : t('settings.test.failed', { error: data.error || t('settings.test.checkNetwork') }),
      });
    } catch (err: unknown) {
      setTestResult({ success: false, message: err instanceof Error ? err.message : t('settings.test.networkError') });
    } finally {
      setTesting(false);
    }
  };

  const runLatencyTest = async () => {
    setPingLoading(true);
    const start = performance.now();
    try {
      const res = await apiFetch('/api/health');
      const ms = Math.round(performance.now() - start);
      setPing({ ms: res.ok ? ms : null, status: `HTTP ${res.status}`, at: formatTime(new Date()) });
    } catch (err) {
      // A failed request has no latency: none is shown.
      setPing({ ms: null, status: err instanceof Error ? err.message : String(err), at: formatTime(new Date()) });
    } finally {
      setPingLoading(false);
    }
  };

  const setWindow = (minutes: number) => {
    setWindowInput(String(minutes));
    setRules({ ...rules, aggregation_window_minutes: minutes });
  };

  const ruleRows: { id: RuleKey; title: string; desc: string }[] = [
    { id: 'notify_on_kill_switch', title: t('settings.rules.killTitle'), desc: t('settings.rules.killDesc') },
    { id: 'notify_on_gate_violation', title: t('settings.rules.gateTitle'), desc: t('settings.rules.gateDesc') },
    { id: 'notify_on_execution', title: t('settings.rules.execTitle'), desc: t('settings.rules.execDesc') },
    { id: 'notify_on_model_falsification', title: t('settings.rules.falsTitle'), desc: t('settings.rules.falsDesc') },
  ];

  return (
    <div className="space-y-6 min-w-0">
      <ScreenHead
        title={t('settings.title')}
        lede={t('settings.subtitle')}
      >
        <Readout label={t('settings.title')}>
          <ReadoutItem
            lead
            label={t('settings.readout.email')}
            value={loaded ? (smtp.enabled ? t('settings.active') : t('settings.disabled')) : '--'}
            note={t('settings.readout.emailNote', { n: savedRecipients.length })}
            tone={loaded && smtp.enabled ? 'up' : 'muted'}
          />
          <ReadoutItem
            label={t('settings.readout.window')}
            value={t('settings.readout.windowValue', { n: rules.aggregation_window_minutes ?? 5 })}
            note={shouldShowUnappliedRulesNotice(rulesApplied) ? t('settings.rules.notAppliedShort') : undefined}
            tone={shouldShowUnappliedRulesNotice(rulesApplied) ? 'muted' : undefined}
          />
          <ReadoutItem
            label={t('settings.diag.policy')}
            value={safetyState}
            note={t('settings.diag.failClosed')}
            tone={safetyState === 'NORMAL' ? 'up' : safetyState === 'HALTED' ? 'down' : 'warn'}
          />
          <ReadoutItem
            label={t('settings.readout.updated')}
            value={updatedAt ? updatedAt.replace('T', ' ').slice(0, 19) : '--'}
          />
        </Readout>
      </ScreenHead>

      {/* E-mail channel: server on the left, recipients and the connection test on the right */}
      <Panel
        title={t('settings.smtp.title')}
        meta={t('settings.smtp.meta')}
        marks
        actions={
          <label className="flex items-center cursor-pointer gap-2">
            <span className="text-[13px] text-ink-3">{smtp.enabled ? t('settings.active') : t('settings.disabled')}</span>
            <input type="checkbox" checked={smtp.enabled} onChange={e => setSmtp({ ...smtp, enabled: e.target.checked })} className="cursor-pointer" />
          </label>
        }
      >
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-7">
          <section className="min-w-0 space-y-4">
            <h4 className="sf-subhead">{t('settings.smtp.server')}</h4>
            <div className="grid grid-cols-1 sm:grid-cols-[1fr_auto] gap-4">
              <div className="min-w-0">
                <label className="sf-label" htmlFor="smtp-host">{t('settings.smtp.host')}</label>
                <input id="smtp-host" type="text" value={smtp.host} onChange={e => setSmtp({ ...smtp, host: e.target.value })} className="sf-field font-code text-[13px]" />
              </div>
              <div>
                <label className="sf-label" htmlFor="smtp-port">{t('settings.smtp.port')}</label>
                <div className="flex items-center gap-3">
                  <input
                    id="smtp-port"
                    type="number"
                    min={1}
                    value={smtp.port}
                    onChange={e =>
                      setSmtp({ ...smtp, port: e.target.value === '' ? ('' as unknown as number) : Math.max(1, parseInt(e.target.value, 10) || 1) })
                    }
                    onBlur={e => {
                      if (e.target.value === '') setSmtp({ ...smtp, port: 587 });
                    }}
                    className="sf-field w-24 tabular-nums"
                  />
                  <label className="flex items-center gap-1.5 text-[13px] text-ink-3 cursor-pointer whitespace-nowrap">
                    <input type="checkbox" checked={smtp.secure} onChange={e => setSmtp({ ...smtp, secure: e.target.checked })} />
                    <span>{t('settings.smtp.tls')}</span>
                  </label>
                </div>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="min-w-0">
                <label className="sf-label" htmlFor="smtp-user">{t('settings.smtp.user')}</label>
                <input id="smtp-user" type="text" value={smtp.auth_user} onChange={e => setSmtp({ ...smtp, auth_user: e.target.value })} className="sf-field" />
              </div>
              <div className="min-w-0">
                <label className="sf-label" htmlFor="smtp-pass">{t('settings.smtp.pass')}</label>
                <div className="relative">
                  <input
                    id="smtp-pass"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    autoCapitalize="off"
                    spellCheck={false}
                    value={smtp.auth_pass}
                    onChange={e => setSmtp({ ...smtp, auth_pass: e.target.value })}
                    className="sf-field pr-9"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    title={t('settings.smtp.togglePassword')}
                    aria-label={t('settings.smtp.togglePassword')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-3 hover:text-ink"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" aria-hidden="true" /> : <Eye className="w-4 h-4" aria-hidden="true" />}
                  </button>
                </div>
              </div>
            </div>
          </section>

          <section className="min-w-0 space-y-4 lg:border-l lg:border-line lg:pl-10">
            <h4 className="sf-subhead">{t('settings.smtp.recipientsTitle')}</h4>
            {recipients.length === 0 ? (
              <p className="text-[13px] text-ink-3">{t('settings.smtp.noRecipients')}</p>
            ) : (
              <ul className="sf-rows">
                {recipients.map((email, index) => (
                  <li key={`${email}:${index}`} className="flex items-center gap-2 py-2">
                    <input
                      type="email"
                      value={email}
                      aria-label={t('settings.smtp.recipientsTitle')}
                      onChange={e => setRecipients(recipients.map((item, i) => (i === index ? e.target.value : item)))}
                      className="sf-field"
                    />
                    <button
                      type="button"
                      aria-label={t('settings.smtp.removeRecipient')}
                      onClick={() => setRecipients(recipients.filter((_, i) => i !== index))}
                      className="p-1.5 rounded text-ink-4 hover:text-down shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <form
              className="flex items-center gap-2"
              onSubmit={e => {
                e.preventDefault();
                addRecipient();
              }}
            >
              <input
                type="email"
                value={draftRecipient}
                onChange={e => setDraftRecipient(e.target.value)}
                placeholder={t('settings.smtp.recipientPlaceholder')}
                aria-label={t('settings.smtp.addRecipient')}
                className="sf-field"
              />
              <button type="submit" className="sf-btn sf-btn-secondary shrink-0" disabled={!EMAIL_RE.test(draftRecipient.trim())}>
                <Plus className="w-4 h-4" aria-hidden="true" />
                <span>{t('settings.smtp.addRecipient')}</span>
              </button>
            </form>
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <span className="text-[13px] text-ink-3 min-w-0">{t('settings.smtp.testHint')}</span>
              <button type="button" onClick={handleTest} disabled={testing} className="sf-btn sf-btn-secondary">
                <Mail className="w-4 h-4" aria-hidden="true" />
                <span>{testing ? t('settings.smtp.sending') : t('settings.smtp.test')}</span>
              </button>
            </div>
            {testResult && (
              <div className="sf-notice" data-tone={testResult.success ? 'up' : 'down'} role="status">
                {testResult.success ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                )}
                <div className="min-w-0">
                  <div className="font-semibold">{t('settings.test.result')}</div>
                  <div className="mt-1 leading-relaxed break-words">{testResult.message}</div>
                </div>
              </div>
            )}
          </section>
        </div>

        <div className="mt-7 pt-7 border-t border-line grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-7">
          <h4 className="sf-subhead lg:col-span-2">{t('settings.rules.title')}</h4>
          {shouldShowUnappliedRulesNotice(rulesApplied) && (
            <div className="sf-notice lg:col-span-2" data-tone="warn" role="note">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
              <div className="min-w-0 leading-relaxed">{t('settings.rules.notAppliedNotice')}</div>
            </div>
          )}
          <section className="min-w-0 space-y-4">
            <div>
              <h4 className="sf-subhead">{t('settings.rules.frequency')}</h4>
              <p className="text-[13px] text-ink-3 mt-0.5">{t('settings.rules.frequencyDesc')}</p>
            </div>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={rules.aggregate_5m_window}
                onChange={e => setRules({ ...rules, aggregate_5m_window: e.target.checked })}
                className="cursor-pointer"
              />
              <span className="text-[13px] text-ink-2 select-none">{t('settings.rules.dedup')}</span>
            </label>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
              <div className="flex items-center gap-2">
                <span className="text-[13px] text-ink-2">{t('settings.rules.interval')}</span>
                <input
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  value={windowInput}
                  onChange={e => {
                    const raw = e.target.value;
                    if (/^\d*$/.test(raw)) {
                      setWindowInput(raw);
                      const parsed = parseInt(raw, 10);
                      if (!isNaN(parsed) && parsed > 0) setRules({ ...rules, aggregation_window_minutes: Math.min(1440, parsed) });
                    }
                  }}
                  onBlur={() => {
                    const parsed = parseInt(windowInput, 10);
                    setWindow(!isNaN(parsed) && parsed > 0 ? Math.min(1440, parsed) : 5);
                  }}
                  className="sf-field w-20 text-right tabular-nums"
                  title={t('settings.rules.intervalTitle')}
                  aria-label={t('settings.rules.frequency')}
                />
                <span className="text-[13px] text-ink-3">{t('settings.rules.perMinutes')}</span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] text-ink-3">{t('settings.rules.presets')}</span>
                <div className="sf-seg">
                  {[1, 3, 5, 15, 30, 60].map(mins => (
                    <button key={mins} type="button" onClick={() => setWindow(mins)} aria-pressed={(rules.aggregation_window_minutes ?? 5) === mins} className="tabular-nums">
                      {mins}m
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </section>

          <section className="min-w-0 lg:border-l lg:border-line lg:pl-10">
            <h4 className="sf-subhead mb-1">{t('settings.rules.events')}</h4>
            <div className="sf-rows">
              {ruleRows.map(rule => (
                <label key={rule.id} className="py-3 flex items-center justify-between gap-3 cursor-pointer">
                  <div className="min-w-0">
                    <div className="font-medium text-ink">{rule.title}</div>
                    <div className="text-[13px] text-ink-3 mt-0.5">{rule.desc}</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={rules[rule.id]}
                    onChange={e => setRules({ ...rules, [rule.id]: e.target.checked })}
                    className="cursor-pointer shrink-0"
                  />
                </label>
              ))}
            </div>
          </section>
        </div>

        {saveState && !saveState.ok && (
          <div className="sf-notice mt-6" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="break-words min-w-0">{t('settings.saveFailed', { error: saveState.error ?? '--' })}</span>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3 mt-6 pt-5 border-t border-line">
          {saveState?.ok && <Tag tone="up">{t('settings.saved')}</Tag>}
          <button type="button" onClick={handleSave} className="sf-btn sf-btn-primary">
            <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
            <span>{t('settings.save')}</span>
          </button>
        </div>
      </Panel>

      {/* Connection diagnostics */}
      <Panel title={t('settings.diag.title')} marks>
        <div className="space-y-4">
          <Readout
            label={t('settings.diag.title')}
            action={
              <button onClick={runLatencyTest} disabled={pingLoading} className="sf-btn sf-btn-secondary">
                <RefreshCw className={`w-4 h-4 ${pingLoading ? 'animate-spin motion-reduce:animate-none' : ''}`} aria-hidden="true" />
                <span>{t('settings.diag.ping')}</span>
              </button>
            }
          >
            <ReadoutItem
              label={t('settings.diag.latency')}
              value={ping.ms === null ? '--' : `${ping.ms} ms`}
              note={ping.at ? `${ping.status} · ${ping.at}` : ping.status}
              tone={ping.ms === null ? 'muted' : undefined}
            />
            <ReadoutItem
              label={t('settings.diag.binance')}
              value={binanceAccount?.connected ? t('settings.diag.connected') : t('settings.diag.standby')}
              note={t('settings.diag.auth', { state: binanceAccount?.authenticated ? t('settings.diag.liveKey') : t('settings.diag.readonly') })}
              tone={binanceAccount?.connected ? undefined : 'muted'}
            />
            <ReadoutItem
              label={t('settings.diag.heartbeat')}
              value={backendConnected ? t('settings.diag.nominal') : t('settings.diag.offline')}
              note={t('settings.diag.port', { host: window.location.host })}
              tone={backendConnected ? undefined : 'down'}
            />
          </Readout>
        </div>
      </Panel>
    </div>
  );
};
