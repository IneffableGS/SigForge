import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import { Clock, TrendingUp, TrendingDown, RefreshCw, Zap, ShieldAlert, ArrowUpRight } from 'lucide-react';
import { formatUsdt } from '../utils/math';
import { apiFetch } from '../utils/api';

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
  const [rates, setRates] = useState<FundingRateData[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [lastUpdated, setLastUpdated] = useState<number>(Date.now());
  const [countdownStr, setCountdownStr] = useState<string>('00:00:00');

  const fetchRates = async () => {
    try {
      const res = await apiFetch('/api/binance/funding-rates');
      if (res.ok) {
        const data = await res.json();
        // Bridge returns `rates`: [{symbol, markPrice, indexPrice, fundingRate, nextFundingTime}].
        const raw: any[] = Array.isArray(data.rates) ? data.rates : Array.isArray(data.fundingRates) ? data.fundingRates : [];
        if (raw.length > 0) {
          const now = Date.now();
          setRates(
            raw.map((r: any): FundingRateData => {
              const rate8h = Number(r.fundingRate8h ?? r.fundingRate ?? 0);
              const next = Number(r.nextFundingTime ?? 0);
              return {
                symbol: r.symbol,
                markPrice: Number(r.markPrice ?? 0),
                indexPrice: Number(r.indexPrice ?? 0),
                fundingRate8h: rate8h,
                fundingRateAnnualizedPct: r.fundingRateAnnualizedPct ?? rate8h * 3 * 365 * 100,
                nextFundingTime: next,
                countdownMs: Math.max(0, next - now),
                interestRate: Number(r.interestRate ?? 0),
              };
            }),
          );
          setLastUpdated(now);
        }
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchRates();
    const interval = setInterval(fetchRates, 5000);
    return () => clearInterval(interval);
  }, []);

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
  const activeRate = rates.find(r => r.symbol === cleanSelected) || {
    symbol: cleanSelected,
    fundingRate8h: currentSnapshot.fundingRate8h,
    fundingRateAnnualizedPct: currentSnapshot.fundingRate8h * 3 * 365 * 100,
    markPrice: currentSnapshot.markPrice,
    indexPrice: currentSnapshot.indexPrice,
    nextFundingTime: Date.now() + 14400000,
    countdownMs: 14400000,
    interestRate: 0.0001,
  };

  const isPositive = activeRate.fundingRate8h >= 0;

  return (
    <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-4 sm:p-5 shadow-xl">
      {/* Widget Header */}
      <div className="flex flex-wrap items-center justify-between pb-3 border-b border-slate-800 gap-2">
        <div className="flex items-center space-x-2.5">
          <div className="w-8 h-8 rounded-lg bg-amber-500/10 border border-amber-500/30 flex items-center justify-center">
            <Zap className="w-4 h-4 text-amber-400" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h3 className="font-extrabold text-sm text-slate-100">Binance 实时资金费率与合约监控</h3>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">
                Binance Futures fapi
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              永续合约每8小时结算一次资金费用（00:00, 08:00, 16:00 UTC），当前倒计时与基差监控
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3 text-xs font-mono">
          <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-300">
            <Clock className="w-3.5 h-3.5 text-cyan-400" />
            <span className="text-slate-400">下次结算倒计时:</span>
            <span className="font-bold text-cyan-400">{countdownStr}</span>
          </div>
          <button
            onClick={() => {
              setLoading(true);
              fetchRates().finally(() => setLoading(false));
            }}
            className="p-1.5 rounded bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-slate-200 transition-all"
            title="刷新资金费率"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* Main Row: Active Symbol Details + Multi-Asset Ticker Matrix */}
      <div className="mt-4 grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Active Symbol Highlight Card */}
        <div className="lg:col-span-1 bg-gradient-to-br from-slate-900/90 to-slate-950/90 p-4 rounded-xl border border-slate-800/80 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs font-mono">
              <span className="text-slate-400">当前标的:</span>
              <span className="font-bold text-cyan-300">{selectedSymbol}</span>
            </div>

            <div className="mt-2 flex items-baseline space-x-2">
              <span
                className={`text-2xl font-black font-mono tracking-tight ${
                  isPositive ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {(activeRate.fundingRate8h * 100).toFixed(4)}%
              </span>
              <span className="text-xs font-mono text-slate-400">/ 8h</span>
            </div>

            <div className="mt-1 flex items-center space-x-2 text-xs font-mono">
              <span className="text-slate-400">年化 APR:</span>
              <span className={`font-bold ${isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                {activeRate.fundingRateAnnualizedPct >= 0 ? '+' : ''}
                {activeRate.fundingRateAnnualizedPct.toFixed(2)}%
              </span>
            </div>

            <div className="mt-3 p-2 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono">
              <div className="flex items-center justify-between text-slate-400">
                <span>结算方向:</span>
                <span className={`font-bold ${isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {isPositive ? '多头支付空头 (Longs pay Shorts)' : '空头支付多头 (Shorts pay Longs)'}
                </span>
              </div>
              <div className="flex items-center justify-between text-slate-400 mt-1">
                <span>标记价格:</span>
                <span className="text-slate-200">{formatUsdt(activeRate.markPrice)}</span>
              </div>
              <div className="flex items-center justify-between text-slate-400 mt-1">
                <span>指数价格:</span>
                <span className="text-slate-200">{formatUsdt(activeRate.indexPrice)}</span>
              </div>
            </div>
          </div>

          <div className="mt-3 pt-2 border-t border-slate-800/80 text-[10px] text-slate-400 font-mono flex items-center justify-between">
            <span>结算频率: 8小时 / 次</span>
            <span className="text-cyan-400">真实币安实时数据</span>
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
            const rate8h = data ? data.fundingRate8h : 0.0001;
            const apr = data ? data.fundingRateAnnualizedPct : (rate8h * 3 * 365 * 100);
            const isSelected = selectedSymbol === item.sym;
            const pos = rate8h >= 0;

            return (
              <button
                key={item.sym}
                onClick={() => setSelectedSymbol(item.sym as MarketSymbol)}
                className={`p-3 rounded-xl border text-left font-mono transition-all relative ${
                  isSelected
                    ? 'bg-slate-900 border-cyan-500 shadow-md shadow-cyan-500/10'
                    : 'bg-slate-950/70 border-slate-800 hover:border-slate-700 hover:bg-slate-900/50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-xs text-slate-200">{item.sym}</span>
                  {isSelected && (
                    <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
                  )}
                </div>
                <div className="text-[10px] text-slate-400 mb-1">{item.name}</div>

                <div className="flex items-baseline justify-between mt-1">
                  <span
                    className={`text-sm font-black ${
                      pos ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {(rate8h * 100).toFixed(4)}%
                  </span>
                  <span className={`text-[10px] font-bold ${pos ? 'text-emerald-500' : 'text-rose-500'}`}>
                    {apr >= 0 ? '+' : ''}{apr.toFixed(1)}% APR
                  </span>
                </div>

                <div className="mt-2 text-[10px] text-slate-400 flex items-center justify-between border-t border-slate-800/60 pt-1">
                  <span>Mark: {data ? formatUsdt(data.markPrice) : '--'}</span>
                  <span className="text-cyan-400 hover:underline flex items-center gap-0.5">
                    切换 <ArrowUpRight className="w-2.5 h-2.5" />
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
