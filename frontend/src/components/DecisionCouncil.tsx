import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { AgentSeat, RegimeType, StanceType } from '../types';
import { formatBps, isNum } from '../utils/math';
import { opensBlocked } from '../utils/safety';
import { useI18n } from '../i18n';
import {
  Cpu,
  Brain,
  ShieldCheck,
  TrendingUp,
  TrendingDown,
  Layers,
  Wrench,
  CheckCircle2,
  Clock,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  Flame,
  Sparkles,
  X,
} from 'lucide-react';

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
    selectedLeverage,
    applyRecommendedLeverage,
    latestAnalysis,
    safetyState,
    positions,
  } = useSigForge();

  const { t } = useI18n();
  const [expandedTraceSeatId, setExpandedTraceSeatId] = useState<string | null>(null);
  const [intentFeedback, setIntentFeedback] = useState<{ type: 'SUCCESS' | 'WARN' | 'ERROR'; message: string } | null>(null);

  const getRegimeColor = (regime: RegimeType) => {
    switch (regime) {
      case 'trending':
        return 'bg-emerald-950/80 text-emerald-400 border-emerald-800';
      case 'ranging':
        return 'bg-blue-950/80 text-blue-400 border-blue-800';
      case 'high_volatility':
        return 'bg-amber-950/80 text-amber-400 border-amber-800';
      case 'event_risk':
        return 'bg-rose-950/80 text-rose-400 border-rose-800';
    }
  };

  const getStanceBadge = (stance: StanceType) => {
    switch (stance) {
      case 'STRONG_LONG':
        return <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-900/60 text-emerald-300 border border-emerald-700/60 font-mono">{t('council.stance.STRONG_LONG')}</span>;
      case 'LEAN_LONG':
        return <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800 font-mono">{t('council.stance.LEAN_LONG')}</span>;
      case 'NEUTRAL':
        return <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-slate-800 text-slate-300 border border-slate-700 font-mono">{t('council.stance.NEUTRAL')}</span>;
      case 'LEAN_SHORT':
        return <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-rose-950 text-rose-400 border border-rose-800 font-mono">{t('council.stance.LEAN_SHORT')}</span>;
      case 'STRONG_SHORT':
        return <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-rose-900/60 text-rose-300 border border-rose-700/60 font-mono">{t('council.stance.STRONG_SHORT')}</span>;
    }
  };

  // No backend analysis for this symbol yet: every consensus number reads "--" (never a seeded value).
  const hasConsensus = councilConsensus.source === 'backend';
  const horizonTone = (bps: number) => (!isNum(bps) ? 'text-slate-400' : bps >= 0 ? 'text-emerald-400' : 'text-rose-400');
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

    if (positions.length >= 3) {
      setIntentFeedback({
        type: 'WARN',
        message: t('council.feedback.maxPositions'),
      });
      return;
    }

    const isHold = councilConsensus.overallStance === 'OBSERVE_ONLY' || 
      (councilConsensus.overallStance === 'NEUTRAL' && Math.abs(councilConsensus.compositeScore) < 0.15 && !latestAnalysis?.executionIntent?.side);

    if (isHold) {
      setIntentFeedback({
        type: 'WARN',
        message: t('council.feedback.hold', { score: `${councilConsensus.compositeScore > 0 ? '+' : ''}${councilConsensus.compositeScore}` }),
      });
      return;
    }

    // Determine target direction adhering strictly to Consensus & Seat Conviction
    let direction: 'BUY' | 'SELL';
    if (latestAnalysis?.executionIntent?.side) {
      direction = latestAnalysis.executionIntent.side;
    } else if (councilConsensus.overallStance === 'SHORT' || councilConsensus.compositeScore < -0.05) {
      direction = 'SELL';
    } else if (councilConsensus.overallStance === 'LONG' || councilConsensus.compositeScore > 0.05) {
      direction = 'BUY';
    } else {
      const shortWeight = agentSeats
        .filter(s => s.stance === 'STRONG_SHORT' || s.stance === 'LEAN_SHORT' || s.score < 0)
        .reduce((sum, s) => sum + s.weight, 0);
      const longWeight = agentSeats
        .filter(s => s.stance === 'STRONG_LONG' || s.stance === 'LEAN_LONG' || s.score > 0)
        .reduce((sum, s) => sum + s.weight, 0);
      direction = shortWeight > longWeight ? 'SELL' : 'BUY';
    }

    const lev = councilConsensus.recommendedLeverage || selectedLeverage || 2;
    const intent = generateTradeIntent(direction, 0.05, lev);

    if (intent) {
      setIntentFeedback({
        type: 'SUCCESS',
        message: t('council.feedback.success', { side: direction, lev, size: intent.positionSizeUsdt }),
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

  return (
    <div className="space-y-4">
      {/* Analysis Running Progress Stepper & Pipeline Status */}
      <div className={`p-4 rounded-xl border transition-all ${
        isAnalyzing
          ? 'bg-slate-900/95 border-cyan-500 shadow-lg'
          : 'bg-slate-950/60 border-slate-800'
      }`}>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div className="flex items-center space-x-2">
            <span className={`w-2.5 h-2.5 rounded-full ${isAnalyzing ? 'bg-cyan-400 animate-ping' : 'bg-emerald-400'}`}></span>
            <span className="text-xs font-bold text-slate-200">
              {isAnalyzing ? t('council.running') : t('council.healthy')}
            </span>
            <span className="px-1.5 py-0.2 rounded text-[11px] font-mono bg-cyan-950 text-cyan-400 border border-cyan-800">
              {selectedSymbol}
            </span>
          </div>
          <div className="flex items-center space-x-2">
            <span className="text-xs font-mono text-cyan-400 font-bold">{analysisStatusText}</span>
            <button
              onClick={() => runAnalysis(undefined, true)}
              disabled={isAnalyzing}
              className="px-2 py-0.5 rounded text-[11px] font-bold bg-cyan-600/20 hover:bg-cyan-600/40 text-cyan-300 border border-cyan-700/60 transition-all"
            >
              {isAnalyzing ? t('council.runningBtn') : t('council.run')}
            </button>
          </div>
        </div>

        {/* Stepper bubbles */}
        <div className="grid grid-cols-4 gap-2 pt-1">
          {[
            { num: 1, label: t('council.step.data'), desc: t('council.step.dataDesc') },
            { num: 2, label: t('council.step.forecast'), desc: t('council.step.forecastDesc') },
            { num: 3, label: t('council.step.hypothesis'), desc: t('council.step.hypothesisDesc') },
            { num: 4, label: t('council.step.council'), desc: t('council.step.councilDesc') },
          ].map(step => {
            const isCurrent = isAnalyzing && analysisProgressStep === step.num;
            const isDone = analysisProgressStep >= step.num;
            return (
              <div
                key={step.num}
                className={`p-2 rounded-lg text-center border font-mono text-xs transition-all ${
                  isCurrent
                    ? 'bg-cyan-950/90 border-cyan-400 text-cyan-300 font-bold shadow-md ring-1 ring-cyan-400'
                    : isDone
                    ? 'bg-emerald-950/40 border-emerald-800 text-emerald-400'
                    : 'bg-slate-950/60 border-slate-800 text-slate-400'
                }`}
              >
                <div className="flex items-center justify-center space-x-1 text-[11px] text-slate-400">
                  <span>{t('council.step.label', { n: step.num })}</span>
                  {isDone && !isCurrent && <CheckCircle2 className="w-2.5 h-2.5 text-emerald-400 inline" />}
                </div>
                <div className="font-bold truncate">{step.label}</div>
                <div className="text-[11px] text-slate-500 truncate">{step.desc}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Council Deliberation & Consensus Summary Card */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800/80">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-950 shadow-md">
              <Brain className="w-6 h-6 text-slate-950" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-lg font-black text-slate-100">{t('council.title')}</h2>
                <span className="text-xs text-slate-400 font-mono">({selectedSymbol})</span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('council.subtitle')}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Recommended Leverage Badge */}
            <div className="px-3 py-1.5 rounded-lg border font-mono text-xs font-bold bg-indigo-950/80 border-indigo-600/80 text-indigo-300 flex items-center gap-1.5 shadow-sm">
              <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
              <span>{t('council.recLev', { lev: councilConsensus.recommendedLeverage ? `${councilConsensus.recommendedLeverage}x` : '--' })}</span>
            </div>

            {/* Regime Badge */}
            <div className={`px-3 py-1.5 rounded-lg border font-mono text-xs font-bold uppercase ${getRegimeColor(councilConsensus.regime)}`}>
              {t('council.regime', { regime: hasConsensus ? councilConsensus.regime.replace('_', ' ') : null })}
            </div>

            {/* Overall Stance */}
            <div
              className={`px-3 py-1.5 rounded-lg border font-mono text-xs font-bold ${
                councilConsensus.overallStance === 'LONG'
                  ? 'bg-emerald-950 border-emerald-600 text-emerald-300'
                  : councilConsensus.overallStance === 'SHORT'
                  ? 'bg-rose-950 border-rose-600 text-rose-300'
                  : 'bg-slate-900 border-slate-700 text-slate-300'
              }`}
            >
              {t('council.stanceLabel', { stance: hasConsensus ? councilConsensus.overallStance : null })}
            </div>
          </div>
        </div>

        {/* Metrics Grid */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 py-4 border-b border-slate-800/80">
          {/* Composite Score */}
          <div className="bg-slate-950/70 p-3.5 rounded-xl border border-slate-800/80 font-mono">
            <div className="text-[11px] text-slate-400">{t('council.composite')}</div>
            <div className="text-2xl font-black mt-1 text-slate-100 flex items-center justify-between">
              <span>{!hasConsensus ? '--' : councilConsensus.compositeScore > 0 ? `+${councilConsensus.compositeScore}` : councilConsensus.compositeScore}</span>
              <span className="text-xs text-slate-400 font-normal font-sans">{t('council.range')}</span>
            </div>
            <div className="w-full bg-slate-800 h-1.5 rounded-full mt-2.5 overflow-hidden">
              <div
                className={`h-full ${councilConsensus.compositeScore >= 0 ? 'bg-emerald-400' : 'bg-rose-400'}`}
                style={{
                  width: `${Math.min(100, Math.abs(councilConsensus.compositeScore) * 100)}%`,
                  marginLeft: councilConsensus.compositeScore < 0 ? 'auto' : 0,
                }}
              ></div>
            </div>
          </div>

          {/* Conviction Level */}
          <div className="bg-slate-950/70 p-3.5 rounded-xl border border-slate-800/80 font-mono">
            <div className="text-[11px] text-slate-400">{t('council.conviction')}</div>
            <div className="text-2xl font-black mt-1 text-cyan-400 flex items-center justify-between">
              <span>{hasConsensus ? `${councilConsensus.convictionPct}%` : '--'}</span>
              <span className="text-xs font-normal text-slate-400 font-sans">
                {!hasConsensus ? '' : councilConsensus.convictionPct >= 70 ? t('council.high') : t('council.moderate')}
              </span>
            </div>
            <div className="text-[11px] text-slate-400 mt-2 flex items-center gap-1 font-sans">
              <span>{t('council.votes')}</span>
              <span className="text-emerald-400 font-bold">{t('council.longs', { n: councilConsensus.councilVoteBreakdown.longs })}</span>
              <span className="text-slate-400">•</span>
              <span className="text-slate-300 font-bold">{t('council.neutrals', { n: councilConsensus.councilVoteBreakdown.neutrals })}</span>
              <span className="text-slate-400">•</span>
              <span className="text-rose-400 font-bold">{t('council.shorts', { n: councilConsensus.councilVoteBreakdown.shorts })}</span>
            </div>
          </div>

          {/* Forecast: multi-horizon directional returns */}
          <div className="bg-slate-950/70 p-3.5 rounded-xl border border-slate-800/80 font-mono col-span-1 md:col-span-2">
            <div className="text-[11px] text-slate-400 flex items-center justify-between">
              <span>{t('council.horizonTitle')}</span>
              <span className="text-cyan-400 text-[11px]">{t('council.netForecast')}</span>
            </div>
            <div className="grid grid-cols-4 gap-2 mt-2">
              <div className="bg-slate-900/90 p-2 rounded-lg border border-slate-800 text-center">
                <div className="text-[11px] text-slate-400">{t('council.h1')}</div>
                <div className={`font-bold text-sm ${horizonTone(councilConsensus.horizonBpsExpected.h1)}`}>
                  {formatBps(councilConsensus.horizonBpsExpected.h1)}
                </div>
              </div>
              <div className="bg-slate-900/90 p-2 rounded-lg border border-slate-800 text-center">
                <div className="text-[11px] text-slate-400">{t('council.h4')}</div>
                <div className={`font-bold text-sm ${horizonTone(councilConsensus.horizonBpsExpected.h4)}`}>
                  {formatBps(councilConsensus.horizonBpsExpected.h4)}
                </div>
              </div>
              <div className="bg-slate-900/90 p-2 rounded-lg border border-slate-800 text-center">
                <div className="text-[11px] text-slate-400">{t('council.h12')}</div>
                <div className={`font-bold text-sm ${horizonTone(councilConsensus.horizonBpsExpected.h12)}`}>
                  {formatBps(councilConsensus.horizonBpsExpected.h12)}
                </div>
              </div>
              <div className="bg-slate-900/90 p-2 rounded-lg border border-slate-800 text-center">
                <div className="text-[11px] text-slate-400">{t('council.h24')}</div>
                <div className={`font-bold text-sm ${horizonTone(councilConsensus.horizonBpsExpected.h24)}`}>
                  {formatBps(councilConsensus.horizonBpsExpected.h24)}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Rationale and Execution Dispatcher */}
        <div className="pt-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="text-xs text-slate-300 max-w-2xl leading-relaxed flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
              <div>
                <span className="font-bold text-slate-100">{t('council.rationale')}</span>
                {hasConsensus ? councilConsensus.summaryRationale : t('council.noAnalysis', { symbol: selectedSymbol })}
                {/* A leverage rationale only exists alongside a backend recommendation. */}
                {councilConsensus.recommendedLeverage && (
                  <div className="text-[11px] text-indigo-300 mt-1 font-mono">
                    <span className="font-bold text-indigo-200">{t('council.levReason', { lev: recLevLabel })}</span>
                    {councilConsensus.recommendedLeverageRationale || t('council.levReasonDefault')}
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                onClick={handleApplyLeverage}
                disabled={!councilConsensus.recommendedLeverage}
                className="px-3 py-2 rounded-lg border border-indigo-500/60 bg-indigo-950/80 hover:bg-indigo-900 text-xs font-bold text-indigo-300 transition-all flex items-center gap-1.5 shadow-sm disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-indigo-950/80"
                title={t('council.applyLevTitle')}
              >
                <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
                <span>{t('council.applyLev', { lev: recLevLabel })}</span>
              </button>
              <button
                onClick={() => runAnalysis()}
                disabled={isAnalyzing}
                className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 transition-all"
              >
                {t('council.rerun')}
              </button>
              <button
                onClick={handleGenerateIntent}
                className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-extrabold text-xs flex items-center space-x-1.5 shadow-md transition-all"
                title={t('council.formulateTitle')}
              >
                <span>{t('council.formulate')}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* User Feedback Toast / Alert Banner */}
          {intentFeedback && (
            <div
              className={`p-3 rounded-lg border text-xs font-mono flex items-center justify-between transition-all ${
                intentFeedback.type === 'SUCCESS'
                  ? 'bg-emerald-950/80 border-emerald-700 text-emerald-200'
                  : intentFeedback.type === 'WARN'
                  ? 'bg-amber-950/80 border-amber-700 text-amber-200'
                  : 'bg-rose-950/80 border-rose-700 text-rose-200'
              }`}
            >
              <div className="flex items-center space-x-2">
                {intentFeedback.type === 'SUCCESS' ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                )}
                <span>{intentFeedback.message}</span>
              </div>
              <button
                onClick={() => setIntentFeedback(null)}
                title={t('council.feedback.dismiss')}
                aria-label={t('council.feedback.dismiss')}
                className="text-slate-400 hover:text-slate-200 ml-2"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Forecast: technical indicators & microstructure readout */}
      {latestAnalysis?.indicators && (
        <div className="bg-surface border border-slate-800 rounded-xl p-4 font-mono text-xs shadow-md">
          <div className="flex items-center justify-between pb-2 mb-3 border-b border-slate-800/80">
            <span className="text-slate-400 font-bold text-[11px] flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-cyan-400"></span>
              {t('council.signalsTitle', { symbol: latestAnalysis.symbol, tf: latestAnalysis.timeframe })}
            </span>
            <span className="text-[11px] text-indigo-400">
              {t('council.regime', { regime: latestAnalysis.regime })}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2.5">
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">{t('council.price')}</div>
              <div className="font-bold text-slate-100 text-sm mt-0.5">${latestAnalysis.indicators.currentPrice}</div>
            </div>
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">RSI(14)</div>
              <div className={`font-bold text-sm mt-0.5 ${
                latestAnalysis.indicators.rsi14 >= 70 ? 'text-rose-400' : latestAnalysis.indicators.rsi14 <= 30 ? 'text-emerald-400' : 'text-slate-200'
              }`}>
                {latestAnalysis.indicators.rsi14}
              </div>
            </div>
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">ATR(14)</div>
              <div className="font-bold text-slate-200 text-sm mt-0.5">
                ${latestAnalysis.indicators.atr14} ({latestAnalysis.indicators.atrPercent}%)
              </div>
            </div>
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">{t('council.volPct')}</div>
              <div className={`font-bold text-sm mt-0.5 ${
                latestAnalysis.indicators.volatilityPercentile > 75 ? 'text-amber-400' : 'text-slate-200'
              }`}>
                {latestAnalysis.indicators.volatilityPercentile}%
              </div>
            </div>
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">EMA 9 / 21</div>
              <div className="font-bold text-slate-300 text-xs mt-0.5 truncate">
                ${latestAnalysis.indicators.ema9} / ${latestAnalysis.indicators.ema21}
              </div>
            </div>
            <div className="bg-slate-950/70 p-2.5 rounded-lg border border-slate-800/80">
              <div className="text-[11px] text-slate-400">{t('council.volVsMa')}</div>
              <div className={`font-bold text-sm mt-0.5 ${
                latestAnalysis.indicators.volumeRatio20 > 1.2 ? 'text-cyan-400' : 'text-slate-300'
              }`}>
                {latestAnalysis.indicators.volumeRatio20}x
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Pre-flight snapped execution intent card */}
      {latestAnalysis?.executionIntent && (
        <div className="bg-slate-900/90 border border-emerald-500/50 rounded-xl p-4 font-mono text-xs shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 mb-2 border-b border-slate-800">
            <span className="text-emerald-400 font-bold text-[11px] flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              {t('council.intentReady')}
            </span>
            <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800">
              {t('council.minNotional')}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-2 text-xs">
            <div>
              <span className="text-[11px] text-slate-400">{t('council.side')}</span>
              <div className={`font-black text-sm ${latestAnalysis.executionIntent.side === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}`}>
                {latestAnalysis.executionIntent.side}
              </div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">{t('council.qty')}</span>
              <div className="font-bold text-slate-100 text-sm">
                {latestAnalysis.executionIntent.quantityStr} <span className="text-[11px] text-slate-400 font-normal">{t('council.step2', { step: latestAnalysis.executionIntent.stepSize })}</span>
              </div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">{t('council.notional')}</span>
              <div className="font-bold text-slate-100 text-sm">
                ${latestAnalysis.executionIntent.notionalUsdt} USDT
              </div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">{t('council.dynLev')}</span>
              <div className="font-bold text-indigo-300 text-sm">
                {latestAnalysis.executionIntent.recommendedLeverage}x
              </div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">{t('council.sl')}</span>
              <div className="font-bold text-rose-400 text-sm">
                ${latestAnalysis.executionIntent.stopLossPriceStr}
              </div>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">{t('council.tp')}</span>
              <div className="font-bold text-emerald-400 text-sm">
                ${latestAnalysis.executionIntent.takeProfitPriceStr}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Individual Agent Seat Cards: only seats a backend analysis returned, never seeded */}
      {agentSeats.length === 0 && (
        <p className="bg-surface border border-slate-800 rounded-xl p-4 text-xs text-slate-400">
          {t('council.noSeats', { symbol: selectedSymbol })}
        </p>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {agentSeats.map(seat => {
          const isExpanded = expandedTraceSeatId === seat.id;

          return (
            <div
              key={seat.id}
              className="bg-surface border border-slate-800 rounded-xl p-4 shadow-md flex flex-col justify-between hover:border-slate-700 transition-all"
            >
              <div>
                {/* Agent Header */}
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center space-x-2.5">
                    <div className="p-2 rounded-lg bg-slate-900 border border-slate-800 text-cyan-400">
                      <Cpu className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="flex items-center space-x-2">
                        <span className="font-black text-sm text-slate-100">{seat.name}</span>
                        <span className="px-1.5 py-0.5 rounded text-[11px] font-mono bg-slate-900 text-slate-400 border border-slate-800">
                          {t('council.weight', { w: Number.isFinite(seat.weight) ? `${(seat.weight * 100).toFixed(0)}%` : '--' })}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400">{seat.role}</div>
                    </div>
                  </div>

                  <div>{getStanceBadge(seat.stance)}</div>
                </div>

                {/* Score & Confidence */}
                <div className="grid grid-cols-2 gap-2 my-3 p-2 bg-slate-950/60 rounded-lg border border-slate-800/80 font-mono text-xs">
                  <div>
                    <span className="text-[11px] text-slate-400">{t('council.agentScore')}</span>
                    <div className="font-bold text-slate-200 mt-0.5">
                      {seat.score > 0 ? `+${seat.score}` : seat.score}
                    </div>
                  </div>
                  <div>
                    <span className="text-[11px] text-slate-400">{t('council.confidence')}</span>
                    <div className="font-bold text-cyan-400 mt-0.5">{Number.isFinite(seat.confidence) ? `${(seat.confidence * 100).toFixed(0)}%` : '--'}</div>
                  </div>
                </div>

                {/* Detected Signals */}
                <div className="space-y-1.5 my-3">
                  <div className="text-[11px] font-bold text-slate-400">
                    {t('council.signals')}
                  </div>
                  {seat.signals.map((sig, sIdx) => (
                    <div
                      key={sIdx}
                      className="text-xs text-slate-300 flex items-start space-x-1.5 bg-slate-900/50 p-1.5 rounded border border-slate-800/50 font-mono"
                    >
                      <span className="text-cyan-400">•</span>
                      <span>{sig}</span>
                    </div>
                  ))}
                </div>

                {/* Reasoning quote */}
                <p className="text-xs text-slate-400 italic bg-slate-950/40 p-2.5 rounded-lg border border-slate-900 leading-relaxed mb-3">
                  "{seat.reasoning}"
                </p>
              </div>

              {/* Tool Trace Collapsible */}
              <div className="border-t border-slate-800/80 pt-2.5">
                <button
                  onClick={() => setExpandedTraceSeatId(isExpanded ? null : seat.id)}
                  className="w-full flex items-center justify-between text-xs font-mono text-slate-400 hover:text-slate-200"
                >
                  <span className="flex items-center gap-1.5">
                    <Wrench className="w-3 h-3 text-cyan-400" /> {t('council.trace', { n: seat.toolTrace.length })}
                  </span>
                  {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                </button>

                {isExpanded && (
                  <div className="mt-2 space-y-1.5 text-xs font-mono bg-slate-950 p-2.5 rounded-lg border border-slate-800">
                    {seat.toolTrace.map((trace, tIdx) => (
                      <div key={tIdx} className="border-b border-slate-900 pb-1.5 last:border-0 last:pb-0">
                        <div className="flex items-center justify-between text-cyan-300">
                          <span>{trace.tool}</span>
                          <span className="text-slate-400 text-[11px]">{trace.latencyMs}ms</span>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5 truncate">{trace.result}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
