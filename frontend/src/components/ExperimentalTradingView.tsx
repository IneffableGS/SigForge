import React, { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, ChevronDown, ChevronRight, RefreshCw, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import {
  accountHealth,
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
  stopDistanceUsdt,
  streamHealth,
  TONE_CLASS,
  verdictLabel,
  type ExperimentalAccount,
  type FillRow,
  type OrderRow,
  type RebalancePlan,
  type StrategiesView,
  type UnattendedRun,
} from '../utils/experimental';
import { useI18n, type MessageKey } from '../i18n';

// 实验交易（EXPERIMENTAL-LIVE-2026-11-04；HG-EXEC-INFRA-1105）。只读：GET /api/experimental/*。
// 这个页面不下单、不批准调仓；主网调仓仍按签字范围在终端确认。缺失的数据显示 "--"。

const RESULT_CODES = ['OK', 'FAILED', 'STOPPED', 'DISABLED'];

const Badge: React.FC<{ level: keyof typeof TONE_CLASS; children: React.ReactNode }> = ({ level, children }) => (
  <span className={`px-2 py-0.5 rounded border text-[11px] font-bold ${TONE_CLASS[level]}`}>{children}</span>
);

const Card: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="bg-surface border border-slate-800 rounded-xl p-4 shadow-xl">
    <div className="text-xs font-bold text-slate-300 mb-3">{title}</div>
    {children}
  </div>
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

  if (failure) return <div className="text-slate-500">{t('experimental.runs.detail.bookMissing', { reason: failure })}</div>;
  if (!plan) return <div className="text-slate-500">{t('experimental.runs.detail.bookLoading')}</div>;
  const rows = planBook(plan);
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-1">
        <span className="text-slate-500">{t('experimental.runs.detail.book', { n: rows.length })}</span>
        <span className="text-[11px] text-slate-500">
          {t('experimental.runs.detail.planTimes', { created: time(plan.created_at), expires: time(plan.expires_at) })}
        </span>
      </div>
      <table className="w-full">
        <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.runs.detail.bookCol.symbol')}</th><th className="text-right">{t('experimental.runs.detail.bookCol.target')}</th><th className="text-left pl-4">{t('experimental.runs.detail.bookCol.action')}</th><th className="text-left pl-4">{t('experimental.runs.detail.bookCol.status')}</th></tr></thead>
        <tbody>
          {rows.map((r) => {
            const dir = signedUsdt(r.target);
            return (
              <tr key={r.symbol} className="border-t border-slate-800">
                <td>{r.symbol}</td>
                <td className={`text-right ${dir === 'long' ? 'text-emerald-400' : dir === 'short' ? 'text-rose-400' : 'text-slate-500'}`}>
                  {t(`experimental.runs.detail.${dir}`, { v: Math.abs(r.target).toFixed(2) })}
                </td>
                <td className="pl-4">
                  {r.orders.length
                    ? r.orders.map((o, i) => (
                        <span key={i} className="mr-3">
                          <span className={o.side === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}>{o.side}</span>{' '}
                          {o.quantity} · {fmt(o.notional_usdt)} USDT · {o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}
                        </span>
                      ))
                    : '--'}
                </td>
                <td className={`pl-4 ${r.status === 'skipped' ? 'text-amber-300' : 'text-slate-400'}`}>
                  {r.status === 'skipped' ? r.note : t(`experimental.runs.detail.status.${r.status}`)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};

/** One unattended run opened up: its totals, the target book, the orders as the venue filled them. */
const RunDetail: React.FC<{ env: string; run: UnattendedRun; orders: OrderRow[] }> = ({ env, run, orders }) => {
  const { t } = useI18n();
  const err = run.error ? runError(run.error) : null;
  return (
    <div className="space-y-3 text-xs text-slate-300">
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-slate-400">
        <span>{t('experimental.runs.detail.plan')}：<span className="font-code text-slate-300">{run.plan_id ?? '--'}</span></span>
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
          <AlertTriangle className="w-4 h-4 mt-px shrink-0 text-rose-400" />
          <div className="space-y-1 min-w-0">
            <div className="font-semibold text-rose-400">
              {t('experimental.runs.detail.error')}
              {err.code && <span className="ml-2 font-code text-[11px] text-slate-400">{t('experimental.runs.detail.code')} {err.code}</span>}
            </div>
            <div className="max-w-[90ch] text-slate-400 [overflow-wrap:anywhere]">{err.message}</div>
          </div>
        </div>
      )}
      {run.plan_id && <PlanBook env={env} planId={run.plan_id} />}
      {run.plan_id && (
        <div>
          <div className="text-slate-500 mb-1">{t('experimental.runs.detail.planOrders')}</div>
          {orders.length ? (
            <table className="w-full">
              <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.orders.col.symbol')}</th><th>{t('experimental.orders.col.side')}</th><th className="text-right">{t('experimental.orders.col.qty')}</th><th className="text-right">{t('experimental.orders.col.notional')}</th><th>{t('experimental.orders.col.purpose')}</th><th>{t('experimental.orders.col.result')}</th><th className="text-right">{t('experimental.orders.col.avgPrice')}</th></tr></thead>
              <tbody>
                {orders.map((o) => (
                  <tr key={o.client_order_id} className="border-t border-slate-800" title={o.detail ?? ''}>
                    <td>{o.symbol}</td>
                    <td className={`text-center ${o.side === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}`}>{o.side}</td>
                    <td className="text-right">{o.quantity}</td>
                    <td className="text-right">{fmt(o.notional_usdt)}</td>
                    <td className="text-center">{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}</td>
                    <td className="text-center"><Badge level={outcomeTone(o.outcome)}>{o.outcome}</Badge></td>
                    <td className="text-right">{o.avg_price ?? '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="text-slate-500">{t('experimental.runs.detail.noPlanOrders')}</div>
          )}
        </div>
      )}
    </div>
  );
};

export const ExperimentalTradingView: React.FC = () => {
  const { t } = useI18n();
  const resultLabel = (r: string) => (RESULT_CODES.includes(r) ? t(`experimental.result.${r}` as MessageKey) : r);
  const [env, setEnv] = useState<'demo' | 'mainnet'>('demo');
  const [accounts, setAccounts] = useState<ExperimentalAccount[]>([]);
  const [scope, setScope] = useState<Record<string, unknown> | null>(null);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [runs, setRuns] = useState<UnattendedRun[]>([]);
  const [fills, setFills] = useState<FillRow[]>([]);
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
      apiFetch(`/api/experimental/${env}/fills?limit=100`).then(json),
      // a backend not yet restarted has no /strategies: the other cards still load (CHG-2026-11-050)
      apiFetch(`/api/experimental/${env}/strategies`).then(json).catch(() => null),
    ])
      .then(([overview, o, r, f, s]) => {
        setAccounts(Array.isArray(overview?.accounts) ? overview.accounts : []);
        setScope(overview?.scope ?? null);
        setOrders(Array.isArray(o?.orders) ? o.orders : []);
        setRuns(Array.isArray(r?.runs) ? r.runs : []);
        setFills(Array.isArray(f?.fills) ? f.fills : []);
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
  const health = account ? accountHealth(account, loadedAt) : { level: 'missing' as const, label: t('experimental.health.noData') };
  const stream = streamHealth(account?.account_events ?? null, loadedAt);
  const status = account?.status ?? null;
  const routes = routeHealth(view?.routes);
  const pct = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(0)}%`);
  const longs = (status?.positions ?? []).filter((p) => p.amount > 0).length;
  const shorts = (status?.positions ?? []).filter((p) => p.amount < 0).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2">
          {(['demo', 'mainnet'] as const).map((e) => (
            <button
              key={e}
              onClick={() => setEnv(e)}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${
                env === e ? 'bg-cyan-950 text-cyan-300 border-cyan-800' : 'bg-slate-900/60 text-slate-400 border-slate-800'
              }`}
            >
              {t(`experimental.env.${e}`)}
            </button>
          ))}
        </div>
        <button onClick={load} className="flex items-center space-x-1 text-xs text-slate-400 hover:text-slate-200">
          <RefreshCw className="w-3.5 h-3.5" />
          <span>{t('experimental.refresh')}</span>
        </button>
      </div>

      {error && (
        <div className="flex items-center space-x-2 text-xs text-rose-300 border border-rose-800 bg-rose-950/40 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card title={t('experimental.account.title', { env: t(`experimental.env.${env}`) })}>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>{t('experimental.account.status')}</span><Badge level={health.level}>{health.label}</Badge></div>
            <div className="flex justify-between"><span>{t('experimental.account.pnl')}</span><span>{fmt(status?.pnl_usdt)} USDT</span></div>
            <div className="flex justify-between"><span>{t('experimental.account.stopLine')}</span><span>{fmt(status?.stop_at_usdt, 0)} USDT</span></div>
            <div className="flex justify-between"><span>{t('experimental.account.toStop')}</span><span>{fmt(stopDistanceUsdt(status))} USDT</span></div>
            <div className="flex justify-between"><span>{t('experimental.account.positions')}</span><span>{status ? t('experimental.account.longShort', { longs, shorts }) : '--'}</span></div>
            <div className="flex justify-between"><span>{t('experimental.account.statusAt')}</span><span>{time(status?.at)}</span></div>
          </div>
        </Card>
        <Card title={t('experimental.stream.title')}>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>{t('experimental.stream.status')}</span><Badge level={stream.level}>{stream.label}</Badge></div>
            <div className="flex justify-between">
              <span>{t('experimental.stream.fills')}</span>
              <span>
                {account?.account_events
                  ? `${account.account_events.fills_by_source?.stream ?? 0} / ${account.account_events.fills_by_source?.rest_backfill ?? 0}`
                  : '--'}
              </span>
            </div>
            <div className="flex justify-between"><span>{t('experimental.stream.reconnects')}</span><span>{account?.account_events?.reconnects ?? '--'}</span></div>
            <div className="flex justify-between"><span>{t('experimental.stream.lastError')}</span><span className="truncate max-w-[60%]">{account?.account_events?.last_error ?? '--'}</span></div>
            <div className="flex justify-between"><span>{t('experimental.stream.updatedAt')}</span><span>{time(account?.account_events?.updated_at)}</span></div>
          </div>
        </Card>
        <Card title={t('experimental.scope.title')}>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>{t('experimental.scope.exception')}</span><span>{String(scope?.exception_id ?? '--')}</span></div>
            <div className="flex justify-between"><span>{t('experimental.scope.expires')}</span><span>{String(scope?.expires_at ?? '--').slice(0, 10)}</span></div>
            <div className="flex justify-between">
              <span>{t('experimental.scope.caps')}</span>
              <span>{scope ? `${scope.gross_cap_usdt} / ${scope.per_symbol_cap_usdt} USDT` : '--'}</span>
            </div>
            <div className="flex justify-between"><span>{t('experimental.scope.marginLev')}</span><span>{scope ? `${scope.margin_type} / ${scope.symbol_leverage}x` : '--'}</span></div>
            <div className="flex justify-between">
              <span>{t('experimental.scope.approval')}</span>
              <span>{scope ? (scope.mainnet_requires_owner_approval_per_rebalance ? t('experimental.scope.approvalYes') : t('experimental.scope.approvalNo')) : '--'}</span>
            </div>
            <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-1">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>{t('experimental.scope.readOnly')}</span>
            </div>
          </div>
        </Card>
      </div>

      <Card title={t('experimental.strategies.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.strategies.col.strategy')}</th><th className="text-left">{t('experimental.strategies.col.rule')}</th><th>{t('experimental.strategies.col.tier')}</th><th>{t('experimental.strategies.col.active')}</th><th className="text-right">{t('experimental.strategies.col.virtualPnl')}</th><th className="text-right">{t('experimental.strategies.col.stopLine')}</th><th>{t('experimental.strategies.col.verdict')}</th></tr></thead>
          <tbody>
            {(view?.strategies ?? []).map((s) => (
              <tr key={s.id} className="border-t border-slate-800">
                <td>{s.id}</td>
                <td className="truncate max-w-[12rem]">{s.rule}</td>
                <td className="text-center">{t('experimental.strategies.tier', { n: s.tier })}</td>
                <td className="text-center">{s.active ? <Badge level="ok">{t('experimental.strategies.active')}</Badge> : <Badge level="missing">{t('experimental.strategies.from', { date: s.active_from })}</Badge>}</td>
                <td className="text-right">{s.virtual?.stopped ? <Badge level="bad">{t('experimental.strategies.stopped')}</Badge> : fmt(s.virtual?.cum_pnl_usdt ?? null)}</td>
                <td className="text-right">-{fmt(s.stop_usdt, 0)}</td>
                <td className="text-center">{verdictLabel(s.ladder?.verdict)}</td>
              </tr>
            ))}
            {!view?.strategies?.length && <tr><td colSpan={7} className="text-slate-500 py-2">{t('experimental.strategies.noData')}</td></tr>}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">{t('experimental.strategies.note')}</div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <Card title={t('experimental.exits.title', { at: time(view?.exits?.set_at) })}>
            <table className="w-full text-xs text-slate-300">
              <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.exits.col.symbol')}</th><th className="text-right">{t('experimental.exits.col.entry')}</th><th className="text-right">{t('experimental.exits.col.stop')}</th><th className="text-right">{t('experimental.exits.col.take')}</th><th className="text-right">{t('experimental.exits.col.notional')}</th><th>{t('experimental.exits.col.mode')}</th><th>{t('experimental.exits.col.state')}</th></tr></thead>
              <tbody>
                {(view?.exits?.levels ?? []).map((lv) => {
                  const st = exitState(lv.state);
                  return (
                    <tr key={lv.symbol} className="border-t border-slate-800">
                      <td>{lv.symbol}</td>
                      <td className="text-right">{lv.entry ?? '--'}</td>
                      <td className="text-right">{lv.stop ? `${lv.stop.toPrecision(6)} (${pct(levelMovePct(lv.entry, lv.stop))})` : '--'}</td>
                      <td className="text-right">{lv.take ? `${lv.take.toPrecision(6)} (${pct(levelMovePct(lv.entry, lv.take))})` : '--'}</td>
                      <td className="text-right">{fmt(lv.notional_usdt)}</td>
                      <td className="text-center">{exitModeLabel(lv.mode)}</td>
                      <td className="text-center"><Badge level={st.level}>{st.label}</Badge></td>
                    </tr>
                  );
                })}
                {!view?.exits?.levels?.length && <tr><td colSpan={7} className="text-slate-500 py-2">{t('experimental.exits.empty')}</td></tr>}
              </tbody>
            </table>
            {Object.keys(view?.exits?.orders_failed ?? {}).length > 0 && (
              <div className="text-[11px] text-amber-300 pt-2">{t('experimental.exits.ordersFailed', { symbols: Object.keys(view?.exits?.orders_failed ?? {}).join(', ') })}</div>
            )}
          </Card>
        </div>
        <Card title={t('experimental.routes.title')}>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>{t('experimental.routes.status')}</span><Badge level={routes.level}>{routes.label}</Badge></div>
            <div className="flex justify-between"><span>{t('experimental.routes.direct')}</span><span>{view ? `${view.routes.direct_ok} / ${view.routes.direct_fail}` : '--'}</span></div>
            <div className="flex justify-between"><span>{t('experimental.routes.proxy')}</span><span>{view ? `${view.routes.fallback_ok} / ${view.routes.fallback_fail}` : '--'}</span></div>
            <div className="text-[11px] text-slate-500 pt-1">{t('experimental.routes.note')}</div>
          </div>
        </Card>
      </div>

      <Card title={`${t('experimental.s4.title')}${view?.s4?.stopped ? t('experimental.s4.stopped') : ''}`}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.s4.col.symbol')}</th><th>{t('experimental.s4.col.kind')}</th><th>{t('experimental.s4.col.entry')}</th><th>{t('experimental.s4.col.exit')}</th><th>{t('experimental.s4.col.status')}</th><th className="text-left pl-3">{t('experimental.s4.col.note')}</th></tr></thead>
          <tbody>
            {(view?.s4?.events ?? []).map((e) => (
              <tr key={e.symbol} className="border-t border-slate-800">
                <td>{e.symbol}</td>
                <td className="text-center">{e.kind === 'spot_listing' ? t('experimental.s4.spotListing') : t('experimental.s4.futuresListing')}</td>
                <td className="text-center">{e.entry_day ?? '--'}</td>
                <td className="text-center">{e.exit_day ?? '--'}</td>
                <td className="text-center">{eventStatusLabel(e.status)}</td>
                <td className="pl-3 truncate max-w-md">{e.note ?? ''}</td>
              </tr>
            ))}
            {!view?.s4?.events?.length && <tr><td colSpan={6} className="text-slate-500 py-2">{t('experimental.s4.empty')}</td></tr>}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">
          {t('experimental.s4.lastRun', {
            run: view?.s4?.last_run
              ? `${time(view.s4.last_run.at)} ${view.s4.last_run.result}${view.s4.last_run.blockers?.length ? t('experimental.s4.blockers', { list: view.s4.last_run.blockers.map((b) => b.split(':')[0]).join(', ') }) : ''}`
              : '--',
          })}
        </div>
      </Card>

      <Card title={t('experimental.positions.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.positions.col.symbol')}</th><th className="text-right">{t('experimental.positions.col.amount')}</th><th className="text-right">{t('experimental.positions.col.unrealized')}</th></tr></thead>
          <tbody>
            {(status?.positions ?? []).map((p) => (
              <tr key={`${p.symbol}-${p.position_side ?? ''}`} className="border-t border-slate-800">
                <td>{p.symbol}</td>
                <td className={`text-right ${p.amount > 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{p.amount}</td>
                <td className="text-right">{fmt(p.unrealized_usdt ?? null, 4)}</td>
              </tr>
            ))}
            {!status?.positions?.length && <tr><td colSpan={3} className="text-slate-500 py-2">{t('experimental.positions.empty')}</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title={t('experimental.runs.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="w-6" /><th className="text-left">{t('experimental.runs.col.time')}</th><th>{t('experimental.runs.col.result')}</th><th className="text-right">{t('experimental.runs.col.orders')}</th><th className="text-right">{t('experimental.runs.col.executed')}</th><th className="text-right">{t('experimental.runs.col.notional')}</th><th className="text-left pl-3">{t('experimental.runs.col.plan')}</th></tr></thead>
          <tbody>
            {runs.map((r, i) => {
              const key = `${r.at}-${r.plan_id ?? ''}`;
              const isOpen = openRuns[key] ?? i === 0; // the newest run is open until it is collapsed
              const toggle = () => setOpenRuns((prev) => ({ ...prev, [key]: !isOpen }));
              return (
                <React.Fragment key={key}>
                  <tr className="border-t border-slate-800 cursor-pointer hover:bg-slate-900/40" onClick={toggle}>
                    <td>
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        aria-label={isOpen ? t('experimental.runs.collapse') : t('experimental.runs.expand')}
                        onClick={(e) => { e.stopPropagation(); toggle(); }}
                        className="p-0.5 rounded text-slate-500 hover:text-slate-200"
                      >
                        {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                      </button>
                    </td>
                    <td>{time(r.at)}</td>
                    <td className="text-center">
                      <Badge level={r.result === 'OK' ? 'ok' : r.result === 'STOPPED' ? 'warn' : 'bad'}>{resultLabel(r.result)}</Badge>
                    </td>
                    <td className="text-right">{r.orders ?? '--'}</td>
                    <td className="text-right">{r.executed ?? '--'}</td>
                    <td className="text-right">{fmt(r.notional_usdt ?? null)}</td>
                    <td className="pl-3 truncate max-w-md">{r.error ? runError(r.error).code ?? r.error : r.plan_id ?? '--'}</td>
                  </tr>
                  {isOpen && (
                    <tr className="bg-inset">
                      <td />
                      <td colSpan={6} className="py-3 pr-2">
                        <RunDetail env={env} run={r} orders={planOrders(orders, r.plan_id)} />
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
            {!runs.length && <tr><td colSpan={7} className="text-slate-500 py-2">{t('experimental.runs.empty')}</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title={t('experimental.orders.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.orders.col.time')}</th><th className="text-left">{t('experimental.orders.col.symbol')}</th><th>{t('experimental.orders.col.side')}</th><th className="text-right">{t('experimental.orders.col.qty')}</th><th className="text-right">{t('experimental.orders.col.notional')}</th><th>{t('experimental.orders.col.purpose')}</th><th>{t('experimental.orders.col.result')}</th><th className="text-right">{t('experimental.orders.col.avgPrice')}</th></tr></thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.client_order_id} className="border-t border-slate-800" title={o.detail ?? ''}>
                <td>{time(o.at)}</td>
                <td>{o.symbol}</td>
                <td className="text-center">{o.side}</td>
                <td className="text-right">{o.quantity}</td>
                <td className="text-right">{fmt(o.notional_usdt)}</td>
                <td className="text-center">{o.purpose === 'reduce' ? t('experimental.orders.reduce') : t('experimental.orders.add')}</td>
                <td className="text-center"><Badge level={outcomeTone(o.outcome)}>{o.outcome}</Badge></td>
                <td className="text-right">{o.avg_price ?? '--'}</td>
              </tr>
            ))}
            {!orders.length && <tr><td colSpan={8} className="text-slate-500 py-2">{t('experimental.orders.empty')}</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title={t('experimental.fills.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">{t('experimental.fills.col.time')}</th><th className="text-left">{t('experimental.fills.col.symbol')}</th><th>{t('experimental.fills.col.side')}</th><th className="text-right">{t('experimental.fills.col.qty')}</th><th className="text-right">{t('experimental.fills.col.price')}</th><th className="text-right">{t('experimental.fills.col.fee')}</th><th>{t('experimental.fills.col.maker')}</th><th>{t('experimental.fills.col.source')}</th></tr></thead>
          <tbody>
            {fills.map((f) => (
              <tr key={`${f.symbol}-${f.trade_id}`} className="border-t border-slate-800">
                <td>{time(new Date(f.trade_ms).toISOString())}</td>
                <td>{f.symbol}</td>
                <td className="text-center">{f.side}</td>
                <td className="text-right">{f.qty}</td>
                <td className="text-right">{f.price}</td>
                <td className="text-right">{`${f.commission} ${f.commission_asset}`}</td>
                <td className="text-center">{f.maker ? t('experimental.fills.yes') : t('experimental.fills.no')}</td>
                <td className="text-center">{f.source === 'stream' ? t('experimental.fills.live') : t('experimental.fills.backfill')}</td>
              </tr>
            ))}
            {!fills.length && <tr><td colSpan={8} className="text-slate-500 py-2">{t('experimental.fills.empty')}</td></tr>}
          </tbody>
        </table>
        <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-2">
          <Activity className="w-3.5 h-3.5" />
          <span>{t('experimental.fills.note')}</span>
        </div>
      </Card>
    </div>
  );
};
