import React, { useEffect, useState } from 'react';
import { useSigForge } from '../../context/SigForgeContext';
import { useAccountStream } from '../../hooks/useAccountStream';
import { summarizeFills, type StreamFill, type StreamOrder } from '../../utils/executionStream';
import { formatUsdt, isNum } from '../../utils/math';
import { useI18n } from '../../i18n';
import { Readout, ReadoutItem } from '../ui/Readout';
import { SimBadge } from '../ui/SimBadge';
import { Tag, TagTone } from '../ui/Tag';

type Source = 'paper' | 'demo' | 'mainnet';

/** Which real records each environment can show: paper and demo drafts fill on the paper account. */
const SOURCES: Record<'paper' | 'demo' | 'mainnet', Source[]> = {
  paper: ['paper'],
  demo: ['paper', 'demo'],
  mainnet: ['mainnet'],
};

const statusTone = (s: string): TagTone =>
  s === 'FILLED' ? 'up' : s === 'PARTIALLY_FILLED' || s === 'OPEN' || s === 'NEW' ? 'warn' : s === 'SKIPPED' ? 'neutral' : 'down';

/**
 * One wide section for what execution actually produced: the order outcomes beside the fills, from the
 * source chosen above them. Paper rows come from the backend paper account; Binance rows from that
 * account's own event journal and the trader's order ledger. A value a source does not carry reads "--".
 */
export const ExecutionStreamSection: React.FC = () => {
  const { environment, paperStream } = useSigForge();
  const { t, formatDateTime } = useI18n();
  const sources = SOURCES[environment];
  const [source, setSource] = useState<Source>(sources[0]);
  useEffect(() => setSource(SOURCES[environment][0]), [environment]);

  const accountEnv = source === 'demo' || source === 'mainnet' ? source : null;
  const account = useAccountStream(accountEnv);
  const isPaper = source === 'paper';
  const fills: StreamFill[] = isPaper ? paperStream.fills : account.fills;
  const orders: StreamOrder[] = isPaper ? paperStream.orders : account.orders;
  const loaded = isPaper ? paperStream.loaded : account.loaded;
  const summary = summarizeFills(fills);
  const signed = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${formatUsdt(v)}`);
  // Records span several days (weekly rebalances): show the date with the time, never a bare clock time.
  const time = (ms: number | null) => (ms === null ? '--' : formatDateTime(ms));
  const num = (v: number | null) => (isNum(v) ? String(v) : '--');

  return (
    <section className="sf-panel space-y-5" aria-labelledby="exec-stream-title">
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 id="exec-stream-title">{t('execSections.stream.title')}</h3>
            {isPaper && <SimBadge />}
          </div>
          <p className="sf-panel-meta">
            {isPaper ? t('execSections.stream.metaPaper') : t('execSections.stream.metaAccount', { account: t(`execSections.stream.source.${source}`) })}
          </p>
        </div>
        {sources.length > 1 && (
          <div className="sf-panel-actions">
            <div className="sf-seg" role="group" aria-label={t('execSections.stream.title')}>
              {sources.map(s => (
                <button key={s} type="button" aria-pressed={source === s} onClick={() => setSource(s)}>
                  {t(`execSections.stream.source.${s}`)}
                </button>
              ))}
            </div>
          </div>
        )}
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
          value={isPaper ? '--' : signed(summary.realizedPnl)}
          tone={isPaper || summary.realizedPnl === null ? 'muted' : summary.realizedPnl >= 0 ? 'up' : 'down'}
          note={isPaper ? t('execSections.stream.realizedNa') : undefined}
        />
        <ReadoutItem label={t('execSections.stream.last')} value={time(summary.lastTime)} />
      </Readout>

      {!isPaper && account.error && (
        <p className="sf-notice" data-tone="warn" role="status">{t('execSections.stream.error', { error: account.error })}</p>
      )}
      {isPaper && paperStream.quotesAvailable === false && (
        <p className="sf-notice" data-tone="warn" role="status">{t('execSections.stream.noQuotes')}</p>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-x-8 gap-y-7">
        {/* Order outcomes */}
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h4 className="sf-subhead">{t('execSections.stream.ordersTitle', { n: orders.length })}</h4>
            {!isPaper && isNum(account.ordersTotal) && account.ordersTotal > orders.length && (
              <span className="text-[13px] text-ink-4">{t('execSections.stream.ordersTotal', { total: account.ordersTotal, n: orders.length })}</span>
            )}
          </div>
          {orders.length === 0 ? (
            <p className="sf-empty text-left">{loaded ? t('execSections.stream.noOrders') : t('execSections.stream.loading')}</p>
          ) : (
            <div className="sf-table-scroll max-h-[28rem] overflow-y-auto">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('execSections.stream.col.time')}</th>
                    <th>{t('execSections.stream.col.symbol')}</th>
                    <th className="num">{t('execSections.stream.col.qty')}</th>
                    <th>{t('execSections.stream.col.status')}</th>
                    <th>{isPaper ? t('execSections.stream.col.detail') : t('execSections.stream.col.purpose')}</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map(o => (
                    <tr key={o.id}>
                      <td className="text-ink-3 whitespace-nowrap">{time(o.time)}</td>
                      <td>
                        <span className={o.side === 'BUY' ? 'text-up font-semibold' : o.side === 'SELL' ? 'text-down font-semibold' : 'text-ink-3'}>
                          {o.side ?? '--'} {o.symbol}
                        </span>
                      </td>
                      <td className="num">
                        {num(o.qty)}
                        {!isPaper && o.executedQty !== null && o.executedQty !== o.qty && (
                          <span className="block text-[12px] text-ink-4">{t('execSections.stream.col.executed')} {o.executedQty}</span>
                        )}
                      </td>
                      <td>
                        <Tag tone={statusTone(o.status)}>{o.status}</Tag>
                      </td>
                      <td className="text-[13px] text-ink-3 break-words max-w-[16rem]">
                        {isPaper ? o.detail ?? '--' : [o.purpose, o.detail].filter(Boolean).join(' · ') || '--'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Fills */}
        <div className="min-w-0 space-y-2 xl:border-l xl:border-line xl:pl-8">
          <h4 className="sf-subhead">{t('execSections.stream.fillsTitle', { n: fills.length })}</h4>
          {fills.length === 0 ? (
            <p className="sf-empty text-left">{loaded ? t('execSections.stream.noFills') : t('execSections.stream.loading')}</p>
          ) : (
            <div className="sf-table-scroll max-h-[28rem] overflow-y-auto">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('execSections.stream.col.time')}</th>
                    <th>{t('execSections.stream.col.symbol')}</th>
                    <th className="num">{t('execSections.stream.col.qty')}</th>
                    <th className="num">{t('execSections.stream.col.price')}</th>
                    <th className="num">{t('execSections.stream.col.notional')}</th>
                    <th className="num">{t('execSections.stream.col.fee')}</th>
                    {isPaper ? (
                      <th className="num">{t('execSections.stream.col.slippage')}</th>
                    ) : (
                      <>
                        <th className="num">{t('execSections.stream.col.realized')}</th>
                        <th>{t('execSections.stream.col.liquidity')}</th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {fills.map(f => (
                    <tr key={f.id}>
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
                      {isPaper ? (
                        <td className="num text-ink-3">{isNum(f.slippageBps) ? f.slippageBps.toFixed(2) : '--'}</td>
                      ) : (
                        <>
                          <td className={`num ${f.realizedPnl === null || f.realizedPnl === 0 ? 'text-ink-3' : f.realizedPnl > 0 ? 'text-up' : 'text-down'}`}>
                            {f.realizedPnl === null ? '--' : f.realizedPnl}
                          </td>
                          <td className="text-ink-3">
                            {f.maker === null ? '--' : f.maker ? t('execSections.stream.maker') : t('execSections.stream.taker')}
                          </td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </section>
  );
};
