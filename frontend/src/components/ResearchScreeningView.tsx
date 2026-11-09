import React, { useCallback, useEffect, useState } from 'react';

import { apiFetch } from '../utils/api';
import { fmt } from '../utils/experimental';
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
import { Panel } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

const LEVEL_TAG: Record<'ok' | 'warn' | 'bad' | 'missing', TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };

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
    <div className="sf-notice space-y-2" data-tone="warn">
      <div>
        {action === 'preregister'
          ? t('screening.decision.preregisterBody', { id: candidate.candidate_id })
          : t('screening.decision.declineBody', { id: candidate.candidate_id })}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
        <input className="sf-field" placeholder={t('screening.decision.typeToConfirm', { id: candidate.candidate_id })} value={typed} onChange={(e) => setTyped(e.target.value)} />
        <input className="sf-field" placeholder={t('screening.decision.approver')} value={approver} onChange={(e) => setApprover(e.target.value)} />
        <input className="sf-field" placeholder={t('screening.decision.note')} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button className="sf-btn sf-btn-action" disabled={!ready} onClick={submit}>
          {busy ? t('screening.decision.submitting') : action === 'preregister' ? t('screening.decision.confirmPreregister') : t('screening.decision.confirmDecline')}
        </button>
        <button className="sf-btn sf-btn-secondary" onClick={onCancel}>
          {t('screening.decision.cancel')}
        </button>
        {error && <span className="text-down break-all">{error}</span>}
      </div>
    </div>
  );
};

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
      <div className="sf-notice" data-tone="down">
        <span className="break-all">{error}</span>
      </div>
    );
  }
  if (!data) return <div className="sf-empty">{t('screening.loading')}</div>;

  return (
    <div className="space-y-6">
      <section className="sf-panel">
        <Readout>
          <ReadoutItem
            lead
            tone={data.certified_candidates > 0 ? undefined : 'muted'}
            label={t('screening.certified.title')}
            value={data.certified_candidates}
            note={t('screening.certified.tests', { n: data.confirmatory_tests })}
          />
          <ReadoutItem
            label={t('screening.tradingPool.title')}
            value={data.index.status === 'OK' ? data.index.members.length : '--'}
            tone={data.index.status === 'OK' ? undefined : 'muted'}
            note={
              data.index.status === 'OK'
                ? t('screening.tradingPool.ok', { month: data.index.month, members: data.index.members.length, core: data.index.core.length })
                : t('screening.tradingPool.unavailable', { detail: data.index.detail ?? '--' })
            }
          />
          <ReadoutItem
            label={t('screening.researchPool.title')}
            value={data.research_universe.status === 'OK' ? (data.research_universe.members?.length ?? '--') : '--'}
            tone={data.research_universe.status === 'OK' ? undefined : 'muted'}
            note={
              <>
                <span className="block">
                  {data.research_universe.status === 'OK'
                    ? `${t('screening.researchPool.ok', { month: data.research_universe.month, members: data.research_universe.members?.length ?? 0, planned: data.research_universe.planned_size })}${data.research_universe.flags?.length ? t('screening.researchPool.flags', { flags: data.research_universe.flags.join(', ') }) : ''}`
                    : data.research_universe.status === 'NOT_BUILT'
                      ? t('screening.researchPool.notBuilt', { decision: data.research_universe.decision, planned: data.research_universe.planned_size })
                      : t('screening.researchPool.unavailable', { detail: data.research_universe.detail ?? '--' })}
                </span>
                {data.research_universe.status === 'OK' && (
                  <button className="sf-btn sf-btn-quiet sf-btn-sm -ml-3" onClick={() => setShowResearchMembers(!showResearchMembers)}>
                    {showResearchMembers ? t('screening.researchPool.hideMembers') : t('screening.researchPool.showMembers')}
                  </button>
                )}
              </>
            }
          />
          <ReadoutItem
            label={t('screening.weeklyCard.title')}
            value={<span className="text-[13px] font-normal leading-snug">{weeklyOutcomeText(data.weekly_discovery)}</span>}
            note={t('screening.weeklyCard.note')}
          />
        </Readout>
      </section>

      <Panel title={t('screening.indexMembers')}>
        <ol className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-[13px] tabular-nums">
          {data.index.members.map((s, i) => (
            <li key={s} className={i < data.index.core.length ? 'font-semibold text-ink' : 'text-ink-3'}>
              {i + 1}. {s}
            </li>
          ))}
          {!data.index.members.length && <li className="text-ink-3">--</li>}
        </ol>
      </Panel>

      {showResearchMembers && data.research_universe.status === 'OK' && (
        <Panel title={t('screening.researchPool.membersTitle', { month: data.research_universe.month, core: data.research_universe.core?.length ?? 0 })}>
          <ol className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-[13px] tabular-nums">
            {(data.research_universe.members ?? []).map((s, i) => (
              <li key={s} className={i < (data.research_universe.core?.length ?? 0) ? 'font-semibold text-ink' : 'text-ink-3'}>
                {i + 1}. {s}
              </li>
            ))}
          </ol>
        </Panel>
      )}

      <Panel className="min-w-0" title={t('screening.candidates.title')} meta={t('screening.candidates.rule', { rule: data.candidate_rule ?? '--' })}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('screening.candidates.col.candidate')}</th>
                <th>{t('screening.candidates.col.status')}</th>
                <th>{t('screening.candidates.col.direction')}</th>
                <th className="num">{t('screening.candidates.col.periods')}</th>
                <th className="num">{t('screening.candidates.col.netRange')}</th>
                <th className="num">{t('screening.candidates.col.dsr')}</th>
                <th className="num">{t('screening.candidates.col.legLiquidity')}</th>
                <th>{t('screening.candidates.col.action')}</th>
              </tr>
            </thead>
            <tbody>
              {(data.candidates ?? []).map((c) => (
                <React.Fragment key={c.candidate_id}>
                  <tr>
                    <td>
                      <span className="text-ink">{c.candidate_id}</span>
                      <div className="text-[12px] text-ink-4">{t('screening.candidates.meta', { factor: c.factor ?? '--', panel: c.panel ?? '--', first: c.first_batch ?? '--', screens: c.screens })}</div>
                    </td>
                    <td>
                      <Tag tone={LEVEL_TAG[candidateTone(c.status)]}>{candidateStatusLabel(c.status)}</Tag>
                    </td>
                    <td>{c.direction ?? '--'}</td>
                    <td className="num">{c.latest?.n_periods ?? '--'}</td>
                    <td className="num">{`[${fmt(c.latest?.scaled_net_boot_lo_bps, 1)}, ${fmt(c.latest?.scaled_net_boot_hi_bps, 1)}]`}</td>
                    <td className="num">{fmt(c.latest?.deflated_sharpe_probability, 2)}</td>
                    <td className="num">{typeof c.latest?.leg_liquidity_usdt === 'number' ? `${(c.latest.leg_liquidity_usdt / 1e6).toFixed(1)}M` : '--'}</td>
                    <td>
                      {c.status === 'PENDING_PREREGISTRATION' ? (
                        <span className="flex gap-2">
                          <button className="sf-btn sf-btn-action sf-btn-sm" onClick={() => setDeciding({ id: c.candidate_id, action: 'preregister' })}>
                            {t('screening.candidates.approve')}
                          </button>
                          <button className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => setDeciding({ id: c.candidate_id, action: 'decline' })}>
                            {t('screening.candidates.decline')}
                          </button>
                        </span>
                      ) : (
                        <span className="text-ink-4">{c.unit_id ? `${c.unit_id}, ` : ''}{c.decided_by ? `${c.decided_by} ${c.decided_at?.slice(0, 10) ?? ''}` : '--'}</span>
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
                  <td colSpan={8} className="text-ink-3">
                    {t('screening.candidates.empty')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {!!(data.preregistrations ?? []).length && (
          <div className="break-words pt-3 text-[12px] text-ink-3">
            {t('screening.candidates.preregistered', {
              list: (data.preregistrations ?? [])
                .map((u) => t('screening.candidates.preregisteredItem', { unit: u.unit_id, start: u.forward_start?.slice(0, 10) ?? '--', by: u.approved_by ?? '--' }))
                .join('; '),
            })}
          </div>
        )}
      </Panel>

      <Panel className="min-w-0" title={t('screening.units.title', { at: data.units_checked_utc?.slice(0, 16).replace('T', ' ') ?? '--' })}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('screening.units.col.unit')}</th>
                <th>{t('screening.units.col.status')}</th>
                <th>{t('screening.units.col.progress')}</th>
                <th>{t('screening.units.col.projected')}</th>
                <th>{t('screening.units.col.verdict')}</th>
              </tr>
            </thead>
            <tbody>
              {data.units.map((u) => {
                const p = unitProgress(u);
                return (
                  <tr key={u.unit_id}>
                    <td className="text-ink">{u.unit_id}</td>
                    <td>
                      <Tag tone={LEVEL_TAG[unitTone(u)]}>{unitStateLabel(u.state)}</Tag>
                    </td>
                    <td>
                      {p === null ? (
                        '--'
                      ) : (
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-32 overflow-hidden rounded bg-inset">
                            <div className="h-1.5 w-full origin-left bg-ink-3" style={{ transform: `scaleX(${p.toFixed(3)})` }} />
                          </div>
                          <span>{`${u.progress}/${u.required}`}</span>
                        </div>
                      )}
                    </td>
                    <td>{u.projected_completion ?? '--'}</td>
                    <td>{u.verdict ?? (u.amendment ? t('screening.units.withdrawn', { amendment: u.amendment }) : '--')}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel className="min-w-0" title={t('screening.batches.title')} meta={t('screening.batches.note')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('screening.batches.col.batch')}</th>
                <th>{t('screening.batches.col.time')}</th>
                <th className="num">{t('screening.batches.col.trials')}</th>
                <th className="num">{t('screening.batches.col.candidates')}</th>
                <th>{t('screening.batches.col.best')}</th>
              </tr>
            </thead>
            <tbody>
              {data.discovery.map((b) => {
                const best = bestScreenResult(b.results);
                const key = b.file;
                return (
                  <React.Fragment key={key}>
                    <tr className="cursor-pointer hover:bg-hover" onClick={() => setOpenBatch(openBatch === key ? null : key)}>
                      <td className="text-ink">{b.batch_id ?? b.file}</td>
                      <td>{b.generated_at?.slice(0, 10) ?? '--'}</td>
                      <td className="num">{b.number_of_trials ?? '--'}</td>
                      <td className="num">{b.results.length}</td>
                      <td>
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
                        <tr key={`${key}-${r.factor}-${r.direction}`} className="bg-inset text-ink-3">
                          <td className="pl-4">{r.factor}</td>
                          <td>{r.direction ?? '--'}</td>
                          <td className="num">{t('screening.batches.periods', { n: r.n_periods ?? '--' })}</td>
                          <td className="num">IC {fmt(r.rank_ic_mean, 3)}</td>
                          <td>{t('screening.batches.row', {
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
        </div>
      </Panel>
    </div>
  );
};
