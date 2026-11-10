import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { Send, Mail, CheckCircle2, AlertTriangle, RefreshCw, Lock, Eye, EyeOff } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { CommandConsole } from './CommandConsole';

interface NotificationConfigState {
  smtp: {
    enabled: boolean;
    host: string;
    port: number;
    secure: boolean;
    auth_user: string;
    auth_pass: string;
    sender_address: string;
    recipient_emails: string[];
  };
  feishu: {
    enabled: boolean;
    webhook_url: string;
    sign_secret?: string;
  };
  rules: {
    aggregate_5m_window: boolean;
    aggregation_window_minutes?: number;
    notify_on_kill_switch: boolean;
    notify_on_gate_violation: boolean;
    notify_on_execution: boolean;
    notify_on_model_falsification: boolean;
    notify_daily_summary: boolean;
  };
  last_updated_utc: string;
}

export const SettingsChannelCenter: React.FC = () => {
  const { backendConnected, safetyState, binanceAccount } = useSigForge();
  const { t, formatTime } = useI18n();

  const [config, setConfig] = useState<NotificationConfigState>({
    smtp: {
      enabled: false,
      // QQ Mail: user name = full QQ address, password = authorization code (授权码).
      host: 'smtp.qq.com',
      port: 465,
      secure: true,
      auth_user: '',
      auth_pass: '',
      sender_address: '',
      recipient_emails: [],
    },
    feishu: {
      enabled: true,
      webhook_url: 'https://open.feishu.cn/open-apis/bot/v2/hook/********',
      sign_secret: '********',
    },
    rules: {
      aggregate_5m_window: true,
      notify_on_kill_switch: true,
      notify_on_gate_violation: true,
      notify_on_execution: true,
      notify_on_model_falsification: true,
      notify_daily_summary: false,
    },
    last_updated_utc: new Date().toISOString(),
  });

  const [recipientInput, setRecipientInput] = useState('');
  const [windowInput, setWindowInput] = useState<string>('5');
  const [testingChannel, setTestingChannel] = useState<'EMAIL' | 'FEISHU' | null>(null);
  const [testResult, setTestResult] = useState<{ channel: string; success: boolean; message: string } | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [diagnosticPing, setDiagnosticPing] = useState<{ pingMs: number | null; status: string; timestamp: string }>({
    // Unmeasured until the operator pings: no invented latency.
    pingMs: null,
    status: '--',
    timestamp: formatTime(new Date()),
  });
  const [pingLoading, setPingLoading] = useState(false);

  useEffect(() => {
    apiFetch('/api/notifications/config')
      .then(res => res.json())
      .then(data => {
        if (data && data.smtp) {
          setConfig(data);
          if (data.smtp.recipient_emails) {
            setRecipientInput(data.smtp.recipient_emails.join(', '));
          }
          if (data.rules?.aggregation_window_minutes) {
            setWindowInput(String(data.rules.aggregation_window_minutes));
          }
        }
      })
      .catch(err => {
        console.warn('Failed to fetch notification config:', err);
      });
  }, []);

  const handleSave = async () => {
    try {
      const emailList = recipientInput
        .split(',')
        .map(e => e.trim())
        .filter(Boolean);

      const payload = {
        ...config,
        smtp: {
          ...config.smtp,
          recipient_emails: emailList,
        },
      };

      const res = await apiFetch('/api/notifications/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const updated = await res.json();
      if (updated && updated.smtp) {
        setConfig(updated);
        setSaveSuccess(true);
        setTimeout(() => setSaveSuccess(false), 3000);
      }
    } catch (err) {
      console.error('Failed to save config:', err);
    }
  };

  const handleTestChannel = async (channel: 'EMAIL' | 'FEISHU') => {
    setTestingChannel(channel);
    setTestResult(null);
    try {
      const res = await apiFetch('/api/notifications/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ channel }),
      });
      const data = await res.json();
      setTestResult({
        channel,
        success: data.success,
        message: data.success
          ? data.message_sent === false
            ? t('settings.test.smtpVerified')
            : t('settings.test.dispatched', { target: data.target || channel, id: data.message_id || 'OK' })
          : t('settings.test.failed', { error: data.error || t('settings.test.checkNetwork') }),
      });
    } catch (err: unknown) {
      setTestResult({
        channel,
        success: false,
        message: err instanceof Error ? err.message : t('settings.test.networkError'),
      });
    } finally {
      setTestingChannel(null);
    }
  };

  const runLatencyTest = async () => {
    setPingLoading(true);
    const start = performance.now();
    try {
      const res = await apiFetch('/api/health');
      const end = performance.now();
      if (res.ok) {
        setDiagnosticPing({
          pingMs: Math.round(end - start),
          status: 'OPTIMAL (REST)',
          timestamp: formatTime(new Date()),
        });
      }
    } catch {
      setDiagnosticPing({
        pingMs: 999,
        status: 'DEGRADED',
        timestamp: formatTime(new Date()),
      });
    } finally {
      setPingLoading(false);
    }
  };

  return (
    <div className="space-y-7 min-w-0">
      <ScreenHead
        title={t('settings.title')}
        lede={t('settings.subtitle')}
        actions={
          <>
            {saveSuccess && <Tag tone="up">{t('settings.saved')}</Tag>}
            <button
              onClick={handleSave}
              className="sf-btn sf-btn-primary"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{t('settings.save')}</span>
            </button>
          </>
        }
      />

      {/* Main Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-7">
        {/* Column 1: Notification Channels */}
        <div className="space-y-7 min-w-0">
          {/* Feishu / Lark Robot Webhook */}
          <Panel
            title={t('settings.feishu.title')}
            actions={
              <label className="flex items-center cursor-pointer gap-2">
                <span className="text-[13px] text-ink-3">
                  {config.feishu.enabled ? t('settings.active') : t('settings.disabled')}
                </span>
                <input
                  type="checkbox"
                  checked={config.feishu.enabled}
                  onChange={e =>
                    setConfig({
                      ...config,
                      feishu: { ...config.feishu, enabled: e.target.checked },
                    })
                  }
                  className="cursor-pointer"
                />
              </label>
            }
          >
            <div className="space-y-4">
              <div>
                <label className="sf-label">{t('settings.feishu.webhook')}</label>
                <input
                  type="text"
                  value={config.feishu.webhook_url}
                  onChange={e =>
                    setConfig({
                      ...config,
                      feishu: { ...config.feishu, webhook_url: e.target.value },
                    })
                  }
                  placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..."
                  className="sf-field font-code text-[13px]"
                />
              </div>

              <div>
                <label className="sf-label">{t('settings.feishu.secret')}</label>
                <input
                  type="password"
                  value={config.feishu.sign_secret || ''}
                  onChange={e =>
                    setConfig({
                      ...config,
                      feishu: { ...config.feishu, sign_secret: e.target.value },
                    })
                  }
                  placeholder={t('settings.feishu.secretPlaceholder')}
                  className="sf-field font-code text-[13px]"
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-[13px] text-ink-3 min-w-0">
                  {t('settings.feishu.desc')}
                </span>
                <button
                  onClick={() => handleTestChannel('FEISHU')}
                  disabled={testingChannel === 'FEISHU'}
                  className="sf-btn sf-btn-secondary"
                >
                  <Send className="w-4 h-4" />
                  <span>{testingChannel === 'FEISHU' ? t('settings.feishu.testing') : t('settings.feishu.test')}</span>
                </button>
              </div>
            </div>
          </Panel>

          {/* Email SMTP Pipeline */}
          <Panel
            title={t('settings.smtp.title')}
            actions={
              <label className="flex items-center cursor-pointer gap-2">
                <span className="text-[13px] text-ink-3">
                  {config.smtp.enabled ? t('settings.active') : t('settings.disabled')}
                </span>
                <input
                  type="checkbox"
                  checked={config.smtp.enabled}
                  onChange={e =>
                    setConfig({
                      ...config,
                      smtp: { ...config.smtp, enabled: e.target.checked },
                    })
                  }
                  className="cursor-pointer"
                />
              </label>
            }
          >
            <div className="space-y-4">
              <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-x-4 gap-y-4">
                <div className="min-w-0">
                  <label className="sf-label">{t('settings.smtp.host')}</label>
                  <input
                    type="text"
                    value={config.smtp.host}
                    onChange={e =>
                      setConfig({
                        ...config,
                        smtp: { ...config.smtp, host: e.target.value },
                      })
                    }
                    className="sf-field font-code text-[13px]"
                  />
                </div>

                <div className="min-w-0">
                  <label className="sf-label">{t('settings.smtp.port')}</label>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <input
                      type="number"
                      value={config.smtp.port}
                      onChange={e =>
                        setConfig({
                          ...config,
                          // Allow clearing while typing; clamp to a positive integer on commit.
                          smtp: {
                            ...config.smtp,
                            port: e.target.value === '' ? ('' as unknown as number) : Math.max(1, parseInt(e.target.value, 10) || 1),
                          },
                        })
                      }
                      onBlur={e => {
                        if (e.target.value === '') {
                          setConfig({ ...config, smtp: { ...config.smtp, port: 587 } });
                        }
                      }}
                      min={1}
                      className="sf-field w-24 tabular-nums"
                    />
                    <label className="flex items-center gap-1.5 text-[13px] text-ink-3 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={config.smtp.secure}
                        onChange={e =>
                          setConfig({
                            ...config,
                            smtp: { ...config.smtp, secure: e.target.checked },
                          })
                        }
                      />
                      <span>SSL/TLS</span>
                    </label>
                  </div>
                </div>

                <div className="min-w-0">
                  <label className="sf-label">{t('settings.smtp.user')}</label>
                  <input
                    type="text"
                    value={config.smtp.auth_user}
                    onChange={e =>
                      setConfig({
                        ...config,
                        smtp: { ...config.smtp, auth_user: e.target.value },
                      })
                    }
                    className="sf-field"
                  />
                </div>

                <div className="min-w-0">
                  <label className="sf-label">{t('settings.smtp.pass')}</label>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={config.smtp.auth_pass}
                      onChange={e =>
                        setConfig({
                          ...config,
                          smtp: { ...config.smtp, auth_pass: e.target.value },
                        })
                      }
                      className="sf-field pr-9"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      title={t('settings.smtp.togglePassword')}
                      aria-label={t('settings.smtp.togglePassword')}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-3 hover:text-ink"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div className="min-[420px]:col-span-2 min-w-0">
                  <label className="sf-label">
                    {t('settings.smtp.recipients')}
                  </label>
                  <input
                    type="text"
                    value={recipientInput}
                    onChange={e => setRecipientInput(e.target.value)}
                    placeholder="alice@fund.com, bob@fund.com"
                    className="sf-field"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-[13px] text-ink-3 min-w-0">
                  {t('settings.smtp.desc')}
                </span>
                <button
                  onClick={() => handleTestChannel('EMAIL')}
                  disabled={testingChannel === 'EMAIL'}
                  className="sf-btn sf-btn-secondary"
                >
                  <Mail className="w-4 h-4" />
                  <span>{testingChannel === 'EMAIL' ? t('settings.smtp.sending') : t('settings.smtp.test')}</span>
                </button>
              </div>
            </div>
          </Panel>

          {/* Diagnostic Test Output Banner */}
          {testResult && (
            <div className="sf-notice" data-tone={testResult.success ? 'up' : 'down'}>
              {testResult.success ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <div className="font-semibold">
                  {t('settings.test.result', { channel: testResult.channel })}
                </div>
                <div className="mt-1 leading-relaxed break-words">{testResult.message}</div>
              </div>
            </div>
          )}
        </div>

        {/* Column 2: Notification Policies & Platform Diagnostics */}
        <div className="space-y-7 min-w-0">
          {/* Rule Policies & Aggregation */}
          <Panel title={t('settings.rules.title')}>
            <div className="space-y-4 text-xs">
              {/* Aggregation window & Alert frequency setting */}
              <div className="space-y-3 pb-4 border-b border-line">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h4 className="sf-subhead">{t('settings.rules.frequency')}</h4>
                    <div className="text-[13px] text-ink-3 mt-0.5">
                      {t('settings.rules.frequencyDesc')}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      id="anti-storm-toggle"
                      checked={config.rules.aggregate_5m_window}
                      onChange={e =>
                        setConfig({
                          ...config,
                          rules: { ...config.rules, aggregate_5m_window: e.target.checked },
                        })
                      }
                      className="cursor-pointer"
                    />
                    <label htmlFor="anti-storm-toggle" className="text-[13px] text-ink-2 cursor-pointer select-none">
                      {t('settings.rules.dedup')}
                    </label>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
                  <div className="flex items-center gap-2">
                    <span className="text-[13px] font-semibold text-ink-2">
                      {t('settings.rules.interval')}
                    </span>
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
                          if (!isNaN(parsed) && parsed > 0) {
                            const val = Math.min(1440, parsed);
                            setConfig({
                              ...config,
                              rules: { ...config.rules, aggregation_window_minutes: val },
                            });
                          }
                        }
                      }}
                      onBlur={() => {
                        const parsed = parseInt(windowInput, 10);
                        const valid = !isNaN(parsed) && parsed > 0 ? Math.min(1440, parsed) : 5;
                        setWindowInput(String(valid));
                        setConfig({
                          ...config,
                          rules: { ...config.rules, aggregation_window_minutes: valid },
                        });
                      }}
                      className="sf-field w-20 text-right tabular-nums"
                      title={t('settings.rules.intervalTitle')}
                    />
                    <span className="text-[13px] text-ink-3">{t('settings.rules.perMinutes')}</span>
                  </div>

                  {/* Quick Preset Buttons */}
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13px] text-ink-3">{t('settings.rules.presets')}</span>
                    <div className="sf-seg">
                      {[1, 3, 5, 15, 30, 60].map(mins => (
                        <button
                          key={mins}
                          type="button"
                          onClick={() => {
                            setWindowInput(String(mins));
                            setConfig({
                              ...config,
                              rules: { ...config.rules, aggregation_window_minutes: mins },
                            });
                          }}
                          aria-pressed={(config.rules.aggregation_window_minutes ?? 5) === mins}
                          className="tabular-nums"
                        >
                          {mins}m
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Individual Rules */}
              <div className="sf-rows">
                {[
                  {
                    id: 'notify_on_kill_switch',
                    title: t('settings.rules.killTitle'),
                    desc: t('settings.rules.killDesc'),
                    checked: config.rules.notify_on_kill_switch,
                    color: 'text-down',
                  },
                  {
                    id: 'notify_on_gate_violation',
                    title: t('settings.rules.gateTitle'),
                    desc: t('settings.rules.gateDesc'),
                    checked: config.rules.notify_on_gate_violation,
                    color: 'text-warn',
                  },
                  {
                    id: 'notify_on_execution',
                    title: t('settings.rules.execTitle'),
                    desc: t('settings.rules.execDesc'),
                    checked: config.rules.notify_on_execution,
                    color: 'text-ink',
                  },
                  {
                    id: 'notify_on_model_falsification',
                    title: t('settings.rules.falsTitle'),
                    desc: t('settings.rules.falsDesc'),
                    checked: config.rules.notify_on_model_falsification,
                    color: 'text-ink',
                  },
                ].map(rule => (
                  <label
                    key={rule.id}
                    className="py-3 flex items-center justify-between gap-3 cursor-pointer"
                  >
                    <div className="min-w-0">
                      <div className={`font-semibold ${rule.color}`}>{rule.title}</div>
                      <div className="text-[13px] text-ink-3 mt-0.5">{rule.desc}</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={rule.checked}
                      onChange={e =>
                        setConfig({
                          ...config,
                          rules: {
                            ...config.rules,
                            [rule.id]: e.target.checked,
                          },
                        })
                      }
                      className="cursor-pointer shrink-0"
                    />
                  </label>
                ))}
              </div>
            </div>
          </Panel>

          {/* Connection & Platform Diagnostics */}
          <Panel title={t('settings.diag.title')}>
            <div className="space-y-4">
              <Readout
                label={t('settings.diag.title')}
                action={
                  <button
                    onClick={runLatencyTest}
                    disabled={pingLoading}
                    className="sf-btn sf-btn-secondary"
                  >
                    <RefreshCw className={`w-4 h-4 ${pingLoading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
                    <span>{t('settings.diag.ping')}</span>
                  </button>
                }
              >
                <ReadoutItem
                  label={t('settings.diag.latency')}
                  value={diagnosticPing.pingMs === null ? '--' : `${diagnosticPing.pingMs} ms`}
                  note={diagnosticPing.status}
                  tone={diagnosticPing.pingMs === null ? 'muted' : undefined}
                />
                <ReadoutItem
                  label={t('settings.diag.binance')}
                  value={binanceAccount?.connected ? t('settings.diag.connected') : t('settings.diag.standby')}
                  note={t('settings.diag.auth', { state: binanceAccount?.authenticated ? t('settings.diag.liveKey') : t('settings.diag.readonly') })}
                  tone={binanceAccount?.connected ? undefined : 'muted'}
                />
                <ReadoutItem
                  label={t('settings.diag.policy')}
                  value={safetyState}
                  note={t('settings.diag.failClosed')}
                  tone={safetyState === 'NORMAL' ? 'up' : safetyState === 'HALTED' ? 'down' : 'warn'}
                />
                <ReadoutItem
                  label={t('settings.diag.heartbeat')}
                  value={backendConnected ? t('settings.diag.nominal') : t('settings.diag.offline')}
                  note={t('settings.diag.port', { host: window.location.host })}
                />
              </Readout>

              {/* A description of where secrets live, not a status: no pass colour (DESIGN.md: The Bound-Indicator Rule). */}
              <div className="sf-notice">
                <Lock className="w-4 h-4 text-ink-3 shrink-0 mt-0.5" />
                <span className="min-w-0">
                  {t('settings.diag.credential')} <span className="text-ink-2">{t('settings.diag.encrypted')}</span>
                </span>
              </div>
            </div>
          </Panel>
        </div>
      </div>

      {/* The interactive CLI lives here, beside the channels and diagnostics it reports into (moved from the cockpit, 2026-11-10) */}
      <CommandConsole />
    </div>
  );
};
