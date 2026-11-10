import React, { useState } from 'react';
import { AlertOctagon, Check, X } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { useTraderStatus } from '../../hooks/useTraderStatus';
import { formatPercent, formatUsdt, isNum } from '../../utils/math';
import {
  closeReady,
  closeTraderPosition,
  flattenReady,
  flattenTrader,
  venueSymbol,
  type TraderActionResult,
} from '../../utils/traderActions';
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

/** One table row, whatever the source; a field the source does not carry is null ("--"). */
interface Row {
  id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  leverage: number | null;
  marginType: string | null;
  qty: number | null;
  entry: number | null;
  mark: number | null;
  liq: number | null;
  notional: number | null;
  pnl: number | null;
  pnlPct: number | null;
}

/**
 * One wide section for the account's open positions: a figures rail, then one table row per position.
 * - mainnet: Binance's own rows (read-only key); closing goes through the experimental trader (CHG-2026-11-062).
 * - demo: the experimental trader's rows on the Binance Demo account (its status file); closing goes through it too.
 * - paper: the backend paper account's rows, closed on the paper account.
 * Every close asks again on the row: the contract retyped and the operator named (trader), or a confirmation (paper).
 */
export const PositionsSection: React.FC = () => {
  const { positions, environment, binanceAccount, closePosition, paperStream, syncBinanceAccount } = useSigForge();
  const { t, formatDateTime } = useI18n();
  const mainnet = environment === 'mainnet';
  const traderEnv = environment === 'mainnet' || environment === 'demo' ? environment : null;
  const demoStatus = useTraderStatus(environment === 'demo' ? 'demo' : null);

  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [typed, setTyped] = useState('');
  const [operator, setOperator] = useState('');
  const [flattenOpen, setFlattenOpen] = useState(false);
  const [flattenTyped, setFlattenTyped] = useState('');
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const rows: Row[] =
    environment === 'demo'
      ? demoStatus.positions.map(p => ({
          id: `demo-${p.symbol}-${p.position_side ?? ''}`,
          symbol: p.symbol.endsWith('USDT') ? `${p.symbol.slice(0, -4)}/USDT` : p.symbol,
          side: p.amount > 0 ? 'LONG' : 'SHORT',
          leverage: null,
          marginType: null,
          qty: Math.abs(p.amount),
          entry: null,
          mark: null,
          liq: null,
          notional: null,
          pnl: isNum(p.unrealized_usdt) ? p.unrealized_usdt : null,
          pnlPct: null,
        }))
      : positions.map(p => ({
          id: p.id,
          symbol: p.symbol,
          side: p.side,
          leverage: isNum(p.leverage) ? p.leverage : null,
          marginType: p.marginType ?? null,
          qty: isNum(p.quantity) ? p.quantity : null,
          entry: p.entryPrice,
          mark: p.currentPrice,
          liq: p.liquidationPrice,
          notional: isNum(p.sizeUsdt) ? p.sizeUsdt : null,
          pnl: isNum(p.unrealizedPnlUsdt) ? p.unrealizedPnlUsdt : null,
          pnlPct: isNum(p.unrealizedPnlPct) ? p.unrealizedPnlPct : null,
        }));

  // Rows are known (and closable) only when their source was read: never close a position nobody can see.
  const readable = mainnet ? !!binanceAccount?.authenticated : environment === 'demo' ? demoStatus.loaded && !demoStatus.error : true;
  const totalNotional = sumKnown(rows.map(r => r.notional));
  const totalPnl = sumKnown(rows.map(r => r.pnl));
  // Isolated margin only exists on Binance rows; the paper account and the trader status carry none.
  const isolatedMargin = mainnet
    ? sumKnown((binanceAccount?.positions ?? []).filter(p => String(p.marginType).toUpperCase() === 'ISOLATED').map(p => p.isolatedMargin))
    : null;

  const refreshAfterTrade = () => {
    window.setTimeout(() => {
      if (mainnet) void syncBinanceAccount();
      else if (environment === 'demo') void demoStatus.refresh();
    }, 1500);
  };

  const openConfirm = (id: string | null) => {
    setResult(null);
    setTyped('');
    setConfirmId(id);
  };

  const describe = (symbol: string, r: TraderActionResult): { ok: boolean; text: string } => {
    if (r.ok) {
      return r.orders
        ? { ok: true, text: t('execSections.pos.closedOk', { symbol, ack: r.acknowledged, orders: r.orders }) }
        : { ok: true, text: t('execSections.pos.closedNothing', { symbol }) };
    }
    if (r.excluded && (r.detail ?? '').startsWith('TRADE_LOCK_BUSY')) return { ok: false, text: t('execSections.pos.closeQueued', { symbol }) };
    return { ok: false, text: t('execSections.pos.closeFailed', { symbol, reason: r.detail ?? '--' }) };
  };

  const handleClose = async (row: Row) => {
    setBusyId(row.id);
    setResult(null);
    if (traderEnv) {
      const r = await closeTraderPosition(traderEnv, row.symbol, typed, operator.trim());
      setResult(describe(row.symbol, r));
      if (r.ok || r.excluded) refreshAfterTrade();
    } else {
      const res = await closePosition(row.id);
      setResult(
        res.ok
          ? { ok: true, text: t('execSections.pos.closed', { symbol: row.symbol, status: res.status ?? '--' }) }
          : { ok: false, text: t('execSections.pos.closeFailed', { symbol: row.symbol, reason: res.error ?? res.status ?? '--' }) },
      );
    }
    setBusyId(null);
    setConfirmId(null);
    setTyped('');
  };

  const handleFlatten = async () => {
    if (!traderEnv) return;
    setBusyId('flatten');
    setResult(null);
    const r = await flattenTrader(traderEnv, flattenTyped, operator.trim());
    setResult(
      r.ok
        ? { ok: true, text: t('execSections.pos.flattenOk', { n: r.closed }) }
        : { ok: false, text: t('execSections.pos.flattenFailed', { reason: r.detail ?? '--' }) },
    );
    if (r.ok) refreshAfterTrade();
    setBusyId(null);
    setFlattenOpen(false);
    setFlattenTyped('');
  };

  const empty = mainnet
    ? binanceAccount?.authenticated
      ? t('execSections.pos.emptyMainnet')
      : t('execSections.pos.unauthed')
    : environment === 'demo'
    ? !demoStatus.loaded
      ? t('execSections.pos.loadingSim')
      : demoStatus.error
      ? t('execSections.pos.demoUnread', { reason: demoStatus.error })
      : t('execSections.pos.emptyDemo')
    : paperStream.loaded
    ? t('execSections.pos.emptySim')
    : t('execSections.pos.loadingSim');

  const title = mainnet ? t('execSections.pos.titleMainnet') : environment === 'demo' ? t('execSections.pos.titleDemo') : t('execSections.pos.titleSim');
  const envName = t(mainnet ? 'header.envMainnet' : 'header.envDemo');
  const operatorField = (
    <input
      className="sf-field"
      value={operator}
      onChange={e => setOperator(e.target.value)}
      placeholder={t('execSections.pos.operator')}
      aria-label={t('execSections.pos.operator')}
      maxLength={64}
    />
  );

  return (
    <section id="oms-truth-active-positions" className="sf-panel scroll-mt-24 space-y-5" aria-labelledby="exec-positions-title">
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 id="exec-positions-title">{title}</h3>
            {environment === 'paper' && <SimBadge />}
            <Tag tone={mainnet ? 'down' : 'neutral'}>{environment}</Tag>
          </div>
          <p className="sf-panel-meta">
            {mainnet ? t('execSections.pos.metaMainnet') : environment === 'demo' ? t('execSections.pos.metaDemo') : t('execSections.pos.metaSim')}
            {environment === 'demo' && demoStatus.at && <> {t('execSections.pos.statusAt', { time: formatDateTime(demoStatus.at) })}</>}
          </p>
        </div>
        {traderEnv && (
          <div className="sf-panel-actions">
            <button
              type="button"
              onClick={() => {
                setResult(null);
                setConfirmId(null);
                setFlattenTyped('');
                setFlattenOpen(!flattenOpen);
              }}
              disabled={!readable || rows.length === 0 || busyId !== null}
              aria-expanded={flattenOpen}
              title={t('execSections.pos.flattenTitle')}
              className="sf-btn sf-btn-danger"
            >
              {t('execSections.pos.flatten')}
            </button>
          </div>
        )}
      </div>

      <Readout label={title}>
        <ReadoutItem lead label={t('execSections.pos.count')} value={readable ? rows.length : '--'} />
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

      {traderEnv && <p className="text-[13px] text-ink-3">{t('execSections.pos.traderNote')}</p>}

      {flattenOpen && traderEnv && (
        <div className="sf-notice flex-col items-stretch gap-3" data-tone="warn" role="alertdialog" aria-label={t('execSections.pos.flatten')}>
          <span className="min-w-0 break-words">{t('execSections.pos.flattenConfirm', { env: envName })}</span>
          {mainnet && <span className="font-semibold text-down">{t('execSections.pos.realMoney')}</span>}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <input
              className="sf-field font-code"
              value={flattenTyped}
              onChange={e => setFlattenTyped(e.target.value)}
              placeholder={t('execSections.pos.typeFlatten')}
              aria-label={t('execSections.pos.typeFlatten')}
            />
            {operatorField}
          </div>
          <span className="flex flex-wrap items-center justify-end gap-2">
            <button type="button" onClick={() => setFlattenOpen(false)} disabled={busyId !== null} className="sf-btn sf-btn-secondary sf-btn-sm">
              {t('execSections.pos.cancel')}
            </button>
            <button
              type="button"
              onClick={() => void handleFlatten()}
              disabled={!flattenReady(flattenTyped, operator) || busyId !== null}
              className="sf-btn sf-btn-danger sf-btn-sm"
            >
              {busyId === 'flatten' ? t('execSections.pos.flattening') : t('execSections.pos.flattenBtn')}
            </button>
          </span>
        </div>
      )}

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

      {rows.length === 0 ? (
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
              {rows.map(row => {
                const pnlTone = row.pnl === null ? 'text-ink-3' : row.pnl >= 0 ? 'text-up' : 'text-down';
                const confirming = confirmId === row.id;
                const busy = busyId === row.id;
                const qtyText = row.qty === null ? '--' : `${row.qty}`;
                const code = venueSymbol(row.symbol);
                return (
                  <React.Fragment key={row.id}>
                    <tr data-current={confirming ? '' : undefined}>
                      <td className="font-semibold text-ink">{row.symbol}</td>
                      <td>
                        <Tag tone={row.side === 'LONG' ? 'up' : 'down'}>
                          {row.side} {row.leverage === null ? '' : `${row.leverage}x`}
                        </Tag>
                      </td>
                      <td className="text-ink-3">{row.marginType ?? '--'}</td>
                      <td className="num">{qtyText}</td>
                      <td className="num">{formatPrice(row.entry)}</td>
                      <td className="num text-ink">{formatPrice(row.mark)}</td>
                      <td className="num text-ink-3">{formatPrice(row.liq)}</td>
                      <td className="num">{formatUsdt(row.notional)}</td>
                      <td className="num">
                        <span className={`font-semibold ${pnlTone}`}>
                          {formatUsdt(row.pnl)}
                          {row.pnlPct !== null && <> ({formatPercent(row.pnlPct)})</>}
                        </span>
                      </td>
                      <td className="num">
                        <button
                          type="button"
                          onClick={() => openConfirm(confirming ? null : row.id)}
                          disabled={!readable || busyId !== null}
                          aria-expanded={confirming}
                          title={!readable ? t('execSections.pos.closeTitleUnauthed') : traderEnv ? t('execSections.pos.closeTitleTrader') : t('execSections.pos.closeTitleSim')}
                          className="sf-btn sf-btn-secondary sf-btn-sm"
                        >
                          {t('execSections.pos.close')}
                        </button>
                      </td>
                    </tr>
                    {confirming && (
                      <tr>
                        <td colSpan={10} className="!py-3">
                          <div className="sf-notice flex-col items-stretch gap-3" data-tone="warn" role="alertdialog" aria-label={t('execSections.pos.confirmBtn')}>
                            <span className="min-w-0 break-words">
                              {traderEnv
                                ? t('execSections.pos.traderConfirm', { symbol: code, side: row.side, qty: qtyText, env: envName })
                                : t('execSections.pos.confirm', { side: row.side, qty: qtyText, symbol: row.symbol })}
                            </span>
                            {mainnet && <span className="font-semibold text-down">{t('execSections.pos.realMoney')}</span>}
                            {traderEnv && (
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                <input
                                  className="sf-field font-code"
                                  value={typed}
                                  onChange={e => setTyped(e.target.value)}
                                  placeholder={t('execSections.pos.typeSymbol', { code })}
                                  aria-label={t('execSections.pos.typeSymbol', { code })}
                                />
                                {operatorField}
                              </div>
                            )}
                            <span className="flex flex-wrap items-center justify-end gap-2">
                              <button type="button" onClick={() => openConfirm(null)} disabled={busy} className="sf-btn sf-btn-secondary sf-btn-sm">
                                {t('execSections.pos.cancel')}
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleClose(row)}
                                disabled={busy || (traderEnv !== null && !closeReady(row.symbol, typed, operator))}
                                className="sf-btn sf-btn-danger sf-btn-sm"
                              >
                                {busy ? t('execSections.pos.closing') : t('execSections.pos.confirmBtn')}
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
