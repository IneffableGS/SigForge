import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useSigForge } from '../context/SigForgeContext';
import { enrichKlinesWithIndicators } from '../utils/math';
import { formatCompactUsd, formatPercent } from '../utils/math';
import { apiFetch } from '../utils/api';
import { SourceHealthPanel } from './SourceHealthPanel';
import { useI18n } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Tag } from './ui/Tag';

interface DataLayersPayload {
  available: boolean;
  symbol?: string;
  timeframe?: string;
  analysis_venue?: string | null;
  bar_count?: number;
  ohlcv_tail?: { timestamp: number; open: number; high: number; low: number; close: number; volume: number }[];
  funding_rate?: number | null;
  open_interest?: number | null;
  mark_price?: number | null;
  orderflow?: Record<string, number | string> | null;
  fear_greed_index?: number | null;
  onchain?: Record<string, unknown> | null;
  news?: { title: string; url?: string; source?: string; published_at?: string; impact_hint?: string }[];
  news_count?: number;
  source?: string;
  detail?: string;
}

const fmt = (v: number | null | undefined, digits = 2): string =>
  // Fixed en-US grouping: numeric display never depends on the UI or browser language.
  v === null || v === undefined ? '--' : v.toLocaleString('en-US', { maximumFractionDigits: digits });

export const DataLayersView: React.FC = () => {
  const { selectedSymbol } = useSigForge();
  const { t, formatTime } = useI18n();
  const [data, setData] = useState<DataLayersPayload | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/data-layers?symbol=${encodeURIComponent(selectedSymbol)}`);
      const contentType = res.headers.get('content-type') ?? '';
      if (!contentType.includes('application/json')) {
        setData({ available: false, detail: t('dataLayers.backendUnreachable') });
      } else {
        setData(res.ok ? await res.json() : { available: false, detail: `HTTP ${res.status}` });
      }
    } catch (exc) {
      setData({ available: false, detail: String(exc) });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedSymbol]);

  const flow = data?.orderflow ?? null;
  const enriched = data?.ohlcv_tail ? enrichKlinesWithIndicators(data.ohlcv_tail) : [];
  const last = enriched.length ? enriched[enriched.length - 1] : null;
  const whaleImb = flow ? Number(flow.whale_imbalance ?? 0) : 0;
  const fundingPct = data?.funding_rate !== null && data?.funding_rate !== undefined ? data.funding_rate * 100 : null;

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('dataLayers.title')}
        lede={t('dataLayers.subtitle', { symbol: selectedSymbol })}
        actions={
          <button
            onClick={load}
            disabled={loading}
            className="sf-btn sf-btn-secondary"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t('dataLayers.refresh')}</span>
          </button>
        }
      />

      <SourceHealthPanel />

      {data && !data.available && (
        <div className="sf-notice" data-tone="down">
          {data.detail ? t('dataLayers.unavailableDetail', { detail: data.detail }) : t('dataLayers.unavailable')}
        </div>
      )}

      {data?.available && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Panel title={t('dataLayers.ohlcv')} badge={(data.analysis_venue ?? data.timeframe) ? <Tag>{data.analysis_venue ?? data.timeframe}</Tag> : undefined}>
            <p className="text-xs text-ink-3 mb-2">
              {t('dataLayers.barsLine', { n: data.bar_count ?? 0 })}<span className="text-ink tabular-nums">{fmt(last?.close)}</span>
            </p>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead><tr><th>{t('dataLayers.col.time')}</th><th className="num">{t('dataLayers.col.close')}</th><th className="num">{t('dataLayers.col.volume')}</th></tr></thead>
                <tbody>
                  {(data.ohlcv_tail ?? []).slice(-5).map(b => (
                    <tr key={b.timestamp}>
                      <td className="text-ink-3 tabular-nums">{formatTime(b.timestamp)}</td>
                      <td className="num text-ink tabular-nums">{fmt(b.close)}</td>
                      <td className="num text-ink-3 tabular-nums">{formatCompactUsd(b.volume)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title={t('dataLayers.indicators')}>
            {last ? (
              <dl className="sf-kv">
                <dt>MA20</dt><dd>{fmt(last.ma20)}</dd>
                <dt>MA50</dt><dd>{fmt(last.ma50)}</dd>
                <dt>RSI14</dt><dd>{fmt(last.rsi, 1)}</dd>
              </dl>
            ) : (
              <div className="sf-empty">{t('dataLayers.insufficientBars')}</div>
            )}
            <p className="text-xs text-ink-3 mt-4">
              {t('dataLayers.fearGreed')}<span className="text-ink-2 tabular-nums">{data.fear_greed_index ?? '--'}</span>
            </p>
          </Panel>

          <Panel title={t('dataLayers.news')} badge={<Tag>{t('dataLayers.newsItems', { n: data.news_count ?? 0 })}</Tag>}>
            {(data.news ?? []).length === 0 ? (
              <div className="sf-empty">{t('dataLayers.noNews')}</div>
            ) : (
              <ul className="sf-rows text-xs">
                {(data.news ?? []).slice(-5).reverse().map((n, i) => (
                  <li key={i} className="flex items-start justify-between gap-3 py-2">
                    <span className="text-ink-2 min-w-0 break-words">{n.title}</span>
                    {n.impact_hint ? (
                      <Tag tone={n.impact_hint === 'high' ? 'down' : 'neutral'} className="shrink-0">{n.impact_hint}</Tag>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title={t('dataLayers.flow')} badge={<Tag>{flow ? String(flow.source ?? '') : t('dataLayers.noFlow')}</Tag>}>
            <dl className="sf-kv">
              <dt>{t('dataLayers.funding8h')}</dt>
              <dd className={fundingPct === null ? 'text-ink-4' : fundingPct >= 0 ? 'text-up' : 'text-down'}>{fundingPct === null ? '--' : formatPercent(fundingPct)}</dd>
              <dt>{t('dataLayers.openInterest')}</dt>
              <dd>{fmt(data.open_interest)}</dd>
              <dt>{t('dataLayers.takerBuy')}</dt>
              <dd className="text-up">{formatCompactUsd(Number(flow?.taker_buy_notional ?? 0))}</dd>
              <dt>{t('dataLayers.takerSell')}</dt>
              <dd className="text-down">{formatCompactUsd(Number(flow?.taker_sell_notional ?? 0))}</dd>
            </dl>
          </Panel>

          <Panel title={t('dataLayers.whale')} badge={<Tag>{flow ? `≥ ${formatCompactUsd(Number(flow.whale_threshold_usdt ?? 0))}` : t('dataLayers.noFlow')}</Tag>}>
            {flow && Number(flow.whale_trade_count ?? 0) >= 0 ? (
              <>
                <dl className="sf-kv">
                  <dt>{t('dataLayers.whaleTrades')}</dt><dd>{fmt(Number(flow.whale_trade_count ?? 0), 0)}</dd>
                  <dt>{t('dataLayers.whaleBuy')}</dt><dd className="text-up">{formatCompactUsd(Number(flow.whale_buy_notional ?? 0))}</dd>
                  <dt>{t('dataLayers.whaleSell')}</dt><dd className="text-down">{formatCompactUsd(Number(flow.whale_sell_notional ?? 0))}</dd>
                </dl>
                <div className="text-xs text-ink-3 mt-4 mb-1.5">{t('dataLayers.imbalance')}</div>
                <div className="h-2 rounded-full bg-inset overflow-hidden">
                  <div
                    className={`h-full w-full origin-left ${whaleImb >= 0 ? 'bg-up' : 'bg-down'}`}
                    style={{ transform: `scaleX(${Math.min(Math.abs(whaleImb), 1)})` }}
                  />
                </div>
              </>
            ) : (
              <div className="sf-empty">{t('dataLayers.noWhale')}</div>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
};
