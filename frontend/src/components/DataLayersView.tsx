import React, { useEffect, useState } from 'react';
import { Database, Newspaper, Waves, Activity, Crosshair, RefreshCw } from 'lucide-react';
import { useSigForge } from '../context/SigForgeContext';
import { enrichKlinesWithIndicators } from '../utils/math';
import { formatCompactUsd, formatPercent } from '../utils/math';
import { apiFetch } from '../utils/api';
import { SourceHealthPanel } from './SourceHealthPanel';
import { useI18n } from '../i18n';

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

const Card: React.FC<{ title: string; icon: React.ElementType; children: React.ReactNode; badge?: string }> = ({ title, icon: Icon, children, badge }) => (
  <div className="bg-surface border border-slate-800 rounded-xl shadow-xl p-5">
    <div className="flex items-center justify-between mb-3">
      <div className="flex items-center space-x-2">
        <Icon className="w-4 h-4 text-cyan-400" />
        <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      </div>
      {badge && <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">{badge}</span>}
    </div>
    {children}
  </div>
);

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
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-100">{t('dataLayers.title')}</h2>
          <p className="text-xs text-slate-500">
            {t('dataLayers.subtitle', { symbol: selectedSymbol })}
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="flex items-center space-x-1 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          <span>{t('dataLayers.refresh')}</span>
        </button>
      </div>

      <SourceHealthPanel />

      {data && !data.available && (
        <div className="bg-red-950/40 border border-red-900 rounded-xl p-4 text-sm text-red-300">
          {data.detail ? t('dataLayers.unavailableDetail', { detail: data.detail }) : t('dataLayers.unavailable')}
        </div>
      )}

      {data?.available && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card title={t('dataLayers.ohlcv')} icon={Database} badge={data.analysis_venue ?? data.timeframe}>
            <div className="text-xs text-slate-400 mb-2">
              {t('dataLayers.barsLine', { n: data.bar_count ?? 0 })}<span className="text-slate-200 font-mono">{fmt(last?.close)}</span>
            </div>
            <table className="w-full text-xs">
              <thead><tr className="text-slate-500 text-left"><th className="pb-1">{t('dataLayers.col.time')}</th><th>{t('dataLayers.col.close')}</th><th>{t('dataLayers.col.volume')}</th></tr></thead>
              <tbody>
                {(data.ohlcv_tail ?? []).slice(-5).map(b => (
                  <tr key={b.timestamp} className="border-t border-slate-800/60">
                    <td className="py-1 font-mono text-slate-400">{formatTime(b.timestamp)}</td>
                    <td className="font-mono text-slate-200">{fmt(b.close)}</td>
                    <td className="font-mono text-slate-400">{formatCompactUsd(b.volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card title={t('dataLayers.indicators')} icon={Activity} badge={t('dataLayers.derived')}>
            {last ? (
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div><div className="text-slate-500">MA20</div><div className="font-mono text-slate-200">{fmt(last.ma20)}</div></div>
                <div><div className="text-slate-500">MA50</div><div className="font-mono text-slate-200">{fmt(last.ma50)}</div></div>
                <div><div className="text-slate-500">RSI14</div><div className="font-mono text-slate-200">{fmt(last.rsi, 1)}</div></div>
              </div>
            ) : (
              <div className="text-xs text-slate-500">{t('dataLayers.insufficientBars')}</div>
            )}
            <div className="text-xs text-slate-500 mt-3">
              {t('dataLayers.fearGreed')}<span className="text-slate-300 font-mono">{data.fear_greed_index ?? '--'}</span>
            </div>
          </Card>

          <Card title={t('dataLayers.news')} icon={Newspaper} badge={t('dataLayers.newsItems', { n: data.news_count ?? 0 })}>
            {(data.news ?? []).length === 0 ? (
              <div className="text-xs text-slate-500">{t('dataLayers.noNews')}</div>
            ) : (
              <ul className="space-y-1.5 text-xs">
                {(data.news ?? []).slice(-5).reverse().map((n, i) => (
                  <li key={i} className="flex items-start justify-between space-x-2">
                    <span className="text-slate-300 truncate">{n.title}</span>
                    {n.impact_hint ? (
                      <span className={`text-[11px] px-1.5 py-0.5 rounded-full shrink-0 ${n.impact_hint === 'high' ? 'bg-red-900/60 text-red-300' : 'bg-slate-800 text-slate-400'}`}>
                        {n.impact_hint}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title={t('dataLayers.flow')} icon={Waves} badge={flow ? String(flow.source ?? '') : t('dataLayers.noFlow')}>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div><div className="text-slate-500">{t('dataLayers.funding8h')}</div><div className={`font-mono ${fundingPct === null ? 'text-slate-500' : fundingPct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fundingPct === null ? '--' : formatPercent(fundingPct)}</div></div>
              <div><div className="text-slate-500">{t('dataLayers.openInterest')}</div><div className="font-mono text-slate-200">{fmt(data.open_interest)}</div></div>
              <div><div className="text-slate-500">{t('dataLayers.takerBuy')}</div><div className="font-mono text-emerald-400">{formatCompactUsd(Number(flow?.taker_buy_notional ?? 0))}</div></div>
              <div><div className="text-slate-500">{t('dataLayers.takerSell')}</div><div className="font-mono text-red-400">{formatCompactUsd(Number(flow?.taker_sell_notional ?? 0))}</div></div>
            </div>
          </Card>

          <Card title={t('dataLayers.whale')} icon={Crosshair} badge={flow ? `≥ ${formatCompactUsd(Number(flow.whale_threshold_usdt ?? 0))}` : t('dataLayers.noFlow')}>
            {flow && Number(flow.whale_trade_count ?? 0) >= 0 ? (
              <>
                <div className="grid grid-cols-3 gap-2 text-xs mb-3">
                  <div><div className="text-slate-500">{t('dataLayers.whaleTrades')}</div><div className="font-mono text-slate-200">{fmt(Number(flow.whale_trade_count ?? 0), 0)}</div></div>
                  <div><div className="text-slate-500">{t('dataLayers.whaleBuy')}</div><div className="font-mono text-emerald-400">{formatCompactUsd(Number(flow.whale_buy_notional ?? 0))}</div></div>
                  <div><div className="text-slate-500">{t('dataLayers.whaleSell')}</div><div className="font-mono text-red-400">{formatCompactUsd(Number(flow.whale_sell_notional ?? 0))}</div></div>
                </div>
                <div className="text-xs text-slate-500 mb-1">{t('dataLayers.imbalance')}</div>
                <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full ${whaleImb >= 0 ? 'bg-emerald-500' : 'bg-red-500'}`}
                    style={{ width: `${Math.min(Math.abs(whaleImb), 1) * 100}%` }}
                  />
                </div>
              </>
            ) : (
              <div className="text-xs text-slate-500">{t('dataLayers.noWhale')}</div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
