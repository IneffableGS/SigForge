import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Bell, RefreshCw, Search } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { filterAlerts, priorityLabel, priorityTone, type AlertEvent, type AlertFilter } from '../utils/alerts';
import { useI18n } from '../i18n';
import { TONE_CLASS } from '../utils/experimental';

// 告警记录（CHG-2026-11-021）。只读：GET /api/notifications/history。
// 通知派发器评估过的每个事件都在这里，已发送和被压下的（P3 仅记录）都有，附策略给出的级别和原因。

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

export const AlertsView: React.FC = () => {
  const { t } = useI18n();
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [filter, setFilter] = useState<AlertFilter>({ priority: 'all', query: '' });
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiFetch('/api/notifications/history?limit=1000')
      .then((res) => {
        if (!res.ok) throw new Error(`/api/notifications/history: HTTP ${res.status}`);
        return res.json();
      })
      .then((body) => {
        setEvents(Array.isArray(body?.events) ? body.events : []);
        setCounts(body?.counts ?? {});
        setError(null);
      })
      .catch((exc) => setError(String(exc)));
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const shown = useMemo(() => filterAlerts(events, filter), [events, filter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Bell className="w-4 h-4 text-cyan-300" />
        {(['all', 'P0', 'P1', 'P2', 'P3'] as const).map((p) => (
          <button
            key={p}
            onClick={() => setFilter({ ...filter, priority: p })}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${
              filter.priority === p ? 'bg-cyan-950 text-cyan-300 border-cyan-800' : 'bg-slate-900/60 text-slate-400 border-slate-800'
            }`}
          >
            {p === 'all' ? t('alerts.all', { n: Object.values(counts).reduce((a, b) => a + b, 0) }) : `${p} ${priorityLabel(p)} ${counts[p] ?? 0}`}
          </button>
        ))}
        <div className="flex items-center space-x-1 bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 ml-auto">
          <Search className="w-3.5 h-3.5 text-slate-500" />
          <input
            value={filter.query}
            onChange={(e) => setFilter({ ...filter, query: e.target.value })}
            placeholder={t('alerts.searchPlaceholder')}
            className="bg-transparent text-xs text-slate-200 outline-none w-48"
          />
        </div>
        <button onClick={load} className="flex items-center space-x-1 text-xs text-slate-400 hover:text-slate-200">
          <RefreshCw className="w-3.5 h-3.5" />
          <span>{t('alerts.refresh')}</span>
        </button>
      </div>

      {error && (
        <div className="flex items-center space-x-2 text-xs text-rose-300 border border-rose-800 bg-rose-950/40 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-4 shadow-xl">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">{t('alerts.col.time')}</th>
              <th>{t('alerts.col.level')}</th>
              <th className="text-left">{t('alerts.col.title')}</th>
              <th className="text-left">{t('alerts.col.typeState')}</th>
              <th>{t('alerts.col.delivery')}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((e, i) => {
              const key = `${e.recorded_at}-${i}`;
              return (
                <React.Fragment key={key}>
                  <tr className="border-t border-slate-800 cursor-pointer hover:bg-slate-900/60" onClick={() => setOpen(open === key ? null : key)}>
                    <td>{time(e.recorded_at)}</td>
                    <td className="text-center">
                      <span className={`px-2 py-0.5 rounded border text-[11px] font-bold ${TONE_CLASS[priorityTone(e)]}`}>
                        {e.human_priority} {priorityLabel(e.human_priority)}
                      </span>
                    </td>
                    <td className="truncate max-w-md">{e.title || '--'}</td>
                    <td className="text-slate-400">{`${e.event_type} / ${e.state}`}</td>
                    <td className="text-center">{e.delivered ? t('alerts.delivered') : e.suppressed ? t('alerts.suppressed') : t('alerts.failed')}</td>
                  </tr>
                  {open === key && (
                    <tr className="bg-slate-950/60">
                      <td colSpan={5} className="p-3 space-y-1">
                        <div className="whitespace-pre-wrap text-slate-200">{e.body || t('alerts.noBody')}</div>
                        <div className="text-slate-500">
                          {t('alerts.detail', {
                            policy: e.policy_reason ?? '--',
                            suppressed: e.suppressed ?? '--',
                            error: e.error ?? '--',
                            evidence: e.evidence_ref ?? '--',
                          })}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
            {!shown.length && (
              <tr>
                <td colSpan={5} className="text-slate-500 py-2">
                  {t('alerts.empty')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
