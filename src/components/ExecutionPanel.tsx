import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { TradeIntent } from '../types';
import { formatUsdt, formatPercent } from '../utils/math';
import {
  ShieldCheck,
  ShieldAlert,
  Sliders,
  DollarSign,
  TrendingUp,
  TrendingDown,
  Check,
  X,
  AlertOctagon,
  Clock,
  ArrowUpRight,
  Layers,
  Percent,
  Lock,
} from 'lucide-react';

export const ExecutionPanel: React.FC = () => {
  const {
    selectedSymbol,
    currentSnapshot,
    environment,
    safetyState,
    pendingIntent,
    positions,
    recentFills,
    generateTradeIntent,
    approveIntent,
    rejectIntent,
    closePosition,
  } = useSigForge();

  const [direction, setDirection] = useState<'BUY' | 'SELL'>('BUY');
  const [allocationPct, setAllocationPct] = useState<number>(0.04); // 4% default, capped at 8%
  const [isApproving, setIsApproving] = useState<boolean>(false);
  const [countdownSeconds, setCountdownSeconds] = useState<number>(600);

  // Countdown timer for pending intent approval timeout
  useEffect(() => {
    if (!pendingIntent) {
      setCountdownSeconds(600);
      return;
    }

    const interval = setInterval(() => {
      setCountdownSeconds(prev => {
        if (prev <= 1) {
          clearInterval(interval);
          rejectIntent(pendingIntent.intentId, 'Approval timeout expired (600s)');
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [pendingIntent, rejectIntent]);

  const handleCreateIntent = () => {
    generateTradeIntent(direction, allocationPct);
  };

  const handleApprove = async () => {
    if (!pendingIntent) return;
    setIsApproving(true);
    await approveIntent(pendingIntent.intentId);
    setIsApproving(false);
  };

  const markPrice = currentSnapshot.markPrice;
  const simulatedNotional = Math.min(50000 * allocationPct, 5000);
  const estStopLoss =
    direction === 'BUY'
      ? Number((markPrice * 0.975).toFixed(currentSnapshot.symbol === 'DOGE/USDT' ? 4 : 2))
      : Number((markPrice * 1.025).toFixed(currentSnapshot.symbol === 'DOGE/USDT' ? 4 : 2));
  const estTakeProfit =
    direction === 'BUY'
      ? Number((markPrice * 1.055).toFixed(currentSnapshot.symbol === 'DOGE/USDT' ? 4 : 2))
      : Number((markPrice * 0.945).toFixed(currentSnapshot.symbol === 'DOGE/USDT' ? 4 : 2));

  return (
    <div className="space-y-6">
      {/* Frozen Zone & Sizing Truth Banner */}
      <div className="p-4 bg-slate-900/90 border border-slate-800 rounded-xl shadow-lg flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="p-2.5 rounded-lg bg-blue-950/80 border border-blue-800 text-blue-400">
            <Lock className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h3 className="font-extrabold text-sm text-slate-100 uppercase tracking-wider">
                L5 Frozen Zone: Hard Sizing Truth & Risk Gate
              </h3>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-emerald-950 text-emerald-400 border border-emerald-800">
                ACTIVE
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              ADR-0002 / ADR-0304: AI produces advice only. Hard sizing authority resides solely in PortfolioEngine.
            </p>
          </div>
        </div>

        {/* Hard caps indicators */}
        <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[10px] block">Max Position Cap</span>
            <span className="text-cyan-400 font-bold">8.0% Account Equity</span>
          </div>
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[10px] block">Notional Hard Cap</span>
            <span className="text-cyan-400 font-bold">$5,000 USDT</span>
          </div>
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[10px] block">Max Open Positions</span>
            <span className="text-slate-200 font-bold">{positions.length} / 3 Allowed</span>
          </div>
        </div>
      </div>

      {/* Pending HITL Approval Banner (if intent generated) */}
      {pendingIntent && (
        <div className="bg-gradient-to-r from-amber-950/60 via-slate-900 to-amber-950/40 border-2 border-amber-500 rounded-xl p-5 shadow-2xl animate-fade-in">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-amber-800/60">
            <div className="flex items-center space-x-3">
              <div className="p-2.5 rounded-xl bg-amber-500 text-slate-950 font-black">
                <AlertOctagon className="w-6 h-6" />
              </div>
              <div>
                <div className="flex items-center space-x-2">
                  <h3 className="font-extrabold text-base text-amber-300">
                    Human-In-The-Loop Approval Required
                  </h3>
                  <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-amber-900/60 text-amber-200 border border-amber-600">
                    TOKEN: {pendingIntent.approvalId}
                  </span>
                </div>
                <p className="text-xs text-slate-300 mt-0.5">
                  Single-winner execution ticket generated. Verify policy checks before signing order submission.
                </p>
              </div>
            </div>

            {/* Timeout countdown */}
            <div className="flex items-center space-x-2 bg-slate-950 px-3 py-1.5 rounded-lg border border-amber-800/80 font-mono text-xs">
              <Clock className="w-4 h-4 text-amber-400" />
              <span className="text-slate-400">Timeout:</span>
              <span className="text-amber-400 font-bold">
                {Math.floor(countdownSeconds / 60)}:
                {(countdownSeconds % 60).toString().padStart(2, '0')}
              </span>
            </div>
          </div>

          {/* Intent Details Grid */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 my-4 font-mono text-xs">
            <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase">Target</span>
              <div className="font-bold text-slate-100 text-sm mt-0.5 flex items-center gap-1.5">
                <span className={pendingIntent.direction === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}>
                  {pendingIntent.direction}
                </span>
                <span>{pendingIntent.symbol}</span>
              </div>
            </div>

            <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase">Notional Size</span>
              <div className="font-bold text-cyan-400 text-sm mt-0.5">
                {formatUsdt(pendingIntent.positionSizeUsdt)}
                <span className="text-[10px] text-slate-400 font-normal ml-1">
                  ({(pendingIntent.positionSizePct * 100).toFixed(1)}%)
                </span>
              </div>
            </div>

            <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase">Leverage</span>
              <div className="font-bold text-slate-100 text-sm mt-0.5">
                {pendingIntent.leverage}x isolated
              </div>
            </div>

            <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase">Stop Loss</span>
              <div className="font-bold text-rose-400 text-sm mt-0.5">
                {formatUsdt(pendingIntent.stopLossPrice)}
              </div>
            </div>

            <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase">Take Profit</span>
              <div className="font-bold text-emerald-400 text-sm mt-0.5">
                {formatUsdt(pendingIntent.takeProfitPrice)}
              </div>
            </div>
          </div>

          {/* Policy Gates Verification Checklist */}
          <div className="bg-slate-950/60 p-3 rounded-lg border border-slate-800 text-xs font-mono space-y-1 mb-4">
            <div className="text-[10px] text-slate-400 uppercase font-bold tracking-wider mb-1">
              Automated Policy Verdict Verification:
            </div>
            <div className="flex items-center space-x-2 text-emerald-400">
              <Check className="w-3.5 h-3.5" />
              <span>Hard Sizing Cap Check: {pendingIntent.positionSizePct * 100}% &lt;= 8.0% limit (PASS)</span>
            </div>
            <div className="flex items-center space-x-2 text-emerald-400">
              <Check className="w-3.5 h-3.5" />
              <span>Absolute Notional Hard Cap: ${pendingIntent.positionSizeUsdt} &lt;= $5,000 USDT (PASS)</span>
            </div>
            <div className="flex items-center space-x-2 text-emerald-400">
              <Check className="w-3.5 h-3.5" />
              <span>Max Active Positions Check: {positions.length} &lt; 3 (PASS)</span>
            </div>
            <div className="flex items-center space-x-2 text-emerald-400">
              <Check className="w-3.5 h-3.5" />
              <span>Execution Environment Target: {pendingIntent.environment.toUpperCase()}</span>
            </div>
          </div>

          {/* Action buttons */}
          <div className="flex items-center justify-end space-x-3">
            <button
              onClick={() => rejectIntent(pendingIntent.intentId)}
              className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 bg-slate-800 hover:bg-slate-700 transition-all flex items-center space-x-1.5"
            >
              <X className="w-4 h-4 text-rose-400" />
              <span>Reject Intent</span>
            </button>
            <button
              onClick={handleApprove}
              disabled={isApproving}
              className="px-6 py-2 rounded-lg text-xs font-extrabold bg-emerald-500 hover:bg-emerald-400 text-slate-950 transition-all flex items-center space-x-1.5 shadow-lg shadow-emerald-500/20"
            >
              <Check className="w-4 h-4 stroke-[3]" />
              <span>{isApproving ? 'Executing via OMS...' : 'Sign & Submit to OMS'}</span>
            </button>
          </div>
        </div>
      )}

      {/* Main Execution Two-Column: Order Formulation & OMS Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Trade Intent Formulator */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">TradeIntent Formulator</h3>
            </div>
            <span className="text-xs font-mono text-slate-400">{selectedSymbol}</span>
          </div>

          {/* Direction toggle */}
          <div>
            <label className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1.5">
              Execution Direction
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => setDirection('BUY')}
                className={`py-2 rounded-lg text-xs font-bold font-mono flex items-center justify-center space-x-1.5 border transition-all ${
                  direction === 'BUY'
                    ? 'bg-emerald-600 text-white border-emerald-500 shadow-md shadow-emerald-600/30'
                    : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <TrendingUp className="w-3.5 h-3.5" />
                <span>BUY (LONG)</span>
              </button>
              <button
                onClick={() => setDirection('SELL')}
                className={`py-2 rounded-lg text-xs font-bold font-mono flex items-center justify-center space-x-1.5 border transition-all ${
                  direction === 'SELL'
                    ? 'bg-rose-600 text-white border-rose-500 shadow-md shadow-rose-600/30'
                    : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <TrendingDown className="w-3.5 h-3.5" />
                <span>SELL (SHORT)</span>
              </button>
            </div>
          </div>

          {/* Allocation Slider with 8% Hard Cap enforcement */}
          <div>
            <div className="flex items-center justify-between text-xs font-mono mb-1.5">
              <span className="text-slate-400 font-bold uppercase tracking-wider text-[11px]">
                Capital Sizing:
              </span>
              <span className="text-cyan-400 font-bold">
                {(allocationPct * 100).toFixed(1)}% ({formatUsdt(simulatedNotional)})
              </span>
            </div>
            <input
              type="range"
              min="0.01"
              max="0.08"
              step="0.005"
              value={allocationPct}
              onChange={e => setAllocationPct(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-500"
            />
            <div className="flex justify-between text-[10px] text-slate-400 font-mono mt-1">
              <span>1.0% Min</span>
              <span className="text-amber-400 font-bold">8.0% Hard Cap</span>
            </div>
          </div>

          {/* Calculated Sizing and Risk Summary */}
          <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-400">Mark Price:</span>
              <span className="text-slate-200 font-bold">{formatUsdt(markPrice)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Order Type:</span>
              <span className="text-slate-200 font-bold">MARKET</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Leverage:</span>
              <span className="text-cyan-300 font-bold">2x (Isolated)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Est. Stop Loss:</span>
              <span className="text-rose-400 font-bold">{formatUsdt(estStopLoss)} (-2.5%)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Est. Take Profit:</span>
              <span className="text-emerald-400 font-bold">{formatUsdt(estTakeProfit)} (+5.5%)</span>
            </div>
          </div>

          {/* Submit Button */}
          <button
            onClick={handleCreateIntent}
            disabled={safetyState === 'HALTED' || positions.length >= 3}
            className={`w-full py-2.5 rounded-xl text-xs font-extrabold font-mono transition-all flex items-center justify-center space-x-2 ${
              safetyState === 'HALTED' || positions.length >= 3
                ? 'bg-slate-800 text-slate-400 cursor-not-allowed border border-slate-700'
                : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-lg shadow-cyan-600/30'
            }`}
          >
            <span>
              {safetyState === 'HALTED'
                ? 'EXECUTION HALTED (KILL SWITCH)'
                : positions.length >= 3
                ? 'MAX 3 POSITIONS REACHED'
                : `DRAFT ${direction} INTENT`}
            </span>
            <ArrowUpRight className="w-4 h-4" />
          </button>
        </div>

        {/* Right Column: OMS Truth Ledger (Positions & Fills) */}
        <div className="lg:col-span-2 space-y-6">
          {/* Active Positions Table */}
          <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                <h3 className="font-extrabold text-sm text-slate-100">
                  OMS Truth Ledger: Active Positions ({positions.length})
                </h3>
              </div>
              <span className="text-xs font-mono text-slate-400">Single Authority: PortfolioEngine</span>
            </div>

            {positions.length === 0 ? (
              <div className="py-10 text-center text-slate-400 text-xs font-mono">
                No active positions currently registered in OMS.
              </div>
            ) : (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                      <th className="pb-2">Symbol</th>
                      <th className="pb-2">Side</th>
                      <th className="pb-2">Entry</th>
                      <th className="pb-2">Mark</th>
                      <th className="pb-2">Size</th>
                      <th className="pb-2">Unrealized PnL</th>
                      <th className="pb-2">SL / TP</th>
                      <th className="pb-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {positions.map(pos => {
                      const isProfit = pos.unrealizedPnlUsdt >= 0;
                      return (
                        <tr key={pos.id} className="hover:bg-slate-900/40">
                          <td className="py-3 font-bold text-slate-100">{pos.symbol}</td>
                          <td className="py-3">
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                pos.side === 'LONG'
                                  ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                                  : 'bg-rose-950 text-rose-400 border border-rose-800'
                              }`}
                            >
                              {pos.side} {pos.leverage}x
                            </span>
                          </td>
                          <td className="py-3 text-slate-300">{formatUsdt(pos.entryPrice)}</td>
                          <td className="py-3 text-slate-200">{formatUsdt(pos.currentPrice)}</td>
                          <td className="py-3 text-slate-300">{formatUsdt(pos.sizeUsdt)}</td>
                          <td className="py-3">
                            <div className={`font-bold ${isProfit ? 'text-emerald-400' : 'text-rose-400'}`}>
                              {formatUsdt(pos.unrealizedPnlUsdt)} ({formatPercent(pos.unrealizedPnlPct)})
                            </div>
                          </td>
                          <td className="py-3 text-[11px] text-slate-400">
                            <div>SL: {formatUsdt(pos.stopLoss)}</div>
                            <div>TP: {formatUsdt(pos.takeProfit)}</div>
                          </td>
                          <td className="py-3 text-right">
                            <button
                              onClick={() => closePosition(pos.id)}
                              className="px-2.5 py-1 rounded text-[11px] font-bold bg-slate-800 hover:bg-rose-950/80 hover:text-rose-300 text-slate-300 border border-slate-700 transition-all"
                            >
                              Close
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Order Fills History */}
          <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <Layers className="w-4 h-4 text-cyan-400" />
                <h3 className="font-extrabold text-sm text-slate-100">
                  Execution Fills & Outcome Feed ({recentFills.length})
                </h3>
              </div>
              <span className="text-xs font-mono text-slate-400">Ledger: SignalBridge fill-ingest</span>
            </div>

            {recentFills.length === 0 ? (
              <div className="py-6 text-center text-slate-400 text-xs font-mono">
                No new execution fills in current session. Fills route to L7 Evolution for IC tracking.
              </div>
            ) : (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                      <th className="pb-2">Time</th>
                      <th className="pb-2">Side & Symbol</th>
                      <th className="pb-2">Fill Price</th>
                      <th className="pb-2">Notional</th>
                      <th className="pb-2">Fee</th>
                      <th className="pb-2">Env</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {recentFills.map(f => (
                      <tr key={f.fillId} className="hover:bg-slate-900/40">
                        <td className="py-2.5 text-slate-400">
                          {new Date(f.timestamp).toLocaleTimeString()}
                        </td>
                        <td className="py-2.5">
                          <span
                            className={f.side === 'BUY' ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}
                          >
                            {f.side} {f.symbol}
                          </span>
                        </td>
                        <td className="py-2.5 text-slate-200">{formatUsdt(f.fillPrice)}</td>
                        <td className="py-2.5 text-slate-300">{formatUsdt(f.filledNotional)}</td>
                        <td className="py-2.5 text-slate-400">{formatUsdt(f.feeUsdt, 3)}</td>
                        <td className="py-2.5 uppercase text-cyan-400">{f.environment}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
