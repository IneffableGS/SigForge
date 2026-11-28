import React from 'react';
import { useSigForge } from '../../context/SigForgeContext';
import { useAccountStream } from '../../hooks/useAccountStream';
import { summarizeFills, type StreamFill, type StreamOrder } from '../../utils/executionStream';
import { formatUsdt, isNum } from '../../utils/math';
import { useI18n, type MessageKey } from '../../i18n';
import { CrosshairCorners } from '../ui/CrosshairCorners';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag, TagTone } from '../ui/Tag';

const KNOWN_STATUSES = new Set(['FILLED', 'PARTIALLY_FILLED', 'ERROR', 'SKIPPED', 'REJECTED', 'EXPIRED']);
/** A failed or rejected order keeps its status label only. The venue text and error code stay off the row. */
const FAILURE_STATUSES = new Set(['ERROR', 'REJECTED']);
const statusTone = (s: string): TagTone =>
  s === 'FILLED' ? 'up' : s === 'PARTIALLY_FILLED' || s === 'OPEN' || s === 'NEW' ? 'warn' : s === 'SKIPPED' ? 'neutral' : 'down';

const SETTLED = new Set(['FILLED', 'PARTIALLY_FILLED']);

type StreamRow =
  | { kind: 'fill'; time: number | null; fill: StreamFill }
  | { kind: 'order'; time: number | null; order: StreamOrder };

/** Fills already carry a settled order's time, side and size. Keep an order row only when it did not fill. */
function executionRows(fills: StreamFill[], orders: StreamOrder[]): StreamRow[] {
  const extra = fills.length > 0 ? orders.filter(o => !SETTLED.has(o.status)) : orders;
  return [
    ...fills.map(fill => ({ kind: 'fill' as const, time: fill.time, fill })),
    ...extra.map(order => ({ kind: 'order' as const, time: order.time, order })),
  ].sort((a, b) => (b.time ?? -1) - (a.time ?? -1));
}

/**
 * One table for what execution produced on this account: each fill, plus any order that never filled.
 * A value the journal does not carry reads "--".
 */
export const ExecutionStreamSection: React.FC = () => {
  const { environment } = useSigForge();
  const { t, formatDateTime } = useI18n();
  const source = environment;
  const account = useAccountStream(source);
  const { fills, orders, loaded } = account;
  const summary = summarizeFills(fills);
  const rows = executionRows(fills, orders);
  const signed = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${formatUsdt(v)}`);
  // Records span several days (weekly rebalances): show the date with the time, never a bare clock time.
  const time = (ms: number | null) => (ms === null ? '--' : formatDateTime(ms));
  const num = (v: number | null) => (isNum(v) ? String(v) : '--');

  return (
    <section className="sf-panel relative space-y-5" data-rail="" aria-labelledby="exec-stream-title">
      <CrosshairCorners />
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 id="exec-stream-title">{t('execSections.stream.title')}</h3>
          </div>
        </div>
      </div>

      <Readout label={t('execSections.stream.title')}>
        <ReadoutItem lead label={t('execSections.stream.fills')} value={loaded ? summary.count : '--'} note={t(`execSections.stream.source.${source}`)} />
        <ReadoutItem label={t('execSections.stream.notional')} value={summary.notional === null ? '--' : `${formatUsdt(summary.notional)} USDT`} />
        <ReadoutItem
          label={t('execSections.stream.fees')}
          value={summary.feesUsdt === null ? '--' : formatUsdt(summary.feesUsdt, 4)}
          note={summary.otherFeeCount > 0 ? t('execSections.stream.otherFees', { n: summary.otherFeeCount }) : undefined}
        />
        <ReadoutItem
          label={t('execSections.stream.realized')}
          value={signed(summary.realizedPnl)}
          tone={summary.realizedPnl === null ? 'muted' : summary.realizedPnl >= 0 ? 'up' : 'down'}
        />
        <ReadoutItem label={t('execSections.stream.last')} value={time(summary.lastTime)} />
      </Readout>

      {account.error && (
        <p className="sf-notice" data-tone="warn" role="status">{t('execSections.stream.error', { error: account.error })}</p>
      )}

      <div className="min-w-0 space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h4 className="sf-subhead">{t('execSections.stream.fillsTitle', { n: rows.length })}</h4>
          {isNum(account.ordersTotal) && account.ordersTotal > orders.length && (
            <span className="text-[13px] text-ink-4">{t('execSections.stream.ordersTotal', { total: account.ordersTotal, n: orders.length })}</span>
          )}
        </div>
        {rows.length === 0 ? (
          <p className="sf-empty text-left">{loaded ? t('execSections.stream.noFills') : t('execSections.stream.loading')}</p>
        ) : (
          <div className="sf-table-scroll max-h-[36rem] overflow-y-auto">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('execSections.stream.col.time')}</th>
                  <th>{t('execSections.stream.col.symbol')}</th>
                  <th className="num">{t('execSections.stream.col.qty')}</th>
                  <th className="num">{t('execSections.stream.col.price')}</th>
                  <th className="num">{t('execSections.stream.col.notional')}</th>
                  <th className="num">{t('execSections.stream.col.fee')}</th>
                  <th className="num">{t('execSections.stream.col.realized')}</th>
                  <th>{t('execSections.stream.col.liquidity')}</th>
                  <th>{t('execSections.stream.col.status')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(row => {
                  if (row.kind === 'fill') {
                    const f = row.fill;
                    return (
                      <tr key={`fill-${f.id}`}>
                        <td className="text-ink-3 whitespace-nowrap">{time(f.time)}</td>
                        <td>
                          <span className={f.side === 'BUY' ? 'text-up font-semibold' : 'text-down font-semibold'}>
                            {f.side} {f.symbol}
                          </span>
                        </td>
                        <td className="num">{num(f.qty)}</td>
                        <td className="num text-ink">{num(f.price)}</td>
                        <td className="num">{formatUsdt(f.notional)}</td>
                        <td className="num text-ink-3 whitespace-nowrap">
                          {f.fee === null ? '--' : `${f.fee} ${f.feeAsset ?? ''}`}
                        </td>
                        <td className={`num ${f.realizedPnl === null || f.realizedPnl === 0 ? 'text-ink-3' : f.realizedPnl > 0 ? 'text-up' : 'text-down'}`}>
                          {f.realizedPnl === null ? '--' : f.realizedPnl}
                        </td>
                        <td className="text-ink-3">
                          {f.maker === null ? '--' : f.maker ? t('execSections.stream.maker') : t('execSections.stream.taker')}
                        </td>
                        <td>
                          <Tag tone="up">{t('execSections.stream.statusLabel.FILLED')}</Tag>
                        </td>
                      </tr>
                    );
                  }
                  const o = row.order;
                  return (
                    <tr key={`order-${o.id}`}>
                      <td className="text-ink-3 whitespace-nowrap">{time(o.time)}</td>
                      <td>
                        <span className={o.side === 'BUY' ? 'text-up font-semibold' : o.side === 'SELL' ? 'text-down font-semibold' : 'text-ink-3'}>
                          {o.side ?? '--'} {o.symbol}
                        </span>
                      </td>
                      <td className="num">
                        {num(o.qty)}
                        {o.executedQty !== null && o.executedQty !== o.qty && (
                          <span className="block text-[12px] text-ink-4">{t('execSections.stream.col.executed')} {o.executedQty}</span>
                        )}
                      </td>
                      <td className="num text-ink-4">--</td>
                      <td className="num">{o.notional === null ? '--' : formatUsdt(o.notional)}</td>
                      <td className="num text-ink-4">--</td>
                      <td className="num text-ink-4">--</td>
                      <td className="text-ink-4">--</td>
                      <td>
                        <Tag tone={statusTone(o.status)}>
                          {KNOWN_STATUSES.has(o.status) ? t(`execSections.stream.statusLabel.${o.status}` as MessageKey) : o.status}
                        </Tag>
                        {o.detail && !FAILURE_STATUSES.has(o.status) && (
                          <span className="block mt-1 text-[12px] text-ink-3 break-words max-w-[36rem]">{o.detail}</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
};
