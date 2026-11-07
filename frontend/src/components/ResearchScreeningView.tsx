import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, FlaskConical, ShieldCheck } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { fmt, TONE_CLASS } from '../utils/experimental';
import {
  bestScreenResult,
  candidateStatusLabel,
  candidateTone,
  decisionReady,
  unitProgress,
  unitStateLabel,
  unitTone,
  weeklyOutcomeText,
  type DiscoveredUnit,
  type DiscoveryCandidate,
  type ResearchUnit,
  type ScreenBatch,
  type WeeklyStatus,
} from '../utils/screening';
import { useI18n } from '../i18n';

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
  const { t } = useI18n();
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
        throw new Error(t('screening.decision.httpError', { status: res.status, detail: body.detail ?? '--' }));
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
          ? t('screening.decision.preregisterBody', { id: candidate.candidate_id })
          : t('screening.decision.declineBody', { id: candidate.candidate_id })}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder={t('screening.decision.typeToConfirm', { id: candidate.candidate_id })} value={typed} onChange={(e) => setTyped(e.target.value)} />
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder={t('screening.decision.approver')} value={approver} onChange={(e) => setApprover(e.target.value)} />
        <input className="bg-slate-900 border border-slate-700 rounded px-2 py-1" placeholder={t('screening.decision.note')} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex items-center space-x-2">
        <button
          className={`px-3 py-1 rounded border ${ready ? 'border-amber-600 text-amber-200 hover:bg-amber-900/40' : 'border-slate-700 text-slate-600 cursor-not-allowed'}`}
          disabled={!ready}
          onClick={submit}
        >
          {busy ? t('screening.decision.submitting') : action === 'preregister' ? t('screening.decision.confirmPreregister') : t('screening.decision.confirmDecline')}
        </button>
        <button className="px-3 py-1 rounded border border-slate-700 text-slate-400 hover:bg-slate-800" onClick={onCancel}>
          {t('screening.decision.cancel')}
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
  const { t } = useI18n();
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
  if (!data) return <div className="text-xs text-slate-500">{t('screening.loading')}</div>;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <Card title={t('screening.certified.title')}>
          <div className="text-2xl font-bold text-slate-100">{data.certified_candidates}</div>
          <div className="text-[11px] text-slate-500">{t('screening.certified.tests', { n: data.confirmatory_tests })}</div>
        </Card>
        <Card title={t('screening.tradingPool.title')}>
          <div className="text-xs text-slate-300">
            {data.index.status === 'OK'
              ? t('screening.tradingPool.ok', { month: data.index.month, members: data.index.members.length, core: data.index.core.length })
              : t('screening.tradingPool.unavailable', { detail: data.index.detail ?? '--' })}
          </div>
        </Card>
        <Card title={t('screening.researchPool.title')}>
          <div className="text-xs text-slate-300">
            {data.research_universe.status === 'OK'
              ? `${t('screening.researchPool.ok', { month: data.research_universe.month, members: data.research_universe.members?.length ?? 0, planned: data.research_universe.planned_size })}${data.research_universe.flags?.length ? t('screening.researchPool.flags', { flags: data.research_universe.flags.join(', ') }) : ''}`
              : data.research_universe.status === 'NOT_BUILT'
                ? t('screening.researchPool.notBuilt', { decision: data.research_universe.decision, planned: data.research_universe.planned_size })
                : t('screening.researchPool.unavailable', { detail: data.research_universe.detail ?? '--' })}
          </div>
          {data.research_universe.status === 'OK' && (
            <button className="text-[11px] text-cyan-400 hover:underline pt-1" onClick={() => setShowResearchMembers(!showResearchMembers)}>
              {showResearchMembers ? t('screening.researchPool.hideMembers') : t('screening.researchPool.showMembers')}
            </button>
          )}
        </Card>
        <Card title={t('screening.weeklyCard.title')}>
          <div className="text-xs text-slate-300">{weeklyOutcomeText(data.weekly_discovery)}</div>
          <div className="text-[11px] text-slate-500 pt-1">{t('screening.weeklyCard.note')}</div>
        </Card>
      </div>

      <Card title={t('screening.indexMembers')}>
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
        <Card title={t('screening.researchPool.membersTitle', { month: data.research_universe.month, core: data.research_universe.core?.length ?? 0 })}>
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

      <Card title={t('screening.candidates.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">{t('screening.candidates.col.candidate')}</th>
              <th>{t('screening.candidates.col.status')}</th>
              <th>{t('screening.candidates.col.direction')}</th>
              <th className="text-right">{t('screening.candidates.col.periods')}</th>
              <th className="text-right">{t('screening.candidates.col.netRange')}</th>
              <th className="text-right">{t('screening.candidates.col.dsr')}</th>
              <th className="text-right">{t('screening.candidates.col.legLiquidity')}</th>
              <th className="text-left pl-3">{t('screening.candidates.col.action')}</th>
            </tr>
          </thead>
          <tbody>
            {(data.candidates ?? []).map((c) => (
              <React.Fragment key={c.candidate_id}>
                <tr className="border-t border-slate-800">
                  <td>
                    {c.candidate_id}
                    <div className="text-[10px] text-slate-500">{t('screening.candidates.meta', { factor: c.factor ?? '--', panel: c.panel ?? '--', first: c.first_batch ?? '--', screens: c.screens })}</div>
                  </td>
                  <td className="text-center">
                    <span className={`px-2 py-0.5 rounded border text-[11px] ${TONE_CLASS[candidateTone(c.status)]}`}>{candidateStatusLabel(c.status)}</span>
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
                          {t('screening.candidates.approve')}
                        </button>
                        <button className="px-2 py-0.5 rounded border border-slate-700 text-slate-400 hover:bg-slate-800" onClick={() => setDeciding({ id: c.candidate_id, action: 'decline' })}>
                          {t('screening.candidates.decline')}
                        </button>
                      </span>
                    ) : (
                      <span className="text-slate-500">{c.unit_id ? `${c.unit_id}, ` : ''}{c.decided_by ? `${c.decided_by} ${c.decided_at?.slice(0, 10) ?? ''}` : '--'}</span>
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
                  {t('screening.candidates.empty')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <div className="text-[11px] text-slate-500 pt-2">{t('screening.candidates.rule', { rule: data.candidate_rule ?? '--' })}</div>
        {!!(data.preregistrations ?? []).length && (
          <div className="text-[11px] text-slate-400 pt-2">
            {t('screening.candidates.preregistered', {
              list: (data.preregistrations ?? [])
                .map((u) => t('screening.candidates.preregisteredItem', { unit: u.unit_id, start: u.forward_start?.slice(0, 10) ?? '--', by: u.approved_by ?? '--' }))
                .join('; '),
            })}
          </div>
        )}
      </Card>

      <Card title={t('screening.units.title', { at: data.units_checked_utc?.slice(0, 16).replace('T', ' ') ?? '--' })}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">{t('screening.units.col.unit')}</th>
              <th>{t('screening.units.col.status')}</th>
              <th className="text-left w-1/3">{t('screening.units.col.progress')}</th>
              <th>{t('screening.units.col.projected')}</th>
              <th>{t('screening.units.col.verdict')}</th>
            </tr>
          </thead>
          <tbody>
            {data.units.map((u) => {
              const p = unitProgress(u);
              return (
                <tr key={u.unit_id} className="border-t border-slate-800">
                  <td>{u.unit_id}</td>
                  <td className="text-center">
                    <span className={`px-2 py-0.5 rounded border text-[11px] ${TONE_CLASS[unitTone(u)]}`}>{unitStateLabel(u.state)}</span>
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
                  <td className="text-center">{u.verdict ?? (u.amendment ? t('screening.units.withdrawn', { amendment: u.amendment }) : '--')}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      <Card title={t('screening.batches.title')}>
        <table className="w-full text-xs text-slate-300">
          <thead className="text-slate-500">
            <tr>
              <th className="text-left">{t('screening.batches.col.batch')}</th>
              <th>{t('screening.batches.col.time')}</th>
              <th className="text-right">{t('screening.batches.col.trials')}</th>
              <th className="text-right">{t('screening.batches.col.candidates')}</th>
              <th className="text-left pl-3">{t('screening.batches.col.best')}</th>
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
                      {best
                        ? t('screening.batches.best', {
                            factor: best.factor,
                            direction: best.direction ?? '--',
                            lo: fmt(best.scaled_net_boot_lo_bps, 1),
                            hi: fmt(best.scaled_net_boot_hi_bps, 1),
                            dsr: fmt(best.deflated_sharpe_probability, 2),
                          })
                        : '--'}
                    </td>
                  </tr>
                  {openBatch === key &&
                    b.results.map((r) => (
                      <tr key={`${key}-${r.factor}-${r.direction}`} className="bg-slate-950/60 text-slate-400">
                        <td className="pl-4">{r.factor}</td>
                        <td className="text-center">{r.direction ?? '--'}</td>
                        <td className="text-right">{t('screening.batches.periods', { n: r.n_periods ?? '--' })}</td>
                        <td className="text-right">IC {fmt(r.rank_ic_mean, 3)}</td>
                        <td className="pl-3">{t('screening.batches.row', {
                          net: fmt(r.net_turnover_scaled_bps, 1),
                          lo: fmt(r.scaled_net_boot_lo_bps, 1),
                          hi: fmt(r.scaled_net_boot_hi_bps, 1),
                          dsr: fmt(r.deflated_sharpe_probability, 2),
                          status: r.status ?? '--',
                        })}</td>
                      </tr>
                    ))}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
        <div className="flex items-center space-x-1 text-[11px] text-slate-500 pt-2">
          <FlaskConical className="w-3.5 h-3.5" />
          <span>{t('screening.batches.note')}</span>
          <ShieldCheck className="w-3.5 h-3.5 ml-2" />
        </div>
      </Card>
    </div>
  );
};
