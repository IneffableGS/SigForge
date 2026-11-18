import React, { useEffect, useState } from 'react';

import { useI18n, type TFunction } from '../../i18n';
import { useHypothesisRecords, useIntradaySpecs } from '../../hooks/useResearchObjects';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { getRememberedAuthor, setRememberedAuthor, type GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import {
  buildIntradayBody,
  canCheckIntradaySpec,
  canProposeIntradaySpec,
  emptyIntradayDraft,
  type ConfigurableSignalKind,
  type IntradayDraft,
  type IntradaySpec,
  type IntradaySpecView,
  type IntradayStrategyId,
  type IntradaySummary,
  type IntradayTradeRow,
} from '../../utils/intradaySpecs';
import { anyBusy, type RunChecks, type RunRecord, type RunResult } from '../../utils/runRecords';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions, type RunViews } from './RunRecordList';

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}`),
};

function describeIntradaySpec(t: TFunction, spec: IntradaySpec): string {
  const strat =
    spec.strategy_id === 'divergence_reversal'
      ? t('intraday.describe.divergence')
      : spec.strategy_id === 'configurable_ta_rule'
      ? t('intraday.describe.configurable')
      : t('intraday.describe.maCross');
  return `${spec.symbol} · ${strat} · ${spec.exec_timeframe_minutes}m · ${spec.start} → ${spec.end}`;
}

const DEFAULT_TICK_BY_SYMBOL: Record<string, string> = {
  BTCUSDT: '0.1',
  ETHUSDT: '0.01',
  SOLUSDT: '0.001',
  BNBUSDT: '0.01',
  XRPUSDT: '0.0001',
};

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

const IntradaySummaryView: React.FC<{ record: RunRecord<IntradaySpec> }> = ({ record }) => {
  const { t } = useI18n();
  const s = (record.summary ?? {}) as IntradaySummary;
  const pnl = typeof s.total_net_pnl === 'number' ? s.total_net_pnl : null;
  const ret = typeof s.total_return_pct === 'number' ? s.total_return_pct : null;
  const wr = typeof s.win_rate === 'number' ? `${(s.win_rate * 100).toFixed(1)}%` : '--';
  return (
    <div className="space-y-1.5 rounded border border-line bg-inset p-3 text-[13px]">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 tabular-nums">
        <span>{t('intraday.summary.trades')}: <strong>{s.trades ?? '--'}</strong></span>
        <span>{t('intraday.summary.winRate')}: <strong>{wr}</strong></span>
        <span>{t('intraday.summary.pf')}: <strong>{s.profit_factor ?? '--'}</strong></span>
        <span>{t('intraday.summary.meanR')}: <strong>{s.mean_r ?? '--'}</strong></span>
        <span>
          {t('intraday.summary.netPnl')}:{' '}
          <strong className={pnl !== null && pnl >= 0 ? 'text-up' : 'text-down'}>
            {pnl ?? '--'} ({ret !== null ? `${ret}%` : '--'})
          </strong>
        </span>
        <span>{t('intraday.summary.maxDd')}: <strong>{s.max_drawdown_pct ?? '--'}%</strong></span>
        <span>{t('intraday.summary.sharpe')}: <strong>{s.daily_sharpe ?? '--'}</strong></span>
      </div>
      <div className="text-[12px] text-ink-4">{t('intraday.summary.exploratoryNote')}</div>
    </div>
  );
};

const IntradayResultDetail: React.FC<{ result: RunResult }> = ({ result }) => {
  const { t } = useI18n();
  const trades = (result.trades_preview as IntradayTradeRow[] | undefined) ?? [];
  const s = (result.summary ?? {}) as IntradaySummary;
  return (
    <div className="space-y-3 rounded border border-line p-3 text-[13px]">
      <div className="flex flex-wrap gap-3 text-[12px] text-ink-3">
        <span>{t('intraday.summary.commission')}: {s.total_commission ?? 0}</span>
        <span>{t('intraday.summary.slippage')}: {s.total_slippage ?? 0}</span>
        {s.exit_reasons && (
          <span>
            {t('intraday.summary.exits')}: {Object.entries(s.exit_reasons).map(([k, v]) => `${k}=${v}`).join(' · ')}
          </span>
        )}
      </div>
      {trades.length === 0 ? (
        <p className="text-ink-4">{t('intraday.summary.noTrades', { n: Number(result.trades_count ?? 0) })}</p>
      ) : (
        <div className="sf-table-scroll max-h-64">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('intraday.tradesCol.id')}</th>
                <th>{t('intraday.tradesCol.side')}</th>
                <th>{t('intraday.tradesCol.entry')}</th>
                <th>{t('intraday.tradesCol.exit')}</th>
                <th>{t('intraday.tradesCol.stop')}</th>
                <th>{t('intraday.tradesCol.tp1')}</th>
                <th>{t('intraday.tradesCol.reason')}</th>
                <th className="num">{t('intraday.tradesCol.pnl')}</th>
                <th className="num">{t('intraday.tradesCol.r')}</th>
                <th>{t('intraday.tradesCol.tag')}</th>
              </tr>
            </thead>
            <tbody>
              {trades.map(tr => (
                <tr key={tr.trade_id} className="tabular-nums">
                  <td>{tr.trade_id}</td>
                  <td>{tr.side}</td>
                  <td>{tr.entry_price}</td>
                  <td>{tr.exit_price}</td>
                  <td>{tr.initial_stop}</td>
                  <td>{tr.tp1_filled ? t('intraday.tradesCol.yes') : t('intraday.tradesCol.no')}</td>
                  <td className="font-code text-[12px]">{tr.exit_reason}</td>
                  <td className={`num ${tr.net_pnl >= 0 ? 'text-up' : 'text-down'}`}>{tr.net_pnl}</td>
                  <td className="num">{tr.r_multiple}</td>
                  <td className="font-code text-[12px]">{tr.tag}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

const IntradayFormView: React.FC<{
  view: IntradaySpecView | null;
  onProposed: () => void;
  guided?: GuidedWorkflowState | null;
}> = ({ view, onProposed, guided }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const symbols = form?.symbols ?? [];
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<IntradayDraft>(() => ({
    ...emptyIntradayDraft(),
    name: t('intraday.form.defaultName'),
    submitted_by: getRememberedAuthor(),
  }));
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const set = <K extends keyof IntradayDraft>(key: K, value: IntradayDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
    setError(null);
    setDone(null);
  };

  useEffect(() => {
    if (symbols.length > 0 && !draft.symbol) {
      const first = symbols[0];
      setDraft(prev => ({
        ...prev,
        symbol: first.symbol,
        tick_size: DEFAULT_TICK_BY_SYMBOL[first.symbol] ?? prev.tick_size,
        start: prev.start || first.start,
        end: prev.end || first.end,
      }));
    }
  }, [symbols, draft.symbol]);

  useEffect(() => {
    if (!guided || guided.target !== 'intraday_spec') return;
    const key = `${guided.updatedAt}:${guided.hypothesisId ?? ''}`;
    if (appliedGuideKey === key) return;
    const p = guided.prefill ?? {};
    const wantedSym = typeof p.symbol === 'string' ? p.symbol.toUpperCase() : '';
    const matchedMeta = symbols.find(s => s.symbol === wantedSym) ?? symbols[0];
    const stratId =
      p.strategy_id === 'configurable_ta_rule' || p.strategy_id === 'ma_crossover_intraday' || p.strategy_id === 'divergence_reversal'
        ? p.strategy_id
        : undefined;
    const dir = p.trade_direction === 'long_only' || p.trade_direction === 'short_only' || p.trade_direction === 'both' ? p.trade_direction : undefined;
    const sigKind =
      typeof p.signal_kind === 'string' &&
      ['macd_divergence', 'rsi_divergence', 'ma_cross', 'rsi_extremes', 'bb_reversion', 'supertrend_flip'].includes(p.signal_kind)
        ? (p.signal_kind as ConfigurableSignalKind)
        : undefined;
    const htfMode =
      p.htf_filter_mode === 'none' || p.htf_filter_mode === 'ema_trend' || p.htf_filter_mode === 'supertrend'
        ? p.htf_filter_mode
        : undefined;

    setDraft(prev => ({
      ...prev,
      name: typeof p.name === 'string' && p.name.trim() ? p.name : prev.name,
      symbol: matchedMeta ? matchedMeta.symbol : (wantedSym || prev.symbol),
      start: matchedMeta?.start ?? prev.start,
      end: matchedMeta?.end ?? prev.end,
      strategy_id: stratId ?? prev.strategy_id,
      exec_timeframe_minutes: typeof p.exec_timeframe_minutes === 'number' ? p.exec_timeframe_minutes : prev.exec_timeframe_minutes,
      divergence_timeframe_minutes:
        typeof p.divergence_timeframe_minutes === 'number' ? p.divergence_timeframe_minutes : prev.divergence_timeframe_minutes,
      trigger_mode: p.trigger_mode === 'close' ? 'close' : prev.trigger_mode,
      preset_resistance_text: typeof p.preset_resistance_text === 'string' ? p.preset_resistance_text : prev.preset_resistance_text,
      preset_support_text: typeof p.preset_support_text === 'string' ? p.preset_support_text : prev.preset_support_text,
      tick_size:
        typeof p.tick_size === 'string' && p.tick_size
          ? p.tick_size
          : matchedMeta
          ? (DEFAULT_TICK_BY_SYMBOL[matchedMeta.symbol] ?? prev.tick_size)
          : prev.tick_size,
      signal_kind: sigKind ?? prev.signal_kind,
      trade_direction: dir ?? prev.trade_direction,
      htf_filter_mode: htfMode ?? prev.htf_filter_mode,
      hypothesis_id: guided.hypothesisId ?? prev.hypothesis_id,
      submitted_by: prev.submitted_by || getRememberedAuthor(),
    }));
    setAppliedGuideKey(key);
    setChecked(null);
  }, [guided, symbols, appliedGuideKey]);

  const selectedMeta = symbols.find(s => s.symbol === draft.symbol);

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    try {
      const res = await apiFetch('/api/research/intraday-specs', {
        method: 'POST',
        ...jsonBody(buildIntradayBody(draft, dryRun)),
      });
      if (!res.ok) {
        const ref = readRefusal(res.status, await res.json().catch(() => null));
        setError(runRefusalText(t, ref));
        return;
      }
      const data = await res.json();
      if (dryRun) {
        setChecked(data.report as RunChecks);
        return;
      }
      setRememberedAuthor(draft.submitted_by);
      const created = data.record as RunRecord;
      setDone(t('intraday.form.proposed', { id: created.record_id }));
      setChecked(null);
      onProposed();
    } catch (exc) {
      setError(String(exc instanceof Error ? exc.message : exc));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4 border-b border-line pb-5">
      {guided && guided.target === 'intraday_spec' && (
        <div className="sf-notice" data-tone="warn">
          <span className="min-w-0 break-words">{t('intraday.form.guidedBanner', { id: guided.hypothesisId ?? '--' })}</span>
        </div>
      )}
      {symbols.length === 0 ? (
        <ErrorNotice>{t('intraday.form.noSymbols')}</ErrorNotice>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Field
              label={t('intraday.form.symbol')}
              hint={
                selectedMeta
                  ? t('intraday.form.coverageHint', {
                      start: selectedMeta.start,
                      end: selectedMeta.end,
                      bars: selectedMeta.bars.toLocaleString(),
                    })
                  : undefined
              }
            >
              <select
                className="sf-field font-semibold"
                value={draft.symbol}
                onChange={e => {
                  const sym = e.target.value;
                  const m = symbols.find(s => s.symbol === sym);
                  setDraft(prev => ({
                    ...prev,
                    symbol: sym,
                    tick_size: DEFAULT_TICK_BY_SYMBOL[sym] ?? prev.tick_size,
                    start: m?.start ?? prev.start,
                    end: m?.end ?? prev.end,
                  }));
                  setChecked(null);
                }}
              >
                {symbols.map(s => (
                  <option key={s.symbol} value={s.symbol}>{s.symbol}</option>
                ))}
              </select>
            </Field>
            <Field label={t('intraday.form.strategy')}>
              <select
                className="sf-field"
                value={draft.strategy_id}
                onChange={e => set('strategy_id', e.target.value as IntradayStrategyId)}
              >
                <option value="divergence_reversal">{t('intraday.form.optDivergence')}</option>
                <option value="configurable_ta_rule">{t('intraday.form.optConfigurable')}</option>
                <option value="ma_crossover_intraday">{t('intraday.form.optMaCross')}</option>
              </select>
            </Field>
            <Field label={t('intraday.form.execTf')}>
              <select
                className="sf-field"
                value={draft.exec_timeframe_minutes}
                onChange={e => set('exec_timeframe_minutes', Number(e.target.value))}
              >
                <option value={1}>{t('intraday.form.tf1')}</option>
                <option value={5}>{t('intraday.form.tf5')}</option>
                <option value={15}>{t('intraday.form.tf15')}</option>
                <option value={60}>{t('intraday.form.tf60')}</option>
              </select>
            </Field>
            <Field label={t('intraday.form.name')}>
              <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
            </Field>
          </div>

          <div className="grid gap-4 md:grid-cols-4">
            <Field label={t('intraday.form.start')}>
              <input type="date" className="sf-field" value={draft.start} onChange={e => set('start', e.target.value)} />
            </Field>
            <Field label={t('intraday.form.end')}>
              <input type="date" className="sf-field" value={draft.end} onChange={e => set('end', e.target.value)} />
            </Field>
            <Field label={t('intraday.form.hypothesis')}>
              <select className="sf-field" value={draft.hypothesis_id} onChange={e => set('hypothesis_id', e.target.value)}>
                <option value="">{t('intraday.form.hypothesisNone')}</option>
                {hypotheses.map(h => (
                  <option key={h.hypothesis_id} value={h.hypothesis_id}>
                    {h.hypothesis_id} · {h.statement.slice(0, 36)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t('intraday.form.submitter')}>
              <input
                className="sf-field"
                placeholder={t('intraday.form.submitterPlaceholder')}
                value={draft.submitted_by}
                onChange={e => set('submitted_by', e.target.value)}
              />
            </Field>
          </div>

          {draft.strategy_id === 'divergence_reversal' ? (
            <div className="rounded border border-line bg-inset p-3 space-y-3">
              <div className="text-[13px] font-semibold text-ink">{t('intraday.form.divGroupTitle')}</div>
              <div className="grid gap-3 md:grid-cols-5">
                <Field label={t('intraday.form.divTf')}>
                  <select className="sf-field" value={draft.divergence_timeframe_minutes} onChange={e => set('divergence_timeframe_minutes', Number(e.target.value))}>
                    <option value={1}>1m</option>
                    <option value={5}>5m</option>
                    <option value={15}>15m</option>
                    <option value={60}>1h</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.triggerMode')}>
                  <select className="sf-field" value={draft.trigger_mode} onChange={e => set('trigger_mode', e.target.value as 'trade' | 'close')}>
                    <option value="trade">{t('intraday.form.triggerTrade')}</option>
                    <option value="close">{t('intraday.form.triggerClose')}</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.tp1Ratio')}>
                  <input className="sf-field" value={draft.tp1_position_ratio} onChange={e => set('tp1_position_ratio', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.pivots')}>
                  <div className="flex gap-1.5">
                    <input className="sf-field" value={draft.pivot_left} onChange={e => set('pivot_left', e.target.value)} />
                    <input className="sf-field" value={draft.pivot_right} onChange={e => set('pivot_right', e.target.value)} />
                  </div>
                </Field>
                <Field label={t('intraday.form.extremeMult')}>
                  <input className="sf-field" disabled={!draft.enable_extreme_signal_size} value={draft.extreme_signal_position} onChange={e => set('extreme_signal_position', e.target.value)} />
                </Field>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <Field label={t('intraday.form.presetRes')}>
                  <input className="sf-field font-code" placeholder="low-high; low-high" value={draft.preset_resistance_text} onChange={e => set('preset_resistance_text', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.presetSup')}>
                  <input className="sf-field font-code" placeholder="low-high; low-high" value={draft.preset_support_text} onChange={e => set('preset_support_text', e.target.value)} />
                </Field>
              </div>
              <div className="flex flex-wrap gap-5 text-[13px] text-ink-2">
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.enable_volume_profile_sr} onChange={e => set('enable_volume_profile_sr', e.target.checked)} />
                  <span>{t('intraday.form.enableVp')}</span>
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.allow_same_direction_reentry} onChange={e => set('allow_same_direction_reentry', e.target.checked)} />
                  <span>{t('intraday.form.allowReentry')}</span>
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.enable_extreme_signal_size} onChange={e => set('enable_extreme_signal_size', e.target.checked)} />
                  <span>{t('intraday.form.enableExtreme')}</span>
                </label>
              </div>
            </div>
          ) : draft.strategy_id === 'configurable_ta_rule' ? (
            <div className="rounded border border-line bg-inset p-3 space-y-3">
              <div className="text-[13px] font-semibold text-ink">{t('intraday.form.taGroupTitle')}</div>
              <div className="grid gap-3 md:grid-cols-4">
                <Field label={t('intraday.form.signalKind')}>
                  <select className="sf-field" value={draft.signal_kind} onChange={e => set('signal_kind', e.target.value as ConfigurableSignalKind)}>
                    <option value="macd_divergence">{t('intraday.form.sigMacdDiv')}</option>
                    <option value="rsi_divergence">{t('intraday.form.sigRsiDiv')}</option>
                    <option value="ma_cross">{t('intraday.form.sigMaCross')}</option>
                    <option value="rsi_extremes">{t('intraday.form.sigRsiExt')}</option>
                    <option value="bb_reversion">{t('intraday.form.sigBbRev')}</option>
                    <option value="supertrend_flip">{t('intraday.form.sigStFlip')}</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.htfMode')}>
                  <select className="sf-field" value={draft.htf_filter_mode} onChange={e => set('htf_filter_mode', e.target.value as IntradayDraft['htf_filter_mode'])}>
                    <option value="none">{t('intraday.form.htfNone')}</option>
                    <option value="ema_trend">{t('intraday.form.htfEma')}</option>
                    <option value="supertrend">{t('intraday.form.htfSt')}</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.htfTf')}>
                  <select className="sf-field" disabled={draft.htf_filter_mode === 'none'} value={draft.htf_timeframe_minutes} onChange={e => set('htf_timeframe_minutes', Number(e.target.value))}>
                    <option value={60}>1h</option>
                    <option value={240}>4h</option>
                    <option value={1440}>1d</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.tradeDir')}>
                  <select className="sf-field" value={draft.trade_direction} onChange={e => set('trade_direction', e.target.value as IntradayDraft['trade_direction'])}>
                    <option value="both">{t('intraday.form.dirBoth')}</option>
                    <option value="long_only">{t('intraday.form.dirLong')}</option>
                    <option value="short_only">{t('intraday.form.dirShort')}</option>
                  </select>
                </Field>
              </div>
              <div className="grid gap-3 md:grid-cols-5">
                <Field label={t('intraday.form.maFast')}>
                  <input className="sf-field" value={draft.fast_length} onChange={e => set('fast_length', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.maSlow')}>
                  <input className="sf-field" value={draft.slow_length} onChange={e => set('slow_length', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.rsiPeriod')}>
                  <input className="sf-field" value={draft.rsi_period} onChange={e => set('rsi_period', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.rsiBounds')}>
                  <div className="flex gap-1.5">
                    <input className="sf-field" value={draft.rsi_oversold} onChange={e => set('rsi_oversold', e.target.value)} />
                    <input className="sf-field" value={draft.rsi_overbought} onChange={e => set('rsi_overbought', e.target.value)} />
                  </div>
                </Field>
                <Field label={t('intraday.form.bbParams')}>
                  <div className="flex gap-1.5">
                    <input className="sf-field" value={draft.bb_length} onChange={e => set('bb_length', e.target.value)} />
                    <input className="sf-field" value={draft.bb_std} onChange={e => set('bb_std', e.target.value)} />
                  </div>
                </Field>
              </div>
              <div className="grid gap-3 md:grid-cols-5">
                <Field label={t('intraday.form.stopMode')}>
                  <select className="sf-field" value={draft.stop_mode} onChange={e => set('stop_mode', e.target.value as IntradayDraft['stop_mode'])}>
                    <option value="atr">{t('intraday.form.stopAtr')}</option>
                    <option value="swing">{t('intraday.form.stopSwing')}</option>
                  </select>
                </Field>
                <Field label={t('intraday.form.stopAtrMult')}>
                  <input className="sf-field" value={draft.stop_atr_mult} onChange={e => set('stop_atr_mult', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.tp1Rr')}>
                  <input className="sf-field" value={draft.tp1_rr} onChange={e => set('tp1_rr', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.tp2Rr')}>
                  <input className="sf-field" value={draft.tp2_rr} onChange={e => set('tp2_rr', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.stParams')}>
                  <div className="flex gap-1.5">
                    <input className="sf-field" value={draft.supertrend_period} onChange={e => set('supertrend_period', e.target.value)} />
                    <input className="sf-field" value={draft.supertrend_mult} onChange={e => set('supertrend_mult', e.target.value)} />
                  </div>
                </Field>
              </div>
              <div className="flex flex-wrap gap-5 text-[13px] text-ink-2">
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.move_to_breakeven_on_tp1} onChange={e => set('move_to_breakeven_on_tp1', e.target.checked)} />
                  <span>{t('intraday.form.moveBe')}</span>
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.exit_on_opposite_signal} onChange={e => set('exit_on_opposite_signal', e.target.checked)} />
                  <span>{t('intraday.form.exitOpp')}</span>
                </label>
              </div>
            </div>
          ) : (
            <div className="rounded border border-line bg-inset p-3 grid gap-3 md:grid-cols-3">
              <Field label={t('intraday.form.maAlgo')}>
                <select className="sf-field" value={draft.ma_type} onChange={e => set('ma_type', e.target.value as 'ema' | 'sma')}>
                  <option value="ema">TradingView EMA</option>
                  <option value="sma">TradingView SMA</option>
                </select>
              </Field>
              <Field label={t('intraday.form.maFast')}>
                <input className="sf-field" value={draft.fast_length} onChange={e => set('fast_length', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maSlow')}>
                <input className="sf-field" value={draft.slow_length} onChange={e => set('slow_length', e.target.value)} />
              </Field>
            </div>
          )}

          <div className="rounded border border-line p-3 space-y-2">
            <div className="text-[13px] font-semibold text-ink">{t('intraday.form.riskTitle')}</div>
            <div className="grid gap-3 md:grid-cols-5">
              <Field label={t('intraday.form.tickSize')}>
                <input className="sf-field" value={draft.tick_size} onChange={e => set('tick_size', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.pointValue')}>
                <input className="sf-field" value={draft.point_value} onChange={e => set('point_value', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.riskPerTrade')}>
                <input className="sf-field" value={draft.risk_per_trade} onChange={e => set('risk_per_trade', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maxDailyLoss')}>
                <input className="sf-field" value={draft.max_daily_loss} onChange={e => set('max_daily_loss', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maxTrades')}>
                <input className="sf-field" value={draft.max_trades_per_day} onChange={e => set('max_trades_per_day', e.target.value)} />
              </Field>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="button" className="sf-btn sf-btn-secondary" disabled={busy !== null || !canCheckIntradaySpec(draft)} onClick={() => void send(true)}>
              {busy === 'check' ? t('intraday.form.checking') : t('intraday.form.check')}
            </button>
            <button type="button" className="sf-btn sf-btn-action" disabled={busy !== null || !canProposeIntradaySpec(draft)} onClick={() => void send(false)}>
              {busy === 'propose' ? t('intraday.form.proposing') : t('intraday.form.propose')}
            </button>
          </div>
          {error && <ErrorNotice>{error}</ErrorNotice>}
          {checked && (
            <p className="m-0 text-[13px] text-ink-2">
              {t('intraday.form.checked', {
                bars: String((checked.coverage as Record<string, unknown> | undefined)?.bars_1m ?? '--'),
                sha: String(checked.spec_sha256 ?? '').slice(0, 12),
              })}
            </p>
          )}
          {done && <p className="m-0 text-[13px] text-up">{done}</p>}
        </>
      )}
    </div>
  );
};

export const IntradaySpecSection: React.FC<{ guided?: GuidedWorkflowState | null }> = ({ guided }) => {
  const { t } = useI18n();
  const { data: view, error, refresh } = useIntradaySpecs();
  const [open, setOpen] = useState(() => guided?.target === 'intraday_spec');

  useEffect(() => {
    if (guided?.target === 'intraday_spec') setOpen(true);
  }, [guided]);

  const running = anyBusy(view);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  const intradayViews: RunViews = {
    summary: record => <IntradaySummaryView record={record as RunRecord<IntradaySpec>} />,
    result: result => <IntradayResultDetail result={result} />,
    resultLabel: { show: t('intraday.section.showTrades'), hide: t('intraday.section.hideTrades') },
  };

  return (
    <Panel
      title={t('intraday.section.title')}
      meta={t('intraday.section.meta')}
      actions={
        <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(v => !v)}>
          {open ? t('intraday.section.close') : t('intraday.section.open')}
        </button>
      }
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-2">
          <Tag tone="warn">{t('intraday.section.badge')}</Tag>
          <span>{t('intraday.section.scopeNote')}</span>
        </div>
        {open && (
          <>
            <RunCostNotice view={view} />
            <IntradayFormView view={view} onProposed={() => void refresh()} guided={guided} />
          </>
        )}
        <div className="space-y-2">
          <h4 className="sf-subhead">{t('intraday.section.recordsTitle')}</h4>
          <RunRecordList
            view={view}
            error={error}
            describe={r => describeIntradaySpec(t, r.spec as IntradaySpec)}
            actions={actions}
            onChanged={() => void refresh()}
            views={intradayViews}
          />
        </div>
      </div>
    </Panel>
  );
};
