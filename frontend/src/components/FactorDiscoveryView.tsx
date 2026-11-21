import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useExplorationLedger, useFactorCatalog, useFactorProposals } from '../hooks/useResearchObjects';
import { useScreening } from '../hooks/useScreening';
import { apiFetch } from '../utils/api';
import { fmt } from '../utils/experimental';
import {
  clearGuidedWorkflow,
  getRememberedAuthor,
  loadGuidedWorkflow,
  subscribeGuidedWorkflow,
  type GuidedWorkflowState,
} from '../utils/guidedWorkflow';
import { latestNoise, ledgerCategory, ledgerPoints, monthDay, passedCount, screenedInQuarter, type LedgerCategory } from '../utils/factorViews';
import { NO_DATA, factorHref, isoDay, num, shortHash, type LedgerBatch } from '../utils/researchObjects';
import {
  bestScreenResult,
  candidateStatusLabel,
  candidateTone,
  decisionReady,
  weeklyOutcomeText,
  type DiscoveryCandidate,
} from '../utils/screening';
import { CHART } from '../theme/chartPalette';
import { FactorProposalSection } from './FactorProposalSection';
import { GuidedWorkflowBanner } from './proposals/GuidedWorkflowBanner';
import type { ProposalPrefill } from './proposals/ProposalForm';
import { MiningSection } from './runs/MiningSection';
import { LineChart } from './market/charts';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

// Factor discovery (#/research/discovery): how factors are screened. The iteration trajectory
// (GET /api/research/exploration-ledger), the screening batches and the candidates (GET /api/research/screening).
// Exploratory screens are not evidence. The only writes are the owner's decisions on a candidate pending
// preregistration (API key, the typed candidate id and the approver); a missing value is "--".

const LEVEL_TAG: Record<'ok' | 'warn' | 'bad' | 'missing', TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };
const KIND_KEYS = ['discovery', 'mining', 'unit', 'strategy'];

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

const Notice: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="sf-notice" data-tone="down" role="alert">
    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
    <span className="break-all min-w-0">{children}</span>
  </div>
);

const Trajectory: React.FC<{ batches: LedgerBatch[]; samplePeriods: number | null; total: number }> = ({ batches, samplePeriods, total }) => {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const [category, setCategory] = useState<'all' | LedgerCategory>('all');

  const counts = useMemo(() => {
    const c: Record<LedgerCategory, number> = { discovery: 0, mining: 0, strategy: 0, unit: 0 };
    for (const b of batches) c[ledgerCategory(b)] += 1;
    return c;
  }, [batches]);

  const filtered = useMemo(
    () => (category === 'all' ? batches : batches.filter(b => ledgerCategory(b) === category)),
    [batches, category],
  );

  const cumulativePoints = ledgerPoints(batches, b => b.cumulative);
  const noisePoints = ledgerPoints(batches, b => b.noise_benchmark_sharpe);
  const noise = latestNoise(batches);
  const dayOf = (idx: number) => monthDay(batches[Math.round(idx) - 1]?.first_day);

  return (
    <Panel
      title={t('discovery.trajectory.title')}
      meta={t('discovery.trajectory.meta')}
      badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
      actions={
        <button type="button" className="sf-btn sf-btn-secondary" aria-expanded={expanded} onClick={() => setExpanded(v => !v)}>
          {expanded ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
          <span>{expanded ? t('discovery.trajectory.hideDetails') : t('discovery.trajectory.showDetails')}</span>
        </button>
      }
    >
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded border border-border-1 bg-inset px-3 py-2">
            <div className="text-[12px] text-ink-4">{t('discovery.trajectory.kpiTrials')}</div>
            <div className="font-code text-[18px] font-semibold text-ink tabular-nums">{total}</div>
          </div>
          <div className="rounded border border-border-1 bg-inset px-3 py-2">
            <div className="text-[12px] text-ink-4">{t('discovery.trajectory.kpiBatches')}</div>
            <div className="font-code text-[18px] font-semibold text-ink tabular-nums">{batches.length}</div>
          </div>
          <div className="rounded border border-border-1 bg-inset px-3 py-2">
            <div className="text-[12px] text-ink-4">{t('discovery.trajectory.kpiNoise')}</div>
            <div className="font-code text-[18px] font-semibold text-ink tabular-nums">{noise !== null ? noise.toFixed(2) : NO_DATA}</div>
          </div>
          <div className="rounded border border-border-1 bg-inset px-3 py-2">
            <div className="text-[12px] text-ink-4">{t('discovery.trajectory.kpiSample')}</div>
            <div className="font-code text-[18px] font-semibold text-ink tabular-nums">{samplePeriods ?? NO_DATA}</div>
          </div>
        </div>
        {batches.length > 0 && (
          <p className="m-0 text-[13px] text-ink-3">
            {noise !== null && samplePeriods !== null
              ? t('discovery.trajectory.caption', { trials: total, periods: samplePeriods, value: noise.toFixed(2) })
              : t('discovery.trajectory.captionNoSample', { trials: total })}
          </p>
        )}
        {expanded && (
          <div className="space-y-4 border-t border-line pt-4">
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ['all', t('discovery.trajectory.filterAll', { n: batches.length })],
                  ['discovery', t('discovery.trajectory.filterDiscovery', { n: counts.discovery })],
                  ['mining', t('discovery.trajectory.filterMining', { n: counts.mining })],
                  ['strategy', t('discovery.trajectory.filterStrategy', { n: counts.strategy })],
                  ['unit', t('discovery.trajectory.filterUnit', { n: counts.unit })],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`sf-btn sf-btn-sm ${category === key ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                  onClick={() => setCategory(key)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
              <div className="sf-table-scroll min-w-0 max-h-96 overflow-y-auto">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('discovery.trajectory.col.day')}</th>
                      <th>{t('discovery.trajectory.col.batch')}</th>
                      <th>{t('discovery.trajectory.col.kind')}</th>
                      <th>{t('discovery.trajectory.col.spec')}</th>
                      <th className="num">{t('discovery.trajectory.col.trials')}</th>
                      <th className="num">{t('discovery.trajectory.col.cumulative')}</th>
                      <th className="num">{t('discovery.trajectory.col.noise')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map(b => {
                      const cat = ledgerCategory(b);
                      return (
                        <tr key={b.unit_id}>
                          <td>{monthDay(b.first_day)}</td>
                          <td className="text-ink">{b.unit_id}</td>
                          <td className="text-ink-3">{KIND_KEYS.includes(cat) ? t(`discovery.trajectory.kind.${cat}` as MessageKey) : b.kind}</td>
                          <td className="text-ink-4">{shortHash(b.spec_sha256, 8)}</td>
                          <td className="num">{b.trials}</td>
                          <td className="num">{b.cumulative}</td>
                          <td className="num">{num(b.noise_benchmark_sharpe, 2)}</td>
                        </tr>
                      );
                    })}
                    {!filtered.length && (
                      <tr>
                        <td colSpan={7} className="text-ink-3">
                          {t('discovery.trajectory.empty')}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              <div className="min-w-0 space-y-4">
                <div className="space-y-2">
                  <p className="sf-subhead">{t('discovery.trajectory.cumulativeChart')}</p>
                  <LineChart
                    series={[{ key: 'cumulative', label: t('discovery.trajectory.cumulativeChart'), color: CHART.ma50, points: cumulativePoints }]}
                    height={180}
                    yFormat={v => v.toFixed(0)}
                    xFormat={dayOf}
                    ariaLabel={t('discovery.trajectory.cumulativeAria')}
                  />
                </div>
                {noisePoints.length > 0 ? (
                  <div className="space-y-2">
                    <p className="sf-subhead">{t('discovery.trajectory.noiseChart')}</p>
                    <LineChart
                      series={[{ key: 'noise', label: t('discovery.trajectory.noiseChart'), color: CHART.ma20, points: noisePoints }]}
                      height={160}
                      yFormat={v => v.toFixed(1)}
                      xFormat={dayOf}
                      ariaLabel={t('discovery.trajectory.noiseAria')}
                    />
                  </div>
                ) : (
                  batches.length > 0 && <p className="text-[13px] text-ink-3">{t('discovery.trajectory.noNoise')}</p>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
};

export const FactorDiscoveryView: React.FC = () => {
  const { t } = useI18n();
  const ledger = useExplorationLedger();
  const catalog = useFactorCatalog();
  const proposals = useFactorProposals();
  const screening = useScreening();
  const [openBatch, setOpenBatch] = useState<string | null>(null);
  const [deciding, setDeciding] = useState<{ id: string; action: Action } | null>(null);
  const [guided, setGuided] = useState<GuidedWorkflowState | null>(loadGuidedWorkflow);
  useEffect(() => subscribeGuidedWorkflow(setGuided), []);
  const prefillFromGuided = (g: GuidedWorkflowState | null): ProposalPrefill | null => {
    if (!g || g.target !== 'factor_proposal') return null;
    const p = g.prefill ?? {};
    return {
      expression: typeof p.expression === 'string' ? p.expression : 'cs_zscore(ret_7d)',
      direction: p.direction === 'short' ? 'short' : 'long',
      rationale: typeof p.rationale === 'string' ? p.rationale : g.statement,
      hypothesisId: g.hypothesisId ?? '',
      submittedBy: getRememberedAuthor(),
      nonce: Date.now(),
    };
  };
  const [proposalPrefill, setProposalPrefill] = useState<ProposalPrefill | null>(() => prefillFromGuided(loadGuidedWorkflow()));
  useEffect(() => {
    const next = prefillFromGuided(guided);
    if (next) setProposalPrefill(next);
  }, [guided]);

  const l = ledger.data;
  const entries = catalog.data?.entries ?? null;
  const entryIds = new Set((entries ?? []).map(e => e.id));
  const existingEntryIds = useMemo(() => {
    const ids = new Set<string>();
    for (const e of entries ?? []) ids.add(e.id);
    for (const p of proposals.data?.proposals ?? []) ids.add(p.entry.id);
    return ids;
  }, [entries, proposals.data?.proposals]);
  const existingFactorIds = useMemo(() => {
    const ids = new Set<string>();
    for (const e of entries ?? []) ids.add(e.factor);
    for (const p of proposals.data?.proposals ?? []) ids.add(p.entry.factor);
    return ids;
  }, [entries, proposals.data?.proposals]);
  const data = screening.data;
  const candidates = data?.candidates ?? [];
  const pending = data ? candidates.filter(c => c.status === 'PENDING_PREREGISTRATION').length : null;
  const screened = entries && l ? screenedInQuarter(entries, l.quarter) : null;
  const pendingProposals = proposals.data ? proposals.data.pending : null;
  const loading = ledger.loading || catalog.loading || screening.loading || proposals.loading;
  const refreshAll = () => {
    void ledger.refresh();
    void catalog.refresh();
    void proposals.refresh();
    void screening.refresh();
  };
  const errors: [string, string][] = [];
  if (ledger.error) errors.push([t('discovery.what.ledger'), ledger.error]);
  if (screening.error) errors.push([t('discovery.what.screening'), screening.error]);
  if (catalog.error) errors.push([t('discovery.what.catalog'), catalog.error]);

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('discovery.title')}
        actions={
          <button type="button" onClick={refreshAll} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        }
      >
        {errors.map(([what, error]) => (
          <Notice key={what}>{t('discovery.errorLine', { what, error })}</Notice>
        ))}
        <Readout label={t('discovery.title')}>
          <ReadoutItem
            lead
            label={t('discovery.rail.trials')}
            value={l ? l.total : NO_DATA}
            tone={l ? undefined : 'muted'}
            note={l ? t('discovery.rail.trialsNote', { n: l.batches.length }) : undefined}
          />
          <ReadoutItem
            label={t('discovery.rail.screened')}
            value={screened !== null && entries ? `${screened} / ${entries.length}` : NO_DATA}
            tone={screened !== null ? undefined : 'muted'}
            note={l ? t('discovery.rail.screenedNote', { quarter: l.quarter }) : undefined}
          />
          <ReadoutItem
            label={t('discovery.rail.passed')}
            value={entries ? passedCount(entries) : NO_DATA}
            tone={entries ? undefined : 'muted'}
          />
          <ReadoutItem
            label={t('discovery.rail.pending')}
            value={pending ?? NO_DATA}
            tone={pending ? 'warn' : pending === 0 ? undefined : 'muted'}
            note={t('discovery.rail.pendingNote')}
          />
          <ReadoutItem
            label={t('discovery.rail.proposals')}
            value={pendingProposals ?? NO_DATA}
            tone={pendingProposals ? 'warn' : pendingProposals === 0 ? undefined : 'muted'}
            note={t('discovery.rail.proposalsNote')}
          />
          <ReadoutItem
            label={t('discovery.rail.next')}
            value={l?.next_full_screen ?? NO_DATA}
            tone={l ? undefined : 'muted'}
            note={t('discovery.rail.nextNote')}
          />
        </Readout>
      </ScreenHead>

      {l && <Trajectory batches={l.batches} samplePeriods={l.noise_benchmark.sample_periods} total={l.total} />}

      {data && (
        <Panel
          className="min-w-0"
          title={t('discovery.batches.title')}
          meta={t('discovery.batches.meta')}
          badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        >
          <p className="pb-3 text-[13px] text-ink-3">{weeklyOutcomeText(data.weekly_discovery)}</p>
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
                        <td>{b.generated_at ? isoDay(b.generated_at) : NO_DATA}</td>
                        <td className="num">{b.number_of_trials ?? NO_DATA}</td>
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
                            : NO_DATA}
                        </td>
                      </tr>
                      {openBatch === key &&
                        b.results.map((r) => (
                          <tr key={`${key}-${r.factor}-${r.direction}`} className="bg-inset text-ink-3">
                            <td className="pl-4">
                              {r.library_entry && entryIds.has(r.library_entry) ? <Go to={factorHref(r.library_entry)} arrow={false}>{r.library_entry}</Go> : r.factor}
                            </td>
                            <td>{r.direction ?? NO_DATA}</td>
                            <td className="num">{t('screening.batches.periods', { n: r.n_periods ?? '--' })}</td>
                            <td className="num">IC {fmt(r.rank_ic_mean, 3)}</td>
                            <td>
                              {t('screening.batches.row', {
                                net: fmt(r.net_turnover_scaled_bps, 1),
                                lo: fmt(r.scaled_net_boot_lo_bps, 1),
                                hi: fmt(r.scaled_net_boot_hi_bps, 1),
                                dsr: fmt(r.deflated_sharpe_probability, 2),
                                status: r.status ?? '--',
                              })}
                            </td>
                          </tr>
                        ))}
                    </React.Fragment>
                  );
                })}
                {!data.discovery.length && (
                  <tr>
                    <td colSpan={5} className="text-ink-3">
                      {t('discovery.batches.empty')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {data && (
        <Panel className="min-w-0" title={t('screening.candidates.title')} meta={t('screening.candidates.ruleText')}>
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
                {candidates.map((c) => (
                  <React.Fragment key={c.candidate_id}>
                    <tr>
                      <td>
                        {entryIds.has(c.candidate_id) ? <Go to={factorHref(c.candidate_id)} arrow={false}>{c.candidate_id}</Go> : <span className="text-ink">{c.candidate_id}</span>}
                        <div className="text-[13px] text-ink-4">{t('screening.candidates.meta', { factor: c.factor ?? '--', panel: c.panel ?? '--', first: c.first_batch ?? '--', screens: c.screens })}</div>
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
                              void screening.refresh();
                              void catalog.refresh();
                            }}
                          />
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
                {!candidates.length && (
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
            <div className="break-words pt-3 text-[13px] text-ink-3">
              {t('screening.candidates.preregistered', {
                list: (data.preregistrations ?? [])
                  .map((u) => t('screening.candidates.preregisteredItem', { unit: u.unit_id, start: u.forward_start?.slice(0, 10) ?? '--', by: u.approved_by ?? '--' }))
                  .join('; '),
              })}
            </div>
          )}
        </Panel>
      )}

      <GuidedWorkflowBanner
        state={guided}
        expectedTargets={['factor_proposal']}
        onClear={() => clearGuidedWorkflow()}
      />

      <FactorProposalSection
        proposals={proposals}
        prefill={proposalPrefill}
        existingEntryIds={existingEntryIds}
        existingFactorIds={existingFactorIds}
        onLibraryChanged={() => {
          void catalog.refresh();
        }}
      />

      <MiningSection
        proposals={proposals.data}
        onUseExpression={(expression, direction, rationale) => {
          setProposalPrefill({ expression, direction, rationale, nonce: Date.now() });
          document.getElementById('factor-proposal-form')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }}
      />
    </div>
  );
};
