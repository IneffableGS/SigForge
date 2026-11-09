import React, { useState, useEffect, useCallback } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import { Clock, TrendingUp, TrendingDown, RefreshCw, Zap, ShieldAlert, ArrowUpRight } from 'lucide-react';
import { formatUsdt, formatNum, isNum } from '../utils/math';
import { apiFetch } from '../utils/api';
import { usePolling } from '../hooks/usePolling';
import { useI18n } from '../i18n';
import { Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

interface FundingRateData {
  symbol: string;
  markPrice: number;
  indexPrice: number;
  fundingRate8h: number;
  fundingRateAnnualizedPct: number;
  nextFundingTime: number;
  countdownMs: number;
  interestRate: number;
}

export const BinanceFundingRateWidget: React.FC = () => {
  const { selectedSymbol, setSelectedSymbol, currentSnapshot } = useSigForge();
  const { t } = useI18n();
  const [rates, setRates] = useState<FundingRateData[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [lastUpdated, setLastUpdated] = useState<number>(Date.now());
  const [countdownStr, setCountdownStr] = useState<string>('00:00:00');

  // Stable identity: usePolling restarts whenever the task changes.
  const fetchRates = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/funding-rates');
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.fundingRates) && data.fundingRates.length > 0) {
          setRates(data.fundingRates);
          setLastUpdated(Date.now());
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // Network poll every 5 s while visible; paused while the tab is hidden.
  usePolling(fetchRates, 5000);

  // Update countdown every second
  useEffect(() => {
    const timer = setInterval(() => {
      // Binance funding times: 00:00, 08:00, 16:00 UTC
      const now = new Date();
      const currentUtcHours = now.getUTCHours();
      let nextTargetHour = 8;
      if (currentUtcHours >= 16) {
        nextTargetHour = 24; // next day 00:00
      } else if (currentUtcHours >= 8) {
        nextTargetHour = 16;
      }

      const nextSettlementUtc = new Date(Date.UTC(
        now.getUTCFullYear(),
        now.getUTCMonth(),
        nextTargetHour === 24 ? now.getUTCDate() + 1 : now.getUTCDate(),
        nextTargetHour === 24 ? 0 : nextTargetHour,
        0,
        0
      ));

      const diffMs = Math.max(0, nextSettlementUtc.getTime() - Date.now());
      const hours = Math.floor(diffMs / 3600000);
      const minutes = Math.floor((diffMs % 3600000) / 60000);
      const seconds = Math.floor((diffMs % 60000) / 1000);

      setCountdownStr(
        `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`
      );
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  const cleanSelected = selectedSymbol.replace('/', '');
  // Prefer the funding endpoint; otherwise fall back to the live ticker snapshot.
  // Missing values stay null and render as "--" (never a seeded rate).
  const fromFeed = rates.find(r => r.symbol === cleanSelected);
  const snapRate = currentSnapshot?.fundingRate8h ?? null;
  const activeRate: {
    fundingRate8h: number | null;
    fundingRateAnnualizedPct: number | null;
    markPrice: number | null;
    indexPrice: number | null;
  } = fromFeed
    ? fromFeed
    : {
        fundingRate8h: snapRate,
        fundingRateAnnualizedPct: isNum(snapRate) ? snapRate * 3 * 365 * 100 : null,
        markPrice: currentSnapshot?.markPrice ?? null,
        indexPrice: currentSnapshot?.indexPrice ?? null,
      };

  const hasRate = isNum(activeRate.fundingRate8h);
  const isPositive = hasRate && (activeRate.fundingRate8h as number) >= 0;
  const rateTone = !hasRate ? 'text-ink-4' : isPositive ? 'text-up' : 'text-down';

  return (
    <Panel
      title={t('funding.title')}
      meta={t('funding.subtitle')}
      badge={<Tag>Binance Futures fapi</Tag>}
      actions={
        <>
          <span className="flex items-baseline gap-1.5 text-xs text-ink-3 whitespace-nowrap">
            <Clock className="w-3.5 h-3.5 self-center text-ink-4" aria-hidden="true" />
            <span>{t('funding.countdown')}</span>
            <span className="font-semibold text-ink tabular-nums">{countdownStr}</span>
          </span>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              fetchRates().finally(() => setLoading(false));
            }}
            className="sf-btn sf-btn-secondary sf-btn-sm w-8 px-0"
            title={t('funding.refresh')}
            aria-label={t('funding.refresh')}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </>
      }
    >
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* The selected symbol: its rate is the figure this panel is about */}
        <div className="lg:col-span-1 lg:pr-6 lg:border-r border-line flex flex-col gap-4">
          <div>
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="text-ink-3">{t('funding.currentSymbol')}</span>
              <span className="font-semibold text-tide">{selectedSymbol}</span>
            </div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className={`text-[28px] leading-none font-semibold tabular-nums tracking-tight ${rateTone}`}>
                {hasRate ? `${((activeRate.fundingRate8h as number) * 100).toFixed(4)}%` : '--'}
              </span>
              <span className="text-xs text-ink-4">/ 8h</span>
            </div>
            <div className="mt-2 flex items-baseline gap-2 text-xs">
              <span className="text-ink-3">{t('funding.apr')}</span>
              <span className={`font-semibold tabular-nums ${rateTone}`}>
                {isNum(activeRate.fundingRateAnnualizedPct) && activeRate.fundingRateAnnualizedPct >= 0 ? '+' : ''}
                {formatNum(activeRate.fundingRateAnnualizedPct, 2, '%')}
              </span>
            </div>
          </div>

          <dl className="sf-kv text-xs pt-3 border-t border-line">
            <dt>{t('funding.direction')}</dt>
            <dd className={rateTone}>{!hasRate ? '--' : isPositive ? t('funding.longsPay') : t('funding.shortsPay')}</dd>
            <dt>{t('funding.markPrice')}</dt>
            <dd>{formatUsdt(activeRate.markPrice)}</dd>
            <dt>{t('funding.indexPrice')}</dt>
            <dd>{formatUsdt(activeRate.indexPrice)}</dd>
          </dl>

          <p className="mt-auto pt-3 border-t border-line text-[12px] text-ink-4 flex flex-wrap justify-between gap-x-3 gap-y-1">
            <span>{t('funding.frequency')}</span>
            <span>{t('funding.realData')}</span>
          </p>
        </div>

        {/* Six majors, one ruled row each; choosing a row switches the cockpit's symbol */}
        <ul className="lg:col-span-3 sf-rows" aria-label={t('funding.title')}>
          {[
            { sym: 'BTC/USDT', clean: 'BTCUSDT', name: 'Bitcoin' },
            { sym: 'ETH/USDT', clean: 'ETHUSDT', name: 'Ethereum' },
            { sym: 'SOL/USDT', clean: 'SOLUSDT', name: 'Solana' },
            { sym: 'BNB/USDT', clean: 'BNBUSDT', name: 'BNB' },
            { sym: 'DOGE/USDT', clean: 'DOGEUSDT', name: 'Dogecoin' },
            { sym: 'XRP/USDT', clean: 'XRPUSDT', name: 'Ripple XRP' },
          ].map(item => {
            const data = rates.find(r => r.symbol === item.clean);
            const rate8h = data && isNum(data.fundingRate8h) ? data.fundingRate8h : null;
            const apr = data && isNum(data.fundingRateAnnualizedPct) ? data.fundingRateAnnualizedPct : null;
            const isSelected = selectedSymbol === item.sym;
            const pos = rate8h !== null && rate8h >= 0;
            const tone = rate8h === null ? 'text-ink-4' : pos ? 'text-up' : 'text-down';
            const aprText = apr !== null ? `${apr >= 0 ? '+' : ''}${apr.toFixed(1)}% APR` : '-- APR';
            const markText = t('funding.mark', { price: data ? formatUsdt(data.markPrice) : '--' });

            return (
              <li key={item.sym}>
                <button
                  type="button"
                  onClick={() => setSelectedSymbol(item.sym as MarketSymbol)}
                  aria-pressed={isSelected}
                  className="w-full grid grid-cols-[minmax(0,1fr)_auto_auto] sm:grid-cols-[minmax(7rem,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.4fr)_auto] items-baseline gap-x-4 px-3 py-2.5 rounded-md text-left text-xs transition-colors hover:bg-hover aria-pressed:bg-tide-soft"
                >
                  <span className="min-w-0">
                    <span className="block font-semibold text-ink">{item.sym}</span>
                    <span className="block text-[12px] text-ink-4">{item.name}</span>
                    <span className="block sm:hidden text-[12px] text-ink-3 tabular-nums">{markText}</span>
                  </span>
                  <span className="text-right">
                    <span className={`block text-[13px] font-semibold tabular-nums ${tone}`}>
                      {rate8h !== null ? `${(rate8h * 100).toFixed(4)}%` : '--'}
                    </span>
                    <span className={`block sm:hidden text-[12px] tabular-nums ${tone}`}>{aprText}</span>
                  </span>
                  <span className={`hidden sm:block text-right text-[12px] tabular-nums ${tone}`}>{aprText}</span>
                  <span className="hidden sm:block text-right text-[12px] text-ink-3 tabular-nums">{markText}</span>
                  <span className={`text-[12px] ${isSelected ? 'text-tide font-semibold' : 'text-ink-3'}`}>{t('funding.switch')}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </Panel>
  );
};
