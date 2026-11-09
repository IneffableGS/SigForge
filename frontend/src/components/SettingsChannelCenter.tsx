import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import {
  Bell,
  Mail,
  Send,
  ShieldAlert,
  Server,
  Activity,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Key,
  Lock,
  Layers,
  Radio,
  Clock,
  Eye,
  EyeOff,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';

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
    <div className="space-y-6">
      {/* Workbench Banner */}
      <div className="bg-surface border border-slate-800 rounded-xl p-6 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-cyan-950 border border-cyan-800 flex items-center justify-center text-cyan-400 shadow-lg">
              <Bell className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-extrabold text-slate-100 flex items-center gap-2">
                {t('settings.title')}
              </h1>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('settings.subtitle')}
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <button
              onClick={handleSave}
              className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs flex items-center gap-2 transition-all shadow-md"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{t('settings.save')}</span>
            </button>
            {saveSuccess && (
              <span className="text-xs font-mono text-emerald-400 bg-emerald-950/80 border border-emerald-800 px-2.5 py-1 rounded">
                {t('settings.saved')}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Main Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Notification Channels */}
        <div className="space-y-6">
          {/* Feishu / Lark Robot Webhook */}
          <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Send className="w-4 h-4 text-cyan-400" />
                <h3 className="font-extrabold text-sm text-slate-100">{t('settings.feishu.title')}</h3>
              </div>
              <label className="flex items-center cursor-pointer space-x-2">
                <span className="text-xs font-mono text-slate-400">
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
                  className="rounded bg-slate-950 border-slate-700 text-cyan-500 focus:ring-0 cursor-pointer"
                />
              </label>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.feishu.webhook')}</label>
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
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.feishu.secret')}</label>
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
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                />
              </div>

              <div className="pt-2 flex items-center justify-between">
                <span className="text-[11px] text-slate-400">
                  {t('settings.feishu.desc')}
                </span>
                <button
                  onClick={() => handleTestChannel('FEISHU')}
                  disabled={testingChannel === 'FEISHU'}
                  className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold border border-slate-700 transition-all flex items-center gap-1.5"
                >
                  <Send className="w-3.5 h-3.5 text-cyan-400" />
                  <span>{testingChannel === 'FEISHU' ? t('settings.feishu.testing') : t('settings.feishu.test')}</span>
                </button>
              </div>
            </div>
          </div>

          {/* Email SMTP Pipeline */}
          <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Mail className="w-4 h-4 text-slate-400" />
                <h3 className="font-extrabold text-sm text-slate-100">{t('settings.smtp.title')}</h3>
              </div>
              <label className="flex items-center cursor-pointer space-x-2">
                <span className="text-xs font-mono text-slate-400">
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
                  className="rounded bg-slate-950 border-slate-700 text-cyan-600 focus:ring-0 cursor-pointer"
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.smtp.host')}</label>
                <input
                  type="text"
                  value={config.smtp.host}
                  onChange={e =>
                    setConfig({
                      ...config,
                      smtp: { ...config.smtp, host: e.target.value },
                    })
                  }
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.smtp.port')}</label>
                <div className="flex items-center space-x-2">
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
                    className="w-20 px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                  />
                  <label className="flex items-center space-x-1.5 text-slate-400 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={config.smtp.secure}
                      onChange={e =>
                        setConfig({
                          ...config,
                          smtp: { ...config.smtp, secure: e.target.checked },
                        })
                      }
                      className="rounded bg-slate-950 border-slate-700 text-cyan-600"
                    />
                    <span>SSL/TLS</span>
                  </label>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.smtp.user')}</label>
                <input
                  type="text"
                  value={config.smtp.auth_user}
                  onChange={e =>
                    setConfig({
                      ...config,
                      smtp: { ...config.smtp, auth_user: e.target.value },
                    })
                  }
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-mono">{t('settings.smtp.pass')}</label>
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
                    className="w-full px-3 py-2 pr-8 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    title={t('settings.smtp.togglePassword')}
                    aria-label={t('settings.smtp.togglePassword')}
                    className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-200"
                  >
                    {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              <div className="col-span-2">
                <label className="block text-slate-400 mb-1 font-mono">
                  {t('settings.smtp.recipients')}
                </label>
                <input
                  type="text"
                  value={recipientInput}
                  onChange={e => setRecipientInput(e.target.value)}
                  placeholder="alice@fund.com, bob@fund.com"
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-200 font-mono text-xs focus:border-cyan-500 outline-none"
                />
              </div>
            </div>

            <div className="pt-2 flex items-center justify-between">
              <span className="text-[11px] text-slate-400">
                {t('settings.smtp.desc')}
              </span>
              <button
                onClick={() => handleTestChannel('EMAIL')}
                disabled={testingChannel === 'EMAIL'}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold border border-slate-700 transition-all flex items-center gap-1.5 text-xs"
              >
                <Mail className="w-3.5 h-3.5 text-slate-400" />
                <span>{testingChannel === 'EMAIL' ? t('settings.smtp.sending') : t('settings.smtp.test')}</span>
              </button>
            </div>
          </div>

          {/* Diagnostic Test Output Banner */}
          {testResult && (
            <div
              className={`p-4 rounded-xl border text-xs font-mono flex items-start space-x-3 ${
                testResult.success
                  ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300'
                  : 'bg-rose-950/40 border-rose-800 text-rose-300'
              }`}
            >
              {testResult.success ? (
                <CheckCircle2 className="w-4 h-4 flex-shrink-0 text-emerald-400 mt-0.5" />
              ) : (
                <AlertTriangle className="w-4 h-4 flex-shrink-0 text-rose-400 mt-0.5" />
              )}
              <div>
                <div className="font-bold">
                  {t('settings.test.result', { channel: testResult.channel })}
                </div>
                <div className="mt-1 leading-relaxed">{testResult.message}</div>
              </div>
            </div>
          )}
        </div>

        {/* Column 2: Notification Policies & Platform Diagnostics */}
        <div className="space-y-6">
          {/* Rule Policies & Aggregation */}
          <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex items-center space-x-2 pb-3 border-b border-slate-800">
              <ShieldAlert className="w-4 h-4 text-amber-400" />
              <h3 className="font-extrabold text-sm text-slate-100">{t('settings.rules.title')}</h3>
            </div>

            <div className="space-y-3 text-xs">
              {/* Aggregation window & Alert frequency setting */}
              <div className="p-3.5 bg-cyan-950/30 border border-cyan-800/60 rounded-lg space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-bold text-cyan-300 flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5" />
                      <span>{t('settings.rules.frequency')}</span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {t('settings.rules.frequencyDesc')}
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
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
                      className="rounded bg-slate-950 border-slate-700 text-cyan-500 focus:ring-0 cursor-pointer"
                    />
                    <label htmlFor="anti-storm-toggle" className="text-[11px] text-slate-300 cursor-pointer select-none">
                      {t('settings.rules.dedup')}
                    </label>
                  </div>
                </div>

                <div className="pt-2.5 border-t border-cyan-900/40 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center space-x-2">
                    <span className="text-xs font-mono font-bold text-slate-200">
                      {t('settings.rules.interval')}
                    </span>
                    <div className="flex items-center bg-slate-950 border border-cyan-700/80 rounded-lg px-2 py-0.5 focus-within:border-cyan-400">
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
                        className="w-16 bg-transparent text-cyan-300 text-right font-mono font-black focus:outline-none text-xs"
                        title={t('settings.rules.intervalTitle')}
                      />
                      <span className="text-xs font-mono text-slate-400 ml-1">{t('settings.rules.perMinutes')}</span>
                    </div>
                  </div>

                  {/* Quick Preset Buttons */}
                  <div className="flex items-center space-x-1 font-mono text-[11px]">
                    <span className="text-slate-400 mr-1 text-[11px]">{t('settings.rules.presets')}</span>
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
                        className={`px-2 py-0.5 rounded transition-all ${
                          (config.rules.aggregation_window_minutes ?? 5) === mins
                            ? 'bg-cyan-600 text-slate-950 font-bold shadow-sm'
                            : 'bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-slate-200 border border-slate-800'
                        }`}
                      >
                        {mins}m
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Individual Rules */}
              {[
                {
                  id: 'notify_on_kill_switch',
                  title: t('settings.rules.killTitle'),
                  desc: t('settings.rules.killDesc'),
                  checked: config.rules.notify_on_kill_switch,
                  color: 'text-rose-400',
                },
                {
                  id: 'notify_on_gate_violation',
                  title: t('settings.rules.gateTitle'),
                  desc: t('settings.rules.gateDesc'),
                  checked: config.rules.notify_on_gate_violation,
                  color: 'text-amber-400',
                },
                {
                  id: 'notify_on_execution',
                  title: t('settings.rules.execTitle'),
                  desc: t('settings.rules.execDesc'),
                  checked: config.rules.notify_on_execution,
                  color: 'text-emerald-400',
                },
                {
                  id: 'notify_on_model_falsification',
                  title: t('settings.rules.falsTitle'),
                  desc: t('settings.rules.falsDesc'),
                  checked: config.rules.notify_on_model_falsification,
                  color: 'text-slate-400',
                },
              ].map(rule => (
                <label
                  key={rule.id}
                  className="p-3 bg-slate-950/60 border border-slate-800/80 rounded-lg flex items-center justify-between cursor-pointer hover:border-slate-700 transition-all"
                >
                  <div>
                    <div className={`font-bold ${rule.color}`}>{rule.title}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{rule.desc}</div>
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
                    className="rounded bg-slate-950 border-slate-700 text-cyan-500 focus:ring-0 cursor-pointer ml-3"
                  />
                </label>
              ))}
            </div>
          </div>

          {/* Connection & Platform Diagnostics */}
          <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Server className="w-4 h-4 text-emerald-400" />
                <h3 className="font-extrabold text-sm text-slate-100">{t('settings.diag.title')}</h3>
              </div>
              <button
                onClick={runLatencyTest}
                disabled={pingLoading}
                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 font-mono border border-slate-700 flex items-center gap-1.5 transition-all"
              >
                <RefreshCw className={`w-3 h-3 ${pingLoading ? 'animate-spin' : ''}`} />
                <span>{t('settings.diag.ping')}</span>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs font-mono">
              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
                <div className="text-slate-400">{t('settings.diag.latency')}</div>
                <div className={`text-base font-bold mt-1 ${diagnosticPing.pingMs === null ? 'text-slate-500' : 'text-slate-200'}`}>
                  {diagnosticPing.pingMs === null ? '--' : `${diagnosticPing.pingMs} ms`}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">{diagnosticPing.status}</div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
                <div className="text-slate-400">{t('settings.diag.binance')}</div>
                <div className={`text-base font-bold mt-1 ${binanceAccount?.connected ? 'text-slate-200' : 'text-slate-500'}`}>
                  {binanceAccount?.connected ? t('settings.diag.connected') : t('settings.diag.standby')}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {t('settings.diag.auth', { state: binanceAccount?.authenticated ? t('settings.diag.liveKey') : t('settings.diag.readonly') })}
                </div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
                <div className="text-slate-400">{t('settings.diag.policy')}</div>
                <div
                  className={`text-base font-bold mt-1 ${
                    safetyState === 'NORMAL' ? 'text-emerald-400' : safetyState === 'HALTED' ? 'text-rose-400' : 'text-amber-400'
                  }`}
                >
                  {safetyState}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">{t('settings.diag.failClosed')}</div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
                <div className="text-slate-400">{t('settings.diag.heartbeat')}</div>
                <div className="text-base font-bold text-slate-200 mt-1">
                  {backendConnected ? t('settings.diag.nominal') : t('settings.diag.offline')}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">{t('settings.diag.port', { host: window.location.host })}</div>
              </div>
            </div>

            {/* A description of where secrets live, not a status: no pass colour (DESIGN.md: The Bound-Indicator Rule). */}
            <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-lg text-xs flex items-center gap-2 text-slate-400">
              <Lock className="w-4 h-4 text-slate-400 shrink-0" />
              <span>{t('settings.diag.credential')}</span>
              <span className="text-slate-300">{t('settings.diag.encrypted')}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
