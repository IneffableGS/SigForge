import React, { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';

import { useI18n } from '../../i18n';
import { useHoldoutTests } from '../../hooks/useResearchObjects';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { getRememberedAuthor, setRememberedAuthor } from '../../utils/guidedWorkflow';
import {
  buildHoldoutBody,
  canCheckHoldout,
  canProposeHoldout,
  emptyHoldoutDraft,
  type HoldoutDraft,
  type HoldoutSpec,
  type HoldoutTargetItem,
} from '../../utils/holdoutTests';
import { NO_DATA, shortHash } from '../../utils/researchObjects';
import { anyBusy, type RunRecord, type RunResult } from '../../utils/runRecords';
import { ErrorNotice, Facts, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag, type TagTone } from '../ui/Tag';
import { RunRecordList, runRefusalText, type RunActions, type RunViews } from './RunRecordList';

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/holdout-tests/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/holdout-tests/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/holdout-tests/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/holdout-tests/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/holdout-tests/${encodeURIComponent(id)}`),
};

function verdictTone(verdict: unknown): TagTone {
  if (verdict === 'PASS') return 'up';
  if (verdict === 'FAIL') return 'down';
  if (verdict === 'INSUFFICIENT_SAMPLE') return 'warn';
  return 'neutral';
}

const HoldoutSummaryView: React.FC<{ record: RunRecord<HoldoutSpec> }> = ({ record }) => {
  const { t } = useI18n();
  const s = (record.summary ?? {}) as Record<string, unknown>;
  const verdict = typeof s.verdict === 'string' ? s.verdict : null;
  const label =
    verdict === 'PASS'
      ? t('backtests.holdout.status.pass')
      : verdict === 'FAIL'
      ? t('backtests.holdout.status.fail')
      : verdict === 'INSUFFICIENT_SAMPLE'
      ? t('backtests.holdout.status.insufficient')
      : NO_DATA;
  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px]">
      <Tag tone={verdictTone(verdict)}>{label}</Tag>
      <span className="text-ink-3 font-code">
        {record.spec.target_record_id} → {record.spec.symbol ?? record.spec.symbols.slice(0, 3).join(',')} ({record.spec.start}..{record.spec.end})
      </span>
      {typeof s.total_net_pnl === 'number' && (
        <span className={s.total_net_pnl >= 0 ? 'text-up font-semibold' : 'text-down font-semibold'}>
          PnL {s.total_net_pnl >= 0 ? '+' : ''}{s.total_net_pnl.toFixed(2)}
        </span>
      )}
      {typeof s.sharpe_annualized === 'number' && (
        <span className="text-ink-2 font-code">Sharpe {s.sharpe_annualized.toFixed(2)}</span>
      )}
      {typeof s.daily_sharpe === 'number' && (
        <span className="text-ink-2 font-code">Sharpe {s.daily_sharpe.toFixed(2)}</span>
      )}
    </div>
  );
};

const HoldoutResultDetail: React.FC<{ result: RunResult }> = ({ result }) => {
  const { t } = useI18n();
  const s = (result.summary ?? {}) as Record<string, unknown>;
  const rows: [string, React.ReactNode][] = [
    ['Verdict', <Tag key="v" tone={verdictTone(s.verdict)}>{String(s.verdict ?? NO_DATA)}</Tag>],
    ['Sample Count', String(s.sample_count ?? NO_DATA)],
    ...(typeof s.total_net_pnl === 'number' ? [['Net PnL', s.total_net_pnl.toFixed(2)] as [string, React.ReactNode]] : []),
    ...(typeof s.win_rate === 'number' ? [['Win Rate', `${(s.win_rate * 100).toFixed(1)}%`] as [string, React.ReactNode]] : []),
    ...(typeof s.profit_factor === 'number' ? [['Profit Factor', s.profit_factor.toFixed(2)] as [string, React.ReactNode]] : []),
    ...(typeof s.daily_sharpe === 'number' ? [['Daily Sharpe', s.daily_sharpe.toFixed(2)] as [string, React.ReactNode]] : []),
    ...(typeof s.mean_weekly === 'number' ? [['Weekly Mean 1x', `${(s.mean_weekly * 100).toFixed(2)}%`] as [string, React.ReactNode]] : []),
    ...(typeof s.mean_weekly_2x_cost === 'number' ? [['Weekly Mean 2x', `${(s.mean_weekly_2x_cost * 100).toFixed(2)}%`] as [string, React.ReactNode]] : []),
    ...(typeof s.sharpe_annualized === 'number' ? [['Ann. Sharpe', s.sharpe_annualized.toFixed(2)] as [string, React.ReactNode]] : []),
  ];
  return (
    <div className="space-y-3">
      <div className="sf-notice" data-tone="up">
        <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        <span>{t('backtests.holdout.registeredNotice')}</span>
      </div>
      <Facts rows={rows} />
    </div>
  );
};

export const HoldoutTestSection: React.FC<{
  externalOpenSignal?: number;
  externalTargetId?: string | null;
}> = ({ externalOpenSignal = 0, externalTargetId = null }) => {
  const { t } = useI18n();
  const { data: view, error, refresh } = useHoldoutTests();
  const [open, setOpen] = useState(false);
  const targets = view?.form?.targets ?? [];
  const availableSymbols = view?.form?.available_symbols ?? [];
  const [draft, setDraft] = useState<HoldoutDraft>(() => emptyHoldoutDraft(null, getRememberedAuthor()));
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [checked, setChecked] = useState<Record<string, unknown> | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    if (externalOpenSignal > 0 && externalTargetId) {
      setOpen(true);
      const found = targets.find(x => x.record_id === externalTargetId) ?? null;
      if (found) {
        setDraft(emptyHoldoutDraft(found, draft.submitted_by || getRememberedAuthor()));
        setChecked(null);
        setFormError(null);
        setDone(null);
      }
      document.getElementById('holdout-drawer-anchor')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [externalOpenSignal, externalTargetId, targets]);

  useEffect(() => {
    if (!draft.target_record_id && targets.length > 0) {
      setDraft(emptyHoldoutDraft(targets[0], getRememberedAuthor()));
    }
  }, [targets, draft.target_record_id]);

  const running = anyBusy(view);
  useEffect(() => {
    if (running) setOpen(true);
  }, [running]);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  const selectedTarget: HoldoutTargetItem | undefined = targets.find(x => x.record_id === draft.target_record_id);

  const selectTarget = (rid: string) => {
    const found = targets.find(x => x.record_id === rid) ?? null;
    setDraft(emptyHoldoutDraft(found, draft.submitted_by || getRememberedAuthor()));
    setChecked(null);
    setFormError(null);
    setDone(null);
  };

  const set = <K extends keyof HoldoutDraft>(k: K, v: HoldoutDraft[K]) => {
    if (k === 'submitted_by') setRememberedAuthor(String(v));
    setDraft(prev => ({ ...prev, [k]: v }));
    setChecked(null);
    setFormError(null);
    setDone(null);
  };

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setFormError(null);
    setDone(null);
    try {
      const res = await apiFetch('/api/research/holdout-tests', {
        method: 'POST',
        ...jsonBody(buildHoldoutBody(draft, dryRun)),
      });
      if (!res.ok) {
        const ref = readRefusal(res.status, await res.json().catch(() => null));
        setFormError(runRefusalText(t, ref));
        return;
      }
      const body = await res.json();
      if (dryRun) {
        setChecked(body.report as Record<string, unknown>);
      } else {
        setDone(t('backtests.holdout.form.proposed', { id: body.record?.record_id ?? '' }));
        setChecked(null);
        await refresh();
      }
    } catch (e) {
      setFormError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const cleanliness = (checked?.cleanliness as Record<string, unknown> | undefined) ?? undefined;
  const advisory = Array.isArray(cleanliness?.registry_advisory) ? (cleanliness.registry_advisory as { id: string }[]) : [];
  const cov = (checked?.coverage as Record<string, unknown> | undefined) ?? undefined;
  const covText =
    cov?.exec_bars_est != null
      ? `${String(cov.exec_bars_est)} bars (${String(cov.bar_source ?? '1m')})`
      : cov?.bars_1m != null
      ? `${String(cov.bars_1m)} bars`
      : `${String(cov?.weeks ?? '--')} wks`;

  const holdoutViews: RunViews = {
    summary: record => <HoldoutSummaryView record={record as RunRecord<HoldoutSpec>} />,
    result: result => <HoldoutResultDetail result={result} />,
  };

  return (
    <div id="holdout-drawer-anchor">
      <Panel
        title={t('backtests.holdout.title')}
        meta={t('backtests.holdout.meta')}
        badge={<Tag tone="tide">{t('backtests.holdout.ruleBadge')}</Tag>}
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(v => !v)}>
            {open ? t('backtests.holdout.close') : t('backtests.holdout.open')}
          </button>
        }
      >
        {open && (
          <div className="space-y-5">
            {targets.length === 0 ? (
              <p className="text-[13px] text-ink-3 m-0">{t('backtests.holdout.emptyTargets')}</p>
            ) : (
            <div className="border border-line bg-inset/30 p-4 space-y-4">
              <div className="grid gap-3 md:grid-cols-2">
                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.target')}</span>
                  <select className="sf-field" value={draft.target_record_id} onChange={e => selectTarget(e.target.value)}>
                    {targets.map(item => (
                      <option key={item.record_id} value={item.record_id}>
                        {`${item.record_id} · ${item.name ?? item.strategy_id ?? ''} (${item.symbol ?? item.universe ?? ''}, ${item.start ?? ''}..${item.end ?? ''})`}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.name')}</span>
                  <input
                    className="sf-field"
                    value={draft.name}
                    placeholder={t('backtests.holdout.form.namePlaceholder')}
                    onChange={e => set('name', e.target.value)}
                  />
                </label>
              </div>

              {selectedTarget && (
                <p className="text-[12px] font-code text-ink-3 m-0">
                  {t('backtests.holdout.form.explainLock', {
                    start: selectedTarget.start ?? '--',
                    end: selectedTarget.end ?? '--',
                    sha: shortHash(selectedTarget.spec_sha256, 12),
                  })}
                </p>
              )}

              <div className="grid gap-3 md:grid-cols-4">
                {draft.target_kind === 'intraday_spec' && (
                  <label className="block space-y-1 text-[13px]">
                    <span className="text-ink-3">{t('backtests.holdout.form.symbol')}</span>
                    <select className="sf-field" value={draft.symbol} onChange={e => set('symbol', e.target.value)}>
                      <option value="">{t('backtests.holdout.form.sameSymbol', { symbol: selectedTarget?.symbol ?? '--' })}</option>
                      {availableSymbols.map(s => (
                        <option key={s.symbol} value={s.symbol}>
                          {`${s.symbol} (${s.start ?? '--'}..${s.end ?? '--'})`}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.start')}</span>
                  <input className="sf-field" type="date" value={draft.start} onChange={e => set('start', e.target.value)} />
                </label>

                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.end')}</span>
                  <input className="sf-field" type="date" value={draft.end} onChange={e => set('end', e.target.value)} />
                </label>

                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.submittedBy')}</span>
                  <input className="sf-field" value={draft.submitted_by} onChange={e => set('submitted_by', e.target.value)} />
                </label>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.isolation')}</span>
                  <select
                    className="sf-field"
                    value={draft.isolation_mode}
                    onChange={e => set('isolation_mode', e.target.value as 'forward_clean' | 'strict_clean')}
                  >
                    <option value="forward_clean">{t('backtests.holdout.form.modeForward')}</option>
                    <option value="strict_clean">{t('backtests.holdout.form.modeStrict')}</option>
                  </select>
                </label>

                <label className="block space-y-1 text-[13px]">
                  <span className="text-ink-3">{t('backtests.holdout.form.minSample')}</span>
                  <input
                    className="sf-field"
                    type="number"
                    min={1}
                    max={500}
                    value={draft.min_sample}
                    onChange={e => set('min_sample', e.target.value)}
                  />
                </label>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="sf-btn sf-btn-secondary"
                  disabled={busy !== null || !canCheckHoldout(draft)}
                  onClick={() => void send(true)}
                >
                  {busy === 'check' ? t('backtests.holdout.form.checking') : t('backtests.holdout.form.check')}
                </button>
                <button
                  type="button"
                  className="sf-btn sf-btn-action"
                  disabled={busy !== null || !canProposeHoldout(draft)}
                  onClick={() => void send(false)}
                >
                  {busy === 'propose' ? t('backtests.holdout.form.proposing') : t('backtests.holdout.form.propose')}
                </button>
              </div>

              {formError && <ErrorNotice>{formError}</ErrorNotice>}
              {checked && (
                <div className="space-y-1 text-[13px]">
                  <p className="m-0 text-up">
                    {t('backtests.holdout.form.checkedClean', {
                      msg: String(cleanliness?.start ?? '') + '..' + String(cleanliness?.end ?? ''),
                      sha: shortHash(String(checked.spec_sha256 ?? ''), 12),
                      bars: covText,
                    })}
                  </p>
                  {advisory.length > 0 && (
                    <p className="m-0 text-ink-4 text-[12px]">
                      {t('backtests.holdout.form.advisoryNote', { ids: advisory.map(a => a.id).join(', ') })}
                    </p>
                  )}
                </div>
              )}
              {done && <p className="m-0 text-[13px] text-up">{done}</p>}
            </div>
            )}

          <RunRecordList
            view={view}
            error={error}
            describe={r => {
              const sp = r.spec as HoldoutSpec;
              return `${sp.target_record_id} · ${sp.symbol ?? sp.symbols.slice(0, 2).join(',')} · ${sp.start} → ${sp.end}`;
            }}
            actions={actions}
            onChanged={() => void refresh()}
            views={holdoutViews}
            quickApprove
          />
          </div>
        )}
      </Panel>
    </div>
  );
};
