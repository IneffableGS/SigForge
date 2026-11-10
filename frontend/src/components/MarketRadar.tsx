import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { NewsItem, MarketSymbol } from '../types';
import { formatUsdt, formatCompactUsd, formatPercent, formatBps } from '../utils/math';
import { useI18n } from '../i18n';
import { Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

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
          <Tag tone="up">
            +{score.toFixed(2)} {t('radar.news.sentiment.BULLISH')}
          </Tag>
        );
      case 'BEARISH':
        return (
          <Tag tone="down">
            {score.toFixed(2)} {t('radar.news.sentiment.BEARISH')}
          </Tag>
        );
      case 'NEUTRAL':
        return (
          <Tag>
            {score > 0 ? `+${score.toFixed(2)}` : score.toFixed(2)} {t('radar.news.sentiment.NEUTRAL')}
          </Tag>
        );
    }
  };

  return (
    <div className="space-y-7">
      {/* Cross-market derivatives comparison */}
      <Panel title={t('radar.derivatives.title')} meta={t('radar.derivatives.feed')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('radar.derivatives.col.asset')}</th>
                <th className="num">{t('radar.derivatives.col.lastPrice')}</th>
                <th className="num">{t('radar.derivatives.col.change24h')}</th>
                <th className="num">{t('radar.derivatives.col.funding8h')}</th>
                <th className="num">{t('radar.derivatives.col.openInterest')}</th>
                <th className="num">{t('radar.derivatives.col.oiDelta')}</th>
                <th className="num">{t('radar.derivatives.col.basis')}</th>
                <th className="num">{t('radar.derivatives.col.liquidations')}</th>
              </tr>
            </thead>
            <tbody>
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
                    data-current={isSelected ? '' : undefined}
                    className="cursor-pointer"
                  >
                    <td className="font-medium text-ink">{sym}</td>
                    <td className="num">{formatUsdt(snap?.lastPrice, decimals)}</td>
                    <td className={`num font-medium ${change === null ? 'text-ink-4' : isPositive ? 'text-up' : 'text-down'}`}>
                      {formatPercent(change)}
                    </td>
                    <td className={`num ${funding !== null && funding > 0.00012 ? 'text-warn font-medium' : ''}`}>
                      {funding !== null ? `${(funding * 100).toFixed(4)}%` : '--'}
                    </td>
                    <td className="num">{formatCompactUsd(snap?.openInterestUsd)}</td>
                    <td className={`num font-medium ${oiDelta === null ? 'text-ink-4' : oiDelta >= 0 ? 'text-up' : 'text-down'}`}>
                      {formatPercent(oiDelta)}
                    </td>
                    <td className="num">{formatBps(snap?.basisBps)}</td>
                    <td className="num">
                      {liq ? (
                        <>
                          <span className="text-up">${(liq.longsUsd / 1_000_000).toFixed(1)}M {t('radar.derivatives.long')}</span>
                          <span className="text-ink-4"> / </span>
                          <span className="text-down">${(liq.shortsUsd / 1_000_000).toFixed(1)}M {t('radar.derivatives.short')}</span>
                        </>
                      ) : (
                        <span className="text-ink-4">--</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Real-time narrative and news intelligence */}
      <Panel
        title={t('radar.news.title')}
        actions={
          <div className="sf-seg">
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
                aria-pressed={selectedCategory === cat.id}
              >
                {cat.label}
              </button>
            ))}
          </div>
        }
      >
        {filteredNews.length === 0 && (
          <div className="sf-empty">{t('radar.news.empty')}</div>
        )}
        <ul className="sf-rows">
          {filteredNews.map(item => (
            <li
              key={item.id}
              className="py-3 first:pt-0 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="space-y-1 max-w-2xl min-w-0">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[13px] text-ink-3">
                  <span className="font-medium text-tide">{item.source}</span>
                  <span>{item.timeAgo}</span>
                  <span>{item.category.replace('_', ' ')}</span>
                </div>
                <h4 className="sf-subhead">{item.title}</h4>
              </div>

              <div className="flex items-center gap-3">
                {getSentimentBadge(item.sentiment, item.score)}
              </div>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
};
