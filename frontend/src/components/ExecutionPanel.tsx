import React, { useState, useEffect, useRef } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { formatUsdt, formatPercent, isNum } from '../utils/math';
import { getMaxBinanceLeverage } from '../utils/leverageBrackets';
import { backendIntentFor, sizeDraft } from '../utils/draftIntent';
import { quoteProblem } from '../utils/tickerFeed';
import { useRiskLimits } from '../hooks/useRiskLimits';
import {
  Check,
  X,
  AlertOctagon,
  Clock,
  TrendingUp,
  TrendingDown,
  RefreshCw,
  Trash2,
  Copy,
  Settings,
  Sparkles,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { opensBlocked } from '../utils/safety';
import { useI18n } from '../i18n';
import { SimBadge } from './ui/SimBadge';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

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
    <div className="space-y-6 min-w-0">
      {/* Binance live account and execution truth */}
      <ScreenHead
        title={t('execAccount.title')}
        lede={t('execAccount.subtitle')}
        badge={
          <>
            <Tag tone={binanceAccount?.authenticated ? 'up' : binanceAccount?.connected ? 'warn' : 'neutral'}>
              {binanceAccount?.authenticated
                ? t('execAccount.authenticated')
                : binanceAccount?.connected
                ? t('execAccount.authRequired')
                : t('execAccount.unconfigured')}
            </Tag>
            <Tag tone={environment === 'mainnet' ? 'down' : 'neutral'}>
              {t('execAccount.env')}
              <strong className="font-semibold">{environment}</strong>
            </Tag>
            {binanceAccount?.authenticated && (
              <Tag>{binanceAccount.positionMode === 'HEDGE' ? t('execAccount.hedge') : t('execAccount.oneWay')}</Tag>
            )}
          </>
        }
        actions={
          <>
            <button
              onClick={() => setShowApiConfigModal(true)}
              className="sf-btn sf-btn-secondary"
              title={t('execAccount.apiTitle')}
            >
              <Settings className="w-4 h-4" aria-hidden="true" />
              <span>{t('execAccount.api')}</span>
            </button>
            <button
              onClick={handleManualSync}
              disabled={isSyncingBinance}
              className="sf-btn sf-btn-secondary"
            >
              <RefreshCw className={`w-4 h-4 ${isSyncingBinance ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{isSyncingBinance ? t('execAccount.syncing') : t('execAccount.sync')}</span>
            </button>
            {environment !== 'mainnet' && positions.length > 0 && (
              <button
                onClick={clearSimulatedPositions}
                className="sf-btn sf-btn-danger"
                title={t('execAccount.clearTitle')}
              >
                <Trash2 className="w-4 h-4" aria-hidden="true" />
                <span>{t('execAccount.clear')}</span>
              </button>
            )}
          </>
        }
      >
        {/* Sync toast feedback */}
        {syncToast && (
          <div
            role={syncToast.type === 'error' ? 'alert' : 'status'}
            className="sf-notice justify-between items-center"
            data-tone={syncToast.type === 'success' ? 'up' : syncToast.type === 'error' ? 'down' : undefined}
          >
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
              {syncToast.type === 'success' ? (
                <Check className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              ) : syncToast.type === 'error' ? (
                <AlertOctagon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              ) : (
                <Clock className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              )}
              <span className="leading-snug min-w-0 break-words">{syncToast.message}</span>
              {syncToast.sim && <SimBadge />}
            </div>
            <button
              onClick={() => setSyncToast(null)}
              title={t('execAccount.toast.dismiss')}
              aria-label={t('execAccount.toast.dismiss')}
              className="sf-btn sf-btn-quiet sf-btn-sm flex-shrink-0"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        )}

        {/* Real account figures */}
        <Readout label={t('execAccount.title')}>
          <ReadoutItem
            lead
            tone={binanceAccount?.authenticated ? undefined : 'sim'}
            label={
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>{t('execAccount.stat.equity')}</span>
                {!binanceAccount?.authenticated && <SimBadge />}
                {!binanceAccount?.authenticated && (
                  <button
                    type="button"
                    onClick={() => setIsEditingEquity(!isEditingEquity)}
                    className="text-[13px] text-tide hover:underline"
                  >
                    {isEditingEquity ? t('execAccount.stat.cancel') : t('execAccount.stat.setCapital')}
                  </button>
                )}
              </span>
            }
            value={
              isEditingEquity ? (
                <span className="flex flex-wrap items-center gap-2">
                  <input
                    type="number"
                    value={equityInput}
                    onChange={e => setEquityInput(e.target.value)}
                    className="sf-field w-32"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const val = parseFloat(equityInput);
                      if (Number.isFinite(val) && val > 0) setUserAccountEquity(val);
                      setIsEditingEquity(false);
                    }}
                    className="sf-btn sf-btn-action sf-btn-sm"
                  >
                    {t('execAccount.stat.save')}
                  </button>
                </span>
              ) : binanceAccount?.authenticated ? (
                formatUsdt(binanceAccount.totalWalletBalance)
              ) : (
                formatUsdt(userAccountEquity)
              )
            }
            note={
              binanceAccount?.authenticated ? (
                t('execAccount.stat.liveFromBinance')
              ) : (
                <span className="text-sim">
                  {userAccountEquity === null ? t('execAccount.stat.capitalUnset') : t('execAccount.stat.simulatedCapital')}
                </span>
              )
            }
          />
          <ReadoutItem
            label={t('execAccount.stat.available')}
            value={binanceAccount?.authenticated ? formatUsdt(binanceAccount.availableBalance) : '--'}
            note={binanceAccount?.authenticated ? t('execAccount.stat.ready') : t('execAccount.stat.notAuthed')}
          />
          <ReadoutItem
            label={t('execAccount.stat.positions')}
            value={t('execAccount.stat.open', { n: binanceAccount?.authenticated ? binanceAccount.positions.length : 0 })}
            note={binanceAccount?.authenticated ? t('execAccount.stat.netCount') : t('execAccount.stat.notAuthed')}
          />
          <ReadoutItem
            label={t('execAccount.stat.permission')}
            tone={binanceAccount?.authenticated ? 'up' : 'warn'}
            value={binanceAccount?.authenticated ? t('execAccount.stat.readOnly') : t('execAccount.stat.setupRequired')}
            note={t('execAccount.stat.frontendReadOnly')}
          />
        </Readout>

        {/* Diagnostic banner when Binance auth failed (for example -2015) */}
        {!binanceAccount?.authenticated && (
          <div className="sf-notice flex-col gap-3" data-tone="warn">
            <div className="flex flex-wrap items-center justify-between gap-2 w-full">
              <div className="flex items-center gap-2 font-semibold min-w-0">
                <AlertOctagon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                <span className="min-w-0 break-words">
                  {t('execAccount.diag.title', {
                    code: binanceAccount?.authError?.code != null ? t('execAccount.diag.error', { code: binanceAccount.authError.code }) : t('execAccount.diag.unauthed'),
                    message: binanceAccount?.authError?.message || binanceAccount?.reason || '--',
                  })}
                </span>
              </div>
              <button
                onClick={() => setShowApiConfigModal(true)}
                className="sf-btn sf-btn-secondary sf-btn-sm"
              >
                <span>{t('execAccount.diag.guide')}</span>
              </button>
            </div>

            <div className="w-full border-t border-warn-border pt-3 space-y-3 text-ink-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-warn font-semibold">{t('execAccount.diag.ipLabel')}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-code text-sm font-semibold text-ink select-all break-all">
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
                    className="sf-btn sf-btn-secondary sf-btn-sm"
                  >
                    {copiedIp ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                    <span>{copiedIp ? t('execAccount.diag.copied') : t('execAccount.diag.copy')}</span>
                  </button>
                </div>
              </div>

              <p className="text-[13px] leading-relaxed">
                <strong className="text-ink">{t('execAccount.diag.tipTitle')}</strong>
                {binanceAccount?.authError?.diagnosticHelp ||
                  t('execAccount.diag.tip')}
              </p>

              <ul className="text-[13px] text-ink-2 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-warn-border pt-3">
                <li className="flex items-center gap-1">
                  <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step1', { ip: binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || '--' })}
                </li>
                <li className="flex items-center gap-1">
                  <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step2')}
                </li>
                <li className="flex items-center gap-1">
                  <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> {t('execAccount.diag.step3')}
                </li>
              </ul>
            </div>
          </div>
        )}

        {/* Live-chain risk limits: one ruled line under the account readout */}
        <section className="space-y-3" aria-label={t('execDesk.sizing.title')}>
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h4 className="sf-subhead">{t('execDesk.sizing.title')}</h4>
            <span className="font-code text-[13px] text-ink-4 break-all">{riskLimits.configFile ?? '--'}</span>
          </div>
          {limits ? (
            <p className="text-[13px] text-ink-3">{t('execDesk.sizing.desc')}</p>
          ) : (
            <p className="sf-notice" data-tone="warn">
              {t('execDesk.sizing.unavailable', { error: riskLimits.error ?? '--' })}
            </p>
          )}
          <dl className="grid grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-3 m-0">
            <div className="min-w-0">
              <dt className="text-[13px] text-ink-4">{t('execDesk.sizing.maxPos')}</dt>
              <dd className="m-0 font-semibold text-ink tabular-nums break-words">
                {limits ? t('execDesk.sizing.maxPosValue', { pct: (limits.maxPositionPct * 100).toFixed(1) }) : '--'}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-[13px] text-ink-4">{t('execDesk.sizing.notionalCap')}</dt>
              <dd className="m-0 font-semibold text-ink tabular-nums break-words">
                {limits?.maxNotionalHardCapUsdt != null ? `${formatUsdt(limits.maxNotionalHardCapUsdt, 0)} USDT` : '--'}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-[13px] text-ink-4">{t('execDesk.sizing.maxLev')}</dt>
              <dd className="m-0 font-semibold text-ink tabular-nums">{limits ? `${limits.maxLeverage}x` : '--'}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-[13px] text-ink-4">{t('execDesk.sizing.active')}</dt>
              <dd className="m-0 font-semibold text-ink tabular-nums">
                {limits ? t('execDesk.sizing.activeValue', { n: positions.length, max: limits.maxOpenPositions }) : positions.length}
              </dd>
            </div>
          </dl>
        </section>

        {/* Block alert: halted, no equity, or the desk's reason for refusing the last draft */}
        {(blockMessage || (draftRefused && lastDraftBlock)) && (
          <div className="sf-notice items-center justify-between" data-tone="down">
            <div className="flex items-center gap-2 min-w-0">
              <AlertOctagon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
              <span className="min-w-0 break-words">{blockMessage ?? lastDraftBlock}</span>
            </div>
            {positions.length > 0 && environment !== 'mainnet' && (
              <button
                onClick={clearSimulatedPositions}
                className="sf-btn sf-btn-secondary sf-btn-sm flex-shrink-0"
              >
                {t('execDesk.clearNow')}
              </button>
            )}
          </div>
        )}
      </ScreenHead>

      {/* Pending human approval (anchor ref) */}
      <div ref={hitlRef}>
        {pendingIntent && (
          <Panel
            className="ring-1 ring-warn-border"
            title={t('execDesk.hitl.title')}
            meta={pendingIntent.environment === 'mainnet' ? mainnetExternalOnly : t('execDesk.hitl.simNote')}
            actions={
              <div className="flex items-center gap-2 text-xs tabular-nums">
                <Clock className="w-4 h-4 text-warn" aria-hidden="true" />
                <span className="text-ink-3">{t('execDesk.hitl.timeout')}</span>
                <span className="text-warn font-semibold">
                  {Math.floor(countdownSeconds / 60)}:
                  {(countdownSeconds % 60).toString().padStart(2, '0')}
                </span>
              </div>
            }
          >
            <div className="space-y-4">
              {/* Intent details */}
              <Readout label={t('execDesk.hitl.title')}>
                <ReadoutItem
                  label={t('execDesk.hitl.target')}
                  value={
                    <span className="flex flex-wrap items-baseline gap-x-1.5">
                      <span className={pendingIntent.direction === 'BUY' ? 'text-up' : 'text-down'}>
                        {pendingIntent.direction}
                      </span>
                      <span>{pendingIntent.symbol}</span>
                    </span>
                  }
                />
                <ReadoutItem
                  label={t('execDesk.hitl.notional')}
                  value={formatUsdt(pendingIntent.positionSizeUsdt)}
                  note={
                    <>
                      <span className="block">
                        {t('execDesk.hitl.margin', {
                          margin: formatUsdt(pendingIntent.marginUsdt ?? pendingIntent.positionSizeUsdt / pendingIntent.leverage),
                          pct: (pendingIntent.positionSizePct * 100).toFixed(1),
                        })}
                      </span>
                      {isNum(pendingIntent.coinQuantity) && (
                        <span className="block text-up font-semibold">
                          ≈ {pendingIntent.coinQuantity} {pendingIntent.symbol.split('/')[0]}
                        </span>
                      )}
                    </>
                  }
                />
                <ReadoutItem
                  label={t('execDesk.hitl.leverage')}
                  value={t('execDesk.hitl.isolated', { n: pendingIntent.leverage })}
                />
                <ReadoutItem
                  label={t('execDesk.hitl.sl')}
                  tone="down"
                  value={formatUsdt(pendingIntent.stopLossPrice)}
                />
                <ReadoutItem
                  label={t('execDesk.hitl.tp')}
                  tone="up"
                  value={formatUsdt(pendingIntent.takeProfitPrice)}
                />
              </Readout>

              {/* Policy gates verification checklist */}
              <div className="border-t border-line pt-4 space-y-1.5 text-xs">
                <h4 className="sf-subhead mb-2">{t('execDesk.hitl.precheck')}</h4>
                <div className="text-ink-2 flex flex-wrap gap-x-3 gap-y-0.5">
                  <span>{t(pendingIntent.origin === 'backend_intent' ? 'execDesk.hitl.originBackend' : 'execDesk.hitl.originManual')}</span>
                  <span>{t(pendingIntent.venueFiltersApplied ? 'execDesk.hitl.filtersApplied' : 'execDesk.hitl.filtersMissing')}</span>
                </div>
                <div className="text-ink-2">
                  {t('execDesk.hitl.marginPct', { pct: (pendingIntent.positionSizePct * 100).toFixed(1) })}
                </div>
                {limitRows(pendingIntent).map(row => (
                  <div key={row.text} className={`flex items-center gap-2 ${row.ok ? 'text-ink-2' : 'text-warn'}`}>
                    {row.ok ? <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" /> : <AlertOctagon className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />}
                    <span>
                      {row.text}
                      {!row.ok && t('execDesk.hitl.liveWouldRefuse')}
                    </span>
                  </div>
                ))}
                {!limits && <div className="text-ink-3">{t('execDesk.hitl.limitsUnavailable')}</div>}
                <div className="flex items-center gap-2 text-ink-2">
                  <Check className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />
                  <span>
                    {t('execDesk.hitl.env')}
                    <strong className={`underline ${pendingIntent.environment === 'mainnet' ? 'text-down' : ''}`}>{pendingIntent.environment}</strong>
                    {pendingIntent.environment === 'mainnet' && t('execDesk.hitl.noMainnet')}
                  </span>
                </div>
              </div>

              {/* Rejection / execution error notice */}
              {pendingIntent.executionError && (
                <div className="sf-notice flex-col" data-tone="down" role="alert">
                  <div className="flex items-center gap-2 font-semibold">
                    <AlertOctagon className="w-4 h-4 shrink-0" aria-hidden="true" />
                    <span>{t('execDesk.hitl.rejected')}</span>
                  </div>
                  <div className="font-code text-[13px] leading-relaxed break-all text-ink">
                    {pendingIntent.executionError}
                  </div>
                </div>
              )}

              {/* Action buttons */}
              <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
                <button
                  onClick={() => rejectIntent(pendingIntent.intentId)}
                  className="sf-btn sf-btn-secondary"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                  <span>{t('execDesk.hitl.reject')}</span>
                </button>
                {pendingIntent.environment === 'mainnet' ? (
                  <div className="sf-notice max-w-md" data-tone="warn">
                    {mainnetExternalOnly}
                  </div>
                ) : (
                  <button
                    onClick={handleApprove}
                    disabled={isApproving}
                    className="sf-btn sf-btn-action"
                  >
                    <Check className="w-4 h-4" aria-hidden="true" />
                    <span>
                      {isApproving ? t('execDesk.hitl.matching') : t('execDesk.hitl.approve')}
                    </span>
                  </button>
                )}
              </div>
            </div>
          </Panel>
        )}
      </div>

      {/* Main execution two-column: order formulation and OMS tables */}
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-6">
        {/* Left column: trade intent formulator */}
        <Panel
          className="min-w-0"
          title={t('execDesk.form.title')}
          badge={<Tag>{selectedSymbol}</Tag>}
        >
          <div className="space-y-4">
            {/* Direction toggle */}
            <div>
              <span className="sf-label">{t('execDesk.form.direction')}</span>
              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={() => setDirection('BUY')}
                  aria-pressed={direction === 'BUY'}
                  className={`sf-btn ${
                    direction === 'BUY'
                      ? 'bg-up-soft text-up border-up-border font-semibold'
                      : 'sf-btn-secondary'
                  }`}
                >
                  <TrendingUp className="w-4 h-4" aria-hidden="true" />
                  <span>{t('execDesk.form.buy')}</span>
                </button>
                <button
                  onClick={() => setDirection('SELL')}
                  aria-pressed={direction === 'SELL'}
                  className={`sf-btn ${
                    direction === 'SELL'
                      ? 'bg-down-soft text-down border-down-border font-semibold'
                      : 'sf-btn-secondary'
                  }`}
                >
                  <TrendingDown className="w-4 h-4" aria-hidden="true" />
                  <span>{t('execDesk.form.sell')}</span>
                </button>
              </div>
            </div>

            {/* Isolated leverage: slider, number input and the venue limits */}
            <div className="border-t border-line pt-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="sf-label !mb-0">{t('execDesk.form.leverage')}</span>
                  <Tag>
                    {venueMaxLeverage !== null
                      ? t('execDesk.form.maxLev', { n: venueMaxLeverage, symbol: selectedSymbol })
                      : t('execDesk.form.maxLevUnknown', { symbol: selectedSymbol, n: maxLeverage })}
                  </Tag>
                </div>

                {/* Numeric input with stepper */}
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setSelectedLeverage(Math.max(1, selectedLeverage - 1))}
                    className="sf-btn sf-btn-secondary sf-btn-sm w-8 !px-0"
                    title={t('execDesk.form.dec')}
                    aria-label={t('execDesk.form.dec')}
                  >
                    -
                  </button>
                  <div className="flex items-center gap-1">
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
                      className="sf-field w-16 text-center font-semibold tabular-nums"
                      placeholder={t('execDesk.form.levPlaceholder')}
                    />
                    <span className="text-xs font-semibold text-ink-3">x</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      const next = Math.min(maxLeverage, selectedLeverage + 1);
                      setSelectedLeverage(next);
                      setLeverageInputStr(next.toString());
                    }}
                    className="sf-btn sf-btn-secondary sf-btn-sm w-8 !px-0"
                    title={t('execDesk.form.inc')}
                    aria-label={t('execDesk.form.inc')}
                  >
                    +
                  </button>
                </div>
              </div>

              {/* Slider from 1x to maxLeverage */}
              <div className="space-y-1">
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
                  className="w-full cursor-pointer accent-tide"
                />
                <div className="flex justify-between text-[13px] text-ink-4 tabular-nums">
                  <span>1x</span>
                  <span className="font-semibold text-ink-3">{t('execDesk.form.max', { n: maxLeverage })}</span>
                </div>
              </div>

              {/* Quick presets up to the slider maximum */}
              <div className="sf-seg">
                {[1, 2, 3, 5, 10, 20, maxLeverage]
                  .filter((v, i, a) => v <= maxLeverage && a.indexOf(v) === i)
                  .map(lev => (
                    <button
                      key={lev}
                      type="button"
                      aria-pressed={selectedLeverage === lev}
                      onClick={() => {
                        setSelectedLeverage(lev);
                        setLeverageInputStr(lev.toString());
                      }}
                    >
                      {lev === maxLeverage ? (
                        t('execDesk.form.max', { n: lev })
                      ) : (
                        `${lev}x`
                      )}
                    </button>
                  ))}
              </div>

              {/* Decision council recommended leverage (a model suggestion) */}
              {councilConsensus?.recommendedLeverage && (
                <div className="sf-notice items-center justify-between" data-tone="sim">
                  <div className="flex items-start gap-2 min-w-0">
                    <Sparkles className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                    <div className="min-w-0">
                      <span>{t('execBook.recLev')}<strong>{councilConsensus.recommendedLeverage}x</strong></span>
                      <span className="text-[13px] text-ink-3 block break-words">{councilConsensus.recommendedLeverageRationale}</span>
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
                    className="sf-btn sf-btn-secondary sf-btn-sm flex-shrink-0"
                  >
                    {t('execBook.applyRec')}
                  </button>
                </div>
              )}

              {/* Above the live chain's leverage limit: the paper account still fills, the live chain would refuse */}
              {limits && selectedLeverage > limits.maxLeverage && (
                <div className="sf-notice items-center justify-between flex-wrap" data-tone="warn">
                  <span className="text-[13px]">{t('execBook.riskNote', { max: limits.maxLeverage })}</span>
                  {selectedLeverage >= 20 && (
                    <span className="text-down font-semibold text-[13px]">
                      {t('execBook.liqBuffer', { pct: (100 / selectedLeverage).toFixed(1) })}
                    </span>
                  )}
                </div>
              )}
            </div>

            {/* Allocation slider with true USDT capital sizing */}
            <div className="border-t border-line pt-4 space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <span className="sf-label !mb-0">{t('execBook.sizing.title')}</span>
                <span className="text-ink font-semibold tabular-nums">
                  {(allocationPct * 100).toFixed(1)}% ({formatUsdt(marginRequired)})
                </span>
              </div>

              {/* Quick sizing presets: 1%, 5%, 10%, 25%, 50%, 100% */}
              <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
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
                      aria-pressed={isSelected}
                      onClick={() => setAllocationPct(pct)}
                      className={`min-w-0 px-1.5 py-1.5 rounded-md text-center border transition-colors ${
                        isSelected
                          ? 'bg-tide-soft border-tide-border text-tide'
                          : 'bg-surface border-line text-ink-2 hover:bg-hover'
                      }`}
                    >
                      <div className="font-semibold text-xs">{label}</div>
                      <div className="text-[12px] text-ink-4 tabular-nums truncate">{formatUsdt(margin)}</div>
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
                className="w-full cursor-pointer accent-tide"
              />
              <div className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-[13px] text-ink-4 tabular-nums">
                <span>1% ({formatUsdt(marginAt(0.01))})</span>
                <span>25% ({formatUsdt(marginAt(0.25))})</span>
                <span>50% ({formatUsdt(marginAt(0.5))})</span>
                <span className="font-semibold text-ink-3">{t('execBook.sizing.all', { amount: formatUsdt(effectiveEquity) })}</span>
              </div>
            </div>

            {/* Three-step capital calculation */}
            <div className="border-t border-line pt-4 space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <h4 className="sf-subhead">{t('execBook.sizing.tierTitle')}</h4>
                <span className="text-[13px] text-ink-3">{t('execBook.sizing.symbol', { symbol: selectedSymbol })}</span>
              </div>
              <div className="grid grid-cols-3 divide-x divide-line">
                <div className="min-w-0 pr-2 sm:pr-3">
                  <div className="text-[13px] text-ink-4">{t('execBook.sizing.margin')}</div>
                  <div className="font-semibold text-ink text-sm mt-0.5 tabular-nums break-words">
                    {formatUsdt(marginRequired)}
                  </div>
                  <div className="text-[13px] text-ink-3">{(allocationPct * 100).toFixed(0)}% USDT</div>
                </div>
                <div className="min-w-0 px-2 sm:px-3">
                  <div className="text-[13px] text-ink-4">{t('execBook.sizing.notional')}</div>
                  <div className="font-semibold text-ink text-sm mt-0.5 tabular-nums break-words">
                    {formatUsdt(previewNotional)}
                  </div>
                  <div className="text-[13px] text-ink-3">{t('execBook.sizing.levMult', { n: selectedLeverage })}</div>
                </div>
                <div className="min-w-0 pl-2 sm:pl-3">
                  <div className="text-[13px] text-ink-4">{t('execBook.sizing.qty')}</div>
                  <div className="font-semibold text-ink text-sm mt-0.5 tabular-nums break-words">
                    {coinQty !== null ? coinQty : '--'}
                  </div>
                  <div className="text-[13px] text-ink-3">{selectedSymbol.split('/')[0]}</div>
                </div>
              </div>
              <div className="text-[13px] text-ink-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <span>{t('execBook.sizing.base')}<strong className="text-ink">{formatUsdt(effectiveEquity)} USDT</strong></span>
                <span>{t('execBook.sizing.mark')}<strong className="text-ink">{formatUsdt(markPrice)}</strong></span>
              </div>
            </div>

            {/* Calculated sizing and risk summary */}
            <dl className="sf-kv border-t border-line pt-4 text-xs">
              <dt>{t('execBook.summary.mark')}</dt>
              <dd>
                {formatUsdt(markPrice)}
                {(markProblem === 'STALE' || markProblem === 'FEED_ERROR') && (
                  <span className="ml-1.5 text-warn">{t('execBook.summary.stale')}</span>
                )}
              </dd>
              <dt>{t('execBook.summary.notional')}</dt>
              <dd className="font-semibold">{formatUsdt(previewNotional)} USDT</dd>
              <dt>{t('execBook.summary.margin')}</dt>
              <dd>{formatUsdt(marginRequired)} USDT</dd>
              <dt>{t('execBook.summary.qty')}</dt>
              <dd>
                {coinQty !== null ? coinQty : '--'} {selectedSymbol.split('/')[0]}
              </dd>
              <dt>{t('execBook.summary.sltp')}</dt>
              <dd className="text-ink-3 !font-normal">{t('execBook.summary.sltpNone')}</dd>
            </dl>

            {/* Submit button: the screen's one primary action */}
            <button
              onClick={handleCreateIntent}
              disabled={draftDisabledReason !== null}
              className="sf-btn sf-btn-primary w-full !whitespace-normal py-2.5 text-center"
            >
              <span>{draftDisabledReason ?? t('execBook.submit.draft', { side: direction })}</span>
            </button>
          </div>
        </Panel>

        {/* Right column: positions and fills (Binance read-only on mainnet; backend paper account otherwise) */}
        <div className="min-w-0 space-y-6">
          {/* Active positions table */}
          <Panel
            id="oms-truth-active-positions"
            className={`scroll-mt-24 ${environment === 'mainnet' ? '' : 'border-sim-border'}`}
            title={`${environment === 'mainnet' ? t('execBook.pos.titleMainnet') : t('execBook.pos.titleSim')} (${positions.length})`}
            badge={environment !== 'mainnet' ? <SimBadge /> : undefined}
            actions={
              <div className="flex flex-wrap items-center gap-x-3 text-[13px]">
                <span className="text-ink-3">{t('execBook.pos.env')}<strong className="text-ink font-semibold">{environment}</strong></span>
                {environment !== 'mainnet' && positions.length > 0 && (
                  <button
                    onClick={clearSimulatedPositions}
                    className="sf-btn sf-btn-quiet sf-btn-sm text-down"
                  >
                    {t('execBook.pos.clear')}
                  </button>
                )}
              </div>
            }
          >
            {positions.length === 0 ? (
              <div className="sf-empty space-y-1">
                <div className="font-semibold text-ink-2">
                  {environment === 'mainnet'
                    ? binanceAccount?.authenticated
                      ? t('execBook.pos.emptyMainnet')
                      : t('execBook.pos.unauthed')
                    : t('execBook.pos.emptySim')}
                </div>
                <div className="text-[13px] text-ink-3">
                  {environment === 'mainnet'
                    ? binanceAccount?.authenticated
                      ? t('execBook.pos.verified')
                      : '--'
                    : t('execBook.pos.hint')}
                </div>
              </div>
            ) : (
              <div className="sf-table-scroll">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('execBook.pos.col.symbol')}</th>
                      <th>{t('execBook.pos.col.side')}</th>
                      <th className="num">{t('execBook.pos.col.entry')}</th>
                      <th className="num">{t('execBook.pos.col.mark')}</th>
                      <th className="num">{t('execBook.pos.col.size')}</th>
                      <th className="num">{t('execBook.pos.col.pnl')}</th>
                      <th>{t('execBook.pos.col.sltp')}</th>
                      <th className="num">{t('execBook.pos.col.action')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {positions.map(pos => {
                      const pnlTone = !isNum(pos.unrealizedPnlUsdt) ? 'text-ink-3' : pos.unrealizedPnlUsdt >= 0 ? 'text-up' : 'text-down';
                      return (
                        <tr key={pos.id}>
                          <td className="font-semibold text-ink">{pos.symbol}</td>
                          <td>
                            <Tag tone={pos.side === 'LONG' ? 'up' : 'down'}>
                              {pos.side} {isNum(pos.leverage) ? `${pos.leverage}x` : '--'}
                            </Tag>
                          </td>
                          <td className="num">{formatUsdt(pos.entryPrice)}</td>
                          <td className="num text-ink">{formatUsdt(pos.currentPrice)}</td>
                          <td className="num">{formatUsdt(pos.sizeUsdt)}</td>
                          <td className="num">
                            <div className={`font-semibold ${pnlTone}`}>
                              {formatUsdt(pos.unrealizedPnlUsdt)} ({formatPercent(pos.unrealizedPnlPct)})
                            </div>
                          </td>
                          <td className="text-[13px] text-ink-3 whitespace-nowrap">
                            <div>{t('execBook.pos.sl', { price: formatUsdt(pos.stopLoss) })}</div>
                            <div>{t('execBook.pos.tp', { price: formatUsdt(pos.takeProfit) })}</div>
                          </td>
                          <td className="num">
                            <button
                              onClick={() => closePosition(pos.id)}
                              title={environment === 'mainnet' ? mainnetExternalOnly : t('execBook.pos.closeSimTitle')}
                              className="sf-btn sf-btn-secondary sf-btn-sm"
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
          </Panel>

          {/* Order fills history */}
          <Panel
            title={t('execBook.fills.title', { n: recentFills.length })}
            badge={<SimBadge />}
            meta={t('execBook.fills.ledger')}
          >
            {recentFills.length === 0 ? (
              <div className="sf-empty">{t('execBook.fills.empty')}</div>
            ) : (
              <div className="sf-table-scroll">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('execBook.fills.col.time')}</th>
                      <th>{t('execBook.fills.col.sideSymbol')}</th>
                      <th className="num">{t('execBook.fills.col.price')}</th>
                      <th className="num">{t('execBook.fills.col.notional')}</th>
                      <th className="num">{t('execBook.fills.col.fee')}</th>
                      <th>{t('execBook.fills.col.env')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentFills.map(f => (
                      <tr key={f.fillId}>
                        <td className="text-ink-3 whitespace-nowrap">
                          {formatTime(f.timestamp)}
                        </td>
                        <td>
                          <span
                            className={f.side === 'BUY' ? 'text-up font-semibold' : 'text-down font-semibold'}
                          >
                            {f.side} {f.symbol}
                          </span>
                        </td>
                        <td className="num text-ink">{formatUsdt(f.fillPrice)}</td>
                        <td className="num">{formatUsdt(f.filledNotional)}</td>
                        <td className="num text-ink-3">{formatUsdt(f.feeUsdt, 3)}</td>
                        <td className="text-ink-3">{f.environment}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>
      </div>

      {/* Binance connection and IP diagnostic modal */}
      {showApiConfigModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-scrim backdrop-blur-[2px]">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="exec-api-title"
            className="sf-panel max-w-2xl w-full max-h-[90vh] overflow-y-auto min-w-0"
          >
            {/* Modal header */}
            <div className="sf-panel-head">
              <div className="min-w-0">
                <h3 id="exec-api-title">{t('execApi.title')}</h3>
                <p className="sf-panel-meta">{t('execApi.subtitle')}</p>
              </div>
              <div className="sf-panel-actions">
                <button
                  onClick={() => setShowApiConfigModal(false)}
                  title={t('execApi.close')}
                  aria-label={t('execApi.close')}
                  className="sf-btn sf-btn-quiet sf-btn-sm"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>
            </div>

            <div className="space-y-5">
              {/* Core diagnostic status */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs text-ink-3 font-semibold">{t('execApi.egress')}</span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-code text-base font-semibold text-ink select-all break-all">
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
                      className="sf-btn sf-btn-action sf-btn-sm"
                    >
                      {copiedIp ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                      <span>{copiedIp ? t('execApi.copied') : t('execApi.copy')}</span>
                    </button>
                  </div>
                </div>

                <div className="sf-notice flex-col gap-1" data-tone="warn">
                  <div className="font-semibold flex items-center gap-1.5">
                    <AlertOctagon className="w-4 h-4" aria-hidden="true" />
                    <span>{t('execApi.whyTitle')}</span>
                  </div>
                  <p className="text-ink-2">
                    {t('execApi.why1')}<code className="font-code">request ip</code>{t('execApi.why2')}
                    <code className="font-code text-ink block break-all mt-1">
                      {testResult?.futuresStatus?.message || binanceAccount?.authError?.message || '--'}
                    </code>
                  </p>
                </div>
              </div>

              {/* 4-step resolution guide */}
              <div className="border-t border-line pt-4">
                <h4 className="sf-subhead mb-1">{t('execApi.steps')}</h4>
                <ol className="sf-rows list-none p-0 m-0 text-xs">
                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">1</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s1Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s1a')}<strong>Binance API Management</strong>{t('execApi.s1b')}
                      </div>
                    </div>
                  </li>

                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">2</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s2Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5 break-words">
                        {t('execApi.s2a')}<strong>{binanceAccount?.exactRejectedIp || binanceAccount?.outboundIp || testResult?.rejectedIp || '--'}</strong>{t('execApi.s2b')}
                      </div>
                    </div>
                  </li>

                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">3</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s3Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s3')}
                      </div>
                    </div>
                  </li>

                  <li className="flex items-start gap-3 py-3">
                    <span className="w-5 flex-shrink-0 font-semibold text-tide tabular-nums">4</span>
                    <div className="min-w-0">
                      <div className="font-semibold text-ink">{t('execApi.s4Title')}</div>
                      <div className="text-ink-3 text-[13px] mt-0.5">
                        {t('execApi.s4')}
                      </div>
                    </div>
                  </li>
                </ol>
              </div>

              {/* Test connection suite */}
              <div className="border-t border-line pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="sf-subhead">{t('execApi.probeTitle')}</h4>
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
                    className="sf-btn sf-btn-action sf-btn-sm"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isTestingConn ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
                    <span>{isTestingConn ? t('execApi.testing') : t('execApi.test')}</span>
                  </button>
                </div>

                {testResult && (
                  <div className="space-y-3 text-xs">
                    <div className="grid grid-cols-3 divide-x divide-line">
                      <div className="min-w-0 pr-2 sm:pr-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.ping')}</div>
                        <div className="font-semibold text-up mt-0.5 break-words">
                          {testResult.ping ? t('execApi.pingOk', { ms: testResult.pingLatencyMs ?? '--' }) : testResult.ping === false ? t('execApi.timeout') : '--'}
                        </div>
                      </div>
                      <div className="min-w-0 px-2 sm:px-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.spot')}</div>
                        <div className={`font-semibold mt-0.5 break-words ${testResult.spotStatus?.ok ? 'text-up' : testResult.spotStatus?.probed === false ? 'text-ink-3' : 'text-warn'}`}>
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
                      <div className="min-w-0 pl-2 sm:pl-3">
                        <div className="text-[13px] text-ink-4">{t('execApi.futures')}</div>
                        <div className={`font-semibold mt-0.5 break-words ${testResult.futuresStatus?.ok ? 'text-up' : testResult.futuresStatus?.probed === false ? 'text-ink-3' : 'text-down'}`}>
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

                    <div className="border-t border-line pt-3 text-[13px] text-ink-2 break-words">
                      <span className="font-semibold text-ink">{t('execApi.diagnosis')}</span>
                      <span>{testResult.diagnosis || testResult.detail || '--'}</span>
                    </div>
                  </div>
                )}
              </div>

              {/* API key credentials status (server-side .env injection) */}
              <div className="border-t border-line pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="sf-subhead">{t('execApi.credTitle')}</h4>
                  <Tag tone={binanceAccount?.hasApiKey ? 'up' : 'warn'}>
                    {binanceAccount?.hasApiKey ? t('execApi.credInjected') : t('execApi.credMissing')}
                  </Tag>
                </div>

                <dl className="sf-kv text-xs">
                  <dt>{t('execApi.credMode')}</dt>
                  <dd className="break-words">{t('execApi.credModeValue')}</dd>
                  <dt>{t('execApi.masked')}</dt>
                  <dd className="font-code break-all">{binanceAccount?.apiKeyMasked || '--'}</dd>
                </dl>
                <p className="text-[13px] text-ink-3">
                  {t('execApi.credNote')}
                </p>
              </div>

              {/* Modal footer */}
              <div className="flex justify-end border-t border-line pt-4">
                <button
                  onClick={() => setShowApiConfigModal(false)}
                  className="sf-btn sf-btn-secondary"
                >
                  {t('execApi.close')}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
