import React, { useState } from 'react';
import { AlertOctagon, Check, X } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { formatPercent, formatUsdt, isNum } from '../../utils/math';
import { useI18n } from '../../i18n';
import { Readout, ReadoutItem, ReadoutTone } from '../ui/Readout';
import { SimBadge } from '../ui/SimBadge';
import { Tag } from '../ui/Tag';

const sumKnown = (vals: (number | null | undefined)[]): number | null => {
  const known = vals.filter((v): v is number => isNum(v));
  return known.length > 0 ? known.reduce((a, b) => a + b, 0) : null;
};
const toneOf = (v: number | null): ReadoutTone | undefined => (v === null ? 'muted' : v > 0 ? 'up' : v < 0 ? 'down' : undefined);
/** Prices keep their significant digits (a 0.0036 coin must not read $0.00); missing reads "--". */
const formatPrice = (v: number | null | undefined): string => {
  if (!isNum(v) || v <= 0) return '--';
  if (v >= 100) return `$${v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  if (v >= 1) return `$${v.toFixed(4)}`;
  return `$${Number(v.toPrecision(5))}`;
};

/**
 * One wide section for the account's open positions: a figures rail, then one table row per position.
 * Mainnet rows are Binance's own (read-only, no close from the browser); paper / demo rows are the backend
 * paper account's, closable only after an explicit confirmation on the row.
 */
export const PositionsSection: React.FC = () => {
  const { positions, environment, binanceAccount, closePosition, paperStream } = useSigForge();
  const { t } = useI18n();
  const mainnet = environment === 'mainnet';
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [closingId, setClosingId] = useState<string | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const totalNotional = sumKnown(positions.map(p => p.sizeUsdt));
  const totalPnl = sumKnown(positions.map(p => p.unrealizedPnlUsdt));
  // Isolated margin only exists on Binance rows; the paper account has none.
  const isolatedMargin = mainnet
    ? sumKnown((binanceAccount?.positions ?? []).filter(p => String(p.marginType).toUpperCase() === 'ISOLATED').map(p => p.isolatedMargin))
    : null;

  const handleConfirm = async (id: string, symbol: string) => {
    setClosingId(id);
    setResult(null);
    const res = await closePosition(id);
    setClosingId(null);
    setConfirmId(null);
    setResult(
      res.ok
        ? { ok: true, text: t('execSections.pos.closed', { symbol, status: res.status ?? '--' }) }
        : { ok: false, text: t('execSections.pos.closeFailed', { symbol, reason: res.error ?? res.status ?? '--' }) },
    );
  };

  const empty = mainnet
    ? binanceAccount?.authenticated
      ? t('execSections.pos.emptyMainnet')
      : t('execSections.pos.unauthed')
    : paperStream.loaded
    ? t('execSections.pos.emptySim')
    : t('execSections.pos.loadingSim');

  return (
    <section id="oms-truth-active-positions" className="sf-panel scroll-mt-24 space-y-5" aria-labelledby="exec-positions-title">
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 id="exec-positions-title">{mainnet ? t('execSections.pos.titleMainnet') : t('execSections.pos.titleSim')}</h3>
            {!mainnet && <SimBadge />}
            <Tag tone={mainnet ? 'down' : 'neutral'}>{environment}</Tag>
          </div>
          <p className="sf-panel-meta">{mainnet ? t('execSections.pos.metaMainnet') : t('execSections.pos.metaSim')}</p>
        </div>
      </div>

      <Readout label={mainnet ? t('execSections.pos.titleMainnet') : t('execSections.pos.titleSim')}>
        <ReadoutItem
          lead
          label={t('execSections.pos.count')}
          value={mainnet && !binanceAccount?.authenticated ? '--' : positions.length}
        />
        <ReadoutItem label={t('execSections.pos.notional')} value={totalNotional === null ? '--' : `${formatUsdt(totalNotional)} USDT`} />
        <ReadoutItem
          label={t('execSections.pos.unrealized')}
          value={totalPnl === null ? '--' : `${totalPnl > 0 ? '+' : ''}${formatUsdt(totalPnl)} USDT`}
          tone={toneOf(totalPnl)}
        />
        <ReadoutItem
          label={t('execSections.pos.margin')}
          value={isolatedMargin === null ? '--' : `${formatUsdt(isolatedMargin)} USDT`}
          note={t('execSections.pos.marginNote')}
        />
      </Readout>

      {mainnet && <p className="text-[13px] text-ink-3">{t('execSections.pos.mainnetNote')}</p>}

      {result && (
        <div role="status" className="sf-notice items-center justify-between" data-tone={result.ok ? 'up' : 'down'}>
          <span className="flex items-center gap-2 min-w-0 break-words">
            {result.ok ? <Check className="w-4 h-4 shrink-0" aria-hidden="true" /> : <AlertOctagon className="w-4 h-4 shrink-0" aria-hidden="true" />}
            {result.text}
          </span>
          <button type="button" onClick={() => setResult(null)} className="sf-btn sf-btn-quiet sf-btn-sm" aria-label={t('execSections.pos.cancel')}>
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      )}

      {positions.length === 0 ? (
        <p className="sf-empty text-left">{empty}</p>
      ) : (
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('execSections.pos.col.symbol')}</th>
                <th>{t('execSections.pos.col.side')}</th>
                <th>{t('execSections.pos.col.marginType')}</th>
                <th className="num">{t('execSections.pos.col.qty')}</th>
                <th className="num">{t('execSections.pos.col.entry')}</th>
                <th className="num">{t('execSections.pos.col.mark')}</th>
                <th className="num">{t('execSections.pos.col.liq')}</th>
                <th className="num">{t('execSections.pos.col.notional')}</th>
                <th className="num">{t('execSections.pos.col.pnl')}</th>
                <th className="num">{t('execSections.pos.col.action')}</th>
              </tr>
            </thead>
            <tbody>
              {positions.map(pos => {
                const pnlTone = !isNum(pos.unrealizedPnlUsdt) ? 'text-ink-3' : pos.unrealizedPnlUsdt >= 0 ? 'text-up' : 'text-down';
                const confirming = confirmId === pos.id;
                const closing = closingId === pos.id;
                const qtyText = isNum(pos.quantity) ? `${pos.quantity}` : '--';
                return (
                  <React.Fragment key={pos.id}>
                    <tr data-current={confirming ? '' : undefined}>
                      <td className="font-semibold text-ink">{pos.symbol}</td>
                      <td>
                        <Tag tone={pos.side === 'LONG' ? 'up' : 'down'}>
                          {pos.side} {isNum(pos.leverage) ? `${pos.leverage}x` : '--'}
                        </Tag>
                      </td>
                      <td className="text-ink-3">{pos.marginType ?? '--'}</td>
                      <td className="num">{qtyText}</td>
                      <td className="num">{formatPrice(pos.entryPrice)}</td>
                      <td className="num text-ink">{formatPrice(pos.currentPrice)}</td>
                      <td className="num text-ink-3">{formatPrice(pos.liquidationPrice)}</td>
                      <td className="num">{formatUsdt(pos.sizeUsdt)}</td>
                      <td className="num">
                        <span className={`font-semibold ${pnlTone}`}>
                          {formatUsdt(pos.unrealizedPnlUsdt)} ({formatPercent(pos.unrealizedPnlPct)})
                        </span>
                      </td>
                      <td className="num">
                        <button
                          type="button"
                          onClick={() => {
                            setResult(null);
                            setConfirmId(confirming ? null : pos.id);
                          }}
                          disabled={mainnet || closing}
                          aria-expanded={confirming}
                          title={mainnet ? t('execSections.pos.closeTitleMainnet') : t('execSections.pos.closeTitleSim')}
                          className="sf-btn sf-btn-secondary sf-btn-sm"
                        >
                          {t('execSections.pos.close')}
                        </button>
                      </td>
                    </tr>
                    {confirming && !mainnet && (
                      <tr>
                        <td colSpan={10} className="!py-3">
                          <div className="sf-notice items-center justify-between flex-wrap" data-tone="warn" role="alertdialog" aria-label={t('execSections.pos.confirmBtn')}>
                            <span className="min-w-0 break-words">
                              {t('execSections.pos.confirm', { side: pos.side, qty: qtyText, symbol: pos.symbol })}
                            </span>
                            <span className="flex items-center gap-2 shrink-0">
                              <button type="button" onClick={() => setConfirmId(null)} disabled={closing} className="sf-btn sf-btn-secondary sf-btn-sm">
                                {t('execSections.pos.cancel')}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleConfirm(pos.id, pos.symbol)}
                                disabled={closing}
                                className="sf-btn sf-btn-danger sf-btn-sm"
                              >
                                {closing ? t('execSections.pos.closing') : t('execSections.pos.confirmBtn')}
                              </button>
                            </span>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
