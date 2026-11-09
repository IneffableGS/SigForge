import React, { useState, useEffect, useRef } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { formatUsdt, formatPercent, isNum } from '../utils/math';
import { getMaxBinanceLeverage } from '../utils/leverageBrackets';
import { backendIntentFor, sizeDraft } from '../utils/draftIntent';
import { quoteProblem } from '../utils/tickerFeed';
import { useRiskLimits } from '../hooks/useRiskLimits';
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
  Copy,
  Settings,
  HelpCircle,
  Sparkles,
  FlaskConical,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { opensBlocked } from '../utils/safety';
import { useI18n } from '../i18n';
import { SimBadge } from './ui/SimBadge';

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
    councilConsensus,
    applyRecommendedLeverage,
    latestAnalysis,
    tickerFeed,
    lastDraftBlock,
    availableSymbols,
  } = useSigForge();
  const riskLimits = useRiskLimits();
  const limits = riskLimits.limits;
  const { t, formatTime } = useI18n();
  const mainnetExternalOnly = t('safety.mainnetExternalOnly');

  const [direction, setDirection] = useState<'BUY' | 'SELL'>('BUY');
  const [allocationPct, setAllocationPct] = useState<number>(0.05); // 5% default USDT equity
  const [leverageInputStr, setLeverageInputStr] = useState<string>(selectedLeverage.toString());
  const [isApproving, setIsApproving] = useState<boolean>(false);
  const [countdownSeconds, setCountdownSeconds] = useState<number>(600);
  const [isSyncingBinance, setIsSyncingBinance] = useState<boolean>(false);
  const [blockMessage, setBlockMessage] = useState<string | null>(null);
  // The last manual draft was refused by the desk; its reason is lastDraftBlock.
  const [draftRefused, setDraftRefused] = useState<boolean>(false);
  const [isEditingEquity, setIsEditingEquity] = useState<boolean>(false);
  const [equityInput, setEquityInput] = useState<string>(userAccountEquity !== null ? userAccountEquity.toString() : '');

  // Keep leverage input string synchronized with selectedLeverage
  useEffect(() => {
    setLeverageInputStr(selectedLeverage.toString());
  }, [selectedLeverage]);
  
  // Binance Connection & IP Diagnostic Modal State
  const [showApiConfigModal, setShowApiConfigModal] = useState<boolean>(false);
  const [syncToast, setSyncToast] = useState<{ type: 'success' | 'error' | 'info'; message: string; sim?: boolean } | null>(null);
  // DESIGN.md: The Real-Result Toast Rule: a success clears itself after 4 s, an error stays until dismissed.
  useEffect(() => {
    if (syncToast?.type !== 'success') return;
    const timer = window.setTimeout(() => setSyncToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [syncToast]);
  const [testResult, setTestResult] = useState<any>(null);
  const [isTestingConn, setIsTestingConn] = useState<boolean>(false);
  const [inputApiKey, setInputApiKey] = useState<string>('');
  const [inputApiSecret, setInputApiSecret] = useState<string>('');
  const [isSavingKey, setIsSavingKey] = useState<boolean>(false);
  const [copiedIp, setCopiedIp] = useState<boolean>(false);

  // Venue maximum from the static table (null when the symbol is not listed there). The slider
  // is bounded by it, else by the live risk limit, else 1x: an unknown maximum is never assumed.
  const venueMaxLeverage = getMaxBinanceLeverage(selectedSymbol);
  const maxLeverage = Math.max(1, Math.floor(venueMaxLeverage ?? limits?.maxLeverage ?? 1));

  // Clamp leverage if selectedLeverage exceeds symbol max (e.g. BTC 125x -> SOL 100x -> BNB 75x)
  useEffect(() => {
    if (selectedLeverage > maxLeverage) {
      setSelectedLeverage(maxLeverage);
    }
  }, [selectedSymbol, maxLeverage, selectedLeverage, setSelectedLeverage]);

  // Default the manual direction to the backend execution intent's side, when there is one.
  const backendSide = backendIntentFor(latestAnalysis, selectedSymbol)?.side ?? null;
  useEffect(() => {
    if (!pendingIntent && backendSide) setDirection(backendSide);
  }, [backendSide, pendingIntent]);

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
          rejectIntent(pendingIntent.intentId, t('execAccount.timeoutReason'));
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [pendingIntent, rejectIntent]);

  const handleManualSync = async () => {
    setIsSyncingBinance(true);
    setSyncToast(null);
    try {
      await syncBinanceAccount();
      const testRes = await apiFetch('/api/binance/test-connection');
      if (testRes.ok) {
        const data = await testRes.json();
        setTestResult(data);
        if (data.futuresStatus?.ok) {
          setSyncToast({
            type: 'success',
            message: t('execAccount.toast.futuresOk'),
          });
        } else if (data.futuresStatus?.probed === false) {
          setSyncToast({
            type: 'info',
            message: t('execAccount.toast.notProbed', { reason: data.futuresStatus?.message || data.diagnosis || t('execAccount.toast.noCreds') }),
          });
        } else if (data.futuresStatus?.code === -2015) {
          const targetIp = data.rejectedIp || data.detectedIp || '--';
          setSyncToast({
            type: 'error',
            message: t('execAccount.toast.rejected2015', { ip: targetIp }),
          });
        } else if (!data.futuresStatus?.ok && data.futuresStatus?.message) {
          setSyncToast({
            type: 'error',
            message: t('execAccount.toast.futuresError', { code: data.futuresStatus?.code != null ? ` ${data.futuresStatus.code}` : '', message: data.futuresStatus.message }),
          });
        } else {
          setSyncToast({
            type: 'info',
            message: data.diagnosis || t('execAccount.toast.latest'),
          });
        }
      }
    } catch (err: any) {
      setSyncToast({ type: 'error', message: t('execAccount.toast.connError', { error: err.message }) });
    } finally {
      setIsSyncingBinance(false);
    }
  };

  // Capital sizing: the authenticated wallet balance, else the operator-set capital, else unknown.
  const effectiveEquity: number | null =
    binanceAccount && binanceAccount.authenticated && (binanceAccount.totalWalletBalance ?? 0) > 0
      ? (binanceAccount.totalWalletBalance as number)
      : userAccountEquity;

  const marginRequired = effectiveEquity !== null ? effectiveEquity * allocationPct : null;
  const calculatedNotional = marginRequired !== null ? marginRequired * selectedLeverage : null;
  const marginAt = (pct: number) => (effectiveEquity !== null ? effectiveEquity * pct : null);

  const handleCreateIntent = () => {
    setBlockMessage(null);
    setDraftRefused(false);
    if (opensBlocked(safetyState)) {
      setBlockMessage(t('execAccount.block.opens', { state: safetyState }));
      return;
    }
    if (effectiveEquity === null) {
      setBlockMessage(t('execAccount.block.noEquity'));
      return;
    }

    const intent = generateTradeIntent(direction, { marginPct: allocationPct, leverage: selectedLeverage });
    if (!intent) setDraftRefused(true);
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
    try {
      const res = await approveIntent(pendingIntent.intentId);
      if (res && typeof res === 'object' && !res.success) {
        setSyncToast({
          type: 'error',
          message: t('execAccount.toast.execRejected', { error: res.error || '--' }),
        });
      } else if (res && typeof res === 'object' && res.success) {
        setSyncToast({
          type: 'success',
          message: t('execAccount.toast.simFilled', { order: res.orderId ? `: ${res.orderId}` : '' }),
          sim: true,
        });
      }
    } catch (err: any) {
      setSyncToast({
        type: 'error',
        message: t('execAccount.toast.submitError', { error: err.message }),
      });
    } finally {
      setIsApproving(false);
    }
  };

  // Live premiumIndex mark of the selected symbol; null without one or while the feed is stale ("--").
  const markProblem = quoteProblem(currentSnapshot, tickerFeed, Date.now());
  const markPrice: number | null = markProblem === null && currentSnapshot ? currentSnapshot.markPrice : null;
  // The same sizing the draft uses (quantity floored to the exchange step), so preview and draft agree.
  const stepSize = availableSymbols.find((s: any) => s?.symbol === selectedSymbol.replace('/', ''))?.stepSize;
  const preview =
    effectiveEquity !== null && markPrice !== null
      ? sizeDraft({
          direction,
          equity: effectiveEquity,
          marginPct: allocationPct,
          leverage: selectedLeverage,
          markPrice,
          stepSize: typeof stepSize === 'string' ? stepSize : undefined,
        })
      : null;
  const coinQty = preview ? preview.coinQuantity : null;
  const previewNotional = preview ? preview.notionalUsdt : calculatedNotional;
  const draftDisabledReason = opensBlocked(safetyState)
    ? t('execBook.submit.blocked', { state: safetyState })
    : effectiveEquity === null
    ? t('execBook.submit.noEquity')
    : markPrice === null
    ? t('execBook.submit.noMark')
    : null;
  // Local comparison with the live chain's limits (the paper account enforces none of them).
  const limitRows = (intent: { leverage: number; positionSizeUsdt: number }) =>
    limits
      ? [
          { ok: intent.leverage <= limits.maxLeverage, text: t('execDesk.hitl.levVsLimit', { lev: intent.leverage, max: limits.maxLeverage }) },
          {
            ok: limits.maxNotionalHardCapUsdt === null || intent.positionSizeUsdt <= limits.maxNotionalHardCapUsdt,
            text: t('execDesk.hitl.notionalVsCap', {
              notional: formatUsdt(intent.positionSizeUsdt),
              cap: limits.maxNotionalHardCapUsdt === null ? '--' : formatUsdt(limits.maxNotionalHardCapUsdt, 0),
            }),
          },
          { ok: positions.length < limits.maxOpenPositions, text: t('execDesk.hitl.positionsVsLimit', { n: positions.length, max: limits.maxOpenPositions }) },
        ]
      : [];

  return (
    <div className="space-y-6">
      {/* Top Binance Live Account & Execution Truth Monitor */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-400">
              <Wallet className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h3 className="font-extrabold text-sm text-slate-100">
                  {t('execAccount.title')}
                </h3>
                <span
                  className={`px-2 py-0.5 rounded text-[11px] font-mono font-bold ${
                    binanceAccount?.authenticated
                      ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                      : binanceAccount?.connected
                      ? 'bg-amber-950 text-amber-400 border border-amber-800 animate-pulse'
                      : 'bg-slate-800 text-slate-400 border border-slate-700'
                  }`}
                >
                  {binanceAccount?.authenticated
                    ? t('execAccount.authenticated')
                    : binanceAccount?.connected
                    ? t('execAccount.authRequired')
                    : t('execAccount.unconfigured')}
                </span>
                <span className="text-[11px] text-slate-400 font-mono">
                  {t('execAccount.env')}<strong className="text-cyan-400 uppercase">{environment}</strong>
                </span>
                {binanceAccount?.authenticated && (
                  <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-cyan-950/80 text-cyan-300 border border-cyan-800/80">
                    {binanceAccount.positionMode === 'HEDGE' ? t('execAccount.hedge') : t('execAccount.oneWay')}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('execAccount.subtitle')}
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={() => setShowApiConfigModal(true)}
              className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono font-bold text-cyan-300 transition-all flex items-center space-x-1.5 shadow-sm"
              title={t('execAccount.apiTitle')}
            >
              <Settings className="w-3.5 h-3.5 text-cyan-400" />
              <span>{t('execAccount.api')}</span>
            </button>
            <button
              onClick={handleManualSync}
              disabled={isSyncingBinance}
              className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 border border-cyan-400 text-xs font-mono font-bold transition-all flex items-center space-x-1.5 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isSyncingBinance ? 'animate-spin text-slate-950' : 'text-slate-950'}`} />
              <span>{isSyncingBinance ? t('execAccount.syncing') : t('execAccount.sync')}</span>
            </button>
            {environment !== 'mainnet' && positions.length > 0 && (
              <button
                onClick={clearSimulatedPositions}
                className="px-3 py-1.5 rounded-lg bg-rose-950/60 hover:bg-rose-900 border border-rose-800 text-xs font-mono font-bold text-rose-300 transition-all flex items-center space-x-1.5"
                title={t('execAccount.clearTitle')}
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>{t('execAccount.clear')}</span>
              </button>
            )}
          </div>
        </div>

        {/* Sync Toast Feedback Banner */}
        {syncToast && (
          <div
            role={syncToast.type === 'error' ? 'alert' : 'status'}
            className={`mt-3 p-3 rounded-lg border text-xs font-mono flex items-center justify-between ${
              syncToast.type === 'success'
                ? 'bg-emerald-950/70 border-emerald-700 text-emerald-200'
                : syncToast.type === 'error'
                ? 'bg-rose-950/70 border-rose-700 text-rose-200'
                : 'bg-slate-900 border-slate-700 text-slate-200'
            }`}
          >
            <div className="flex items-center space-x-2">
              {syncToast.type === 'success' ? (
                <Check className="w-4 h-4 text-emerald-400 flex-shrink-0" />
              ) : syncToast.type === 'error' ? (
                <AlertOctagon className="w-4 h-4 text-rose-400 flex-shrink-0" />
              ) : (
                <Clock className="w-4 h-4 text-cyan-400 flex-shrink-0" />
              )}
              <span className="leading-snug">{syncToast.message}</span>
              {syncToast.sim && <SimBadge />}
            </div>
            <button
              onClick={() => setSyncToast(null)}
              title={t('execAccount.toast.dismiss')}
              aria-label={t('execAccount.toast.dismiss')}
              className="text-slate-400 hover:text-slate-100 ml-3"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Real Account Stats Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-4 font-mono text-xs">
          <div
            className={`p-3 rounded-lg relative ${
              binanceAccount?.authenticated ? 'bg-slate-950 border border-slate-800/80' : 'bg-indigo-950 ring-1 ring-indigo-800'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] text-slate-400 block">{t('execAccount.stat.equity')}</span>
              {!binanceAccount?.authenticated && <SimBadge />}
              {!binanceAccount?.authenticated && (
                <button
                  type="button"
                  onClick={() => setIsEditingEquity(!isEditingEquity)}
                  className="text-[11px] text-cyan-400 hover:underline"
                >
                  {isEditingEquity ? t('execAccount.stat.cancel') : t('execAccount.stat.setCapital')}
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
                    if (Number.isFinite(val) && val > 0) setUserAccountEquity(val);
                    setIsEditingEquity(false);
                  }}
                  className="px-2 py-0.5 bg-cyan-600 hover:bg-cyan-500 text-slate-950 rounded text-[11px] font-bold"
                >
                  {t('execAccount.stat.save')}
                </button>
              </div>
            ) : (
              <span className="text-lg font-black text-slate-100 mt-0.5 block">
                {binanceAccount?.authenticated
                  ? formatUsdt(binanceAccount.totalWalletBalance)
                  : formatUsdt(userAccountEquity)}
              </span>
            )}
            <span className="text-[11px] text-slate-400">
              {binanceAccount?.authenticated ? (
                t('execAccount.stat.liveFromBinance')
              ) : (
                <span className="text-indigo-300">
                  {userAccountEquity === null ? t('execAccount.stat.capitalUnset') : t('execAccount.stat.simulatedCapital')}
                </span>
              )}
            </span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[11px] text-slate-400 block">{t('execAccount.stat.available')}</span>
            <span className="text-lg font-black text-cyan-400 mt-0.5 block">
              {binanceAccount?.authenticated ? formatUsdt(binanceAccount.availableBalance) : '--'}
            </span>
            <span className="text-[11px] text-slate-400">
              {binanceAccount?.authenticated ? t('execAccount.stat.ready') : t('execAccount.stat.notAuthed')}
            </span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[11px] text-slate-400 block">{t('execAccount.stat.positions')}</span>
            <span className="text-lg font-black text-slate-100 mt-0.5 block">
              {t('execAccount.stat.open', { n: binanceAccount?.authenticated ? binanceAccount.positions.length : 0 })}
            </span>
            <span className="text-[11px] text-slate-400">
              {binanceAccount?.authenticated ? t('execAccount.stat.netCount') : t('execAccount.stat.notAuthed')}
            </span>
          </div>

          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
            <span className="text-[11px] text-slate-400 block">{t('execAccount.stat.permission')}</span>
            <span
              className={`text-sm font-bold mt-1.5 block ${
                binanceAccount?.authenticated ? 'text-emerald-400' : 'text-amber-400'
              }`}
            >
              {binanceAccount?.authenticated ? t('execAccount.stat.readOnly') : t('execAccount.stat.setupRequired')}
            </span>
            <span className="text-[11px] text-slate-400">{t('execAccount.stat.frontendReadOnly')}</span>
          </div>
        </div>

        {/* Diagnostic banner if Binance auth failed with -2015 */}
        {!binanceAccount?.authenticated && (
          <div className="mt-4 p-4 bg-amber-950 border border-amber-800/80 rounded-xl text-xs font-mono space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center space-x-2 text-amber-300 font-bold">
                <AlertOctagon className="w-4 h-4 text-amber-400 flex-shrink-0" />
                <span>
                  {t('execAccount.diag.title', {
                    code: binanceAccount?.authError?.code != null ? t('execAccount.diag.error', { code: binanceAccount.authError.code }) : t('execAccount.diag.unauthed'),
                    message: binanceAccount?.authError?.message || binanceAccount?.reason || '--',
                  })}
                </span>
              </div>
              <button
                onClick={() => setShowApiConfigModal(true)}
                className="px-2.5 py-1 rounded bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs flex items-center space-x-1 transition-colors"
              >
                <span>{t('execAccount.diag.guide')}</span>
                <ArrowUpRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="pt-2.5 border-t border-amber-800 text-slate-300 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-amber-300 font-bold">
                  {t('execAccount.diag.ipLabel')}
                </span>
                <div className="flex items-center space-x-2">
                  <span className="text-sm font-mono font-black text-cyan-300 bg-cyan-950/80 px-2.5 py-1 rounded border border-cyan-700/80 select-all">
                    {binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp || binanceAccount?.outboundIp || '--'}
                  </span>
                  <button
                    onClick={() => {
                      const ipToCopy = binanceAccount?.exactRejectedIp || binanceAccount?.authError?.exactRejectedIp || binanceAccount?.outboundIp;
                      if (!ipToCopy) return;
                      navigator.clipboard.writeText(ipToCopy);
                      setCopiedIp(true);
                      setTimeout(() => setCopiedIp(false), 2000);
                    }}
                    className="px-2 py-1 bg-slate-800 hover:bg-slate-700 border border-slate-600 rounded text-[11px] text-slate-200 flex items-center space-x-1"
                  >
                    {copiedIp ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                    <span>{copiedIp ? t('execAccount.diag.copied') : t('execAccount.diag.copy')}</span>
                  </button>
                </div>
              </div>

              <p className="text-[11px] text-slate-300 leading-relaxed">
                <strong className="text-amber-200">{t('execAccount.diag.tipTitle')}</strong>
                {binanceAccount?.authError?.diagnosticHelp ||
                  t('execAccount.diag.tip')}
              </p>

              <div className="text-[11px] text-slate-400 flex flex-wrap items-center gap-3 pt-1 border-t border-slate-800/80">
                <span className="flex items-center gap-1 text-slate-200">
                  <Check className="w-3.5 h-3.5 text-cyan-400" /> {t('execAccount.diag.step1', { ip: binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || '--' })}
                </span>
                <span className="flex items-center gap-1 text-slate-200">
                  <Check className="w-3.5 h-3.5 text-cyan-400" /> {t('execAccount.diag.step2')}
                </span>
                <span className="flex items-center gap-1 text-slate-200">
                  <Check className="w-3.5 h-3.5 text-cyan-400" /> {t('execAccount.diag.step3')}
                </span>
              </div>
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
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('execDesk.sizing.title')}
              </h3>
              <span className="px-1.5 py-0.5 rounded text-[11px] font-mono bg-slate-800 text-slate-400 border border-slate-700">
                {riskLimits.configFile ?? '--'}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              {limits ? t('execDesk.sizing.desc') : t('execDesk.sizing.unavailable', { error: riskLimits.error ?? '--' })}
            </p>
          </div>
        </div>

        {/* Hard caps indicators */}
        <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] block">{t('execDesk.sizing.maxPos')}</span>
            <span className="text-cyan-400 font-bold">
              {limits ? t('execDesk.sizing.maxPosValue', { pct: (limits.maxPositionPct * 100).toFixed(1) }) : '--'}
            </span>
          </div>
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] block">{t('execDesk.sizing.notionalCap')}</span>
            <span className="text-cyan-400 font-bold">
              {limits?.maxNotionalHardCapUsdt != null ? `${formatUsdt(limits.maxNotionalHardCapUsdt, 0)} USDT` : '--'}
            </span>
          </div>
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] block">{t('execDesk.sizing.maxLev')}</span>
            <span className="text-cyan-400 font-bold">{limits ? `${limits.maxLeverage}x` : '--'}</span>
          </div>
          <div className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <span className="text-slate-400 text-[11px] block">{t('execDesk.sizing.active')}</span>
            <span className="text-slate-200 font-bold">
              {limits ? t('execDesk.sizing.activeValue', { n: positions.length, max: limits.maxOpenPositions }) : positions.length}
            </span>
          </div>
        </div>
      </div>

      {/* Block Alert Banner: halted, no equity, or the desk's reason for refusing the last draft */}
      {(blockMessage || (draftRefused && lastDraftBlock)) && (
        <div className="p-4 bg-rose-950/70 border border-rose-800 rounded-xl flex items-center justify-between text-xs font-mono text-rose-200">
          <div className="flex items-center space-x-2">
            <AlertOctagon className="w-4 h-4 text-rose-400 flex-shrink-0" />
            <span>{blockMessage ?? lastDraftBlock}</span>
          </div>
          {positions.length > 0 && environment !== 'mainnet' && (
            <button
              onClick={clearSimulatedPositions}
              className="px-3 py-1 bg-rose-900 hover:bg-rose-800 rounded text-white font-bold ml-4"
            >
              {t('execDesk.clearNow')}
            </button>
          )}
        </div>
      )}

      {/* Pending HITL Approval Banner (Anchor Ref) */}
      <div ref={hitlRef}>
        {pendingIntent && (
          <div className="bg-amber-950 border-2 border-amber-500 rounded-xl p-5 shadow-2xl ">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-amber-800/60">
              <div className="flex items-center space-x-3">
                <div className="p-2.5 rounded-xl bg-amber-500 text-slate-950 font-black">
                  <AlertOctagon className="w-6 h-6" />
                </div>
                <div>
                  <div className="flex items-center space-x-2">
                    <h3 className="font-extrabold text-base text-amber-300">
                      {t('execDesk.hitl.title')}
                    </h3>
                  </div>
                  <p className="text-xs text-slate-300 mt-0.5">
                    {pendingIntent.environment === 'mainnet'
                      ? mainnetExternalOnly
                      : t('execDesk.hitl.simNote')}
                  </p>
                </div>
              </div>

              {/* Timeout countdown */}
              <div className="flex items-center space-x-2 bg-slate-950 px-3 py-1.5 rounded-lg border border-amber-800/80 font-mono text-xs">
                <Clock className="w-4 h-4 text-amber-400" />
                <span className="text-slate-400">{t('execDesk.hitl.timeout')}</span>
                <span className="text-amber-400 font-bold">
                  {Math.floor(countdownSeconds / 60)}:
                  {(countdownSeconds % 60).toString().padStart(2, '0')}
                </span>
              </div>
            </div>

            {/* Intent Details Grid */}
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 my-4 font-mono text-xs">
              <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">{t('execDesk.hitl.target')}</span>
                <div className="font-bold text-slate-100 text-sm mt-0.5 flex items-center gap-1.5">
                  <span className={pendingIntent.direction === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}>
                    {pendingIntent.direction}
                  </span>
                  <span>{pendingIntent.symbol}</span>
                </div>
              </div>

              <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">{t('execDesk.hitl.notional')}</span>
                <div className="font-bold text-cyan-400 text-sm mt-0.5">
                  {formatUsdt(pendingIntent.positionSizeUsdt)}
                </div>
                <div className="text-[11px] text-slate-400 font-normal mt-0.5">
                  {t('execDesk.hitl.margin', {
                    margin: formatUsdt(pendingIntent.marginUsdt ?? pendingIntent.positionSizeUsdt / pendingIntent.leverage),
                    pct: (pendingIntent.positionSizePct * 100).toFixed(1),
                  })}
                </div>
                {isNum(pendingIntent.coinQuantity) && (
                  <div className="text-[11px] text-emerald-400 font-mono mt-0.5 font-bold">
                    ≈ {pendingIntent.coinQuantity} {pendingIntent.symbol.split('/')[0]}
                  </div>
                )}
              </div>

              <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">{t('execDesk.hitl.leverage')}</span>
                <div className="font-bold text-slate-100 text-sm mt-0.5">
                  {t('execDesk.hitl.isolated', { n: pendingIntent.leverage })}
                </div>
              </div>

              <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">{t('execDesk.hitl.sl')}</span>
                <div className="font-bold text-rose-400 text-sm mt-0.5">
                  {formatUsdt(pendingIntent.stopLossPrice)}
                </div>
              </div>

              <div className="bg-slate-950/80 p-2.5 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">{t('execDesk.hitl.tp')}</span>
                <div className="font-bold text-emerald-400 text-sm mt-0.5">
                  {formatUsdt(pendingIntent.takeProfitPrice)}
                </div>
              </div>
            </div>

            {/* Policy Gates Verification Checklist */}
            <div className="bg-slate-950/60 p-3 rounded-lg border border-slate-800 text-xs font-mono space-y-1 mb-4">
              <div className="text-[11px] text-slate-400 font-bold mb-1">
                {t('execDesk.hitl.precheck')}
              </div>
              <div className="text-slate-300">
                {t(pendingIntent.origin === 'backend_intent' ? 'execDesk.hitl.originBackend' : 'execDesk.hitl.originManual')}
                {' · '}
                {t(pendingIntent.venueFiltersApplied ? 'execDesk.hitl.filtersApplied' : 'execDesk.hitl.filtersMissing')}
              </div>
              <div className="text-slate-300">
                {t('execDesk.hitl.marginPct', { pct: (pendingIntent.positionSizePct * 100).toFixed(1) })}
              </div>
              {limitRows(pendingIntent).map(row => (
                <div key={row.text} className={`flex items-center space-x-2 ${row.ok ? 'text-slate-300' : 'text-amber-300'}`}>
                  {row.ok ? <Check className="w-3.5 h-3.5" /> : <AlertOctagon className="w-3.5 h-3.5" />}
                  <span>
                    {row.text}
                    {!row.ok && t('execDesk.hitl.liveWouldRefuse')}
                  </span>
                </div>
              ))}
              {!limits && <div className="text-slate-400">{t('execDesk.hitl.limitsUnavailable')}</div>}
              <div className="flex items-center space-x-2 text-slate-300">
                <Check className="w-3.5 h-3.5" />
                <span>
                  {t('execDesk.hitl.env')}
                  <strong className="uppercase underline">{pendingIntent.environment}</strong>
                  {pendingIntent.environment === 'mainnet' && t('execDesk.hitl.noMainnet')}
                </span>
              </div>
            </div>

            {/* Rejection / Execution Error Notice */}
            {pendingIntent.executionError && (
              <div className="bg-rose-950/90 border-2 border-rose-600 rounded-xl p-4 my-3 text-xs font-mono space-y-2.5 shadow-xl animate-in fade-in duration-200">
                <div className="flex items-center space-x-2 text-rose-300 font-black text-sm">
                  <AlertOctagon className="w-5 h-5 text-rose-400 shrink-0" />
                  <span>{t('execDesk.hitl.rejected')}</span>
                </div>
                <div className="text-slate-200 bg-slate-950/80 p-3 rounded-lg border border-rose-900/60 leading-relaxed break-all font-mono">
                  {pendingIntent.executionError}
                </div>
              </div>
            )}

            {/* Action buttons */}
            <div className="flex items-center justify-end space-x-3">
              <button
                onClick={() => rejectIntent(pendingIntent.intentId)}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 bg-slate-800 hover:bg-slate-700 transition-all flex items-center space-x-1.5"
              >
                <X className="w-4 h-4 text-rose-400" />
                <span>{t('execDesk.hitl.reject')}</span>
              </button>
              {pendingIntent.environment === 'mainnet' ? (
                <div className="max-w-md px-3 py-2 rounded-lg text-[11px] font-bold bg-slate-950 text-amber-300 border border-amber-700">
                  {mainnetExternalOnly}
                </div>
              ) : (
                <button
                  onClick={handleApprove}
                  disabled={isApproving}
                  className="px-6 py-2.5 rounded-lg text-xs font-black bg-emerald-500 hover:bg-emerald-400 text-slate-950 transition-all flex items-center space-x-1.5 shadow-lg"
                >
                  <Check className="w-4 h-4 stroke-[3]" />
                  <span>
                    {isApproving ? t('execDesk.hitl.matching') : t('execDesk.hitl.approve')}
                  </span>
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Main Execution Two-Column: Order Formulation & OMS Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Trade Intent Formulator */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">{t('execDesk.form.title')}</h3>
            </div>
            <span className="text-xs font-mono text-cyan-400 font-bold">{selectedSymbol}</span>
          </div>

          {/* Direction toggle */}
          <div>
            <label className="text-[11px] font-bold text-slate-400 block mb-1.5">
              {t('execDesk.form.direction')}
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => setDirection('BUY')}
                className={`py-2 rounded-lg text-xs font-bold font-mono flex items-center justify-center space-x-1.5 border transition-all ${
                  direction === 'BUY'
                    ? 'bg-emerald-600 text-white border-emerald-500 shadow-md'
                    : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <TrendingUp className="w-3.5 h-3.5" />
                <span>{t('execDesk.form.buy')}</span>
              </button>
              <button
                onClick={() => setDirection('SELL')}
                className={`py-2 rounded-lg text-xs font-bold font-mono flex items-center justify-center space-x-1.5 border transition-all ${
                  direction === 'SELL'
                    ? 'bg-rose-600 text-white border-rose-500 shadow-md'
                    : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <TrendingDown className="w-3.5 h-3.5" />
                <span>{t('execDesk.form.sell')}</span>
              </button>
            </div>
          </div>

          {/* Isolated Leverage with Slider & Number Input & Binance Official Limits */}
          <div className="pt-4 border-t border-slate-800 space-y-2.5">
            <div className="flex items-center justify-between text-xs font-mono">
              <div className="flex items-center space-x-2">
                <span className="text-slate-300 font-bold text-[11px]">
                  {t('execDesk.form.leverage')}
                </span>
                <span className="text-[11px] text-cyan-400 bg-cyan-950/80 px-2 py-0.5 rounded border border-cyan-800 font-bold">
                  {venueMaxLeverage !== null
                    ? t('execDesk.form.maxLev', { n: venueMaxLeverage, symbol: selectedSymbol })
                    : t('execDesk.form.maxLevUnknown', { symbol: selectedSymbol, n: maxLeverage })}
                </span>
              </div>

              {/* Numeric input with stepper */}
              <div className="flex items-center space-x-1.5">
                <button
                  type="button"
                  onClick={() => setSelectedLeverage(Math.max(1, selectedLeverage - 1))}
                  className="w-7 h-7 rounded bg-slate-900 border border-slate-700 text-slate-300 hover:text-cyan-400 hover:border-cyan-500 font-bold flex items-center justify-center text-sm transition-all"
                  title={t('execDesk.form.dec')}
                >
                  -
                </button>
                <div className="flex items-center bg-slate-900 border border-cyan-500/80 rounded px-2 py-0.5 shadow-inner">
                  <input
                    type="text"
                    inputMode="numeric"
                    value={leverageInputStr}
                    onChange={e => {
                      const text = e.target.value.trim();
                      if (text === '') {
                        setLeverageInputStr('');
                        return;
                      }
                      if (!/^\d+$/.test(text)) return;
                      setLeverageInputStr(text);
                      const val = parseInt(text, 10);
                      if (!isNaN(val) && val > 0) {
                        setSelectedLeverage(Math.min(maxLeverage, val));
                      }
                    }}
                    onBlur={() => {
                      const val = parseInt(leverageInputStr, 10);
                      if (isNaN(val) || val <= 0) {
                        setLeverageInputStr(selectedLeverage.toString());
                      } else {
                        const clamped = Math.min(maxLeverage, Math.max(1, val));
                        setSelectedLeverage(clamped);
                        setLeverageInputStr(clamped.toString());
                      }
                    }}
                    className="w-14 bg-transparent text-center font-mono font-black text-cyan-300 text-base focus:outline-none"
                    placeholder={t('execDesk.form.levPlaceholder')}
                  />
                  <span className="text-xs font-bold text-cyan-400 ml-0.5">x</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const next = Math.min(maxLeverage, selectedLeverage + 1);
                    setSelectedLeverage(next);
                    setLeverageInputStr(next.toString());
                  }}
                  className="w-7 h-7 rounded bg-slate-900 border border-slate-700 text-slate-300 hover:text-cyan-400 hover:border-cyan-500 font-bold flex items-center justify-center text-sm transition-all"
                  title={t('execDesk.form.inc')}
                >
                  +
                </button>
              </div>
            </div>

            {/* Slider from 1x to maxLeverage */}
            <div className="space-y-1 pt-1">
              <input
                type="range"
                min="1"
                max={maxLeverage}
                step="1"
                value={selectedLeverage}
                onChange={e => {
                  const val = parseInt(e.target.value, 10);
                  setSelectedLeverage(val);
                  setLeverageInputStr(val.toString());
                }}
                className="w-full h-2 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-500"
              />
              <div className="flex justify-between text-[11px] font-mono text-slate-400 px-0.5">
                <span>1x</span>
                <span className="font-bold text-cyan-400">{t('execDesk.form.max', { n: maxLeverage })}</span>
              </div>
            </div>

            {/* Quick presets up to the slider maximum */}
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              {[1, 2, 3, 5, 10, 20, maxLeverage]
                .filter((v, i, a) => v <= maxLeverage && a.indexOf(v) === i)
                .map(lev => (
                  <button
                    key={lev}
                    type="button"
                    onClick={() => {
                      setSelectedLeverage(lev);
                      setLeverageInputStr(lev.toString());
                    }}
                    className={`px-2.5 py-1 rounded text-xs font-mono font-bold border transition-all ${
                      selectedLeverage === lev
                        ? 'bg-cyan-500 text-slate-950 border-cyan-400 shadow-sm'
                        : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700'
                    }`}
                  >
                    {lev === maxLeverage ? (
                      t('execDesk.form.max', { n: lev })
                    ) : (
                      `${lev}x`
                    )}
                  </button>
                ))}
            </div>

            {/* Decision council recommended leverage banner */}
            {councilConsensus?.recommendedLeverage && (
              <div className="p-2.5 rounded-lg bg-indigo-950 text-xs font-mono flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-indigo-300">
                  <Sparkles className="w-4 h-4 text-indigo-400 shrink-0" />
                  <div>
                    <span>{t('execBook.recLev')}<strong className="text-indigo-200">{councilConsensus.recommendedLeverage}x</strong></span>
                    <span className="text-[11px] text-slate-400 block">{councilConsensus.recommendedLeverageRationale}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const rec = councilConsensus.recommendedLeverage;
                    if (!rec) return;
                    setSelectedLeverage(rec);
                    setLeverageInputStr(rec.toString());
                  }}
                  className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-slate-950 font-black text-[11px] whitespace-nowrap shadow-sm transition-all"
                >
                  {t('execBook.applyRec')}
                </button>
              </div>
            )}

            {/* Above the live chain's leverage limit: the paper account still fills, the live chain would refuse */}
            {limits && selectedLeverage > limits.maxLeverage && (
              <div className="text-[11px] text-amber-400 font-mono flex items-center justify-between pt-1 border-t border-slate-900">
                <span>{t('execBook.riskNote', { max: limits.maxLeverage })}</span>
                {selectedLeverage >= 20 && (
                  <span className="text-rose-400 font-bold">
                    {t('execBook.liqBuffer', { pct: (100 / selectedLeverage).toFixed(1) })}
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Allocation Slider with true USDT Capital Sizing */}
          <div>
            <div className="flex items-center justify-between text-xs font-mono mb-1.5">
              <span className="text-slate-300 font-bold text-[11px]">
                {t('execBook.sizing.title')}
              </span>
              <span className="text-cyan-400 font-bold">
                {(allocationPct * 100).toFixed(1)}% ({formatUsdt(marginRequired)})
              </span>
            </div>

            {/* Quick Sizing Presets: 1%, 5%, 10%, 25%, 50%, 100% */}
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5 mb-2.5">
              {[
                { pct: 0.01, label: '1%' },
                { pct: 0.05, label: '5%' },
                { pct: 0.10, label: '10%' },
                { pct: 0.25, label: '25%' },
                { pct: 0.50, label: '50%' },
                { pct: 1.00, label: '100%' },
              ].map(({ pct, label }) => {
                const margin = marginAt(pct);
                const isSelected = Math.abs(allocationPct - pct) < 0.005;
                return (
                  <button
                    key={pct}
                    type="button"
                    onClick={() => setAllocationPct(pct)}
                    className={`p-1.5 rounded-lg text-center font-mono transition-all border ${
                      isSelected
                        ? 'bg-cyan-950 border-cyan-400 text-cyan-200 ring-1 ring-cyan-500 shadow-sm'
                        : 'bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-700 hover:bg-slate-800'
                    }`}
                  >
                    <div className="font-extrabold text-xs text-slate-100">{label}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5 truncate">{formatUsdt(margin)}</div>
                  </button>
                );
              })}
            </div>

            <input
              type="range"
              min="0.01"
              max="1.00"
              step="0.01"
              value={allocationPct}
              onChange={e => setAllocationPct(parseFloat(e.target.value))}
              className="w-full h-2 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-500"
            />
            <div className="flex justify-between text-[11px] text-slate-400 font-mono mt-1">
              <span>1% ({formatUsdt(marginAt(0.01))})</span>
              <span>25% ({formatUsdt(marginAt(0.25))})</span>
              <span>50% ({formatUsdt(marginAt(0.5))})</span>
              <span className="text-cyan-400 font-bold">{t('execBook.sizing.all', { amount: formatUsdt(effectiveEquity) })}</span>
            </div>

            {/* Three-Tier Capital Calculation Card */}
            <div className="mt-3 pt-3 border-t border-slate-800 text-xs font-mono space-y-2">
              <div className="text-[11px] text-slate-400 font-bold pb-1 border-b border-slate-900 flex justify-between">
                <span>{t('execBook.sizing.tierTitle')}</span>
                <span className="text-cyan-400 font-normal">{t('execBook.sizing.symbol', { symbol: selectedSymbol })}</span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center pt-0.5">
                <div className="bg-slate-950 p-2 rounded-lg">
                  <div className="text-[11px] text-slate-400">{t('execBook.sizing.margin')}</div>
                  <div className="font-black text-slate-100 text-sm mt-0.5">
                    {formatUsdt(marginRequired)}
                  </div>
                  <div className="text-[11px] text-cyan-400 font-bold">{(allocationPct * 100).toFixed(0)}% USDT</div>
                </div>
                <div className="bg-slate-950 p-2 rounded-lg">
                  <div className="text-[11px] text-slate-400">{t('execBook.sizing.notional')}</div>
                  <div className="font-black text-cyan-300 text-sm mt-0.5">
                    {formatUsdt(previewNotional)}
                  </div>
                  <div className="text-[11px] text-slate-400">{t('execBook.sizing.levMult', { n: selectedLeverage })}</div>
                </div>
                <div className="bg-slate-950 p-2 rounded-lg">
                  <div className="text-[11px] text-slate-400">{t('execBook.sizing.qty')}</div>
                  <div className="font-black text-emerald-400 text-sm mt-0.5">
                    {coinQty !== null ? coinQty : '--'}
                  </div>
                  <div className="text-[11px] text-slate-400">{selectedSymbol.split('/')[0]}</div>
                </div>
              </div>
              <div className="text-[11px] text-slate-400 pt-1 flex items-center justify-between border-t border-slate-900">
                <span>{t('execBook.sizing.base')}<strong className="text-slate-200">{formatUsdt(effectiveEquity)} USDT</strong></span>
                <span>{t('execBook.sizing.mark')}<strong className="text-slate-200">{formatUsdt(markPrice)}</strong></span>
              </div>
            </div>
          </div>

          {/* Calculated Sizing and Risk Summary */}
          <div className="pt-4 border-t border-slate-800 space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-400">{t('execBook.summary.mark')}</span>
              <span className="text-slate-200 font-bold">
                {formatUsdt(markPrice)}
                {(markProblem === 'STALE' || markProblem === 'FEED_ERROR') && (
                  <span className="ml-1.5 text-amber-400">{t('execBook.summary.stale')}</span>
                )}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">{t('execBook.summary.notional')}</span>
              <span className="text-cyan-400 font-bold">{formatUsdt(previewNotional)} USDT</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">{t('execBook.summary.margin')}</span>
              <span className="text-slate-200 font-bold">{formatUsdt(marginRequired)} USDT</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">{t('execBook.summary.qty')}</span>
              <span className="text-emerald-400 font-bold">
                {coinQty !== null ? coinQty : '--'} {selectedSymbol.split('/')[0]}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">{t('execBook.summary.sltp')}</span>
              <span className="text-slate-400">{t('execBook.summary.sltpNone')}</span>
            </div>
          </div>

          {/* Submit Button */}
          <button
            onClick={handleCreateIntent}
            disabled={draftDisabledReason !== null}
            className={`w-full py-3 rounded-xl text-xs font-black font-mono transition-all flex items-center justify-center space-x-2 ${
              draftDisabledReason !== null
                ? 'bg-slate-800 text-slate-400 cursor-not-allowed border border-slate-700'
                : 'bg-cyan-500 hover:bg-cyan-400 text-slate-950 shadow-lg active:scale-95'
            }`}
          >
            <span>{draftDisabledReason ?? t('execBook.submit.draft', { side: direction })}</span>
            <ArrowUpRight className="w-4 h-4" />
          </button>
        </div>

        {/* Right Column: Positions & Fills (Binance read-only on mainnet; backend paper account otherwise) */}
        <div className="lg:col-span-2 space-y-6">
          {/* Active Positions Table */}
          <div
            id="oms-truth-active-positions"
            className={`bg-surface rounded-xl p-5 shadow-xl transition-all duration-500 scroll-mt-24 ${
              environment === 'mainnet' ? 'border border-slate-800' : 'ring-1 ring-indigo-800'
            }`}
          >
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                {environment === 'mainnet' ? (
                  <ShieldCheck className="w-4 h-4 text-emerald-400" />
                ) : (
                  <FlaskConical className="w-4 h-4 text-indigo-400" />
                )}
                <h3 className="font-extrabold text-sm text-slate-100">
                  {environment === 'mainnet' ? t('execBook.pos.titleMainnet') : t('execBook.pos.titleSim')} ({positions.length})
                </h3>
                {environment !== 'mainnet' && <SimBadge />}
              </div>
              <div className="flex items-center space-x-2 text-xs font-mono">
                <span className="text-slate-400">{t('execBook.pos.env')}<strong className="text-cyan-400 uppercase">{environment}</strong></span>
                {environment !== 'mainnet' && positions.length > 0 && (
                  <button
                    onClick={clearSimulatedPositions}
                    className="text-[11px] text-rose-400 hover:underline ml-2"
                  >
                    {t('execBook.pos.clear')}
                  </button>
                )}
              </div>
            </div>

            {positions.length === 0 ? (
              <div className="py-10 text-center text-slate-400 text-xs font-mono space-y-1.5">
                <div className="font-bold text-slate-300">
                  {environment === 'mainnet'
                    ? binanceAccount?.authenticated
                      ? t('execBook.pos.emptyMainnet')
                      : t('execBook.pos.unauthed')
                    : t('execBook.pos.emptySim')}
                </div>
                <div className="text-[11px] text-slate-400">
                  {environment === 'mainnet'
                    ? binanceAccount?.authenticated
                      ? t('execBook.pos.verified')
                      : '--'
                    : t('execBook.pos.hint')}
                </div>
              </div>
            ) : (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                      <th className="pb-2">{t('execBook.pos.col.symbol')}</th>
                      <th className="pb-2">{t('execBook.pos.col.side')}</th>
                      <th className="pb-2">{t('execBook.pos.col.entry')}</th>
                      <th className="pb-2">{t('execBook.pos.col.mark')}</th>
                      <th className="pb-2">{t('execBook.pos.col.size')}</th>
                      <th className="pb-2">{t('execBook.pos.col.pnl')}</th>
                      <th className="pb-2">{t('execBook.pos.col.sltp')}</th>
                      <th className="pb-2 text-right">{t('execBook.pos.col.action')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {positions.map(pos => {
                      const pnlTone = !isNum(pos.unrealizedPnlUsdt) ? 'text-slate-400' : pos.unrealizedPnlUsdt >= 0 ? 'text-emerald-400' : 'text-rose-400';
                      return (
                        <tr key={pos.id} className="hover:bg-slate-900/40">
                          <td className="py-3 font-bold text-slate-100">{pos.symbol}</td>
                          <td className="py-3">
                            <span
                              className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                                pos.side === 'LONG'
                                  ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                                  : 'bg-rose-950 text-rose-400 border border-rose-800'
                              }`}
                            >
                              {pos.side} {isNum(pos.leverage) ? `${pos.leverage}x` : '--'}
                            </span>
                          </td>
                          <td className="py-3 text-slate-300">{formatUsdt(pos.entryPrice)}</td>
                          <td className="py-3 text-slate-200">{formatUsdt(pos.currentPrice)}</td>
                          <td className="py-3 text-slate-300">{formatUsdt(pos.sizeUsdt)}</td>
                          <td className="py-3">
                            <div className={`font-bold ${pnlTone}`}>
                              {formatUsdt(pos.unrealizedPnlUsdt)} ({formatPercent(pos.unrealizedPnlPct)})
                            </div>
                          </td>
                          <td className="py-3 text-[11px] text-slate-400">
                            <div>{t('execBook.pos.sl', { price: formatUsdt(pos.stopLoss) })}</div>
                            <div>{t('execBook.pos.tp', { price: formatUsdt(pos.takeProfit) })}</div>
                          </td>
                          <td className="py-3 text-right">
                            <button
                              onClick={() => closePosition(pos.id)}
                              title={environment === 'mainnet' ? mainnetExternalOnly : t('execBook.pos.closeSimTitle')}
                              className="px-2.5 py-1 rounded text-[11px] font-bold bg-slate-800 hover:bg-rose-950/80 hover:text-rose-300 text-slate-300 border border-slate-700 transition-all"
                            >
                              {t('execBook.pos.close')}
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
          <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <FlaskConical className="w-4 h-4 text-indigo-400" />
                <h3 className="font-extrabold text-sm text-slate-100">
                  {t('execBook.fills.title', { n: recentFills.length })}
                </h3>
                <SimBadge />
              </div>
              <span className="text-xs font-mono text-slate-400">{t('execBook.fills.ledger')}</span>
            </div>

            {recentFills.length === 0 ? (
              <div className="py-6 text-center text-slate-400 text-xs font-mono">
                {t('execBook.fills.empty')}
              </div>
            ) : (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                      <th className="pb-2">{t('execBook.fills.col.time')}</th>
                      <th className="pb-2">{t('execBook.fills.col.sideSymbol')}</th>
                      <th className="pb-2">{t('execBook.fills.col.price')}</th>
                      <th className="pb-2">{t('execBook.fills.col.notional')}</th>
                      <th className="pb-2">{t('execBook.fills.col.fee')}</th>
                      <th className="pb-2">{t('execBook.fills.col.env')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {recentFills.map(f => (
                      <tr key={f.fillId} className="hover:bg-slate-900/40">
                        <td className="py-2.5 text-slate-400">
                          {formatTime(f.timestamp)}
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

      {/* Binance Connection & IP Diagnostic Modal */}
      {showApiConfigModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-scrim backdrop-blur-[2px] animate-in fade-in duration-200">
          <div className="bg-surface ring-1 ring-slate-800 rounded-2xl max-w-2xl w-full p-6 shadow-2xl max-h-[90vh] overflow-y-auto space-y-5">
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center space-x-2.5">
                <div className="p-2 rounded-lg bg-cyan-950 border border-cyan-800 text-cyan-400">
                  <Settings className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-extrabold text-slate-100">
                    {t('execApi.title')}
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">
                    {t('execApi.subtitle')}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowApiConfigModal(false)}
                title={t('execApi.close')}
                aria-label={t('execApi.close')}
                className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Core Diagnostic Status Card */}
            <div className="p-4 rounded-xl bg-slate-950/80 border border-slate-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-slate-400 font-bold">
                  {t('execApi.egress')}
                </span>
                <div className="flex items-center space-x-2">
                  <span className="text-base font-black text-cyan-300 bg-cyan-950 px-3 py-1 rounded-lg border border-cyan-700 select-all">
                    {binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || testResult?.detectedIp || '--'}
                  </span>
                  <button
                    onClick={() => {
                      const ip = binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || testResult?.detectedIp;
                      if (!ip) return;
                      navigator.clipboard.writeText(ip);
                      setCopiedIp(true);
                      setTimeout(() => setCopiedIp(false), 2000);
                    }}
                    className="px-2.5 py-1 bg-cyan-600 hover:bg-cyan-500 text-slate-950 rounded font-bold text-xs flex items-center space-x-1 transition-colors"
                  >
                    {copiedIp ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copiedIp ? t('execApi.copied') : t('execApi.copy')}</span>
                  </button>
                </div>
              </div>

              <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-800/60 text-xs text-amber-200/90 leading-relaxed space-y-1">
                <div className="font-bold text-amber-300 flex items-center gap-1.5">
                  <AlertOctagon className="w-4 h-4 text-amber-400" />
                  <span>{t('execApi.whyTitle')}</span>
                </div>
                <p>
                  {t('execApi.why1')}<code>request ip</code>{t('execApi.why2')}
                  <code className="text-cyan-300 block bg-slate-950 p-1.5 rounded mt-1">
                    {testResult?.futuresStatus?.message || binanceAccount?.authError?.message || '--'}
                  </code>
                </p>
              </div>
            </div>

            {/* 4-Step Resolution Guide */}
            <div className="space-y-2">
              <h4 className="text-xs font-extrabold text-slate-300 tracking-wider">
                {t('execApi.steps')}
              </h4>
              <div className="grid grid-cols-1 gap-2 text-xs">
                <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-lg flex items-start space-x-3">
                  <div className="w-5 h-5 rounded-full bg-cyan-950 border border-cyan-700 text-cyan-400 flex items-center justify-center font-bold text-xs flex-shrink-0 mt-0.5">
                    1
                  </div>
                  <div>
                    <div className="font-bold text-slate-200">{t('execApi.s1Title')}</div>
                    <div className="text-slate-400 text-[11px] mt-0.5">
                      {t('execApi.s1a')}<strong>Binance API Management</strong>{t('execApi.s1b')}
                    </div>
                  </div>
                </div>

                <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-lg flex items-start space-x-3">
                  <div className="w-5 h-5 rounded-full bg-cyan-950 border border-cyan-700 text-cyan-400 flex items-center justify-center font-bold text-xs flex-shrink-0 mt-0.5">
                    2
                  </div>
                  <div>
                    <div className="font-bold text-slate-200">{t('execApi.s2Title')}</div>
                    <div className="text-slate-400 text-[11px] mt-0.5">
                      {t('execApi.s2a')}<strong>{binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || '--'}</strong>{t('execApi.s2b')}
                    </div>
                  </div>
                </div>

                <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-lg flex items-start space-x-3">
                  <div className="w-5 h-5 rounded-full bg-cyan-950 border border-cyan-700 text-cyan-400 flex items-center justify-center font-bold text-xs flex-shrink-0 mt-0.5">
                    3
                  </div>
                  <div>
                    <div className="font-bold text-slate-200">{t('execApi.s3Title')}</div>
                    <div className="text-slate-400 text-[11px] mt-0.5">
                      {t('execApi.s3')}
                    </div>
                  </div>
                </div>

                <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-lg flex items-start space-x-3">
                  <div className="w-5 h-5 rounded-full bg-cyan-950 border border-cyan-700 text-cyan-400 flex items-center justify-center font-bold text-xs flex-shrink-0 mt-0.5">
                    4
                  </div>
                  <div>
                    <div className="font-bold text-slate-200">{t('execApi.s4Title')}</div>
                    <div className="text-slate-400 text-[11px] mt-0.5">
                      {t('execApi.s4')}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Test Connection Suite */}
            <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-300">{t('execApi.probeTitle')}</span>
                <button
                  type="button"
                  onClick={async () => {
                    setIsTestingConn(true);
                    try {
                      const res = await apiFetch('/api/binance/test-connection');
                      const data = await res.json();
                      setTestResult(data);
                      await syncBinanceAccount();
                    } catch (e: any) {
                      setTestResult({ diagnosis: t('execApi.testError', { error: e.message }) });
                    } finally {
                      setIsTestingConn(false);
                    }
                  }}
                  disabled={isTestingConn}
                  className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 text-xs font-bold flex items-center space-x-1.5 transition-all shadow-sm"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isTestingConn ? 'animate-spin' : ''}`} />
                  <span>{isTestingConn ? t('execApi.testing') : t('execApi.test')}</span>
                </button>
              </div>

              {testResult && (
                <div className="space-y-2 text-xs pt-1 border-t border-slate-800/80">
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="p-2 rounded bg-slate-900 border border-slate-800">
                      <div className="text-[11px] text-slate-400">{t('execApi.ping')}</div>
                      <div className="font-bold text-emerald-400 mt-0.5">
                        {testResult.ping ? t('execApi.pingOk', { ms: testResult.pingLatencyMs ?? '--' }) : testResult.ping === false ? t('execApi.timeout') : '--'}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-slate-900 border border-slate-800">
                      <div className="text-[11px] text-slate-400">{t('execApi.spot')}</div>
                      <div className={`font-bold mt-0.5 ${testResult.spotStatus?.ok ? 'text-emerald-400' : testResult.spotStatus?.probed === false ? 'text-slate-400' : 'text-amber-400'}`}>
                        {testResult.spotStatus?.ok
                          ? 'OK'
                          : testResult.spotStatus?.probed === false || !testResult.spotStatus
                          ? t('execApi.notProbed')
                          : t('execApi.rejected', {
                              code: testResult.spotStatus?.code != null ? ` (${testResult.spotStatus.code})` : '',
                              message: testResult.spotStatus?.message ? `: ${testResult.spotStatus.message}` : '',
                            })}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-slate-900 border border-slate-800">
                      <div className="text-[11px] text-slate-400">{t('execApi.futures')}</div>
                      <div className={`font-bold mt-0.5 ${testResult.futuresStatus?.ok ? 'text-emerald-400' : testResult.futuresStatus?.probed === false ? 'text-slate-400' : 'text-rose-400'}`}>
                        {testResult.futuresStatus?.ok
                          ? t('execApi.futuresOk')
                          : testResult.futuresStatus?.probed === false || !testResult.futuresStatus
                          ? t('execApi.notProbed')
                          : t('execApi.rejected', {
                              code: testResult.futuresStatus?.code != null ? ` (${testResult.futuresStatus.code})` : '',
                              message: testResult.futuresStatus?.message ? `: ${testResult.futuresStatus.message}` : '',
                            })}
                      </div>
                    </div>
                  </div>

                  <div className="p-2.5 rounded bg-slate-900/80 border border-slate-800 text-[11px] text-slate-300">
                    <span className="font-bold text-cyan-300">{t('execApi.diagnosis')}</span>
                    <span>{testResult.diagnosis || testResult.detail || '--'}</span>
                  </div>
                </div>
              )}
            </div>

            {/* API Key Credentials Status Card (Server-side .env Injection) */}
            <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-300">
                  {t('execApi.credTitle')}
                </span>
                <span className={`text-[11px] font-bold px-2 py-0.5 rounded border ${
                  binanceAccount?.hasApiKey
                    ? 'bg-emerald-950/80 text-emerald-400 border-emerald-800'
                    : 'bg-amber-950/80 text-amber-400 border-amber-800'
                }`}>
                  {binanceAccount?.hasApiKey ? t('execApi.credInjected') : t('execApi.credMissing')}
                </span>
              </div>

              <div className="p-3 bg-slate-900/60 border border-slate-800/80 rounded-lg text-xs space-y-1.5 text-slate-300">
                <div className="flex justify-between items-center text-[11px]">
                  <span className="text-slate-400">{t('execApi.credMode')}</span>
                  <span className="font-mono text-cyan-300">{t('execApi.credModeValue')}</span>
                </div>
                <div className="flex justify-between items-center text-[11px]">
                  <span className="text-slate-400">{t('execApi.masked')}</span>
                  <span className="font-mono text-slate-200">{binanceAccount?.apiKeyMasked || '--'}</span>
                </div>
                <p className="text-[11px] text-slate-400 pt-1 border-t border-slate-800">
                  {t('execApi.credNote')}
                </p>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="pt-2 flex justify-end border-t border-slate-800">
              <button
                onClick={() => setShowApiConfigModal(false)}
                className="px-5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold text-slate-200 transition-colors"
              >
                {t('execApi.close')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
