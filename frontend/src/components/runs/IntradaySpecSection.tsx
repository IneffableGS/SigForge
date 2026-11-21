import React, { useEffect, useState } from 'react';

import { useI18n, type TFunction } from '../../i18n';
import { useHypothesisRecords, useIntradaySpecs } from '../../hooks/useResearchObjects';
import { CHART } from '../../theme/chartPalette';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { jumpGuidedWorkflow, type GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import {
  buildIntradayBody,
  canCheckIntradaySpec,
  canProposeIntradaySpec,
  emptyIntradayDraft,
  formatSymbolSources,
  type GenericIndicatorSlot,
  type GenericRuleClause,
  type IntradayDraft,
  type IntradaySpec,
  type IntradaySpecView,
  type IntradayStrategyId,
  type IntradayStrategyMeta,
  type IntradaySummary,
  type IntradayTradeRow,
  type ParamSchemaField,
} from '../../utils/intradaySpecs';
import { NO_DATA } from '../../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord, type RunResult } from '../../utils/runRecords';
import { LineChart } from '../market/charts';
import { NextStepGuide, type NextStepAction } from '../proposals/NextStepGuide';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { DynamicRuleBuilder } from './DynamicRuleBuilder';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions, type RunViews } from './RunRecordList';

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}`),
  archive: (id, body) => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/archive`, { method: 'POST', ...jsonBody(body) }),
};

function describeIntradaySpec(t: TFunction, spec: IntradaySpec): string {
  const strat =
    spec.strategy_id === 'generic_strategy'
      ? t('intraday.describe.generic')
      : spec.strategy_id === 'divergence_reversal'
      ? t('intraday.describe.divergence')
      : spec.strategy_id === 'configurable_ta_rule'
      ? t('intraday.describe.configurable')
      : spec.strategy_id === 'ma_crossover_intraday'
      ? t('intraday.describe.maCross')
      : spec.strategy_id;
  return `${spec.symbol} · ${strat} · ${spec.exec_timeframe_minutes}m · ${spec.start} -> ${spec.end}`;
}

const DEFAULT_TICK_BY_SYMBOL: Record<string, string> = {
  BTCUSDT: '0.1',
  ETHUSDT: '0.01',
  SOLUSDT: '0.001',
  BNBUSDT: '0.01',
  XRPUSDT: '0.0001',
};

function formatTradeTime(ms: unknown): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return NO_DATA;
  return new Date(ms).toISOString().slice(0, 16).replace('T', ' ');
}

function formatZonesText(zones: unknown): string {
  if (!Array.isArray(zones)) return '';
  return zones
    .filter((z): z is [number, number] => Array.isArray(z) && z.length === 2 && typeof z[0] === 'number' && typeof z[1] === 'number')
    .map(z => `${z[0]}-${z[1]}`)
    .join('; ');
}

function buildIntradayPrefillFromRecord(
  record: RunRecord<IntradaySpec>,
  defaultName: string,
  overrides: Record<string, unknown>,
): Record<string, unknown> {
  const s = record.spec;
  const p = (s.params ?? {}) as Record<string, unknown>;
  const inst = (s.instrument ?? {}) as Record<string, unknown>;
  const risk = (s.risk ?? {}) as Record<string, unknown>;
  return {
    ...p,
    name: defaultName,
    symbol: s.symbol,
    strategy_id: s.strategy_id,
    exec_timeframe_minutes: s.exec_timeframe_minutes,
    start: s.start,
    end: s.end,
    hypothesis_id: record.hypothesis_id ?? '',
    preset_resistance_text: formatZonesText(p.preset_resistance_zones),
    preset_support_text: formatZonesText(p.preset_support_zones),
    tick_size: inst.tick_size != null ? String(inst.tick_size) : undefined,
    point_value: inst.point_value != null ? String(inst.point_value) : undefined,
    commission_bps: inst.commission_bps != null ? String(inst.commission_bps) : undefined,
    slippage_ticks: inst.slippage_ticks != null ? String(inst.slippage_ticks) : undefined,
    slippage_bps: inst.slippage_bps != null ? String(inst.slippage_bps) : undefined,
    funding_bps_per_8h: inst.funding_bps_per_8h != null ? String(inst.funding_bps_per_8h) : undefined,
    opening_avoidance_minutes:
      inst.opening_avoidance_minutes != null ? String(inst.opening_avoidance_minutes) : undefined,
    initial_equity: risk.initial_equity != null ? String(risk.initial_equity) : undefined,
    max_leverage: risk.max_leverage != null ? String(risk.max_leverage) : undefined,
    risk_per_trade: risk.risk_per_trade != null ? String(risk.risk_per_trade) : undefined,
    max_daily_loss: risk.max_daily_loss != null ? String(risk.max_daily_loss) : undefined,
    max_trades_per_day: risk.max_trades_per_day != null ? String(risk.max_trades_per_day) : undefined,
    ...overrides,
  };
}

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

const IntradaySummaryView: React.FC<{
  record: RunRecord<IntradaySpec>;
  onReuse?: (record: RunRecord<IntradaySpec>) => void;
}> = ({ record, onReuse }) => {
  const { t } = useI18n();
  const s = (record.summary ?? {}) as IntradaySummary;
  const pnl = typeof s.total_net_pnl === 'number' ? s.total_net_pnl : null;
  const ret = typeof s.total_return_pct === 'number' ? s.total_return_pct : null;
  const wr = typeof s.win_rate === 'number' ? `${(s.win_rate * 100).toFixed(1)}%` : '--';
  return (
    <div className="space-y-1.5 rounded border border-line bg-inset p-3 text-[13px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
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
        {onReuse && (
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm shrink-0"
            onClick={() => onReuse(record)}
          >
            {t('intraday.section.reuseSpec')}
          </button>
        )}
      </div>
      <div className="text-[12px] text-ink-4">{t('intraday.summary.exploratoryNote')}</div>
    </div>
  );
};

const IntradayResultDetail: React.FC<{ result: RunResult }> = ({ result }) => {
  const { t } = useI18n();
  const trades = (result.trades_preview as IntradayTradeRow[] | undefined) ?? [];
  const s = (result.summary ?? {}) as IntradaySummary;
  const equityPoints = Array.isArray(result.equity_curve)
    ? (result.equity_curve as { ts?: unknown; equity?: unknown }[])
        .filter((p): p is { ts: number; equity: number } => typeof p.ts === 'number' && typeof p.equity === 'number')
        .map(p => ({ t: p.ts, v: p.equity }))
    : [];
  const initEq = typeof s.initial_equity === 'number' ? s.initial_equity : 100_000;
  return (
    <div className="space-y-3 rounded border border-line p-3 text-[13px]">
      <div className="flex flex-wrap gap-3 text-[12px] text-ink-3 tabular-nums">
        <span>{t('intraday.summary.commission')}: {s.total_commission ?? 0}</span>
        <span>{t('intraday.summary.slippage')}: {s.total_slippage ?? 0}</span>
        <span>{t('intraday.summary.funding')}: {s.total_funding ?? 0}</span>
        {s.exit_reasons && (
          <span>
            {t('intraday.summary.exits')}: {Object.entries(s.exit_reasons).map(([k, v]) => `${k}=${v}`).join(' · ')}
          </span>
        )}
      </div>
      {equityPoints.length >= 2 && (
        <div className="space-y-1.5 rounded border border-line bg-inset/40 p-2.5">
          <div className="text-[12px] font-semibold text-ink-2">{t('intraday.summary.equityCurve')}</div>
          <LineChart
            series={[
              {
                key: 'equity',
                label: t('intraday.summary.equityCurve'),
                color: CHART.ma50,
                points: equityPoints,
              },
            ]}
            height={180}
            area
            reference={{ value: initEq, label: `${initEq.toLocaleString()}` }}
            yFormat={v => v.toFixed(0)}
            xFormat={ts => new Date(ts).toISOString().slice(5, 16).replace('T', ' ')}
            ariaLabel={t('intraday.summary.equityCurve')}
          />
        </div>
      )}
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
                <th>{t('intraday.tradesCol.entryTime')}</th>
                <th>{t('intraday.tradesCol.exitTime')}</th>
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
                  <td className="whitespace-nowrap font-code text-[12px]" title="UTC">{formatTradeTime(tr.entry_ts)}</td>
                  <td className="whitespace-nowrap font-code text-[12px]" title="UTC">{formatTradeTime(tr.exit_ts)}</td>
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

function fallbackSchemaFromDefaults(defaults: Record<string, unknown>): ParamSchemaField[] {
  return Object.entries(defaults)
    .filter(([k]) => k !== 'exec_timeframe_minutes')
    .map(([k, v]) => ({
      key: k,
      label: k,
      group: 'signal',
      type: typeof v === 'boolean' ? 'bool' : typeof v === 'number' ? (Number.isInteger(v) ? 'int' : 'float') : 'text',
      default: v,
    }));
}

const SCHEMA_GROUP_ORDER = ['rules', 'timeframe', 'signal', 'filter', 'entry', 'risk_exit'] as const;

const IntradayFormView: React.FC<{
  view: IntradaySpecView | null;
  onProposed: () => void;
  guided?: GuidedWorkflowState | null;
  reuseTrigger?: { seq: number; prefill: Record<string, unknown> } | null;
}> = ({ view, onProposed, guided, reuseTrigger }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const symbols = form?.symbols ?? [];
  const strategies: IntradayStrategyMeta[] = form?.strategies ?? [];
  const indicatorCatalog = form?.indicator_catalog ?? [];
  const sequenceModels = form?.sequence_models ?? [];
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<IntradayDraft>(() => emptyIntradayDraft());
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);
  const [appliedReuseSeq, setAppliedReuseSeq] = useState<number>(0);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const activeStrategy = strategies.find(s => s.strategy_id === draft.strategy_id) ?? strategies[0];

  const applyPrefillMap = (p: Record<string, unknown>, hypothesisOverride?: string | null) => {
    const wantedSym = typeof p.symbol === 'string' ? p.symbol.toUpperCase() : '';
    const matchedMeta = symbols.find(s => s.symbol === wantedSym);
    const fallbackMeta = matchedMeta ?? symbols[0];
    const stratId = typeof p.strategy_id === 'string' && p.strategy_id.trim() ? p.strategy_id.trim() : undefined;
    const targetMeta = strategies.find(s => s.strategy_id === stratId) ?? activeStrategy;
    const nestedParams =
      typeof p.params === 'object' && p.params !== null ? (p.params as Record<string, unknown>) : {};
    const instObj =
      typeof p.instrument === 'object' && p.instrument !== null ? (p.instrument as Record<string, unknown>) : {};

    setDraft(prev => {
      const nextExec = typeof p.exec_timeframe_minutes === 'number' ? p.exec_timeframe_minutes : prev.exec_timeframe_minutes;
      const nextStrat = stratId ?? prev.strategy_id;
      const strOr = (val: unknown, fallback: string) =>
        val !== undefined && val !== null && String(val).trim() ? String(val) : fallback;
      const mergedDyn: Record<string, unknown> = {
        ...(targetMeta?.default_params ?? {}),
        ...p,
        ...nestedParams,
        exec_timeframe_minutes: nextExec,
      };
      if (nextStrat === 'divergence_reversal') {
        const divVal = Number(mergedDyn.divergence_timeframe_minutes ?? nextExec);
        mergedDyn.divergence_timeframe_minutes = Math.max(nextExec, Number.isFinite(divVal) ? divVal : nextExec);
      }
      const tickOverride = strOr(p.tick_size ?? instObj.tick_size, '');
      return {
        ...prev,
        name: strOr(p.name, prev.name),
        symbol: matchedMeta ? matchedMeta.symbol : (wantedSym || fallbackMeta?.symbol || prev.symbol),
        start: strOr(p.start, fallbackMeta?.start ?? prev.start),
        end: strOr(p.end, fallbackMeta?.end ?? prev.end),
        strategy_id: nextStrat,
        exec_timeframe_minutes: nextExec,
        divergence_timeframe_minutes: Number(mergedDyn.divergence_timeframe_minutes ?? prev.divergence_timeframe_minutes),
        dynamic_params: mergedDyn,
        preset_resistance_text: strOr(p.preset_resistance_text, prev.preset_resistance_text),
        preset_support_text: strOr(p.preset_support_text, prev.preset_support_text),
        tick_size:
          tickOverride ||
          (matchedMeta
            ? (DEFAULT_TICK_BY_SYMBOL[matchedMeta.symbol] ?? prev.tick_size)
            : prev.tick_size),
        point_value: strOr(p.point_value, prev.point_value),
        commission_bps: strOr(p.commission_bps, prev.commission_bps),
        slippage_ticks: strOr(p.slippage_ticks, prev.slippage_ticks),
        slippage_bps: strOr(p.slippage_bps, prev.slippage_bps),
        funding_bps_per_8h: strOr(p.funding_bps_per_8h, prev.funding_bps_per_8h),
        opening_avoidance_minutes: strOr(p.opening_avoidance_minutes, prev.opening_avoidance_minutes),
        initial_equity: strOr(p.initial_equity, prev.initial_equity),
        max_leverage: strOr(p.max_leverage, prev.max_leverage),
        risk_per_trade: strOr(p.risk_per_trade, prev.risk_per_trade),
        max_daily_loss: strOr(p.max_daily_loss, prev.max_daily_loss),
        max_trades_per_day: strOr(p.max_trades_per_day, prev.max_trades_per_day),
        hypothesis_id:
          hypothesisOverride !== undefined
            ? (hypothesisOverride ?? '')
            : (typeof p.hypothesis_id === 'string' ? p.hypothesis_id : prev.hypothesis_id),
      };
    });
    setChecked(null);
    setError(null);
    setDone(null);
  };

  const set = <K extends keyof IntradayDraft>(key: K, value: IntradayDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
    setError(null);
    setDone(null);
  };

  const patchDynamic = (patch: Record<string, unknown>) => {
    setDraft(prev => ({
      ...prev,
      dynamic_params: { ...(activeStrategy?.default_params ?? {}), ...prev.dynamic_params, ...patch },
    }));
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
    if (activeStrategy && Object.keys(draft.dynamic_params).length === 0) {
      setDraft(prev => ({
        ...prev,
        dynamic_params: { ...(activeStrategy.default_params ?? {}) },
      }));
    }
  }, [activeStrategy, draft.dynamic_params]);

  useEffect(() => {
    if (!guided || guided.target !== 'intraday_spec') return;
    if (symbols.length === 0 || strategies.length === 0) return;
    const p = guided.prefill ?? {};
    const wantedSym = typeof p.symbol === 'string' ? p.symbol.toUpperCase() : '';
    const key = `${guided.updatedAt}:${guided.hypothesisId ?? ''}:${wantedSym}`;
    if (appliedGuideKey === key) return;
    applyPrefillMap(p, guided.hypothesisId ?? (typeof p.hypothesis_id === 'string' ? p.hypothesis_id : null));
    setAppliedGuideKey(key);
  }, [guided, symbols, strategies, activeStrategy, appliedGuideKey]);

  useEffect(() => {
    if (!reuseTrigger || reuseTrigger.seq <= appliedReuseSeq) return;
    if (strategies.length === 0) return;
    applyPrefillMap(reuseTrigger.prefill);
    setAppliedReuseSeq(reuseTrigger.seq);
  }, [reuseTrigger, appliedReuseSeq, strategies]);

  const selectedMeta = symbols.find(s => s.symbol === draft.symbol);
  const selectedSourcesLabel = formatSymbolSources(selectedMeta);

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    try {
      const res = await apiFetch('/api/research/intraday-specs', {
        method: 'POST',
        ...jsonBody(buildIntradayBody(draft, dryRun, activeStrategy)),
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

  const schemaFields: ParamSchemaField[] =
    activeStrategy?.param_schema && activeStrategy.param_schema.length > 0
      ? activeStrategy.param_schema
      : fallbackSchemaFromDefaults(activeStrategy?.default_params ?? {});

  const dynValues: Record<string, unknown> = {
    ...(activeStrategy?.default_params ?? {}),
    ...draft.dynamic_params,
  };

  const ruleBuilderField = schemaFields.find(f => f.type === 'rule_builder');
  const standardFields = schemaFields.filter(f => f.type !== 'rule_builder');

  return (
    <div className="space-y-4">
      {guided && guided.target === 'intraday_spec' && (
        <div className="sf-notice" data-tone="warn">
          <span className="min-w-0 break-words">
            {t('intraday.form.guidedBanner', { id: guided.sourceRecord?.id ?? guided.hypothesisId ?? '--' })}
          </span>
        </div>
      )}
      {!form ? (
        <p className="m-0 text-[13px] text-ink-3">{t('common.research.reading')}</p>
      ) : symbols.length === 0 ? (
        <ErrorNotice>{t('intraday.form.noSymbols')}</ErrorNotice>
      ) : (
        <>
          <div className="rounded border border-line bg-inset/40 p-3 space-y-3">
            <div className="text-[13px] font-semibold text-ink">{t('intraday.form.step1Title')}</div>
            <div className="grid gap-4 md:grid-cols-3">
              <Field
                label={t('intraday.form.symbol')}
                hint={
                  selectedSourcesLabel
                    ? t('intraday.form.coverageMulti', { sources: selectedSourcesLabel })
                    : selectedMeta
                    ? t('intraday.form.coverageHint', {
                        start: selectedMeta.start,
                        end: selectedMeta.end,
                        bars: typeof selectedMeta.bars === 'number' ? selectedMeta.bars.toLocaleString() : '--',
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
              <Field label={t('intraday.form.strategy')} hint={activeStrategy?.description}>
                <select
                  className="sf-field"
                  value={draft.strategy_id}
                  onChange={e => {
                    const nextId = e.target.value as IntradayStrategyId;
                    const nextStrat = strategies.find(s => s.strategy_id === nextId);
                    setDraft(prev => ({
                      ...prev,
                      strategy_id: nextId,
                      dynamic_params: {
                        ...(nextStrat?.default_params ?? {}),
                        exec_timeframe_minutes: prev.exec_timeframe_minutes,
                      },
                    }));
                    setChecked(null);
                    setError(null);
                    setDone(null);
                  }}
                >
                  {strategies.map(s => (
                    <option key={s.strategy_id} value={s.strategy_id}>{s.name}</option>
                  ))}
                </select>
              </Field>
              <Field label={t('intraday.form.execTf')}>
                <select
                  className="sf-field"
                  value={draft.exec_timeframe_minutes}
                  onChange={e => {
                    const nextExec = Number(e.target.value);
                    setDraft(prev => {
                      const prevInds = Array.isArray(prev.dynamic_params.indicators)
                        ? (prev.dynamic_params.indicators as GenericIndicatorSlot[])
                        : null;
                      const scaledInds = prevInds
                        ? prevInds.map(ind => {
                            const rawTf = Number(ind.tf || nextExec);
                            const validTf =
                              rawTf < nextExec || rawTf % nextExec !== 0
                                ? Math.max(nextExec, Math.ceil(rawTf / nextExec) * nextExec)
                                : rawTf;
                            return { ...ind, tf: validTf };
                          })
                        : undefined;
                      return {
                        ...prev,
                        exec_timeframe_minutes: nextExec,
                        divergence_timeframe_minutes: Math.max(prev.divergence_timeframe_minutes, nextExec),
                        dynamic_params: {
                          ...prev.dynamic_params,
                          exec_timeframe_minutes: nextExec,
                          ...(scaledInds ? { indicators: scaledInds } : {}),
                        },
                      };
                    });
                    setChecked(null);
                    setError(null);
                    setDone(null);
                  }}
                >
                  <option value={1}>{t('intraday.form.tf1')}</option>
                  <option value={5}>{t('intraday.form.tf5')}</option>
                  <option value={15}>{t('intraday.form.tf15')}</option>
                  <option value={60}>{t('intraday.form.tf60')}</option>
                  <option value={240}>{t('intraday.form.tf240')}</option>
                </select>
              </Field>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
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
            </div>
          </div>

          {draft.strategy_id === 'generic_strategy' && sequenceModels.length > 0 && (
            <div className="rounded border border-tide/40 bg-inset/40 p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-[12px] font-medium text-ink">{t('intraday.form.sequenceLabel')}</label>
                {!!dynValues.sequence_model_id && (
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary py-1 px-2 text-[12px]"
                    onClick={() => {
                      const curL = Array.isArray(dynValues.long_entry_rules)
                        ? (dynValues.long_entry_rules as GenericRuleClause[])
                        : [];
                      const curS = Array.isArray(dynValues.short_entry_rules)
                        ? (dynValues.short_entry_rules as GenericRuleClause[])
                        : [];
                      const hasL = curL.some(r => r.left === 'ml_signal');
                      const hasS = curS.some(r => r.left === 'ml_signal');
                      patchDynamic({
                        long_entry_rules: hasL ? curL : [...curL, { left: 'ml_signal', op: '>', right: 0.4, offset_atr: 0, offset_pct: 0 }],
                        short_entry_rules: hasS ? curS : [...curS, { left: 'ml_signal', op: '<', right: -0.4, offset_atr: 0, offset_pct: 0 }],
                      });
                    }}
                  >
                    {t('intraday.form.sequenceInjectBtn')}
                  </button>
                )}
              </div>
              <select
                className="sf-field font-code text-[12px]"
                value={typeof dynValues.sequence_model_id === 'string' ? dynValues.sequence_model_id : ''}
                onChange={e => patchDynamic({ sequence_model_id: e.target.value })}
              >
                <option value="">{t('intraday.form.sequenceNone')}</option>
                {sequenceModels.map(m => (
                  <option key={m.record_id} value={m.record_id}>
                    {`${m.record_id} · ${m.symbol} ${m.timeframe_minutes}m · RankIC ${
                      typeof m.oos_rank_ic_mean === 'number' ? m.oos_rank_ic_mean.toFixed(3) : '--'
                    } (${m.start}..${m.end})`}
                  </option>
                ))}
              </select>
              <p className="m-0 text-[12px] text-ink-3">{t('intraday.form.sequenceHint')}</p>
            </div>
          )}

          {ruleBuilderField && (
            <DynamicRuleBuilder
              execTimeframeMinutes={draft.exec_timeframe_minutes}
              catalog={indicatorCatalog}
              value={dynValues}
              onChange={patchDynamic}
            />
          )}

          {/* Dynamic schema-driven strategy parameters grouped cleanly (zero hardcoded strategy JSX) */}
          <div className="space-y-3">
            {SCHEMA_GROUP_ORDER.filter(g => g !== 'rules' && standardFields.some(f => f.group === g)).map(group => {
              const fieldsInGroup = standardFields.filter(f => f.group === group);
              const boolFields = fieldsInGroup.filter(f => f.type === 'bool');
              const inputFields = fieldsInGroup.filter(f => f.type !== 'bool');
              return (
                <div key={group} className="rounded border border-line bg-inset p-3 space-y-2.5">
                  <div className="text-[12px] font-semibold text-ink">
                    {t(`intraday.schemaGroup.${group}` as 'intraday.schemaGroup.signal')}
                  </div>
                  {inputFields.length > 0 && (
                    <div className="grid gap-3 md:grid-cols-4">
                      {inputFields.map(field => {
                        const val = dynValues[field.key];
                        if (field.type === 'select') {
                          return (
                            <Field key={field.key} label={field.label} hint={field.help}>
                              <select
                                className="sf-field"
                                value={String(val ?? field.default ?? '')}
                                onChange={e => {
                                  const raw = e.target.value;
                                  const numOpt = field.options?.some(o => typeof o.value === 'number');
                                  patchDynamic({ [field.key]: numOpt ? Number(raw) : raw });
                                }}
                              >
                                {(field.options ?? []).map(opt => (
                                  <option key={String(opt.value)} value={String(opt.value)}>
                                    {opt.label}
                                  </option>
                                ))}
                              </select>
                            </Field>
                          );
                        }
                        if (field.type === 'zones') {
                          const textVal = typeof val === 'string' ? val : formatZonesText(val);
                          return (
                            <Field key={field.key} label={field.label} hint={field.help}>
                              <input
                                className="sf-field font-code"
                                placeholder="95000-95400; 96000-96500"
                                value={textVal}
                                onChange={e => patchDynamic({ [field.key]: e.target.value })}
                              />
                            </Field>
                          );
                        }
                        const isNum = field.type === 'int' || field.type === 'float';
                        return (
                          <Field key={field.key} label={field.label} hint={field.help}>
                            <input
                              type={isNum ? 'number' : 'text'}
                              min={field.min}
                              max={field.max}
                              step={field.step ?? (field.type === 'int' ? 1 : 'any')}
                              className="sf-field"
                              value={val === null || val === undefined ? '' : String(val)}
                              onChange={e => patchDynamic({ [field.key]: e.target.value })}
                            />
                          </Field>
                        );
                      })}
                    </div>
                  )}
                  {boolFields.length > 0 && (
                    <div className="flex flex-wrap gap-5 text-[13px] text-ink-2">
                      {boolFields.map(field => (
                        <label key={field.key} className="inline-flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={Boolean(dynValues[field.key])}
                            onChange={e => patchDynamic({ [field.key]: e.target.checked })}
                          />
                          <span>{field.label}</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="rounded border border-line p-3 space-y-3">
            <div className="text-[13px] font-semibold text-ink">{t('intraday.form.riskTitle')}</div>
            <div className="grid gap-3 md:grid-cols-4">
              <Field label={t('intraday.form.initialEquity')}>
                <input type="number" min={100} className="sf-field" value={draft.initial_equity} onChange={e => set('initial_equity', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maxLeverage')}>
                <input type="number" step="0.5" min={0.5} max={50} className="sf-field" value={draft.max_leverage} onChange={e => set('max_leverage', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.riskPerTrade')}>
                <input type="number" min={1} className="sf-field" value={draft.risk_per_trade} onChange={e => set('risk_per_trade', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maxDailyLoss')}>
                <input type="number" min={1} className="sf-field" value={draft.max_daily_loss} onChange={e => set('max_daily_loss', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.maxTrades')}>
                <input type="number" min={1} className="sf-field" value={draft.max_trades_per_day} onChange={e => set('max_trades_per_day', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.commissionBps')}>
                <input type="number" step="0.5" min={0} className="sf-field" value={draft.commission_bps} onChange={e => set('commission_bps', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.slippageBps')}>
                <input type="number" step="0.5" min={0} className="sf-field" value={draft.slippage_bps} onChange={e => set('slippage_bps', e.target.value)} />
              </Field>
              <Field label={t('intraday.form.fundingBps')}>
                <input type="number" step="0.5" min={0} className="sf-field" value={draft.funding_bps_per_8h} onChange={e => set('funding_bps_per_8h', e.target.value)} />
              </Field>
            </div>
            <details className="pt-1">
              <summary className="cursor-pointer text-[12px] text-ink-3 select-none">{t('intraday.form.advancedContract')}</summary>
              <div className="mt-2 grid gap-3 md:grid-cols-4">
                <Field label={t('intraday.form.tickSize')}>
                  <input className="sf-field" value={draft.tick_size} onChange={e => set('tick_size', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.pointValue')}>
                  <input className="sf-field" value={draft.point_value} onChange={e => set('point_value', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.slippageTicks')}>
                  <input className="sf-field" value={draft.slippage_ticks} onChange={e => set('slippage_ticks', e.target.value)} />
                </Field>
                <Field label={t('intraday.form.openingAvoid')}>
                  <input type="number" min={0} className="sf-field" value={draft.opening_avoidance_minutes} onChange={e => set('opening_avoidance_minutes', e.target.value)} />
                </Field>
              </div>
            </details>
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
                source: String((checked.coverage as Record<string, unknown> | undefined)?.bar_source ?? '1m'),
                bars: String(
                  (checked.coverage as Record<string, unknown> | undefined)?.exec_bars_est ??
                    (checked.coverage as Record<string, unknown> | undefined)?.bars_1m ??
                    '--',
                ),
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

const IntradayNextStepGuide: React.FC<{
  record: RunRecord<IntradaySpec>;
  liveStrategyIds?: ReadonlySet<string>;
  onReuseRecord: (record: RunRecord<IntradaySpec>, overrides: Record<string, unknown>) => void;
}> = ({ record, liveStrategyIds, onReuseRecord }) => {
  const { t } = useI18n();
  const s = (record.summary ?? {}) as IntradaySummary;
  const spec = record.spec;
  const params = (spec.params ?? {}) as Record<string, unknown>;
  const trades = typeof s.trades === 'number' ? s.trades : 0;
  const pnl = typeof s.total_net_pnl === 'number' ? s.total_net_pnl : 0;
  const pf = typeof s.profit_factor === 'number' ? s.profit_factor : null;
  const comm = typeof s.total_commission === 'number' ? s.total_commission : 0;
  const divTf =
    typeof params.divergence_timeframe_minutes === 'number'
      ? params.divergence_timeframe_minutes
      : spec.exec_timeframe_minutes;
  const triggerMode = params.trigger_mode === 'close' ? 'close' : 'trade';
  const nextDiv = divTf >= 60 ? 15 : divTf >= 15 ? 5 : 1;
  const positive = trades >= 4 && pnl > 0 && (pf === null || pf > 1.0);
  const tone = positive ? 'up' : trades === 0 || trades <= 3 ? 'warn' : 'tide';
  const isLive = !!liveStrategyIds?.has(record.record_id) || !!liveStrategyIds?.has(spec.strategy_id);

  const diagnosis =
    trades === 0
      ? t('intraday.guide.diagEmpty', { nextDiv })
      : trades <= 3 && spec.strategy_id === 'divergence_reversal' && divTf >= 60
      ? t('intraday.guide.diagSparseDiv', { trades, divTf, nextDiv })
      : trades <= 3
      ? t('intraday.guide.diagSparse', { trades })
      : positive
      ? t('intraday.guide.diagPositive', { trades, pf: pf ?? '--', pnl })
      : t('intraday.guide.diagNegative', { trades, pnl, comm });

  const retestLabel =
    spec.strategy_id === 'divergence_reversal' && trades <= 3 && divTf > nextDiv
      ? t('intraday.guide.retryTuneDiv', { nextDiv })
      : positive && triggerMode === 'trade'
      ? t('intraday.guide.retryStrictClose')
      : t('intraday.guide.retryVariant');

  const retestOverrides: Record<string, unknown> =
    spec.strategy_id === 'divergence_reversal' && trades <= 3 && divTf > nextDiv
      ? {
          exec_timeframe_minutes: Math.min(spec.exec_timeframe_minutes, nextDiv),
          divergence_timeframe_minutes: nextDiv,
        }
      : positive && triggerMode === 'trade'
      ? { trigger_mode: 'close' }
      : { trigger_mode: triggerMode === 'trade' ? 'close' : 'trade' };

  const actionsList: NextStepAction[] = [
    {
      label: retestLabel,
      primary: true,
      onClick: () => onReuseRecord(record, retestOverrides),
    },
    {
      label: t('intraday.guide.toHypothesis'),
      onClick: () =>
        jumpGuidedWorkflow(
          {
            ideaText: t('intraday.guide.ideaSummary', {
              name: record.name,
              symbol: spec.symbol,
              tf: spec.exec_timeframe_minutes,
              trades,
              pf: pf ?? '--',
              pnl,
            }),
            hypothesisId: record.hypothesis_id ?? null,
            statement: t('intraday.guide.revStatement', {
              symbol: spec.symbol,
              strategy: spec.strategy_id,
              tf: spec.exec_timeframe_minutes,
            }),
            direction: 'both',
            target: 'hypothesis_revision',
            rationale: diagnosis,
            missingItems: [],
            suggestions: [],
            prefill: {
              kind: 'strategy',
              frequency: 'intraday',
              shape: 'event',
              direction: 'both',
              statement: t('intraday.guide.revStatement', {
                symbol: spec.symbol,
                strategy: spec.strategy_id,
                tf: spec.exec_timeframe_minutes,
              }),
              mechanism: t('intraday.guide.revMechanism', {
                id: record.record_id,
                start: spec.start,
                end: spec.end,
                trades,
                pf: pf ?? '--',
                pnl,
                comm,
              }),
              falsification: t('intraday.guide.revFalsification'),
              supersedes: record.hypothesis_id ?? '',
            },
            mode: 'rule_fallback',
            model: null,
            updatedAt: new Date().toISOString(),
            sourceRecord: { id: record.record_id, stage: 'intraday', verdict: `PnL ${pnl}` },
            supersedesHypothesisId: record.hypothesis_id ?? null,
          },
          '#/research/validation',
        ),
    },
    {
      label: t('intraday.guide.toDiscovery'),
      onClick: () =>
        jumpGuidedWorkflow(
          {
            ideaText: record.name,
            hypothesisId: record.hypothesis_id ?? null,
            statement: t('intraday.guide.factorStatement', { symbol: spec.symbol, name: record.name }),
            direction: 'long',
            target: 'factor_proposal',
            rationale: diagnosis,
            missingItems: [],
            suggestions: [],
            prefill: {
              expression: 'cs_zscore(ret_7d)',
              direction: 'long',
              rationale: t('intraday.guide.factorRationale', {
                id: record.record_id,
                symbol: spec.symbol,
                strategy: spec.strategy_id,
                pnl,
                pf: pf ?? '--',
              }),
            },
            mode: 'rule_fallback',
            model: null,
            updatedAt: new Date().toISOString(),
            sourceRecord: { id: record.record_id, stage: 'intraday', verdict: `PnL ${pnl}` },
          },
          '#/research/discovery',
        ),
    },
    {
      label: t('intraday.guide.toIncubation'),
      disabled: !isLive,
      disabledReason: t('intraday.guide.notLiveHint'),
      onClick: () => {
        window.location.hash = '#/models/strategies';
      },
    },
  ];

  return (
    <NextStepGuide
      badge={t('intraday.guide.badge')}
      tone={tone}
      diagnosis={diagnosis}
      note={t('intraday.guide.note')}
      actions={actionsList}
    />
  );
};

export const IntradaySpecSection: React.FC<{
  guided?: GuidedWorkflowState | null;
  embedded?: boolean;
  liveStrategyIds?: ReadonlySet<string>;
}> = ({ guided, embedded = false, liveStrategyIds }) => {
  const { t } = useI18n();
  const { data: view, error, refresh } = useIntradaySpecs();
  const [open, setOpen] = useState(() => guided?.target === 'intraday_spec');
  const [reuseTrigger, setReuseTrigger] = useState<{ seq: number; prefill: Record<string, unknown> } | null>(null);

  useEffect(() => {
    if (guided?.target === 'intraday_spec') setOpen(true);
  }, [guided]);

  const running = anyBusy(view);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  const triggerReuse = (record: RunRecord<IntradaySpec>, overrides: Record<string, unknown> = {}) => {
    const prefill = buildIntradayPrefillFromRecord(record, '', overrides);
    setReuseTrigger(prev => ({ seq: (prev?.seq ?? 0) + 1, prefill }));
    setOpen(true);
    document.getElementById('intraday-form-anchor')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const intradayViews: RunViews = {
    summary: record => (
      <IntradaySummaryView
        record={record as RunRecord<IntradaySpec>}
        onReuse={r => triggerReuse(r)}
      />
    ),
    result: result => <IntradayResultDetail result={result} />,
    resultLabel: { show: t('intraday.section.showTrades'), hide: t('intraday.section.hideTrades') },
    nextStep: record => (
      <IntradayNextStepGuide
        record={record as RunRecord<IntradaySpec>}
        liveStrategyIds={liveStrategyIds}
        onReuseRecord={(r, over) => triggerReuse(r, over)}
      />
    ),
  };

  const body = (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-ink-2">
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="warn">{t('intraday.section.badge')}</Tag>
          <span>{t('intraday.section.scopeNote')}</span>
        </div>
        <button type="button" className="sf-btn sf-btn-secondary shrink-0" onClick={() => setOpen(v => !v)}>
          {open ? t('intraday.section.close') : t('intraday.section.open')}
        </button>
      </div>
      {open && (
        <div className="space-y-4 border-t border-b border-line py-4">
          <RunCostNotice view={view} />
          <IntradayFormView
            view={view}
            onProposed={() => void refresh()}
            guided={guided}
            reuseTrigger={reuseTrigger}
          />
        </div>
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
          quickApprove
          archivable
        />
      </div>
    </div>
  );

  if (embedded) {
    return (
      <div id="intraday-form-anchor" className="min-w-0">
        {body}
      </div>
    );
  }

  return (
    <div id="intraday-form-anchor">
      <Panel title={t('intraday.section.title')} meta={t('intraday.section.meta')}>
        {body}
      </Panel>
    </div>
  );
};
