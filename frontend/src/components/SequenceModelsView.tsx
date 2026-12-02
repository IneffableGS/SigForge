import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useDeepSequenceRuns, useHypothesisRecords } from '../hooks/useResearchObjects';
import { CHART } from '../theme/chartPalette';
import { apiFetch } from '../utils/api';
import {
  buildDeepSequenceBody,
  canCheckSequence,
  canProposeSequence,
  emptyDeepSequenceDraft,
  type DeepSequenceDraft,
  type DeepSequenceFold,
  type DeepSequenceSpec,
  type DeepSequenceSummary,
  type SequenceArch,
} from '../utils/deepSequenceModels';
import { readRefusal } from '../utils/factorProposals';
import { jumpGuidedWorkflow } from '../utils/guidedWorkflow';
import { openHypotheses } from '../utils/hypothesisRecords';
import { NO_DATA, num } from '../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord, type RunResult } from '../utils/runRecords';
import { Legend, LineChart, type LineSeries } from './market/charts';
import { ErrorNotice, Facts, jsonBody } from './proposals/shared';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions, type RunViews } from './runs/RunRecordList';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { StageLine } from './ui/StageLine';
import { Tag } from './ui/Tag';

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/deep-sequences/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/deep-sequences/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/deep-sequences/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/deep-sequences/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/deep-sequences/${encodeURIComponent(id)}`),
};

function injectSignalToBacktest(record: RunRecord<DeepSequenceSpec>) {
  const sp = record.spec;
  const sum = (record.summary ?? {}) as DeepSequenceSummary;
  const ic = typeof sum.rank_ic === 'number' ? sum.rank_ic.toFixed(3) : '--';
  jumpGuidedWorkflow(
    {
      ideaText: `${record.record_id}: ${sp.architecture.toUpperCase()} (${sp.symbol} ${sp.timeframe_minutes}m) OOS ml_signal`,
      hypothesisId: record.hypothesis_id ?? null,
      statement: `${sp.symbol} ${sp.timeframe_minutes}m ${sp.architecture.toUpperCase()} ml_signal Strategy`,
      direction: 'both',
      target: 'intraday_spec',
      rationale: `Sequence OOS RankIC=${ic}, Hit=${typeof sum.hit_rate === 'number' ? `${(sum.hit_rate * 100).toFixed(1)}%` : '--'}`,
      missingItems: [],
      suggestions: [],
      prefill: {
        name: `${sp.symbol} ${sp.timeframe_minutes}m ${sp.architecture.toUpperCase()} + ml_signal`,
        symbol: sp.symbol,
        strategy_id: 'generic_strategy',
        exec_timeframe_minutes: sp.timeframe_minutes,
        start: sp.start,
        end: sp.end,
        trigger_mode: 'close',
        sequence_model_id: record.record_id,
        long_entry_rules: [{ left: 'ml_signal', op: '>', right: 0.4, offset_atr: 0, offset_pct: 0 }],
        short_entry_rules: [{ left: 'ml_signal', op: '<', right: -0.4, offset_atr: 0, offset_pct: 0 }],
      },
      mode: 'rule_fallback',
      model: null,
      updatedAt: new Date().toISOString(),
      sourceRecord: { id: record.record_id, stage: 'sequence', verdict: `RankIC ${ic}` },
    },
    '#/models/backtests',
  );
}

const SequenceSummaryView: React.FC<{ record: RunRecord<DeepSequenceSpec> }> = ({ record }) => {
  const { t } = useI18n();
  const s = (record.summary ?? {}) as DeepSequenceSummary;
  const hit = typeof s.hit_rate === 'number' ? `${(s.hit_rate * 100).toFixed(1)}%` : NO_DATA;
  return (
    <div className="space-y-2 rounded border border-line bg-inset p-3 text-[13px]">
      <div className="grid grid-cols-2 gap-x-4 gap-y-2 md:grid-cols-4">
        <Facts
          rows={[
            [t('sequence.list.summary.rankIc'), num(s.rank_ic, 4)],
            [t('sequence.list.summary.hitRate'), hit],
          ]}
        />
        <Facts
          rows={[
            [t('sequence.list.summary.sharpe'), num(s.sharpe_annualized, 2)],
            [t('sequence.list.summary.maxDd'), typeof s.max_drawdown_pct === 'number' ? `${s.max_drawdown_pct.toFixed(2)}%` : NO_DATA],
          ]}
        />
        <Facts
          rows={[
            [t('sequence.list.summary.ret1x'), typeof s.total_return_pct === 'number' ? `${s.total_return_pct.toFixed(2)}%` : NO_DATA],
            [t('sequence.list.summary.ret2x'), typeof s.total_return_2x_pct === 'number' ? `${s.total_return_2x_pct.toFixed(2)}%` : NO_DATA],
          ]}
        />
        <Facts
          rows={[
            [t('sequence.list.summary.oosBars'), s.oos_bars ?? NO_DATA],
            [t('sequence.list.summary.finalLoss'), num(s.final_train_loss, 4)],
          ]}
        />
      </div>
      <div className="pt-1">
        <button type="button" className="sf-btn sf-btn-primary text-[12px]" onClick={() => injectSignalToBacktest(record)}>
          {t('sequence.list.toStrategy')}
        </button>
      </div>
    </div>
  );
};

const SequenceResultDetail: React.FC<{ result: RunResult }> = ({ result }) => {
  const { t } = useI18n();
  const lossCurve = Array.isArray((result as Record<string, unknown>).loss_curve)
    ? ((result as Record<string, unknown>).loss_curve as { epoch: number; loss: number }[])
    : [];
  const eqCurve = Array.isArray((result as Record<string, unknown>).equity_curve)
    ? ((result as Record<string, unknown>).equity_curve as { ts: number; cum_1x_pct: number; cum_2x_pct: number }[])
    : [];
  const folds = Array.isArray((result as Record<string, unknown>).per_fold)
    ? ((result as Record<string, unknown>).per_fold as DeepSequenceFold[])
    : [];

  const lossSeries: LineSeries[] = lossCurve.length
    ? [{ key: 'loss', label: 'Huber Loss', color: CHART.ma50, points: lossCurve.map(r => ({ t: r.epoch, v: r.loss })) }]
    : [];
  const eqSeries: LineSeries[] = eqCurve.length
    ? [
        { key: '1x', label: '1x', color: CHART.ma50, points: eqCurve.map(r => ({ t: r.ts, v: r.cum_1x_pct })) },
        { key: '2x', label: '2x', color: CHART.ma20, points: eqCurve.map(r => ({ t: r.ts, v: r.cum_2x_pct })) },
      ]
    : [];

  return (
    <div className="space-y-4 rounded border border-line bg-bg p-3">
      <div className="grid gap-4 lg:grid-cols-2">
        {lossSeries.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[12px] font-semibold text-ink">{t('sequence.list.lossTitle')}</div>
            <LineChart
              series={lossSeries}
              height={165}
              yFormat={v => v.toFixed(4)}
              xFormat={ep => `E${Math.round(ep)}`}
              area
              ariaLabel={t('sequence.list.lossTitle')}
            />
          </div>
        )}
        {eqSeries.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[12px] font-semibold text-ink">{t('sequence.list.equityTitle')}</span>
              <Legend items={[{ label: '1x Cost', color: CHART.ma50, kind: 'line' }, { label: '2x Cost', color: CHART.ma20, kind: 'line' }]} />
            </div>
            <LineChart
              series={eqSeries}
              height={165}
              yFormat={v => `${v.toFixed(1)}%`}
              xFormat={ms => new Date(ms).toISOString().slice(5, 10)}
              reference={{ value: 0, label: '0%' }}
              ariaLabel={t('sequence.list.equityTitle')}
            />
          </div>
        )}
      </div>
      {folds.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-[12px] font-semibold text-ink">{t('sequence.list.foldTableTitle')}</div>
          <div className="sf-table-scroll">
            <table className="sf-table text-[12px]">
              <thead>
                <tr>
                  <th>{t('sequence.list.colFold')}</th>
                  <th className="num">{t('sequence.list.colTrain')}</th>
                  <th className="num">{t('sequence.list.colTest')}</th>
                  <th>{t('sequence.list.colWindow')}</th>
                  <th className="num">{t('sequence.list.colIc')}</th>
                  <th className="num">{t('sequence.list.colHit')}</th>
                  <th className="num">{t('sequence.list.colRet1x')}</th>
                  <th className="num">{t('sequence.list.colRet2x')}</th>
                </tr>
              </thead>
              <tbody>
                {folds.map(f => (
                  <tr key={f.fold}>
                    <td className="font-code">F{f.fold}</td>
                    <td className="num">{f.train_samples}</td>
                    <td className="num">{f.test_samples}</td>
                    <td className="font-code text-ink-3">{`${f.test_start.slice(0, 10)} → ${f.test_end.slice(0, 10)}`}</td>
                    <td className="num">{f.rank_ic !== null ? f.rank_ic.toFixed(4) : NO_DATA}</td>
                    <td className="num">{`${(f.hit_rate * 100).toFixed(1)}%`}</td>
                    <td className={`num ${f.net_return_1x_pct >= 0 ? 'text-up' : 'text-down'}`}>{`${f.net_return_1x_pct.toFixed(2)}%`}</td>
                    <td className={`num ${f.net_return_2x_pct >= 0 ? 'text-up' : 'text-down'}`}>{`${f.net_return_2x_pct.toFixed(2)}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

interface BinanceContractOption {
  symbol: string;
  hydrated?: boolean;
  local_start?: string | null;
  local_end?: string | null;
}

function defaultIsoSpan(): { start: string; end: string } {
  const now = new Date();
  return {
    start: new Date(now.getTime() - 60 * 86_400_000).toISOString().slice(0, 10),
    end: now.toISOString().slice(0, 10),
  };
}

export const SequenceModelsView: React.FC<{
  embedded?: boolean;
  /** The run list is portaled into the shared workbench ledger. */
  ledger?: boolean;
  recordsHost?: HTMLElement | null;
}> = ({ embedded = false, ledger = false, recordsHost = null }) => {
  const { t } = useI18n();
  const { data: view, error, loading, refresh } = useDeepSequenceRuns();
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [open, setOpen] = useState(true);
  const [draft, setDraft] = useState<DeepSequenceDraft>(() => ({
    ...emptyDeepSequenceDraft('owner'),
    name: t('sequence.form.defaultName'),
  }));
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [formErr, setFormErr] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [binanceSymbols, setBinanceSymbols] = useState<BinanceContractOption[]>([]);
  const [symSearch, setSymSearch] = useState('');

  const form = view?.form ?? null;
  const symbols = useMemo(() => form?.symbols ?? [], [form?.symbols]);

  const loadBinanceSymbols = useCallback(async () => {
    try {
      const res = await apiFetch('/api/research/intraday-specs/binance-symbols');
      if (!res.ok) return;
      const payload = (await res.json()) as { symbols?: BinanceContractOption[] };
      if (Array.isArray(payload.symbols)) setBinanceSymbols(payload.symbols);
    } catch {
      // Fallback to local hydrated symbols from useDeepSequenceRuns
    }
  }, []);

  useEffect(() => {
    void loadBinanceSymbols();
  }, [loadBinanceSymbols]);

  const contractOptions = useMemo(() => {
    const bySym = new Map<string, { symbol: string; hydrated: boolean; start?: string; end?: string }>();
    for (const s of symbols) {
      bySym.set(s.symbol, { symbol: s.symbol, hydrated: true, start: s.start, end: s.end });
    }
    for (const c of binanceSymbols) {
      if (!bySym.has(c.symbol)) {
        bySym.set(c.symbol, {
          symbol: c.symbol,
          hydrated: Boolean(c.hydrated),
          start: c.local_start ?? undefined,
          end: c.local_end ?? undefined,
        });
      }
    }
    const q = symSearch.trim().toUpperCase();
    return Array.from(bySym.values())
      .filter(item => !q || item.symbol.includes(q) || item.symbol === draft.symbol)
      .sort((a, b) => (a.hydrated !== b.hydrated ? (a.hydrated ? -1 : 1) : a.symbol.localeCompare(b.symbol)));
  }, [symbols, binanceSymbols, symSearch, draft.symbol]);

  useEffect(() => {
    if (symbols.length > 0 && !draft.symbol) {
      const s0 = symbols[0];
      setDraft(prev => ({ ...prev, symbol: s0.symbol, start: prev.start || s0.start, end: prev.end || s0.end }));
    }
  }, [symbols, draft.symbol]);

  const running = anyBusy(view);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  const set = <K extends keyof DeepSequenceDraft>(k: K, v: DeepSequenceDraft[K]) => {
    setDraft(prev => ({ ...prev, [k]: v }));
    setChecked(null);
    setFormErr(null);
    setDone(null);
  };

  const submitSpec = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setFormErr(null);
    setDone(null);
    try {
      let effectiveDraft = draft;
      if (effectiveDraft.symbol && !symbols.some(s => s.symbol === effectiveDraft.symbol)) {
        const startMs = Date.parse(effectiveDraft.start);
        const endMs = Date.parse(effectiveDraft.end);
        const lookbackDays =
          Number.isFinite(startMs) && Number.isFinite(endMs) && endMs > startMs
            ? Math.max(45, Math.min(365, Math.ceil((endMs - startMs) / 86_400_000) + 14))
            : 60;
        const hRes = await apiFetch('/api/research/intraday-specs/hydrate-klines', {
          method: 'POST',
          ...jsonBody({
            symbol: effectiveDraft.symbol,
            timeframe_minutes: effectiveDraft.timeframe_minutes,
            lookback_days: lookbackDays,
            force_refresh: false,
          }),
        });
        if (!hRes.ok) {
          setFormErr(runRefusalText(t, readRefusal(hRes.status, await hRes.json().catch(() => null))));
          return;
        }
        const hPayload = (await hRes.json().catch(() => ({}))) as { coverage?: { start?: string; end?: string } };
        const covStart = hPayload.coverage?.start;
        const covEnd = hPayload.coverage?.end;
        if (covStart && covEnd) {
          effectiveDraft = {
            ...effectiveDraft,
            start: !effectiveDraft.start || covStart > effectiveDraft.start ? covStart : effectiveDraft.start,
            end: !effectiveDraft.end || covEnd < effectiveDraft.end ? covEnd : effectiveDraft.end,
          };
          setDraft(effectiveDraft);
        }
        await Promise.all([refresh(), loadBinanceSymbols()]);
      }
      const res = await apiFetch('/api/research/deep-sequences', {
        method: 'POST',
        ...jsonBody(buildDeepSequenceBody(effectiveDraft, dryRun)),
      });
      if (!res.ok) {
        setFormErr(runRefusalText(t, readRefusal(res.status, await res.json().catch(() => null))));
        return;
      }
      const b = await res.json();
      if (dryRun) {
        setChecked(b.report as RunChecks);
        return;
      }
      setDone(t('sequence.form.proposed', { id: (b.record as RunRecord).record_id }));
      setChecked(null);
      void refresh();
    } catch (exc) {
      setFormErr(String(exc instanceof Error ? exc.message : exc));
    } finally {
      setBusy(null);
    }
  };

  const records = view?.records ?? [];
  const doneCount = records.filter(r => r.state === 'DONE').length;

  const seqViews: RunViews = {
    summary: r => <SequenceSummaryView record={r as RunRecord<DeepSequenceSpec>} />,
    result: res => <SequenceResultDetail result={res} />,
    resultLabel: { show: t('sequence.list.detailShow'), hide: t('sequence.list.detailHide') },
  };

  const cov = (checked?.coverage as Record<string, unknown> | undefined) ?? undefined;

  const summaryBand = (
    <>
      <StageLine stage={t('sequence.stage.name')} input={t('sequence.stage.input')} output={t('sequence.stage.output')} />
      <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-ink-2">
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="warn">{t('sequence.boundaryBadge')}</Tag>
          <span>{t('sequence.boundaryText')}</span>
        </div>
        {embedded && (
          <button type="button" onClick={() => void refresh()} disabled={loading} className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('common.research.reload')}</span>
          </button>
        )}
      </div>
      <Readout>
        <ReadoutItem lead label={t('sequence.rail.runs')} value={records.length} note={t('sequence.rail.runsNote')} />
        <ReadoutItem label={t('sequence.rail.completed')} value={doneCount} note={t('sequence.rail.completedNote')} />
        <ReadoutItem label={t('sequence.rail.trials')} value={view?.cost.trials_now ?? NO_DATA} note={t('sequence.rail.trialsNote')} />
        <ReadoutItem label={t('sequence.rail.compute')} value={t('sequence.rail.computeValue')} note={t('sequence.rail.computeNote')} />
      </Readout>
    </>
  );

  return (
    <div className={embedded ? 'space-y-5' : 'space-y-6'}>
      {embedded ? (
        <div className="space-y-4">{summaryBand}</div>
      ) : (
        <ScreenHead
          title={t('sequence.title')}
          lede={t('sequence.lede')}
          actions={
            <button type="button" onClick={() => void refresh()} disabled={loading} className="sf-btn sf-btn-secondary">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.research.reload')}</span>
            </button>
          }
        >
          {summaryBand}
        </ScreenHead>
      )}

      <Panel
        title={t('sequence.form.title')}
        meta={t('sequence.form.meta')}
        marks={!embedded}
        actions={
          <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(v => !v)}>
            {open ? t('sequence.form.close') : t('sequence.form.open')}
          </button>
        }
      >
        {open && (
          <div className="space-y-4">
            <RunCostNotice view={view} />
            <div className="grid gap-3 md:grid-cols-4">
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.symbol')}</span>
                <input
                  type="text"
                  className="sf-field mb-1 text-[12px] uppercase"
                  placeholder={t('sequence.form.symbolSearch')}
                  value={symSearch}
                  onChange={e => setSymSearch(e.target.value.toUpperCase())}
                />
                <select
                  className="sf-field font-semibold"
                  value={draft.symbol}
                  onChange={e => {
                    const sym = e.target.value;
                    const opt = contractOptions.find(s => s.symbol === sym);
                    const span = defaultIsoSpan();
                    setDraft(prev => ({
                      ...prev,
                      symbol: sym,
                      start: opt?.start ?? span.start,
                      end: opt?.end ?? span.end,
                    }));
                    setChecked(null);
                  }}
                >
                  {contractOptions.map(s => (
                    <option key={s.symbol} value={s.symbol}>
                      {`${s.symbol} (${s.hydrated ? t('sequence.form.symbolSyncedSuffix') : t('sequence.form.symbolAutoSyncSuffix')})`}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.timeframe')}</span>
                <select className="sf-field" value={draft.timeframe_minutes} onChange={e => set('timeframe_minutes', Number(e.target.value))}>
                  {(form?.timeframes ?? [5, 15, 60, 240]).map(tf => (
                    <option key={tf} value={tf}>{tf >= 60 ? `${tf / 60}h (${tf}m)` : `${tf}m`}</option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.start')}</span>
                <input type="date" className="sf-field" value={draft.start} onChange={e => set('start', e.target.value)} />
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.end')}</span>
                <input type="date" className="sf-field" value={draft.end} onChange={e => set('end', e.target.value)} />
              </label>
            </div>

            <div className="grid gap-3 md:grid-cols-4">
              <label className="block space-y-1 text-[13px] md:col-span-2">
                <span className="text-ink-3">{t('sequence.form.architecture')}</span>
                <select className="sf-field" value={draft.architecture} onChange={e => set('architecture', e.target.value as SequenceArch)}>
                  {(form?.architectures ?? ['gru', 'lstm', 'tcn']).map(arch => (
                    <option key={arch} value={arch}>
                      {t(`sequence.form.archDesc.${arch}` as MessageKey)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.seqLen')}</span>
                <select className="sf-field" value={draft.seq_len} onChange={e => set('seq_len', Number(e.target.value))}>
                  {(form?.seq_lengths ?? [16, 24, 32, 48, 64]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.horizon')}</span>
                <select className="sf-field" value={draft.horizon_bars} onChange={e => set('horizon_bars', Number(e.target.value))}>
                  {(form?.horizons ?? [1, 3, 6, 12]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
            </div>

            <div className="grid gap-3 md:grid-cols-6">
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.hiddenDim')}</span>
                <select className="sf-field" value={draft.hidden_dim} onChange={e => set('hidden_dim', Number(e.target.value))}>
                  {(form?.hidden_dims ?? [32, 64]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.numLayers')}</span>
                <select className="sf-field" value={draft.num_layers} onChange={e => set('num_layers', Number(e.target.value))}>
                  {(form?.num_layers ?? [1, 2]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.nFolds')}</span>
                <select className="sf-field" value={draft.n_folds} onChange={e => set('n_folds', Number(e.target.value))}>
                  {(form?.n_folds ?? [3, 4, 5]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.epochs')}</span>
                <select className="sf-field" value={draft.epochs} onChange={e => set('epochs', Number(e.target.value))}>
                  {(form?.epochs ?? [8, 15, 25]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.dropout')}</span>
                <select className="sf-field" value={draft.dropout} onChange={e => set('dropout', Number(e.target.value))}>
                  {(form?.dropouts ?? [0.1, 0.2, 0.3]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.lr')}</span>
                <select className="sf-field" value={draft.lr} onChange={e => set('lr', Number(e.target.value))}>
                  {(form?.learning_rates ?? [0.001, 0.0005]).map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.name')}</span>
                <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.seed')}</span>
                <input type="number" min={0} max={999} className="sf-field font-code" value={draft.seed} onChange={e => set('seed', e.target.value)} />
              </label>
              <label className="block space-y-1 text-[13px]">
                <span className="text-ink-3">{t('sequence.form.hypothesis')}</span>
                <select className="sf-field" value={draft.hypothesis_id} onChange={e => set('hypothesis_id', e.target.value)}>
                  <option value="">{t('sequence.form.hypothesisNone')}</option>
                  {hypotheses.map(h => (
                    <option key={h.hypothesis_id} value={h.hypothesis_id}>{`${h.hypothesis_id} · ${h.statement.slice(0, 28)}`}</option>
                  ))}
                </select>
              </label>
            </div>

            {form?.features && (
              <div className="rounded border border-line bg-inset/40 p-2.5 text-[12px] text-ink-3">
                <span className="font-semibold text-ink-2">
                  {t('sequence.form.featuresTitle', { gap: draft.horizon_bars + 2 })}
                </span>{' '}
                <code className="font-code text-ink-2">{form.features.join(', ')}</code>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button type="button" className="sf-btn sf-btn-secondary" disabled={busy !== null || !canCheckSequence(draft)} onClick={() => void submitSpec(true)}>
                {busy === 'check' ? t('sequence.form.checking') : t('sequence.form.check')}
              </button>
              <button type="button" className="sf-btn sf-btn-action" disabled={busy !== null || !canProposeSequence(draft)} onClick={() => void submitSpec(false)}>
                {busy === 'propose' ? t('sequence.form.proposing') : t('sequence.form.propose')}
              </button>
            </div>
            {formErr && <ErrorNotice>{formErr}</ErrorNotice>}
            {checked && (
              <p className="m-0 text-[13px] text-up">
                {t('sequence.form.checked', {
                  source: String(cov?.bar_source ?? '--'),
                  bars: String(cov?.exec_bars_est ?? '--'),
                  required: String(cov?.min_required_bars ?? '--'),
                  sha: String(checked.spec_sha256 ?? '').slice(0, 12),
                })}
              </p>
            )}
            {done && <p className="m-0 text-[13px] text-up">{done}</p>}
          </div>
        )}
      </Panel>

      {ledger ? (
        recordsHost ? createPortal(
          <Panel
            title={t('backtests.workbench.recordsTitle')}
            meta={t('backtests.workbench.recordsMeta', { mode: t('backtests.workbench.tabSequence') })}
            className="min-w-0"
          >
            <RunRecordList
              view={view}
              error={error}
              describe={r => {
                const sp = r.spec as DeepSequenceSpec;
                return `${sp.symbol} · ${sp.architecture.toUpperCase()} · ${sp.timeframe_minutes}m · seq=${sp.seq_len} · horizon=${sp.horizon_bars} · folds=${sp.n_folds} · ${sp.start} → ${sp.end}`;
              }}
              actions={actions}
              onChanged={() => void refresh()}
              views={seqViews}
              quickApprove
            />
          </Panel>,
          recordsHost,
        ) : null
      ) : (
        <Panel title={t('sequence.list.title')} meta={t('sequence.list.meta')} marks={!embedded}>
          <RunRecordList
            view={view}
            error={error}
            describe={r => {
              const sp = r.spec as DeepSequenceSpec;
              return `${sp.symbol} · ${sp.architecture.toUpperCase()} · ${sp.timeframe_minutes}m · seq=${sp.seq_len} · horizon=${sp.horizon_bars} · folds=${sp.n_folds} · ${sp.start} → ${sp.end}`;
            }}
            actions={actions}
            onChanged={() => void refresh()}
            views={seqViews}
            quickApprove
          />
        </Panel>
      )}
    </div>
  );
};
