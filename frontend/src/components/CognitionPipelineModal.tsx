import React from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { CheckCircle2, RotateCcw, X } from 'lucide-react';
import { Tag } from './ui/Tag';
import { formatBps, formatUsdt, formatPercent, formatNum, isNum } from '../utils/math';
import { backendIntentFor } from '../utils/draftIntent';
import { forecastFromAnalysis } from '../utils/councilAnalysis';
import { useI18n } from '../i18n';

interface CognitionPipelineModalProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigateToCouncil?: () => void;
  onNavigateToExecution?: () => void;
  onNavigateToScanner?: () => void;
}

export const CognitionPipelineModal: React.FC<CognitionPipelineModalProps> = ({
  isOpen,
  onClose,
  onNavigateToCouncil,
  onNavigateToExecution,
  onNavigateToScanner,
}) => {
  const {
    selectedSymbol,
    isAnalyzing,
    analysisProgressStep,
    analysisStatusText,
    latestAnalysis,
    councilConsensus,
    runAnalysis,
    generateTradeIntent,
    currentSnapshot,
  } = useSigForge();
  const { t } = useI18n();
  // Hooks stay above the early return (rules of hooks).
  const [stageFailed, setStageFailed] = React.useState(false);
  const titleId = React.useId();

  if (!isOpen) return null;

  // One backend request with no per-stage progress: stages read pending while it runs, all done once it returned.
  const stagesDone = !isAnalyzing && analysisProgressStep >= 4 && !!latestAnalysis;
  const ind = latestAnalysis?.indicators;
  const seats = latestAnalysis?.seats || [];
  const intent = latestAnalysis?.executionIntent;
  const fc = forecastFromAnalysis(latestAnalysis);

  // Before a backend analysis exists the council has no verdict: fallbacks read "--".
  const hasConsensus = councilConsensus.source === 'backend';
  // Only the backend's execution intent gives a direction; HOLD (no intent) stages nothing.
  const backendIntent = backendIntentFor(latestAnalysis, selectedSymbol);
  const targetDirection = backendIntent?.side ?? null;

  const handleStageIntent = () => {
    setStageFailed(false);
    if (!backendIntent) return;
    const drafted = generateTradeIntent(backendIntent.side, { backend: backendIntent });
    if (!drafted) {
      setStageFailed(true);
      return;
    }
    onClose();
    if (onNavigateToExecution) {
      onNavigateToExecution();
    }
  };

  const handleGoCouncil = () => {
    onClose();
    if (onNavigateToCouncil) {
      onNavigateToCouncil();
    }
  };



  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-scrim backdrop-blur-[2px] animate-fadeIn">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="bg-surface ring-1 ring-line rounded-xl w-full max-w-4xl shadow-2xl flex flex-col max-h-[90vh] overflow-hidden"
      >
        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-line flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h3 id={titleId}>{t('pipeline.title')}</h3>
              <span className="text-xs font-semibold text-ink-2">{selectedSymbol}</span>
              {latestAnalysis && <Tag tone="up">{t('pipeline.received')}</Tag>}
            </div>
            <p className="sf-panel-meta">{t('pipeline.subtitle')}</p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => runAnalysis(selectedSymbol, true)}
              disabled={isAnalyzing}
              type="button"
              className="sf-btn sf-btn-secondary"
              title={t('pipeline.rerunTitle')}
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isAnalyzing ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span className="hidden sm:inline">{isAnalyzing ? t('pipeline.executing') : t('pipeline.rerun')}</span>
            </button>
            <button
              onClick={onClose}
              type="button"
              title={t('pipeline.close')}
              aria-label={t('pipeline.close')}
              className="sf-btn sf-btn-quiet"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        {/* Scrollable body: the stage line, then ruled sections */}
        <div className="px-6 py-5 overflow-y-auto flex-1 text-ink-2 text-xs space-y-7">
          {/* Real-time 4-stage line */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-ink-2 flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${isAnalyzing ? 'bg-tide motion-safe:animate-ping' : 'bg-up'}`} aria-hidden="true"></span>
                {isAnalyzing ? t('pipeline.inProgress') : t('pipeline.completed')}
              </span>
              <span className="text-xs text-tide font-medium">{analysisStatusText}</span>
            </div>

            <ol className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-3">
              {[
                { num: 1, id: t('pipeline.step.data'), desc: t('pipeline.step.dataDesc') },
                { num: 2, id: t('pipeline.step.forecast'), desc: t('pipeline.step.forecastDesc') },
                { num: 3, id: t('pipeline.step.seats'), desc: t('pipeline.step.seatsDesc') },
                { num: 4, id: t('pipeline.step.council'), desc: t('pipeline.step.councilDesc') },
              ].map(step => {
                const isDone = stagesDone;
                return (
                  <li key={step.num} className="min-w-0 flex items-start gap-2">
                    <span className="mt-0.5 shrink-0">
                      {isDone ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-up" aria-hidden="true" />
                      ) : (
                        <span className="w-3.5 h-3.5 rounded-full border border-line-strong text-[12px] inline-flex items-center justify-center text-ink-3 tabular-nums">
                          {step.num}
                        </span>
                      )}
                    </span>
                    <span className="min-w-0">
                      <span className={`block text-xs truncate ${isDone ? 'font-medium text-ink' : 'font-medium text-ink-4'}`}>
                        {step.id}
                      </span>
                      <span className="block text-[12px] text-ink-4 truncate">{step.desc}</span>
                    </span>
                  </li>
                );
              })}
            </ol>
          </div>

          {/* Market data */}
          <section className="border-t border-line pt-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="sf-subhead">{t('pipeline.data.title')}</h4>
              <Tag tone={latestAnalysis ? 'up' : 'neutral'}>
                {latestAnalysis ? t('pipeline.data.received') : t('pipeline.data.none')}
              </Tag>
            </div>
            <dl className="sf-kv">
              <dt>{t('pipeline.data.price')}</dt>
              <dd className="font-semibold text-ink">
                {isNum(ind?.currentPrice) ? `$${ind.currentPrice.toLocaleString('en-US')}` : '--'}
              </dd>
              <dt>{t('pipeline.data.funding')}</dt>
              <dd className="font-semibold text-ink">
                {isNum(currentSnapshot?.fundingRate8h)
                  ? `${currentSnapshot.fundingRate8h >= 0 ? '+' : ''}${(currentSnapshot.fundingRate8h * 100).toFixed(4)}% (${(currentSnapshot.fundingRate8h * 3 * 365 * 100).toFixed(2)}% APR)`
                  : '--'}
              </dd>
              <dt>{t('pipeline.data.timeframe')}</dt>
              <dd className="font-semibold text-ink">{latestAnalysis?.timeframe ?? '--'}</dd>
              <dt>{t('pipeline.data.provenance')}</dt>
              <dd className="font-semibold text-ink">Binance USDT-M</dd>
            </dl>
          </section>

          {/* Forecast: the backend forecast itself (one horizon), then the bridge's display indicators */}
          <section className="border-t border-line pt-5 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead">{t('pipeline.forecast.title')}</h4>
              <span className="text-[12px] text-ink-3">{t('pipeline.forecast.confNote')}</span>
            </div>
            <dl className="sf-kv">
              <dt>{t('pipeline.forecast.trend')}</dt>
              <dd className="font-semibold text-ink">{fc?.trend ?? '--'}</dd>
              <dt>
                {t('pipeline.forecast.return', {
                  bars: isNum(fc?.horizonBars) ? fc.horizonBars : '--', tf: fc?.timeframe ?? '--',
                })}
              </dt>
              <dd className={`font-semibold ${!isNum(fc?.returnBps) ? 'text-ink-4' : fc.returnBps >= 0 ? 'text-up' : 'text-down'}`}>
                {formatBps(fc?.returnBps)}
              </dd>
              <dt>{t('pipeline.forecast.prob')}</dt>
              <dd className="font-semibold text-ink">{formatNum(isNum(fc?.directionProb) ? fc.directionProb * 100 : null, 0, '%')}</dd>
              <dt>{t('pipeline.forecast.conf')}</dt>
              <dd className="font-semibold text-ink">{formatNum(isNum(fc?.confidence) ? fc.confidence * 100 : null, 0, '%')}</dd>
            </dl>
            <h5 className="text-[12px] font-semibold text-ink-3 pt-1">{t('pipeline.forecast.indicators')}</h5>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10">
              <dl className="sf-kv">
                <dt>RSI(14)</dt>
                <dd className="font-semibold text-ink">{formatNum(ind?.rsi14, 1)}</dd>
                <dt>ATR(14)</dt>
                <dd className="font-semibold text-ink">{isNum(ind?.atr14) ? `$${ind.atr14}` : '--'}</dd>
                <dt>{t('pipeline.forecast.volPct')}</dt>
                <dd className="font-semibold text-ink">{formatNum(ind?.volatilityPercentile, 0, '%')}</dd>
              </dl>
              <dl className="sf-kv">
                <dt>EMA 9 / 21</dt>
                <dd className="font-semibold text-ink">
                  {isNum(ind?.ema9) ? `$${Math.round(ind.ema9)}` : '--'} / {isNum(ind?.ema21) ? `$${Math.round(ind.ema21)}` : '--'}
                </dd>
                <dt>{t('pipeline.forecast.volRatio')}</dt>
                <dd className="font-semibold text-ink">{formatNum(ind?.volumeRatio20, 2, 'x')}</dd>
                <dt>{t('pipeline.forecast.bbWidth')}</dt>
                <dd className="font-semibold text-ink">
                  {isNum(ind?.bollingerBands?.bandwidth) ? `${(ind.bollingerBands.bandwidth * 100).toFixed(2)}%` : '--'}
                </dd>
              </dl>
            </div>
          </section>

          {/* Seat scoring: the council seats the backend returned (no hypothesis is evaluated in this pipeline) */}
          <section className="border-t border-line pt-5 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead">{t('pipeline.seats.title', { n: seats.length || '--' })}</h4>
              <span className="text-[12px] text-ink-3">{t('pipeline.seats.weighting')}</span>
            </div>

            {seats.length === 0 && <p className="sf-empty">{t('pipeline.seats.empty')}</p>}
            {seats.length > 0 && (
              <ul className="sf-rows">
                {seats.map((s: any) => (
                  <li key={s.id} className="py-3 first:pt-0 last:pb-0 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                      <span className="font-semibold text-ink text-xs">{s.name}</span>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="text-[12px] text-ink-3">
                          {t('pipeline.seats.weight', { w: isNum(s.weight) ? `${(s.weight * 100).toFixed(0)}%` : '--' })}
                        </span>
                        <Tag tone={s.direction === 'LONG' ? 'up' : s.direction === 'SHORT' ? 'down' : 'neutral'}>
                          {s.direction} ({s.score > 0 ? `+${s.score}` : s.score})
                        </Tag>
                      </div>
                    </div>
                    <p className="text-[12px] text-ink-3 italic line-clamp-2">"{s.rationale}"</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Decision council: consensus & hard sizing truth */}
          <section className="border-t border-line pt-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="sf-subhead">{t('pipeline.council.title')}</h4>
              <Tag>{latestAnalysis?.regime || (hasConsensus ? councilConsensus.regime : '--')}</Tag>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10">
              <dl className="sf-kv">
                <dt>{t('pipeline.council.stance')}</dt>
                <dd
                  className={`font-semibold ${
                    latestAnalysis?.consensusDirection?.includes('BUY') || councilConsensus.overallStance === 'LONG'
                      ? 'text-up'
                      : latestAnalysis?.consensusDirection?.includes('SELL') || councilConsensus.overallStance === 'SHORT'
                      ? 'text-down'
                      : 'text-warn'
                  }`}
                >
                  {latestAnalysis?.consensusDirection || (hasConsensus ? councilConsensus.overallStance : '--')}
                </dd>
                <dt>{t('pipeline.council.grossEdge')}</dt>
                <dd className="font-semibold text-ink">
                  {isNum(latestAnalysis?.grossEdgeBps)
                    ? `${latestAnalysis.grossEdgeBps >= 0 ? '+' : ''}${latestAnalysis.grossEdgeBps} bps`
                    : '--'}
                </dd>
                <dt>{t('pipeline.council.composite')}</dt>
                <dd className="font-semibold text-ink">
                  {latestAnalysis?.consensusScore ?? (hasConsensus ? councilConsensus.compositeScore : '--')}
                </dd>
              </dl>
              <dl className="sf-kv">
                <dt>{t('pipeline.council.conviction')}</dt>
                <dd className="font-semibold text-ink">
                  {isNum(latestAnalysis?.confidence)
                    ? `${Math.round(latestAnalysis.confidence * 100)}%`
                    : hasConsensus
                    ? `${councilConsensus.convictionPct}%`
                    : '--'}
                </dd>
                <dt>{t('pipeline.council.lev')}</dt>
                <dd className="font-semibold text-sim">
                  {(() => {
                    const lev = intent?.recommendedLeverage ?? councilConsensus.recommendedLeverage;
                    return lev ? `${lev}x` : '--';
                  })()}
                </dd>
              </dl>
            </div>

            {/* Sizing Truth Check */}
            {intent ? (
              <div className="sf-well space-y-1">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="text-ink font-semibold">{t('pipeline.council.intentGenerated')}</span>
                  <span className="text-up font-semibold">{intent.side} {intent.quantityStr} {intent.symbol}</span>
                  <span className="text-ink-3 text-[12px]">(${intent.notionalUsdt} USDT)</span>
                </div>
                <div className="text-[12px] text-ink-3">
                  {t('pipeline.council.sl')}<span className="text-down">${intent.stopLossPriceStr ?? '--'}</span> | {t('pipeline.council.tp')}<span className="text-up">${intent.takeProfitPriceStr ?? '--'}</span>{' '}
                  {intent.venueFiltersApplied === true && intent.tickSize && intent.stepSize
                    ? t('pipeline.council.filters', { tick: intent.tickSize, step: intent.stepSize })
                    : t('pipeline.council.noFilters')}
                </div>
              </div>
            ) : (
              <p className="sf-empty">
                {latestAnalysis
                  ? t('pipeline.council.noIntent')
                  : t('pipeline.council.noAnalysis')}
              </p>
            )}
          </section>
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-4 border-t border-line flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-ink-3 min-w-0">
            <span className={`w-2 h-2 rounded-full shrink-0 ${latestAnalysis ? 'bg-up' : 'bg-ink-4'}`} aria-hidden="true"></span>
            <span className="break-words">
              {latestAnalysis
                ? t('pipeline.footer.last', { symbol: latestAnalysis.symbol ?? selectedSymbol, at: latestAnalysis.timestampUtc ?? '--' })
                : t('pipeline.footer.none')}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {stageFailed && <span className="text-[12px] text-warn">{t('pipeline.footer.stageFailed')}</span>}
            {onNavigateToScanner && (
              <button
                onClick={() => {
                  onClose();
                  onNavigateToScanner();
                }}
                type="button"
                className="sf-btn sf-btn-secondary"
              >
                {t('pipeline.footer.ranking')}
              </button>
            )}

            <button
              onClick={handleGoCouncil}
              type="button"
              className="sf-btn sf-btn-secondary"
            >
              {t('pipeline.footer.inspect')}
            </button>

            <button
              onClick={handleStageIntent}
              disabled={!targetDirection}
              type="button"
              className="sf-btn sf-btn-primary"
              title={
                !targetDirection
                  ? t(latestAnalysis ? 'pipeline.footer.holdTitle' : 'pipeline.council.noAnalysis')
                  : t('pipeline.footer.stageTitle', { side: targetDirection })
              }
            >
              <span>
                {!targetDirection
                  ? t(latestAnalysis ? 'pipeline.footer.hold' : 'pipeline.council.noAnalysis')
                  : t('pipeline.footer.stage', { side: targetDirection })}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
