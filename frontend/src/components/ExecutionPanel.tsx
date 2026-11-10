import React, { useState, useEffect, useRef } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { formatUsdt, isNum } from '../utils/math';
import { useRiskLimits } from '../hooks/useRiskLimits';
import { Check, X, AlertOctagon, Clock, RefreshCw, Trash2, Copy, Settings } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { SimBadge } from './ui/SimBadge';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { PositionsSection } from './execution/PositionsSection';
import { IntentComposer } from './execution/IntentComposer';
import { ExecutionStreamSection } from './execution/ExecutionStreamSection';

export const ExecutionPanel: React.FC = () => {
  const {
    environment,
    pendingIntent,
    positions,
    approveIntent,
    rejectIntent,
    binanceAccount,
    syncBinanceAccount,
    clearSimulatedPositions,
    userAccountEquity,
    setUserAccountEquity,
  } = useSigForge();
  const riskLimits = useRiskLimits();
  const limits = riskLimits.limits;
  const { t, formatTime } = useI18n();
  const mainnetExternalOnly = t('safety.mainnetExternalOnly');

  const [isApproving, setIsApproving] = useState<boolean>(false);
  const [countdownSeconds, setCountdownSeconds] = useState<number>(600);
  const [isSyncingBinance, setIsSyncingBinance] = useState<boolean>(false);
  const [isEditingEquity, setIsEditingEquity] = useState<boolean>(false);
  const [equityInput, setEquityInput] = useState<string>(userAccountEquity !== null ? userAccountEquity.toString() : '');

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

  const scrollToHitl = () => {
    window.setTimeout(() => {
      const el = document.getElementById('hitl-approval-section') ?? hitlRef.current;
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 50);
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
    <div className="space-y-7 min-w-0">
      {/* Binance live account and execution truth */}
      <ScreenHead
        title={t(environment === 'mainnet' ? 'execAccount.titleMainnet' : environment === 'demo' ? 'execAccount.titleDemo' : 'execAccount.titlePaper')}
        lede={t(environment === 'mainnet' ? 'execAccount.subtitleMainnet' : environment === 'demo' ? 'execAccount.subtitleDemo' : 'execAccount.subtitlePaper')}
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
        <Readout label={t(environment === 'mainnet' ? 'execAccount.titleMainnet' : environment === 'demo' ? 'execAccount.titleDemo' : 'execAccount.titlePaper')}>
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
                environment === 'mainnet' ? t('execAccount.stat.liveFromBinance') : t('execAccount.stat.sizingBase')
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
          ) : riskLimits.error === null ? (
            <p className="text-[13px] text-ink-3">{t('execDesk.sizing.loading')}</p>
          ) : (
            <p className="sf-notice" data-tone="warn">
              {riskLimits.error === 'HTTP 404'
                ? t('execDesk.sizing.unavailableOld')
                : t('execDesk.sizing.unavailable', { error: riskLimits.error ?? '--' })}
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

      </ScreenHead>

      {/* Positions of the account this environment trades on */}
      <PositionsSection />

      {/* Compose a draft: symbol first, then side, leverage (Binance tiers) and size */}
      <IntentComposer limits={limits} onDrafted={scrollToHitl} />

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

      {/* What execution produced: order outcomes and fills from the real records */}
      <ExecutionStreamSection />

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
