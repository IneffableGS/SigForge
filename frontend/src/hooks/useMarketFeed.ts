import { useCallback, useEffect, useRef, useState } from 'react';
import type { BinanceAccountInfo, EquityOrigin, KlineBar, MarketSnapshot, MarketSymbol, TimeFrame } from '../types';
import type { TickerFeedStatus } from '../utils/tickerFeed';
import { apiFetch } from '../utils/api';
import { isNum } from '../utils/math';
import {
  HISTORY_PAGE_BARS,
  LIVE_REFRESH_BARS,
  MAX_FULL_HISTORY_PAGES,
  NO_OLDER_BARS,
  mergeKlines,
  pageBackToListing,
  parseKlineRows,
  reachedListing,
  type KlinePage,
} from '../utils/klineHistory';
import { usePolling } from './usePolling';
import { translate } from '../i18n';

/** Paging state of the selected symbol/interval's K-line history. */
export interface KlineHistoryState {
  /** One older page is loading (the chart was scrolled to its left edge). */
  loadingOlder: boolean;
  /** "Since listing" is loading every older page. */
  loadingAll: boolean;
  /** The listing day is loaded: nothing older exists. */
  complete: boolean;
  /** Why the last older page failed; null otherwise. */
  error: string | null;
  /** Bumped when the whole history finished loading, so the chart fits it all. */
  fitAllToken: number;
}

const emptyKlineHistory: KlineHistoryState = {
  loadingOlder: false,
  loadingAll: false,
  complete: false,
  error: null,
  fitAllToken: 0,
};

/** Binance clean symbol (BTCUSDT) -> UI symbol (BTC/USDT). */
function toUiSymbol(cleanSym: string): MarketSymbol {
  return (cleanSym.endsWith('USDT') ? `${cleanSym.slice(0, -4)}/USDT` : cleanSym) as MarketSymbol;
}

function numOrNull(v: unknown): number | null {
  const n = typeof v === 'string' && v.trim() ? Number(v) : v;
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
  const [userAccountEquity, setEquityValue] = useState<number | null>(null);
  // Where that value came from, so a balance read before the account stopped authenticating never reads
  // as capital the operator set.
  const [userAccountEquityOrigin, setEquityOrigin] = useState<EquityOrigin | null>(null);
  const setUserAccountEquity = useCallback((equity: number) => {
    setEquityValue(equity);
    setEquityOrigin({ kind: 'manual', at: Date.now() });
  }, []);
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
            setEquityValue(data.account.totalWalletBalance);
            setEquityOrigin({ kind: 'account', at: Date.now() });
          }
        }
      }
    } catch {
      // ignore
    }
  }, []);

  // The backend's default ticker list (from the first unparameterised answer); the selected symbol is
  // requested on top of it, so a symbol chosen outside the defaults still gets a live mark.
  const defaultTickerSymbolsRef = useRef<string[] | null>(null);
  const selectedCleanRef = useRef<string>(selectedSymbol.replace('/', '').toUpperCase());
  selectedCleanRef.current = selectedSymbol.replace('/', '').toUpperCase();

  // Fetch real Binance Tickers ({tickers: {BTCUSDT: {...}}}). A snapshot is created
  // from the first real ticker for a symbol; nothing is seeded beforehand.
  const fetchBinanceTickers = useCallback(async () => {
    try {
      const defaults = defaultTickerSymbolsRef.current;
      const selected = selectedCleanRef.current;
      const query = defaults && !defaults.includes(selected) ? `symbols=${[...defaults, selected].join(',')}` : '';
      const res = await apiFetch(`/api/binance/tickers?${query}`, { signal: AbortSignal.timeout(8000) });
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
      if (query === '' && defaultTickerSymbolsRef.current === null) {
        defaultTickerSymbolsRef.current = Object.keys(tickers);
      }
      const now = Date.now();
      setTickerFeed({ updatedAt: now, error: null });
      setMarketSnapshots(prev => {
        const next = { ...prev };
        Object.keys(tickers).forEach(cleanSym => {
          const info = tickers[cleanSym];
          const lastPrice = numOrNull(info?.lastPrice);
          if (lastPrice === null || lastPrice <= 0 || (info.symbol && info.symbol !== cleanSym)) return;
          const symKey = toUiSymbol(cleanSym);
          // Mark price only from premiumIndex; never the last trade standing in for it.
          const markPrice = numOrNull(info.markPrice);
          const indexPrice = numOrNull(info.indexPrice);
          const changePct = numOrNull(info.change24hPct);
          const base = next[symKey] ?? emptySnapshot(symKey, lastPrice, markPrice);
          next[symKey] = {
            ...base,
            lastPrice,
            tickerPrice: lastPrice,
            tickerCloseTime: numOrNull(info.closeTime),
            quoteVolume24h: numOrNull(info.volume24hUsdt),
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

  // Real Binance K-lines (GET /api/binance/klines): the newest page of HISTORY_PAGE_BARS first, then a small
  // live refresh merged in; older pages back to the listing day on demand. MA20/MA50/RSI14 are computed on
  // the merged series (utils/klineHistory).
  const klineKeyRef = useRef<string>('');
  /** Key whose newest page is loaded; until then the poll asks for that page instead of a live refresh. */
  const loadedKeyRef = useRef<string>('');
  /** Oldest stored bar time of the loaded key, for the next older page. */
  const oldestBarsRef = useRef<KlineBar[]>([]);
  /** One paging run at a time (the chart reports its left edge on every scroll step). */
  const olderInFlightRef = useRef(false);
  // A → B → A can leave a matching key on a response from the first A.
  const generation = useRef(0);
  const [klineError, setKlineError] = useState<string | null>(null);
  const [klineHistory, setKlineHistory] = useState<KlineHistoryState>(emptyKlineHistory);

  const fetchKlinePage = useCallback(
    async (sym: MarketSymbol, tf: TimeFrame, limit: number, endTime?: number): Promise<KlinePage> => {
      const clean = sym.replace('/', '');
      const query = `symbol=${clean}&interval=${tf}&limit=${limit}${endTime !== undefined ? `&endTime=${endTime}` : ''}`;
      try {
        const res = await apiFetch(`/api/binance/klines?${query}`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) {
          // e.g. 422 INTERVAL_UNSUPPORTED for 1s
          let detail = `HTTP ${res.status}`;
          try {
            const body = await res.json();
            const d = body?.detail ?? body?.error;
            if (d) detail = typeof d === 'string' ? d : JSON.stringify(d);
          } catch {
            // keep the status text
          }
          return { bars: [], error: res.status === 422 ? translate('runtime.kline.unsupported', { tf, detail }) : detail };
        }
        const data = await res.json();
        if ((data?.symbol && data.symbol !== clean) || (data?.interval && data.interval !== tf)) {
          return { bars: [], error: translate('runtime.kline.noBars') };
        }
        const bars = parseKlineRows(data?.klines);
        // An upstream failure arrives as 200 with no bars and the reason in detail / error.
        const reason = data?.detail || data?.error;
        if (bars.length === 0 && reason) return { bars: [], error: String(reason) };
        return { bars, error: null };
      } catch (e) {
        return { bars: [], error: e instanceof Error ? e.message || e.name : String(e) };
      }
    },
    [],
  );

  /** Merges bars into the snapshot of `sym` unless the chart has moved to another symbol or interval. */
  const applyKlines = useCallback((epoch: number, sym: MarketSymbol, bars: KlineBar[], frame?: TimeFrame) => {
    if (bars.length === 0) return;
    const received = frame ? { klineReceivedAt: Date.now(), klineInterval: frame } : {};
    setMarketSnapshots(prev => {
      if (generation.current !== epoch) return prev;
      const current = prev[sym] ?? emptySnapshot(sym, bars[bars.length - 1].close, null);
      const merged = mergeKlines(current.klines, bars);
      oldestBarsRef.current = merged.slice(0, 1);
      return { ...prev, [sym]: { ...current, ...received, lastPrice: merged[merged.length - 1].close, klines: merged } };
    });
  }, []);

  // One poll: the newest page while nothing is loaded for this symbol/interval, else a live refresh. A failed
  // refresh keeps the bars already shown (the freshness tag turns stale) and reports why.
  const fetchBinanceKlines = useCallback(
    async (sym: MarketSymbol, tf: TimeFrame) => {
      const key = `${sym}|${tf}`;
      if (klineKeyRef.current !== key) return;
      const initial = loadedKeyRef.current !== key;
      const epoch = generation.current;
      const page = await fetchKlinePage(sym, tf, initial ? HISTORY_PAGE_BARS : LIVE_REFRESH_BARS);
      if (generation.current !== epoch) return;
      if (page.error || page.bars.length === 0) {
        setKlineError(page.error ?? translate('runtime.kline.noBars'));
        return;
      }
      setKlineError(null);
      applyKlines(epoch, sym, page.bars, tf);
      if (initial) {
        loadedKeyRef.current = key;
        setKlineHistory(h => ({ ...h, complete: reachedListing(page.bars.length, HISTORY_PAGE_BARS) }));
      }
    },
    [fetchKlinePage, applyKlines],
  );

  const loadOlder = useCallback(
    async (maxPages: number) => {
      const sym = selectedSymbol;
      const tf = selectedTimeframe;
      const key = `${sym}|${tf}`;
      if (olderInFlightRef.current || loadedKeyRef.current !== key || oldestBarsRef.current.length === 0) return;
      olderInFlightRef.current = true;
      const epoch = generation.current;
      const busy = maxPages > 1 ? 'loadingAll' : 'loadingOlder';
      setKlineHistory(h => ({ ...h, [busy]: true, error: null }));
      let result: Awaited<ReturnType<typeof pageBackToListing>>;
      try {
        result = await pageBackToListing(
          oldestBarsRef.current,
          async endTime => {
            const page = await fetchKlinePage(sym, tf, HISTORY_PAGE_BARS, endTime);
            if (!page.error) applyKlines(epoch, sym, page.bars);
            return page;
          },
          { maxPages, stillWanted: () => generation.current === epoch },
        );
      } finally {
        if (generation.current === epoch) olderInFlightRef.current = false;
      }
      if (generation.current !== epoch) return;
      setKlineHistory(h => ({
        ...h,
        [busy]: false,
        complete: h.complete || result.complete,
        error: result.error === NO_OLDER_BARS ? translate('runtime.kline.noOlder') : result.error,
        fitAllToken: maxPages > 1 ? h.fitAllToken + 1 : h.fitAllToken,
      }));
    },
    [selectedSymbol, selectedTimeframe, fetchKlinePage, applyKlines],
  );

  /** The page before the oldest loaded bar (the chart calls it when scrolled to its left edge). */
  const loadOlderKlines = useCallback(() => {
    if (klineHistory.loadingOlder || klineHistory.loadingAll || klineHistory.complete) return;
    void loadOlder(1);
  }, [klineHistory.loadingOlder, klineHistory.loadingAll, klineHistory.complete, loadOlder]);

  /** Every page back to the listing day (offered from 1h up, see fullHistoryAvailable). */
  const loadFullKlineHistory = useCallback(() => {
    if (klineHistory.loadingOlder || klineHistory.loadingAll || klineHistory.complete) return;
    void loadOlder(MAX_FULL_HISTORY_PAGES);
  }, [klineHistory.loadingOlder, klineHistory.loadingAll, klineHistory.complete, loadOlder]);

  const oiRequest = useRef(0);
  const fetchBinanceOpenInterest = useCallback(async (sym: MarketSymbol) => {
    const request = ++oiRequest.current;
    const clean = sym.replace('/', '').toUpperCase();
    try {
      const res = await apiFetch(`/api/binance/open-interest?symbol=${clean}`, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const oiUsd = numOrNull(data?.openInterestUsd);
      const oiDelta = numOrNull(data?.openInterestDelta24h);
      if ((oiUsd === null && oiDelta === null) || (data?.symbol && data.symbol !== clean)) throw new Error('OI unavailable');
      const oiReceivedAt = Date.now();
      setMarketSnapshots(prev => {
        const cur = prev[sym];
        if (!cur || request !== oiRequest.current) return prev;
        return {
          ...prev,
          [sym]: {
            ...cur,
            openInterestUsd: oiUsd,
            openInterestDelta24h: oiDelta,
            oiReceivedAt,
          },
        };
      });
    } catch {
      setMarketSnapshots(prev => !prev[sym] || request !== oiRequest.current ? prev : {
        ...prev, [sym]: { ...prev[sym], openInterestUsd: null, openInterestDelta24h: null, oiReceivedAt: null },
      });
    }
  }, []);

  usePolling(syncBinanceAccount, 4000);
  usePolling(fetchBinanceTickers, 3000);
  // A fast OI response used to be discarded when it arrived before the first ticker or bar.
  const hasSnapshot = !!marketSnapshots[selectedSymbol];
  const pollOpenInterest = useCallback(async () => {
    if (hasSnapshot) await fetchBinanceOpenInterest(selectedSymbol);
  }, [fetchBinanceOpenInterest, selectedSymbol, hasSnapshot]);
  usePolling(pollOpenInterest, 30000);

  // On symbol/timeframe change: bars of the previous timeframe must not be shown under the new one.
  useEffect(() => {
    klineKeyRef.current = `${selectedSymbol}|${selectedTimeframe}`;
    generation.current++;
    olderInFlightRef.current = false;
    loadedKeyRef.current = '';
    oldestBarsRef.current = [];
    setKlineError(null);
    setKlineHistory(emptyKlineHistory);
    setMarketSnapshots(prev =>
      prev[selectedSymbol] ? { ...prev, [selectedSymbol]: { ...prev[selectedSymbol], klines: [], klineInterval: undefined, klineReceivedAt: undefined } } : prev,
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
    klineHistory,
    loadOlderKlines,
    loadFullKlineHistory,
    tickerFeed,
    userAccountEquity,
    userAccountEquityOrigin,
    setUserAccountEquity,
  };
}
