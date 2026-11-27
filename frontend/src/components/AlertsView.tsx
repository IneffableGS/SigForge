import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, RefreshCw, Search } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { filterAlerts, priorityLabel, priorityTone, type AlertEvent, type AlertFilter } from '../utils/alerts';
import { useI18n } from '../i18n';
import type { Level } from '../utils/experimental';
import { Pager } from './ui/Pager';
import { Panel } from './ui/Panel';
import { pageSlice, pageWindow, type PageSize } from '../utils/paging';
import { Tag, type TagTone } from './ui/Tag';

// 告警记录（CHG-2026-11-021）。只读：GET /api/notifications/history。
// 通知派发器评估过的每个事件都在这里，已发送和被压下的（P3 仅记录）都有，附策略给出的级别和原因。

const LEVEL_TONE: Record<Level, TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

export const AlertsView: React.FC = () => {
  const { t } = useI18n();
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [filter, setFilter] = useState<AlertFilter>({ priority: 'all', query: '' });
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);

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
  // A new filter starts at page 1; the 60 s refresh keeps the reader's page (the pager clamps it).
  useEffect(() => setPage(1), [filter]);
  const rows = pageSlice(shown, page, pageSize);
  const { start } = pageWindow(page, pageSize, shown.length);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="sf-seg">
          {(['all', 'P0', 'P1', 'P2', 'P3'] as const).map((p) => (
            <button
              key={p}
              onClick={() => setFilter({ ...filter, priority: p })}
              aria-pressed={filter.priority === p}
            >
              {p === 'all' ? t('alerts.all', { n: Object.values(counts).reduce((a, b) => a + b, 0) }) : `${p} ${priorityLabel(p)} ${counts[p] ?? 0}`}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-64 sm:ml-auto">
          <Search className="w-3.5 h-3.5 text-ink-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            value={filter.query}
            onChange={(e) => setFilter({ ...filter, query: e.target.value })}
            placeholder={t('alerts.searchPlaceholder')}
            className="sf-field w-full pl-9"
          />
        </div>
        <button onClick={load} className="sf-btn sf-btn-secondary">
          <RefreshCw className="w-3.5 h-3.5" />
          <span>{t('alerts.refresh')}</span>
        </button>
      </div>

      {error && (
        <div className="sf-notice flex items-center gap-2" data-tone="down">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="break-all">{error}</span>
        </div>
      )}

      <Panel marks>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('alerts.col.time')}</th>
                <th>{t('alerts.col.level')}</th>
                <th>{t('alerts.col.title')}</th>
                <th>{t('alerts.col.typeState')}</th>
                <th>{t('alerts.col.delivery')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((e, i) => {
                const key = `${e.recorded_at}-${start + i}`;
                return (
                  <React.Fragment key={key}>
                    <tr className="cursor-pointer hover:bg-hover" onClick={() => setOpen(open === key ? null : key)}>
                      <td className="whitespace-nowrap">{time(e.recorded_at)}</td>
                      <td className="whitespace-nowrap">
                        <Tag tone={LEVEL_TONE[priorityTone(e)]}>
                          {e.human_priority} {priorityLabel(e.human_priority)}
                        </Tag>
                      </td>
                      <td className="truncate max-w-md">{e.title || '--'}</td>
                      <td className="text-ink-3 whitespace-nowrap">{`${e.event_type} / ${e.state}`}</td>
                      <td className="whitespace-nowrap">{e.delivered ? t('alerts.delivered') : e.suppressed ? t('alerts.suppressed') : t('alerts.failed')}</td>
                    </tr>
                    {open === key && (
                      <tr>
                        <td colSpan={5} className="py-3">
                          <div className="sf-well space-y-1">
                            <div className="whitespace-pre-wrap text-ink [overflow-wrap:anywhere]">{e.body || t('alerts.noBody')}</div>
                            <div className="text-ink-4 [overflow-wrap:anywhere]">
                              {t('alerts.detail', {
                                policy: e.policy_reason ?? '--',
                                suppressed: e.suppressed ?? '--',
                                error: e.error ?? '--',
                                evidence: e.evidence_ref ?? '--',
                              })}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {!shown.length && (
                <tr>
                  <td colSpan={5} className="sf-empty">
                    {t('alerts.empty')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {shown.length > 0 && <Pager page={page} pageSize={pageSize} total={shown.length} onPage={setPage} onPageSize={setPageSize} />}
      </Panel>
    </div>
  );
};
