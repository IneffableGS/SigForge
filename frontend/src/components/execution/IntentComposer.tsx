import React, { useEffect, useId, useState } from 'react';
import { AlertOctagon, Check, Sparkles, TrendingDown, TrendingUp } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import type { MarketSymbol } from '../../types';
import type { RiskLimits } from '../../hooks/useRiskLimits';
import { useLeverageBrackets } from '../../hooks/useLeverageBrackets';
import { backendIntentFor, sizeDraft } from '../../utils/draftIntent';
import { councilSymbolOptions } from '../../utils/councilSymbols';
import { checkLeverageAtMargin, LEVERAGE_PRESETS } from '../../utils/leverageTiers';
import { formatUsdt, isNum } from '../../utils/math';
import { opensBlocked } from '../../utils/safety';
import { paperFillBlocked } from '../../utils/approval';
import { quoteProblem } from '../../utils/tickerFeed';
import { useI18n } from '../../i18n';

const ALLOCATIONS = [0.01, 0.05, 0.1, 0.25, 0.5, 1] as const;
const COL = 'min-w-0 space-y-4';
const RULED_MD = 'md:border-l md:border-line md:pl-8';
const RULED_XL = 'xl:border-l xl:border-line xl:pl-8';

/**
 * The TradeIntent composer as one wide section of four steps laid side by side: choose the symbol, then
 * side and leverage (bounded by the symbol's own Binance tiers, read from Binance), then size, then review
 * and draft. Nothing is drafted before a symbol is chosen here, and never above the Binance tier cap.
 */
export const IntentComposer: React.FC<{ limits: RiskLimits | null; onDrafted?: () => void }> = ({ limits, onDrafted }) => {
  const {
    selectedSymbol,
    setSelectedSymbol,
    marketSnapshots,
    tickerFeed,
    availableSymbols,
    binanceAccount,
    userAccountEquity,
    selectedLeverage,
    setSelectedLeverage,
    safetyState,
    latestAnalysis,
    councilConsensus,
    generateTradeIntent,
    lastDraftBlock,
    pendingIntent,
    environment,
    paperStream,
  } = useSigForge();
  // A demo / paper draft fills on the paper account, which has no quote source since 2026-11-10.
  const paperBlocked = paperFillBlocked(environment, paperStream.quotesAvailable);
  const { t, formatTime } = useI18n();
  const pickerId = useId();

  // Nothing is preselected: the composer works only on a symbol chosen here, and a switch elsewhere voids it.
  const [picked, setPicked] = useState<MarketSymbol | null>(null);
  const symbol = picked !== null && picked === selectedSymbol ? picked : null;
  const [direction, setDirection] = useState<'BUY' | 'SELL'>('BUY');
  const [allocationPct, setAllocationPct] = useState<number>(0.05);
  const [levInput, setLevInput] = useState<string>(String(selectedLeverage));
  const [refused, setRefused] = useState(false);
  const { brackets, loading: bracketsLoading, error: bracketsError } = useLeverageBrackets(symbol);

  const options = councilSymbolOptions(null, availableSymbols).listed;

  // The Binance cap: the synced tiers' top leverage; unsynced or loading = 1x (fail closed).
  const synced = !!brackets?.synced && brackets.tiers !== null;
  const cap = synced ? (brackets!.maxLeverage as number) : 1;
  useEffect(() => setLevInput(String(selectedLeverage)), [selectedLeverage]);
  useEffect(() => {
    if (symbol && !bracketsLoading && selectedLeverage > cap) setSelectedLeverage(cap);
  }, [symbol, bracketsLoading, cap, selectedLeverage, setSelectedLeverage]);

  // Default the side to the backend execution intent's, when the analysis has one for this symbol.
  const backendSide = symbol ? backendIntentFor(latestAnalysis, symbol)?.side ?? null : null;
  useEffect(() => {
    if (backendSide) setDirection(backendSide);
  }, [backendSide]);

  const setLeverage = (v: number) => {
    const clamped = Math.min(cap, Math.max(1, Math.round(v)));
    setSelectedLeverage(clamped);
    setLevInput(String(clamped));
  };

  // Sizing: the authenticated wallet balance, else the operator-set capital, else unknown.
  const equity: number | null =
    binanceAccount?.authenticated && isNum(binanceAccount.totalWalletBalance) && binanceAccount.totalWalletBalance > 0
      ? binanceAccount.totalWalletBalance
      : userAccountEquity;
  const margin = equity !== null ? equity * allocationPct : null;
  const snap = symbol ? marketSnapshots[symbol] ?? null : null;
  const markProblem = symbol ? quoteProblem(snap, tickerFeed, Date.now()) : null;
  const mark = symbol && markProblem === null && snap ? snap.markPrice : null;
  const stepSize = symbol ? availableSymbols.find((s: any) => s?.symbol === symbol.replace('/', ''))?.stepSize : undefined;
  const preview =
    symbol && equity !== null && mark !== null
      ? sizeDraft({ direction, equity, marginPct: allocationPct, leverage: selectedLeverage, markPrice: mark, stepSize: typeof stepSize === 'string' ? stepSize : undefined })
      : null;
  const notional = preview ? preview.notionalUsdt : margin !== null ? margin * selectedLeverage : null;
  // What the rounded-down quantity actually uses; the allocation above is only the budget.
  const usedMargin = preview ? preview.marginUsdt : margin;
  // The tier check takes margin x leverage: give it the unrounded margin of the actual notional.
  const tierMargin = preview ? preview.notionalUsdt / preview.leverage : margin;
  const tier = synced && tierMargin !== null ? checkLeverageAtMargin(brackets!.tiers!, selectedLeverage, tierMargin) : null;

  const blockedReason = !symbol
    ? t('execSections.composer.pickFirst')
    : opensBlocked(safetyState)
    ? t('execBook.submit.blocked', { state: safetyState })
    : equity === null
    ? t('execBook.submit.noEquity')
    : mark === null
    ? t('execBook.submit.noMark')
    : !synced && selectedLeverage > 1
    ? t('execSections.composer.blockedUnsynced')
    : tier && !tier.ok
    ? t('execSections.composer.blockedTier')
    : null;

  const handleDraft = () => {
    setRefused(false);
    if (!symbol || blockedReason) return;
    const intent = generateTradeIntent(direction, { symbol, marginPct: allocationPct, leverage: selectedLeverage });
    if (!intent) {
      setRefused(true);
      return;
    }
    onDrafted?.();
  };

  const presets = [...LEVERAGE_PRESETS, ...(synced && !LEVERAGE_PRESETS.includes(cap as never) ? [cap] : [])].sort((a, b) => a - b);
  const fmtNum = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 2 });

  return (
    <section className="sf-panel space-y-5" aria-labelledby={`${pickerId}-title`}>
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <h3 id={`${pickerId}-title`}>{t('execSections.composer.title')}</h3>
          <p className="sf-panel-meta">{t('execSections.composer.meta')}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-x-8 gap-y-7">
        {/* 1 Symbol */}
        <div className={COL}>
          <h4 className="sf-subhead">{t('execSections.composer.step.symbol')}</h4>
          <div>
            <label htmlFor={pickerId} className="sf-label">{t('execSections.composer.symbolLabel')}</label>
            <select
              id={pickerId}
              value={symbol ?? ''}
              onChange={e => {
                const sym = e.target.value as MarketSymbol;
                if (!sym) return;
                setPicked(sym);
                setRefused(false);
                if (sym !== selectedSymbol) setSelectedSymbol(sym);
              }}
              disabled={options.length === 0 || !!pendingIntent}
              className="sf-field w-full"
            >
              <option value="" disabled>
                {options.length > 0 ? t('execSections.composer.symbolPlaceholder') : t('execSections.composer.noSymbols')}
              </option>
              {options.map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <p className="mt-1.5 text-[13px] text-ink-3">{t('execSections.composer.symbolHint')}</p>
          </div>

          {symbol && (
            <>
              <dl className="sf-kv text-xs">
                <dt>{t('execSections.composer.mark')}</dt>
                <dd className="font-semibold text-ink">
                  {mark !== null ? formatUsdt(mark) : <span className="text-ink-4">{t('execSections.composer.markMissing', { symbol })}</span>}
                </dd>
                <dt>{t('execSections.composer.change24h')}</dt>
                <dd className={!isNum(snap?.change24hPct) ? 'text-ink-4' : snap!.change24hPct! >= 0 ? 'text-up' : 'text-down'}>
                  {isNum(snap?.change24hPct) ? `${snap!.change24hPct! >= 0 ? '+' : ''}${(snap!.change24hPct! * 100).toFixed(2)}%` : '--'}
                </dd>
                <dt>{t('execSections.composer.funding')}</dt>
                <dd>{isNum(snap?.fundingRate8h) ? `${(snap!.fundingRate8h! * 100).toFixed(4)}%` : '--'}</dd>
              </dl>

              <div className="space-y-1.5">
                <h5 className="text-[13px] font-semibold text-ink-2">{t('execSections.composer.tiersTitle')}</h5>
                {bracketsLoading ? (
                  <p className="text-[13px] text-ink-3">{t('execSections.composer.tiersLoading', { symbol })}</p>
                ) : synced ? (
                  <>
                    <p className="text-[13px] text-up flex items-center gap-1.5">
                      <Check className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      {t('execSections.composer.tiersSynced', { time: brackets!.fetchedAt ? formatTime(brackets!.fetchedAt) : '--' })}
                    </p>
                    <ul className="text-[13px] text-ink-2 tabular-nums space-y-0.5">
                      {brackets!.tiers!.slice(0, 4).map(tierRow => (
                        <li key={tierRow.bracket}>
                          {t('execSections.composer.tierRow', { cap: fmtNum(tierRow.notionalCap), lev: tierRow.initialLeverage })}
                        </li>
                      ))}
                      {brackets!.tiers!.length > 4 && (
                        <li className="text-ink-4">{t('execSections.composer.tierMore', { n: brackets!.tiers!.length - 4 })}</li>
                      )}
                    </ul>
                  </>
                ) : (
                  <div className="sf-notice !text-[13px]" data-tone="warn">
                    <span className="min-w-0 break-words">
                      {t('execSections.composer.tiersUnsynced', { symbol, error: brackets?.syncError ?? bracketsError ?? '--' })}
                      {isNum(brackets?.staticMaxLeverage) && <> {t('execSections.composer.tiersStatic', { n: brackets!.staticMaxLeverage! })}</>}
                    </span>
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* 2 Side & leverage */}
        <div className={`${COL} ${RULED_MD}`}>
          <h4 className="sf-subhead">{t('execSections.composer.step.lever')}</h4>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setDirection('BUY')}
              aria-pressed={direction === 'BUY'}
              disabled={!symbol}
              className={`sf-btn ${direction === 'BUY' ? 'bg-up-soft text-up border-up-border font-semibold' : 'sf-btn-secondary'}`}
            >
              <TrendingUp className="w-4 h-4" aria-hidden="true" />
              <span>{t('execDesk.form.buy')}</span>
            </button>
            <button
              type="button"
              onClick={() => setDirection('SELL')}
              aria-pressed={direction === 'SELL'}
              disabled={!symbol}
              className={`sf-btn ${direction === 'SELL' ? 'bg-down-soft text-down border-down-border font-semibold' : 'sf-btn-secondary'}`}
            >
              <TrendingDown className="w-4 h-4" aria-hidden="true" />
              <span>{t('execDesk.form.sell')}</span>
            </button>
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="sf-label !mb-0">{t('execSections.composer.leverage')}</span>
              <span className="text-[13px] text-ink-3 tabular-nums">
                {symbol ? (synced ? t('execSections.composer.levCap', { n: cap }) : t('execSections.composer.blockedUnsynced')) : '--'}
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setLeverage(selectedLeverage - 1)}
                disabled={!symbol || selectedLeverage <= 1}
                className="sf-btn sf-btn-secondary sf-btn-sm w-8 !px-0"
                aria-label={t('execDesk.form.dec')}
              >
                -
              </button>
              <input
                type="text"
                inputMode="numeric"
                value={levInput}
                disabled={!symbol}
                onChange={e => {
                  const text = e.target.value.trim();
                  if (text !== '' && !/^\d+$/.test(text)) return;
                  setLevInput(text);
                }}
                onBlur={() => {
                  const v = parseInt(levInput, 10);
                  if (Number.isNaN(v) || v <= 0) setLevInput(String(selectedLeverage));
                  else setLeverage(v);
                }}
                onKeyDown={e => {
                  if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
                }}
                aria-label={t('execSections.composer.leverage')}
                className="sf-field w-16 text-center font-semibold tabular-nums"
              />
              <span className="text-xs font-semibold text-ink-3">x</span>
              <button
                type="button"
                onClick={() => setLeverage(selectedLeverage + 1)}
                disabled={!symbol || selectedLeverage >= cap}
                className="sf-btn sf-btn-secondary sf-btn-sm w-8 !px-0"
                aria-label={t('execDesk.form.inc')}
              >
                +
              </button>
            </div>
            <input
              type="range"
              min={1}
              max={cap}
              step={1}
              value={Math.min(selectedLeverage, cap)}
              disabled={!symbol || cap <= 1}
              onChange={e => setLeverage(parseInt(e.target.value, 10))}
              className="w-full cursor-pointer accent-tide"
              aria-label={t('execSections.composer.leverage')}
            />
            <div className="flex flex-wrap gap-1.5">
              {presets.map(lev => {
                const over = !symbol || lev > cap;
                return (
                  <button
                    key={lev}
                    type="button"
                    onClick={() => setLeverage(lev)}
                    disabled={over}
                    aria-pressed={selectedLeverage === lev}
                    title={symbol && lev > cap ? t('execSections.composer.presetOverCap', { symbol, max: cap }) : undefined}
                    className={`min-w-11 px-2 py-1 rounded-md border text-xs font-semibold tabular-nums transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
                      selectedLeverage === lev ? 'bg-tide-soft border-tide-border text-tide' : 'border-line text-ink-2 hover:bg-hover'
                    }`}
                  >
                    {synced && lev === cap ? t('execDesk.form.max', { n: lev }) : `${lev}x`}
                  </button>
                );
              })}
            </div>
          </div>

          {councilConsensus.recommendedLeverage && symbol && (
            <div className="sf-notice items-center justify-between" data-tone="sim">
              <span className="flex items-start gap-2 min-w-0 text-[13px]">
                <Sparkles className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span className="min-w-0 break-words">
                  {t('execBook.recLev')}
                  <strong>{councilConsensus.recommendedLeverage}x</strong>
                </span>
              </span>
              <button
                type="button"
                onClick={() => setLeverage(councilConsensus.recommendedLeverage!)}
                className="sf-btn sf-btn-secondary sf-btn-sm shrink-0"
              >
                {t('execBook.applyRec')}
              </button>
            </div>
          )}

          {limits && symbol && selectedLeverage > limits.maxLeverage && (
            <p className="text-[13px] text-warn">
              {t('execBook.riskNote', { max: limits.maxLeverage })}
              {selectedLeverage >= 20 && <span className="block text-down font-semibold">{t('execBook.liqBuffer', { pct: (100 / selectedLeverage).toFixed(1) })}</span>}
            </p>
          )}
        </div>

        {/* 3 Size */}
        <div className={`${COL} ${RULED_XL}`}>
          <h4 className="sf-subhead">{t('execSections.composer.step.size')}</h4>
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <span className="sf-label !mb-0">{t('execBook.sizing.title')}</span>
            <span className="text-ink font-semibold tabular-nums">
              {(allocationPct * 100).toFixed(1)}% ({formatUsdt(margin)})
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            {ALLOCATIONS.map(pct => {
              const selected = Math.abs(allocationPct - pct) < 0.005;
              return (
                <button
                  key={pct}
                  type="button"
                  aria-pressed={selected}
                  disabled={!symbol}
                  onClick={() => setAllocationPct(pct)}
                  className={`min-w-0 px-1.5 py-1.5 rounded-md text-center border transition-colors disabled:opacity-40 ${
                    selected ? 'bg-tide-soft border-tide-border text-tide' : 'border-line text-ink-2 hover:bg-hover'
                  }`}
                >
                  <div className="font-semibold text-xs">{`${pct * 100}%`}</div>
                  <div className="text-[12px] text-ink-4 tabular-nums truncate">{formatUsdt(equity !== null ? equity * pct : null)}</div>
                </button>
              );
            })}
          </div>
          <input
            type="range"
            min="0.01"
            max="1"
            step="0.01"
            value={allocationPct}
            disabled={!symbol}
            onChange={e => setAllocationPct(parseFloat(e.target.value))}
            className="w-full cursor-pointer accent-tide"
            aria-label={t('execBook.sizing.title')}
          />
          <dl className="grid grid-cols-3 divide-x divide-line m-0">
            <div className="min-w-0 pr-2">
              <dt className="text-[13px] text-ink-4">{t('execBook.sizing.margin')}</dt>
              <dd className="m-0 font-semibold text-ink text-sm tabular-nums break-words">{formatUsdt(usedMargin)}</dd>
            </div>
            <div className="min-w-0 px-2">
              <dt className="text-[13px] text-ink-4">{t('execBook.sizing.notional')}</dt>
              <dd className="m-0 font-semibold text-ink text-sm tabular-nums break-words">{formatUsdt(notional)}</dd>
            </div>
            <div className="min-w-0 pl-2">
              <dt className="text-[13px] text-ink-4">{t('execBook.sizing.qty')}</dt>
              <dd className="m-0 font-semibold text-ink text-sm tabular-nums break-words">
                {preview ? preview.coinQuantity : '--'} <span className="text-ink-3 font-normal">{symbol ? symbol.split('/')[0] : ''}</span>
              </dd>
            </div>
          </dl>
          <p className="text-[13px] text-ink-3">
            {t('execBook.sizing.base')}<strong className="text-ink">{formatUsdt(equity)} USDT</strong>
          </p>
        </div>

        {/* 4 Review & draft */}
        <div className={`${COL} ${RULED_MD}`}>
          <h4 className="sf-subhead">{t('execSections.composer.step.review')}</h4>
          <dl className="sf-kv text-xs">
            <dt>{t('execSections.composer.symbolLabel')}</dt>
            <dd className="font-semibold text-ink">{symbol ?? '--'}</dd>
            <dt>{t('execDesk.form.direction')}</dt>
            <dd className={direction === 'BUY' ? 'text-up font-semibold' : 'text-down font-semibold'}>{symbol ? direction : '--'}</dd>
            <dt>{t('execBook.summary.mark')}</dt>
            <dd>
              {formatUsdt(mark)}
              {(markProblem === 'STALE' || markProblem === 'FEED_ERROR') && <span className="ml-1.5 text-warn">{t('execBook.summary.stale')}</span>}
            </dd>
            <dt>{t('execBook.summary.notional')}</dt>
            <dd className="font-semibold">{formatUsdt(notional)} USDT</dd>
            <dt>{t('execBook.summary.margin')}</dt>
            <dd>{formatUsdt(usedMargin)} USDT</dd>
            <dt>{t('execSections.composer.leverage')}</dt>
            <dd>{symbol ? `${selectedLeverage}x` : '--'}</dd>
            <dt>{t('execBook.summary.sltp')}</dt>
            <dd className="text-ink-3 !font-normal">{t('execBook.summary.sltpNone')}</dd>
          </dl>

          {tier && (
            <p className={`text-[13px] flex items-start gap-1.5 ${tier.ok ? 'text-ink-2' : 'text-down font-semibold'}`}>
              {tier.ok ? <Check className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" /> : <AlertOctagon className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />}
              <span className="min-w-0 break-words">
                {tier.tier === null
                  ? t('execSections.composer.tierBeyond', { notional: fmtNum(tier.notional) })
                  : tier.ok
                  ? t('execSections.composer.tierCheck', {
                      notional: fmtNum(tier.notional),
                      bracket: tier.tier.bracket,
                      floor: fmtNum(tier.tier.notionalFloor),
                      cap: fmtNum(tier.tier.notionalCap),
                      max: tier.tier.initialLeverage,
                    })
                  : t('execSections.composer.tierViolated', { notional: fmtNum(tier.notional), max: tier.tier.initialLeverage })}
              </span>
            </p>
          )}

          {paperBlocked && symbol && (
            <p className="sf-notice !text-[13px]" data-tone="warn" role="status">{t('execSections.composer.paperBlocked')}</p>
          )}

          {refused && lastDraftBlock && (
            <p className="sf-notice !text-[13px]" data-tone="down" role="alert">{lastDraftBlock}</p>
          )}

          <button
            type="button"
            onClick={handleDraft}
            disabled={blockedReason !== null || !!pendingIntent}
            className="sf-btn sf-btn-primary w-full !whitespace-normal py-2.5 text-center"
          >
            {blockedReason ?? t('execSections.composer.generate', { side: direction })}
          </button>
        </div>
      </div>
    </section>
  );
};
