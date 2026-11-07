import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { NewsItem, MarketSymbol } from '../types';
import { formatUsdt, formatCompactUsd, formatPercent, formatBps } from '../utils/math';
import {
  Activity,
  Globe,
  Radio,
  TrendingUp,
  TrendingDown,
  Layers,
  Flame,
  Clock,
  ExternalLink,
  Filter,
} from 'lucide-react';
import { useI18n } from '../i18n';

export const MarketRadar: React.FC = () => {
  const { marketSnapshots, news, selectedSymbol, setSelectedSymbol } = useSigForge();
  const { t } = useI18n();
  const [selectedCategory, setSelectedCategory] = useState<string>('all');

  // The backend default ticker list = core 10 of the crypto 20 index (CHG-2026-11-013).
  const symbols = Object.keys(marketSnapshots) as MarketSymbol[];

  const filteredNews = selectedCategory === 'all'
    ? news
    : news.filter(n => n.category === selectedCategory);

  const getSentimentBadge = (sentiment: NewsItem['sentiment'], score: number) => {
    switch (sentiment) {
      case 'BULLISH':
        return (
          <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-emerald-950 text-emerald-400 border border-emerald-800">
            +{score.toFixed(2)} {t('radar.news.sentiment.BULLISH')}
          </span>
        );
      case 'BEARISH':
        return (
          <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-rose-950 text-rose-400 border border-rose-800">
            {score.toFixed(2)} {t('radar.news.sentiment.BEARISH')}
          </span>
        );
      case 'NEUTRAL':
        return (
          <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-slate-800 text-slate-300 border border-slate-700">
            {score > 0 ? `+${score.toFixed(2)}` : score.toFixed(2)} {t('radar.news.sentiment.NEUTRAL')}
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Cross-Market Derivatives Comparison Grid */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex items-center justify-between pb-3 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <h3 className="font-extrabold text-sm text-slate-100">
              {t('radar.derivatives.title')}
            </h3>
          </div>
          <span className="text-xs font-mono text-slate-400">{t('radar.derivatives.feed')}</span>
        </div>

        <div className="overflow-x-auto mt-3">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                <th className="pb-2">{t('radar.derivatives.col.asset')}</th>
                <th className="pb-2">{t('radar.derivatives.col.lastPrice')}</th>
                <th className="pb-2">{t('radar.derivatives.col.change24h')}</th>
                <th className="pb-2">{t('radar.derivatives.col.funding8h')}</th>
                <th className="pb-2">{t('radar.derivatives.col.openInterest')}</th>
                <th className="pb-2">{t('radar.derivatives.col.oiDelta')}</th>
                <th className="pb-2">{t('radar.derivatives.col.basis')}</th>
                <th className="pb-2">{t('radar.derivatives.col.liquidations')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {symbols.map(sym => {
                // Rows render "--" until real data for the symbol arrived.
                const snap = marketSnapshots[sym];
                const isSelected = selectedSymbol === sym;
                const change = snap?.change24hPct ?? null;
                const funding = snap?.fundingRate8h ?? null;
                const oiDelta = snap?.openInterestDelta24h ?? null;
                const liq = snap?.liquidation24h ?? null;
                const isPositive = change !== null && change >= 0;
                const decimals = sym === 'DOGE/USDT' ? 4 : sym === 'XRP/USDT' ? 3 : 1;

                return (
                  <tr
                    key={sym}
                    onClick={() => setSelectedSymbol(sym)}
                    className={`cursor-pointer transition-colors ${
                      isSelected ? 'bg-cyan-950/20 text-cyan-300' : 'hover:bg-slate-900/50'
                    }`}
                  >
                    <td className="py-3 font-bold text-slate-100 flex items-center space-x-2">
                      <span>{sym}</span>
                      {isSelected && (
                        <span className="w-1.5 h-1.5 rounded-full bg-cyan-400"></span>
                      )}
                    </td>
                    <td className="py-3 text-slate-200">{formatUsdt(snap?.lastPrice, decimals)}</td>
                    <td className={`py-3 font-bold ${change === null ? 'text-slate-500' : isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {formatPercent(change)}
                    </td>
                    <td className="py-3">
                      <span className={funding !== null && funding > 0.00012 ? 'text-amber-400 font-bold' : 'text-slate-300'}>
                        {funding !== null ? `${(funding * 100).toFixed(4)}%` : '--'}
                      </span>
                    </td>
                    <td className="py-3 text-slate-300">{formatCompactUsd(snap?.openInterestUsd)}</td>
                    <td className={`py-3 font-bold ${oiDelta === null ? 'text-slate-500' : oiDelta >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {formatPercent(oiDelta)}
                    </td>
                    <td className="py-3 text-cyan-400 font-bold">{formatBps(snap?.basisBps)}</td>
                    <td className="py-3 text-slate-300">
                      {liq ? (
                        <div className="flex items-center space-x-1.5">
                          <span className="text-emerald-400">${(liq.longsUsd / 1_000_000).toFixed(1)}M {t('radar.derivatives.long')}</span>
                          <span className="text-slate-600">/</span>
                          <span className="text-rose-400">${(liq.shortsUsd / 1_000_000).toFixed(1)}M {t('radar.derivatives.short')}</span>
                        </div>
                      ) : (
                        <span className="text-slate-500">--</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Real-time Narrative & News Intelligence */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Globe className="w-4 h-4 text-cyan-400" />
            <h3 className="font-extrabold text-sm text-slate-100">
              {t('radar.news.title')}
            </h3>
          </div>

          {/* Category filter */}
          <div className="flex items-center space-x-1.5 text-xs font-mono">
            {[
              { id: 'all', label: t('radar.news.cat.all') },
              { id: 'etf', label: t('radar.news.cat.etf') },
              { id: 'crypto_fast', label: t('radar.news.cat.crypto_fast') },
              { id: 'macro_fed', label: t('radar.news.cat.macro_fed') },
              { id: 'regulatory', label: t('radar.news.cat.regulatory') },
            ].map(cat => (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-2.5 py-1 rounded text-xs transition-all ${
                  selectedCategory === cat.id
                    ? 'bg-cyan-600 text-slate-950 font-bold'
                    : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>
        </div>

        {/* News Items List */}
        <div className="space-y-3">
          {filteredNews.length === 0 && (
            <div className="py-8 flex flex-col items-center gap-2 text-xs text-slate-500">
              <Radio className="w-4 h-4 text-slate-600" />
              <span>{t('radar.news.empty')}</span>
            </div>
          )}
          {filteredNews.map(item => (
            <div
              key={item.id}
              className="p-3.5 bg-slate-950/70 border border-slate-800/80 rounded-xl hover:border-slate-700 transition-all flex flex-wrap items-center justify-between gap-3"
            >
              <div className="space-y-1 max-w-2xl">
                <div className="flex items-center space-x-2 text-[11px] font-mono text-slate-400">
                  <span className="font-bold text-cyan-400">{item.source}</span>
                  <span>•</span>
                  <span>{item.timeAgo}</span>
                  <span>•</span>
                  <span className="uppercase text-slate-400">{item.category.replace('_', ' ')}</span>
                </div>
                <h4 className="font-bold text-sm text-slate-100">{item.title}</h4>
              </div>

              <div className="flex items-center space-x-3">
                {getSentimentBadge(item.sentiment, item.score)}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
