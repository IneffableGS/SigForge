import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, FlaskConical, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { fmt, TONE_CLASS } from '../utils/experimental';
import {
  bestScreenResult,
  candidateTone,
  CANDIDATE_STATUS_LABEL,
  decisionReady,
  unitProgress,
  unitTone,
  UNIT_STATE_LABEL,
  weeklyOutcomeText,
  type DiscoveredUnit,
  type DiscoveryCandidate,
  type ResearchUnit,
  type ScreenBatch,
  type WeeklyStatus,
} from '../utils/screening';

// 研究筛选（CHG-2026-11-021；研究池、每周自动发现与候选批准 CHG-2026-11-023）。
// GET /api/research/screening 只读；探索批次的初筛结果不是证据，只有预注册单元的单次评估、资格审查和认证才是。
// 唯一的写操作是所有者对"待预注册候选"的决定（需要 API key、重新输入候选编号和批准人姓名）。缺失的数据显示 "--"。

interface Screening {
  index: { status: string; contract?: string; month?: string; members: string[]; core: string[]; watch: string[]; detail?: string | null };
  units: ResearchUnit[];
  units_checked_utc?: string | null;
  discovery: ScreenBatch[];
  confirmatory_tests: number;
  certified_candidates: number;
  research_universe: {
    status: string;
    decision: string;
    planned_size: number;
    month?: string | null;
    members?: string[];
    core?: string[];
    flags?: string[];
    generated_at?: string | null;
    detail?: string | null;
  };
  candidates?: DiscoveryCandidate[];
  candidate_rule?: string;
  weekly_discovery?: WeeklyStatus | null;
  preregistrations?: DiscoveredUnit[];
}

type Action = 'preregister' | 'decline';

const DecisionPanel: React.FC<{ candidate: DiscoveryCandidate; action: Action; onDone: () => void; onCancel: () => void }> = ({
  candidate,
  action,
  onDone,
  onCancel,
}) => {
  const [typed, setTyped] = useState('');
  const [approver, setApprover] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = decisionReady(candidate.candidate_id, typed, approver) && !busy;

  const submit = async () => {
    setBusy(true);
    setError(null);
    const payload = JSON.stringify({ confirm: typed.trim(), approved_by: approver.trim(), note: note.trim() });
    const id = encodeURIComponent(candidate.candidate_id);
    try {
      const res =
        action === 'preregister'
          ? await apiFetch(`/api/research/candidates/${id}/preregister`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: payload,
            })
          : await apiFetch(`/api/research/candidates/${id}/decline`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: payload,
            });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(`HTTP ${res.status}：${body.detail ?? '--'}`);
      }
      onDone();
    } catch (exc) {
      setError(String(exc instanceof Error ? exc.message : exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-2 p-3 rounded-lg border border-amber-800 bg-amber-950/20 space-y-2 text-xs text-slate-300">
      <div>
        {action === 'preregister'
          ? `预注册 ${candidate.candidate_id}：冻结为前瞻单元 H-U100-${candidate.candidate_id}（下一个周一 UTC 00:00 开始，按 90/180/270/365 天分期检验）。预注册不可撤销；单元得出结论时确认性检验次数 +1。`
          : `不预注册 ${candidate.candidate_id}：记录你的决定，此候选不再重新打开。`}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder={`输入 ${candidate.candidate_id} 确认`} value={typed} onChange={(e) => setTyped(e.target.value)} />
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder="批准人姓名" value={approver} onChange={(e) => setApprover(e.target.value)} />
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder="备注（可选）" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex items-center space-x-2">
        <button
          className={`px-3 py-1 rounded border ${ready ? 'border-amber-600 text-amber-200 hover:bg-amber-900/40' : 'border-slate-700 text-slate-600 cursor-not-allowed'}`}
          disabled={!ready}
          onClick={submit}
        >
          {busy ? '提交中…' : action === 'preregister' ? '确认预注册' : '确认不预注册'}
        </button>
        <button className="px-3 py-1 rounded border border-slate-700 text-slate-400 hover:bg-slate-800" onClick={onCancel}>
          取消
        </button>
        {error && <span className="text-rose-300">{error}</span>}
      </div>
    </div>
  );
};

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
  const [deciding, setDeciding] = useState<{ id: string; action: Action } | null>(null);
  const [showResearchMembers, setShowResearchMembers] = useState(false);

  const load = useCallback(() => {
    apiFetch('/api/research/screening')
      .then((res) => {
        if (!res.ok) throw new Error(`/api/research/screening: HTTP ${res.status}`);
        return res.json();
      })
      .then((body) => setData(body))
      .catch((exc) => setError(String(exc)));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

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
            {data.research_universe.status === 'OK'
              ? `${data.research_universe.month} 成分 ${data.research_universe.members?.length ?? 0} 个（计划 ${data.research_universe.planned_size}）${data.research_universe.flags?.length ? `，${data.research_universe.flags.join('、')}` : ''}`
              : data.research_universe.status === 'NOT_BUILT'
                ? `未建（${data.research_universe.decision}，计划 ${data.research_universe.planned_size} 个）`
                : `不可用：${data.research_universe.detail ?? '--'}`}
          </div>
          {data.research_universe.status === 'OK' && (
            <button className="text-[11px] text-cyan-400 hover:underline pt-1" onClick={() => setShowResearchMembers(!showResearchMembers)}>
              {showResearchMembers ? '收起成分' : '查看成分'}
            </button>
          )}
        </Card>
        <Card title="自动发现（每周）">
          <div className="text-xs text-slate-300">{weeklyOutcomeText(data.weekly_discovery)}</div>
          <div className="text-[11px] text-slate-500 pt-1">每个因子每个数据季度最多初筛一次；每次初筛计入试验次数</div>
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

      {showResearchMembers && data.research_universe.status === 'OK' && (
        <Card title={`研究池当月成分（${data.research_universe.month}，按排名；前 ${data.research_universe.core?.length ?? 0} 个为核心）`}>
          <div className="flex flex-wrap gap-1.5">
            {(data.research_universe.members ?? []).map((s, i) => (
              <span
                key={s}
                className={`px-2 py-0.5 rounded border text-[11px] ${
                  i < (data.research_universe.core?.length ?? 0) ? 'text-cyan-300 border-cyan-800 bg-cyan-950/40' : 'text-slate-300 border-slate-700 bg-slate-900'
                }`}
              >
                {i + 1}. {s}
              </span>
            ))}
          </div>
        </Card>
      )}

      <Card title="待预注册候选（自动发现到此为止，预注册由你决定）">
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">候选</th>
              <th>状态</th>
              <th>方向</th>
              <th className="text-right">期数</th>
              <th className="text-right">净收益区间（bps/期）</th>
              <th className="text-right">DSR</th>
              <th className="text-right">腿最薄成交额</th>
              <th className="text-left pl-3">操作 / 决定</th>
            </tr>
          </thead>
          <tbody>
            {(data.candidates ?? []).map((c) => (
              <React.Fragment key={c.candidate_id}>
                <tr className="border-t border-slate-800">
                  <td>
                    {c.candidate_id}
                    <div className="text-[10px] text-slate-500">{`${c.factor ?? '--'} · ${c.panel ?? '--'} · 首次 ${c.first_batch ?? '--'} · 初筛 ${c.screens} 次`}</div>
                  </td>
                  <td className="text-center">
                    <span className={`px-2 py-0.5 rounded border text-[11px] ${TONE_CLASS[candidateTone(c.status)]}`}>{CANDIDATE_STATUS_LABEL[c.status ?? ''] ?? c.status ?? '--'}</span>
                  </td>
                  <td className="text-center">{c.direction ?? '--'}</td>
                  <td className="text-right">{c.latest?.n_periods ?? '--'}</td>
                  <td className="text-right">{`[${fmt(c.latest?.scaled_net_boot_lo_bps, 1)}, ${fmt(c.latest?.scaled_net_boot_hi_bps, 1)}]`}</td>
                  <td className="text-right">{fmt(c.latest?.deflated_sharpe_probability, 2)}</td>
                  <td className="text-right">{typeof c.latest?.leg_liquidity_usdt === 'number' ? `${(c.latest.leg_liquidity_usdt / 1e6).toFixed(1)}M` : '--'}</td>
                  <td className="pl-3">
                    {c.status === 'PENDING_PREREGISTRATION' ? (
                      <span className="space-x-2">
                        <button className="px-2 py-0.5 rounded border border-amber-700 text-amber-200 hover:bg-amber-900/40" onClick={() => setDeciding({ id: c.candidate_id, action: 'preregister' })}>
                          批准预注册
                        </button>
                        <button className="px-2 py-0.5 rounded border border-slate-700 text-slate-400 hover:bg-slate-800" onClick={() => setDeciding({ id: c.candidate_id, action: 'decline' })}>
                          不预注册
                        </button>
                      </span>
                    ) : (
                      <span className="text-slate-500">{c.unit_id ? `${c.unit_id}，` : ''}{c.decided_by ? `${c.decided_by} ${c.decided_at?.slice(0, 10) ?? ''}` : '--'}</span>
                    )}
                  </td>
                </tr>
                {deciding?.id === c.candidate_id && (
                  <tr>
                    <td colSpan={8}>
                      <DecisionPanel
                        candidate={c}
                        action={deciding.action}
                        onCancel={() => setDeciding(null)}
                        onDone={() => {
                          setDeciding(null);
                          load();
                        }}
                      />
                    </td>
                  </tr>
                )}
              </React.Fragment>
            ))}
            {!(data.candidates ?? []).length && (
              <tr>
                <td colSpan={8} className="text-slate-500 pt-2">
                  暂无候选：通过事先固定门槛的初筛结果会出现在这里
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">{`门槛：${data.candidate_rule ?? '--'}`}</div>
        {!!(data.preregistrations ?? []).length && (
          <div className="text-[11px] text-slate-400 pt-2">
            {`已预注册：${(data.preregistrations ?? []).map((u) => `${u.unit_id}（${u.forward_start?.slice(0, 10) ?? '--'} 起，${u.approved_by ?? '--'} 批准）`).join('；')}`}
          </div>
        )}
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
