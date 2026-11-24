import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { apiFetch } from '../utils/api';
import { parseFillAttribution, type FillAttribution } from '../utils/fillAttribution';
import { formatUsdt } from '../utils/math';
import { useI18n, type MessageKey } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem, type ReadoutTone } from './ui/Readout';
import { Tag } from './ui/Tag';

// 交易归因（#/models/attribution）：实验交易器的真实成交，按交易簿与合约归因（GET /api/experimental/{env}/attribution，
// CHG-2026-11-063）。严格与顶部主网/模拟环境锁定，禁止跨环境混查。

const signed = (v: number | null | undefined, d = 2) =>
  typeof v === 'number' && Number.isFinite(v) ? `${v > 0 ? '+' : ''}${formatUsdt(v, d)}` : '--';
const tone = (v: number | null | undefined): ReadoutTone | undefined =>
  typeof v !== 'number' || !Number.isFinite(v) ? 'muted' : v > 0 ? 'up' : v < 0 ? 'down' : undefined;
const cellTone = (v: number) => (v > 0 ? 'text-up' : v < 0 ? 'text-down' : 'text-ink-3');
const qty = (v: number) => (v === 0 ? '--' : v.toLocaleString('en-US', { maximumFractionDigits: 6 }));

export const AttributionView: React.FC<{ embedded?: boolean }> = ({ embedded = false }) => {
  const { t, formatDateTime } = useI18n();
  const { environment } = useSigForge();
  const env: 'demo' | 'mainnet' = environment === 'mainnet' ? 'mainnet' : 'demo';
  const [data, setData] = useState<FillAttribution | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/experimental/${env}/attribution`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(parseFillAttribution(await res.json()));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [env]);

  useEffect(() => {
    void load();
  }, [load]);

  const totals = data?.totals ?? null;
  const day = (ms: number | null | undefined) => (typeof ms === 'number' ? formatDateTime(ms, false) : '--');

  const summaryContent = (
    <>
      {error && (
        <div className="sf-notice" data-tone="down" role="alert">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="break-all min-w-0">{t('attribution.requestFailed', { error })}</span>
        </div>
      )}
      <Readout label={t('attribution.title')}>
        <ReadoutItem lead label={t('attribution.rail.realized')} value={signed(totals?.realized_pnl_usdt)} tone={tone(totals?.realized_pnl_usdt)} />
        <ReadoutItem
          label={t('attribution.rail.fees')}
          value={totals ? formatUsdt(totals.fees_usdt, 4) : '--'}
          note={totals && totals.other_fee_fills > 0 ? t('attribution.rail.feesOther', { n: totals.other_fee_fills }) : undefined}
        />
        <ReadoutItem label={t('attribution.rail.net')} value={signed(totals?.net_usdt)} tone={tone(totals?.net_usdt)} />
        <ReadoutItem
          label={t('attribution.rail.fills')}
          value={totals ? totals.fills : '--'}
          note={data?.sinceMs ? t('attribution.rail.period', { from: day(data.sinceMs), to: day(data.untilMs) }) : undefined}
        />
        <ReadoutItem label={t('attribution.rail.notional')} value={totals ? formatUsdt(totals.notional_usdt) : '--'} />
      </Readout>
    </>
  );

  return (
    <div className="space-y-6">
      {embedded ? (
        <Panel
          title={t('attribution.title')}
          actions={
            <button type="button" onClick={() => void load()} disabled={loading} className="sf-btn sf-btn-secondary">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{loading ? t('attribution.loading') : t('attribution.refresh')}</span>
            </button>
          }
        >
          {summaryContent}
        </Panel>
      ) : (
        <ScreenHead
          title={t('attribution.title')}
          lede={t('attribution.lede')}
          actions={
            <>
              <Tag tone={env === 'mainnet' ? 'down' : 'warn'}>{t(`attribution.env.${env}`)}</Tag>
              <button type="button" onClick={() => void load()} disabled={loading} className="sf-btn sf-btn-secondary">
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
                <span>{loading ? t('attribution.loading') : t('attribution.refresh')}</span>
              </button>
            </>
          }
        >
          {summaryContent}
        </ScreenHead>
      )}

      {data && !totals && !error ? (
        <p className="sf-empty text-left">{t('attribution.empty')}</p>
      ) : (
        <>
          <Panel title={t('attribution.book.title')} meta={t('attribution.book.meta')}>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('attribution.book.col.book')}</th>
                    <th>{t('attribution.book.col.symbols')}</th>
                    <th className="num">{t('attribution.book.col.fills')}</th>
                    <th className="num">{t('attribution.book.col.notional')}</th>
                    <th className="num">{t('attribution.book.col.realized')}</th>
                    <th className="num">{t('attribution.book.col.fees')}</th>
                    <th className="num">{t('attribution.book.col.net')}</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.byBook ?? []).map(b => (
                    <tr key={b.book}>
                      <td className="font-semibold text-ink whitespace-nowrap">{t(`attribution.book.name.${b.book}` as MessageKey)}</td>
                      <td className="text-[13px] text-ink-3 min-w-[14rem] max-w-[32rem] whitespace-normal">{b.symbols.join(', ')}</td>
                      <td className="num">{b.fills}</td>
                      <td className="num">{formatUsdt(b.notional_usdt)}</td>
                      <td className={`num ${cellTone(b.realized_pnl_usdt)}`}>{signed(b.realized_pnl_usdt, 4)}</td>
                      <td className="num text-ink-3">{formatUsdt(b.fees_usdt, 4)}</td>
                      <td className={`num font-semibold ${cellTone(b.net_usdt)}`}>{signed(b.net_usdt, 4)}</td>
                    </tr>
                  ))}
                  {!data?.byBook.length && (
                    <tr>
                      <td colSpan={7} className="text-ink-4">--</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title={t('attribution.symbol.title')} meta={t('attribution.symbol.meta')}>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('attribution.symbol.col.symbol')}</th>
                    <th>{t('attribution.symbol.col.book')}</th>
                    <th className="num">{t('attribution.symbol.col.fills')}</th>
                    <th className="num">{t('attribution.symbol.col.buy')}</th>
                    <th className="num">{t('attribution.symbol.col.sell')}</th>
                    <th className="num">{t('attribution.symbol.col.notional')}</th>
                    <th className="num">{t('attribution.symbol.col.realized')}</th>
                    <th className="num">{t('attribution.symbol.col.fees')}</th>
                    <th className="num">{t('attribution.symbol.col.net')}</th>
                    <th>{t('attribution.symbol.col.last')}</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.bySymbol ?? []).map(r => (
                    <tr key={r.symbol}>
                      <td className="font-semibold text-ink">{r.symbol}</td>
                      <td className="text-[13px] text-ink-3 whitespace-nowrap">{t(`attribution.book.name.${r.book}` as MessageKey)}</td>
                      <td className="num">{r.fills}</td>
                      <td className="num">{qty(r.buy_qty)}</td>
                      <td className="num">{qty(r.sell_qty)}</td>
                      <td className="num">{formatUsdt(r.notional_usdt)}</td>
                      <td className={`num ${cellTone(r.realized_pnl_usdt)}`}>{signed(r.realized_pnl_usdt, 4)}</td>
                      <td className="num text-ink-3">{formatUsdt(r.fees_usdt, 4)}</td>
                      <td className={`num font-semibold ${cellTone(r.net_usdt)}`}>{signed(r.net_usdt, 4)}</td>
                      <td className="text-[13px] text-ink-3 whitespace-nowrap">{r.last_ms ? formatDateTime(r.last_ms) : '--'}</td>
                    </tr>
                  ))}
                  {!data?.bySymbol.length && (
                    <tr>
                      <td colSpan={10} className="text-ink-4">--</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}

      {!embedded && (
        <Panel title={t('attribution.notes.title')}>
          <ul className="sf-rows text-[13px] text-ink-2 leading-relaxed">
            <li className="py-2.5 first:pt-0">{t('attribution.notes.realized')}</li>
            <li className="py-2.5">{t('attribution.notes.sleeves')}</li>
            <li className="py-2.5">{t('attribution.notes.source')}</li>
            <li className="py-2.5 text-ink-3">{t('attribution.notes.production')}</li>
          </ul>
        </Panel>
      )}
    </div>
  );
};
