import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { readRefusal, type Refusal } from '../../utils/factorProposals';
import { NO_DATA, isoMinute, num, pct } from '../../utils/researchObjects';
import {
  actionsFor,
  isBusy,
  isRunCode,
  isRunState,
  ownerReady,
  stateTone,
  type RunAction,
  type RunRecord,
  type RunResult,
  type RunSummary,
  type RunView,
} from '../../utils/runRecords';
import { ErrorNotice, Facts } from '../proposals/shared';
import { Tag } from '../ui/Tag';

// The records of one kind of run-once object, with the owner's controls. The kind's own section passes the
// requests (`actions`), so every path and method stays literal at its apiFetch call site.

export interface OwnerBody {
  confirm: string;
  approved_by: string;
  note: string;
}

export interface RunActions {
  approve: (id: string, body: OwnerBody) => Promise<Response>;
  decline: (id: string, body: OwnerBody) => Promise<Response>;
  withdraw: (id: string, body: { by: string; note: string }) => Promise<Response>;
  retry: (id: string, body: OwnerBody) => Promise<Response>;
  detail: (id: string) => Promise<Response>;
  archive?: (id: string, body: { archived: boolean; by: string; note: string }) => Promise<Response>;
  delete?: (id: string) => Promise<Response>;
}

/** A refusal in words: the label of its code when the page has one, then the backend's own wording. */
export function runRefusalText(t: TFunction, r: Refusal): string {
  const label = isRunCode(r.code) ? t(`runs.code.${r.code}` as MessageKey) : (r.code ?? `HTTP ${r.status}`);
  return r.message && r.message !== label ? `${label} (${r.message})` : label;
}

/** What one more run costs, the quarter's budget and the run in progress. */
export const RunCostNotice: React.FC<{ view: RunView<any, any> | null }> = ({ view }) => {
  const { t } = useI18n();
  if (!view) return null;
  const { cost, budget, active_run: active } = view;
  return (
    <div className="space-y-1.5 text-[13px] leading-relaxed text-ink-2">
      <p className="sf-subhead">{t('runs.cost.title')}</p>
      <p>
        {t('runs.cost.body', {
          now: cost.trials_now,
          after: cost.trials_after,
          benchNow: cost.noise_benchmark_now === null ? null : num(cost.noise_benchmark_now, 2),
          benchAfter: cost.noise_benchmark_after === null ? null : num(cost.noise_benchmark_after, 2),
        })}
      </p>
      <p className={budget.exceeded ? 'text-warn' : 'text-ink-3'}>
        {t('runs.cost.budget', { quarter: budget.quarter, used: budget.used, limit: budget.limit })}
        {budget.exceeded ? ` ${t(budget.hard ? 'runs.cost.budgetHard' : 'runs.cost.budgetSoft')}` : ''}
      </p>
      {active && <p className="text-ink-3">{t('runs.cost.active', { id: active.record_id ?? NO_DATA })}</p>}
    </div>
  );
};

export const RunSummaryFacts: React.FC<{ summary: RunSummary; benchmark: number | null }> = ({ summary: s, benchmark }) => {
  const { t } = useI18n();
  const rows: [React.ReactNode, React.ReactNode][] = [
    [t('runs.summary.weeks'), `${s.weeks ?? NO_DATA}${s.weeks_held != null ? ` (${t('runs.summary.weeksHeld', { n: s.weeks_held })})` : ''}`],
    [t('runs.summary.meanWeekly'), pct(s.mean_weekly, 3)],
    [t('runs.summary.sharpe'), num(s.sharpe_annualized, 2)],
    [t('runs.summary.benchmark'), num(benchmark, 2)],
    [t('runs.summary.tStat'), num(s.t_stat, 2)],
    [t('runs.summary.stressed'), pct(s.mean_weekly_2x_cost, 3)],
    [t('runs.summary.pStressed'), num(s.p_positive_2x_cost, 3)],
    [t('runs.summary.maxDrawdown'), s.max_drawdown == null ? NO_DATA : pct(-s.max_drawdown, 1)],
    [t('runs.summary.turnover'), num(s.mean_turnover, 2)],
    [t('runs.summary.funding'), pct(s.mean_funding, 3)],
    [t('runs.summary.cost'), s.mean_cost == null ? NO_DATA : pct(-s.mean_cost, 3)],
    [t('runs.summary.symbols'), num(s.mean_symbols, 1)],
  ];
  if (s.rank_ic_mean != null) {
    rows.push([t('runs.summary.rankIc'), `${num(s.rank_ic_mean, 4)}${s.rank_ic_weeks != null ? ` (${t('runs.summary.rankIcWeeks', { n: s.rank_ic_weeks })})` : ''}`]);
  }
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 gap-x-8 gap-y-2 md:grid-cols-2">
        <Facts rows={rows.slice(0, Math.ceil(rows.length / 2))} />
        <Facts rows={rows.slice(Math.ceil(rows.length / 2))} />
      </div>
      <p className="text-[13px] text-ink-3">{t('runs.summary.exploratory')}</p>
    </div>
  );
};

const PerYear: React.FC<{ result: RunResult }> = ({ result }) => {
  const { t } = useI18n();
  const years = Object.entries(result.per_year ?? {});
  if (years.length === 0) return null;
  return (
    <div className="sf-table-scroll">
      <table className="sf-table">
        <thead>
          <tr>
            <th>{t('runs.perYear.year')}</th>
            <th>{t('runs.perYear.weeks')}</th>
            <th>{t('runs.perYear.mean')}</th>
            <th>{t('runs.perYear.sharpe')}</th>
            <th>{t('runs.perYear.drawdown')}</th>
          </tr>
        </thead>
        <tbody>
          {years.map(([year, y]) => (
            <tr key={year}>
              <td className="font-code">{year}</td>
              <td>{y.weeks ?? NO_DATA}</td>
              <td>{pct(y.mean_weekly, 3)}</td>
              <td>{num(y.sharpe_annualized, 2)}</td>
              <td>{y.max_drawdown == null ? NO_DATA : pct(-y.max_drawdown, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

const OwnerControl: React.FC<{ record: RunRecord<any>; action: RunAction; actions: RunActions; onDone: () => void; onCancel: () => void }> = ({
  record,
  action,
  actions,
  onDone,
  onCancel,
}) => {
  const { t } = useI18n();
  const [typed, setTyped] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = record.record_id;
  const ready = action === 'withdraw' ? true : ownerReady(id, typed, 'owner');

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      const owner: OwnerBody = { confirm: typed.trim(), approved_by: 'owner', note: note.trim() };
      const res =
        action === 'withdraw'
          ? await actions.withdraw(id, { by: 'owner', note: note.trim() })
          : action === 'approve'
          ? await actions.approve(id, owner)
          : action === 'decline'
          ? await actions.decline(id, owner)
          : await actions.retry(id, owner);
      if (!res.ok) {
        setError(t('runs.owner.refused', { what: runRefusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      onDone();
    } catch (exc) {
      setError(t('runs.owner.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-xl space-y-2 rounded border border-line p-3">
      <p className="text-[13px] text-ink-3">{t(`runs.owner.${action}Hint` as MessageKey)}</p>
      {action !== 'withdraw' && (
        <input className="sf-field font-code" aria-label={t('runs.owner.confirmLabel', { id })} placeholder={t('runs.owner.confirmLabel', { id })} value={typed} onChange={e => setTyped(e.target.value)} />
      )}
      {action !== 'retry' && (
        <input className="sf-field" aria-label={t('runs.owner.noteLabel')} placeholder={t('runs.owner.noteLabel')} value={note} onChange={e => setNote(e.target.value)} />
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={!ready || busy} onClick={() => void send()}>
          {busy ? t('runs.owner.working') : t(`runs.owner.${action}` as MessageKey)}
        </button>
        <button type="button" className="sf-btn sf-btn-secondary" disabled={busy} onClick={onCancel}>
          {t('runs.owner.cancel')}
        </button>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}
    </div>
  );
};

/** A kind whose result is not a weekly book (a mining run) brings its own summary and result views. */
export interface RunViews {
  summary?: (record: RunRecord<any>) => React.ReactNode;
  result?: (result: RunResult) => React.ReactNode;
  resultLabel?: { show: string; hide: string };
  nextStep?: (record: RunRecord<any>, benchmark: number | null) => React.ReactNode;
}

const RecordRow: React.FC<{
  record: RunRecord<any>;
  benchmark: number | null;
  describe: (record: RunRecord<any>) => React.ReactNode;
  actions: RunActions;
  onChanged: () => void;
  views?: RunViews;
  quickApprove?: boolean;
  archivable?: boolean;
  collapsible?: boolean;
  expanded?: boolean;
  onToggleExpand?: () => void;
}> = ({
  record,
  benchmark,
  describe,
  actions,
  onChanged,
  views,
  quickApprove = false,
  archivable = false,
  collapsible = false,
  expanded = true,
  onToggleExpand,
}) => {
  const { t } = useI18n();
  const [action, setAction] = useState<RunAction | null>(null);
  const [quickBusy, setQuickBusy] = useState(false);
  const [archiveBusy, setArchiveBusy] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);
  const handleDelete = async () => {
    if (!actions.delete || deleteBusy) return;
    if (typeof window !== 'undefined' && !window.confirm(t('runs.list.deleteConfirm', { id: record.record_id }))) {
      return;
    }
    setDeleteBusy(true);
    setDeleteErr(null);
    try {
      const res = await actions.delete(record.record_id);
      if (!res.ok) {
        const text = await res.text();
        setDeleteErr(t('runs.list.deleteFailed', { error: `${res.status} ${text}`.trim() }));
        return;
      }
      onChanged();
    } catch (e) {
      setDeleteErr(t('runs.list.deleteFailed', { error: e instanceof Error ? e.message : String(e) }));
    } finally {
      setDeleteBusy(false);
    }
  };
  const [quickError, setQuickError] = useState<string | null>(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [resultError, setResultError] = useState<string | null>(null);
  const offered = actionsFor(record.state, !!record.run?.has_result);

  const toggleArchive = async () => {
    if (!actions.archive) return;
    setArchiveBusy(true);
    setQuickError(null);
    try {
      const res = await actions.archive(record.record_id, {
        archived: !record.archived,
        by: 'owner',
        note: '',
      });
      if (!res.ok) {
        setQuickError(t('runs.owner.refused', { what: runRefusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      onChanged();
    } catch (exc) {
      setQuickError(t('runs.owner.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setArchiveBusy(false);
    }
  };

  const runQuickAction = async (kind: 'approve' | 'retry') => {
    setQuickBusy(true);
    setQuickError(null);
    try {
      const owner: OwnerBody = {
        confirm: record.record_id,
        approved_by: 'owner',
        note: '',
      };
      const res = kind === 'approve' ? await actions.approve(record.record_id, owner) : await actions.retry(record.record_id, owner);
      if (!res.ok) {
        setQuickError(t('runs.owner.refused', { what: runRefusalText(t, readRefusal(res.status, await res.json().catch(() => null))) }));
        return;
      }
      onChanged();
    } catch (exc) {
      setQuickError(t('runs.owner.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setQuickBusy(false);
    }
  };

  const toggleResult = async () => {
    if (result) {
      setResult(null);
      return;
    }
    setResultError(null);
    try {
      const res = await actions.detail(record.record_id);
      if (!res.ok) {
        setResultError(`HTTP ${res.status}`);
        return;
      }
      setResult(((await res.json()) as RunRecord<any>).result ?? null);
    } catch (exc) {
      setResultError(String(exc instanceof Error ? exc.message : exc));
    }
  };

  const bodyVisible = !collapsible || expanded;
  const guide = record.state === 'DONE' ? (views?.nextStep?.(record, benchmark) ?? null) : null;

  return (
    <li className="space-y-2 py-3 first:pt-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {collapsible ? (
          <button
            type="button"
            className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1 text-left hover:text-tide transition-colors"
            onClick={onToggleExpand}
            aria-expanded={bodyVisible}
          >
            {bodyVisible ? (
              <ChevronDown className="w-4 h-4 shrink-0 text-ink-3" aria-hidden="true" />
            ) : (
              <ChevronRight className="w-4 h-4 shrink-0 text-ink-3" aria-hidden="true" />
            )}
            <code className="font-code font-semibold text-ink">{record.record_id}</code>
            <span className="min-w-0 truncate text-ink">{record.name}</span>
            <Tag tone={stateTone(record.state)}>{isRunState(record.state) ? t(`runs.state.${record.state}` as MessageKey) : record.state}</Tag>
            {record.archived && <Tag tone="neutral">{t('runs.list.archivedBadge')}</Tag>}
            <span className="text-[11px] font-code text-ink-4">{isoMinute(record.submitted_at)}</span>
          </button>
        ) : (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <code className="font-code font-semibold text-ink">{record.record_id}</code>
            <span className="min-w-0 break-words text-ink">{record.name}</span>
            <Tag tone={stateTone(record.state)}>{isRunState(record.state) ? t(`runs.state.${record.state}` as MessageKey) : record.state}</Tag>
            {record.archived && <Tag tone="neutral">{t('runs.list.archivedBadge')}</Tag>}
          </div>
        )}
        <div className="flex items-center gap-1.5 shrink-0">
          {archivable && actions.archive && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-0.5 px-2 text-[12px]"
              disabled={archiveBusy}
              onClick={e => {
                e.stopPropagation();
                void toggleArchive();
              }}
            >
              {record.archived ? t('runs.list.restore') : t('runs.list.archive')}
            </button>
          )}
          {actions.delete && record.state !== 'QUEUED' && record.state !== 'RUNNING' && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-0.5 px-2 text-[12px] text-[var(--sf-down)]"
              disabled={deleteBusy}
              onClick={e => {
                e.stopPropagation();
                void handleDelete();
              }}
            >
              {deleteBusy ? t('runs.list.deleting') : t('runs.list.delete')}
            </button>
          )}
          {deleteErr && <span className="text-[11px] text-[var(--sf-down)]">{deleteErr}</span>}
        </div>
      </div>
      {bodyVisible && (
        <div className="space-y-2 pl-0">
          <div className="text-[13px] text-ink-2">{describe(record)}</div>
          <p className="m-0 text-[12px] text-ink-4">
            {t('runs.list.submittedAt', { at: isoMinute(record.submitted_at) })}
            {record.decided_at ? ` · ${t('runs.list.decidedAt', { at: isoMinute(record.decided_at) })}` : ''}
            {record.hypothesis_id && (
              <>
                {' · '}
                <a href="#/research/validation" className="text-tide hover:underline">
                  {t('runs.list.hypothesis', { id: record.hypothesis_id })}
                </a>
              </>
            )}
            {` · ${t('runs.list.hash', { sha: record.spec_sha256.slice(0, 12) })}`}
          </p>
          {record.decision_note && <p className="m-0 text-[13px] text-ink-3">{t('runs.list.note', { note: record.decision_note })}</p>}
          {isBusy(record.state) && <p className="m-0 text-[13px] text-ink-3">{t('runs.list.running')}</p>}
          {record.state === 'FAILED' && (
            <div className="space-y-1">
              <ErrorNotice>{t('runs.list.failed', { error: record.run?.error ?? NO_DATA })}</ErrorNotice>
              {!record.run?.has_result && <p className="m-0 text-[13px] text-ink-3">{t('runs.list.failedNoResult')}</p>}
              {record.log_tail && record.log_tail.length > 0 && (
                <details>
                  <summary className="cursor-pointer text-[13px] text-ink-3">{t('runs.list.log')}</summary>
                  <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-all font-code text-[12px] text-ink-3">{record.log_tail.join('\n')}</pre>
                </details>
              )}
            </div>
          )}
          {record.state === 'DONE' && (
            <div className="space-y-2">
              {record.summary && (views?.summary ? views.summary(record) : <RunSummaryFacts summary={record.summary} benchmark={benchmark} />)}
              <div className="flex flex-wrap items-center gap-2">
                {record.summary && (
                  <button type="button" className="sf-btn sf-btn-secondary" onClick={() => void toggleResult()}>
                    {result ? (views?.resultLabel?.hide ?? t('runs.list.resultHide')) : (views?.resultLabel?.show ?? t('runs.list.result'))}
                  </button>
                )}
                {React.isValidElement(guide)
                  ? React.cloneElement(guide as React.ReactElement<{ inline?: boolean }>, { inline: true })
                  : guide}
              </div>
              {resultError && <ErrorNotice>{t('runs.list.resultFailed', { error: resultError })}</ErrorNotice>}
              {result && (views?.result ? views.result(result) : <PerYear result={result} />)}
            </div>
          )}
          {offered.length > 0 && action === null && (
            <div className="space-y-2">
              <div className="flex flex-wrap gap-2">
                {offered.map(a => {
                  const direct = quickApprove && (a === 'approve' || a === 'retry');
                  return (
                    <button
                      key={a}
                      type="button"
                      disabled={quickBusy}
                      className={`sf-btn ${a === 'approve' || a === 'retry' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                      onClick={() => (direct ? void runQuickAction(a) : setAction(a))}
                    >
                      {direct && quickBusy ? t('runs.owner.working') : t(`runs.owner.${a}` as MessageKey)}
                    </button>
                  );
                })}
              </div>
              {quickError && <ErrorNotice>{quickError}</ErrorNotice>}
            </div>
          )}
          {action !== null && (
            <OwnerControl
              record={record}
              action={action}
              actions={actions}
              onCancel={() => setAction(null)}
              onDone={() => {
                setAction(null);
                onChanged();
              }}
            />
          )}
        </div>
      )}
    </li>
  );
};

export const RunRecordList: React.FC<{
  view: RunView<any, any> | null;
  error: string | null;
  describe: (record: RunRecord<any>) => React.ReactNode;
  actions: RunActions;
  onChanged: () => void;
  views?: RunViews;
  quickApprove?: boolean;
  archivable?: boolean;
  collapsible?: boolean;
  /** Place「全部展开」outside the list. Called with null when the control is not available. */
  onExpandAll?: (api: { allExpanded: boolean; toggle: () => void } | null) => void;
}> = ({ view, error, describe, actions, onChanged, views, quickApprove = false, archivable = false, collapsible = false, onExpandAll }) => {
  const { t } = useI18n();
  const [showArchived, setShowArchived] = useState(false);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set());
  const records = view?.records ?? [];
  const archivedCount = archivable ? records.filter(r => r.archived).length : 0;
  const visible = archivable && !showArchived ? records.filter(r => !r.archived) : records;
  const visibleKey = visible.map(r => r.record_id).join('\0');
  const allExpanded = collapsible && visible.length > 0 && visible.every(r => expandedIds.has(r.record_id));
  const toggleAll = useCallback(() => {
    const ids = visibleKey ? visibleKey.split('\0') : [];
    setExpandedIds(prev => (ids.length > 0 && ids.every(id => prev.has(id)) ? new Set() : new Set(ids)));
  }, [visibleKey]);
  useEffect(() => {
    if (!onExpandAll) return;
    if (!collapsible || visible.length === 0) {
      onExpandAll(null);
      return;
    }
    onExpandAll({ allExpanded, toggle: toggleAll });
  }, [onExpandAll, collapsible, visible.length, allExpanded, toggleAll]);
  const unreadable = error ?? view?.detail ?? null;
  if (unreadable) return <ErrorNotice>{t('runs.list.unreadable', { detail: unreadable })}</ErrorNotice>;
  if (!view) return <p className="sf-empty">{NO_DATA}</p>;
  if (view.records.length === 0) return <p className="sf-empty">{t('runs.list.empty')}</p>;
  const toggleOne = (id: string) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };
  const showInlineExpand = collapsible && visible.length > 0 && !onExpandAll;
  return (
    <div className="space-y-2">
      {((archivable && archivedCount > 0) || showInlineExpand) && (
        <div className="flex flex-wrap justify-end gap-2">
          {showInlineExpand && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
              onClick={toggleAll}
            >
              {allExpanded ? t('runs.list.collapseAll') : t('runs.list.expandAll')}
            </button>
          )}
          {archivable && archivedCount > 0 && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
              onClick={() => setShowArchived(v => !v)}
            >
              {showArchived ? t('runs.list.hideArchived') : t('runs.list.showArchived', { n: archivedCount })}
            </button>
          )}
        </div>
      )}
      {visible.length === 0 ? (
        <p className="sf-empty">{t('runs.list.allArchivedHint', { n: archivedCount })}</p>
      ) : (
        <ul className="sf-rows m-0 list-none p-0">
          {visible.map(record => (
            <RecordRow
              key={record.record_id}
              record={record}
              benchmark={view.cost.noise_benchmark_now}
              describe={describe}
              actions={actions}
              onChanged={onChanged}
              views={views}
              quickApprove={quickApprove}
              archivable={archivable}
              collapsible={collapsible}
              expanded={expandedIds.has(record.record_id)}
              onToggleExpand={() => toggleOne(record.record_id)}
            />
          ))}
        </ul>
      )}
    </div>
  );
};
