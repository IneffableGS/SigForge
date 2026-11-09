import { useCallback, useEffect, useRef, useState } from 'react';
import type { BinanceAccountInfo, KlineBar, MarketSnapshot, MarketSymbol, TimeFrame } from '../types';
import type { TickerFeedStatus } from '../utils/tickerFeed';
import { apiFetch } from '../utils/api';
import { enrichKlinesWithIndicators, isNum } from '../utils/math';
import { usePolling } from './usePolling';
import { translate } from '../i18n';

/** Binance clean symbol (BTCUSDT) -> UI symbol (BTC/USDT). */
function toUiSymbol(cleanSym: string): MarketSymbol {
  return (cleanSym.endsWith('USDT') ? `${cleanSym.slice(0, -4)}/USDT` : cleanSym) as MarketSymbol;
}

function numOrNull(v: unknown): number | null {
  const n = typeof v === 'string' ? parseFloat(v) : v;
  return typeof n === 'number' && Number.isFinite(n) ? n : null;
}

/** An empty snapshot shell for a symbol; every unknown field is null (rendered "--"). */
function emptySnapshot(symbol: MarketSymbol, lastPrice: number, markPrice: number | null): MarketSnapshot {
  return {
    symbol,
    lastPrice,
    markPrice,
    indexPrice: null,
    high24h: null,
    low24h: null,
    volume24h: null,
    change24hPct: null,
    fundingRate8h: null,
    nextFundingTime: null,
    openInterestUsd: null,
    openInterestDelta24h: null,
    longShortRatio: null,
    liquidation24h: null,
    basisBps: null,
    quotedAt: null,
    klines: [],
  };
}

/**
 * Live market data and the read-only Binance account: tickers (3 s), account (4 s)
 * and klines of the selected symbol/timeframe, all polled only while the tab is visible.
 */
export function useMarketFeed(selectedSymbol: MarketSymbol, selectedTimeframe: TimeFrame) {
  const [marketSnapshots, setMarketSnapshots] = useState<Record<string, MarketSnapshot>>({});
  const [binanceAccount, setBinanceAccount] = useState<BinanceAccountInfo | null>(null);
  // Unknown until the authenticated account reports it or the operator sets it; never a preset.
  const [userAccountEquity, setUserAccountEquity] = useState<number | null>(null);
  const [tickerFeed, setTickerFeed] = useState<TickerFeedStatus>({ updatedAt: null, error: null });

  // Fetch real Binance Account state
  const syncBinanceAccount = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/account');
      if (res.ok) {
        const data = await res.json();
        if (data.account) {
          setBinanceAccount(data.account);
          // Balances are null when not authenticated; never adopt a placeholder.
          if (data.account.authenticated && isNum(data.account.totalWalletBalance) && data.account.totalWalletBalance > 0) {
            setUserAccountEquity(data.account.totalWalletBalance);
          }
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // Fetch real Binance Tickers ({tickers: {BTCUSDT: {...}}}). A snapshot is created
  // from the first real ticker for a symbol; nothing is seeded beforehand.
  const fetchBinanceTickers = useCallback(async () => {
    try {
      const res = await apiFetch('/api/binance/tickers');
      if (!res.ok) {
        setTickerFeed(prev => ({ ...prev, error: `HTTP ${res.status}` }));
        return;
      }
      const data = await res.json();
      const tickers = data?.tickers;
      const count = tickers && typeof tickers === 'object' && !Array.isArray(tickers) ? Object.keys(tickers).length : 0;
      // An empty payload with an error (e.g. rate limited) leaves the old prices stale, not live.
      if (count === 0) {
        setTickerFeed(prev => ({ ...prev, error: data?.error ? String(data.error) : translate('runtime.ticker.empty') }));
        return;
      }
      const now = Date.now();
      setTickerFeed({ updatedAt: now, error: null });
      setMarketSnapshots(prev => {
        const next = { ...prev };
        Object.keys(tickers).forEach(cleanSym => {
          const info = tickers[cleanSym];
          const lastPrice = numOrNull(info?.lastPrice);
          if (lastPrice === null) return;
          const symKey = toUiSymbol(cleanSym);
          // Mark price only from premiumIndex; never the last trade standing in for it.
          const markPrice = numOrNull(info.markPrice);
          const indexPrice = numOrNull(info.indexPrice);
          const changePct = numOrNull(info.change24hPct);
          const base = next[symKey] ?? emptySnapshot(symKey, lastPrice, markPrice);
          next[symKey] = {
            ...base,
            lastPrice,
            markPrice,
            indexPrice,
            quotedAt: now,
            high24h: numOrNull(info.high24h),
            low24h: numOrNull(info.low24h),
            volume24h: numOrNull(info.volume24h),
            // Binance priceChangePercent is in percent (2.4 = +2.4%); snapshots hold a fraction.
            change24hPct: changePct === null ? null : changePct / 100,
            fundingRate8h: numOrNull(info.fundingRate8h),
            nextFundingTime: numOrNull(info.nextFundingTime),
            // Perp premium vs index (real mark/index from premiumIndex); null when unknown.
            basisBps:
              indexPrice !== null && indexPrice > 0 && markPrice !== null
                ? Number((((markPrice - indexPrice) / indexPrice) * 10000).toFixed(2))
                : null,
          };
        });
        return next;
      });
    } catch (e) {
      setTickerFeed(prev => ({ ...prev, error: e instanceof Error ? e.message : String(e) }));
    }
  }, []);

  // Fetch real Binance K-lines. Indicators (MA20/MA50/RSI14) are computed from the
  // real closes when the backend did not attach them.
  const klineRequestKey = useRef<string>('');
  const [klineError, setKlineError] = useState<string | null>(null);
  const fetchBinanceKlines = useCallback(async (sym: MarketSymbol, tf: TimeFrame) => {
    const key = `${sym}|${tf}`;
    klineRequestKey.current = key;
    try {
      const clean = sym.replace('/', '');
      const res = await apiFetch(`/api/binance/klines?symbol=${clean}&interval=${tf}&limit=100`);
      if (klineRequestKey.current !== key) return; // a newer symbol/timeframe was requested
      if (!res.ok) {
        // e.g. 422 INTERVAL_UNSUPPORTED for 1s: drop bars of the previous timeframe, never keep stale ones.
        let detail = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          const d = body?.detail ?? body?.error;
          if (d) detail = typeof d === 'string' ? d : JSON.stringify(d);
        } catch {
          // keep the status text
        }
        setKlineError(res.status === 422 ? translate('runtime.kline.unsupported', { tf, detail }) : detail);
        setMarketSnapshots(prev => (prev[sym] ? { ...prev, [sym]: { ...prev[sym], klines: [] } } : prev));
        return;
      }
      {
        const data = await res.json();
        if (klineRequestKey.current !== key) return;
        if (!Array.isArray(data?.klines) || data.klines.length === 0) {
          setKlineError(data?.detail ? String(data.detail) : translate('runtime.kline.noBars'));
          setMarketSnapshots(prev => (prev[sym] ? { ...prev, [sym]: { ...prev[sym], klines: [] } } : prev));
          return;
        }
        setKlineError(null);
        {
          const bars: KlineBar[] = data.klines
            .map((k: any) => ({
              timestamp: Number(k.timestamp ?? k.time),
              open: Number(k.open),
              high: Number(k.high),
              low: Number(k.low),
              close: Number(k.close),
              volume: Number(k.volume),
              ma20: numOrNull(k.ma20) ?? undefined,
              ma50: numOrNull(k.ma50) ?? undefined,
              rsi: numOrNull(k.rsi) ?? undefined,
            }))
            .filter((b: KlineBar) => [b.timestamp, b.open, b.high, b.low, b.close].every(Number.isFinite));
          if (bars.length === 0) return;
          const enriched = bars.some(b => b.ma20 !== undefined) ? bars : enrichKlinesWithIndicators(bars);
          const latest = enriched[enriched.length - 1];
          setMarketSnapshots(prev => {
            const current = prev[sym] ?? emptySnapshot(sym, latest.close, null);
            return {
              ...prev,
              [sym]: {
                ...current,
                lastPrice: latest.close,
                klines: enriched,
              },
            };
          });
        }
      }
    } catch {
      // ignore
    }
  }, []);

  usePolling(syncBinanceAccount, 4000);
  usePolling(fetchBinanceTickers, 3000);

  // On symbol/timeframe change: bars of the previous timeframe must not be shown under the new one.
  useEffect(() => {
    setKlineError(null);
    setMarketSnapshots(prev =>
      prev[selectedSymbol] ? { ...prev, [selectedSymbol]: { ...prev[selectedSymbol], klines: [] } } : prev,
    );
  }, [selectedSymbol, selectedTimeframe]);

  // Kline polling for the selected symbol/timeframe (restarts with an immediate fetch on change).
  const pollKlines = useCallback(
    () => fetchBinanceKlines(selectedSymbol, selectedTimeframe),
    [fetchBinanceKlines, selectedSymbol, selectedTimeframe],
  );
  const klinePollRate = selectedTimeframe === '1s' ? 1200 : selectedTimeframe === '1m' ? 3000 : 5000;
  usePolling(pollKlines, klinePollRate);

  return {
    marketSnapshots,
    binanceAccount,
    syncBinanceAccount,
    fetchBinanceKlines,
    klineError,
    tickerFeed,
    userAccountEquity,
    setUserAccountEquity,
  };
}
