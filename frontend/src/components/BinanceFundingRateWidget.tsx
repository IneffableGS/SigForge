import React, { useState, useEffect, useCallback } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import { Clock, TrendingUp, TrendingDown, RefreshCw, Zap, ShieldAlert, ArrowUpRight } from 'lucide-react';
import { formatUsdt, formatNum, isNum } from '../utils/math';
import { apiFetch } from '../utils/api';
import { usePolling } from '../hooks/usePolling';
import { useI18n } from '../i18n';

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

  return (
    <div className="bg-surface border border-slate-800 rounded-xl p-4 sm:p-5 shadow-xl">
      {/* Widget Header */}
      <div className="flex flex-wrap items-center justify-between pb-3 border-b border-slate-800 gap-2">
        <div className="flex items-center space-x-2.5">
          <div className="w-8 h-8 rounded-lg bg-amber-500/10 border border-amber-500/30 flex items-center justify-center">
            <Zap className="w-4 h-4 text-amber-400" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h3 className="font-extrabold text-sm text-slate-100">{t('funding.title')}</h3>
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">
                Binance Futures fapi
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              {t('funding.subtitle')}
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3 text-xs font-mono">
          <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-300">
            <Clock className="w-3.5 h-3.5 text-cyan-400" />
            <span className="text-slate-400">{t('funding.countdown')}</span>
            <span className="font-bold text-cyan-400">{countdownStr}</span>
          </div>
          <button
            onClick={() => {
              setLoading(true);
              fetchRates().finally(() => setLoading(false));
            }}
            className="p-1.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-slate-200 transition-all"
            title={t('funding.refresh')}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* Main Row: Active Symbol Details + Multi-Asset Ticker Matrix */}
      <div className="mt-4 grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Active Symbol Highlight Card */}
        <div className="lg:col-span-1 lg:pr-5 lg:border-r border-slate-800 pb-4 lg:pb-0 border-b lg:border-b-0 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs font-mono">
              <span className="text-slate-400">{t('funding.currentSymbol')}</span>
              <span className="font-bold text-cyan-300">{selectedSymbol}</span>
            </div>

            <div className="mt-2 flex items-baseline space-x-2">
              <span
                className={`text-2xl font-black font-mono tracking-tight ${
                  !hasRate ? 'text-slate-500' : isPositive ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {hasRate ? `${((activeRate.fundingRate8h as number) * 100).toFixed(4)}%` : '--'}
              </span>
              <span className="text-xs font-mono text-slate-400">/ 8h</span>
            </div>

            <div className="mt-1 flex items-center space-x-2 text-xs font-mono">
              <span className="text-slate-400">{t('funding.apr')}</span>
              <span className={`font-bold ${!hasRate ? 'text-slate-500' : isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                {isNum(activeRate.fundingRateAnnualizedPct) && activeRate.fundingRateAnnualizedPct >= 0 ? '+' : ''}
                {formatNum(activeRate.fundingRateAnnualizedPct, 2, '%')}
              </span>
            </div>

            <div className="mt-3 pt-3 border-t border-slate-800 text-[11px] font-mono">
              <div className="flex items-center justify-between text-slate-400">
                <span>{t('funding.direction')}</span>
                <span className={`font-bold ${!hasRate ? 'text-slate-500' : isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {!hasRate ? '--' : isPositive ? t('funding.longsPay') : t('funding.shortsPay')}
                </span>
              </div>
              <div className="flex items-center justify-between text-slate-400 mt-1">
                <span>{t('funding.markPrice')}</span>
                <span className="text-slate-200">{formatUsdt(activeRate.markPrice)}</span>
              </div>
              <div className="flex items-center justify-between text-slate-400 mt-1">
                <span>{t('funding.indexPrice')}</span>
                <span className="text-slate-200">{formatUsdt(activeRate.indexPrice)}</span>
              </div>
            </div>
          </div>

          <div className="mt-3 pt-2 border-t border-slate-800/80 text-[11px] text-slate-400 font-mono flex items-center justify-between">
            <span>{t('funding.frequency')}</span>
            <span className="text-cyan-400">{t('funding.realData')}</span>
          </div>
        </div>

        {/* Multi-Asset Ticker Matrix */}
        <div className="lg:col-span-3 grid grid-cols-2 sm:grid-cols-3 gap-3">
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

            return (
              <button
                key={item.sym}
                onClick={() => setSelectedSymbol(item.sym as MarketSymbol)}
                className={`p-3 rounded-xl border text-left font-mono transition-all relative ${
                  isSelected
                    ? 'bg-slate-900 border-cyan-500 shadow-md'
                    : 'bg-slate-950/70 border-slate-800 hover:border-slate-700 hover:bg-slate-900/50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-xs text-slate-200">{item.sym}</span>
                  {/* a selection marker, not a status: still (DESIGN.md: The Bound-Indicator Rule) */}
                  {isSelected && <span className="w-2 h-2 rounded-full bg-cyan-600" aria-hidden="true" />}
                </div>
                <div className="text-[11px] text-slate-400 mb-1">{item.name}</div>

                <div className="flex items-baseline justify-between mt-1">
                  <span
                    className={`text-sm font-black ${
                      rate8h === null ? 'text-slate-500' : pos ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {rate8h !== null ? `${(rate8h * 100).toFixed(4)}%` : '--'}
                  </span>
                  <span className={`text-[11px] font-bold whitespace-nowrap ${apr === null ? 'text-slate-500' : pos ? 'text-emerald-500' : 'text-rose-500'}`}>
                    {apr !== null ? `${apr >= 0 ? '+' : ''}${apr.toFixed(1)}% APR` : '-- APR'}
                  </span>
                </div>

                <div className="mt-2 text-[11px] text-slate-400 flex items-center justify-between border-t border-slate-800/60 pt-1">
                  <span>{t('funding.mark', { price: data ? formatUsdt(data.markPrice) : '--' })}</span>
                  <span className="text-cyan-400 hover:underline flex items-center gap-0.5 whitespace-nowrap shrink-0">
                    {t('funding.switch')} <ArrowUpRight className="w-2.5 h-2.5" />
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
