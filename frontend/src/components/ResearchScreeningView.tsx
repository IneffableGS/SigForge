import React, { useEffect, useState } from 'react';
import { AlertTriangle, FlaskConical, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { fmt, TONE_CLASS } from '../utils/experimental';
import {
  bestScreenResult,
  unitProgress,
  unitTone,
  UNIT_STATE_LABEL,
  type ResearchUnit,
  type ScreenBatch,
} from '../utils/screening';

// 研究筛选（CHG-2026-11-021）。只读：GET /api/research/screening。
// 探索批次的初筛结果不是证据；只有预注册单元的单次评估、资格审查和认证才是。缺失的数据显示 "--"。

interface Screening {
  index: { status: string; contract?: string; month?: string; members: string[]; core: string[]; watch: string[]; detail?: string | null };
  units: ResearchUnit[];
  units_checked_utc?: string | null;
  discovery: ScreenBatch[];
  confirmatory_tests: number;
  certified_candidates: number;
  research_universe: { status: string; decision: string; planned_size: number };
}

const Card: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-4 shadow-xl">
    <div className="text-xs font-bold text-slate-300 mb-3">{title}</div>
    {children}
  </div>
);

export const ResearchScreeningView: React.FC = () => {
  const [data, setData] = useState<Screening | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openBatch, setOpenBatch] = useState<string | null>(null);

  useEffect(() => {
    apiFetch('/api/research/screening')
      .then((res) => {
        if (!res.ok) throw new Error(`/api/research/screening: HTTP ${res.status}`);
        return res.json();
      })
      .then((body) => setData(body))
      .catch((exc) => setError(String(exc)));
  }, []);

  if (error) {
    return (
      <div className="flex items-center space-x-2 text-xs text-rose-300 border border-rose-800 bg-rose-950/40 rounded-lg p-3">
        <AlertTriangle className="w-4 h-4" />
        <span>{error}</span>
      </div>
    );
  }
  if (!data) return <div className="text-xs text-slate-500">加载中…</div>;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <Card title="认证候选">
          <div className="text-2xl font-bold text-slate-100">{data.certified_candidates}</div>
          <div className="text-[11px] text-slate-500">确认性检验累计 {data.confirmatory_tests} 次（DSR 按此折扣）</div>
        </Card>
        <Card title="交易池（加密 20）">
          <div className="text-xs text-slate-300">
            {data.index.status === 'OK' ? `${data.index.month} 成分 ${data.index.members.length} 个，核心 ${data.index.core.length} 个` : `不可用：${data.index.detail ?? '--'}`}
          </div>
        </Card>
        <Card title="研究池（加密 100）">
          <div className="text-xs text-slate-300">
            {data.research_universe.status === 'NOT_BUILT' ? `未建（${data.research_universe.decision}，计划 ${data.research_universe.planned_size} 个）` : data.research_universe.status}
          </div>
        </Card>
        <Card title="自动发现">
          <div className="text-xs text-slate-300">尚未启用：每周自动批次待实施；下方为已手动运行的批次</div>
        </Card>
      </div>

      <Card title="当月指数成分（按排名）">
        <div className="flex flex-wrap gap-1.5">
          {data.index.members.map((s, i) => (
            <span
              key={s}
              className={`px-2 py-0.5 rounded border text-[11px] ${
                i < data.index.core.length ? 'text-cyan-300 border-cyan-800 bg-cyan-950/40' : 'text-slate-300 border-slate-700 bg-slate-900'
              }`}
            >
              {i + 1}. {s}
            </span>
          ))}
          {!data.index.members.length && <span className="text-xs text-slate-500">--</span>}
        </div>
      </Card>

      <Card title={`预注册研究单元（检查时间 ${data.units_checked_utc?.slice(0, 16).replace('T', ' ') ?? '--'} UTC）`}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">单元</th>
              <th>状态</th>
              <th className="text-left w-1/3">期数进度</th>
              <th>预计到期</th>
              <th>结论</th>
            </tr>
          </thead>
          <tbody>
            {data.units.map((u) => {
              const p = unitProgress(u);
              return (
                <tr key={u.unit_id} className="border-t border-slate-800">
                  <td>{u.unit_id}</td>
                  <td className="text-center">
                    <span className={`px-2 py-0.5 rounded border text-[11px] ${TONE_CLASS[unitTone(u)]}`}>{UNIT_STATE_LABEL[u.state] ?? u.state}</span>
                  </td>
                  <td>
                    {p === null ? (
                      '--'
                    ) : (
                      <div className="flex items-center space-x-2">
                        <div className="h-1.5 bg-slate-800 rounded w-40">
                          <div className="h-1.5 bg-cyan-500 rounded" style={{ width: `${(p * 100).toFixed(1)}%` }} />
                        </div>
                        <span>{`${u.progress}/${u.required}`}</span>
                      </div>
                    )}
                  </td>
                  <td className="text-center">{u.projected_completion ?? '--'}</td>
                  <td className="text-center">{u.verdict ?? (u.amendment ? `撤回：${u.amendment}` : '--')}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      <Card title="发现批次（探索性初筛，不是证据）">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">批次</th>
              <th>时间</th>
              <th className="text-right">累计试验</th>
              <th className="text-right">候选数</th>
              <th className="text-left pl-3">最好的结果（按净收益下界）</th>
            </tr>
          </thead>
          <tbody>
            {data.discovery.map((b) => {
              const best = bestScreenResult(b.results);
              const key = b.file;
              return (
                <React.Fragment key={key}>
                  <tr className="border-t border-slate-800 cursor-pointer hover:bg-slate-900/60" onClick={() => setOpenBatch(openBatch === key ? null : key)}>
                    <td>{b.batch_id ?? b.file}</td>
                    <td className="text-center">{b.generated_at?.slice(0, 10) ?? '--'}</td>
                    <td className="text-right">{b.number_of_trials ?? '--'}</td>
                    <td className="text-right">{b.results.length}</td>
                    <td className="pl-3">
                      {best ? `${best.factor}（${best.direction ?? '--'}）：区间 [${fmt(best.scaled_net_boot_lo_bps, 1)}, ${fmt(best.scaled_net_boot_hi_bps, 1)}] bps，DSR ${fmt(best.deflated_sharpe_probability, 2)}` : '--'}
                    </td>
                  </tr>
                  {openBatch === key &&
                    b.results.map((r) => (
                      <tr key={`${key}-${r.factor}-${r.direction}`} className="bg-slate-950/60 text-slate-400">
                        <td className="pl-4">{r.factor}</td>
                        <td className="text-center">{r.direction ?? '--'}</td>
                        <td className="text-right">{r.n_periods ?? '--'} 期</td>
                        <td className="text-right">IC {fmt(r.rank_ic_mean, 3)}</td>
                        <td className="pl-3">{`净 ${fmt(r.net_turnover_scaled_bps, 1)} bps，区间 [${fmt(r.scaled_net_boot_lo_bps, 1)}, ${fmt(r.scaled_net_boot_hi_bps, 1)}]，DSR ${fmt(r.deflated_sharpe_probability, 2)}，${r.status ?? '--'}`}</td>
                      </tr>
                    ))}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
        <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-2">
          <FlaskConical className="w-3.5 h-3.5" />
          <span>每个因子 × 周期都计入试验次数；初筛通过只代表"值得预注册"，预注册由所有者批准</span>
          <ShieldCheck className="w-3.5 h-3.5 ml-2" />
        </div>
      </Card>
    </div>
  );
};
