import React, { useEffect, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import type { AuditLogEntry } from '../types';
import { useI18n } from '../i18n';
import { readablePayload, useAuditLog, type AuditScope, type AuditStream } from '../hooks/useAuditLog';
import { pageSlice, type PageSize } from '../utils/paging';
import { Pager } from './ui/Pager';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

// Audit log: the backend's persisted event bus (sigforge_events.db) and decision ledger
// (sigforge_decision_ledger.db) via GET /api/audit/log, server-paged; plus this session's
// in-memory operations. Neither store is hash-chained, and the page says so.

type Tab = AuditStream | 'session';

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

export const AuditTrail: React.FC = () => {
  const { t } = useI18n();
  const [tab, setTab] = useState<Tab>('events');

  return (
    <div className="space-y-7">
      <ScreenHead title={t('audit.title')} lede={t('audit.subtitle')}>
        <div className="sf-seg">
          {(['events', 'decisions', 'session'] as const).map(k => (
            <button key={k} onClick={() => setTab(k)} aria-pressed={tab === k}>
              {t(`audit.tab.${k}`)}
            </button>
          ))}
        </div>
      </ScreenHead>
      {tab === 'session' ? <SessionLog /> : <StoreLog key={tab} stream={tab} />}
    </div>
  );
};

const StoreLog: React.FC<{ stream: AuditStream }> = ({ stream }) => {
  const { t } = useI18n();
  const [scope, setScope] = useState<AuditScope>('runtime');
  const [kind, setKind] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setPage(1), [scope, kind]);
  const { data, error, loading, refresh } = useAuditLog({ stream, scope, kind, page, pageSize });
  const kinds = Object.entries(data?.kinds ?? {});
  const totalAll = kinds.reduce((a, [, n]) => a + n, 0);

  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center gap-3">
        <div className="sf-seg">
          {(['runtime', 'workspace'] as const).map(s => (
            <button key={s} onClick={() => { setScope(s); setKind(''); }} aria-pressed={scope === s}>
              {t(`audit.scope.${s}`)}
            </button>
          ))}
        </div>
        <select value={kind} onChange={e => setKind(e.target.value)} className="sf-field w-auto" aria-label={t('audit.col.kind')}>
          <option value="">{t('audit.allKinds', { n: totalAll })}</option>
          {kinds.map(([k, n]) => (
            <option key={k} value={k}>{`${k} (${n})`}</option>
          ))}
        </select>
        <button onClick={() => void refresh()} disabled={loading} className="sf-btn sf-btn-secondary sm:ml-auto">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
          <span>{t('audit.refresh')}</span>
        </button>
      </div>

      <Readout label={t('audit.title')}>
        <ReadoutItem lead label={t('audit.readout.store')} value={data?.store ?? '--'} note={data?.source ?? undefined} />
        <ReadoutItem label={t('audit.readout.total')} value={String(totalAll)} />
        <ReadoutItem label={t('audit.readout.span')} value={`${time(data?.firstTime)} → ${time(data?.lastTime)}`} />
        <ReadoutItem label={t('audit.readout.integrity')} value={t('audit.readout.integrityValue')} note={t('audit.readout.integrityNote')} tone="warn" />
      </Readout>

      {error && (
        <div className="sf-notice" data-tone="down" role="alert">
          <span className="break-all">{error}</span>
        </div>
      )}

      <Panel>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('audit.col.time')}</th>
                <th>{t('audit.col.kind')}</th>
                <th>{t('audit.col.origin')}</th>
                <th>{t('audit.col.correlation')}</th>
                <th>{t('audit.col.payload')}</th>
              </tr>
            </thead>
            <tbody>
              {(data?.items ?? []).map(item => {
                const key = `${item.id}-${item.time}`;
                const isOpen = open === key;
                return (
                  <React.Fragment key={key}>
                    <tr className="cursor-pointer hover:bg-hover" onClick={() => setOpen(isOpen ? null : key)}>
                      <td className="whitespace-nowrap tabular-nums text-ink-3">{time(item.time)}</td>
                      <td><Tag>{item.kind}</Tag></td>
                      <td className="whitespace-nowrap text-ink-3">{item.origin ?? '--'}</td>
                      <td className="font-code text-[12px] text-ink-3 max-w-[12rem] truncate" title={item.correlationId ?? undefined}>{item.correlationId ?? '--'}</td>
                      <td className="font-code text-[12px] text-ink-2 max-w-md truncate">{item.payloadPreview ? readablePayload(item.payloadPreview, false) : '--'}</td>
                    </tr>
                    {isOpen && (
                      <tr>
                        <td colSpan={5} className="py-3">
                          <div className="sf-well space-y-1">
                            <pre className="whitespace-pre-wrap font-code text-[12px] text-ink [overflow-wrap:anywhere]">{readablePayload(item.payloadPreview, true)}</pre>
                            {item.payloadChars > item.payloadPreview.length && (
                              <div className="text-ink-4 text-[12px]">{t('audit.truncated', { shown: item.payloadPreview.length, total: item.payloadChars })}</div>
                            )}
                            <div className="text-ink-4 text-[12px] [overflow-wrap:anywhere]">
                              {[`id=${item.id}`, item.traceId && `trace=${item.traceId}`, item.refId && `ref=${item.refId}`].filter(Boolean).join(' · ')}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {data && !data.items.length && (
                <tr>
                  <td colSpan={5} className="sf-empty">{t('audit.emptyStore', { source: data.source ?? '--' })}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {data && data.total > 0 && <Pager page={page} pageSize={pageSize} total={data.total} onPage={setPage} onPageSize={setPageSize} />}
      </Panel>
    </div>
  );
};

const SessionLog: React.FC = () => {
  const { auditLogs } = useSigForge();
  const { t, formatTime } = useI18n();
  const [planeFilter, setPlaneFilter] = useState<string>('all');
  const [levelFilter, setLevelFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);
  useEffect(() => setPage(1), [planeFilter, levelFilter, searchQuery]);

  const filteredLogs = auditLogs.filter(log => {
    if (planeFilter !== 'all' && log.plane !== planeFilter) return false;
    if (levelFilter !== 'all' && log.level !== levelFilter) return false;
    if (searchQuery && !log.message.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  const levelTone = (level: AuditLogEntry['level']) => (level === 'WARN' ? 'warn' : level === 'ERROR' ? 'down' : 'neutral');

  const exportLogsAsJson = () => {
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(filteredLogs, null, 2));
    const anchor = document.createElement('a');
    anchor.setAttribute('href', dataStr);
    anchor.setAttribute('download', `sigforge_session_ops_${Date.now()}.json`);
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  };

  return (
    <div className="space-y-7">
      <div className="sf-notice" data-tone="warn">
        <span>{t('audit.session.note')}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input type="text" placeholder={t('audit.session.searchPlaceholder')} value={searchQuery} onChange={e => setSearchQuery(e.target.value)} className="sf-field w-full sm:w-56" />
        <select value={planeFilter} onChange={e => setPlaneFilter(e.target.value)} className="sf-field w-auto">
          <option value="all">{t('audit.session.allPlanes')}</option>
          {['Cognition', 'Policy', 'Execution', 'Evolution', 'Control'].map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        <select value={levelFilter} onChange={e => setLevelFilter(e.target.value)} className="sf-field w-auto">
          <option value="all">{t('audit.session.allLevels')}</option>
          {['INFO', 'GATE', 'EXECUTION', 'WARN', 'ERROR'].map(l => <option key={l} value={l}>{l}</option>)}
        </select>
        <button onClick={exportLogsAsJson} disabled={!filteredLogs.length} className="sf-btn sf-btn-secondary sm:ml-auto">
          <Download className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{t('audit.session.export')}</span>
        </button>
      </div>

      <Panel>
        {filteredLogs.length === 0 ? (
          <div className="sf-empty">{t('audit.session.empty')}</div>
        ) : (
          <>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <tbody>
                  {pageSlice(filteredLogs, page, pageSize).map(log => (
                    <tr key={log.id}>
                      <td className="whitespace-nowrap text-ink-3">{formatTime(log.timestamp)}</td>
                      <td><Tag tone={levelTone(log.level)}>{log.level}</Tag></td>
                      <td className="whitespace-nowrap text-ink-3">{log.plane}</td>
                      <td className="min-w-[16rem] text-ink [overflow-wrap:anywhere]">{log.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={pageSize} total={filteredLogs.length} onPage={setPage} onPageSize={setPageSize} />
          </>
        )}
      </Panel>
    </div>
  );
};
