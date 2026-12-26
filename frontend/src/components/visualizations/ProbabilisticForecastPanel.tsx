import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowUpRight, Pause, Play, RefreshCw } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { useI18n } from '../../i18n';
import { getObservatoryCopy } from '../../i18n/observatoryCopy';
import type { MarketSymbol } from '../../types';
import { apiFetch } from '../../utils/api';
import { handoffToResearch } from '../../utils/marketWorkbench';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import {
  formatPriceAdaptive,
  formatUtcClock,
  usePageVisible,
  VizStatusTag,
} from './vizUtils';

type ForecastModelId = 'har_rv_v1' | 'return_quantile_v1';

interface QuantilePoint {
  step: number;
  ts: number;
  q05: number;
  q10: number;
  q25: number;
  q50: number;
  q75: number;
  q90: number;
  q95: number;
  mean: number;
}

interface DensitySlice {
  step: number;
  label: string;
  ts: number;
  points: Array<{ x: number; density: number }>;
  median: number;
  iqrWidth: number;
}

interface RiskEventProbability {
  id: string;
  labelZh: string;
  labelEn: string;
  thresholdText: string;
  probability: number;
  horizonStep: number;
  category: 'volatility_regime' | 'tail_risk' | 'directional_prob';
}

interface HistoricalAuditPoint {
  ts: number;
  actual: number;
  predictedMedian: number;
  q10: number;
  q25: number;
  q75: number;
  q90: number;
  error: number;
  inside50: boolean;
  inside80: boolean;
  inside90: boolean;
}

interface CalibrationMetrics {
  sampleCount: number;
  rmse: number;
  mae: number;
  qlike: number | null;
  crps: number | null;
  pinballLossMean?: number | null;
  logScore?: number | null;
  meanIntervalWidth80?: number | null;
  coverage50: number;
  coverage80: number;
  coverage90: number;
  meanError: number;
  naiveBenchmarks?: {
    persistenceQlike: number | null;
    persistenceMae: number;
    persistenceRmse: number;
    rolling24MeanQlike: number | null;
    beatsPersistenceQlike: boolean | null;
    beatsRollingMeanQlike: boolean | null;
    qlikeSkillVsPersistencePct: number | null;
    naiveCrpsBps: number | null;
    beatsNaiveCrps: boolean | null;
  };
  horizonMetrics?: Array<{
    horizon: number;
    sampleCount: number;
    effectiveNonOverlappingN: number;
    qlike: number | null;
    persistenceQlike: number | null;
    beatsPersistence: boolean | null;
    mae: number;
    rmse: number;
    coverage80: number;
    meanIntervalWidth80: number;
  }>;
  pitCalibration?: {
    bins: number[];
    expectedPerBin: number;
    chiSqStat: number;
    chiSqCritical5: number;
    uniformPass: boolean;
  };
}

interface ForecastTrajectoryVersion {
  versionId: string;
  generatedAt: number;
  anchorBarTime: number;
  anchorValue: number;
  medianPath: Array<{ step: number; ts: number; value: number }>;
  q10End: number;
  q90End: number;
}

interface FrozenModelEntry {
  modelId: string;
  name: string;
  status: 'FROZEN';
  freezeId: string;
  until: string;
  sourcePath: string;
  noteZh: string;
  noteEn: string;
}

interface ProbabilisticForecastResponse {
  ts: number;
  status: 'LIVE' | 'STALE' | 'UNAVAILABLE';
  symbol: string;
  interval: string;
  horizonSteps: number;
  modelId: ForecastModelId;
  modelName: string;
  modelVersion: string;
  targetKind: 'VOLATILITY_RISK' | 'RETURN_DISTRIBUTION';
  unit: 'annualized_vol_pct' | 'price_usdt';
  qualificationStatus?: string;
  qualificationReasonZh?: string;
  qualificationReasonEn?: string;
  semanticGuardZh: string;
  semanticGuardEn: string;
  nonProductionNotice: string;
  generatedAt: number;
  lastClosedBarTime: number;
  sampleBarsUsed: number;
  currentObservedValue: number;
  currentPrice: number;
  modelParameters: Record<string, number>;
  observedHistory: Array<{ ts: number; value: number }>;
  fan: QuantilePoint[];
  densitySlices: DensitySlice[];
  riskEvents: RiskEventProbability[];
  historicalAudit: HistoricalAuditPoint[];
  calibration: CalibrationMetrics;
  trajectories: ForecastTrajectoryVersion[];
  frozenModels: FrozenModelEntry[];
}

const SYMBOLS: MarketSymbol[] = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'AVAX/USDT'];
const INTERVALS = ['15m', '1h', '4h', '1d'] as const;
const HORIZONS = [8, 12, 16, 24] as const;
const mono = 'font-code tabular-nums';

function formatVal(val: number | null | undefined, unit: 'annualized_vol_pct' | 'price_usdt'): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '--';
  return unit === 'annualized_vol_pct' ? `${val.toFixed(1)}%` : formatPriceAdaptive(val);
}

export const ProbabilisticForecastPanel: React.FC = () => {
  const { selectedSymbol, setSelectedSymbol } = useSigForge();
  const { locale, t } = useI18n();
  const isEn = locale === 'en';
  const pageVisible = usePageVisible();

  const [modelId, setModelId] = useState<ForecastModelId>('har_rv_v1');
  const [interval, setInterval] = useState<string>('1h');
  const [horizon, setHorizon] = useState<number>(16);
  const [showTrajectories, setShowTrajectories] = useState<boolean>(true);
  const [paused, setPaused] = useState<boolean>(false);
  const [hoverStep, setHoverStep] = useState<number | null>(null);

  const [data, setData] = useState<ProbabilisticForecastResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const cleanSymbol = useMemo(() => selectedSymbol.replace('/', '').toUpperCase(), [selectedSymbol]);
  const symbolChoices = useMemo(() => {
    if (SYMBOLS.includes(selectedSymbol)) return SYMBOLS;
    return [selectedSymbol, ...SYMBOLS.slice(0, 5)];
  }, [selectedSymbol]);

  const fetchForecast = useCallback(async () => {
    try {
      const qs = new URLSearchParams({
        symbol: cleanSymbol,
        interval,
        model: modelId,
        horizon: String(horizon),
      });
      const res = await apiFetch(`/api/forecast/probabilistic?${qs.toString()}`, {
        signal: AbortSignal.timeout(12_000),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = (await res.json()) as ProbabilisticForecastResponse;
      setData(payload);
      setError(null);
      setLoading(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  }, [cleanSymbol, interval, modelId, horizon]);

  useEffect(() => {
    setLoading(true);
    void fetchForecast();
  }, [fetchForecast]);

  useEffect(() => {
    if (paused || !pageVisible) return;
    const id = window.setInterval(() => {
      void fetchForecast();
    }, 30_000);
    return () => window.clearInterval(id);
  }, [fetchForecast, paused, pageVisible]);

  // SVG Fan Chart Geometry
  const fanGeo = useMemo(() => {
    if (!data || data.fan.length === 0 || data.observedHistory.length === 0) return null;
    const W = 780;
    const H = 290;
    const padL = 56;
    const padR = 18;
    const padT = 16;
    const padB = 30;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const hist = data.observedHistory.slice(-36);
    const totalPts = hist.length + data.fan.length;
    const allVals: number[] = [
      ...hist.map(h => h.value),
      ...data.fan.flatMap(f => [f.q05, f.q95]),
    ];
    let yMin = Math.min(...allVals);
    let yMax = Math.max(...allVals);
    const span = Math.max(1e-6, yMax - yMin);
    yMin = Math.max(data.unit === 'annualized_vol_pct' ? 0 : yMin - span * 0.1, yMin - span * 0.1);
    yMax = yMax + span * 0.1;

    const xOf = (idx: number) => padL + (idx / Math.max(1, totalPts - 1)) * plotW;
    const yOf = (v: number) => padT + ((yMax - v) / Math.max(1e-6, yMax - yMin)) * plotH;

    const anchorIdx = hist.length - 1;
    const anchorVal = hist[anchorIdx].value;

    const buildBand = (upperKey: keyof QuantilePoint, lowerKey: keyof QuantilePoint) => {
      const upper = [
        `${xOf(anchorIdx).toFixed(1)},${yOf(anchorVal).toFixed(1)}`,
        ...data.fan.map((p, i) => `${xOf(anchorIdx + 1 + i).toFixed(1)},${yOf(Number(p[upperKey])).toFixed(1)}`),
      ];
      const lower = [
        ...data.fan
          .slice()
          .reverse()
          .map((p, revI) => {
            const i = data.fan.length - 1 - revI;
            return `${xOf(anchorIdx + 1 + i).toFixed(1)},${yOf(Number(p[lowerKey])).toFixed(1)}`;
          }),
        `${xOf(anchorIdx).toFixed(1)},${yOf(anchorVal).toFixed(1)}`,
      ];
      return `M${upper.join(' L')} L${lower.join(' L')} Z`;
    };

    const obsPath = `M${hist.map((h, i) => `${xOf(i).toFixed(1)},${yOf(h.value).toFixed(1)}`).join(' L')}`;
    const medPath = `M${xOf(anchorIdx).toFixed(1)},${yOf(anchorVal).toFixed(1)} L${data.fan
      .map((p, i) => `${xOf(anchorIdx + 1 + i).toFixed(1)},${yOf(p.q50).toFixed(1)}`)
      .join(' L')}`;
    const meanPath = `M${xOf(anchorIdx).toFixed(1)},${yOf(anchorVal).toFixed(1)} L${data.fan
      .map((p, i) => `${xOf(anchorIdx + 1 + i).toFixed(1)},${yOf(p.mean).toFixed(1)}`)
      .join(' L')}`;

    const yTicks = Array.from({ length: 5 }, (_, i) => {
      const v = yMax - (i / 4) * (yMax - yMin);
      return { v, y: yOf(v) };
    });

    return {
      W,
      H,
      padL,
      padR,
      padT,
      padB,
      plotW,
      plotH,
      hist,
      anchorIdx,
      xOf,
      yOf,
      band90: buildBand('q95', 'q05'),
      band80: buildBand('q90', 'q10'),
      band50: buildBand('q75', 'q25'),
      obsPath,
      medPath,
      meanPath,
      yTicks,
    };
  }, [data]);

  // Walk-forward historical forecast vs actual SVG geometry
  const auditGeo = useMemo(() => {
    if (!data || data.historicalAudit.length < 4) return null;
    const W = 540;
    const H = 178;
    const padL = 52;
    const padR = 12;
    const padT = 12;
    const padB = 24;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const pts = data.historicalAudit;
    const vals = pts.flatMap(p => [p.actual, p.q10, p.q90]);
    let yMin = Math.min(...vals);
    let yMax = Math.max(...vals);
    const sp = Math.max(1e-6, yMax - yMin);
    yMin = Math.max(data.unit === 'annualized_vol_pct' ? 0 : yMin - sp * 0.08, yMin - sp * 0.08);
    yMax += sp * 0.08;

    const xOf = (i: number) => padL + (i / Math.max(1, pts.length - 1)) * plotW;
    const yOf = (v: number) => padT + ((yMax - v) / Math.max(1e-6, yMax - yMin)) * plotH;

    const band80 = `M${pts.map((p, i) => `${xOf(i).toFixed(1)},${yOf(p.q90).toFixed(1)}`).join(' L')} L${pts
      .slice()
      .reverse()
      .map((p, ri) => `${xOf(pts.length - 1 - ri).toFixed(1)},${yOf(p.q10).toFixed(1)}`)
      .join(' L')} Z`;
    const predPath = `M${pts.map((p, i) => `${xOf(i).toFixed(1)},${yOf(p.predictedMedian).toFixed(1)}`).join(' L')}`;
    const actPath = `M${pts.map((p, i) => `${xOf(i).toFixed(1)},${yOf(p.actual).toFixed(1)}`).join(' L')}`;

    return { W, H, padL, padT, plotW, plotH, pts, xOf, yOf, yMin, yMax, band80, predPath, actPath };
  }, [data]);

  const activeFanPoint = useMemo(() => {
    if (!data || data.fan.length === 0) return null;
    if (hoverStep !== null) {
      return data.fan.find(p => p.step === hoverStep) ?? data.fan[data.fan.length - 1];
    }
    return data.fan[data.fan.length - 1];
  }, [data, hoverStep]);

  const isVolModel = (data?.targetKind ?? (modelId === 'har_rv_v1' ? 'VOLATILITY_RISK' : 'RETURN_DISTRIBUTION')) === 'VOLATILITY_RISK';

  return (
    <Panel
      title={t('viz.forecast.title')}
      meta={t('viz.forecast.meta')}
      badge={
        <div className="flex flex-wrap items-center gap-1.5">
          <VizStatusTag state={paused ? 'REPLAY' : (data?.status ?? 'IDLE')} locale={locale} />
          <Tag tone={isVolModel ? 'warn' : 'sim'}>
            {isVolModel ? t('viz.forecast.tagVol') : t('viz.forecast.tagRet')}
          </Tag>
          {data?.qualificationStatus && (
            <Tag tone={data.qualificationStatus === 'LIMITED_OOS_EVIDENCE' ? 'up' : data.qualificationStatus === 'INSUFFICIENT_DATA' ? 'down' : 'warn'}>
              {data.qualificationStatus === 'LIMITED_OOS_EVIDENCE'
                ? t('workbench.networkExt.qualLimitedOos')
                : data.qualificationStatus === 'INSUFFICIENT_DATA'
                  ? t('workbench.networkExt.qualInsufficient')
                  : data.qualificationStatus === 'QUALIFIED_DISPLAY'
                    ? t('workbench.networkExt.qualQualified')
                    : t('workbench.networkExt.qualExperimental')}
            </Tag>
          )}
        </div>
      }
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label={t('viz.forecast.modelGroup')} className="flex items-center border border-line bg-canvas">
            <button
              type="button"
              aria-pressed={modelId === 'har_rv_v1'}
              onClick={() => setModelId('har_rv_v1')}
              className="px-2.5 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
            >
              {t('viz.forecast.modelHarRv')}
            </button>
            <button
              type="button"
              aria-pressed={modelId === 'return_quantile_v1'}
              onClick={() => setModelId('return_quantile_v1')}
              className="px-2.5 py-1 text-xs aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
            >
              {t('viz.forecast.modelRetQuantile')}
            </button>
          </div>

          <div role="group" aria-label={t('viz.forecast.assetGroup')} className="flex items-center border border-line bg-canvas">
            {symbolChoices.map(sym => (
              <button
                key={sym}
                type="button"
                aria-pressed={selectedSymbol === sym}
                onClick={() => setSelectedSymbol(sym)}
                className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
              >
                {sym.replace('/USDT', '')}
              </button>
            ))}
          </div>

          <div role="group" aria-label={t('viz.forecast.intervalGroup')} className="flex items-center border border-line bg-canvas">
            {INTERVALS.map(tf => (
              <button
                key={tf}
                type="button"
                aria-pressed={interval === tf}
                onClick={() => setInterval(tf)}
                className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover"
              >
                {tf}
              </button>
            ))}
          </div>

          <div role="group" aria-label={t('viz.forecast.horizonGroup')} className="flex items-center border border-line bg-canvas">
            {HORIZONS.map(h => (
              <button
                key={h}
                type="button"
                aria-pressed={horizon === h}
                onClick={() => setHorizon(h)}
                className="px-2 py-1 text-xs font-code aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover"
              >
                +{h}
              </button>
            ))}
          </div>

          <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => void fetchForecast()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
          </button>
          <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" aria-pressed={paused} onClick={() => setPaused(p => !p)}>
            {paused ? <Play className="w-3.5 h-3.5" aria-hidden="true" /> : <Pause className="w-3.5 h-3.5" aria-hidden="true" />}
          </button>
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={() =>
              handoffToResearch({
                originView: 'probability',
                symbol: selectedSymbol,
                interval,
                targetRoute: '#/models/backtests',
                reason: `${selectedSymbol} ${modelId} (${interval}, +${horizon}) read-only calibration handoff`,
              })
            }
          >
            <span>{t('workbench.networkExt.verifyBacktests')}</span>
            <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>
      }
      actionsBelow
    >
      {/* Strict Financial Semantic Guard Notice */}
      <div className="sf-notice mb-4" data-tone={isVolModel ? 'warn' : undefined}>
        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="min-w-0 text-xs">
          <div className="font-semibold text-ink">
            {data ? (isEn ? data.semanticGuardEn : data.semanticGuardZh) : t('viz.forecast.loadingProvenance')}
          </div>
          {data && (
            <>
              {(data.qualificationReasonEn || data.qualificationReasonZh) && (
                <div className="mt-1 text-ink-2">
                  {isEn ? data.qualificationReasonEn : data.qualificationReasonZh}
                </div>
              )}
              <div className={`${mono} mt-1 text-[11px] text-ink-4`}>
                {data.modelVersion} · target={data.targetKind} · unit={data.unit} · h={data.horizonSteps}×{data.interval} ·{' '}
                {t('viz.forecast.generated')} {formatUtcClock(data.generatedAt, true)} UTC ·{' '}
                {t('viz.forecast.lastBar')} {formatUtcClock(data.lastClosedBarTime, false)} UTC · n={data.sampleBarsUsed} · {data.nonProductionNotice}
              </div>
              <div className="mt-1 text-[11px] text-ink-3" data-testid="forecast-incomparability-guard">
                {getObservatoryCopy(locale).liveObs.forecastGuard}
              </div>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="sf-notice mb-4" data-tone="down" role="alert">
          {error}
        </div>
      )}

      {/* Key Probabilistic Readout Rail */}
      <Readout label={t('viz.forecast.readoutLabel')}>
        <ReadoutItem
          lead
          label={isVolModel ? t('viz.forecast.curVol') : t('viz.forecast.anchorPrice')}
          value={data ? formatVal(data.currentObservedValue, data.unit) : '--'}
          note={data ? `${selectedSymbol} · ${interval}` : '--'}
          tone="tide"
        />
        <ReadoutItem
          label={activeFanPoint ? t('viz.forecast.medianStep', { step: activeFanPoint.step }) : 'q50'}
          value={data && activeFanPoint ? formatVal(activeFanPoint.q50, data.unit) : '--'}
          note={activeFanPoint ? `${formatUtcClock(activeFanPoint.ts, false)} UTC` : '--'}
        />
        <ReadoutItem
          label={t('viz.forecast.band50')}
          value={
            data && activeFanPoint
              ? `${formatVal(activeFanPoint.q25, data.unit)} – ${formatVal(activeFanPoint.q75, data.unit)}`
              : '--'
          }
        />
        <ReadoutItem
          label={t('viz.forecast.band80')}
          value={
            data && activeFanPoint
              ? `${formatVal(activeFanPoint.q10, data.unit)} – ${formatVal(activeFanPoint.q90, data.unit)}`
              : '--'
          }
        />
        <ReadoutItem
          label={t('viz.forecast.coverage')}
          value={
            data
              ? `${Math.round(data.calibration.coverage50 * 100)}% / ${Math.round(data.calibration.coverage80 * 100)}% / ${Math.round(data.calibration.coverage90 * 100)}%`
              : '--'
          }
          note={
            data
              ? data.calibration.qlike !== null
                ? `QLIKE ${data.calibration.qlike.toFixed(3)} · RMSE ${data.calibration.rmse}`
                : `CRPS ${data.calibration.crps ?? '--'} bps · n=${data.calibration.sampleCount}`
              : '--'
          }
          tone="up"
        />
      </Readout>

      {/* Top Row: Forecast Fan Chart + Risk Event Probabilities */}
      <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <h4 className="m-0 text-sm font-semibold text-ink">
              {isVolModel ? t('viz.forecast.fanVolTitle') : t('viz.forecast.fanRetTitle')}
            </h4>
            <label className="flex items-center gap-1.5 text-xs text-ink-3 cursor-pointer">
              <input
                type="checkbox"
                checked={showTrajectories}
                onChange={e => setShowTrajectories(e.target.checked)}
                className="accent-tide"
              />
              <span>
                {t('viz.forecast.trajectoriesToggle', { n: data?.trajectories.length ?? 0 })}
              </span>
            </label>
          </div>

          {fanGeo && data ? (
            <svg
              viewBox={`0 0 ${fanGeo.W} ${fanGeo.H}`}
              className="w-full h-auto border border-line bg-surface"
              role="img"
              aria-label={t('viz.forecast.fanAria')}
            >
              {/* Grid lines & Y-axis */}
              {fanGeo.yTicks.map((tk, i) => (
                <g key={i}>
                  <line x1={fanGeo.padL} x2={fanGeo.W - fanGeo.padR} y1={tk.y} y2={tk.y} stroke="#f0f0ef" strokeWidth={1} />
                  <text x={fanGeo.padL - 6} y={tk.y + 3.5} textAnchor="end" fill="#6b6b6b" fontSize={10} fontFamily="JetBrains Mono, monospace">
                    {formatVal(tk.v, data.unit)}
                  </text>
                </g>
              ))}

              {/* Now vertical divider */}
              <line
                x1={fanGeo.xOf(fanGeo.anchorIdx)}
                x2={fanGeo.xOf(fanGeo.anchorIdx)}
                y1={fanGeo.padT}
                y2={fanGeo.H - fanGeo.padB}
                stroke="#d4d4d4"
                strokeDasharray="3 3"
              />
              <text
                x={fanGeo.xOf(fanGeo.anchorIdx) + 4}
                y={fanGeo.padT + 10}
                fill="#5c5c5c"
                fontSize={9.5}
                fontFamily="JetBrains Mono, monospace"
              >
                NOW · {formatUtcClock(data.lastClosedBarTime, false)}
              </text>

              {/* Nested Quantile Fan Bands (90% / 80% / 50%) */}
              <path d={fanGeo.band90} fill={isVolModel ? 'rgba(154, 92, 10, 0.08)' : 'rgba(4, 98, 211, 0.08)'} />
              <path d={fanGeo.band80} fill={isVolModel ? 'rgba(154, 92, 10, 0.14)' : 'rgba(4, 98, 211, 0.14)'} />
              <path d={fanGeo.band50} fill={isVolModel ? 'rgba(154, 92, 10, 0.24)' : 'rgba(4, 98, 211, 0.22)'} />

              {/* Historical Forecast Trajectory Ghosts (previous authentic runs) */}
              {showTrajectories &&
                data.trajectories.slice(0, -1).map((traj, ti) => {
                  const pts = traj.medianPath
                    .slice(0, data.fan.length)
                    .map((p, idx) => `${fanGeo.xOf(fanGeo.anchorIdx + 1 + idx).toFixed(1)},${fanGeo.yOf(p.value).toFixed(1)}`);
                  if (pts.length < 2) return null;
                  return (
                    <path
                      key={traj.versionId + ti}
                      d={`M${pts.join(' L')}`}
                      fill="none"
                      stroke="#4e41bb"
                      strokeWidth={1}
                      strokeDasharray="2 2"
                      opacity={0.38}
                    />
                  );
                })}

              {/* Observed historical curve */}
              <path d={fanGeo.obsPath} fill="none" stroke="#141414" strokeWidth={1.6} />

              {/* Median & Mean forecast curves */}
              <path d={fanGeo.meanPath} fill="none" stroke="#5c5c5c" strokeWidth={1.1} strokeDasharray="3 2" />
              <path d={fanGeo.medPath} fill="none" stroke={isVolModel ? '#9a5c0a' : '#0462d3'} strokeWidth={2} />

              {/* Interactive Horizon Hover Columns */}
              {data.fan.map((p, idx) => {
                const cx = fanGeo.xOf(fanGeo.anchorIdx + 1 + idx);
                const isHover = hoverStep === p.step;
                return (
                  <g key={p.step}>
                    {isHover && (
                      <>
                        <line x1={cx} x2={cx} y1={fanGeo.padT} y2={fanGeo.H - fanGeo.padB} stroke="#0462d3" strokeWidth={1} strokeDasharray="2 2" />
                        <circle cx={cx} cy={fanGeo.yOf(p.q50)} r={4} fill={isVolModel ? '#9a5c0a' : '#0462d3'} stroke="#ffffff" strokeWidth={1.5} />
                      </>
                    )}
                    <rect
                      x={cx - 10}
                      y={fanGeo.padT}
                      width={20}
                      height={fanGeo.plotH}
                      fill="transparent"
                      onMouseEnter={() => setHoverStep(p.step)}
                      onMouseLeave={() => setHoverStep(null)}
                    />
                  </g>
                );
              })}

              {/* X-axis horizon markers */}
              {[0, Math.floor(data.fan.length / 2), data.fan.length - 1].map(idx => {
                const p = data.fan[idx];
                if (!p) return null;
                return (
                  <text
                    key={p.step}
                    x={fanGeo.xOf(fanGeo.anchorIdx + 1 + idx)}
                    y={fanGeo.H - 8}
                    textAnchor="middle"
                    fill="#6b6b6b"
                    fontSize={9.5}
                    fontFamily="JetBrains Mono, monospace"
                  >
                    t+{p.step} ({formatUtcClock(p.ts, false)})
                  </text>
                );
              })}
            </svg>
          ) : (
            <p className="sf-empty">{loading ? t('viz.forecast.runningInference') : t('viz.forecast.noForecast')}</p>
          )}

          {/* Fan Legend */}
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-3">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span><span className="inline-block w-3 h-0.5 bg-ink align-middle mr-1" />{t('viz.forecast.legendObserved')}</span>
              <span><span className={`inline-block w-3 h-0.5 align-middle mr-1 ${isVolModel ? 'bg-warn' : 'bg-tide'}`} />{t('viz.forecast.legendMedian')}</span>
              <span>{t('viz.forecast.legendBands')}</span>
            </div>
            {data && (
              <span className={mono}>
                {Object.entries(data.modelParameters)
                  .slice(0, 3)
                  .map(([k, v]) => `${k}=${v}`)
                  .join(' · ')}
              </span>
            )}
          </div>
        </div>

        {/* Right Column: Risk Event Probabilities */}
        <div className="min-w-0 border-t border-line pt-4 lg:border-t-0 lg:border-l lg:pl-5 lg:pt-0">
          <h4 className="m-0 text-sm font-semibold text-ink mb-2">
            {isVolModel ? t('viz.forecast.riskVolTitle') : t('viz.forecast.riskRetTitle')}
          </h4>
          {data && data.riskEvents.length > 0 ? (
            <div className="space-y-3">
              {data.riskEvents.map(ev => {
                const pct = Math.round(ev.probability * 1000) / 10;
                const barTone =
                  ev.category === 'tail_risk'
                    ? ev.probability >= 0.35 ? 'bg-down' : 'bg-warn'
                    : ev.category === 'volatility_regime'
                      ? 'bg-warn'
                      : 'bg-tide';
                return (
                  <div key={ev.id} className="space-y-1">
                    <div className="flex items-baseline justify-between gap-2 text-xs">
                      <span className="text-ink-2 font-medium">{isEn ? ev.labelEn : ev.labelZh}</span>
                      <span className={`${mono} font-semibold text-ink`}>{pct.toFixed(1)}%</span>
                    </div>
                    <div className="h-2 w-full bg-inset overflow-hidden">
                      <div className={`h-full ${barTone}`} style={{ width: `${Math.min(100, Math.max(1, pct))}%` }} />
                    </div>
                    <div className="flex justify-between text-[11px] text-ink-4">
                      <span>{ev.thresholdText}</span>
                      <span className={mono}>t+{ev.horizonStep}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="sf-empty">--</p>
          )}
        </div>
      </div>

      {/* Bottom Row: Predictive Density Evolution + Walk-Forward Realized vs Forecast Calibration */}
      <div className="mt-6 grid grid-cols-1 gap-6 border-t border-line pt-5 lg:grid-cols-2">
        {/* Probability Density Slices Across Horizons */}
        <div className="min-w-0">
          <h4 className="m-0 text-sm font-semibold text-ink">
            {t('viz.forecast.densityTitle')}
          </h4>
          <p className="sf-panel-meta mb-3">
            {isVolModel ? t('viz.forecast.densityVolMeta') : t('viz.forecast.densityRetMeta')}
          </p>
          {data && data.densitySlices.length > 0 ? (
            <div className="grid grid-cols-2 gap-3">
              {data.densitySlices.map(sl => {
                const maxD = Math.max(1e-6, ...sl.points.map(p => p.density));
                const minX = sl.points[0]?.x ?? 0;
                const maxX = sl.points[sl.points.length - 1]?.x ?? 1;
                const xSpan = Math.max(1e-6, maxX - minX);
                const poly = sl.points
                  .map(p => `${(((p.x - minX) / xSpan) * 200).toFixed(1)},${(74 - (p.density / maxD) * 62).toFixed(1)}`)
                  .join(' ');
                return (
                  <div key={sl.step} className="border border-line bg-canvas p-2.5">
                    <div className="flex items-center justify-between text-[11px] mb-1">
                      <span className={`${mono} font-semibold text-ink`}>{sl.label}</span>
                      <span className={`${mono} text-ink-3`}>
                        med {sl.median.toFixed(1)}% · IQR {sl.iqrWidth.toFixed(1)}
                      </span>
                    </div>
                    <svg viewBox="0 0 200 80" className="w-full h-16">
                      <polygon
                        points={`0,74 ${poly} 200,74`}
                        fill={isVolModel ? 'rgba(154, 92, 10, 0.16)' : 'rgba(4, 98, 211, 0.16)'}
                      />
                      <polyline
                        points={poly}
                        fill="none"
                        stroke={isVolModel ? '#9a5c0a' : '#0462d3'}
                        strokeWidth={1.6}
                      />
                      <text x={2} y={79} fontSize={8.5} fill="#6b6b6b" fontFamily="JetBrains Mono, monospace">
                        {minX.toFixed(1)}%
                      </text>
                      <text x={198} y={79} textAnchor="end" fontSize={8.5} fill="#6b6b6b" fontFamily="JetBrains Mono, monospace">
                        {maxX.toFixed(1)}%
                      </text>
                    </svg>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="sf-empty">--</p>
          )}
        </div>

        {/* Walk-Forward Historical Forecast vs Realized Audit */}
        <div className="min-w-0">
          <h4 className="m-0 text-sm font-semibold text-ink">
            {t('viz.forecast.auditTitle')}
          </h4>
          <p className="sf-panel-meta mb-3">
            {t('viz.forecast.auditMeta')}
          </p>
          {auditGeo && data ? (
            <>
              <svg viewBox={`0 0 ${auditGeo.W} ${auditGeo.H}`} className="w-full h-auto border border-line bg-surface">
                <path d={auditGeo.band80} fill="rgba(4, 98, 211, 0.12)" />
                <path d={auditGeo.predPath} fill="none" stroke="#0462d3" strokeWidth={1.3} strokeDasharray="3 2" />
                <path d={auditGeo.actPath} fill="none" stroke="#141414" strokeWidth={1.5} />
                {auditGeo.pts.map((p, i) =>
                  !p.inside80 ? (
                    <circle key={p.ts} cx={auditGeo.xOf(i)} cy={auditGeo.yOf(p.actual)} r={2.5} fill="#c22c44" />
                  ) : null,
                )}
                <text x={auditGeo.padL - 5} y={auditGeo.padT + 8} textAnchor="end" fontSize={9.5} fill="#6b6b6b" fontFamily="JetBrains Mono, monospace">
                  {formatVal(auditGeo.yMax, data.unit)}
                </text>
                <text x={auditGeo.padL - 5} y={auditGeo.H - 24} textAnchor="end" fontSize={9.5} fill="#6b6b6b" fontFamily="JetBrains Mono, monospace">
                  {formatVal(auditGeo.yMin, data.unit)}
                </text>
              </svg>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-3">
                <span>
                  <span className="inline-block w-3 h-0.5 bg-ink align-middle mr-1" />{t('viz.forecast.legendRealized')}
                  <span className="inline-block w-3 h-0.5 bg-tide align-middle ml-3 mr-1" />{t('viz.forecast.legendHistForecast')}
                  <span className="inline-block w-2 h-2 rounded-full bg-down align-middle ml-3 mr-1" />{t('viz.forecast.legendOutside80')}
                </span>
                <span className={mono}>
                  MAE {data.calibration.mae} · Bias {data.calibration.meanError >= 0 ? '+' : ''}{data.calibration.meanError}
                  {data.calibration.pitCalibration && (
                    <> · {t('workbench.networkExt.forecastPitLabel')}={data.calibration.pitCalibration.chiSqStat} ({data.calibration.pitCalibration.uniformPass ? t('workbench.networkExt.forecastPitPass') : t('workbench.networkExt.forecastPitWarn')})</>
                  )}
                </span>
              </div>

              {/* OOS Naive Benchmarks & Multi-Horizon Calibration Table */}
              {data.calibration.horizonMetrics && data.calibration.horizonMetrics.length > 0 && (
                <div className="mt-3 border border-line bg-canvas p-2.5 text-[11px]">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <span className="font-semibold text-ink">{t('workbench.networkExt.forecastBenchTitle')}</span>
                    {data.calibration.naiveBenchmarks?.beatsPersistenceQlike !== null && data.calibration.naiveBenchmarks?.beatsPersistenceQlike !== undefined && (
                      <span className={`${mono} ${data.calibration.naiveBenchmarks.beatsPersistenceQlike ? 'text-up' : 'text-warn'}`}>
                        {data.calibration.naiveBenchmarks.beatsPersistenceQlike
                          ? t('workbench.networkExt.forecastBeatsPers')
                          : t('workbench.networkExt.forecastBelowPers')}
                        {data.calibration.naiveBenchmarks.qlikeSkillVsPersistencePct !== null
                          ? ` (${data.calibration.naiveBenchmarks.qlikeSkillVsPersistencePct > 0 ? '+' : ''}${data.calibration.naiveBenchmarks.qlikeSkillVsPersistencePct}%)`
                          : ''}
                      </span>
                    )}
                  </div>
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="text-ink-4 border-b border-line">
                        <th className="py-1 font-normal">{t('workbench.networkExt.horizonCol')}</th>
                        <th className="py-1 font-normal text-right">{t('workbench.networkExt.effNCol')}</th>
                        <th className="py-1 font-normal text-right">{t('workbench.networkExt.qlikeCol')}</th>
                        <th className="py-1 font-normal text-right">{t('workbench.networkExt.cov80Col')}</th>
                      </tr>
                    </thead>
                    <tbody className={mono}>
                      {data.calibration.horizonMetrics.map(hm => (
                        <tr key={hm.horizon} className="border-b border-line/50 last:border-b-0">
                          <td className="py-1 text-ink">h+{hm.horizon}</td>
                          <td className="py-1 text-right text-ink-3">{hm.effectiveNonOverlappingN} (n={hm.sampleCount})</td>
                          <td className="py-1 text-right text-ink">
                            {hm.qlike !== null ? `${hm.qlike} / ${hm.persistenceQlike ?? '--'}` : `CRPS ${data.calibration.crps ?? '--'} / ${data.calibration.naiveBenchmarks?.naiveCrpsBps ?? '--'}`}
                          </td>
                          <td className="py-1 text-right text-ink-2">
                            {Math.round(hm.coverage80 * 100)}% / {hm.meanIntervalWidth80}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          ) : (
            <p className="sf-empty">--</p>
          )}
        </div>
      </div>

      {/* Explicit Evidence Freeze Registry Strip (never enabled or simulated) */}
      {data && data.frozenModels.length > 0 && (
        <div className="mt-5 border-t border-line pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span className="text-xs font-semibold text-ink">
              {t('viz.forecast.frozenTitle')}
            </span>
            <span className={`${mono} text-[11px] text-ink-4`}>FREEZE-2026-11-05 · until 2027-01-31</span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {data.frozenModels.map(fm => (
              <div key={fm.modelId} className="border border-line bg-canvas p-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-code font-semibold text-ink">{fm.modelId}</span>
                  <VizStatusTag state="FROZEN" locale={locale} />
                </div>
                <div className="mt-1 text-[11px] text-ink-3 leading-snug">{isEn ? fm.noteEn : fm.noteZh}</div>
                <div className={`${mono} mt-1 text-[10.5px] text-ink-4 truncate`}>{fm.sourcePath}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
};
