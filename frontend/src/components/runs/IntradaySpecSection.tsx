import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  RefreshCw,
  Search,
} from 'lucide-react';

import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { useHypothesisRecords, useIntradaySpecs } from '../../hooks/useResearchObjects';
import { CHART } from '../../theme/chartPalette';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { jumpGuidedWorkflow, type GuidedWorkflowState } from '../../utils/guidedWorkflow';
import { openHypotheses } from '../../utils/hypothesisRecords';
import {
  allWizardSchemaFields,
  buildAutoConfirmationState,
  buildStrictIntradayBody,
  computeGateState,
  emptyIntradayDraft,
  extractDraftValues,
  formatSymbolSources,
  formatZonesText,
  getEffectiveParamClass,
  isFieldApplicable,
  valuesRoughlyEqual,
  type BinanceFuturesSymbol,
  type GenericIndicatorSlot,
  type GenericRuleClause,
  type IntradayDraft,
  type IntradaySpec,
  type IntradaySpecView,
  type IntradayStrategyId,
  type IntradayStrategyMeta,
  type IntradaySummary,
  type IntradaySymbolCoverage,
  type IntradayTradeRow,
  type ParamSchemaField,
  type TeachingExample,
  type ValidationIssue,
  type WizardStepMeta,
  type WorkflowGateState,
} from '../../utils/intradaySpecs';
import { NO_DATA } from '../../utils/researchObjects';
import { filterIntradayChoices, ResearchViewContext } from '../../utils/researchScope';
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
  { step: 2, id: 'signals_filters' },
  { step: 3, id: 'exit_risk_cost' },
  { step: 4, id: 'review_launch' },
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
  onRefreshData: () => Promise<void> | void;
  guided?: GuidedWorkflowState | null;
  reuseTrigger?: { seq: number; prefill: Record<string, unknown> } | null;
}> = ({ view, onProposed, onRefreshData, guided, reuseTrigger }) => {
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
  const wizardSteps = form?.wizard_steps && form.wizard_steps.length === 4 ? form.wizard_steps : fallbackSteps;
  const researchView = React.useContext(ResearchViewContext);
  const teachingExamples = filterIntradayChoices(form?.teaching_examples ?? [], researchView);
  const hypotheses = openHypotheses(useHypothesisRecords().data);

  const [currentStep, setCurrentStep] = useState<number>(1);
  const [editClassPanel, setEditClassPanel] = useState<'manual' | 'recommended' | null>(null);
  const [draft, setDraft] = useState<IntradayDraft>(() => emptyIntradayDraft());
  const [rawTexts, setRawTexts] = useState<Record<string, string>>({});
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);
  const [appliedReuseSeq, setAppliedReuseSeq] = useState<number>(0);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [backendIssues, setBackendIssues] = useState<ValidationIssue[]>([]);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const [binanceSymbols, setBinanceSymbols] = useState<BinanceFuturesSymbol[]>([]);
  const [binanceSource, setBinanceSource] = useState<string>('catalog_fallback');
  const [symbolSearch, setSymbolSearch] = useState<string>('');
  const searchSeeded = React.useRef(false);
  const [symbolFilterMode, setSymbolFilterMode] = useState<'all' | 'hydrated'>('all');
  const [syncLookbackDays, setSyncLookbackDays] = useState<number>(90);
  const [syncTfChoice, setSyncTfChoice] = useState<number>(1);
  const [syncBusy, setSyncBusy] = useState<boolean>(false);
  const [backfillBusy, setBackfillBusy] = useState<boolean>(false);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const loadBinanceSymbols = useCallback(async (refreshRemote = false) => {
    try {
      const res = refreshRemote
        ? await apiFetch('/api/research/intraday-specs/binance-symbols?refresh=true')
        : await apiFetch('/api/research/intraday-specs/binance-symbols');
      if (!res.ok) return;
      const payload = (await res.json()) as { source?: string; symbols?: BinanceFuturesSymbol[] };
      if (Array.isArray(payload.symbols)) {
        setBinanceSymbols(payload.symbols);
        setBinanceSource(payload.source || 'binance_fapi_live');
      }
    } catch {
      // Fallback to form.catalog_symbols + form.symbols
    }
  }, []);

  useEffect(() => {
    void loadBinanceSymbols(false);
  }, [loadBinanceSymbols]);

  const mergedContracts: BinanceFuturesSymbol[] = useMemo(() => {
    if (binanceSymbols.length > 0) return binanceSymbols;
    const bySym = new Map<string, BinanceFuturesSymbol>();
    for (const item of form?.catalog_symbols ?? []) {
      bySym.set(item.symbol, item);
    }
    for (const s of symbols) {
      const prev = bySym.get(s.symbol);
      bySym.set(s.symbol, {
        symbol: s.symbol,
        base_asset: prev?.base_asset ?? (s.symbol.endsWith('USDT') ? s.symbol.slice(0, -4) : s.symbol),
        quote_asset: prev?.quote_asset ?? 'USDT',
        tick_size: s.instrument_profile?.tick_size ?? prev?.tick_size ?? null,
        point_value: s.instrument_profile?.point_value ?? prev?.point_value ?? 1.0,
        qty_step: s.instrument_profile?.qty_step ?? prev?.qty_step ?? null,
        min_qty: s.instrument_profile?.min_qty ?? prev?.min_qty ?? null,
        hydrated: true,
        has_taker_buy_volume: Boolean(s.capabilities?.has_taker_buy_volume),
        local_start: s.start,
        local_end: s.end,
        local_sources: s.sources ?? [],
      });
    }
    return Array.from(bySym.values()).sort((a, b) => {
      if (a.hydrated !== b.hydrated) return a.hydrated ? -1 : 1;
      return a.symbol.localeCompare(b.symbol);
    });
  }, [binanceSymbols, form?.catalog_symbols, symbols]);

  const filteredContracts = useMemo(() => {
    const q = symbolSearch.trim().toUpperCase();
    return mergedContracts.filter(c => {
      if (symbolFilterMode === 'hydrated' && !c.hydrated) return false;
      if (q && !c.symbol.includes(q) && !c.base_asset.toUpperCase().includes(q)) return false;
      return true;
    });
  }, [mergedContracts, symbolSearch, symbolFilterMode]);

  const activeStrategy = strategies.find(s => s.strategy_id === draft.strategy_id) ?? strategies[0];
  const selectedMeta = symbols.find(s => s.symbol === draft.symbol);
  const selectedContract = mergedContracts.find(c => c.symbol === draft.symbol) ?? null;

  const effectiveSymbolMeta: IntradaySymbolCoverage | null = useMemo(() => {
    if (selectedMeta) return selectedMeta;
    if (!selectedContract) return null;
    return {
      symbol: selectedContract.symbol,
      start: selectedContract.local_start ?? '',
      end: selectedContract.local_end ?? '',
      start_ts: 0,
      end_ts: 0,
      bars: 0,
      instrument_profile: {
        symbol: selectedContract.symbol,
        auto_resolved: selectedContract.tick_size !== null,
        source: 'binance_fapi_exchange_info',
        catalog_version: form?.param_catalog_version ?? '1',
        tick_size: selectedContract.tick_size,
        point_value: selectedContract.point_value ?? 1.0,
        qty_step: selectedContract.qty_step,
        min_qty: selectedContract.min_qty,
      },
    };
  }, [selectedMeta, selectedContract, form?.param_catalog_version]);

  useEffect(() => {
    setSyncTfChoice(draft.exec_timeframe_minutes < 15 ? 1 : draft.exec_timeframe_minutes);
  }, [draft.exec_timeframe_minutes]);

  useEffect(() => {
    if (currentStep !== 4) setEditClassPanel(null);
  }, [currentStep]);

  const clearValidationState = () => {
    setChecked(null);
    setError(null);
    setBackendIssues([]);
    setDone(null);
  };

  const updateInlineField = (key: keyof IntradayDraft, val: string) => {
    clearValidationState();
    setRawTexts(prev => {
      if (!(String(key) in prev)) return prev;
      const copy = { ...prev };
      delete copy[String(key)];
      return copy;
    });
    setDraft(prev => ({ ...prev, [key]: val }));
  };

  const resetConfirmations = (_keys?: string[]) => {
    // Parameter confirmations are captured automatically on submit.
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
    if (strategies.length === 0) return;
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
    () => extractDraftValues(draft, activeStrategy, effectiveSymbolMeta),
    [draft, activeStrategy, effectiveSymbolMeta],
  );

  const autoConfirmations = useMemo(
    () => buildAutoConfirmationState(draft, form, activeStrategy),
    [draft, form, activeStrategy],
  );

  const gate = useMemo(
    () =>
      computeGateState(draft, form, activeStrategy, autoConfirmations, {
        backendChecked: checked !== null,
      }),
    [draft, form, activeStrategy, autoConfirmations, checked],
  );

  const allFields = useMemo(() => allWizardSchemaFields(form, activeStrategy), [form, activeStrategy]);
  const fieldLabelMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const f of allFields) m.set(f.key, f.label);
    return m;
  }, [allFields]);

  const handleSelectSymbol = (symRaw: string) => {
    clearValidationState();
    setSyncNotice(null);
    setSyncError(null);
    const sym = symRaw.trim().toUpperCase();
    const localM = symbols.find(s => s.symbol === sym);
    const binM = mergedContracts.find(s => s.symbol === sym);
    const prof = localM?.instrument_profile;
    const tick = prof?.tick_size ?? binM?.tick_size ?? null;
    const pv = prof?.point_value ?? binM?.point_value ?? 1.0;
    const step = prof?.qty_step ?? binM?.qty_step ?? null;
    const minQ = prof?.min_qty ?? binM?.min_qty ?? null;
    setDraft(prev => ({
      ...prev,
      symbol: sym,
      start: localM?.start ?? prev.start,
      end: localM?.end ?? prev.end,
      tick_size: tick != null ? String(tick) : prev.tick_size,
      point_value: pv != null ? String(pv) : prev.point_value,
      qty_step: step != null ? String(step) : prev.qty_step,
      min_qty: minQ != null ? String(minQ) : prev.min_qty,
    }));
  };

  useEffect(() => {
    if (searchSeeded.current || !draft.symbol) return;
    setSymbolSearch(draft.symbol);
    searchSeeded.current = true;
  }, [draft.symbol]);

  useEffect(() => {
    const q = symbolSearch.trim().toUpperCase();
    if (!q || filteredContracts.length !== 1) return;
    const only = filteredContracts[0]?.symbol;
    if (only && only !== draft.symbol) handleSelectSymbol(only);
  }, [symbolSearch, filteredContracts, draft.symbol]);

  const handleHydrateSymbol = async (targetSym: string, tfMinutes: number, lookbackDays: number) => {
    const sym = targetSym.trim().toUpperCase();
    if (!sym) return;
    setSyncBusy(true);
    setSyncNotice(null);
    setSyncError(null);
    try {
      const res = await apiFetch('/api/research/intraday-specs/hydrate-klines', {
        method: 'POST',
        ...jsonBody({
          symbol: sym,
          timeframe_minutes: tfMinutes,
          lookback_days: Math.max(14, Math.min(1095, Math.round(lookbackDays))),
          force_refresh: false,
        }),
      });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(String((payload as { detail?: { message?: string } })?.detail?.message || res.statusText));
      }
      await Promise.resolve(onRefreshData());
      await loadBinanceSymbols(false);
      const cov = (payload as { coverage?: { first?: string; last?: string; start?: string; end?: string } }).coverage;
      const firstDate = cov?.first ?? cov?.start;
      const lastDate = cov?.last ?? cov?.end;
      if (firstDate && lastDate) {
        setDraft(prev => ({ ...prev, start: firstDate, end: lastDate }));
      }
      setSyncNotice(t('intraday.wizard.syncSuccess', { symbol: sym, end: lastDate || '--' }));
    } catch (exc) {
      setSyncError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setSyncBusy(false);
    }
  };

  const handleBackfillOrderflow = async (meta: IntradaySymbolCoverage) => {
    setBackfillBusy(true);
    setSyncNotice(null);
    setSyncError(null);
    try {
      const startMs = Date.parse(meta.start);
      const endMs = Date.parse(meta.end);
      const spanDays =
        Number.isFinite(startMs) && Number.isFinite(endMs)
          ? Math.max(14, Math.min(1095, Math.ceil((endMs - startMs) / 86_400_000) + 7))
          : 180;
      const tfKeys = Object.keys(meta.timeframes ?? {})
        .map(k => Number(k))
        .filter(n => n === 1 || n === 15 || n === 60 || n === 240);
      const tfsToRefresh = tfKeys.length > 0 ? tfKeys : [1];
      for (const tf of tfsToRefresh) {
        const res = await apiFetch('/api/research/intraday-specs/hydrate-klines', {
          method: 'POST',
          ...jsonBody({
            symbol: meta.symbol,
            timeframe_minutes: tf,
            lookback_days: spanDays,
            force_refresh: true,
          }),
        });
        if (!res.ok) {
          const payload = await res.json().catch(() => ({}));
          throw new Error(String((payload as { detail?: { message?: string } })?.detail?.message || res.statusText));
        }
      }
      await Promise.resolve(onRefreshData());
      await loadBinanceSymbols(false);
      setSyncNotice(t('intraday.wizard.backfillOrderflowDone', { symbol: meta.symbol }));
    } catch (exc) {
      setSyncError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBackfillBusy(false);
    }
  };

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
        handleSelectSymbol(String(nextVal));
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
        return;
      }
      setDraft(prev => ({ ...prev, [field.key]: nextVal }));
      return;
    }

    if (field.scope === 'instrument' || field.scope === 'risk') {
      if (field.key === 'risk_is_fraction') {
        setDraft(prev => ({ ...prev, risk_is_fraction: Boolean(nextVal) }));
        return;
      }
      const strVal =
        rawText !== undefined
          ? rawText
          : nextVal === null || nextVal === undefined
          ? ''
          : String(nextVal);
      setDraft(prev => ({ ...prev, [field.key]: strVal }));
      return;
    }

    setDraft(prev => ({
      ...prev,
      dynamic_params: { ...(activeStrategy?.default_params ?? {}), ...prev.dynamic_params, [field.key]: nextVal },
    }));
  };

  const restoreRecommendedField = (field: ParamSchemaField) => {
    const recVal = field.recommended_value ?? field.default;
    const textOverride =
      field.type === 'zones'
        ? formatZonesText(recVal)
        : recVal === null || recVal === undefined
        ? ''
        : String(recVal);
    updateFieldValue(field, recVal, textOverride);
  };

  const parseBackendIssues = (rawErr: unknown) => {
    const detailObj = rawErr && typeof rawErr === 'object' ? (rawErr as { detail?: unknown }).detail : null;
    const reportObj =
      detailObj && typeof detailObj === 'object'
        ? (detailObj as { report?: { validation_issues?: ValidationIssue[] } }).report
        : null;
    if (Array.isArray(reportObj?.validation_issues)) {
      setBackendIssues(reportObj.validation_issues);
    }
  };

  const submitWithPreflight = async () => {
    setBusy('check');
    setError(null);
    setBackendIssues([]);
    setDone(null);
    try {
      const checkBody = buildStrictIntradayBody(draft, form, activeStrategy, autoConfirmations, true);
      const checkRes = await apiFetch('/api/research/intraday-specs', {
        method: 'POST',
        ...jsonBody(checkBody),
      });
      if (!checkRes.ok) {
        const rawErr = await checkRes.json().catch(() => null);
        parseBackendIssues(rawErr);
        setError(runRefusalText(t, readRefusal(checkRes.status, rawErr)));
        return;
      }
      const checkData = await checkRes.json();
      setChecked(checkData.report as RunChecks);

      setBusy('propose');
      const proposeBody = buildStrictIntradayBody(draft, form, activeStrategy, autoConfirmations, false);
      const proposeRes = await apiFetch('/api/research/intraday-specs', {
        method: 'POST',
        ...jsonBody(proposeBody),
      });
      if (!proposeRes.ok) {
        const rawErr = await proposeRes.json().catch(() => null);
        parseBackendIssues(rawErr);
        setError(runRefusalText(t, readRefusal(proposeRes.status, rawErr)));
        return;
      }
      const proposeData = await proposeRes.json();
      const created = proposeData.record as RunRecord;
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
        options: mergedContracts.map(s => ({ value: s.symbol, label: s.symbol })),
      };
    }
    if (field.key === 'strategy_id') {
      return {
        ...field,
        options: filterIntradayChoices(strategies, researchView, draft.strategy_id).map(s => ({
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
        .filter(f => (f.step ?? 2) === currentStep && isFieldApplicable(f, allValues))
        .filter(f => f.key !== 'symbol')
        .map(buildFieldWithDynamicOptions),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [allFields, currentStep, allValues, mergedContracts, strategies, hypotheses, sequenceModels, researchView, draft.strategy_id],
  );

  const canBackendCheck = gate.blockingIssues.length === 0;

  const rtCostBps = 2.0 * (Number(instVals.commission_bps || 0) + Number(instVals.slippage_bps || 0));

  const renderFieldCard = (field: ParamSchemaField) => {
    if (field.type === 'rule_builder') {
      const ruleIssues = gate.blockingIssues.filter(i => i.field === field.key);
      return (
        <div
          key={field.key}
          className={`md:col-span-2 rounded border p-3 space-y-3 ${
            ruleIssues.length > 0 ? 'border-down/70 bg-down/5' : 'border-line bg-bg'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[13px] font-semibold text-ink">{field.label}</span>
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
        symbolMeta={effectiveSymbolMeta}
        issues={fieldIssues}
        capabilityNote={capabilityNote}
        onChangeValue={(v, raw) => updateFieldValue(field, v, raw)}
        onRestoreRecommended={() => restoreRecommendedField(field)}
      />
    );
  };

  if (!form) {
    return <p className="m-0 text-[13px] text-ink-3">{t('common.research.reading')}</p>;
  }
  if (mergedContracts.length === 0) {
    return <ErrorNotice>{t('intraday.form.noSymbols')}</ErrorNotice>;
  }

  return (
    <div className="space-y-4">
      <IntradayTeachingDrawer
        examples={[...teachingExamples]}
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
              <strong className="text-ink">{gate.manualTotal}</strong>
            </span>
            <span>
              {t('intraday.wizard.countRec')}
              <strong className="text-ink">{gate.recommendedTotal}</strong>
            </span>
            <span>
              {t('intraday.wizard.countIssues')}
              <strong className={gate.blockingIssues.length === 0 ? 'text-up' : 'text-down'}>
                {gate.blockingIssues.length}
              </strong>
            </span>
          </div>
        </div>

        <div className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
          {wizardSteps.map(ws => {
            const st = gate.stepStatusByStep[ws.step];
            const isActive = ws.step === currentStep;
            const errCnt = st?.issues.length ?? 0;
            return (
              <button
                key={ws.step}
                type="button"
                onClick={() => setCurrentStep(ws.step)}
                className={`text-left rounded border px-2.5 py-2 transition-colors ${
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
                  ) : (
                    <span className="text-up">✓</span>
                  )}
                </div>
                <div className="truncate text-[12px] mt-0.5">{ws.title}</div>
              </button>
            );
          })}
        </div>
      </div>

      {(() => {
        const metaStep = wizardSteps.find(w => w.step === currentStep) ?? fallbackSteps[currentStep - 1];
        const hydratedCount = mergedContracts.filter(c => c.hydrated).length;
        return (
          <div className="rounded border border-line bg-bg p-4 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-2.5">
              <div>
                <h4 className="m-0 text-[14px] font-semibold text-ink">
                  {t('intraday.wizard.stepFullTitle', { n: metaStep.step, title: metaStep.title })}
                </h4>
                <p className="m-0 text-[12px] text-ink-3">{metaStep.subtitle}</p>
              </div>
            </div>

            {currentStep === 1 && (
              <div className="space-y-3">
                {/* Searchable Binance USDT-M Perpetual Selector */}
                <div className="rounded border border-line bg-inset/40 p-3 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[13px] font-semibold text-ink">{t('intraday.form.symbol')}</span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Tag tone={binanceSource === 'binance_fapi_live' ? 'up' : 'neutral'}>
                        {binanceSource === 'binance_fapi_live'
                          ? t('intraday.wizard.binanceSourceLive', { n: mergedContracts.length })
                          : t('intraday.wizard.binanceSourceFallback', { n: mergedContracts.length })}
                      </Tag>
                      <button
                        type="button"
                        onClick={() => void loadBinanceSymbols(true)}
                        className="sf-btn sf-btn-quiet py-0.5 px-2 text-[11px]"
                      >
                        <RefreshCw className="w-3 h-3" aria-hidden="true" />
                      </button>
                    </div>
                  </div>

                  <div className="grid gap-2 md:grid-cols-2">
                    <div className="relative">
                      <Search
                        className="w-3.5 h-3.5 text-ink-4 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
                        aria-hidden="true"
                      />
                      <input
                        type="text"
                        className="sf-field pl-8"
                        placeholder={t('intraday.wizard.binanceSearchPlaceholder')}
                        value={symbolSearch}
                        onChange={e => setSymbolSearch(e.target.value)}
                      />
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setSymbolFilterMode('all')}
                        className={`sf-btn py-1 px-2.5 text-[11px] ${
                          symbolFilterMode === 'all' ? 'sf-btn-primary' : 'sf-btn-secondary'
                        }`}
                      >
                        {t('intraday.wizard.binanceFilterAll', { n: mergedContracts.length })}
                      </button>
                      <button
                        type="button"
                        onClick={() => setSymbolFilterMode('hydrated')}
                        className={`sf-btn py-1 px-2.5 text-[11px] ${
                          symbolFilterMode === 'hydrated' ? 'sf-btn-primary' : 'sf-btn-secondary'
                        }`}
                      >
                        {t('intraday.wizard.binanceFilterHydrated', { n: hydratedCount })}
                      </button>
                    </div>
                  </div>

                  {symbolSearch.trim().toUpperCase() !== '' &&
                    symbolSearch.trim().toUpperCase() !== draft.symbol &&
                    filteredContracts.length > 0 && (
                    <ul
                      className="m-0 max-h-40 list-none space-y-0.5 overflow-y-auto p-0"
                      role="listbox"
                      aria-label={t('intraday.form.symbol')}
                    >
                      {filteredContracts.map(c => (
                        <li key={c.symbol}>
                          <button
                            type="button"
                            role="option"
                            aria-selected={c.symbol === draft.symbol}
                            className={`w-full rounded px-2 py-1.5 text-left text-[12px] ${
                              c.symbol === draft.symbol
                                ? 'bg-tide/10 font-semibold text-ink'
                                : 'text-ink-2 hover:bg-inset'
                            }`}
                            onClick={() => {
                              handleSelectSymbol(c.symbol);
                              setSymbolSearch(c.symbol);
                            }}
                          >
                            {c.hydrated
                              ? `${c.symbol} · ${t('intraday.wizard.binanceSyncedTag', {
                                  start: c.local_start ?? '--',
                                  end: c.local_end ?? '--',
                                })}`
                              : `${c.symbol} · ${t('intraday.wizard.binanceNotSyncedTag')}`}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}

                  {selectedContract && !selectedMeta && (
                    <div className="rounded border border-warn/60 bg-warn/10 p-3 space-y-2 text-[12px]">
                      <div className="font-semibold text-ink">
                        {t('intraday.wizard.syncCardTitle', { symbol: selectedContract.symbol })}
                      </div>
                      <p className="m-0 text-ink-2">{t('intraday.wizard.syncCardDesc')}</p>
                      <div className="flex flex-wrap items-center gap-2">
                        <label className="inline-flex items-center gap-1.5">
                          <span className="text-ink-3">{t('intraday.wizard.syncLookbackLabel')}</span>
                          <select
                            className="sf-field py-1 px-2 text-[12px]"
                            value={syncLookbackDays}
                            onChange={e => setSyncLookbackDays(Number(e.target.value))}
                          >
                            {[30, 60, 90, 180].map(d => (
                              <option key={d} value={d}>
                                {t('intraday.wizard.syncLookbackDays', { d })}
                              </option>
                            ))}
                          </select>
                        </label>
                        <select
                          className="sf-field py-1 px-2 text-[12px]"
                          value={syncTfChoice}
                          onChange={e => setSyncTfChoice(Number(e.target.value))}
                        >
                          <option value={1}>{t('intraday.wizard.syncTf1m')}</option>
                          {[15, 60, 240].map(tf => (
                            <option key={tf} value={tf}>
                              {t('intraday.wizard.syncTfNative', { tf })}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={syncBusy}
                          onClick={() => void handleHydrateSymbol(selectedContract.symbol, syncTfChoice, syncLookbackDays)}
                          className="sf-btn sf-btn-primary py-1 px-3 text-[12px]"
                        >
                          <Download className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>{syncBusy ? t('intraday.wizard.syncingBtn') : t('intraday.wizard.syncBtn')}</span>
                        </button>
                      </div>
                    </div>
                  )}

                  {syncNotice && (
                    <div className="rounded border border-up/50 bg-up/10 px-2.5 py-1.5 text-[12px] text-up font-medium">
                      {syncNotice}
                    </div>
                  )}
                  {syncError && <ErrorNotice>{syncError}</ErrorNotice>}
                </div>

                {/* System Auto-Resolved Capability Card */}
                {selectedMeta && (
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
                        <strong>{activeStrategy?.name ?? draft.strategy_id}</strong>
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
                      {!selectedMeta.capabilities?.has_taker_buy_volume && (
                        <button
                          type="button"
                          disabled={backfillBusy}
                          onClick={() => void handleBackfillOrderflow(selectedMeta)}
                          className="sf-btn sf-btn-secondary py-0.5 px-2 text-[11px]"
                        >
                          <RefreshCw className={`w-3 h-3 ${backfillBusy ? 'animate-spin' : ''}`} aria-hidden="true" />
                          <span>
                            {backfillBusy
                              ? t('intraday.wizard.backfillOrderflowBusy')
                              : t('intraday.wizard.backfillOrderflowBtn')}
                          </span>
                        </button>
                      )}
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

                {/* Multi-Timeframe Overview */}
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
              </div>
            )}

            {currentStep === 2 && draft.strategy_id === 'generic_strategy' && sequenceModels.length > 0 && (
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
                      clearValidationState();
                    }}
                  >
                    {t('intraday.form.sequenceInjectBtn')}
                  </button>
                )}
              </div>
            )}

            {currentStep === 3 && (
              <div className="space-y-2.5">
                <div className="rounded border border-line bg-inset/40 p-3 text-[12px] text-ink-2 flex flex-wrap items-center gap-x-5 gap-y-2.5 tabular-nums">
                  <label className="inline-flex items-center gap-1.5">
                    <span>{t('intraday.wizard.riskSummaryEquity')}</span>
                    <input
                      type="number"
                      step="any"
                      min={100}
                      className="sf-field !py-0.5 !px-1.5 w-24 text-[12px] font-code"
                      value={draft.initial_equity}
                      onChange={e => updateInlineField('initial_equity', e.target.value)}
                    />
                  </label>
                  <div className="inline-flex flex-wrap items-center gap-1.5">
                    <span>{t('intraday.wizard.riskSummary1R')}</span>
                    <select
                      className="sf-field !py-0.5 !px-1.5 w-auto text-[12px]"
                      value={draft.risk_is_fraction ? 'fraction' : 'fixed'}
                      onChange={e => {
                        clearValidationState();
                        const frac = e.target.value === 'fraction';
                        setRawTexts(prev => {
                          if (!('risk_per_trade' in prev)) return prev;
                          const copy = { ...prev };
                          delete copy.risk_per_trade;
                          return copy;
                        });
                        setDraft(prev => ({
                          ...prev,
                          risk_is_fraction: frac,
                          risk_per_trade: frac
                            ? Number(prev.risk_per_trade) > 1
                              ? '0.01'
                              : prev.risk_per_trade
                            : Number(prev.risk_per_trade) <= 1 && Number(prev.risk_per_trade) > 0
                              ? String(Math.round(Number(prev.initial_equity || 10000) * Number(prev.risk_per_trade)))
                              : prev.risk_per_trade,
                        }));
                      }}
                    >
                      <option value="fixed">{t('intraday.wizard.riskModeFixed')}</option>
                      <option value="fraction">{t('intraday.wizard.riskModeFraction')}</option>
                    </select>
                    <input
                      type="number"
                      step="any"
                      min={0}
                      className="sf-field !py-0.5 !px-1.5 w-20 text-[12px] font-code"
                      value={draft.risk_per_trade}
                      onChange={e => updateInlineField('risk_per_trade', e.target.value)}
                    />
                    {Boolean(riskVals.risk_is_fraction) && (
                      <strong className="text-ink-3 font-normal">
                        {t('intraday.wizard.riskFractionVal', {
                          pct: (Number(riskVals.risk_per_trade || 0) * 100).toFixed(2),
                          usd: (Number(riskVals.initial_equity || 0) * Number(riskVals.risk_per_trade || 0)).toFixed(0),
                        })}
                      </strong>
                    )}
                  </div>
                  <label className="inline-flex items-center gap-1.5">
                    <span>{t('intraday.wizard.riskSummaryDaily')}</span>
                    <input
                      type="number"
                      step="any"
                      min={1}
                      className="sf-field !py-0.5 !px-1.5 w-24 text-[12px] font-code"
                      value={draft.max_daily_loss}
                      onChange={e => updateInlineField('max_daily_loss', e.target.value)}
                    />
                    {!riskVals.risk_is_fraction && Number(riskVals.risk_per_trade) > 0 && (
                      <span className="text-ink-3">
                        {t('intraday.wizard.riskDailyR', {
                          r: (Number(riskVals.max_daily_loss || 0) / Number(riskVals.risk_per_trade)).toFixed(1),
                        })}
                      </span>
                    )}
                  </label>
                  <label className="inline-flex items-center gap-1.5">
                    <span>{t('intraday.wizard.riskSummaryLev')}</span>
                    <input
                      type="number"
                      step="0.5"
                      min={0.5}
                      className="sf-field !py-0.5 !px-1.5 w-16 text-[12px] font-code"
                      value={draft.max_leverage}
                      placeholder={t('intraday.wizard.costNoLimit')}
                      onChange={e => updateInlineField('max_leverage', e.target.value)}
                    />
                    <strong className="text-ink font-semibold">
                      {riskVals.max_leverage != null
                        ? t('intraday.wizard.riskLevVal', {
                            cap: (Number(riskVals.initial_equity || 0) * Number(riskVals.max_leverage)).toLocaleString(),
                            lev: String(riskVals.max_leverage),
                          })
                        : t('intraday.wizard.riskNoLev')}
                    </strong>
                  </label>
                </div>
                <div className="rounded border border-line bg-inset/40 p-3 text-[12px] text-ink-2 flex flex-wrap items-center gap-x-5 gap-y-2.5 tabular-nums">
                  <div className="inline-flex flex-wrap items-center gap-2">
                    <span>{t('intraday.wizard.costSummaryRt')}</span>
                    <strong className={rtCostBps > 0 ? 'text-ink' : 'text-warn'}>
                      {t('intraday.wizard.costRtVal', {
                        bps: rtCostBps.toFixed(1),
                        pct: (rtCostBps / 100).toFixed(3),
                      })}
                    </strong>
                    <label className="inline-flex items-center gap-1 text-ink-3">
                      <span>{t('intraday.wizard.costFeeSide')}</span>
                      <input
                        type="number"
                        step="0.5"
                        min={0}
                        className="sf-field !py-0.5 !px-1.5 w-16 text-[12px] font-code text-ink"
                        value={draft.commission_bps}
                        onChange={e => updateInlineField('commission_bps', e.target.value)}
                      />
                    </label>
                    <label className="inline-flex items-center gap-1 text-ink-3">
                      <span>{t('intraday.wizard.costSlipSide')}</span>
                      <input
                        type="number"
                        step="0.5"
                        min={0}
                        className="sf-field !py-0.5 !px-1.5 w-16 text-[12px] font-code text-ink"
                        value={draft.slippage_bps}
                        onChange={e => updateInlineField('slippage_bps', e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="inline-flex flex-wrap items-center gap-1.5">
                    <span>{t('intraday.wizard.costSummaryFixed')}</span>
                    <input
                      type="number"
                      step="0.5"
                      min={0}
                      className="sf-field !py-0.5 !px-1.5 w-16 text-[12px] font-code"
                      value={draft.slippage_ticks}
                      onChange={e => updateInlineField('slippage_ticks', e.target.value)}
                    />
                    <span className="text-ink-3">{t('intraday.wizard.costGatePrefix')}</span>
                    <input
                      type="number"
                      step="1"
                      min={0}
                      className="sf-field !py-0.5 !px-1.5 w-16 text-[12px] font-code"
                      value={draft.slippage_limit_ticks}
                      placeholder={t('intraday.wizard.costNoLimit')}
                      onChange={e => updateInlineField('slippage_limit_ticks', e.target.value)}
                    />
                    <span className="text-ink-3">)</span>
                  </div>
                </div>
              </div>
            )}

            {currentStep < 4 && <div className="grid gap-3 md:grid-cols-2">{stepFields.map(renderFieldCard)}</div>}

            {currentStep === 4 && (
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
                              field: fieldLabelMap.get(iss.field) ?? iss.field,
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

                {gate.blockingIssues.length === 0 && (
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
                        <span>{t('intraday.form.symbol')}: </span>
                        <strong>{selectedMeta?.symbol ?? draft.symbol ?? '--'}</strong> (
                        {selectedMeta?.sources?.join('/') || '--'})
                      </div>
                      <div>
                        <span>{t('intraday.wizard.strategyVer')} </span>
                        <strong>{activeStrategy?.name ?? draft.strategy_id}</strong>
                      </div>
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, effectiveSymbolMeta, allValues) === 'auto',
                        )
                        .map(f => (
                          <div key={f.key} className="border-t border-line/40 pt-1">
                            <span>{f.label}: </span>
                            <strong>{JSON.stringify(allValues[f.key])}</strong>
                          </div>
                        ))}
                    </div>
                  </div>

                  <div className="rounded border border-line bg-inset/40 p-3 space-y-1.5">
                    <div className="font-semibold text-ink flex items-center justify-between gap-2">
                      <span>{t('intraday.wizard.auditManual')}</span>
                      <div className="flex items-center gap-1.5">
                        <Tag tone="up">{t('intraday.wizard.itemCount', { n: gate.manualTotal })}</Tag>
                        <button
                          type="button"
                          className="text-[11px] font-medium text-tide hover:underline"
                          onClick={() => setEditClassPanel(p => (p === 'manual' ? null : 'manual'))}
                        >
                          {t('intraday.wizard.editManualCard')}
                        </button>
                      </div>
                    </div>
                    <div className="max-h-56 overflow-auto space-y-1">
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, effectiveSymbolMeta, allValues) === 'manual',
                        )
                        .map(f => (
                          <div
                            key={f.key}
                            className="flex items-center justify-between gap-2 border-t border-line/40 pt-1"
                          >
                            <span className="truncate">
                              {f.label}:{' '}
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
                              className="text-[11px] shrink-0 text-tide hover:underline"
                              onClick={() => setEditClassPanel('manual')}
                            >
                              {t('intraday.wizard.auditGoConfirm')}
                            </button>
                          </div>
                        ))}
                    </div>
                  </div>

                  <div className="rounded border border-line bg-inset/40 p-3 space-y-1.5">
                    <div className="font-semibold text-ink flex items-center justify-between gap-2">
                      <span>{t('intraday.wizard.auditRec')}</span>
                      <div className="flex items-center gap-1.5">
                        <Tag tone="sim">{t('intraday.wizard.itemCount', { n: gate.recommendedTotal })}</Tag>
                        <button
                          type="button"
                          className="text-[11px] font-medium text-tide hover:underline"
                          onClick={() => setEditClassPanel(p => (p === 'recommended' ? null : 'recommended'))}
                        >
                          {t('intraday.wizard.editRecCard')}
                        </button>
                      </div>
                    </div>
                    <div className="max-h-56 overflow-auto space-y-1">
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, effectiveSymbolMeta, allValues) === 'recommended',
                        )
                        .map(f => {
                          const recVal = f.recommended_value ?? f.default;
                          const isSame = valuesRoughlyEqual(recVal, allValues[f.key]);
                          return (
                            <div
                              key={f.key}
                              className="flex items-center justify-between gap-2 border-t border-line/40 pt-1"
                            >
                              <span className="truncate">
                                {f.label}: <strong>{JSON.stringify(allValues[f.key])}</strong>
                              </span>
                              <button
                                type="button"
                                className={`text-[11px] shrink-0 ${isSame ? 'text-up' : 'text-sim underline'}`}
                                onClick={() => setEditClassPanel('recommended')}
                              >
                                {isSame ? t('intraday.wizard.auditAccepted') : t('intraday.wizard.auditModified')}
                              </button>
                            </div>
                          );
                        })}
                    </div>
                  </div>
                </div>

                {editClassPanel !== null && (
                  <div className="rounded border border-tide/50 bg-inset/30 p-3 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
                      <span className="text-[13px] font-semibold text-ink">
                        {editClassPanel === 'manual'
                          ? t('intraday.wizard.inlineManualTitle')
                          : t('intraday.wizard.inlineRecTitle')}
                      </span>
                      <button
                        type="button"
                        className="sf-btn sf-btn-secondary py-0.5 px-2.5 text-[12px]"
                        onClick={() => setEditClassPanel(null)}
                      >
                        {t('intraday.wizard.closeInlineEditor')}
                      </button>
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      {allFields
                        .filter(
                          f =>
                            isFieldApplicable(f, allValues) &&
                            getEffectiveParamClass(f, effectiveSymbolMeta, allValues) === editClassPanel,
                        )
                        .map(f => {
                          const hydratedField = buildFieldWithDynamicOptions(f);
                          if (hydratedField.key === 'symbol') {
                            return (
                              <div key={f.key} className="rounded border border-line bg-bg p-3 flex items-center justify-between gap-2">
                                <div className="text-[13px]">
                                  <span className="font-semibold text-ink">{f.label}: </span>
                                  <strong className="font-code">{draft.symbol || '--'}</strong>
                                </div>
                                <button
                                  type="button"
                                  className="sf-btn sf-btn-secondary py-1 px-2 text-[12px]"
                                  onClick={() => setCurrentStep(1)}
                                >
                                  {t('intraday.wizard.jumpOriginalStep', { step: 1 })}
                                </button>
                              </div>
                            );
                          }
                          return renderFieldCard(hydratedField);
                        })}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    className="sf-btn sf-btn-action"
                    disabled={busy !== null || !canBackendCheck}
                    onClick={() => void submitWithPreflight()}
                  >
                    {busy === 'check'
                      ? t('intraday.wizard.backendChecking')
                      : busy === 'propose'
                      ? t('intraday.wizard.submitting')
                      : t('intraday.wizard.submitReady')}
                  </button>
                  {!canBackendCheck && (
                    <span className="text-[12px] text-warn">{t('intraday.wizard.needClearBeforeCheck')}</span>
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
              <span>
                {t('intraday.wizard.issueLoc', {
                  step: iss.step,
                  field: fieldLabelMap.get(iss.field) ?? iss.field,
                  msg: iss.message,
                })}
              </span>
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
  inline?: boolean;
}> = ({ record, liveStrategyIds, onReuseRecord, inline = false }) => {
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
      inline={inline}
    />
  );
};

export const IntradaySpecSection: React.FC<{
  guided?: GuidedWorkflowState | null;
  embedded?: boolean;
  liveStrategyIds?: ReadonlySet<string>;
  panelActions?: React.ReactNode;
  /** The run list is portaled into the shared workbench ledger. */
  ledger?: boolean;
  recordsHost?: HTMLElement | null;
}> = ({ guided, embedded = false, liveStrategyIds, panelActions, ledger = false, recordsHost = null }) => {
  const { t } = useI18n();
  const { data: view, error, refresh } = useIntradaySpecs();
  const [open, setOpen] = useState(() => guided?.target === 'intraday_spec');
  const [recordsOpen, setRecordsOpen] = useState(true);
  const [reuseTrigger, setReuseTrigger] = useState<{ seq: number; prefill: Record<string, unknown> } | null>(null);
  const [expandAll, setExpandAll] = useState<{ allExpanded: boolean; toggle: () => void } | null>(null);
  const onExpandAll = useCallback((api: { allExpanded: boolean; toggle: () => void } | null) => {
    setExpandAll(prev => {
      if (api === null) return prev === null ? prev : null;
      if (prev && prev.allExpanded === api.allExpanded && prev.toggle === api.toggle) return prev;
      return api;
    });
  }, []);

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
        <div className="space-y-4 border-t border-line pt-4">
          <RunCostNotice view={view} />
          <IntradayFormView
            view={view}
            onProposed={() => void refresh()}
            onRefreshData={() => refresh()}
            guided={guided}
            reuseTrigger={reuseTrigger}
          />
        </div>
      )}
    </div>
  );

  const hosted = ledger;
  const recordsPanel = (
    <Panel
      title={hosted ? t('backtests.workbench.recordsTitle') : t('intraday.section.recordsTitle')}
      meta={
        hosted
          ? t('backtests.workbench.recordsMeta', { mode: t('backtests.workbench.tabIntraday') })
          : t('intraday.section.recordsMeta')
      }
      actions={
        <div className="flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm inline-flex items-center gap-1.5"
            onClick={() => setRecordsOpen(v => !v)}
            aria-expanded={recordsOpen}
          >
            {recordsOpen ? (
              <ChevronDown className="w-3.5 h-3.5 text-ink-3" aria-hidden="true" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-ink-3" aria-hidden="true" />
            )}
            <span>
              {t(recordsOpen ? 'intraday.section.recordsToggleHide' : 'intraday.section.recordsToggleShow', {
                n: view?.records.length ?? 0,
              })}
            </span>
          </button>
          {recordsOpen && expandAll && (
            <button
              type="button"
              className="sf-btn sf-btn-secondary py-1 px-2.5 text-[12px]"
              onClick={expandAll.toggle}
            >
              {expandAll.allExpanded ? t('runs.list.collapseAll') : t('runs.list.expandAll')}
            </button>
          )}
        </div>
      }
      className="min-w-0"
    >
      {recordsOpen && (
        <RunRecordList
          view={view}
          error={error}
          describe={r => describeIntradaySpec(t, r.spec as IntradaySpec)}
          actions={actions}
          onChanged={() => void refresh()}
          views={intradayViews}
          quickApprove
          archivable
          collapsible
          onExpandAll={onExpandAll}
        />
      )}
    </Panel>
  );

  if (hosted) {
    return (
      <>
        <div id="intraday-form-anchor" className="min-w-0">
          {body}
        </div>
        {recordsHost ? createPortal(recordsPanel, recordsHost) : null}
      </>
    );
  }

  if (embedded && !panelActions) {
    return (
      <div className="space-y-6">
        <div id="intraday-form-anchor" className="min-w-0">
          {body}
        </div>
        {recordsPanel}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div id="intraday-form-anchor">
        <Panel
          title={t('intraday.section.title')}
          actions={panelActions}
          className="min-w-0"
          marks
        >
          {body}
        </Panel>
      </div>
      {recordsPanel}
    </div>
  );
};
