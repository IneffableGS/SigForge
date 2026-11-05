import React, { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, RefreshCw, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import {
  accountHealth,
  fmt,
  outcomeTone,
  stopDistanceUsdt,
  streamHealth,
  TONE_CLASS,
  type ExperimentalAccount,
  type FillRow,
  type OrderRow,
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
    ])
      .then(([overview, o, r, f]) => {
        setAccounts(Array.isArray(overview?.accounts) ? overview.accounts : []);
        setScope(overview?.scope ?? null);
        setOrders(Array.isArray(o?.orders) ? o.orders : []);
        setRuns(Array.isArray(r?.runs) ? r.runs : []);
        setFills(Array.isArray(f?.fills) ? f.fills : []);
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
