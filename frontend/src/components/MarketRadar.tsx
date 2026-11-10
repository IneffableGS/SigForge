import React from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import { formatUsdt, formatCompactUsd, formatPercent, formatBps } from '../utils/math';
import { useI18n } from '../i18n';
import { Panel } from './ui/Panel';

export const MarketRadar: React.FC = () => {
  const { marketSnapshots, selectedSymbol, setSelectedSymbol } = useSigForge();
  const { t } = useI18n();
  // The backend default ticker list = core 10 of the crypto 20 index (CHG-2026-11-013).
  const symbols = Object.keys(marketSnapshots) as MarketSymbol[];

  // The news panel that stood under this table had no data source (the news list was never filled), so it is gone.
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

    </div>
  );
};
