import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { StanceType } from '../types';
import { formatBps, isNum } from '../utils/math';
import { opensBlocked } from '../utils/safety';
import { backendIntentFor } from '../utils/draftIntent';
import { useI18n } from '../i18n';
import { CheckCircle2, ChevronDown, ChevronUp, X } from 'lucide-react';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem, ReadoutTone } from './ui/Readout';
import { Tag, TagTone } from './ui/Tag';

export const DecisionCouncil: React.FC<{ onNavigateToExecution?: () => void }> = ({
  onNavigateToExecution,
}) => {
  const {
    councilConsensus,
    agentSeats,
    selectedSymbol,
    isAnalyzing,
    analysisProgressStep,
    analysisStatusText,
    runAnalysis,
    generateTradeIntent,
    applyRecommendedLeverage,
    latestAnalysis,
    safetyState,
  } = useSigForge();

  const { t } = useI18n();
  const [expandedTraceSeatId, setExpandedTraceSeatId] = useState<string | null>(null);
  const [intentFeedback, setIntentFeedback] = useState<{ type: 'SUCCESS' | 'WARN' | 'ERROR'; message: string } | null>(null);

  const regimeTone = (regime: string | undefined): ReadoutTone | undefined => {
    switch (regime) {
      case 'trending':
        return 'up';
      case 'high_volatility':
        return 'warn';
      case 'event_risk':
        return 'down';
      default:
        return undefined;
    }
  };

  const stanceTagTone = (stance: StanceType): TagTone => {
    switch (stance) {
      case 'STRONG_LONG':
      case 'LEAN_LONG':
        return 'up';
      case 'LEAN_SHORT':
      case 'STRONG_SHORT':
        return 'down';
      default:
        return 'neutral';
    }
  };

  // No backend analysis for this symbol yet: every consensus number reads "--" (never a seeded value).
  const hasConsensus = councilConsensus.source === 'backend';
  const horizonTone = (bps: number) => (!isNum(bps) ? 'text-ink-3' : bps >= 0 ? 'text-up' : 'text-down');
  const recLevLabel = councilConsensus.recommendedLeverage ? `${councilConsensus.recommendedLeverage}x` : '--';

  const handleApplyLeverage = () => {
    const lev = councilConsensus.recommendedLeverage;
    if (!lev) return;
    applyRecommendedLeverage(lev);
    setIntentFeedback({
      type: 'SUCCESS',
      message: t('council.feedback.levApplied', { lev, rationale: councilConsensus.recommendedLeverageRationale || '' }),
    });
  };

  // Only the backend's execution intent gives a direction; HOLD (no intent) drafts nothing.
  const backendIntent = backendIntentFor(latestAnalysis, selectedSymbol);
  const draftBlockedReason = !hasConsensus
    ? t('council.noAnalysis', { symbol: selectedSymbol })
    : t('council.feedback.hold', {
        score: isNum(councilConsensus.compositeScore)
          ? `${councilConsensus.compositeScore > 0 ? '+' : ''}${councilConsensus.compositeScore}`
          : '--',
      });

  const handleGenerateIntent = () => {
    if (opensBlocked(safetyState)) {
      setIntentFeedback({
        type: 'ERROR',
        message:
          t('council.feedback.blocked', { state: safetyState }) +
          (safetyState === 'UNKNOWN' ? t('council.feedback.blockedUnknown') : t('council.feedback.blockedHalted')),
      });
      return;
    }
    if (!backendIntent) {
      setIntentFeedback({ type: 'WARN', message: draftBlockedReason });
      return;
    }

    const intent = generateTradeIntent(backendIntent.side, { backend: backendIntent });

    if (intent) {
      setIntentFeedback({
        type: 'SUCCESS',
        message: t('council.feedback.success', { side: intent.direction, lev: intent.leverage, size: intent.positionSizeUsdt }),
      });
      setTimeout(() => {
        if (onNavigateToExecution) {
          onNavigateToExecution();
        }
      }, 2000);
    } else {
      setIntentFeedback({
        type: 'WARN',
        message: t('council.feedback.limited'),
      });
    }
  };

  const stanceValue = hasConsensus ? councilConsensus.overallStance : '--';
  const stanceReadoutTone: ReadoutTone | undefined =
    !hasConsensus ? 'muted' : councilConsensus.overallStance === 'LONG' ? 'up' : councilConsensus.overallStance === 'SHORT' ? 'down' : undefined;

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('council.title')}
        badge={<span className="text-[14px] text-ink-3">({selectedSymbol})</span>}
        lede={t('council.subtitle')}
        actions={
          <>
            <button
              onClick={() => runAnalysis()}
              disabled={isAnalyzing}
              type="button"
              className="sf-btn sf-btn-secondary"
            >
              {t('council.rerun')}
            </button>
            <button
              onClick={handleApplyLeverage}
              disabled={!councilConsensus.recommendedLeverage}
              type="button"
              className="sf-btn sf-btn-secondary"
              title={t('council.applyLevTitle')}
            >
              {t('council.applyLev', { lev: recLevLabel })}
            </button>
          </>
        }
      >
        <Readout
          label={t('council.title')}
          action={
            <button
              onClick={handleGenerateIntent}
              disabled={!backendIntent}
              type="button"
              className="sf-btn sf-btn-primary"
              title={backendIntent ? t('council.formulateTitle') : draftBlockedReason}
            >
              {t('council.formulate')}
            </button>
          }
        >
          <ReadoutItem lead label={t('council.stanceHead')} value={stanceValue} tone={stanceReadoutTone} />
          <ReadoutItem
            label={t('council.composite')}
            value={!hasConsensus ? '--' : councilConsensus.compositeScore > 0 ? `+${councilConsensus.compositeScore}` : councilConsensus.compositeScore}
            note={t('council.range')}
          />
          <ReadoutItem
            label={t('council.conviction')}
            value={hasConsensus ? `${councilConsensus.convictionPct}%` : '--'}
            note={
              <span className="flex flex-wrap items-center gap-x-2">
                {hasConsensus && <span>{councilConsensus.convictionPct >= 70 ? t('council.high') : t('council.moderate')}</span>}
                <span>{t('council.votes')}</span>
                <span className="text-up">{t('council.longs', { n: councilConsensus.councilVoteBreakdown.longs })}</span>
                <span>{t('council.neutrals', { n: councilConsensus.councilVoteBreakdown.neutrals })}</span>
                <span className="text-down">{t('council.shorts', { n: councilConsensus.councilVoteBreakdown.shorts })}</span>
              </span>
            }
          />
          <ReadoutItem
            label={t('council.regimeHead')}
            value={hasConsensus ? councilConsensus.regime.replace('_', ' ') : '--'}
            tone={hasConsensus ? regimeTone(councilConsensus.regime) : 'muted'}
          />
          <ReadoutItem label={t('council.recLevHead')} value={recLevLabel} tone="sim" />
        </Readout>
      </ScreenHead>

      {/* User Feedback Banner */}
      {intentFeedback && (
        <div
          role={intentFeedback.type === 'ERROR' ? 'alert' : 'status'}
          className="sf-notice flex items-start justify-between gap-3"
          data-tone={intentFeedback.type === 'SUCCESS' ? 'up' : intentFeedback.type === 'WARN' ? 'warn' : 'down'}
        >
          <span className="min-w-0 break-words">{intentFeedback.message}</span>
          <button
            onClick={() => setIntentFeedback(null)}
            type="button"
            title={t('council.feedback.dismiss')}
            aria-label={t('council.feedback.dismiss')}
            className="sf-btn sf-btn-quiet sf-btn-sm shrink-0"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      )}

      {/* Rationale */}
      <p className="text-xs text-ink-2 max-w-3xl leading-relaxed">
        <span className="font-semibold text-ink">{t('council.rationale')}</span>
        {hasConsensus ? councilConsensus.summaryRationale : t('council.noAnalysis', { symbol: selectedSymbol })}
        {/* A leverage rationale only exists alongside a backend recommendation. */}
        {councilConsensus.recommendedLeverage && (
          <span className="block text-[12px] text-ink-3 mt-1">
            <span className="font-semibold text-sim">{t('council.levReason', { lev: recLevLabel })}</span>
            {councilConsensus.recommendedLeverageRationale || t('council.levReasonDefault')}
          </span>
        )}
      </p>

      {/* Analysis pipeline: one ordered step line */}
      <div className="sf-well space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className={`w-2 h-2 rounded-full ${isAnalyzing ? 'bg-tide motion-safe:animate-ping' : 'bg-up'}`} aria-hidden="true"></span>
            <span className="text-xs font-semibold text-ink">{isAnalyzing ? t('council.running') : t('council.healthy')}</span>
            <span className="text-xs text-ink-3">{selectedSymbol}</span>
            <span className="text-xs text-tide font-medium">{analysisStatusText}</span>
          </div>
          <button
            onClick={() => runAnalysis(undefined, true)}
            disabled={isAnalyzing}
            type="button"
            className="sf-btn sf-btn-quiet sf-btn-sm"
          >
            {isAnalyzing ? t('council.runningBtn') : t('council.run')}
          </button>
        </div>

        <ol className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-3">
          {[
            { num: 1, label: t('council.step.data'), desc: t('council.step.dataDesc') },
            { num: 2, label: t('council.step.forecast'), desc: t('council.step.forecastDesc') },
            { num: 3, label: t('council.step.hypothesis'), desc: t('council.step.hypothesisDesc') },
            { num: 4, label: t('council.step.council'), desc: t('council.step.councilDesc') },
          ].map(step => {
            const isCurrent = isAnalyzing && analysisProgressStep === step.num;
            const isDone = analysisProgressStep >= step.num;
            return (
              <li key={step.num} aria-current={isCurrent ? 'step' : undefined} className="min-w-0">
                <div className="flex items-center gap-1.5 text-[12px] text-ink-3">
                  <span>{t('council.step.label', { n: step.num })}</span>
                  {isDone && !isCurrent && <CheckCircle2 className="w-3 h-3 text-up" aria-hidden="true" />}
                </div>
                <div className={`text-xs truncate ${isCurrent ? 'font-semibold text-tide' : isDone ? 'font-medium text-ink' : 'font-medium text-ink-4'}`}>
                  {step.label}
                </div>
                <div className="text-[12px] text-ink-4 truncate">{step.desc}</div>
              </li>
            );
          })}
        </ol>
      </div>

      {/* Forecast: multi-horizon directional returns */}
      <Panel title={t('council.horizonTitle')} meta={t('council.netForecast')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th className="num">{t('council.h1')}</th>
                <th className="num">{t('council.h4')}</th>
                <th className="num">{t('council.h12')}</th>
                <th className="num">{t('council.h24')}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                {(['h1', 'h4', 'h12', 'h24'] as const).map(h => (
                  <td key={h} className={`num font-semibold tabular-nums ${horizonTone(councilConsensus.horizonBpsExpected[h])}`}>
                    {formatBps(councilConsensus.horizonBpsExpected[h])}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Forecast: technical indicators & microstructure readout */}
      {latestAnalysis?.indicators && (
        <Panel
          title={t('council.signalsTitle', { symbol: latestAnalysis.symbol, tf: latestAnalysis.timeframe })}
          meta={t('council.regime', { regime: latestAnalysis.regime })}
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10">
            <dl className="sf-kv">
              <dt>{t('council.price')}</dt>
              <dd className="font-semibold text-ink">${latestAnalysis.indicators.currentPrice}</dd>
              <dt>RSI(14)</dt>
              <dd className={`font-semibold ${
                latestAnalysis.indicators.rsi14 >= 70 ? 'text-down' : latestAnalysis.indicators.rsi14 <= 30 ? 'text-up' : 'text-ink'
              }`}>
                {latestAnalysis.indicators.rsi14}
              </dd>
              <dt>ATR(14)</dt>
              <dd className="font-semibold text-ink">
                ${latestAnalysis.indicators.atr14} ({latestAnalysis.indicators.atrPercent}%)
              </dd>
            </dl>
            <dl className="sf-kv">
              <dt>{t('council.volPct')}</dt>
              <dd className={`font-semibold ${latestAnalysis.indicators.volatilityPercentile > 75 ? 'text-warn' : 'text-ink'}`}>
                {latestAnalysis.indicators.volatilityPercentile}%
              </dd>
              <dt>EMA 9 / 21</dt>
              <dd className="font-semibold text-ink-2 break-all">
                ${latestAnalysis.indicators.ema9} / ${latestAnalysis.indicators.ema21}
              </dd>
              <dt>{t('council.volVsMa')}</dt>
              <dd className={`font-semibold ${latestAnalysis.indicators.volumeRatio20 > 1.2 ? 'text-tide' : 'text-ink-2'}`}>
                {latestAnalysis.indicators.volumeRatio20}x
              </dd>
            </dl>
          </div>
        </Panel>
      )}

      {/* Pre-flight snapped execution intent */}
      {latestAnalysis?.executionIntent && (
        <Panel
          title={t('council.intentReady')}
          /* The backend sends minNotionalPassed:null and venueFiltersApplied:false: nothing was checked. */
          badge={
            <Tag
              tone={
                latestAnalysis.executionIntent.minNotionalPassed === true
                  ? 'up'
                  : latestAnalysis.executionIntent.minNotionalPassed === false
                    ? 'down'
                    : 'warn'
              }
            >
              {latestAnalysis.executionIntent.minNotionalPassed === true
                ? t('council.minNotionalPassed')
                : latestAnalysis.executionIntent.minNotionalPassed === false
                  ? t('council.minNotionalFailed')
                  : t('council.minNotionalUnchecked')}
            </Tag>
          }
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10">
            <dl className="sf-kv">
              <dt>{t('council.side')}</dt>
              <dd className={`font-semibold ${latestAnalysis.executionIntent.side === 'BUY' ? 'text-up' : 'text-down'}`}>
                {latestAnalysis.executionIntent.side}
              </dd>
              <dt>{t('council.qty')}</dt>
              <dd className="font-semibold text-ink">
                {latestAnalysis.executionIntent.quantityStr ?? '--'}
                {latestAnalysis.executionIntent.stepSize && (
                  <span className="text-[12px] text-ink-3 font-normal"> {t('council.step2', { step: latestAnalysis.executionIntent.stepSize })}</span>
                )}
              </dd>
              <dt>{t('council.notional')}</dt>
              <dd className="font-semibold text-ink">${latestAnalysis.executionIntent.notionalUsdt} USDT</dd>
            </dl>
            <dl className="sf-kv">
              <dt>{t('council.dynLev')}</dt>
              <dd className="font-semibold text-sim">
                {latestAnalysis.executionIntent.recommendedLeverage ? `${latestAnalysis.executionIntent.recommendedLeverage}x` : '--'}
              </dd>
              <dt>{t('council.sl')}</dt>
              <dd className="font-semibold text-down">${latestAnalysis.executionIntent.stopLossPriceStr}</dd>
              <dt>{t('council.tp')}</dt>
              <dd className="font-semibold text-up">${latestAnalysis.executionIntent.takeProfitPriceStr}</dd>
            </dl>
          </div>
        </Panel>
      )}

      {/* Seat opinions: only seats a backend analysis returned, never seeded */}
      {agentSeats.length === 0 && <p className="sf-empty">{t('council.noSeats', { symbol: selectedSymbol })}</p>}
      {agentSeats.length > 0 && (
        <Panel>
          <ul className="sf-rows">
            {agentSeats.map(seat => {
              const isExpanded = expandedTraceSeatId === seat.id;

              return (
                <li key={seat.id} className="py-5 first:pt-0 last:pb-0 space-y-3">
                  {/* Agent header */}
                  <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="font-semibold text-sm text-ink">{seat.name}</span>
                        <span className="text-[12px] text-ink-3">
                          {t('council.weight', { w: Number.isFinite(seat.weight) ? `${(seat.weight * 100).toFixed(0)}%` : '--' })}
                        </span>
                      </div>
                      <div className="text-[12px] text-ink-3">{seat.role}</div>
                    </div>
                    <Tag tone={stanceTagTone(seat.stance)}>{t(`council.stance.${seat.stance}`)}</Tag>
                  </div>

                  {/* Score & confidence */}
                  <dl className="flex flex-wrap gap-x-8 gap-y-1 text-xs">
                    <div>
                      <dt className="text-[12px] text-ink-3">{t('council.agentScore')}</dt>
                      <dd className="font-semibold text-ink tabular-nums">{seat.score > 0 ? `+${seat.score}` : seat.score}</dd>
                    </div>
                    <div>
                      <dt className="text-[12px] text-ink-3">{t('council.confidence')}</dt>
                      <dd className="font-semibold text-ink tabular-nums">{Number.isFinite(seat.confidence) ? `${(seat.confidence * 100).toFixed(0)}%` : '--'}</dd>
                    </div>
                  </dl>

                  {/* Detected signals */}
                  <div>
                    <h4 className="sf-subhead">{t('council.signals')}</h4>
                    <ul className="mt-1 space-y-1">
                      {seat.signals.map((sig, sIdx) => (
                        <li key={sIdx} className="text-xs text-ink-2 break-words">
                          {sig}
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Reasoning quote */}
                  <p className="text-xs text-ink-3 italic leading-relaxed">"{seat.reasoning}"</p>

                  {/* Tool trace collapsible */}
                  <div>
                    <button
                      onClick={() => setExpandedTraceSeatId(isExpanded ? null : seat.id)}
                      type="button"
                      aria-expanded={isExpanded}
                      className="sf-btn sf-btn-quiet sf-btn-sm"
                    >
                      <span>{t('council.trace', { n: seat.toolTrace.length })}</span>
                      {isExpanded ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
                    </button>

                    {isExpanded && (
                      <ul className="sf-rows mt-2 text-xs">
                        {seat.toolTrace.map((trace, tIdx) => (
                          <li key={tIdx} className="py-2 first:pt-0">
                            <div className="flex items-center justify-between gap-3">
                              <span className="font-code text-ink-2 break-all">{trace.tool}</span>
                              <span className="text-ink-3 text-[12px] tabular-nums shrink-0">{trace.latencyMs}ms</span>
                            </div>
                            <div className="text-[12px] text-ink-3 mt-0.5 break-words">{trace.result}</div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </Panel>
      )}
    </div>
  );
};
