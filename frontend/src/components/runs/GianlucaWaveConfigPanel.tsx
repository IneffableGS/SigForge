import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, Play, RotateCcw, Save } from 'lucide-react';

import {
  GianlucaWaveApiError,
  fetchGianlucaWaveConfig,
  fetchGianlucaWaveRuns,
  resetGianlucaWaveConfig,
  runGianlucaWaveBacktest,
  saveGianlucaWaveConfig,
  type ApiFieldError,
  type DirectionMode,
  type DrawdownBasis,
  type EquityCurvePoint,
  type EquityMode,
  type GianlucaWaveBacktestResult,
  type GianlucaWaveConfig,
  type GianlucaWaveConfigView,
  type GianlucaWaveRunSummary,
  type MinStopPolicy,
  type PortfolioRiskPolicy,
  type RiskSizingMode,
  type SerialFilterScope,
  type TimeframeMinutes,
  type ValueAreaMode,
  type VolumeFilterMode,
} from '../../api/gianlucaWave';
import { useI18n } from '../../i18n';
import { NO_DATA, shortHash } from '../../utils/researchObjects';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag, type TagTone } from '../ui/Tag';

export const HIGH_LEVERAGE_THRESHOLD = 15;

export const isHighLeverage = (maxLeverage: number): boolean =>
  Number.isFinite(maxLeverage) && maxLeverage > HIGH_LEVERAGE_THRESHOLD;

export const pctToDisplay = (decimalVal: number): number =>
  Number.isFinite(decimalVal) ? Number((decimalVal * 100).toFixed(4)) : 0;

export const displayToPct = (pctVal: number): number =>
  Number.isFinite(pctVal) ? Number((pctVal / 100).toFixed(6)) : 0;

export const autoMinIntradayBars = (tfMinutes: number): number => {
  const barsPerDay = Math.max(1, Math.floor((24 * 60) / Math.max(1, tfMinutes)));
  return Math.max(2, Math.round(barsPerDay * 0.25));
};

export const formatBarsDuration = (bars: number | null | undefined, tfMinutes: number): string => {
  if (typeof bars !== 'number' || !Number.isFinite(bars) || bars <= 0) return '0h';
  const totalHours = (bars * tfMinutes) / 60;
  if (totalHours >= 48 && totalHours % 24 === 0) {
    return `${totalHours / 24}d (${totalHours}h)`;
  }
  return Number.isInteger(totalHours) ? `${totalHours}h` : `${totalHours.toFixed(1)}h`;
};

export const fmtPct = (val: number | null | undefined, digits = 2): string =>
  typeof val === 'number' && Number.isFinite(val) ? `${(val * 100).toFixed(digits)}%` : NO_DATA;

export const fmtNum = (val: number | null | undefined, digits = 2): string =>
  typeof val === 'number' && Number.isFinite(val) ? val.toFixed(digits) : NO_DATA;

export const fmtUsdt = (val: number | null | undefined, digits = 2): string =>
  typeof val === 'number' && Number.isFinite(val) ? val.toFixed(digits) : NO_DATA;

/**
 * Verdict badge tone (DESIGN.md Part II):
 * - INSUFFICIENT / UNKNOWN / NOT_RUN must NEVER render as green ("up").
 * - PASS_EXPLORATORY uses iris ("sim") to remain visually isolated from certified live books.
 */
export const verdictTone = (verdict: string | null | undefined): TagTone => {
  if (verdict === 'PASS_EXPLORATORY') return 'sim';
  if (verdict === 'INSUFFICIENT') return 'warn';
  return 'neutral';
};

export const fundingTone = (status: string | null | undefined): TagTone => {
  if (status === 'COMPLETE') return 'up';
  if (status === 'PARTIAL_MISSING' || status === 'NO_FUNDING_DATA') return 'warn';
  return 'neutral';
};

const INPUT_CLS =
  'w-full rounded border border-field-edge bg-inset px-2.5 py-1.5 text-[13px] font-code text-ink focus:border-tide focus:outline-none';
const PCT_INPUT_CLS =
  'w-full rounded border border-field-edge bg-inset pl-2.5 pr-7 py-1.5 text-[13px] font-code text-ink focus:border-tide focus:outline-none';
const LABEL_CLS = 'block text-[12px] text-ink-3 mb-1';
const CHECK_CLS = 'inline-flex items-center gap-2 text-[13px] text-ink-2 select-none cursor-pointer';

const CAPITAL_PRESETS = [130, 1000, 10000] as const;

const PctInput: React.FC<{
  label: string;
  value: number;
  minPct: number;
  maxPct: number;
  stepPct: number;
  onChangeDecimal: (nextDecimal: number) => void;
}> = ({ label, value, minPct, maxPct, stepPct, onChangeDecimal }) => (
  <label className="block">
    <span className={LABEL_CLS}>{label}</span>
    <div className="relative">
      <input
        type="number"
        min={minPct}
        max={maxPct}
        step={stepPct}
        aria-label={label}
        className={PCT_INPUT_CLS}
        value={pctToDisplay(value)}
        onChange={e => onChangeDecimal(displayToPct(Number(e.target.value)))}
      />
      <span
        aria-hidden="true"
        className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 font-code text-[12px] text-ink-4"
      >
        %
      </span>
    </div>
  </label>
);

const EquityCurveSvg: React.FC<{
  curve1x: EquityCurvePoint[];
  curve2x: EquityCurvePoint[];
  breakerDate: string | null;
  title: string;
  emptyText: string;
}> = ({ curve1x, curve2x, breakerDate, title, emptyText }) => {
  if (curve1x.length < 2) {
    return <p className="sf-empty text-left">{emptyText}</p>;
  }
  const width = 640;
  const height = 164;
  const padX = 12;
  const padY = 14;
  const allVals = [...curve1x.map(p => p.equity), ...curve2x.map(p => p.equity)].filter(Number.isFinite);
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal > 1e-9 ? maxVal - minVal : 1;

  const toPoints = (pts: EquityCurvePoint[]): string =>
    pts
      .map((pt, idx) => {
        const x = padX + (idx / Math.max(1, pts.length - 1)) * (width - 2 * padX);
        const y = height - padY - ((pt.equity - minVal) / span) * (height - 2 * padY);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');

  let breakerX: number | null = null;
  if (breakerDate) {
    const bIdx = curve1x.findIndex(p => p.date >= breakerDate);
    if (bIdx >= 0) {
      breakerX = padX + (bIdx / Math.max(1, curve1x.length - 1)) * (width - 2 * padX);
    }
  }

  return (
    <div className="sf-well p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-ink-3">
        <span>{title}</span>
        <span className="font-code tabular-nums text-ink-4">
          {curve1x[0]?.date ?? NO_DATA} → {curve1x[curve1x.length - 1]?.date ?? NO_DATA} · [{minVal.toFixed(1)} ..{' '}
          {maxVal.toFixed(1)} USDT]
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-36 overflow-visible"
        role="img"
        aria-label={title}
      >
        <line x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} stroke="#E6E6E6" strokeWidth="1" />
        <line x1={padX} y1={padY} x2={width - padX} y2={padY} stroke="#E6E6E6" strokeWidth="1" strokeDasharray="3 3" />
        {curve2x.length >= 2 && (
          <polyline
            fill="none"
            stroke="#6B6B6B"
            strokeWidth="1.5"
            strokeDasharray="4 3"
            points={toPoints(curve2x)}
          />
        )}
        <polyline fill="none" stroke="#0462D3" strokeWidth="2" points={toPoints(curve1x)} />
        {breakerX != null && (
          <line
            x1={breakerX}
            y1={padY}
            x2={breakerX}
            y2={height - padY}
            stroke="#C22C44"
            strokeWidth="1.5"
            strokeDasharray="3 2"
          />
        )}
      </svg>
    </div>
  );
};

export interface GianlucaWaveConfigPanelProps {
  initialConfigView?: GianlucaWaveConfigView | null;
  initialBacktest?: GianlucaWaveBacktestResult | null;
  initialRuns?: GianlucaWaveRunSummary[];
  initialFieldErrors?: ApiFieldError[];
  initialError?: string | null;
  initialAdvancedOpen?: boolean;
  skipAutoLoad?: boolean;
}

export const GianlucaWaveConfigPanel: React.FC<GianlucaWaveConfigPanelProps> = ({
  initialConfigView = null,
  initialBacktest = null,
  initialRuns = [],
  initialFieldErrors = [],
  initialError = null,
  initialAdvancedOpen = false,
  skipAutoLoad = false,
}) => {
  const { t } = useI18n();
  const [configView, setConfigView] = useState<GianlucaWaveConfigView | null>(initialConfigView);
  const [form, setForm] = useState<GianlucaWaveConfig | null>(initialConfigView?.config ?? null);
  const [runs, setRuns] = useState<GianlucaWaveRunSummary[]>(initialRuns);
  const [backtest, setBacktest] = useState<GianlucaWaveBacktestResult | null>(initialBacktest);
  const [advancedOpen, setAdvancedOpen] = useState<boolean>(initialAdvancedOpen);
  const [costStress2x, setCostStress2x] = useState<boolean>(true);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [running, setRunning] = useState(false);

  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(initialError);
  const [fieldErrors, setFieldErrors] = useState<ApiFieldError[]>(initialFieldErrors);
  const [busyConflict, setBusyConflict] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErrorMessage(null);
    setFieldErrors([]);
    try {
      const [cfgRes, runsRes] = await Promise.all([fetchGianlucaWaveConfig(), fetchGianlucaWaveRuns()]);
      setConfigView(cfgRes);
      setForm(cfgRes.config);
      setRuns(runsRes.runs);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!skipAutoLoad) {
      void loadAll();
    }
  }, [loadAll, skipAutoLoad]);

  const localSymbolSet = useMemo(
    () => new Set(configView?.available_local_symbols ?? []),
    [configView?.available_local_symbols],
  );

  const selectableSymbols = useMemo(() => {
    const core = configView?.bounds?.default_core_symbols ?? ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT'];
    const local = configView?.available_local_symbols ?? [];
    const whitelist = configView?.bounds?.whitelisted_symbols ?? core;
    const ordered: string[] = [];
    const seen = new Set<string>();
    for (const group of [core, local, whitelist]) {
      for (const s of group) {
        if (!seen.has(s)) {
          seen.add(s);
          ordered.push(s);
        }
      }
    }
    return ordered;
  }, [configView]);

  const updateField = <K extends keyof GianlucaWaveConfig>(key: K, value: GianlucaWaveConfig[K]) => {
    setForm(prev => (prev ? { ...prev, [key]: value } : prev));
    setStatusMessage(null);
  };

  const toggleSymbol = (sym: string) => {
    setForm(prev => {
      if (!prev) return prev;
      const exists = prev.symbols.includes(sym);
      if (exists && prev.symbols.length <= 1) return prev;
      const next = exists ? prev.symbols.filter(s => s !== sym) : [...prev.symbols, sym];
      return { ...prev, symbols: next };
    });
    setStatusMessage(null);
  };

  const applyApiError = (err: unknown) => {
    setStatusMessage(null);
    setBusyConflict(false);
    if (err instanceof GianlucaWaveApiError) {
      if (err.status === 409) {
        setBusyConflict(true);
        setFieldErrors([]);
        setErrorMessage(null);
        return;
      }
      if (err.status === 422 && err.fieldErrors.length > 0) {
        setFieldErrors(err.fieldErrors);
        setErrorMessage(null);
        return;
      }
      setFieldErrors([]);
      setErrorMessage(err.message);
      return;
    }
    setFieldErrors([]);
    setErrorMessage(err instanceof Error ? err.message : String(err));
  };

  const handleSave = async () => {
    if (!form) return;
    setSaving(true);
    setErrorMessage(null);
    setFieldErrors([]);
    setBusyConflict(false);
    try {
      const res = await saveGianlucaWaveConfig(form);
      setConfigView(res);
      setForm(res.config);
      setStatusMessage(t('gianlucaWave.notices.savedOk', { hash: shortHash(res.spec_sha256) }));
    } catch (err) {
      applyApiError(err);
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    setErrorMessage(null);
    setFieldErrors([]);
    setBusyConflict(false);
    try {
      const res = await resetGianlucaWaveConfig();
      setConfigView(res);
      setForm(res.config);
      setStatusMessage(t('gianlucaWave.notices.resetOk', { hash: shortHash(res.spec_sha256) }));
    } catch (err) {
      applyApiError(err);
    } finally {
      setResetting(false);
    }
  };

  const handleRunBacktest = async () => {
    if (!form) return;
    setRunning(true);
    setErrorMessage(null);
    setFieldErrors([]);
    setBusyConflict(false);
    setStatusMessage(null);
    try {
      const res = await runGianlucaWaveBacktest(form, { save_config: false, cost_stress_2x: costStress2x });
      setBacktest(res);
      const runsRes = await fetchGianlucaWaveRuns();
      setRuns(runsRes.runs);
    } catch (err) {
      applyApiError(err);
    } finally {
      setRunning(false);
    }
  };

  const highLevActive = form ? isHighLeverage(form.max_leverage) : false;
  const assumptions = configView?.execution_assumptions ?? {
    entry_fee_bps: 5,
    tp_fee_bps: 2,
    sl_fee_bps: 5,
    liquidation_fee_bps: 50,
    slippage_bps: 2,
    tp_slippage_bps: 0,
    tp_requires_strict_penetration: true,
    leverage_safety_factor: 0.45,
    kelly_fraction_scale: 0.25,
    auto_min_intraday_bars: autoMinIntradayBars(form?.timeframe_minutes ?? 60),
  };
  const liveColdStartBars = form ? autoMinIntradayBars(form.timeframe_minutes) : assumptions.auto_min_intraday_bars;

  if (loading && !form) {
    return <p className="text-[13px] text-ink-3 py-4">{t('gianlucaWave.actions.loading')}</p>;
  }

  return (
    <div className="space-y-6">
      {/* Top Exploratory & Empirical Safety Notice */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="sim">{t('gianlucaWave.badges.exploratory')}</Tag>
          {configView && (
            <Tag tone={configView.source === 'user_saved' ? 'tide' : 'neutral'}>
              {configView.source === 'user_saved'
                ? t('gianlucaWave.badges.userSaved')
                : t('gianlucaWave.badges.defaultYaml')}
            </Tag>
          )}
          <span className="font-code text-[12px] text-ink-4">
            {t('gianlucaWave.actions.hashLabel')}: {configView ? shortHash(configView.spec_sha256) : NO_DATA}
          </span>
          {configView?.updated_at_utc && (
            <span className="font-code text-[12px] text-ink-4">
              {t('gianlucaWave.actions.updatedLabel')}: {configView.updated_at_utc.slice(0, 19).replace('T', ' ')} UTC
            </span>
          )}
        </div>

        <div className="sf-notice" data-tone="warn">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="min-w-0 break-words">{t('gianlucaWave.notices.exploratorySafety')}</span>
        </div>

        {highLevActive && form && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="min-w-0 break-words">
              {t('gianlucaWave.notices.highLeverage', { lev: form.max_leverage })}
            </span>
          </div>
        )}

        {busyConflict && (
          <div className="sf-notice" data-tone="warn" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="min-w-0 break-words">{t('gianlucaWave.notices.conflictBusy')}</span>
          </div>
        )}

        {fieldErrors.length > 0 && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="min-w-0 space-y-1">
              <div className="font-medium">{t('gianlucaWave.notices.validationTitle')}</div>
              <ul className="list-disc pl-4 space-y-0.5 font-code text-[12px]">
                {fieldErrors.map((fe, idx) => (
                  <li key={`${fe.field}-${idx}`}>
                    {fe.field}: {fe.message}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {errorMessage && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="min-w-0 break-words">
              {t('gianlucaWave.notices.errorGeneric', { error: errorMessage })}
            </span>
          </div>
        )}

        {statusMessage && (
          <div className="sf-notice" role="status">
            <span className="min-w-0 break-words">{statusMessage}</span>
          </div>
        )}
      </div>

      {/* Tiered Parameter Form (Core 4 Groups + Collapsible Advanced Drawer) */}
      {form && (
        <div className="space-y-6">
          {/* Core Group 1: Universe, Window & Direction */}
          <fieldset className="border-t border-line pt-4 space-y-3">
            <legend className="text-[14px] font-medium text-ink pr-2">{t('gianlucaWave.groups.universe')}</legend>

            <div>
              <span className={LABEL_CLS}>{t('gianlucaWave.fields.symbols')}</span>
              <div className="flex flex-wrap gap-1.5">
                {selectableSymbols.map(sym => {
                  const selected = form.symbols.includes(sym);
                  const hasLocal = localSymbolSet.has(sym);
                  return (
                    <button
                      key={sym}
                      type="button"
                      onClick={() => toggleSymbol(sym)}
                      aria-pressed={selected}
                      className={`sf-btn sf-btn-sm font-code ${selected ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                    >
                      {sym}
                      {hasLocal ? ' ·' : ''}
                    </button>
                  );
                })}
              </div>
              <p className="text-[11px] text-ink-4 mt-1">{t('gianlucaWave.fields.symbolsLocalHint')}</p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.timeframe')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.timeframe')}
                  className={INPUT_CLS}
                  value={form.timeframe_minutes}
                  onChange={e => updateField('timeframe_minutes', Number(e.target.value) as TimeframeMinutes)}
                >
                  <option value={15}>{t('gianlucaWave.fields.tf15m')}</option>
                  <option value={60}>{t('gianlucaWave.fields.tf60m')}</option>
                  <option value={240}>{t('gianlucaWave.fields.tf240m')}</option>
                </select>
              </label>

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.directionMode')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.directionMode')}
                  className={INPUT_CLS}
                  value={form.direction_mode}
                  onChange={e => updateField('direction_mode', e.target.value as DirectionMode)}
                >
                  <option value="both">{t('gianlucaWave.fields.dirBoth')}</option>
                  <option value="long_only">{t('gianlucaWave.fields.dirLong')}</option>
                  <option value="short_only">{t('gianlucaWave.fields.dirShort')}</option>
                </select>
              </label>

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.startDate')}</span>
                <input
                  type="date"
                  aria-label={t('gianlucaWave.fields.startDate')}
                  className={INPUT_CLS}
                  value={form.start_date}
                  onChange={e => updateField('start_date', e.target.value)}
                />
              </label>

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.endDate')}</span>
                <input
                  type="date"
                  aria-label={t('gianlucaWave.fields.endDate')}
                  className={INPUT_CLS}
                  value={form.end_date}
                  onChange={e => updateField('end_date', e.target.value)}
                />
              </label>

              <div>
                <label className="block">
                  <span className={LABEL_CLS}>{t('gianlucaWave.fields.initialEquity')}</span>
                  <input
                    type="number"
                    min={50}
                    max={1000000}
                    step={10}
                    aria-label={t('gianlucaWave.fields.initialEquity')}
                    className={INPUT_CLS}
                    value={form.initial_equity}
                    onChange={e => updateField('initial_equity', Number(e.target.value))}
                  />
                </label>
                <div className="flex flex-wrap items-center gap-1 mt-1 text-[11px] text-ink-4">
                  <span>{t('gianlucaWave.fields.presetCapital')}</span>
                  {CAPITAL_PRESETS.map(cap => (
                    <button
                      key={cap}
                      type="button"
                      className="underline font-code hover:text-tide px-1"
                      onClick={() => updateField('initial_equity', cap)}
                    >
                      {cap}U
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </fieldset>

          {/* Core Group 2: Dynamic Compounding & Sizing */}
          <fieldset className="border-t border-line pt-4 space-y-3">
            <legend className="text-[14px] font-medium text-ink pr-2">{t('gianlucaWave.groups.compounding')}</legend>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="block sm:col-span-2">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.equityMode')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.equityMode')}
                  className={INPUT_CLS}
                  value={form.equity_mode}
                  onChange={e => updateField('equity_mode', e.target.value as EquityMode)}
                >
                  <option value="compound_live_equity">{t('gianlucaWave.fields.modeCompound')}</option>
                  <option value="fixed_base_equity">{t('gianlucaWave.fields.modeFixed')}</option>
                </select>
              </label>

              <label className="block sm:col-span-2">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.riskSizingMode')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.riskSizingMode')}
                  className={INPUT_CLS}
                  value={form.risk_sizing_mode}
                  onChange={e => updateField('risk_sizing_mode', e.target.value as RiskSizingMode)}
                >
                  <option value="fixed">{t('gianlucaWave.fields.riskModeFixed')}</option>
                  <option value="scoring_kelly">{t('gianlucaWave.fields.riskModeKelly')}</option>
                </select>
              </label>

              <PctInput
                label={
                  form.risk_sizing_mode === 'scoring_kelly'
                    ? t('gianlucaWave.fields.riskPerTradeBasePct')
                    : t('gianlucaWave.fields.riskPerTradeFixedPct')
                }
                value={form.risk_per_trade_pct}
                minPct={0.2}
                maxPct={5.0}
                stepPct={0.1}
                onChangeDecimal={v => updateField('risk_per_trade_pct', v)}
              />

              {form.risk_sizing_mode === 'scoring_kelly' && (
                <PctInput
                  label={t('gianlucaWave.fields.maxRiskPerTradePct')}
                  value={form.max_risk_per_trade_pct}
                  minPct={0.2}
                  maxPct={5.0}
                  stepPct={0.1}
                  onChangeDecimal={v => updateField('max_risk_per_trade_pct', v)}
                />
              )}

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.maxLeverage')}</span>
                <input
                  type="number"
                  min={1}
                  max={30}
                  step={1}
                  aria-label={t('gianlucaWave.fields.maxLeverage')}
                  className={INPUT_CLS}
                  value={form.max_leverage}
                  onChange={e => updateField('max_leverage', Math.round(Number(e.target.value)))}
                />
              </label>
            </div>
          </fieldset>

          {/* Core Group 3: Strategy Entry & Exit */}
          <fieldset className="border-t border-line pt-4 space-y-3">
            <legend className="text-[14px] font-medium text-ink pr-2">{t('gianlucaWave.groups.strategy')}</legend>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.rr')}</span>
                <input
                  type="number"
                  min={0.5}
                  max={8.0}
                  step={0.1}
                  aria-label={t('gianlucaWave.fields.rr')}
                  className={INPUT_CLS}
                  value={form.rr}
                  onChange={e => updateField('rr', Number(e.target.value))}
                />
              </label>

              <PctInput
                label={t('gianlucaWave.fields.minStopPct')}
                value={form.min_stop_pct}
                minPct={0.2}
                maxPct={5.0}
                stepPct={0.1}
                onChangeDecimal={v => updateField('min_stop_pct', v)}
              />

              <PctInput
                label={t('gianlucaWave.fields.maxStopPct')}
                value={form.max_stop_pct}
                minPct={1.0}
                maxPct={15.0}
                stepPct={0.5}
                onChangeDecimal={v => updateField('max_stop_pct', v)}
              />

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.stopBufferAtr')}</span>
                <input
                  type="number"
                  min={0.0}
                  max={2.0}
                  step={0.05}
                  aria-label={t('gianlucaWave.fields.stopBufferAtr')}
                  className={INPUT_CLS}
                  value={form.stop_buffer_atr}
                  onChange={e => updateField('stop_buffer_atr', Number(e.target.value))}
                />
              </label>

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.minBreakoutAtr')}</span>
                <input
                  type="number"
                  min={0.0}
                  max={1.5}
                  step={0.05}
                  aria-label={t('gianlucaWave.fields.minBreakoutAtr')}
                  className={INPUT_CLS}
                  value={form.min_breakout_atr}
                  onChange={e => updateField('min_breakout_atr', Number(e.target.value))}
                />
              </label>

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.volumeFilterMode')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.volumeFilterMode')}
                  className={INPUT_CLS}
                  value={form.volume_filter_mode}
                  onChange={e => updateField('volume_filter_mode', e.target.value as VolumeFilterMode)}
                >
                  <option value="none">{t('gianlucaWave.fields.volNone')}</option>
                  <option value="contracting">{t('gianlucaWave.fields.volContracting')}</option>
                  <option value="expanding">{t('gianlucaWave.fields.volExpanding')}</option>
                </select>
              </label>
            </div>

            <div className="flex flex-wrap gap-x-6 gap-y-2 pt-1">
              <label className={CHECK_CLS}>
                <input
                  type="checkbox"
                  checked={form.enable_struct_cap}
                  onChange={e => updateField('enable_struct_cap', e.target.checked)}
                />
                <span>{t('gianlucaWave.fields.enableStructCap')}</span>
              </label>

              <label className={CHECK_CLS}>
                <input
                  type="checkbox"
                  checked={form.allow_continuation_entries}
                  onChange={e => updateField('allow_continuation_entries', e.target.checked)}
                />
                <span>{t('gianlucaWave.fields.allowContinuationEntries')}</span>
              </label>
            </div>
          </fieldset>

          {/* Core Group 4: Portfolio Risk & 2-Stage Drawdown Protection */}
          <fieldset className="border-t border-line pt-4 space-y-3">
            <legend className="text-[14px] font-medium text-ink pr-2">{t('gianlucaWave.groups.risk')}</legend>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.maxConcurrentPositions')}</span>
                <input
                  type="number"
                  min={1}
                  max={6}
                  step={1}
                  aria-label={t('gianlucaWave.fields.maxConcurrentPositions')}
                  className={INPUT_CLS}
                  value={form.max_concurrent_positions}
                  onChange={e => updateField('max_concurrent_positions', Math.round(Number(e.target.value)))}
                />
              </label>

              <PctInput
                label={t('gianlucaWave.fields.portfolioRiskCap')}
                value={form.portfolio_risk_cap}
                minPct={1.0}
                maxPct={15.0}
                stepPct={0.5}
                onChangeDecimal={v => updateField('portfolio_risk_cap', v)}
              />

              <label className="block">
                <span className={LABEL_CLS}>{t('gianlucaWave.fields.drawdownBasis')}</span>
                <select
                  aria-label={t('gianlucaWave.fields.drawdownBasis')}
                  className={INPUT_CLS}
                  value={form.drawdown_basis}
                  onChange={e => updateField('drawdown_basis', e.target.value as DrawdownBasis)}
                >
                  <option value="peak_equity">{t('gianlucaWave.fields.ddPeak')}</option>
                  <option value="initial_equity">{t('gianlucaWave.fields.ddInitial')}</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-1">
              {/* Stage 1: Soft Brake (Tiered De-risking) */}
              <div className="sf-well p-3 space-y-2.5">
                <label className={CHECK_CLS}>
                  <input
                    type="checkbox"
                    checked={form.enable_drawdown_risk_scaling}
                    onChange={e => updateField('enable_drawdown_risk_scaling', e.target.checked)}
                  />
                  <span>{t('gianlucaWave.fields.enableDrawdownRiskScaling')}</span>
                </label>

                {form.enable_drawdown_risk_scaling && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <PctInput
                      label={t('gianlucaWave.fields.drawdownDeriskThresholdPct')}
                      value={form.drawdown_derisk_threshold_pct}
                      minPct={2.0}
                      maxPct={40.0}
                      stepPct={1.0}
                      onChangeDecimal={v => updateField('drawdown_derisk_threshold_pct', v)}
                    />
                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.drawdownDeriskMultiplier')}</span>
                      <input
                        type="number"
                        min={0.1}
                        max={1.0}
                        step={0.05}
                        aria-label={t('gianlucaWave.fields.drawdownDeriskMultiplier')}
                        className={INPUT_CLS}
                        value={form.drawdown_derisk_multiplier}
                        onChange={e => updateField('drawdown_derisk_multiplier', Number(e.target.value))}
                      />
                    </label>
                  </div>
                )}
              </div>

              {/* Stage 2: Hard Circuit Breaker */}
              <div className="sf-well p-3 space-y-2.5">
                <label className={CHECK_CLS}>
                  <input
                    type="checkbox"
                    checked={form.halt_on_max_drawdown}
                    onChange={e => updateField('halt_on_max_drawdown', e.target.checked)}
                  />
                  <span>{t('gianlucaWave.fields.haltOnMaxDrawdown')}</span>
                </label>

                {form.halt_on_max_drawdown && (
                  <div className="max-w-xs">
                    <PctInput
                      label={t('gianlucaWave.fields.maxAccountDrawdownPct')}
                      value={form.max_account_drawdown_pct}
                      minPct={5.0}
                      maxPct={50.0}
                      stepPct={1.0}
                      onChangeDecimal={v => updateField('max_account_drawdown_pct', v)}
                    />
                  </div>
                )}
              </div>
            </div>
          </fieldset>

          {/* Collapsible Advanced Drawer */}
          <div className="border-t border-line pt-4 space-y-3">
            <button
              type="button"
              aria-expanded={advancedOpen}
              onClick={() => setAdvancedOpen(prev => !prev)}
              className="flex w-full items-center justify-between gap-2 text-left py-1 text-[14px] font-medium text-ink hover:text-tide"
            >
              <span className="inline-flex items-center gap-1.5">
                {advancedOpen ? (
                  <ChevronDown className="w-4 h-4 shrink-0" aria-hidden="true" />
                ) : (
                  <ChevronRight className="w-4 h-4 shrink-0" aria-hidden="true" />
                )}
                <span>{t('gianlucaWave.groups.advancedToggle')}</span>
              </span>
              <span className="text-[11px] font-normal text-ink-4 hidden sm:inline">
                {t('gianlucaWave.groups.advancedHint')}
              </span>
            </button>

            {advancedOpen && (
              <div className="space-y-5 pt-2">
                {/* Sub-block A: Large-Capital Guardrails */}
                <div className="space-y-2">
                  <div className="text-[12px] font-medium text-ink-2">{t('gianlucaWave.groups.advCaps')}</div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.maxEquityCapUsdt')}</span>
                      <input
                        type="number"
                        min={50}
                        max={10000000}
                        step={100}
                        placeholder="--"
                        aria-label={t('gianlucaWave.fields.maxEquityCapUsdt')}
                        className={INPUT_CLS}
                        value={form.max_equity_cap_usdt ?? ''}
                        onChange={e =>
                          updateField(
                            'max_equity_cap_usdt',
                            e.target.value.trim() === '' ? null : Number(e.target.value),
                          )
                        }
                      />
                    </label>

                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.maxNotionalPerSymbolUsdt')}</span>
                      <input
                        type="number"
                        min={20}
                        max={50000000}
                        step={500}
                        placeholder="--"
                        aria-label={t('gianlucaWave.fields.maxNotionalPerSymbolUsdt')}
                        className={INPUT_CLS}
                        value={form.max_notional_per_symbol_usdt ?? ''}
                        onChange={e =>
                          updateField(
                            'max_notional_per_symbol_usdt',
                            e.target.value.trim() === '' ? null : Number(e.target.value),
                          )
                        }
                      />
                    </label>
                  </div>
                </div>

                {/* Sub-block B: Structure, Regime & Quality Filters */}
                <div className="space-y-3">
                  <div className="text-[12px] font-medium text-ink-2">{t('gianlucaWave.groups.advFilters')}</div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block">
                        <span className={LABEL_CLS}>{t('gianlucaWave.fields.valueAreaMode')}</span>
                        <select
                          aria-label={t('gianlucaWave.fields.valueAreaMode')}
                          className={INPUT_CLS}
                          value={form.value_area_mode}
                          onChange={e => updateField('value_area_mode', e.target.value as ValueAreaMode)}
                        >
                          <option value="intraday_expanding">{t('gianlucaWave.fields.vaIntraday')}</option>
                          <option value="rolling_24h">{t('gianlucaWave.fields.vaRolling24h')}</option>
                        </select>
                      </label>
                      {form.value_area_mode === 'intraday_expanding' && (
                        <p className="text-[11px] text-ink-4 mt-1">
                          {t('gianlucaWave.fields.vaAutoColdStartHint', { bars: liveColdStartBars })}
                        </p>
                      )}
                    </div>

                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.minStopPolicy')}</span>
                      <select
                        aria-label={t('gianlucaWave.fields.minStopPolicy')}
                        className={INPUT_CLS}
                        value={form.min_stop_policy}
                        onChange={e => updateField('min_stop_policy', e.target.value as MinStopPolicy)}
                      >
                        <option value="clamp">{t('gianlucaWave.fields.minStopClamp')}</option>
                        <option value="reject">{t('gianlucaWave.fields.minStopReject')}</option>
                      </select>
                    </label>

                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.minQualityScore')}</span>
                      <input
                        type="number"
                        min={0}
                        max={6}
                        step={1}
                        aria-label={t('gianlucaWave.fields.minQualityScore')}
                        className={INPUT_CLS}
                        value={form.min_quality_score}
                        onChange={e => updateField('min_quality_score', Math.round(Number(e.target.value)))}
                      />
                    </label>
                  </div>

                  {/* Paired conditional toggle cards (zero dead inputs) */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                    {/* ATR Percentile Band */}
                    <div className="sf-well p-3 space-y-2.5">
                      <label className={CHECK_CLS}>
                        <input
                          type="checkbox"
                          checked={form.enable_atr_regime_filter}
                          onChange={e => updateField('enable_atr_regime_filter', e.target.checked)}
                        />
                        <span>{t('gianlucaWave.fields.enableAtrRegimeFilter')}</span>
                      </label>
                      {form.enable_atr_regime_filter && (
                        <div className="grid grid-cols-2 gap-2.5">
                          <label className="block">
                            <span className={LABEL_CLS}>{t('gianlucaWave.fields.allowedAtrPctMin')}</span>
                            <input
                              type="number"
                              min={0}
                              max={95}
                              step={1}
                              aria-label={t('gianlucaWave.fields.allowedAtrPctMin')}
                              className={INPUT_CLS}
                              value={form.allowed_atr_pct_min}
                              onChange={e => updateField('allowed_atr_pct_min', Number(e.target.value))}
                            />
                          </label>
                          <label className="block">
                            <span className={LABEL_CLS}>{t('gianlucaWave.fields.allowedAtrPctMax')}</span>
                            <input
                              type="number"
                              min={5}
                              max={100}
                              step={1}
                              aria-label={t('gianlucaWave.fields.allowedAtrPctMax')}
                              className={INPUT_CLS}
                              value={form.allowed_atr_pct_max}
                              onChange={e => updateField('allowed_atr_pct_max', Number(e.target.value))}
                            />
                          </label>
                        </div>
                      )}
                    </div>

                    {/* Independent BOCPD Filter */}
                    <div className="sf-well p-3 space-y-2.5">
                      <label className={CHECK_CLS}>
                        <input
                          type="checkbox"
                          checked={form.enable_bocpd}
                          onChange={e => updateField('enable_bocpd', e.target.checked)}
                        />
                        <span>{t('gianlucaWave.fields.enableBocpd')}</span>
                      </label>
                      {form.enable_bocpd && (
                        <div>
                          <label className="block">
                            <span className={LABEL_CLS}>{t('gianlucaWave.fields.bocpdMaxRegimeAge')}</span>
                            <input
                              type="number"
                              min={5}
                              max={240}
                              step={5}
                              placeholder="--"
                              aria-label={t('gianlucaWave.fields.bocpdMaxRegimeAge')}
                              className={INPUT_CLS}
                              value={form.bocpd_max_regime_age ?? ''}
                              onChange={e =>
                                updateField(
                                  'bocpd_max_regime_age',
                                  e.target.value.trim() === '' ? null : Math.round(Number(e.target.value)),
                                )
                              }
                            />
                          </label>
                          {form.bocpd_max_regime_age != null && (
                            <p className="text-[11px] font-code text-ink-4 mt-1">
                              {t('gianlucaWave.fields.barsDurationHint', {
                                duration: formatBarsDuration(form.bocpd_max_regime_age, form.timeframe_minutes),
                              })}
                            </p>
                          )}
                        </div>
                      )}
                    </div>

                    {/* Wave Exhaustion Sizing */}
                    <div className="sf-well p-3 space-y-2.5">
                      <label className={CHECK_CLS}>
                        <input
                          type="checkbox"
                          checked={form.enable_wave_exhaustion}
                          onChange={e => updateField('enable_wave_exhaustion', e.target.checked)}
                        />
                        <span>{t('gianlucaWave.fields.enableWaveExhaustion')}</span>
                      </label>
                      {form.enable_wave_exhaustion && (
                        <label className="block max-w-xs">
                          <span className={LABEL_CLS}>{t('gianlucaWave.fields.exhaustionScale')}</span>
                          <input
                            type="number"
                            min={0.1}
                            max={1.0}
                            step={0.05}
                            aria-label={t('gianlucaWave.fields.exhaustionScale')}
                            className={INPUT_CLS}
                            value={form.exhaustion_scale}
                            onChange={e => updateField('exhaustion_scale', Number(e.target.value))}
                          />
                        </label>
                      )}
                    </div>

                    {/* Serial Loss Shadow Dormancy */}
                    <div className="sf-well p-3 space-y-2.5">
                      <label className={CHECK_CLS}>
                        <input
                          type="checkbox"
                          checked={form.enable_serial_filter}
                          onChange={e => updateField('enable_serial_filter', e.target.checked)}
                        />
                        <span>{t('gianlucaWave.fields.enableSerialFilter')}</span>
                      </label>
                      {form.enable_serial_filter && (
                        <label className="block max-w-xs">
                          <span className={LABEL_CLS}>{t('gianlucaWave.fields.serialFilterScope')}</span>
                          <select
                            aria-label={t('gianlucaWave.fields.serialFilterScope')}
                            className={INPUT_CLS}
                            value={form.serial_filter_scope}
                            onChange={e => updateField('serial_filter_scope', e.target.value as SerialFilterScope)}
                          >
                            <option value="per_symbol">{t('gianlucaWave.fields.scopePerSymbol')}</option>
                            <option value="portfolio">{t('gianlucaWave.fields.scopePortfolio')}</option>
                          </select>
                        </label>
                      )}
                    </div>
                  </div>
                </div>

                {/* Sub-block C: Cadence & Portfolio Overflow */}
                <div className="space-y-2">
                  <div className="text-[12px] font-medium text-ink-2">{t('gianlucaWave.groups.advCadence')}</div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.maxTradesPerDayPerSymbol')}</span>
                      <input
                        type="number"
                        min={1}
                        max={10}
                        step={1}
                        aria-label={t('gianlucaWave.fields.maxTradesPerDayPerSymbol')}
                        className={INPUT_CLS}
                        value={form.max_trades_per_day_per_symbol}
                        onChange={e => updateField('max_trades_per_day_per_symbol', Math.round(Number(e.target.value)))}
                      />
                    </label>

                    <div>
                      <label className="block">
                        <span className={LABEL_CLS}>{t('gianlucaWave.fields.symbolLossCooldownBars')}</span>
                        <input
                          type="number"
                          min={0}
                          max={96}
                          step={1}
                          aria-label={t('gianlucaWave.fields.symbolLossCooldownBars')}
                          className={INPUT_CLS}
                          value={form.symbol_loss_cooldown_bars}
                          onChange={e => updateField('symbol_loss_cooldown_bars', Math.round(Number(e.target.value)))}
                        />
                      </label>
                      <p className="text-[11px] font-code text-ink-4 mt-1">
                        {t('gianlucaWave.fields.barsDurationHint', {
                          duration: formatBarsDuration(form.symbol_loss_cooldown_bars, form.timeframe_minutes),
                        })}
                      </p>
                    </div>

                    <label className="block">
                      <span className={LABEL_CLS}>{t('gianlucaWave.fields.portfolioRiskPolicy')}</span>
                      <select
                        aria-label={t('gianlucaWave.fields.portfolioRiskPolicy')}
                        className={INPUT_CLS}
                        value={form.portfolio_risk_policy}
                        onChange={e => updateField('portfolio_risk_policy', e.target.value as PortfolioRiskPolicy)}
                      >
                        <option value="scale_down">{t('gianlucaWave.fields.policyScaleDown')}</option>
                        <option value="reject">{t('gianlucaWave.fields.policyReject')}</option>
                      </select>
                    </label>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Read-Only Execution Cost & Safety Invariants + Action Bar */}
          <div className="border-t border-line pt-4 space-y-3">
            <p className="font-code text-[11px] text-ink-4 break-words">
              {t('gianlucaWave.fields.assumptionsSummary', {
                entry: assumptions.entry_fee_bps,
                tp: assumptions.tp_fee_bps,
                slip: assumptions.slippage_bps,
                liq: assumptions.liquidation_fee_bps,
                safety: assumptions.leverage_safety_factor,
                kelly: assumptions.kelly_fraction_scale,
                cold: liveColdStartBars,
              })}
            </p>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  className="sf-btn sf-btn-secondary"
                  disabled={saving || resetting || running}
                  onClick={() => void handleSave()}
                >
                  <Save className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{saving ? t('gianlucaWave.actions.saving') : t('gianlucaWave.actions.save')}</span>
                </button>

                <button
                  type="button"
                  className="sf-btn sf-btn-secondary"
                  disabled={saving || resetting || running}
                  onClick={() => void handleReset()}
                >
                  <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{resetting ? t('gianlucaWave.actions.resetting') : t('gianlucaWave.actions.reset')}</span>
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-4">
                <label className={CHECK_CLS}>
                  <input
                    type="checkbox"
                    checked={costStress2x}
                    onChange={e => setCostStress2x(e.target.checked)}
                  />
                  <span className="text-[12px]">{t('gianlucaWave.fields.costStress2x')}</span>
                </label>

                <button
                  type="button"
                  className="sf-btn sf-btn-action"
                  disabled={running || saving || resetting}
                  onClick={() => void handleRunBacktest()}
                >
                  <Play className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>
                    {running
                      ? costStress2x
                        ? t('gianlucaWave.actions.running1x2x')
                        : t('gianlucaWave.actions.running1x')
                      : t('gianlucaWave.actions.runBacktest')}
                  </span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Latest Backtest Results */}
      {backtest && (
        <div className="border-t border-line pt-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="font-display text-[17px] text-ink">{t('gianlucaWave.results.heading')}</h4>
              <Tag tone={verdictTone(backtest.verdict)}>
                {backtest.verdict === 'PASS_EXPLORATORY'
                  ? t('gianlucaWave.badges.passExploratory')
                  : t('gianlucaWave.badges.insufficient')}
              </Tag>
              <Tag tone="sim">{backtest.stat_kind}</Tag>
            </div>
            <span className="font-code text-[12px] text-ink-4">
              {backtest.run_id} · {backtest.window[0]} → {backtest.window[1]} · {fmtNum(backtest.execution_elapsed_ms, 0)} ms
            </span>
          </div>

          {backtest.verdict_reasons.length > 0 && (
            <div className="sf-notice" data-tone="warn">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
              <div className="min-w-0">
                <span className="mr-1.5">{t('gianlucaWave.results.verdictReasonsLabel')}</span>
                <code className="font-code text-[12px]">{backtest.verdict_reasons.join(' · ')}</code>
              </div>
            </div>
          )}

          <Readout label={t('gianlucaWave.results.railLabel')}>
            <ReadoutItem
              lead
              label={t('gianlucaWave.results.netReturn1x')}
              value={fmtPct(backtest.cost_1x.total_return)}
              tone={
                backtest.cost_1x.total_return == null
                  ? 'muted'
                  : backtest.cost_1x.total_return > 0
                    ? 'up'
                    : 'down'
              }
              note={t('gianlucaWave.results.finalEqNote', { eq: fmtUsdt(backtest.cost_1x.final_equity) })}
            />
            <ReadoutItem
              label={t('gianlucaWave.results.netReturn2x')}
              value={fmtPct(backtest.cost_2x?.total_return)}
              tone={
                backtest.cost_2x?.total_return == null
                  ? 'muted'
                  : backtest.cost_2x.total_return > 0
                    ? 'up'
                    : 'down'
              }
              note={
                backtest.cost_2x
                  ? t('gianlucaWave.results.finalEqNote', { eq: fmtUsdt(backtest.cost_2x.final_equity) })
                  : t('gianlucaWave.results.stressSkippedNote')
              }
            />
            <ReadoutItem
              label={t('gianlucaWave.results.maxDrawdown')}
              value={fmtPct(backtest.cost_1x.max_drawdown)}
              tone={backtest.cost_1x.circuit_breaker_triggered ? 'down' : undefined}
              note={
                backtest.cost_1x.circuit_breaker_triggered
                  ? t('gianlucaWave.results.cbTriggered', { date: backtest.circuit_breaker_date_1x ?? NO_DATA })
                  : t('gianlucaWave.results.cbNotTriggered')
              }
            />
            <ReadoutItem
              label={t('gianlucaWave.results.winRatePayoff')}
              value={`${fmtPct(backtest.cost_1x.win_rate, 1)} / ${fmtNum(backtest.cost_1x.payoff_ratio, 2)}`}
              note={t('gianlucaWave.results.tradesNote', { n: backtest.cost_1x.trades })}
            />
            <ReadoutItem
              label={t('gianlucaWave.results.sharpeSortino')}
              value={`${fmtNum(backtest.cost_1x.sharpe_annualized, 2)} / ${fmtNum(backtest.cost_1x.sortino_annualized, 2)}`}
              note={t('gianlucaWave.results.sharpe2xNote', { val: fmtNum(backtest.cost_2x?.sharpe_annualized, 2) })}
            />
            <ReadoutItem
              label={t('gianlucaWave.results.liqStepRej')}
              value={`${backtest.cost_1x.liquidation_count} / ${backtest.cost_1x.step_min_notional_rejections}`}
              tone={backtest.cost_1x.liquidation_count > 0 ? 'down' : undefined}
              note={t('gianlucaWave.results.stepRejNote', {
                deg: backtest.cost_1x.bracket_leverage_downgrades,
                derisk: backtest.cost_1x.derisked_entries_by_drawdown,
              })}
            />
          </Readout>

          <EquityCurveSvg
            curve1x={backtest.equity_curve_1x}
            curve2x={backtest.equity_curve_2x}
            breakerDate={backtest.circuit_breaker_date_1x}
            title={t('gianlucaWave.results.curveTitle')}
            emptyText={t('gianlucaWave.results.curveEmpty')}
          />

          <div className="overflow-x-auto border-t border-line pt-3">
            <table className="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                  <th className="py-2 pr-3 font-normal">{t('gianlucaWave.results.tableColMetric')}</th>
                  <th className="py-2 pr-3 font-normal">{t('gianlucaWave.results.tableCol1x')}</th>
                  <th className="py-2 font-normal">{t('gianlucaWave.results.tableCol2x')}</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowFinalEquity')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">{fmtUsdt(backtest.cost_1x.final_equity)}</td>
                  <td className="py-1.5 font-code tabular-nums">{fmtUsdt(backtest.cost_2x?.final_equity)}</td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowPeakEquity')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">{fmtUsdt(backtest.cost_1x.peak_equity)}</td>
                  <td className="py-1.5 font-code tabular-nums">{fmtUsdt(backtest.cost_2x?.peak_equity)}</td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowGrossReturn')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">{fmtPct(backtest.cost_1x.gross_return)}</td>
                  <td className="py-1.5 font-code tabular-nums">{fmtPct(backtest.cost_2x?.gross_return)}</td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowNetReturn')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">{fmtPct(backtest.cost_1x.total_return)}</td>
                  <td className="py-1.5 font-code tabular-nums">{fmtPct(backtest.cost_2x?.total_return)}</td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowFeesSlipFund')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">
                    {fmtUsdt(backtest.cost_1x.total_fees)} / {fmtUsdt(backtest.cost_1x.total_slippage)} /{' '}
                    {fmtUsdt(backtest.cost_1x.total_funding)}
                  </td>
                  <td className="py-1.5 font-code tabular-nums">
                    {fmtUsdt(backtest.cost_2x?.total_fees)} / {fmtUsdt(backtest.cost_2x?.total_slippage)} /{' '}
                    {fmtUsdt(backtest.cost_2x?.total_funding)}
                  </td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowExpectancyR')}</td>
                  <td className="py-1.5 pr-3 font-code tabular-nums">{fmtNum(backtest.cost_1x.expectancy_r, 3)}</td>
                  <td className="py-1.5 font-code tabular-nums">{fmtNum(backtest.cost_2x?.expectancy_r, 3)}</td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowFundingStatus')}</td>
                  <td className="py-1.5 pr-3" colSpan={2}>
                    <div className="flex flex-wrap items-center gap-2">
                      <Tag tone={fundingTone(backtest.funding_diagnostics.status)}>
                        {backtest.funding_diagnostics.status || NO_DATA}
                      </Tag>
                      <span className="font-code text-[12px] text-ink-4">
                        {fmtPct(backtest.funding_diagnostics.coverage_ratio, 1)}
                      </span>
                    </div>
                  </td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowUnlockedSymbols')}</td>
                  <td className="py-1.5 font-code text-[12px]" colSpan={2}>
                    {Object.keys(backtest.cost_1x.symbols_unlocked_after_compounding ?? {}).length > 0
                      ? Object.entries(backtest.cost_1x.symbols_unlocked_after_compounding)
                          .map(([sym, info]) => `${sym} (@${info.equity}U)`)
                          .join(', ')
                      : t('gianlucaWave.results.noUnlocked')}
                  </td>
                </tr>
                <tr className="border-b border-line/60 text-ink-2">
                  <td className="py-1.5 pr-3">{t('gianlucaWave.results.rowStepRejBySymbol')}</td>
                  <td className="py-1.5 font-code text-[12px]" colSpan={2}>
                    {Object.keys(backtest.cost_1x.step_min_notional_rejections_by_symbol ?? {}).length > 0
                      ? Object.entries(backtest.cost_1x.step_min_notional_rejections_by_symbol)
                          .map(([sym, cnt]) => `${sym}:${cnt}`)
                          .join(', ')
                      : NO_DATA}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Recent Runs History */}
      <div className="border-t border-line pt-4 space-y-2">
        <h4 className="font-display text-[15px] text-ink">{t('gianlucaWave.results.runsHeading')}</h4>
        {runs.length === 0 ? (
          <p className="sf-empty text-left">{t('gianlucaWave.results.runsEmpty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead>
                <tr className="border-b border-line text-ink-4 font-code">
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colRunId')}</th>
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colWindow')}</th>
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colMode')}</th>
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colRet1x2x')}</th>
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colMdd')}</th>
                  <th className="py-1.5 pr-3 font-normal">{t('gianlucaWave.results.colTrades')}</th>
                  <th className="py-1.5 font-normal">{t('gianlucaWave.results.colVerdict')}</th>
                </tr>
              </thead>
              <tbody>
                {runs.map(r => (
                  <tr key={r.run_id} className="border-b border-line/60 text-ink-2">
                    <td className="py-1.5 pr-3 font-code">{r.run_id}</td>
                    <td className="py-1.5 pr-3 font-code">
                      {r.window[0]}..{r.window[1]} ({r.timeframe_minutes}m)
                    </td>
                    <td className="py-1.5 pr-3 font-code">{r.equity_mode}</td>
                    <td className="py-1.5 pr-3 font-code tabular-nums">
                      {fmtPct(r.total_return_1x)} / {fmtPct(r.total_return_2x)}
                    </td>
                    <td className="py-1.5 pr-3 font-code tabular-nums">{fmtPct(r.max_drawdown_1x)}</td>
                    <td className="py-1.5 pr-3 font-code tabular-nums">
                      {r.trades} / {r.liquidation_count}
                    </td>
                    <td className="py-1.5">
                      <Tag tone={verdictTone(r.verdict)}>{r.verdict || NO_DATA}</Tag>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
