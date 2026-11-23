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
  outcomeTone,
  planBook,
  planOrders,
  routeHealth,
  runError,
  streamHealth,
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

const LEVEL_TONE: Record<Level, TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };

const Badge: React.FC<{ level: Level; children: React.ReactNode }> = ({ level, children }) => (
  <Tag tone={LEVEL_TONE[level]}>{children}</Tag>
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
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-1">
        <h4 className="sf-subhead">{t('experimental.runs.detail.book', { n: rows.length })}</h4>
        <span className="text-[13px] text-ink-4">
          {t('experimental.runs.detail.planTimes', { created: time(plan.created_at), expires: time(plan.expires_at) })}
        </span>
      </div>
      <div className="sf-table-scroll">
        <table className="sf-table">
          <thead><tr><th>{t('experimental.runs.detail.bookCol.symbol')}</th><th className="num">{t('experimental.runs.detail.bookCol.target')}</th><th>{t('experimental.runs.detail.bookCol.action')}</th><th>{t('experimental.runs.detail.bookCol.status')}</th></tr></thead>
          <tbody>
            {rows.map((r) => {
              const dir = signedUsdt(r.target);
              return (
                <tr key={r.symbol}>
                  <td>{r.symbol}</td>
                  <td className={`num ${dir === 'long' ? 'text-up' : dir === 'short' ? 'text-down' : 'text-ink-4'}`}>
                    {t(`experimental.runs.detail.${dir}`, { v: Math.abs(r.target).toFixed(2) })}
                  </td>
                  <td>
                    {r.orders.length
                      ? r.orders.map((o, i) => (
                          <span key={i} className="mr-3">
                            <span className={o.side === 'BUY' ? 'text-up' : 'text-down'}>{o.side}</span>{' '}
                            {o.quantity}，{fmt(o.notional_usdt)} USDT，{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}
                          </span>
                        ))
                      : '--'}
                  </td>
                  <td className={r.status === 'skipped' ? 'text-warn' : 'text-ink-3'}>
                    {r.status === 'skipped' ? r.note : t(`experimental.runs.detail.status.${r.status}`)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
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
      {run.plan_id && <PlanBook env={env} planId={run.plan_id} />}
      {run.plan_id && (
        <div className="border-t border-line pt-4">
          <h4 className="sf-subhead mb-1">{t('experimental.runs.detail.planOrders')}</h4>
          {orders.length ? (
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead><tr><th>{t('experimental.orders.col.symbol')}</th><th>{t('experimental.orders.col.side')}</th><th className="num">{t('experimental.orders.col.qty')}</th><th className="num">{t('experimental.orders.col.notional')}</th><th>{t('experimental.orders.col.purpose')}</th><th>{t('experimental.orders.col.result')}</th><th className="num">{t('experimental.orders.col.avgPrice')}</th></tr></thead>
                <tbody>
                  {orders.map((o) => (
                    <tr key={o.client_order_id} title={o.detail ?? ''}>
                      <td>{o.symbol}</td>
                      <td className={o.side === 'BUY' ? 'text-up' : 'text-down'}>{o.side}</td>
                      <td className="num">{o.quantity}</td>
                      <td className="num">{fmt(o.notional_usdt)}</td>
                      <td>{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}</td>
                      <td><Badge level={outcomeTone(o.outcome)}>{o.outcome}</Badge></td>
                      <td className="num">{o.avg_price ?? '--'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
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
}

export const ExperimentalTradingView: React.FC<ExperimentalTradingViewProps> = ({ mode = 'all' }) => {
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
  const stream = streamHealth(account?.account_events ?? null, loadedAt);
  const routes = routeHealth(view?.routes);
  const pct = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(0)}%`);
  const showOps = mode === 'operations' || mode === 'all';
  const showResults = mode === 'results' || mode === 'all';

  return (
    <div className="space-y-7">
      {error && (
        <div className="sf-notice flex items-center gap-2" data-tone="down">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="break-all">{error}</span>
        </div>
      )}

      {showOps && (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-7">
        <Panel title={t('experimental.stream.title')}>
          <dl className="sf-kv text-xs">
            <dt>{t('experimental.stream.status')}</dt><dd><Badge level={stream.level}>{stream.label}</Badge></dd>
            <dt>{t('experimental.stream.fills')}</dt>
            <dd>
              {account?.account_events
                ? `${account.account_events.fills_by_source?.stream ?? 0} / ${account.account_events.fills_by_source?.rest_backfill ?? 0}`
                : '--'}
            </dd>
            <dt>{t('experimental.stream.reconnects')}</dt><dd>{account?.account_events?.reconnects ?? '--'}</dd>
            <dt>{t('experimental.stream.lastError')}</dt><dd className="min-w-0 [overflow-wrap:anywhere]">{account?.account_events?.last_error ?? '--'}</dd>
            <dt>{t('experimental.stream.updatedAt')}</dt><dd>{time(account?.account_events?.updated_at)}</dd>
          </dl>
        </Panel>
        <Panel title={t('experimental.scope.title')}>
          <dl className="sf-kv text-xs">
            <dt>{t('experimental.scope.exception')}</dt><dd className="[overflow-wrap:anywhere]">{String(scope?.exception_id ?? '--')}</dd>
            <dt>{t('experimental.scope.expires')}</dt><dd>{String(scope?.expires_at ?? '--').slice(0, 10)}</dd>
            <dt>{t('experimental.scope.caps')}</dt>
            <dd>{scope ? `${scope.gross_cap_usdt} / ${scope.per_symbol_cap_usdt} USDT` : '--'}</dd>
            <dt>{t('experimental.scope.marginLev')}</dt><dd>{scope ? `${scope.margin_type} / ${scope.symbol_leverage}x` : '--'}</dd>
            <dt>{t('experimental.scope.approval')}</dt>
            <dd>{scope ? (scope.mainnet_requires_owner_approval_per_rebalance ? t('experimental.scope.approvalYes') : t('experimental.scope.approvalNo')) : '--'}</dd>
          </dl>
          <p className="text-[13px] text-ink-4 pt-4">{t('experimental.scope.readOnly')}</p>
        </Panel>
      </div>
      )}

      {showOps && (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-7">
        <div className="lg:col-span-2 min-w-0">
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
        </div>
        <Panel title={t('experimental.routes.title')}>
          <dl className="sf-kv text-xs">
            <dt>{t('experimental.routes.status')}</dt><dd><Badge level={routes.level}>{routes.label}</Badge></dd>
            <dt>{t('experimental.routes.direct')}</dt><dd>{view ? `${view.routes.direct_ok} / ${view.routes.direct_fail}` : '--'}</dd>
            <dt>{t('experimental.routes.proxy')}</dt><dd>{view ? `${view.routes.fallback_ok} / ${view.routes.fallback_fail}` : '--'}</dd>
          </dl>
          <p className="text-[13px] text-ink-4 pt-4">{t('experimental.routes.note')}</p>
        </Panel>
      </div>
      )}

      {showResults && (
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
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead><tr><th className="w-6" /><th>{t('experimental.runs.col.time')}</th><th>{t('experimental.runs.col.result')}</th><th className="num">{t('experimental.runs.col.orders')}</th><th className="num">{t('experimental.runs.col.executed')}</th><th className="num">{t('experimental.runs.col.notional')}</th><th>{t('experimental.runs.col.plan')}</th></tr></thead>
            <tbody>
              {runs.map((r, i) => {
                const key = `${r.at}-${r.plan_id ?? ''}`;
                const isOpen = openRuns[key] ?? i === 0; // the newest run is open until it is collapsed
                const toggle = () => setOpenRuns((prev) => ({ ...prev, [key]: !isOpen }));
                return (
                  <React.Fragment key={key}>
                    <tr className="cursor-pointer hover:bg-hover" onClick={toggle}>
                      <td>
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          aria-label={isOpen ? t('experimental.runs.collapse') : t('experimental.runs.expand')}
                          onClick={(e) => { e.stopPropagation(); toggle(); }}
                          className="p-0.5 rounded text-ink-4 hover:text-ink"
                        >
                          {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                        </button>
                      </td>
                      <td>{time(r.at)}</td>
                      <td>
                        <Badge level={r.result === 'OK' ? 'ok' : r.result === 'STOPPED' ? 'warn' : 'bad'}>{resultLabel(r.result)}</Badge>
                      </td>
                      <td className="num">{r.orders ?? '--'}</td>
                      <td className="num">{r.executed ?? '--'}</td>
                      <td className="num">{fmt(r.notional_usdt ?? null)}</td>
                      <td className="truncate max-w-md">{r.error ? runError(r.error).code ?? r.error : r.plan_id ?? '--'}</td>
                    </tr>
                    {isOpen && (
                      <tr>
                        <td />
                        <td colSpan={6} className="py-3 pr-2">
                          <div className="sf-well">
                            <RunDetail env={env} run={r} orders={planOrders(orders, r.plan_id)} />
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {!runs.length && <tr><td colSpan={7} className="sf-empty">{t('experimental.runs.empty')}</td></tr>}
            </tbody>
          </table>
        </div>
      </Panel>
      )}
    </div>
  );
};
