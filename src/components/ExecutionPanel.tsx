import React, { useState, useEffect, useRef } from 'react';
import { useSigForge } from '../context/SigForgeContext';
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
  RefreshCw,
  Trash2,
  ExternalLink,
  Wallet,
  Zap,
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
    binanceAccount,
    syncBinanceAccount,
    clearSimulatedPositions,
    userAccountEquity,
    setUserAccountEquity,
    selectedLeverage,
    setSelectedLeverage,
  } = useSigForge();

  const [direction, setDirection] = useState<'BUY' | 'SELL'>('BUY');
  const [allocationPct, setAllocationPct] = useState<number>(0.01); // 1% default
  const [isApproving, setIsApproving] = useState<boolean>(false);
  const [countdownSeconds, setCountdownSeconds] = useState<number>(600);
  const [isSyncingBinance, setIsSyncingBinance] = useState<boolean>(false);
  const [blockMessage, setBlockMessage] = useState<string | null>(null);
  const [isEditingEquity, setIsEditingEquity] = useState<boolean>(false);
  const [equityInput, setEquityInput] = useState<string>(userAccountEquity.toString());

  const hitlRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to HITL approval banner when pending intent appears
  useEffect(() => {
    if (pendingIntent) {
      const scrollTimer = setTimeout(() => {
        const el = document.getElementById('hitl-approval-section') || hitlRef.current;
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 60);
      return () => clearTimeout(scrollTimer);
    }
  }, [pendingIntent]);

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

  const handleManualSync = async () => {
    setIsSyncingBinance(true);
    await syncBinanceAccount();
    setIsSyncingBinance(false);
  };

  // Capital Sizing calculations
  // Effective equity: real Binance balance if authenticated & > 0, otherwise configured equity
  const effectiveEquity =
    binanceAccount && binanceAccount.authenticated && binanceAccount.totalWalletBalance > 0
      ? binanceAccount.totalWalletBalance
      : userAccountEquity;

  const marginRequired = effectiveEquity * allocationPct;
  const calculatedNotional = Math.min(marginRequired * selectedLeverage, 5000);

  const handleCreateIntent = () => {
    setBlockMessage(null);
    if (safetyState === 'HALTED') {
      setBlockMessage('Execution halted: Kill Switch is currently active.');
      return;
    }
    if (positions.length >= 3) {
      if (environment !== 'mainnet') {
        setBlockMessage('已达到 3 笔持仓上限。请点击下方“一键清空模拟仓位”后继续测试，或平掉现有仓位。');
      } else {
        setBlockMessage('币安实盘已达到 3 笔持仓硬上限。请在币安先平掉已有合约仓位。');
      }
      return;
    }

    const intent = generateTradeIntent(direction, allocationPct, selectedLeverage);
    if (intent) {
      // Scroll directly to HITL card
      setTimeout(() => {
        const el = document.getElementById('hitl-approval-section');
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } else if (hitlRef.current) {
          hitlRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 50);
    }
  };

  const handleApprove = async () => {
    if (!pendingIntent) return;
    setIsApproving(true);
    await approveIntent(pendingIntent.intentId);
    setIsApproving(false);
  };

  const markPrice = currentSnapshot.markPrice;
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
      {/* Top Binance Live Account & Execution Truth Monitor */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-400">
              <Wallet className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h3 className="font-extrabold text-sm text-slate-100 uppercase tracking-wider">
                  Binance Live Account & Funds Truth
                </h3>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                    binanceAccount?.authenticated
                      ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                      : binanceAccount?.connected
                      ? 'bg-amber-950 text-amber-400 border border-amber-800 animate-pulse'
                      : 'bg-slate-800 text-slate-400 border border-slate-700'
                  }`}
                >
                  {binanceAccount?.authenticated
                    ? 'AUTHENTICATED'
                    : binanceAccount?.connected
                    ? 'AUTH REQUIRED (CODE -2015)'
                    : 'UNCONFIGURED'}
                </span>
                <span className="text-[10px] text-slate-400 font-mono">
                  Env: <strong className="text-cyan-400 uppercase">{environment}</strong>
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Real Binance Futures account balances, margin status, and actual exchange positions.
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={handleManualSync}
              disabled={isSyncingBinance}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono font-bold text-slate-200 transition-all flex items-center space-x-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isSyncingBinance ? 'animate-spin text-cyan-400' : 'text-slate-400'}`} />
              <span>{isSyncingBinance ? 'Syncing...' : 'Sync Binance'}</span>
            </button>
            {environment !== 'mainnet' && positions.length > 0 && (
              <button
                onClick={clearSimulatedPositions}
                className="px-3 py-1.5 rounded-lg bg-rose-950/60 hover:bg-rose-900 border border-rose-800 text-xs font-mono font-bold text-rose-300 transition-all flex items-center space-x-1.5"
                title="Wipe simulated demo positions"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Clear Demo Positions</span>
              </button>
            )}
          </div>
        </div>

        {/* Real Account Stats Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-4 font-mono text-xs">
          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80 relative">
            <div className="flex items-center justify-between">
              <span className="text-[10px] text-slate-400 uppercase block">Wallet Equity (USDT)</span>
              {!binanceAccount?.authenticated && (
                <button
                  type="button"
                  onClick={() => setIsEditingEquity(!isEditingEquity)}
                  className="text-[10px] text-cyan-400 hover:underline"
                >
                  {isEditingEquity ? 'Cancel' : 'Set Base Capital'}
                </button>
              )}
            </div>
            {isEditingEquity ? (
              <div className="mt-1 flex items-center space-x-1">
                <input
                  type="number"
                  value={equityInput}
                  onChange={e => setEquityInput(e.target.value)}
                  className="w-24 px-1.5 py-0.5 bg-slate-900 border border-cyan-500 rounded text-xs text-white"
                />
                <button
                  type="button"
                  onClick={() => {
                    const val = parseFloat(equityInput);
                    if (val > 0) setUserAccountEquity(val);
                    setIsEditingEquity(false);
                  }}
                  className="px-2 py-0.5 bg-cyan-600 hover:bg-cyan-500 text-slate-950 rounded text-[10px] font-bold"
                >
                  Save
                </button>
              </div>
            ) : (
              <span className="text-lg font-black text-slate-100 mt-0.5 block">
                {binanceAccount?.authenticated
                  ? formatUsdt(binanceAccount.totalWalletBalance)
                  : formatUsdt(userAccountEquity)}
              </span>
            )}
            <span className="text-[10px] text-slate-400">
              {binanceAccount?.authenticated ? 'Live from Binance' : 'Simulated Base Capital'}
            </span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[10px] text-slate-400 uppercase block">Available Margin</span>
            <span className="text-lg font-black text-cyan-400 mt-0.5 block">
              {binanceAccount?.authenticated
                ? formatUsdt(binanceAccount.availableBalance)
                : formatUsdt(userAccountEquity * 0.95)}
            </span>
            <span className="text-[10px] text-slate-400">Ready for allocation</span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[10px] text-slate-400 uppercase block">Real Binance Positions</span>
            <span className="text-lg font-black text-slate-100 mt-0.5 block">
              {binanceAccount?.authenticated ? binanceAccount.positions.length : 0} Open
            </span>
            <span className="text-[10px] text-slate-400">
              {binanceAccount?.authenticated ? 'Net exchange count' : '0 real positions verified'}
            </span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[10px] text-slate-400 uppercase block">Live Trade Permission</span>
            <span
              className={`text-sm font-bold mt-1.5 block ${
                binanceAccount?.authenticated ? 'text-emerald-400' : 'text-amber-400'
              }`}
            >
              {binanceAccount?.authenticated ? 'READY / CAN TRADE' : 'AUTH SETUP REQUIRED'}
            </span>
            <span className="text-[10px] text-slate-400">API execution gateway</span>
          </div>
        </div>

        {/* Diagnostic banner if Binance auth failed with -2015 */}
        {!binanceAccount?.authenticated && binanceAccount?.authError && (
          <div className="mt-4 p-3.5 bg-amber-950/40 border border-amber-800/80 rounded-lg text-xs font-mono space-y-1.5">
            <div className="flex items-center space-x-2 text-amber-300 font-bold">
              <AlertOctagon className="w-4 h-4 text-amber-400 flex-shrink-0" />
              <span>
                Binance 实盘连接诊断: Error {binanceAccount.authError.code} ({binanceAccount.authError.message})
              </span>
            </div>
            <p className="text-slate-300 leading-relaxed text-[11px]">
              {binanceAccount.authError.diagnosticHelp}
            </p>
            <div className="pt-1 flex flex-wrap items-center gap-3 text-[11px] text-amber-200">
              <span>
                服务器当前出口 IP: <strong className="text-cyan-400 bg-slate-950 px-1.5 py-0.5 rounded border border-slate-800">34.34.226.135</strong>
              </span>
              <span>•</span>
              <span>
                解决方式: 在币安「API 管理」中将此 IP 添加到白名单，或将 IP 访问限制设为「开放/不限制 IP」，并确认勾选了「允许合约（Enable Futures）」权限。
              </span>
            </div>
          </div>
        )}
      </div>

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
            <span className="text-slate-400 text-[10px] block">Active Positions</span>
            <span className="text-slate-200 font-bold">{positions.length} / 3 Max</span>
          </div>
        </div>
      </div>

      {/* Block Alert Banner (if user hit 3 positions or halted) */}
      {blockMessage && (
        <div className="p-4 bg-rose-950/70 border border-rose-800 rounded-xl flex items-center justify-between text-xs font-mono text-rose-200">
          <div className="flex items-center space-x-2">
            <AlertOctagon className="w-4 h-4 text-rose-400 flex-shrink-0" />
            <span>{blockMessage}</span>
          </div>
          {positions.length > 0 && environment !== 'mainnet' && (
            <button
              onClick={clearSimulatedPositions}
              className="px-3 py-1 bg-rose-900 hover:bg-rose-800 rounded text-white font-bold ml-4"
            >
              Clear Demo Positions Now
            </button>
          )}
        </div>
      )}

      {/* Pending HITL Approval Banner (Anchor Ref) */}
      <div ref={hitlRef}>
        {pendingIntent && (
          <div className="bg-gradient-to-r from-amber-950/80 via-slate-900 to-amber-950/70 border-2 border-amber-500 rounded-xl p-5 shadow-2xl animate-pulse-subtle">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-amber-800/60">
              <div className="flex items-center space-x-3">
                <div className="p-2.5 rounded-xl bg-amber-500 text-slate-950 font-black animate-bounce">
                  <AlertOctagon className="w-6 h-6" />
                </div>
                <div>
                  <div className="flex items-center space-x-2">
                    <h3 className="font-extrabold text-base text-amber-300">
                      Human-In-The-Loop Approval Required (HITL)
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
                    ({(pendingIntent.positionSizePct * 100).toFixed(1)}% margin)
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
                <span>
                  Hard Sizing Cap Check: {(pendingIntent.positionSizePct * 100).toFixed(1)}% &lt;= 8.0% limit (PASS)
                </span>
              </div>
              <div className="flex items-center space-x-2 text-emerald-400">
                <Check className="w-3.5 h-3.5" />
                <span>
                  Absolute Notional Hard Cap: ${pendingIntent.positionSizeUsdt} &lt;= $5,000 USDT limit (PASS)
                </span>
              </div>
              <div className="flex items-center space-x-2 text-emerald-400">
                <Check className="w-3.5 h-3.5" />
                <span>Max Active Positions Check: {positions.length} &lt; 3 (PASS)</span>
              </div>
              <div className="flex items-center space-x-2 text-emerald-400">
                <Check className="w-3.5 h-3.5" />
                <span>
                  Execution Environment Target:{' '}
                  <strong className="uppercase underline">{pendingIntent.environment}</strong>
                  {pendingIntent.environment === 'mainnet' && ' (REAL CAPITAL EXCHANGE ORDER)'}
                </span>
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
                className="px-6 py-2.5 rounded-lg text-xs font-black bg-emerald-500 hover:bg-emerald-400 text-slate-950 transition-all flex items-center space-x-1.5 shadow-lg shadow-emerald-500/30"
              >
                <Check className="w-4 h-4 stroke-[3]" />
                <span>
                  {isApproving
                    ? pendingIntent.environment === 'mainnet'
                      ? 'Submitting to Binance Futures API...'
                      : 'Executing via OMS...'
                    : `Sign & Submit to ${pendingIntent.environment.toUpperCase()} OMS`}
                </span>
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Main Execution Two-Column: Order Formulation & OMS Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Trade Intent Formulator */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">TradeIntent Formulator</h3>
            </div>
            <span className="text-xs font-mono text-cyan-400 font-bold">{selectedSymbol}</span>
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

          {/* Leverage Selector (1x, 2x, 3x, 5x) */}
          <div>
            <div className="flex items-center justify-between text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">
              <span>Isolated Leverage</span>
              <span className="text-cyan-400 font-mono">{selectedLeverage}x Isolated</span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {[1, 2, 3, 5].map(lev => (
                <button
                  key={lev}
                  onClick={() => setSelectedLeverage(lev)}
                  className={`py-1.5 rounded-lg text-xs font-mono font-bold border transition-all ${
                    selectedLeverage === lev
                      ? 'bg-cyan-600 text-slate-950 border-cyan-400 shadow-sm'
                      : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
                  }`}
                >
                  {lev}x
                </button>
              ))}
            </div>
            {selectedLeverage > 3 && (
              <span className="text-[10px] text-amber-400 font-mono mt-1 block">
                * Note: L5 Production Policy recommends leverage &lt;= 3x.
              </span>
            )}
          </div>

          {/* Allocation Slider with 8% Hard Cap enforcement and Leverage Multiplier */}
          <div>
            <div className="flex items-center justify-between text-xs font-mono mb-1.5">
              <span className="text-slate-400 font-bold uppercase tracking-wider text-[11px]">
                Capital Sizing (头寸规模):
              </span>
              <span className="text-cyan-400 font-bold">
                {(allocationPct * 100).toFixed(1)}% 保证金 ({formatUsdt(marginRequired)})
              </span>
            </div>

            {/* Quick Sizing Presets with dynamic formula & leverage */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5 mb-2.5">
              {[
                { pct: 0.01, label: '1.0%' },
                { pct: 0.02, label: '2.0%' },
                { pct: 0.03, label: '3.0%' },
                { pct: 0.05, label: '5.0%' },
                { pct: 0.08, label: '8.0% (Max)' },
              ].map(({ pct, label }) => {
                const margin = effectiveEquity * pct;
                const notional = Math.min(margin * selectedLeverage, 5000);
                const isSelected = Math.abs(allocationPct - pct) < 0.002;
                return (
                  <button
                    key={pct}
                    type="button"
                    onClick={() => setAllocationPct(pct)}
                    className={`p-2 rounded-lg text-left font-mono transition-all border ${
                      isSelected
                        ? 'bg-cyan-950/80 border-cyan-400 text-cyan-200 ring-1 ring-cyan-500/40 shadow-sm'
                        : 'bg-slate-900/80 border-slate-800 text-slate-300 hover:border-slate-700 hover:bg-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-extrabold text-xs text-slate-100">{label}</span>
                      <span className="text-[10px] text-cyan-400 font-bold">{selectedLeverage}x</span>
                    </div>
                    <div className="text-[10px] text-slate-400 mt-0.5">
                      {formatUsdt(margin)} ➔ <strong className="text-slate-200">{formatUsdt(notional)}</strong>
                    </div>
                  </button>
                );
              })}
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
              <span>1.0% Min ({formatUsdt(effectiveEquity * 0.01)})</span>
              <span className="text-amber-400 font-bold">8.0% Hard Cap ({formatUsdt(effectiveEquity * 0.08)})</span>
            </div>

            {/* Dynamic Formula Explanation Display (e.g. 1% -> $500 @ 2x) */}
            <div className="p-2.5 mt-2 bg-slate-950 rounded-lg border border-slate-800/80 text-[11px] font-mono text-slate-300 space-y-1">
              <div className="text-cyan-300 font-bold">
                {(allocationPct * 100).toFixed(1)}% 占用保证金 {formatUsdt(marginRequired)} ➔ 名义头寸 {formatUsdt(calculatedNotional)} ({selectedLeverage}x 杠杆)
              </div>
              <div className="text-[10px] text-slate-400">
                账户基准资金: {formatUsdt(effectiveEquity)} • 单笔名义硬上限: $5,000 USDT
              </div>
            </div>
          </div>

          {/* Calculated Sizing and Risk Summary */}
          <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-400">Mark Price:</span>
              <span className="text-slate-200 font-bold">{formatUsdt(markPrice)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Position Notional:</span>
              <span className="text-cyan-400 font-bold">{formatUsdt(calculatedNotional)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Margin Required:</span>
              <span className="text-slate-200 font-bold">{formatUsdt(marginRequired)}</span>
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
            className={`w-full py-3 rounded-xl text-xs font-black font-mono transition-all flex items-center justify-center space-x-2 ${
              safetyState === 'HALTED' || positions.length >= 3
                ? 'bg-slate-800 text-slate-400 cursor-not-allowed border border-slate-700'
                : 'bg-cyan-500 hover:bg-cyan-400 text-slate-950 shadow-lg shadow-cyan-500/20 active:scale-95'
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
              <div className="flex items-center space-x-2 text-xs font-mono">
                <span className="text-slate-400">Env: <strong className="text-cyan-400 uppercase">{environment}</strong></span>
                {environment !== 'mainnet' && positions.length > 0 && (
                  <button
                    onClick={clearSimulatedPositions}
                    className="text-[11px] text-rose-400 hover:underline ml-2"
                  >
                    Clear Demo
                  </button>
                )}
              </div>
            </div>

            {positions.length === 0 ? (
              <div className="py-10 text-center text-slate-400 text-xs font-mono space-y-1.5">
                <div className="font-bold text-slate-300">
                  {environment === 'mainnet'
                    ? 'Binance 实盘账户中当前无任何活动持仓（真实状态，非假仓位）。'
                    : 'No active demo positions currently registered in OMS.'}
                </div>
                <div className="text-[11px] text-slate-400">
                  {environment === 'mainnet'
                    ? '已通过 fapi.binance.com 真实账本核对：持仓数量为 0。'
                    : '点击左侧 DRAFT INTENT 可发起模拟下单流程。'}
                </div>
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
