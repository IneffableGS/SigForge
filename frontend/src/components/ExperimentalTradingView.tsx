import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { apiFetch } from '../utils/api';
import {
  eventStatusLabel,
  exitModeLabel,
  exitState,
  fmt,
  levelMovePct,
  mergeRunsWithCloseEvents,
  outcomeTone,
  planBook,
  planOrders,
  runError,
  type ExperimentalAccount,
  type OrderRow,
  type RebalancePlan,
  type StrategiesView,
  type Level,
  type UnattendedRun,
} from '../utils/experimental';
import { useI18n, type MessageKey } from '../i18n';
import { Panel } from './ui/Panel';
import { Tag, type TagTone } from './ui/Tag';

// 策略自动化调仓计划、止盈止损保护与事件专项监控（只读，嵌入策略运行页；持仓操作与原始订单/成交汇总收口在 OMS）。

const RESULT_CODES = ['OK', 'FAILED', 'STOPPED', 'DISABLED'];
const KNOWN_ORDER_OUTCOMES = new Set(['FILLED', 'PARTIALLY_FILLED', 'ERROR', 'SKIPPED', 'REJECTED', 'EXPIRED']);
const signedPnl = (v: number | null | undefined) =>
  typeof v === 'number' && Number.isFinite(v) ? `${v > 0 ? '+' : ''}${v.toFixed(4)}` : '--';
const pnlTone = (v: number | null | undefined) =>
  typeof v !== 'number' || !Number.isFinite(v) ? 'text-ink-4' : v > 0 ? 'text-up' : v < 0 ? 'text-down' : 'text-ink-3';

const LEVEL_TONE: Record<Level, TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };

const Badge: React.FC<{ level: Level; className?: string; children: React.ReactNode }> = ({ level, className, children }) => (
  <Tag tone={LEVEL_TONE[level]} className={className}>{children}</Tag>
);

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

const signedUsdt = (v: number) => (v > 0 ? 'long' : v < 0 ? 'short' : 'flat') as 'long' | 'short' | 'flat';

/** The plan's target book: every contract's target, what this run sent for it, and why not. */
const PlanBook: React.FC<{ env: string; planId: string }> = ({ env, planId }) => {
  const { t } = useI18n();
  const [plan, setPlan] = useState<RebalancePlan | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setPlan(null);
    setFailure(null);
    apiFetch(`/api/experimental/${env}/plans/${encodeURIComponent(planId)}`)
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const body = await res.json();
        if (live) setPlan(body?.plan ?? null);
      })
      .catch((exc) => live && setFailure(String(exc)));
    return () => {
      live = false;
    };
  }, [env, planId]);

  if (failure) return <div className="text-ink-4">{t('experimental.runs.detail.bookMissing', { reason: failure })}</div>;
  if (!plan) return <div className="text-ink-4">{t('experimental.runs.detail.bookLoading')}</div>;
  const rows = planBook(plan);
  const bookCols = '@[40rem]:grid-cols-[minmax(7.5rem,9.5rem)_minmax(5.75rem,7.5rem)_minmax(0,1.6fr)_minmax(0,1fr)]';
  const field = (label: string, value: React.ReactNode, align: 'left' | 'right' = 'left') => (
    <div className={`min-w-0 ${align === 'right' ? '@[40rem]:text-right' : ''}`}>
      <div className="text-[12px] leading-5 text-ink-4 @[40rem]:sr-only">{label}</div>
      <div className="[overflow-wrap:anywhere]">{value}</div>
    </div>
  );
  return (
    <div className="@container min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-1">
        <h4 className="sf-subhead">{t('experimental.runs.detail.book', { n: rows.length })}</h4>
        <span className="text-[13px] text-ink-4 [overflow-wrap:anywhere]">
          {t('experimental.runs.detail.planTimes', { created: time(plan.created_at), expires: time(plan.expires_at) })}
        </span>
      </div>
      <div className={`hidden gap-x-4 text-[12px] text-ink-4 pb-1 border-b border-line @[40rem]:grid ${bookCols}`}>
        <span>{t('experimental.runs.detail.bookCol.symbol')}</span>
        <span className="text-right">{t('experimental.runs.detail.bookCol.target')}</span>
        <span>{t('experimental.runs.detail.bookCol.action')}</span>
        <span>{t('experimental.runs.detail.bookCol.status')}</span>
      </div>
      <div className="sf-rows">
        {rows.map((r) => {
          const dir = signedUsdt(r.target);
          return (
            <div key={r.symbol} className={`grid grid-cols-1 gap-x-4 gap-y-1 py-2 text-[14px] ${bookCols}`}>
              {field(t('experimental.runs.detail.bookCol.symbol'), <span className="text-ink">{r.symbol}</span>)}
              {field(
                t('experimental.runs.detail.bookCol.target'),
                <span className={`tabular-nums ${dir === 'long' ? 'text-up' : dir === 'short' ? 'text-down' : 'text-ink-4'}`}>
                  {t(`experimental.runs.detail.${dir}`, { v: Math.abs(r.target).toFixed(2) })}
                </span>,
                'right',
              )}
              {field(
                t('experimental.runs.detail.bookCol.action'),
                r.orders.length ? (
                  <span className="flex flex-wrap gap-x-3 gap-y-1">
                    {r.orders.map((o, i) => (
                      <span key={i}>
                        <span className={o.side === 'BUY' ? 'text-up' : 'text-down'}>{o.side}</span>{' '}
                        {o.quantity}，{fmt(o.notional_usdt)} USDT，{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}
                      </span>
                    ))}
                  </span>
                ) : (
                  '--'
                ),
              )}
              {field(
                t('experimental.runs.detail.bookCol.status'),
                <span className={r.status === 'skipped' ? 'text-warn' : 'text-ink-3'}>
                  {r.status === 'skipped' ? r.note : t(`experimental.runs.detail.status.${r.status}`)}
                </span>,
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

/** One unattended run opened up: its totals, the target book, the orders as the venue filled them. */
const RunDetail: React.FC<{ env: string; run: UnattendedRun; orders: OrderRow[] }> = ({ env, run, orders }) => {
  const { t } = useI18n();
  const err = run.error ? runError(run.error) : null;
  return (
    <div className="space-y-4 text-xs text-ink-2">
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-ink-3">
        <span>{t('experimental.runs.detail.plan')}：<span className="font-code text-ink-2 break-all">{run.plan_id ?? '--'}</span></span>
        {run.plan_id && (
          <span>
            {t('experimental.runs.detail.orders', {
              orders: run.orders ?? '--',
              executed: run.executed ?? '--',
              notional: fmt(run.notional_usdt ?? null),
            })}
          </span>
        )}
      </div>
      {err && (
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 mt-px shrink-0 text-down" />
          <div className="space-y-1 min-w-0">
            <div className="font-semibold text-down">
              {t('experimental.runs.detail.error')}
              {err.code && <span className="ml-2 font-code text-[12px] text-ink-3">{t('experimental.runs.detail.code')} {err.code}</span>}
            </div>
            <div className="max-w-[90ch] text-ink-3 [overflow-wrap:anywhere]">{err.message}</div>
          </div>
        </div>
      )}
      {run.plan_id && !run.is_close_event && <PlanBook env={env} planId={run.plan_id} />}
      {run.plan_id && (
        <div className="border-t border-line pt-4">
          <h4 className="sf-subhead mb-1">{t('experimental.runs.detail.planOrders')}</h4>
          {orders.length ? (
            <ul className="sf-rows min-w-0">
              {orders.map((o) => (
                <li key={o.client_order_id} title={o.detail ?? ''} className="py-2 min-w-0">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="font-medium text-ink">{o.symbol}</span>
                    <span className={o.side === 'BUY' ? 'text-up' : 'text-down'}>{o.side}</span>
                    <span className="text-ink-3">{t('experimental.orders.col.qty')} <span className="tabular-nums text-ink-2">{o.quantity}</span></span>
                    <span className="text-ink-3">{t('experimental.orders.col.notional')} <span className="tabular-nums text-ink-2">{fmt(o.notional_usdt)}</span></span>
                    <span className="text-ink-3">{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}</span>
                    <Badge level={outcomeTone(o.outcome)} className="whitespace-nowrap shrink-0">
                      {KNOWN_ORDER_OUTCOMES.has(o.outcome) ? t(`execSections.stream.statusLabel.${o.outcome}` as MessageKey) : o.outcome}
                    </Badge>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                    <span className="text-ink-4">{t('experimental.orders.col.avgPrice')} <span className="tabular-nums text-ink-2">{o.avg_price ?? '--'}</span></span>
                    <span className="text-ink-4">{t('experimental.orders.col.realizedPnl')} <span className={`tabular-nums ${pnlTone(o.realized_pnl_usdt)}`}>{signedPnl(o.realized_pnl_usdt)}</span></span>
                    <span className="text-ink-4">{t('experimental.orders.col.netPnl')} <span className={`tabular-nums font-medium ${pnlTone(o.net_pnl_usdt)}`}>{signedPnl(o.net_pnl_usdt)}</span></span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <div className="text-ink-4">{t('experimental.runs.detail.noPlanOrders')}</div>
          )}
        </div>
      )}
    </div>
  );
};

export interface ExperimentalTradingViewProps {
  mode?: 'results' | 'operations' | 'all';
  hideEmptyS4?: boolean;
}

export const ExperimentalTradingView: React.FC<ExperimentalTradingViewProps> = ({
  mode = 'all',
  hideEmptyS4 = false,
}) => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const env: 'demo' | 'mainnet' = environment === 'mainnet' ? 'mainnet' : 'demo';
  const resultLabel = (r: string) => (RESULT_CODES.includes(r) ? t(`experimental.result.${r}` as MessageKey) : r);
  const [accounts, setAccounts] = useState<ExperimentalAccount[]>([]);
  const [scope, setScope] = useState<Record<string, unknown> | null>(null);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [runs, setRuns] = useState<UnattendedRun[]>([]);
  const [view, setView] = useState<StrategiesView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<number>(Date.now());
  const [openRuns, setOpenRuns] = useState<Record<string, boolean>>({});

  const load = useCallback(() => {
    const json = (res: Response) => {
      if (!res.ok) throw new Error(`${res.url}: HTTP ${res.status}`);
      return res.json();
    };
    Promise.all([
      apiFetch('/api/experimental/overview').then(json),
      apiFetch(`/api/experimental/${env}/orders?limit=100`).then(json),
      apiFetch(`/api/experimental/${env}/runs?limit=50`).then(json),
      // a backend not yet restarted has no /strategies: the other cards still load (CHG-2026-11-050)
      apiFetch(`/api/experimental/${env}/strategies`).then(json).catch(() => null),
    ])
      .then(([overview, o, r, s]) => {
        const allAccounts = Array.isArray(overview?.accounts) ? (overview.accounts as ExperimentalAccount[]) : [];
        setAccounts(allAccounts.filter(a => a.env === env));
        setScope(overview?.scope ?? null);
        setOrders(Array.isArray(o?.orders) ? o.orders : []);
        setRuns(Array.isArray(r?.runs) ? r.runs : []);
        setView(s ?? null);
        setError(null);
        setLoadedAt(Date.now());
      })
      .catch((exc) => setError(String(exc)));
  }, [env]);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const account = accounts.find((a) => a.env === env) ?? null;
  const mergedRuns = mergeRunsWithCloseEvents(runs, orders);
  const pct = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(0)}%`);
  const showOps = mode === 'operations' || mode === 'all';
  const showResults = mode === 'results' || mode === 'all';

  return (
    <div className="space-y-6">
      {error && (
        <div className="sf-notice flex items-center gap-2" data-tone="down">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="break-all">{error}</span>
        </div>
      )}

      {showOps && (
      <Panel title={t('experimental.exits.title', { at: time(view?.exits?.set_at) })}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead><tr><th>{t('experimental.exits.col.symbol')}</th><th className="num">{t('experimental.exits.col.entry')}</th><th className="num">{t('experimental.exits.col.stop')}</th><th className="num">{t('experimental.exits.col.take')}</th><th className="num">{t('experimental.exits.col.notional')}</th><th>{t('experimental.exits.col.mode')}</th><th>{t('experimental.exits.col.state')}</th></tr></thead>
            <tbody>
              {(view?.exits?.levels ?? []).map((lv) => {
                const st = exitState(lv.state);
                return (
                  <tr key={lv.symbol}>
                    <td>{lv.symbol}</td>
                    <td className="num">{lv.entry ?? '--'}</td>
                    <td className="num">{lv.stop ? `${lv.stop.toPrecision(6)} (${pct(levelMovePct(lv.entry, lv.stop))})` : '--'}</td>
                    <td className="num">{lv.take ? `${lv.take.toPrecision(6)} (${pct(levelMovePct(lv.entry, lv.take))})` : '--'}</td>
                    <td className="num">{fmt(lv.notional_usdt)}</td>
                    <td>{exitModeLabel(lv.mode)}</td>
                    <td><Badge level={st.level}>{st.label}</Badge></td>
                  </tr>
                );
              })}
              {!view?.exits?.levels?.length && <tr><td colSpan={7} className="sf-empty">{t('experimental.exits.empty')}</td></tr>}
            </tbody>
          </table>
        </div>
        {Object.keys(view?.exits?.orders_failed ?? {}).length > 0 && (
          <div className="text-[13px] text-warn pt-3">{t('experimental.exits.ordersFailed', { symbols: Object.keys(view?.exits?.orders_failed ?? {}).join(', ') })}</div>
        )}
      </Panel>
      )}

      {showResults && (!hideEmptyS4 || (view?.s4?.events?.length ?? 0) > 0 || Boolean(view?.s4?.last_run)) && (
      <Panel title={`${t('experimental.s4.title')}${view?.s4?.stopped ? t('experimental.s4.stopped') : ''}`}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead><tr><th>{t('experimental.s4.col.symbol')}</th><th>{t('experimental.s4.col.kind')}</th><th>{t('experimental.s4.col.entry')}</th><th>{t('experimental.s4.col.exit')}</th><th>{t('experimental.s4.col.status')}</th><th>{t('experimental.s4.col.note')}</th></tr></thead>
            <tbody>
              {(view?.s4?.events ?? []).map((e) => (
                <tr key={e.symbol}>
                  <td>{e.symbol}</td>
                  <td>{e.kind === 'spot_listing' ? t('experimental.s4.spotListing') : t('experimental.s4.futuresListing')}</td>
                  <td>{e.entry_day ?? '--'}</td>
                  <td>{e.exit_day ?? '--'}</td>
                  <td>{eventStatusLabel(e.status)}</td>
                  <td className="truncate max-w-md">{e.note ?? ''}</td>
                </tr>
              ))}
              {!view?.s4?.events?.length && <tr><td colSpan={6} className="sf-empty">{t('experimental.s4.empty')}</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="text-[13px] text-ink-4 pt-3">
          {t('experimental.s4.lastRun', {
            run: view?.s4?.last_run
              ? `${time(view.s4.last_run.at)} ${view.s4.last_run.result}${view.s4.last_run.blockers?.length ? t('experimental.s4.blockers', { list: view.s4.last_run.blockers.map((b) => b.split(':')[0]).join(', ') }) : ''}`
              : '--',
          })}
        </div>
      </Panel>
      )}

      {showResults && (
      <Panel title={t('experimental.runs.title')}>
        {mergedRuns.length === 0 ? (
          <p className="sf-empty">{t('experimental.runs.empty')}</p>
        ) : (
          <div className="sf-rows min-w-0">
            {mergedRuns.map((r, i) => {
              const key = `${r.at}-${r.plan_id ?? ''}-${i}`;
              const isOpen = openRuns[key] ?? i === 0;
              const toggle = () => setOpenRuns((prev) => ({ ...prev, [key]: !isOpen }));
              const planSummary = r.error
                ? runError(r.error).code ?? r.error
                : r.is_close_event
                ? t('experimental.runs.closeEvent', { symbols: (r.close_symbols ?? []).join(', ') || (r.plan_id ?? '--') })
                : r.plan_id ?? '--';
              const metrics: { label: string; value: React.ReactNode }[] = [
                { label: t('experimental.runs.col.orders'), value: r.orders ?? '--' },
                { label: t('experimental.runs.col.executed'), value: r.executed ?? '--' },
                { label: t('experimental.runs.col.notional'), value: fmt(r.notional_usdt ?? null) },
                { label: t('experimental.runs.col.realizedPnl'), value: <span className={pnlTone(r.realized_pnl_usdt)}>{signedPnl(r.realized_pnl_usdt)}</span> },
                { label: t('experimental.runs.col.netPnl'), value: <span className={`font-semibold ${pnlTone(r.net_pnl_usdt)}`}>{signedPnl(r.net_pnl_usdt)}</span> },
              ];
              return (
                <div key={key} className="py-3 min-w-0">
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={toggle}
                    className="w-full min-w-0 text-left"
                  >
                    <span className="sr-only">{isOpen ? t('experimental.runs.collapse') : t('experimental.runs.expand')}</span>
                    <span className="flex items-start gap-2 min-w-0">
                      <span className="mt-0.5 shrink-0 text-ink-4" aria-hidden>
                        {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                          <span className="text-ink-4">{t('experimental.runs.col.time')} <span className="tabular-nums text-ink">{time(r.at)}</span></span>
                          <Badge level={r.result === 'OK' ? 'ok' : r.result === 'STOPPED' ? 'warn' : 'bad'} className="whitespace-nowrap shrink-0">
                            {resultLabel(r.result)}
                          </Badge>
                          <span className="min-w-0 text-[13px] text-ink-3 [overflow-wrap:anywhere]">
                            {t('experimental.runs.col.plan')} {planSummary}
                          </span>
                        </span>
                        <span
                          className="mt-2 grid gap-x-5 gap-y-2"
                          style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 10.75rem), 1fr))' }}
                        >
                          {metrics.map((m) => (
                            <span key={m.label} className="min-w-0">
                              <span className="block text-[13px] leading-5 text-ink-4">{m.label}</span>
                              <span className="mt-0.5 block tabular-nums text-ink">{m.value}</span>
                            </span>
                          ))}
                        </span>
                      </span>
                    </span>
                  </button>
                  {isOpen && (
                    <div className="sf-well mt-3 min-w-0">
                      <RunDetail env={env} run={r} orders={planOrders(orders, r.plan_id)} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Panel>
      )}
    </div>
  );
};
