import React, { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, RefreshCw, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import {
  accountHealth,
  eventStatusLabel,
  exitModeLabel,
  exitState,
  fmt,
  levelMovePct,
  outcomeTone,
  routeHealth,
  stopDistanceUsdt,
  streamHealth,
  TONE_CLASS,
  verdictLabel,
  type ExperimentalAccount,
  type FillRow,
  type OrderRow,
  type StrategiesView,
  type UnattendedRun,
} from '../utils/experimental';

// 实验交易（EXPERIMENTAL-LIVE-2026-11-04；HG-EXEC-INFRA-1105）。只读：GET /api/experimental/*。
// 这个页面不下单、不批准调仓；主网调仓仍按签字范围在终端确认。缺失的数据显示 "--"。

const ENV_LABEL: Record<string, string> = { demo: '模拟环境', mainnet: '主网' };
const RESULT_LABEL: Record<string, string> = { OK: '成功', FAILED: '失败或被阻断', STOPPED: '已停止', DISABLED: '已熔断停用' };

const Badge: React.FC<{ level: keyof typeof TONE_CLASS; children: React.ReactNode }> = ({ level, children }) => (
  <span className={`px-2 py-0.5 rounded border text-[11px] font-bold ${TONE_CLASS[level]}`}>{children}</span>
);

const Card: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-4 shadow-xl">
    <div className="text-xs font-bold text-slate-300 mb-3">{title}</div>
    {children}
  </div>
);

const time = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

export const ExperimentalTradingView: React.FC = () => {
  const [env, setEnv] = useState<'demo' | 'mainnet'>('demo');
  const [accounts, setAccounts] = useState<ExperimentalAccount[]>([]);
  const [scope, setScope] = useState<Record<string, unknown> | null>(null);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [runs, setRuns] = useState<UnattendedRun[]>([]);
  const [fills, setFills] = useState<FillRow[]>([]);
  const [view, setView] = useState<StrategiesView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<number>(Date.now());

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
  const health = account ? accountHealth(account, loadedAt) : { level: 'missing' as const, label: '无数据' };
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
              {ENV_LABEL[e]}
            </button>
          ))}
        </div>
        <button onClick={load} className="flex items-center space-x-1 text-xs text-slate-400 hover:text-slate-200">
          <RefreshCw className="w-3.5 h-3.5" />
          <span>刷新（每分钟自动刷新）</span>
        </button>
      </div>

      {error && (
        <div className="flex items-center space-x-2 text-xs text-rose-300 border border-rose-800 bg-rose-950/40 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card title={`账户（${ENV_LABEL[env]}）`}>
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>状态</span><Badge level={health.level}>{health.label}</Badge></div>
            <div className="flex justify-between"><span>累计盈亏</span><span>{fmt(status?.pnl_usdt)} USDT</span></div>
            <div className="flex justify-between"><span>止损线</span><span>{fmt(status?.stop_at_usdt, 0)} USDT</span></div>
            <div className="flex justify-between"><span>距止损</span><span>{fmt(stopDistanceUsdt(status))} USDT</span></div>
            <div className="flex justify-between"><span>持仓</span><span>{status ? `多 ${longs} / 空 ${shorts}` : '--'}</span></div>
            <div className="flex justify-between"><span>状态时间（UTC）</span><span>{time(status?.at)}</span></div>
          </div>
        </Card>
        <Card title="成交事件流">
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>状态</span><Badge level={stream.level}>{stream.label}</Badge></div>
            <div className="flex justify-between">
              <span>成交（实时 / 补齐）</span>
              <span>
                {account?.account_events
                  ? `${account.account_events.fills_by_source?.stream ?? 0} / ${account.account_events.fills_by_source?.rest_backfill ?? 0}`
                  : '--'}
              </span>
            </div>
            <div className="flex justify-between"><span>重连次数</span><span>{account?.account_events?.reconnects ?? '--'}</span></div>
            <div className="flex justify-between"><span>最近错误</span><span className="truncate max-w-[60%]">{account?.account_events?.last_error ?? '--'}</span></div>
            <div className="flex justify-between"><span>更新时间（UTC）</span><span>{time(account?.account_events?.updated_at)}</span></div>
          </div>
        </Card>
        <Card title="授权范围">
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>例外</span><span>{String(scope?.exception_id ?? '--')}</span></div>
            <div className="flex justify-between"><span>有效期至</span><span>{String(scope?.expires_at ?? '--').slice(0, 10)}</span></div>
            <div className="flex justify-between">
              <span>总名义 / 单币上限</span>
              <span>{scope ? `${scope.gross_cap_usdt} / ${scope.per_symbol_cap_usdt} USDT` : '--'}</span>
            </div>
            <div className="flex justify-between"><span>保证金 / 杠杆</span><span>{scope ? `${scope.margin_type} / ${scope.symbol_leverage}x` : '--'}</span></div>
            <div className="flex justify-between">
              <span>主网每次调仓需确认</span>
              <span>{scope ? (scope.mainnet_requires_owner_approval_per_rebalance ? '是（终端）' : '否') : '--'}</span>
            </div>
            <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-1">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>本页只读，不下单、不批准调仓</span>
            </div>
          </div>
        </Card>
      </div>

      <Card title="策略与资金阶梯">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">策略</th><th className="text-left">规则</th><th>级别</th><th>生效</th><th className="text-right">虚拟盈亏（USDT）</th><th className="text-right">停止线</th><th>进级判定</th></tr></thead>
          <tbody>
            {(view?.strategies ?? []).map((s) => (
              <tr key={s.id} className="border-t border-slate-800">
                <td>{s.id}</td>
                <td className="truncate max-w-[12rem]">{s.rule}</td>
                <td className="text-center">第 {s.tier} 级</td>
                <td className="text-center">{s.active ? <Badge level="ok">生效中</Badge> : <Badge level="missing">{`${s.active_from} 起`}</Badge>}</td>
                <td className="text-right">{s.virtual?.stopped ? <Badge level="bad">已停止</Badge> : fmt(s.virtual?.cum_pnl_usdt ?? null)}</td>
                <td className="text-right">-{fmt(s.stop_usdt, 0)}</td>
                <td className="text-center">{verdictLabel(s.ladder?.verdict)}</td>
              </tr>
            ))}
            {!view?.strategies?.length && <tr><td colSpan={7} className="text-slate-500 py-2">无数据</td></tr>}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">S4 的盈亏按它自己合约在交易所的实际盈亏计算；其他策略为虚拟归因</div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <Card title={`S1 空头止损 / 止盈（设定于 ${time(view?.exits?.set_at)}）`}>
            <table className="w-full text-xs text-slate-300">
              <thead className="text-slate-500"><tr><th className="text-left">合约</th><th className="text-right">入场价</th><th className="text-right">止损价</th><th className="text-right">止盈价</th><th className="text-right">名义（USDT）</th><th>执行方式</th><th>状态</th></tr></thead>
              <tbody>
                {(view?.exits?.levels ?? []).map((lv) => {
                  const st = exitState(lv.state);
                  return (
                    <tr key={lv.symbol} className="border-t border-slate-800">
                      <td>{lv.symbol}</td>
                      <td className="text-right">{lv.entry ?? '--'}</td>
                      <td className="text-right">{lv.stop ? `${lv.stop.toPrecision(6)}（${pct(levelMovePct(lv.entry, lv.stop))}）` : '--'}</td>
                      <td className="text-right">{lv.take ? `${lv.take.toPrecision(6)}（${pct(levelMovePct(lv.entry, lv.take))}）` : '--'}</td>
                      <td className="text-right">{fmt(lv.notional_usdt)}</td>
                      <td className="text-center">{exitModeLabel(lv.mode)}</td>
                      <td className="text-center"><Badge level={st.level}>{st.label}</Badge></td>
                    </tr>
                  );
                })}
                {!view?.exits?.levels?.length && <tr><td colSpan={7} className="text-slate-500 py-2">本周没有设定止损止盈</td></tr>}
              </tbody>
            </table>
            {Object.keys(view?.exits?.orders_failed ?? {}).length > 0 && (
              <div className="text-[11px] text-amber-300 pt-2">交易所条件单没挂上、改由监控执行：{Object.keys(view?.exits?.orders_failed ?? {}).join('、')}</div>
            )}
          </Card>
        </div>
        <Card title="到交易所的网络线路">
          <div className="space-y-2 text-xs text-slate-300">
            <div className="flex justify-between"><span>状态</span><Badge level={routes.level}>{routes.label}</Badge></div>
            <div className="flex justify-between"><span>直连 成功 / 失败</span><span>{view ? `${view.routes.direct_ok} / ${view.routes.direct_fail}` : '--'}</span></div>
            <div className="flex justify-between"><span>代理 成功 / 失败</span><span>{view ? `${view.routes.fallback_ok} / ${view.routes.fallback_fail}` : '--'}</span></div>
            <div className="text-[11px] text-slate-500 pt-1">交易所条件单在币安服务器上触发，不受这里的网络影响</div>
          </div>
        </Card>
      </div>

      <Card title={`S4 新合约事件${view?.s4?.stopped ? '（已停止）' : ''}`}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">合约</th><th>类型</th><th>入场日</th><th>到期日</th><th>状态</th><th className="text-left pl-3">说明</th></tr></thead>
          <tbody>
            {(view?.s4?.events ?? []).map((e) => (
              <tr key={e.symbol} className="border-t border-slate-800">
                <td>{e.symbol}</td>
                <td className="text-center">{e.kind === 'spot_listing' ? '现货上新' : '合约上线'}</td>
                <td className="text-center">{e.entry_day ?? '--'}</td>
                <td className="text-center">{e.exit_day ?? '--'}</td>
                <td className="text-center">{eventStatusLabel(e.status)}</td>
                <td className="pl-3 truncate max-w-md">{e.note ?? ''}</td>
              </tr>
            ))}
            {!view?.s4?.events?.length && <tr><td colSpan={6} className="text-slate-500 py-2">还没有事件（每天 09:15 检查一次）</td></tr>}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">
          最近一次运行：{view?.s4?.last_run ? `${time(view.s4.last_run.at)} ${view.s4.last_run.result}${view.s4.last_run.blockers?.length ? `（不开新仓：${view.s4.last_run.blockers.map((b) => b.split(':')[0]).join('、')}）` : ''}` : '--'}
        </div>
      </Card>

      <Card title="持仓">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">合约</th><th className="text-right">数量</th><th className="text-right">未实现盈亏（USDT）</th></tr></thead>
          <tbody>
            {(status?.positions ?? []).map((p) => (
              <tr key={`${p.symbol}-${p.position_side ?? ''}`} className="border-t border-slate-800">
                <td>{p.symbol}</td>
                <td className={`text-right ${p.amount > 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{p.amount}</td>
                <td className="text-right">{fmt(p.unrealized_usdt ?? null, 4)}</td>
              </tr>
            ))}
            {!status?.positions?.length && <tr><td colSpan={3} className="text-slate-500 py-2">无持仓或无数据</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title="无人值守调仓记录">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">时间（UTC）</th><th>结果</th><th className="text-right">成交笔数</th><th className="text-left pl-3">计划 / 原因</th></tr></thead>
          <tbody>
            {runs.map((r) => (
              <tr key={`${r.at}-${r.plan_id ?? ''}`} className="border-t border-slate-800">
                <td>{time(r.at)}</td>
                <td className="text-center">
                  <Badge level={r.result === 'OK' ? 'ok' : r.result === 'STOPPED' ? 'warn' : 'bad'}>{RESULT_LABEL[r.result] ?? r.result}</Badge>
                </td>
                <td className="text-right">{r.executed ?? '--'}</td>
                <td className="pl-3 truncate max-w-md">{r.error ?? r.plan_id ?? '--'}</td>
              </tr>
            ))}
            {!runs.length && <tr><td colSpan={4} className="text-slate-500 py-2">还没有无人值守运行</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title="订单流水（最新在前）">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">时间（UTC）</th><th className="text-left">合约</th><th>方向</th><th className="text-right">数量</th><th className="text-right">名义（USDT）</th><th>用途</th><th>结果</th><th className="text-right">成交均价</th></tr></thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.client_order_id} className="border-t border-slate-800" title={o.detail ?? ''}>
                <td>{time(o.at)}</td>
                <td>{o.symbol}</td>
                <td className="text-center">{o.side}</td>
                <td className="text-right">{o.quantity}</td>
                <td className="text-right">{fmt(o.notional_usdt)}</td>
                <td className="text-center">{o.purpose === 'reduce' ? '减仓' : '加仓'}</td>
                <td className="text-center"><Badge level={outcomeTone(o.outcome)}>{o.outcome}</Badge></td>
                <td className="text-right">{o.avg_price ?? '--'}</td>
              </tr>
            ))}
            {!orders.length && <tr><td colSpan={8} className="text-slate-500 py-2">还没有订单</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card title="逐笔成交（成交事件流）">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500"><tr><th className="text-left">时间（UTC）</th><th className="text-left">合约</th><th>方向</th><th className="text-right">数量</th><th className="text-right">价格</th><th className="text-right">手续费</th><th>maker</th><th>来源</th></tr></thead>
          <tbody>
            {fills.map((f) => (
              <tr key={`${f.symbol}-${f.trade_id}`} className="border-t border-slate-800">
                <td>{time(new Date(f.trade_ms).toISOString())}</td>
                <td>{f.symbol}</td>
                <td className="text-center">{f.side}</td>
                <td className="text-right">{f.qty}</td>
                <td className="text-right">{f.price}</td>
                <td className="text-right">{`${f.commission} ${f.commission_asset}`}</td>
                <td className="text-center">{f.maker ? '是' : '否'}</td>
                <td className="text-center">{f.source === 'stream' ? '实时' : '补齐'}</td>
              </tr>
            ))}
            {!fills.length && <tr><td colSpan={8} className="text-slate-500 py-2">还没有成交记录</td></tr>}
          </tbody>
        </table>
        <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-2">
          <Activity className="w-3.5 h-3.5" />
          <span>模拟环境有自己的订单簿，模拟成交不与主网报价比较（markout 只对主网成交计算）</span>
        </div>
      </Card>
    </div>
  );
};
