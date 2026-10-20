import React from 'react';
import { useSigForge } from '../context/SigForgeContext';
import {
  Brain,
  Layers,
  Activity,
  CheckCircle2,
  Cpu,
  BarChart2,
  TrendingUp,
  ShieldAlert,
  ShieldCheck,
  ArrowRight,
  RotateCcw,
  X,
  ExternalLink,
  Flame,
  Zap,
} from 'lucide-react';
import { formatUsdt, formatPercent, formatNum, isNum } from '../utils/math';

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

  if (!isOpen) return null;

  const currentStep = analysisProgressStep || (isAnalyzing ? 1 : 4);
  const ind = latestAnalysis?.indicators;
  const seats = latestAnalysis?.seats || [];
  const intent = latestAnalysis?.executionIntent;

  const isHold = latestAnalysis?.consensusDirection === 'HOLD' || (!latestAnalysis?.consensusDirection && (councilConsensus.overallStance === 'OBSERVE_ONLY' || Math.abs(councilConsensus.compositeScore) < 0.15));
  const hasDirection = latestAnalysis?.consensusDirection === 'STRONG_BUY' || latestAnalysis?.consensusDirection === 'BUY' || latestAnalysis?.consensusDirection === 'STRONG_SELL' || latestAnalysis?.consensusDirection === 'SELL';
  const targetDirection = (latestAnalysis?.consensusDirection === 'STRONG_BUY' || latestAnalysis?.consensusDirection === 'BUY')
    ? 'BUY'
    : (latestAnalysis?.consensusDirection === 'STRONG_SELL' || latestAnalysis?.consensusDirection === 'SELL')
    ? 'SELL'
    : councilConsensus.compositeScore >= 0.15 ? 'BUY' : councilConsensus.compositeScore <= -0.15 ? 'SELL' : null;

  const handleStageIntent = () => {
    if (!targetDirection) {
      alert(`当前 4 席位合议共识为 HOLD / 观望状态（综合评分 ${latestAnalysis?.consensusScore ?? councilConsensus.compositeScore}），无确定性方向优势。依据风控准则（Fail-Closed Invariant）不生成方向性开仓意图，建议保持观望。`);
      return;
    }

    generateTradeIntent(targetDirection, 0.05, councilConsensus.recommendedLeverage || 3);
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
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-fadeIn">
      <div className="bg-[#0b101d] border border-cyan-500/40 rounded-2xl w-full max-w-4xl shadow-2xl shadow-cyan-950/50 flex flex-col max-h-[90vh] overflow-hidden">
        {/* Header */}
        <div className="p-5 border-b border-slate-800 bg-slate-900/60 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600 to-indigo-600 flex items-center justify-center text-slate-950 shadow-md shadow-cyan-500/30">
              <Brain className="w-5 h-5 text-slate-950 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h3 className="font-black text-slate-100 text-base tracking-wide">
                  L1→L4 Autonomous Quantitative Cognition Pipeline
                </h3>
                <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-cyan-950 text-cyan-300 border border-cyan-800">
                  {selectedSymbol}
                </span>
                {latestAnalysis && (
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-emerald-950/80 text-emerald-400 border border-emerald-800">
                    BACKEND ANALYSIS RECEIVED
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Deterministic 4-layer deliberation: Real DataHub → Quantitative Predictor → Multi-Hypothesis Factors → Council Consensus
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={() => runAnalysis(selectedSymbol, true)}
              disabled={isAnalyzing}
              className={`p-2 rounded-lg border text-xs font-bold transition-all flex items-center space-x-1.5 ${
                isAnalyzing
                  ? 'bg-slate-800 text-slate-400 border-slate-700 cursor-not-allowed'
                  : 'bg-slate-800 hover:bg-slate-700 text-cyan-400 border-slate-700'
              }`}
              title="Re-run pipeline on current market tick"
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isAnalyzing ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{isAnalyzing ? 'Executing...' : 'Re-Run'}</span>
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-slate-400 hover:text-slate-200 border border-slate-700"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Real-time 4-Stage Stepper Bar */}
        <div className="px-6 py-4 bg-slate-950/70 border-b border-slate-800/80">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-bold text-slate-300 flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${isAnalyzing ? 'bg-cyan-400 animate-ping' : 'bg-emerald-400'}`}></span>
              {isAnalyzing ? 'Real-Time Pipeline Execution in Progress' : 'Pipeline Execution Completed & Verified'}
            </span>
            <span className="text-xs font-mono text-cyan-400 font-bold">{analysisStatusText}</span>
          </div>

          <div className="grid grid-cols-4 gap-3 pt-1">
            {[
              { num: 1, id: 'L1 DataHub', desc: 'Binance Ingestion & Flow' },
              { num: 2, id: 'L2 Predictor', desc: 'EMAs, RSI, Volatility %' },
              { num: 3, id: 'L3 Hypothesis', desc: '4 Multi-Factor Engines' },
              { num: 4, id: 'L4 Council', desc: 'Regime Consensus & Sizing' },
            ].map(step => {
              const isCurrent = currentStep === step.num && isAnalyzing;
              const isDone = currentStep >= step.num;
              return (
                <div
                  key={step.num}
                  className={`p-2.5 rounded-xl border text-center transition-all ${
                    isCurrent
                      ? 'bg-cyan-950/80 border-cyan-400 text-cyan-300 shadow-lg shadow-cyan-500/20 ring-1 ring-cyan-400/50'
                      : isDone
                      ? 'bg-emerald-950/40 border-emerald-800/80 text-emerald-300'
                      : 'bg-slate-900/40 border-slate-800 text-slate-500'
                  }`}
                >
                  <div className="flex items-center justify-center space-x-1 mb-1">
                    {isDone && !isCurrent ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                    ) : isCurrent ? (
                      <RotateCcw className="w-3.5 h-3.5 text-cyan-400 animate-spin" />
                    ) : (
                      <span className="w-3.5 h-3.5 rounded-full border border-slate-600 text-[10px] inline-flex items-center justify-center text-slate-400 font-mono">
                        {step.num}
                      </span>
                    )}
                    <span className="text-[11px] font-bold font-mono uppercase">
                      {step.id}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate font-mono">{step.desc}</div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Scrollable Diagnostics and Telemetry Body */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1 text-slate-300 text-xs">
          {/* Layer 1 & Layer 2 Metrics */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* L1 Card */}
            <div className="p-4 bg-slate-900/50 border border-slate-800 rounded-xl space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-800">
                <div className="flex items-center space-x-2">
                  <Activity className="w-4 h-4 text-cyan-400" />
                  <span className="font-bold text-slate-100 text-sm">Layer 1: Binance Ingestion & DataHub</span>
                </div>
                <span className={`px-2 py-0.5 rounded text-[10px] font-mono border ${
                  latestAnalysis ? 'bg-emerald-950 text-emerald-400 border-emerald-800' : 'bg-slate-900 text-slate-400 border-slate-700'
                }`}>
                  {latestAnalysis ? 'DATA RECEIVED' : 'NO ANALYSIS YET'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">Current Price</span>
                  <div className="text-sm font-bold text-slate-100 mt-0.5">
                    {isNum(ind?.currentPrice) ? `$${ind.currentPrice.toLocaleString()}` : '--'}
                  </div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">8h Funding Rate</span>
                  <div className="text-sm font-bold text-emerald-400 mt-0.5">
                    {isNum(currentSnapshot?.fundingRate8h)
                      ? `${currentSnapshot.fundingRate8h >= 0 ? '+' : ''}${(currentSnapshot.fundingRate8h * 100).toFixed(4)}% (${(currentSnapshot.fundingRate8h * 3 * 365 * 100).toFixed(2)}% APR)`
                      : '--'}
                  </div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">Analysis Timeframe</span>
                  <div className="text-sm font-bold text-slate-200 mt-0.5">{latestAnalysis?.timeframe ?? '--'}</div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">Contract Provenance</span>
                  <div className="text-sm font-bold text-indigo-400 mt-0.5">Binance USDT-M</div>
                </div>
              </div>
            </div>

            {/* L2 Card */}
            <div className="p-4 bg-slate-900/50 border border-slate-800 rounded-xl space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-800">
                <div className="flex items-center space-x-2">
                  <BarChart2 className="w-4 h-4 text-indigo-400" />
                  <span className="font-bold text-slate-100 text-sm">Layer 2: Quantitative Feature Decomposition</span>
                </div>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-indigo-950 text-indigo-300 border border-indigo-800">
                  DETERMINISTIC
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs font-mono">
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">RSI(14)</span>
                  <div className="text-sm font-bold text-slate-200 mt-0.5">{formatNum(ind?.rsi14, 1)}</div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">ATR(14)</span>
                  <div className="text-sm font-bold text-slate-200 mt-0.5">{isNum(ind?.atr14) ? `$${ind.atr14}` : '--'}</div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">Vol Percentile</span>
                  <div className="text-sm font-bold text-amber-400 mt-0.5">{formatNum(ind?.volatilityPercentile, 0, '%')}</div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">EMA 9 / 21</span>
                  <div className="text-[11px] font-bold text-slate-300 mt-0.5 truncate">
                    {isNum(ind?.ema9) ? `$${Math.round(ind.ema9)}` : '--'} / {isNum(ind?.ema21) ? `$${Math.round(ind.ema21)}` : '--'}
                  </div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">Volume Ratio (20)</span>
                  <div className="text-sm font-bold text-cyan-400 mt-0.5">{formatNum(ind?.volumeRatio20, 2, 'x')}</div>
                </div>
                <div className="p-2 bg-slate-950/60 rounded border border-slate-800/60">
                  <span className="text-[10px] text-slate-400">BB Bandwidth</span>
                  <div className="text-sm font-bold text-slate-200 mt-0.5">
                    {isNum(ind?.bollingerBands?.bandwidth) ? `${(ind.bollingerBands.bandwidth * 100).toFixed(2)}%` : '--'}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Layer 3: 4 Multi-Hypothesis Factor Engines */}
          <div className="p-4 bg-slate-900/50 border border-slate-800 rounded-xl space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Cpu className="w-4 h-4 text-amber-400" />
                <span className="font-bold text-slate-100 text-sm">Layer 3: Multi-Hypothesis Factor Engines (4 Seats)</span>
              </div>
              <span className="text-[10px] font-mono text-slate-400">
                Regime-Adjusted Dynamic Weighting Sum = 100%
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {seats.length === 0 && (
                <div className="md:col-span-2 p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-[11px] text-slate-400 font-mono">
                  No seat results yet: run the pipeline to receive the backend's per-seat scores.
                </div>
              )}
              {seats.map((s: any) => (
                <div key={s.id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200 text-xs">{s.name}</span>
                    <div className="flex items-center space-x-1.5">
                      <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-900 text-slate-400 border border-slate-800">
                        Weight: {isNum(s.weight) ? `${(s.weight * 100).toFixed(0)}%` : '--'}
                      </span>
                      <span
                        className={`text-[10px] font-bold font-mono px-1.5 py-0.2 rounded ${
                          s.direction === 'LONG'
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                            : s.direction === 'SHORT'
                            ? 'bg-rose-950 text-rose-400 border border-rose-800'
                            : 'bg-slate-900 text-slate-300 border border-slate-800'
                        }`}
                      >
                        {s.direction} ({s.score > 0 ? `+${s.score}` : s.score})
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-400 italic line-clamp-2">"{s.rationale}"</p>
                </div>
              ))}
            </div>
          </div>

          {/* Layer 4: Council Consensus & Position Sizing Truth */}
          <div className="p-4 bg-gradient-to-r from-slate-900/90 to-indigo-950/40 border border-indigo-500/40 rounded-xl space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Brain className="w-4 h-4 text-cyan-400" />
                <span className="font-bold text-slate-100 text-sm">Layer 4: Decision Council Consensus & Hard Sizing Truth</span>
              </div>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-cyan-950 text-cyan-300 border border-cyan-800 uppercase">
                {latestAnalysis?.regime || councilConsensus.regime}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs font-mono">
              <div className="p-2.5 bg-slate-950/80 rounded-lg border border-slate-800">
                <span className="text-[10px] text-slate-400">Consensus Stance</span>
                <div
                  className={`text-base font-black mt-0.5 ${
                    latestAnalysis?.consensusDirection?.includes('BUY') || councilConsensus.overallStance === 'LONG'
                      ? 'text-emerald-400'
                      : latestAnalysis?.consensusDirection?.includes('SELL') || councilConsensus.overallStance === 'SHORT'
                      ? 'text-rose-400'
                      : 'text-amber-400'
                  }`}
                >
                  {latestAnalysis?.consensusDirection || councilConsensus.overallStance}
                </div>
              </div>
              <div className="p-2.5 bg-slate-950/80 rounded-lg border border-slate-800">
                <span className="text-[10px] text-slate-400">Gross Edge (毛优势)</span>
                <div className="text-base font-black text-cyan-300 mt-0.5">
                  {isNum(latestAnalysis?.grossEdgeBps)
                    ? `${latestAnalysis.grossEdgeBps >= 0 ? '+' : ''}${latestAnalysis.grossEdgeBps} bps`
                    : '--'}
                </div>
              </div>
              <div className="p-2.5 bg-slate-950/80 rounded-lg border border-slate-800">
                <span className="text-[10px] text-slate-400">Composite Score</span>
                <div className="text-base font-bold text-cyan-400 mt-0.5">
                  {latestAnalysis?.consensusScore ?? councilConsensus.compositeScore}
                </div>
              </div>
              <div className="p-2.5 bg-slate-950/80 rounded-lg border border-slate-800">
                <span className="text-[10px] text-slate-400">Conviction Level</span>
                <div className="text-base font-bold text-slate-200 mt-0.5">
                  {isNum(latestAnalysis?.confidence) ? Math.round(latestAnalysis.confidence * 100) : councilConsensus.convictionPct}%
                </div>
              </div>
              <div className="p-2.5 bg-slate-950/80 rounded-lg border border-slate-800">
                <span className="text-[10px] text-slate-400">Recommended Lev</span>
                <div className="text-base font-black text-indigo-400 mt-0.5">
                  {intent?.recommendedLeverage ?? councilConsensus.recommendedLeverage ?? '--'}x
                </div>
              </div>
            </div>

            {/* Sizing Truth Check */}
            {intent ? (
              <div className="p-3 bg-slate-950/90 rounded-lg border border-cyan-800/60 font-mono text-xs flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center space-x-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-400" />
                  <span className="text-slate-200 font-bold">Compliant Intent Generated:</span>
                  <span className="text-emerald-400 font-bold">{intent.side} {intent.quantityStr} {intent.symbol}</span>
                  <span className="text-slate-400 text-[11px]">(${intent.notionalUsdt} USDT)</span>
                </div>
                <div className="text-[11px] text-slate-400">
                  SL: <span className="text-rose-400">${intent.stopLossPriceStr}</span> | TP: <span className="text-emerald-400">${intent.takeProfitPriceStr}</span> (Tick: {intent.tickSize}, Step: {intent.stepSize})
                </div>
              </div>
            ) : (
              <div className="p-3 bg-slate-950/60 rounded-lg border border-slate-800 font-mono text-[11px] text-slate-400 flex items-center justify-between">
                <span>
                  {latestAnalysis
                    ? 'No execution intent in the analysis (HOLD or no directional edge). Capital preserved.'
                    : 'No analysis yet.'}
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="p-4 bg-slate-900/80 border-t border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-2 text-xs font-mono text-slate-400">
            <span className={`w-2 h-2 rounded-full ${latestAnalysis ? 'bg-emerald-400' : 'bg-slate-500'}`}></span>
            <span>
              {latestAnalysis
                ? `Last analysis: ${latestAnalysis.symbol ?? selectedSymbol} @ ${latestAnalysis.timestampUtc ?? '--'}`
                : 'No backend analysis received yet'}
            </span>
          </div>

          <div className="flex items-center space-x-3">
            {onNavigateToScanner && (
              <button
                onClick={() => {
                  onClose();
                  onNavigateToScanner();
                }}
                className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-cyan-300 border border-slate-700 transition-all flex items-center space-x-1.5"
              >
                <TrendingUp className="w-3.5 h-3.5 text-cyan-400" />
                <span>Universe Gross Edge Ranking</span>
              </button>
            )}

            <button
              onClick={handleGoCouncil}
              className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 border border-slate-700 transition-all flex items-center space-x-1.5"
            >
              <span>Inspect All 4 Seats in Council</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={handleStageIntent}
              disabled={isHold || !targetDirection}
              className={`px-4 py-2 rounded-lg text-xs font-black transition-all flex items-center space-x-1.5 ${
                isHold || !targetDirection
                  ? 'bg-slate-800 text-slate-400 border border-slate-700 cursor-not-allowed opacity-80'
                  : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-md shadow-cyan-600/30'
              }`}
              title={
                isHold || !targetDirection
                  ? '当前共识为 HOLD 观望，无确定性方向优势，风控门禁禁止生成开仓意图'
                  : `生成合规的 ${targetDirection} 意图并前往 L5 OMS 审核`
              }
            >
              <Zap className="w-3.5 h-3.5 fill-current" />
              <span>
                {isHold || !targetDirection
                  ? 'Consensus is HOLD (Stand Aside)'
                  : `Stage Compliant ${targetDirection} Intent in L5 OMS`}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
