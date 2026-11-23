import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, Lock, ShieldCheck } from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { useHypothesisRecords, useIntradaySpecs } from '../../hooks/useResearchObjects';
import { CHART } from '../../theme/chartPalette';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { jumpGuidedWorkflow, type GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import {
  allWizardSchemaFields,
  buildStrictIntradayBody,
  computeGateState,
  EMPTY_CONFIRMATION_STATE,
  emptyIntradayDraft,
  extractDraftValues,
  formatSymbolSources,
  formatZonesText,
  getEffectiveParamClass,
  isFieldApplicable,
  valuesRoughlyEqual,
  type ConfirmationState,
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
  type TeachingExample,
  type ValidationIssue,
  type WizardStepMeta,
  type WorkflowGateState,
} from '../../utils/intradaySpecs';
import { NO_DATA } from '../../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord, type RunResult } from '../../utils/runRecords';
import { LineChart } from '../market/charts';
import { NextStepGuide, type NextStepAction } from '../proposals/NextStepGuide';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag, type TagTone } from '../ui/Tag';
import { DynamicRuleBuilder } from './DynamicRuleBuilder';
import { IntradayParamField } from './IntradayParamField';
import { IntradayTeachingDrawer } from './IntradayTeachingDrawer';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions, type RunViews } from './RunRecordList';

const POLL_MS = 3000;

const STEP_IDS = [
  { step: 1, id: 'scope_data' },
  { step: 2, id: 'timeframes' },
  { step: 3, id: 'indicators_signal' },
  { step: 4, id: 'filters_location' },
  { step: 5, id: 'entry_exit' },
  { step: 6, id: 'sizing_risk' },
  { step: 7, id: 'costs_execution' },
  { step: 8, id: 'review_launch' },
] as const;

const GATE_TONES: Record<WorkflowGateState, TagTone> = {
  unconfigured: 'down',
  pending_confirmation: 'warn',
  validated: 'sim',
  ready: 'up',
  running: 'tide',
  done: 'up',
  failed: 'down',
};

const actions: RunActions = {
  approve: (id, body) =>
    apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) =>
    apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) =>
    apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) =>
    apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}`),
  archive: (id, body) =>
    apiFetch(`/api/research/intraday-specs/${encodeURIComponent(id)}/archive`, { method: 'POST', ...jsonBody(body) }),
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

function formatTradeTime(ms: unknown): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return NO_DATA;
  return new Date(ms).toISOString().slice(0, 16).replace('T', ' ');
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
    qty_step: inst.qty_step != null ? String(inst.qty_step) : undefined,
    min_qty: inst.min_qty != null ? String(inst.min_qty) : undefined,
    commission_per_unit: inst.commission_per_unit != null ? String(inst.commission_per_unit) : undefined,
    commission_bps: inst.commission_bps != null ? String(inst.commission_bps) : undefined,
    slippage_ticks: inst.slippage_ticks != null ? String(inst.slippage_ticks) : undefined,
    slippage_bps: inst.slippage_bps != null ? String(inst.slippage_bps) : undefined,
    funding_bps_per_8h: inst.funding_bps_per_8h != null ? String(inst.funding_bps_per_8h) : undefined,
    opening_avoidance_minutes:
      inst.opening_avoidance_minutes != null ? String(inst.opening_avoidance_minutes) : undefined,
    session_open_utc_minutes:
      inst.session_open_utc_minutes != null ? String(inst.session_open_utc_minutes) : '',
    session_close_utc_minutes:
      inst.session_close_utc_minutes != null ? String(inst.session_close_utc_minutes) : '',
    initial_equity: risk.initial_equity != null ? String(risk.initial_equity) : undefined,
    risk_is_fraction: typeof risk.risk_is_fraction === 'boolean' ? risk.risk_is_fraction : undefined,
    risk_per_trade: risk.risk_per_trade != null ? String(risk.risk_per_trade) : undefined,
    max_daily_loss: risk.max_daily_loss != null ? String(risk.max_daily_loss) : undefined,
    daily_profit_target: risk.daily_profit_target != null ? String(risk.daily_profit_target) : '',
    max_trades_per_day: risk.max_trades_per_day != null ? String(risk.max_trades_per_day) : undefined,
    max_leverage: risk.max_leverage != null ? String(risk.max_leverage) : '',
    max_total_position: risk.max_total_position != null ? String(risk.max_total_position) : undefined,
    slippage_limit_ticks: risk.slippage_limit_ticks != null ? String(risk.slippage_limit_ticks) : '',
    ...overrides,
  };
}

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
          <span>
            {t('intraday.summary.trades')}: <strong>{s.trades ?? '--'}</strong>
          </span>
          <span>
            {t('intraday.summary.winRate')}: <strong>{wr}</strong>
          </span>
          <span>
            {t('intraday.summary.pf')}: <strong>{s.profit_factor ?? '--'}</strong>
          </span>
          <span>
            {t('intraday.summary.meanR')}: <strong>{s.mean_r ?? '--'}</strong>
          </span>
          <span>
            {t('intraday.summary.netPnl')}:{' '}
            <strong className={pnl !== null && pnl >= 0 ? 'text-up' : 'text-down'}>
              {pnl ?? '--'} ({ret !== null ? `${ret}%` : '--'})
            </strong>
          </span>
          <span>
            {t('intraday.summary.maxDd')}: <strong>{s.max_drawdown_pct ?? '--'}%</strong>
          </span>
          <span>
            {t('intraday.summary.sharpe')}: <strong>{s.daily_sharpe ?? '--'}</strong>
          </span>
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
  const snapshot = (result.config_snapshot ?? result.spec ?? null) as Record<string, unknown> | null;
  const stratVer = typeof result.strategy_version === 'string' ? result.strategy_version : null;
  const dataVer = typeof result.data_version === 'string' ? result.data_version : null;
  const specSha = typeof result.spec_sha256 === 'string' ? result.spec_sha256 : null;
  const blocked = s.blocked_counts
    ? Object.entries(s.blocked_counts).filter(([, v]) => typeof v === 'number' && v > 0)
    : [];

  return (
    <div className="space-y-3 rounded border border-line p-3 text-[13px]">
      <div className="flex flex-wrap gap-3 text-[12px] text-ink-3 tabular-nums">
        <span>
          {t('intraday.summary.commission')}: {s.total_commission ?? 0}
        </span>
        <span>
          {t('intraday.summary.slippage')}: {s.total_slippage ?? 0}
        </span>
        <span>
          {t('intraday.summary.funding')}: {s.total_funding ?? 0}
        </span>
        {s.exit_reasons && (
          <span>
            {t('intraday.summary.exits')}:{' '}
            {Object.entries(s.exit_reasons)
              .map(([k, v]) => `${k}=${v}`)
              .join(' · ')}
          </span>
        )}
      </div>

      {(stratVer || dataVer || specSha || blocked.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-code text-ink-3">
          {stratVer && <Tag tone="neutral">{t('intraday.wizard.tagStrategyVer', { ver: stratVer })}</Tag>}
          {dataVer && <Tag tone="neutral">{t('intraday.wizard.tagDataVer', { ver: dataVer })}</Tag>}
          {specSha && <Tag tone="neutral">{t('intraday.wizard.tagSpecSha', { sha: specSha.slice(0, 12) })}</Tag>}
          {blocked.map(([k, v]) => (
            <Tag key={k} tone="warn">
              {t('intraday.wizard.tagBlocked', { key: k, val: v })}
            </Tag>
          ))}
        </div>
      )}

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
                  <td className="whitespace-nowrap font-code text-[12px]" title="UTC">
                    {formatTradeTime(tr.entry_ts)}
                  </td>
                  <td className="whitespace-nowrap font-code text-[12px]" title="UTC">
                    {formatTradeTime(tr.exit_ts)}
                  </td>
                  <td className="font-code text-[12px]">{tr.tag}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {snapshot && (
        <details className="rounded border border-line bg-inset/40 p-2.5">
          <summary className="cursor-pointer text-[12px] font-semibold text-ink-2 select-none">
            {t('intraday.wizard.snapshotSummary')}
          </summary>
          <pre className="mt-2 max-h-64 overflow-auto text-[11px] font-code text-ink-2">
            {JSON.stringify(snapshot, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
};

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
  const fallbackSteps: WizardStepMeta[] = STEP_IDS.map(s => ({
    step: s.step,
    id: s.id,
    title: t(`intraday.wizard.steps.step${s.step}Title` as MessageKey),
    subtitle: t(`intraday.wizard.steps.step${s.step}Sub` as MessageKey),
  }));
  const wizardSteps = form?.wizard_steps && form.wizard_steps.length > 0 ? form.wizard_steps : fallbackSteps;
  const teachingExamples = form?.teaching_examples ?? [];
  const hypotheses = openHypotheses(useHypothesisRecords().data);

  const [currentStep, setCurrentStep] = useState<number>(1);
  const [draft, setDraft] = useState<IntradayDraft>(() => emptyIntradayDraft());
  const [rawTexts, setRawTexts] = useState<Record<string, string>>({});
  const [confirmations, setConfirmations] = useState<ConfirmationState>(EMPTY_CONFIRMATION_STATE);
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);
  const [appliedReuseSeq, setAppliedReuseSeq] = useState<number>(0);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [backendIssues, setBackendIssues] = useState<ValidationIssue[]>([]);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const activeStrategy = strategies.find(s => s.strategy_id === draft.strategy_id) ?? strategies[0];
  const selectedMeta = symbols.find(s => s.symbol === draft.symbol);

  const clearValidationState = () => {
    setChecked(null);
    setError(null);
    setBackendIssues([]);
    setDone(null);
  };

  const resetConfirmations = (keys?: string[]) => {
    if (!keys) {
      setConfirmations(EMPTY_CONFIRMATION_STATE);
      return;
    }
    setConfirmations(prev => {
      const nextManual = { ...prev.manual };
      const nextRec = { ...prev.recommended };
      for (const k of keys) {
        delete nextManual[k];
        delete nextRec[k];
      }
      return { manual: nextManual, recommended: nextRec };
    });
  };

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
    const riskObj =
      typeof p.risk === 'object' && p.risk !== null ? (p.risk as Record<string, unknown>) : {};

    setDraft(prev => {
      const nextExec =
        typeof p.exec_timeframe_minutes === 'number' ? p.exec_timeframe_minutes : prev.exec_timeframe_minutes;
      const nextStrat = stratId ?? prev.strategy_id;
      const strOr = (val: unknown, fallback: string) =>
        val !== undefined && val !== null && String(val).trim() ? String(val) : fallback;
      const strOrNullable = (val: unknown, fallback: string) => {
        if (val === null) return '';
        if (val !== undefined) return String(val);
        return fallback;
      };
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
      const prof = matchedMeta?.instrument_profile;
      const tickOverride = strOr(p.tick_size ?? instObj.tick_size, '');
      const pvOverride = strOr(p.point_value ?? instObj.point_value, '');
      const qStepOverride = strOr(p.qty_step ?? instObj.qty_step, '');
      const minQOverride = strOr(p.min_qty ?? instObj.min_qty, '');
      return {
        ...prev,
        name: strOr(p.name, prev.name),
        symbol: matchedMeta ? matchedMeta.symbol : wantedSym || fallbackMeta?.symbol || prev.symbol,
        start: strOr(p.start, fallbackMeta?.start ?? prev.start),
        end: strOr(p.end, fallbackMeta?.end ?? prev.end),
        strategy_id: nextStrat,
        exec_timeframe_minutes: nextExec,
        divergence_timeframe_minutes: Number(
          mergedDyn.divergence_timeframe_minutes ?? prev.divergence_timeframe_minutes,
        ),
        dynamic_params: mergedDyn,
        preset_resistance_text: strOr(p.preset_resistance_text, prev.preset_resistance_text),
        preset_support_text: strOr(p.preset_support_text, prev.preset_support_text),
        tick_size: tickOverride || (prof?.tick_size != null ? String(prof.tick_size) : prev.tick_size),
        point_value: pvOverride || (prof?.point_value != null ? String(prof.point_value) : prev.point_value),
        qty_step: qStepOverride || (prof?.qty_step != null ? String(prof.qty_step) : prev.qty_step),
        min_qty: minQOverride || (prof?.min_qty != null ? String(prof.min_qty) : prev.min_qty),
        commission_per_unit: strOr(p.commission_per_unit ?? instObj.commission_per_unit, prev.commission_per_unit),
        commission_bps: strOr(p.commission_bps ?? instObj.commission_bps, prev.commission_bps),
        slippage_ticks: strOr(p.slippage_ticks ?? instObj.slippage_ticks, prev.slippage_ticks),
        slippage_bps: strOr(p.slippage_bps ?? instObj.slippage_bps, prev.slippage_bps),
        funding_bps_per_8h: strOr(p.funding_bps_per_8h ?? instObj.funding_bps_per_8h, prev.funding_bps_per_8h),
        opening_avoidance_minutes: strOr(
          p.opening_avoidance_minutes ?? instObj.opening_avoidance_minutes,
          prev.opening_avoidance_minutes,
        ),
        session_open_utc_minutes: strOrNullable(
          p.session_open_utc_minutes !== undefined ? p.session_open_utc_minutes : instObj.session_open_utc_minutes,
          prev.session_open_utc_minutes,
        ),
        session_close_utc_minutes: strOrNullable(
          p.session_close_utc_minutes !== undefined ? p.session_close_utc_minutes : instObj.session_close_utc_minutes,
          prev.session_close_utc_minutes,
        ),
        initial_equity: strOr(p.initial_equity ?? riskObj.initial_equity, prev.initial_equity),
        risk_is_fraction:
          typeof (p.risk_is_fraction ?? riskObj.risk_is_fraction) === 'boolean'
            ? Boolean(p.risk_is_fraction ?? riskObj.risk_is_fraction)
            : prev.risk_is_fraction,
        risk_per_trade: strOr(p.risk_per_trade ?? riskObj.risk_per_trade, prev.risk_per_trade),
        max_daily_loss: strOr(p.max_daily_loss ?? riskObj.max_daily_loss, prev.max_daily_loss),
        daily_profit_target: strOrNullable(
          p.daily_profit_target !== undefined ? p.daily_profit_target : riskObj.daily_profit_target,
          prev.daily_profit_target,
        ),
        max_trades_per_day: strOr(p.max_trades_per_day ?? riskObj.max_trades_per_day, prev.max_trades_per_day),
        max_leverage: strOrNullable(
          p.max_leverage !== undefined ? p.max_leverage : riskObj.max_leverage,
          prev.max_leverage,
        ),
        max_total_position: strOr(p.max_total_position ?? riskObj.max_total_position, prev.max_total_position),
        slippage_limit_ticks: strOrNullable(
          p.slippage_limit_ticks !== undefined ? p.slippage_limit_ticks : riskObj.slippage_limit_ticks,
          prev.slippage_limit_ticks,
        ),
        hypothesis_id:
          hypothesisOverride !== undefined
            ? hypothesisOverride ?? ''
            : typeof p.hypothesis_id === 'string'
            ? p.hypothesis_id
            : prev.hypothesis_id,
      };
    });
    setRawTexts({});
    resetConfirmations();
    clearValidationState();
  };

  useEffect(() => {
    if (symbols.length > 0 && !draft.symbol) {
      const first = symbols[0];
      const prof = first.instrument_profile;
      setDraft(prev => ({
        ...prev,
        symbol: first.symbol,
        tick_size: prof?.tick_size != null ? String(prof.tick_size) : prev.tick_size,
        point_value: prof?.point_value != null ? String(prof.point_value) : prev.point_value,
        qty_step: prof?.qty_step != null ? String(prof.qty_step) : prev.qty_step,
        min_qty: prof?.min_qty != null ? String(prof.min_qty) : prev.min_qty,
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
    setCurrentStep(1);
  }, [guided, symbols, strategies, activeStrategy, appliedGuideKey]);

  useEffect(() => {
    if (!reuseTrigger || reuseTrigger.seq <= appliedReuseSeq) return;
    if (strategies.length === 0) return;
    applyPrefillMap(reuseTrigger.prefill);
    setAppliedReuseSeq(reuseTrigger.seq);
    setCurrentStep(1);
  }, [reuseTrigger, appliedReuseSeq, strategies]);

  const { flat: allValues, instrument: instVals, risk: riskVals } = useMemo(
    () => extractDraftValues(draft, activeStrategy),
    [draft, activeStrategy],
  );

  const gate = useMemo(
    () =>
      computeGateState(draft, form, activeStrategy, confirmations, {
        backendChecked: checked !== null,
      }),
    [draft, form, activeStrategy, confirmations, checked],
  );

  const allFields = useMemo(() => allWizardSchemaFields(form, activeStrategy), [form, activeStrategy]);

  const updateFieldValue = (field: ParamSchemaField, nextVal: unknown, rawText?: string) => {
    clearValidationState();
    if (rawText !== undefined) {
      setRawTexts(prev => ({ ...prev, [field.key]: rawText }));
    } else {
      setRawTexts(prev => {
        const copy = { ...prev };
        delete copy[field.key];
        return copy;
      });
    }

    if (field.scope === 'spec') {
      if (field.key === 'symbol') {
        const sym = String(nextVal);
        const m = symbols.find(s => s.symbol === sym);
        const prof = m?.instrument_profile;
        setDraft(prev => ({
          ...prev,
          symbol: sym,
          start: m?.start ?? prev.start,
          end: m?.end ?? prev.end,
          tick_size: prof?.tick_size != null ? String(prof.tick_size) : '',
          point_value: prof?.point_value != null ? String(prof.point_value) : prev.point_value,
          qty_step: prof?.qty_step != null ? String(prof.qty_step) : '',
          min_qty: prof?.min_qty != null ? String(prof.min_qty) : '',
        }));
        resetConfirmations(['symbol', 'start', 'end', 'tick_size', 'point_value', 'qty_step', 'min_qty']);
        return;
      }
      if (field.key === 'strategy_id') {
        const nextId = String(nextVal) as IntradayStrategyId;
        const nextStrat = strategies.find(s => s.strategy_id === nextId);
        setDraft(prev => ({
          ...prev,
          strategy_id: nextId,
          dynamic_params: {
            ...(nextStrat?.default_params ?? {}),
            exec_timeframe_minutes: prev.exec_timeframe_minutes,
          },
        }));
        resetConfirmations();
        return;
      }
      if (field.key === 'exec_timeframe_minutes') {
        const nextExec = Number(nextVal);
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
          const curDiv = Number(prev.dynamic_params.divergence_timeframe_minutes ?? prev.divergence_timeframe_minutes);
          const nextDiv =
            curDiv < nextExec || curDiv % nextExec !== 0
              ? Math.max(nextExec, Math.ceil(curDiv / nextExec) * nextExec)
              : curDiv;
          return {
            ...prev,
            exec_timeframe_minutes: nextExec,
            divergence_timeframe_minutes: nextDiv,
            dynamic_params: {
              ...prev.dynamic_params,
              exec_timeframe_minutes: nextExec,
              ...(prev.strategy_id === 'divergence_reversal' ? { divergence_timeframe_minutes: nextDiv } : {}),
              ...(scaledInds ? { indicators: scaledInds } : {}),
            },
          };
        });
        resetConfirmations([
          'exec_timeframe_minutes',
          'divergence_timeframe_minutes',
          'htf_timeframe_minutes',
          'indicators',
        ]);
        return;
      }
      setDraft(prev => ({ ...prev, [field.key]: nextVal }));
      resetConfirmations([field.key]);
      return;
    }

    if (field.scope === 'instrument' || field.scope === 'risk') {
      if (field.key === 'risk_is_fraction') {
        setDraft(prev => ({ ...prev, risk_is_fraction: Boolean(nextVal) }));
        resetConfirmations(['risk_is_fraction', 'risk_per_trade']);
        return;
      }
      const strVal =
        rawText !== undefined
          ? rawText
          : nextVal === null || nextVal === undefined
          ? ''
          : String(nextVal);
      setDraft(prev => ({ ...prev, [field.key]: strVal }));
      resetConfirmations([field.key]);
      return;
    }

    setDraft(prev => ({
      ...prev,
      dynamic_params: { ...(activeStrategy?.default_params ?? {}), ...prev.dynamic_params, [field.key]: nextVal },
    }));
    resetConfirmations([field.key]);
  };

  const confirmManualField = (field: ParamSchemaField, confirmed: boolean) => {
    clearValidationState();
    const val = allValues[field.key];
    setConfirmations(prev => ({
      ...prev,
      manual: {
        ...prev.manual,
        [field.key]: {
          confirmed,
          value: val,
          confirmed_at: new Date().toISOString(),
        },
      },
    }));
  };

  const acceptRecommendedField = (field: ParamSchemaField) => {
    const recVal = field.recommended_value ?? field.default;
    const currentVal = allValues[field.key];
    if (!valuesRoughlyEqual(currentVal, recVal)) {
      const textOverride =
        field.type === 'zones'
          ? formatZonesText(recVal)
          : recVal === null || recVal === undefined
          ? ''
          : String(recVal);
      updateFieldValue(field, recVal, textOverride);
    } else {
      clearValidationState();
    }
    setConfirmations(prev => ({
      ...prev,
      recommended: {
        ...prev.recommended,
        [field.key]: {
          confirmed: true,
          status: 'accepted',
          recommended_value: recVal,
          value: recVal,
          confirmed_at: new Date().toISOString(),
        },
      },
    }));
  };

  const confirmModifiedRecommendedField = (field: ParamSchemaField) => {
    clearValidationState();
    const recVal = field.recommended_value ?? field.default;
    const currentVal = allValues[field.key];
    const same = valuesRoughlyEqual(currentVal, recVal);
    setConfirmations(prev => ({
      ...prev,
      recommended: {
        ...prev.recommended,
        [field.key]: {
          confirmed: true,
          status: same ? 'accepted' : 'modified',
          recommended_value: recVal,
          value: currentVal,
          confirmed_at: new Date().toISOString(),
        },
      },
    }));
  };

  const acceptAllRecommendedInStep = (stepFields: ParamSchemaField[]) => {
    clearValidationState();
    const nowIso = new Date().toISOString();
    const nextRecs: ConfirmationState['recommended'] = { ...confirmations.recommended };
    for (const f of stepFields) {
      const eff = getEffectiveParamClass(f, selectedMeta, allValues);
      if (eff !== 'recommended') continue;
      const recVal = f.recommended_value ?? f.default;
      const curVal = allValues[f.key];
      const same = valuesRoughlyEqual(curVal, recVal);
      nextRecs[f.key] = {
        confirmed: true,
        status: same ? 'accepted' : 'modified',
        recommended_value: recVal,
        value: curVal,
        confirmed_at: nowIso,
      };
    }
    setConfirmations(prev => ({ ...prev, recommended: nextRecs }));
  };

  const confirmAllManualInStep = (stepFields: ParamSchemaField[]) => {
    clearValidationState();
    const nowIso = new Date().toISOString();
    const nextMan: ConfirmationState['manual'] = { ...confirmations.manual };
    for (const f of stepFields) {
      const eff = getEffectiveParamClass(f, selectedMeta, allValues);
      if (eff !== 'manual') continue;
      nextMan[f.key] = {
        confirmed: true,
        value: allValues[f.key],
        confirmed_at: nowIso,
      };
    }
    setConfirmations(prev => ({ ...prev, manual: nextMan }));
  };

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setBackendIssues([]);
    setDone(null);
    try {
      const body = buildStrictIntradayBody(draft, form, activeStrategy, confirmations, dryRun);
      const res = await apiFetch('/api/research/intraday-specs', {
        method: 'POST',
        ...jsonBody(body),
      });
      if (!res.ok) {
        const rawErr = await res.json().catch(() => null);
        const ref = readRefusal(res.status, rawErr);
        const detailObj = rawErr && typeof rawErr === 'object' ? (rawErr as { detail?: unknown }).detail : null;
        const reportObj =
          detailObj && typeof detailObj === 'object'
            ? (detailObj as { report?: { validation_issues?: ValidationIssue[] } }).report
            : null;
        if (Array.isArray(reportObj?.validation_issues)) {
          setBackendIssues(reportObj.validation_issues);
        }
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

  const buildFieldWithDynamicOptions = (field: ParamSchemaField): ParamSchemaField => {
    if (field.key === 'symbol') {
      return {
        ...field,
        options: symbols.map(s => ({ value: s.symbol, label: s.symbol })),
      };
    }
    if (field.key === 'strategy_id') {
      return {
        ...field,
        options: strategies.map(s => ({
          value: s.strategy_id,
          label: `${s.name}${s.version ? ` [${s.version}]` : ''}`,
        })),
      };
    }
    if (field.key === 'hypothesis_id') {
      return {
        ...field,
        options: [
          { value: '', label: t('intraday.form.hypothesisNone') },
          ...hypotheses.map(h => ({
            value: h.hypothesis_id,
            label: `${h.hypothesis_id} · ${h.statement.slice(0, 40)}`,
          })),
        ],
      };
    }
    if (field.key === 'sequence_model_id') {
      return {
        ...field,
        options: [
          { value: '', label: t('intraday.form.sequenceNone') },
          ...sequenceModels.map(m => ({
            value: m.record_id,
            label: `${m.record_id} · ${m.symbol} ${m.timeframe_minutes}m · RankIC ${
              typeof m.oos_rank_ic_mean === 'number' ? m.oos_rank_ic_mean.toFixed(3) : '--'
            } (${m.start}..${m.end})`,
          })),
        ],
      };
    }
    return field;
  };

  const stepFields = useMemo(
    () =>
      allFields
        .filter(f => (f.step ?? 3) === currentStep && isFieldApplicable(f, allValues))
        .map(buildFieldWithDynamicOptions),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [allFields, currentStep, allValues, symbols, strategies, hypotheses, sequenceModels],
  );

  const stepStatus = gate.stepStatusByStep[currentStep];
  const stepHasIssues = (stepStatus?.issues.length ?? 0) > 0;
  const stepRecommendedPending = stepFields.filter(f => {
    if (getEffectiveParamClass(f, selectedMeta, allValues) !== 'recommended') return false;
    const e = confirmations.recommended[f.key];
    return !(e?.confirmed && valuesRoughlyEqual(e.value, allValues[f.key]));
  }).length;
  const stepManualPending = stepFields.filter(f => {
    if (getEffectiveParamClass(f, selectedMeta, allValues) !== 'manual') return false;
    const e = confirmations.manual[f.key];
    return !(e?.confirmed && valuesRoughlyEqual(e.value, allValues[f.key]));
  }).length;

  const canBackendCheck = gate.blockingIssues.length === 0 && gate.unconfirmedKeys.length === 0;
  const strictBodyPreview = useMemo(() => {
    if (currentStep !== 8) return null;
    return buildStrictIntradayBody(draft, form, activeStrategy, confirmations, true);
  }, [currentStep, draft, form, activeStrategy, confirmations]);

  const rtCostBps = 2.0 * (Number(instVals.commission_bps || 0) + Number(instVals.slippage_bps || 0));

  const renderFieldCard = (field: ParamSchemaField) => {
    if (field.type === 'rule_builder') {
      const ruleConfirmed =
        Boolean(confirmations.manual[field.key]?.confirmed) &&
        valuesRoughlyEqual(confirmations.manual[field.key]?.value, allValues[field.key]);
      const ruleIssues = gate.blockingIssues.filter(i => i.field === field.key);
      return (
        <div
          key={field.key}
          className={`md:col-span-2 rounded border p-3 space-y-3 ${
            ruleIssues.length > 0
              ? 'border-down/70 bg-down/5'
              : ruleConfirmed
              ? 'border-line bg-bg'
              : 'border-warn/60 bg-warn/5'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[13px] font-semibold text-ink">{field.label}</span>
              <Tag tone={ruleConfirmed ? 'up' : 'warn'}>
                {ruleConfirmed ? t('intraday.paramClass.manualConfirmed') : t('intraday.paramClass.manual')}
              </Tag>
            </div>
            <label className="inline-flex items-center gap-1.5 rounded border border-line bg-inset px-2.5 py-1 text-[12px] font-medium text-ink cursor-pointer">
              <input
                type="checkbox"
                disabled={ruleIssues.length > 0}
                checked={ruleConfirmed}
                onChange={e => confirmManualField(field, e.target.checked)}
              />
              <span>
                {ruleConfirmed ? t('intraday.wizard.ruleConfirmed') : t('intraday.wizard.ruleConfirm')}
              </span>
            </label>
          </div>
          {field.doc && (
            <p className="m-0 text-[12px] text-ink-3">
              {field.doc.what} — {field.doc.role} ({field.doc.pitfalls})
            </p>
          )}
          <DynamicRuleBuilder
            execTimeframeMinutes={draft.exec_timeframe_minutes}
            catalog={indicatorCatalog}
            value={{ ...(activeStrategy?.default_params ?? {}), ...draft.dynamic_params }}
            onChange={patch => {
              clearValidationState();
              setDraft(prev => ({
                ...prev,
                dynamic_params: { ...(activeStrategy?.default_params ?? {}), ...prev.dynamic_params, ...patch },
              }));
              resetConfirmations([field.key]);
            }}
          />
          {ruleIssues.map((iss, idx) => (
            <div key={idx} className="text-[12px] text-down font-medium">
              {t('intraday.paramClass.validationPrefix', { msg: iss.message })}
            </div>
          ))}
        </div>
      );
    }

    const fieldIssues = gate.blockingIssues.filter(i => i.field === field.key);
    const hasTakerVol = selectedMeta?.capabilities?.has_taker_buy_volume ?? false;
    const capabilityNote =
      field.key === 'enable_orderflow_confirm' && !hasTakerVol
        ? t('intraday.wizard.orderflowCapNote')
        : undefined;

    return (
      <IntradayParamField
        key={field.key}
        field={field}
        value={allValues[field.key]}
        rawText={rawTexts[field.key]}
        allValues={allValues}
        symbolMeta={selectedMeta}
        manualEntry={confirmations.manual[field.key]}
        recommendedEntry={confirmations.recommended[field.key]}
        issues={fieldIssues}
        capabilityNote={capabilityNote}
        onChangeValue={(v, raw) => updateFieldValue(field, v, raw)}
        onConfirmManual={ok => confirmManualField(field, ok)}
        onAcceptRecommended={() => acceptRecommendedField(field)}
        onConfirmModifiedRecommended={() => confirmModifiedRecommendedField(field)}
      />
    );
  };

  if (!form) {
    return <p className="m-0 text-[13px] text-ink-3">{t('common.research.reading')}</p>;
  }
  if (symbols.length === 0) {
    return <ErrorNotice>{t('intraday.form.noSymbols')}</ErrorNotice>;
  }

  return (
    <div className="space-y-4">
      {guided && guided.target === 'intraday_spec' && (
        <div className="sf-notice" data-tone="warn">
          <span className="min-w-0 break-words">
            {t('intraday.form.guidedBanner', { id: guided.sourceRecord?.id ?? guided.hypothesisId ?? '--' })}
          </span>
        </div>
      )}

      <IntradayTeachingDrawer
        examples={teachingExamples}
        onLoadExample={(ex: TeachingExample) => {
          applyPrefillMap(ex.payload as unknown as Record<string, unknown>);
          setCurrentStep(1);
        }}
      />

      <div className="rounded border border-line bg-inset/50 p-3 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12px] font-semibold text-ink">{t('intraday.wizard.gateLabel')}</span>
            <Tag tone={GATE_TONES[gate.state]}>
              {t(`intraday.wizard.states.${gate.state}` as MessageKey)}
            </Tag>
            {form.param_catalog_version && (
              <span className="text-[11px] font-code text-ink-4">
                {t('intraday.wizard.schemaVer', { ver: form.param_catalog_version })}
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[12px] tabular-nums text-ink-2">
            <span>
              {t('intraday.wizard.countAuto')}
              <strong>{gate.autoCount}</strong>
            </span>
            <span>
              {t('intraday.wizard.countManual')}
              <strong className={gate.manualConfirmed === gate.manualTotal ? 'text-up' : 'text-warn'}>
                {gate.manualConfirmed}/{gate.manualTotal}
              </strong>
            </span>
            <span>
              {t('intraday.wizard.countRec')}
              <strong className={gate.recommendedConfirmed === gate.recommendedTotal ? 'text-up' : 'text-sim'}>
                {gate.recommendedConfirmed}/{gate.recommendedTotal}
              </strong>
            </span>
            <span>
              {t('intraday.wizard.countIssues')}
              <strong className={gate.blockingIssues.length === 0 ? 'text-up' : 'text-down'}>
                {gate.blockingIssues.length}
              </strong>
            </span>
          </div>
        </div>

        <div className="grid gap-1.5 sm:grid-cols-4 lg:grid-cols-8">
          {wizardSteps.map(ws => {
            const st = gate.stepStatusByStep[ws.step];
            const isActive = ws.step === currentStep;
            const errCnt = st?.issues.length ?? 0;
            const pendingCnt =
              (st ? st.manualTotal - st.manualConfirmed : 0) +
              (st ? st.recommendedTotal - st.recommendedConfirmed : 0);
            return (
              <button
                key={ws.step}
                type="button"
                onClick={() => setCurrentStep(ws.step)}
                className={`text-left rounded border px-2 py-1.5 transition-colors ${
                  isActive
                    ? 'border-tide bg-tide/10 text-ink'
                    : errCnt > 0
                    ? 'border-down/50 bg-down/5 text-ink-2'
                    : st?.complete
                    ? 'border-up/40 bg-up/5 text-ink-2'
                    : 'border-line bg-bg text-ink-3 hover:text-ink'
                }`}
              >
                <div className="flex items-center justify-between gap-1 text-[11px] font-semibold">
                  <span>{t('intraday.wizard.stepPrefix', { n: ws.step })}</span>
                  {errCnt > 0 ? (
                    <span className="text-down">{t('intraday.wizard.stepErr', { n: errCnt })}</span>
                  ) : pendingCnt > 0 ? (
                    <span className="text-warn">{t('intraday.wizard.stepPending', { n: pendingCnt })}</span>
                  ) : (
                    <span className="text-up">✓</span>
                  )}
                </div>
                <div className="truncate text-[11px] mt-0.5">{ws.title}</div>
              </button>
            );
          })}
        </div>
      </div>

      {(() => {
        const metaStep = wizardSteps.find(w => w.step === currentStep) ?? fallbackSteps[currentStep - 1];
        return (
          <div className="rounded border border-line bg-bg p-4 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-2.5">
              <div>
                <h4 className="m-0 text-[14px] font-semibold text-ink">
                  {t('intraday.wizard.stepFullTitle', { n: metaStep.step, title: metaStep.title })}
                </h4>
                <p className="m-0 text-[12px] text-ink-3">{metaStep.subtitle}</p>
              </div>
              {currentStep < 8 && (
                <div className="flex flex-wrap gap-2">
                  {stepRecommendedPending > 0 && (
                    <button
                      type="button"
                      className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
                      onClick={() => acceptAllRecommendedInStep(stepFields)}
                    >
                      {t('intraday.wizard.acceptStepRecommended')} ({stepRecommendedPending})
                    </button>
                  )}
                  {stepManualPending > 0 && (
                    <button
                      type="button"
                      disabled={stepHasIssues}
                      className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
                      onClick={() => confirmAllManualInStep(stepFields)}
                    >
                      {t('intraday.wizard.confirmStepManual')} ({stepManualPending})
                    </button>
                  )}
                </div>
              )}
            </div>

            {currentStep === 1 && selectedMeta && (
              <div className="rounded border border-tide/40 bg-inset/40 p-3 space-y-2 text-[12px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-ink">
                    <span>{t('intraday.wizard.autoCardTitle', { symbol: selectedMeta.symbol })}</span>
                    <Tag tone="tide">{t('intraday.paramClass.auto')}</Tag>
                  </div>
                  {selectedMeta.data_version && (
                    <code className="text-[11px] font-code text-ink-3">
                      {t('intraday.wizard.dataVer', { ver: selectedMeta.data_version })}
                    </code>
                  )}
                </div>
                <div className="grid gap-2 md:grid-cols-3 text-ink-2">
                  <div>
                    {t('intraday.wizard.availSources')}
                    <strong>{formatSymbolSources(selectedMeta) ?? '--'}</strong>
                  </div>
                  <div>
                    {t('intraday.wizard.dateWindow')}
                    <strong>
                      {selectedMeta.start} ~ {selectedMeta.end}
                    </strong>
                  </div>
                  <div>
                    {t('intraday.wizard.strategyVer')}
                    <strong>{activeStrategy?.version ?? `${draft.strategy_id}/2.0`}</strong>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span>{t('intraday.wizard.capabilitiesLabel')}</span>
                  <Tag tone={selectedMeta.capabilities?.has_taker_buy_volume ? 'up' : 'warn'}>
                    {t('intraday.wizard.capOrderflow', {
                      val: selectedMeta.capabilities?.has_taker_buy_volume
                        ? t('intraday.wizard.capAvailable')
                        : t('intraday.wizard.capMissing'),
                    })}
                  </Tag>
                  <Tag tone={selectedMeta.capabilities?.has_spread ? 'up' : 'neutral'}>
                    {t('intraday.wizard.capSpread', {
                      val: selectedMeta.capabilities?.has_spread
                        ? t('intraday.wizard.capAvailable')
                        : t('intraday.wizard.capFixedSlippage'),
                    })}
                  </Tag>
                  <Tag tone={selectedMeta.instrument_profile?.auto_resolved ? 'tide' : 'warn'}>
                    {t('intraday.wizard.capProfile', {
                      val: selectedMeta.instrument_profile?.auto_resolved
                        ? t('intraday.wizard.capAutoProfile', {
                            source: selectedMeta.instrument_profile.source,
                            tick: String(selectedMeta.instrument_profile.tick_size ?? '--'),
                          })
                        : t('intraday.wizard.capUnknownProfile'),
                    })}
                  </Tag>
                </div>
              </div>
            )}

            {currentStep === 2 && (
              <div className="rounded border border-line bg-inset/40 p-3 space-y-1.5 text-[12px] text-ink-2">
                <div className="font-semibold text-ink">{t('intraday.wizard.mtfTitle')}</div>
                {draft.strategy_id === 'divergence_reversal' ? (
                  <ul className="m-0 pl-4 space-y-1">
                    <li>{t('intraday.wizard.mtfDivD1H1')}</li>
                    <li>
                      {t('intraday.wizard.mtfDivTf', {
                        tf: String(allValues.divergence_timeframe_minutes ?? 5),
                      })}
                    </li>
                    <li>{t('intraday.wizard.mtfDivExec', { tf: draft.exec_timeframe_minutes })}</li>
                  </ul>
                ) : (
                  <p className="m-0">{t('intraday.wizard.mtfGeneric', { tf: draft.exec_timeframe_minutes })}</p>
                )}
              </div>
            )}

            {currentStep === 3 && draft.strategy_id === 'generic_strategy' && sequenceModels.length > 0 && (
              <div className="rounded border border-tide/40 bg-inset/40 p-3 flex flex-wrap items-center justify-between gap-2 text-[12px]">
                <span className="text-ink-2">{t('intraday.form.sequenceHint')}</span>
                {!!allValues.sequence_model_id && (
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary py-1 px-2 text-[12px]"
                    onClick={() => {
                      const curL = Array.isArray(draft.dynamic_params.long_entry_rules)
                        ? (draft.dynamic_params.long_entry_rules as GenericRuleClause[])
                        : [];
                      const curS = Array.isArray(draft.dynamic_params.short_entry_rules)
                        ? (draft.dynamic_params.short_entry_rules as GenericRuleClause[])
                        : [];
                      const hasL = curL.some(r => r.left === 'ml_signal');
                      const hasS = curS.some(r => r.left === 'ml_signal');
                      setDraft(prev => ({
                        ...prev,
                        dynamic_params: {
                          ...prev.dynamic_params,
                          long_entry_rules: hasL
                            ? curL
                            : [...curL, { left: 'ml_signal', op: '>', right: 0.4, offset_atr: 0, offset_pct: 0 }],
                          short_entry_rules: hasS
                            ? curS
                            : [...curS, { left: 'ml_signal', op: '<', right: -0.4, offset_atr: 0, offset_pct: 0 }],
                        },
                      }));
                      resetConfirmations(['indicators']);
                      clearValidationState();
                    }}
                  >
                    {t('intraday.form.sequenceInjectBtn')}
                  </button>
                )}
              </div>
            )}

            {currentStep === 6 && (
              <div className="rounded border border-line bg-inset/40 p-3 text-[12px] text-ink-2 flex flex-wrap gap-4 tabular-nums">
                <span>
                  {t('intraday.wizard.riskSummary1R')}
                  <strong>
                    {riskVals.risk_is_fraction
                      ? t('intraday.wizard.riskFractionVal', {
                          pct: (Number(riskVals.risk_per_trade || 0) * 100).toFixed(2),
                          usd: (Number(riskVals.initial_equity || 0) * Number(riskVals.risk_per_trade || 0)).toFixed(0),
                        })
                      : `$${Number(riskVals.risk_per_trade || 0).toLocaleString()}`}
                  </strong>
                </span>
                <span>
                  {t('intraday.wizard.riskSummaryDaily')}
                  <strong>${Number(riskVals.max_daily_loss || 0).toLocaleString()}</strong>
                  {!riskVals.risk_is_fraction && Number(riskVals.risk_per_trade) > 0 && (
                    <span className="text-ink-3">
                      {t('intraday.wizard.riskDailyR', {
                        r: (Number(riskVals.max_daily_loss) / Number(riskVals.risk_per_trade)).toFixed(1),
                      })}
                    </span>
                  )}
                </span>
                <span>
                  {t('intraday.wizard.riskSummaryLev')}
                  <strong>
                    {riskVals.max_leverage != null
                      ? t('intraday.wizard.riskLevVal', {
                          cap: (Number(riskVals.initial_equity || 0) * Number(riskVals.max_leverage)).toLocaleString(),
                          lev: String(riskVals.max_leverage),
                        })
                      : t('intraday.wizard.riskNoLev')}
                  </strong>
                </span>
              </div>
            )}

            {currentStep === 7 && (
              <div className="rounded border border-line bg-inset/40 p-3 text-[12px] text-ink-2 flex flex-wrap gap-4 tabular-nums">
                <span>
                  {t('intraday.wizard.costSummaryRt')}
                  <strong className={rtCostBps > 0 ? 'text-ink' : 'text-warn'}>
                    {t('intraday.wizard.costRtVal', {
                      bps: rtCostBps.toFixed(1),
                      pct: (rtCostBps / 100).toFixed(3),
                    })}
                  </strong>
                </span>
                <span>
                  {t('intraday.wizard.costSummaryFixed')}
                  <strong>{String(instVals.slippage_ticks ?? 0)} ticks</strong>{' '}
                  {t('intraday.wizard.costGatePrefix')}
                  <strong>
                    {riskVals.slippage_limit_ticks != null
                      ? `${riskVals.slippage_limit_ticks} ticks`
                      : t('intraday.wizard.costNoLimit')}
                  </strong>
                  )
                </span>
              </div>
            )}

            {currentStep < 8 && <div className="grid gap-3 md:grid-cols-2">{stepFields.map(renderFieldCard)}</div>}

            {currentStep === 8 && (
              <div className="space-y-4">
                {gate.blockingIssues.length > 0 && (
                  <div className="rounded border border-down/60 bg-down/5 p-3 space-y-1.5 text-[12px]">
                    <div className="flex items-center gap-1.5 font-semibold text-down">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      <span>{t('intraday.wizard.blockingTitle', { n: gate.blockingIssues.length })}</span>
                    </div>
                    <ul className="m-0 pl-4 space-y-1">
                      {gate.blockingIssues.map((iss, idx) => (
                        <li key={idx} className="flex flex-wrap items-center justify-between gap-2">
                          <span>
                            {t('intraday.wizard.issueLoc', {
                              step: iss.step,
                              field: iss.field,
                              msg: iss.message,
                            })}
                          </span>
                          <button
                            type="button"
                            className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                            onClick={() => setCurrentStep(iss.step)}
                          >
                            {t('intraday.wizard.goFix')}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {gate.unconfirmedKeys.length > 0 && (
                  <div className="rounded border border-warn/60 bg-warn/5 p-3 space-y-1.5 text-[12px]">
                    <div className="flex items-center gap-1.5 font-semibold text-ink">
                      <Lock className="w-4 h-4 text-warn shrink-0" />
                      <span>{t('intraday.wizard.unconfirmedTitle', { n: gate.unconfirmedKeys.length })}</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {allFields
                        .filter(f => gate.unconfirmedKeys.includes(f.key))
                        .map(f => (
                          <button
                            key={f.key}
                            type="button"
                            onClick={() => setCurrentStep(f.step ?? 1)}
                            className="rounded border border-warn/50 bg-bg px-2 py-0.5 text-[11px] hover:border-tide"
                          >
                            {t('intraday.wizard.unconfirmedChip', {
                              step: f.step ?? 1,
                              label: f.label,
                              key: f.key,
                            })}
                          </button>
                        ))}
                    </div>
                  </div>
                )}

                {gate.blockingIssues.length === 0 && gate.unconfirmedKeys.length === 0 && (
                  <div className="rounded border border-up/50 bg-up/5 p-3 flex items-center gap-2 text-[12px] text-ink">
                    <CheckCircle2 className="w-4 h-4 text-up shrink-0" />
                    <span>
                      {t('intraday.wizard.allConfirmedBanner', {
                        auto: gate.autoCount,
                        manual: gate.manualTotal,
                        rec: gate.recommendedTotal,
                      })}
                    </span>
                  </div>
                )}

                <div className="grid gap-3 md:grid-cols-3 text-[12px]">
                  <div className="rounded border border-tide/40 bg-inset/40 p-3 space-y-1.5">
                    <div className="font-semibold text-ink flex items-center justify-between">
                      <span>{t('intraday.wizard.auditAuto')}</span>
                      <Tag tone="tide">{t('intraday.wizard.itemCount', { n: gate.autoCount })}</Tag>
                    </div>
                    <div className="max-h-56 overflow-auto space-y-1">
                      <div>
                        <code>symbol</code>: <strong>{selectedMeta?.symbol ?? '--'}</strong> (
                        {selectedMeta?.sources?.join('/')})
                      </div>
                      <div>
                        <code>data_version</code>: <strong>{selectedMeta?.data_version ?? '--'}</strong>
                      </div>
                      <div>
                        <code>strategy_version</code>:{' '}
                        <strong>{activeStrategy?.version ?? `${draft.strategy_id}/2.0`}</strong>
                      </div>
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, selectedMeta, allValues) === 'auto',
                        )
                        .map(f => (
                          <div key={f.key} className="border-t border-line/40 pt-1">
                            <code>{f.key}</code> = <strong>{JSON.stringify(allValues[f.key])}</strong>
                          </div>
                        ))}
                    </div>
                  </div>

                  <div className="rounded border border-line bg-inset/40 p-3 space-y-1.5">
                    <div className="font-semibold text-ink flex items-center justify-between">
                      <span>{t('intraday.wizard.auditManual')}</span>
                      <Tag tone={gate.manualConfirmed === gate.manualTotal ? 'up' : 'warn'}>
                        {gate.manualConfirmed}/{gate.manualTotal}
                      </Tag>
                    </div>
                    <div className="max-h-56 overflow-auto space-y-1">
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, selectedMeta, allValues) === 'manual',
                        )
                        .map(f => {
                          const ok =
                            Boolean(confirmations.manual[f.key]?.confirmed) &&
                            valuesRoughlyEqual(confirmations.manual[f.key]?.value, allValues[f.key]);
                          return (
                            <div
                              key={f.key}
                              className="flex items-center justify-between gap-2 border-t border-line/40 pt-1"
                            >
                              <span className="truncate">
                                <code>{f.key}</code>:{' '}
                                <strong>
                                  {f.type === 'rule_builder'
                                    ? t('intraday.wizard.auditIndicatorsCount', {
                                        n: (allValues.indicators as unknown[])?.length ?? 0,
                                      })
                                    : JSON.stringify(allValues[f.key])}
                                </strong>
                              </span>
                              <button
                                type="button"
                                className={`text-[11px] shrink-0 ${ok ? 'text-up' : 'text-warn underline'}`}
                                onClick={() => setCurrentStep(f.step ?? 1)}
                              >
                                {ok ? t('intraday.wizard.auditConfirmed') : t('intraday.wizard.auditGoConfirm')}
                              </button>
                            </div>
                          );
                        })}
                    </div>
                  </div>

                  <div className="rounded border border-line bg-inset/40 p-3 space-y-1.5">
                    <div className="font-semibold text-ink flex items-center justify-between">
                      <span>{t('intraday.wizard.auditRec')}</span>
                      <Tag tone={gate.recommendedConfirmed === gate.recommendedTotal ? 'up' : 'sim'}>
                        {gate.recommendedConfirmed}/{gate.recommendedTotal}
                      </Tag>
                    </div>
                    <div className="max-h-56 overflow-auto space-y-1">
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, selectedMeta, allValues) === 'recommended',
                        )
                        .map(f => {
                          const entry = confirmations.recommended[f.key];
                          const ok =
                            Boolean(entry?.confirmed) && valuesRoughlyEqual(entry?.value, allValues[f.key]);
                          return (
                            <div
                              key={f.key}
                              className="flex items-center justify-between gap-2 border-t border-line/40 pt-1"
                            >
                              <span className="truncate">
                                <code>{f.key}</code>: <strong>{JSON.stringify(allValues[f.key])}</strong>
                              </span>
                              <button
                                type="button"
                                className={`text-[11px] shrink-0 ${ok ? 'text-up' : 'text-sim underline'}`}
                                onClick={() => setCurrentStep(f.step ?? 1)}
                              >
                                {ok
                                  ? entry?.status === 'modified'
                                    ? t('intraday.wizard.auditModified')
                                    : t('intraday.wizard.auditAccepted')
                                  : t('intraday.wizard.auditPending')}
                              </button>
                            </div>
                          );
                        })}
                    </div>
                  </div>
                </div>

                {strictBodyPreview && (
                  <details className="rounded border border-line bg-inset/40 p-2.5">
                    <summary className="cursor-pointer text-[12px] font-semibold text-ink-2 select-none">
                      {t('intraday.wizard.jsonPreview')}
                    </summary>
                    <pre className="mt-2 max-h-60 overflow-auto text-[11px] font-code text-ink-2">
                      {JSON.stringify(strictBodyPreview, null, 2)}
                    </pre>
                  </details>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    className="sf-btn sf-btn-secondary"
                    disabled={busy !== null || !canBackendCheck}
                    onClick={() => void send(true)}
                  >
                    <ShieldCheck className="w-4 h-4" aria-hidden="true" />
                    <span>
                      {busy === 'check' ? t('intraday.wizard.backendChecking') : t('intraday.wizard.backendCheck')}
                    </span>
                  </button>
                  <button
                    type="button"
                    className="sf-btn sf-btn-action"
                    disabled={busy !== null || !canBackendCheck || checked === null}
                    onClick={() => void send(false)}
                  >
                    {busy === 'propose' ? t('intraday.wizard.submitting') : t('intraday.wizard.submitReady')}
                  </button>
                  {!canBackendCheck && (
                    <span className="text-[12px] text-warn">{t('intraday.wizard.needClearBeforeCheck')}</span>
                  )}
                  {canBackendCheck && checked === null && (
                    <span className="text-[12px] text-ink-3">{t('intraday.wizard.needCheckBeforeSubmit')}</span>
                  )}
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              <button
                type="button"
                className="sf-btn sf-btn-secondary"
                disabled={currentStep <= 1}
                onClick={() => setCurrentStep(s => Math.max(1, s - 1))}
              >
                <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                <span>{t('intraday.wizard.prevStep')}</span>
              </button>
              <span className="text-[12px] text-ink-3">
                {t('intraday.wizard.stepOf', { cur: currentStep, total: wizardSteps.length })}
              </span>
              <button
                type="button"
                className="sf-btn sf-btn-secondary"
                disabled={currentStep >= wizardSteps.length}
                onClick={() => setCurrentStep(s => Math.min(wizardSteps.length, s + 1))}
              >
                <span>{t('intraday.wizard.nextStep')}</span>
                <ChevronRight className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          </div>
        );
      })()}

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {backendIssues.length > 0 && (
        <div className="rounded border border-down/50 bg-down/5 p-2.5 text-[12px] space-y-1">
          {backendIssues.map((iss, i) => (
            <div key={i} className="flex items-center justify-between gap-2">
              <span>{t('intraday.wizard.issueLoc', { step: iss.step, field: iss.field, msg: iss.message })}</span>
              <button
                type="button"
                className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                onClick={() => setCurrentStep(iss.step || 1)}
              >
                {t('intraday.wizard.locate')}
              </button>
            </div>
          ))}
        </div>
      )}
      {checked && (
        <p className="m-0 text-[13px] text-up font-medium">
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
      {done && <p className="m-0 text-[13px] text-up font-medium">{done}</p>}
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
