import React, { useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw, Search } from 'lucide-react';

import { useI18n, type TFunction } from '../i18n';
import { readablePayload, useAuditLog, type AuditItem, type AuditScope, type AuditStream } from '../hooks/useAuditLog';
import { type PageSize } from '../utils/paging';
import { Pager } from './ui/Pager';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

// Audit log (#/governance/audit): persisted event bus (sigforge_events.db) and decision
// ledger (sigforge_decision_ledger.db) presented with human-readable summaries and expandable raw JSON.

const formatDay = (iso: string | null | undefined) => (iso ? iso.slice(0, 10) : '--');
const formatClock = (iso: string | null | undefined) => (iso ? iso.slice(11, 19) : '--');
const formatSpan = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

interface ParsedAuditView {
  categoryLabel: string;
  tone: TagTone;
  highlights: { label: string; value: string; accent?: TagTone }[];
  headline: string | null;
  kvPairs: { key: string; value: string }[];
}

function safeParseJson(preview: string): Record<string, unknown> | null {
  if (!preview || !preview.trim().startsWith('{')) return null;
  try {
    const obj = JSON.parse(preview);
    return obj && typeof obj === 'object' && !Array.isArray(obj) ? (obj as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function classifyKind(kind: string, parsed: Record<string, unknown> | null, t: TFunction): { label: string; tone: TagTone } {
  const k = kind.toLowerCase();
  const statusVal = String(parsed?.status ?? parsed?.verdict ?? parsed?.outcome ?? parsed?.decision ?? '').toLowerCase();

  if (k.includes('fill') || statusVal.includes('fill') || statusVal === 'pass' || statusVal === 'approved' || statusVal === 'enter') {
    return { label: t('audit.categories.orderFilled'), tone: 'up' };
  }
  if (k.includes('reject') || k.includes('fail') || k.includes('error') || statusVal.includes('reject') || statusVal.includes('fail') || statusVal === 'declined') {
    return { label: t('audit.categories.orderRejected'), tone: 'down' };
  }
  if (k.includes('block') || k.includes('halt') || k.includes('risk') || statusVal.includes('block') || statusVal.includes('halt')) {
    return { label: t('audit.categories.riskBlocked'), tone: 'warn' };
  }
  if (k.includes('submit') || k.includes('order')) return { label: t('audit.categories.orderSubmitted'), tone: 'tide' };
  if (k.includes('intent')) return { label: t('audit.categories.tradeIntent'), tone: 'tide' };
  if (k.includes('decision')) return { label: t('audit.categories.decision'), tone: 'neutral' };
  if (k.includes('outcome')) return { label: t('audit.categories.outcome'), tone: 'neutral' };
  if (k.includes('gate') || k.includes('alpha')) return { label: t('audit.categories.gate'), tone: 'neutral' };
  if (k.includes('market') || k.includes('tick') || k.includes('bar')) return { label: t('audit.categories.market'), tone: 'neutral' };
  if (k.includes('forecast') || k.includes('predict')) return { label: t('audit.categories.forecast'), tone: 'neutral' };
  if (k.includes('research')) return { label: t('audit.categories.research'), tone: 'sim' };
  if (k.includes('exec')) return { label: t('audit.categories.execution'), tone: 'tide' };
  return { label: t('audit.categories.system'), tone: 'neutral' };
}

function firstStr(obj: Record<string, unknown> | null, keys: string[]): string | null {
  if (!obj) return null;
  for (const key of keys) {
    const val = obj[key];
    if (val !== undefined && val !== null && val !== '') {
      if (typeof val === 'number') return Number.isFinite(val) ? (Number.isInteger(val) ? String(val) : val.toFixed(4).replace(/\.?0+$/, '')) : null;
      if (typeof val === 'boolean') return String(val);
      if (typeof val === 'string') return val;
    }
  }
  return null;
}

function summarizeAuditItem(item: AuditItem, t: TFunction): ParsedAuditView {
  const parsed = safeParseJson(item.payloadPreview);
  const { label: categoryLabel, tone } = classifyKind(item.kind, parsed, t);
  const highlights: ParsedAuditView['highlights'] = [];

  const symbol = firstStr(parsed, ['symbol', 'instrument', 'ticker', 'pair']);
  const side = firstStr(parsed, ['side', 'direction', 'action']);
  const strategy = firstStr(parsed, ['sleeve_id', 'strategy_id', 'unit_id', 'rule_id', 'model']);
  const record = firstStr(parsed, ['record_id', 'order_id', 'decision_id', 'proposal_id']);
  const status = firstStr(parsed, ['status', 'verdict', 'outcome', 'decision', 'state']);
  const qty = firstStr(parsed, ['qty', 'quantity', 'filled_qty', 'size']);
  const price = firstStr(parsed, ['price', 'fill_price', 'avg_price', 'limit_price']);
  const notional = firstStr(parsed, ['notional', 'notional_usdt', 'usdt', 'pnl', 'net_pnl']);
  const reason = firstStr(parsed, ['reason', 'message', 'detail', 'error', 'summary', 'note']);

  if (symbol) highlights.push({ label: t('audit.labels.symbol'), value: symbol });
  if (side) {
    const up = side.toUpperCase();
    const sideTone: TagTone = up.includes('BUY') || up.includes('LONG') ? 'up' : up.includes('SELL') || up.includes('SHORT') ? 'down' : 'neutral';
    highlights.push({ label: t('audit.labels.side'), value: up, accent: sideTone });
  }
  if (strategy) highlights.push({ label: t('audit.labels.strategy'), value: strategy });
  if (status) highlights.push({ label: t('audit.labels.status'), value: status });
  if (qty) highlights.push({ label: t('audit.labels.qty'), value: qty });
  if (price) highlights.push({ label: t('audit.labels.price'), value: price });
  if (notional) highlights.push({ label: t('audit.labels.notional'), value: notional });
  if (record && !strategy) highlights.push({ label: t('audit.labels.record'), value: record });

  const kvPairs: { key: string; value: string }[] = [];
  if (parsed) {
    for (const [k, v] of Object.entries(parsed)) {
      if (v === null || v === undefined || v === '') continue;
      const valStr = typeof v === 'object' ? JSON.stringify(v) : String(v);
      kvPairs.push({ key: k, value: valStr });
    }
  }

  return {
    categoryLabel,
    tone,
    highlights,
    headline: reason ?? (highlights.length === 0 && item.payloadPreview ? readablePayload(item.payloadPreview, false) : null),
    kvPairs,
  };
}

export const AuditTrail: React.FC = () => {
  const [tab, setTab] = useState<AuditStream>('events');

  return <StoreLog key={tab} stream={tab} onStream={setTab} />;
};

const StoreLog: React.FC<{ stream: AuditStream; onStream: (stream: AuditStream) => void }> = ({ stream, onStream }) => {
  const { t } = useI18n();
  const [scope, setScope] = useState<AuditScope>('runtime');
  const [kind, setKind] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setPage(1), [scope, kind]);
  const { data, error, loading, refresh } = useAuditLog({ stream, scope, kind, page, pageSize });
  const kinds = Object.entries(data?.kinds ?? {});
  const totalAll = kinds.reduce((a, [, n]) => a + n, 0);

  const visibleItems = useMemo(() => {
    const items = data?.items ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(it =>
      it.kind.toLowerCase().includes(q) ||
      (it.origin ?? '').toLowerCase().includes(q) ||
      (it.correlationId ?? '').toLowerCase().includes(q) ||
      it.payloadPreview.toLowerCase().includes(q),
    );
  }, [data?.items, search]);

  const storeLabel = stream === 'events' ? t('audit.readout.storeEvents') : t('audit.readout.storeDecisions');

  return (
    <>
      <ScreenHead
        title={t('audit.title')}
        lede={t('audit.subtitle')}
        actions={
          <div className="sf-seg">
            {(['events', 'decisions'] as const).map(k => (
              <button key={k} type="button" onClick={() => onStream(k)} aria-pressed={stream === k}>
                {t(`audit.tab.${k}`)}
              </button>
            ))}
          </div>
        }
      >
        <Readout
          label={t('audit.title')}
          action={
            <button type="button" onClick={() => void refresh()} disabled={loading} className="sf-btn sf-btn-secondary">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('audit.refresh')}</span>
            </button>
          }
        >
          <ReadoutItem lead label={t('audit.readout.store')} value={storeLabel} note={data?.source ?? undefined} />
          <ReadoutItem label={t('audit.readout.total')} value={String(totalAll)} />
          <ReadoutItem label={t('audit.readout.span')} value={`${formatSpan(data?.firstTime)} → ${formatSpan(data?.lastTime)}`} />
          <ReadoutItem label={t('audit.readout.integrity')} value={t('audit.readout.integrityValue')} note={t('audit.readout.integrityNote')} />
        </Readout>
      </ScreenHead>

      {error && (
        <div className="sf-notice" data-tone="down" role="alert">
          <span className="break-all">{error}</span>
        </div>
      )}

      <Panel title={storeLabel} marks>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="sf-seg">
            {(['runtime', 'workspace'] as const).map(s => (
              <button key={s} type="button" onClick={() => { setScope(s); setKind(''); }} aria-pressed={scope === s}>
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
          <div className="relative min-w-[14rem] max-w-sm flex-1">
            <Search className="w-3.5 h-3.5 text-ink-4 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder={t('audit.searchPlaceholder')}
              className="sf-field w-full !pl-8"
            />
          </div>
        </div>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('audit.col.time')}</th>
                <th>{t('audit.col.kind')}</th>
                <th>{t('audit.col.summary')}</th>
                <th>{t('audit.col.source')}</th>
              </tr>
            </thead>
            <tbody>
              {visibleItems.map(item => {
                const key = `${item.id}-${item.time}`;
                const isOpen = open === key;
                const view = summarizeAuditItem(item, t);
                return (
                  <React.Fragment key={key}>
                    <tr className="cursor-pointer hover:bg-hover align-top" onClick={() => setOpen(isOpen ? null : key)}>
                      <td className="whitespace-nowrap tabular-nums">
                        <div className="text-[13px] font-medium text-ink">{formatClock(item.time)}</div>
                        <div className="text-[12px] text-ink-4">{formatDay(item.time)}</div>
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center gap-1.5">
                          <Tag tone={view.tone}>{view.categoryLabel}</Tag>
                        </div>
                        <div className="mt-1 font-code text-[12px] text-ink-4">{item.kind}</div>
                      </td>
                      <td className="min-w-[20rem] max-w-xl">
                        {view.highlights.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {view.highlights.map((h, i) => (
                              <span
                                key={`${h.label}-${i}`}
                                className="inline-flex items-center gap-1 px-1.5 py-0.5 bg-inset text-[12px]"
                              >
                                <span className="text-ink-4">{h.label}</span>
                                <span
                                  className={`font-semibold ${
                                    h.accent === 'up' ? 'text-up' : h.accent === 'down' ? 'text-down' : 'text-ink'
                                  }`}
                                >
                                  {h.value}
                                </span>
                              </span>
                            ))}
                          </div>
                        )}
                        {view.headline && (
                          <p className={`${view.highlights.length > 0 ? 'mt-1.5' : ''} text-[13px] text-ink-2 line-clamp-2 [overflow-wrap:anywhere]`}>
                            {view.headline}
                          </p>
                        )}
                        {!view.highlights.length && !view.headline && <span className="text-ink-4">--</span>}
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="text-[13px] text-ink-2">{item.origin ?? '--'}</div>
                        <div className="mt-1 flex items-center gap-2 text-[12px] text-ink-4">
                          {item.correlationId && (
                            <span className="font-code max-w-[8rem] truncate" title={item.correlationId}>
                              {item.correlationId}
                            </span>
                          )}
                          <span className="inline-flex items-center gap-0.5 text-tide font-medium">
                            {isOpen ? (
                              <>
                                <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                                {t('audit.actions.collapse')}
                              </>
                            ) : (
                              <>
                                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                                {t('audit.actions.expand')}
                              </>
                            )}
                          </span>
                        </div>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr>
                        <td colSpan={4} className="py-3">
                          <div className="sf-well space-y-3">
                            <div>
                              <div className="text-[12px] font-semibold text-ink mb-1.5">{t('audit.labels.structured')}</div>
                              {view.kvPairs.length > 0 ? (
                                <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-4 gap-y-1.5 text-[12px]">
                                  {view.kvPairs.map(kv => (
                                    <div key={kv.key} className="flex gap-2 min-w-0 border-b border-line/60 pb-1">
                                      <dt className="font-code text-ink-4 shrink-0">{kv.key}</dt>
                                      <dd className="text-ink-2 break-all m-0">{kv.value}</dd>
                                    </div>
                                  ))}
                                </dl>
                              ) : (
                                <p className="text-[12px] text-ink-4">{t('audit.labels.noStructured')}</p>
                              )}
                            </div>
                            <details className="border-t border-line pt-2">
                              <summary className="cursor-pointer text-[12px] text-ink-3 hover:text-ink font-medium">
                                {t('audit.labels.rawPayload')}
                              </summary>
                              <pre className="mt-2 whitespace-pre-wrap font-code text-[12px] text-ink [overflow-wrap:anywhere]">
                                {readablePayload(item.payloadPreview, true)}
                              </pre>
                              {item.payloadChars > item.payloadPreview.length && (
                                <div className="text-ink-4 text-[12px] mt-1">
                                  {t('audit.truncated', { shown: item.payloadPreview.length, total: item.payloadChars })}
                                </div>
                              )}
                            </details>
                            <div className="text-ink-4 text-[12px] [overflow-wrap:anywhere] border-t border-line pt-2">
                              {t('audit.labels.traceMeta')}:{' '}
                              {[`id=${item.id}`, item.correlationId && `corr=${item.correlationId}`, item.traceId && `trace=${item.traceId}`, item.refId && `ref=${item.refId}`]
                                .filter(Boolean)
                                .join(' · ')}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {data && !visibleItems.length && (
                <tr>
                  <td colSpan={4} className="sf-empty">
                    {data.items.length > 0 ? t('audit.emptyFilter') : t('audit.emptyStore', { source: data.source ?? '--' })}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {data && data.total > 0 && <Pager page={page} pageSize={pageSize} total={data.total} onPage={setPage} onPageSize={setPageSize} />}
      </Panel>
    </>
  );
};
