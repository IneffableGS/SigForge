import React, { useMemo, useRef, useEffect, useState } from 'react';
import { Search, Star } from 'lucide-react';
import { useI18n } from '../../i18n';
import observer from '../../i18n/messages/observer';
import type { MarketSnapshot, MarketSymbol } from '../../types';
import { receipt, utcTime } from '../../utils/marketObserver';
import { formatCompactUsd, formatNum, formatPercent, isNum } from '../../utils/math';

const numeric = 'font-code tabular-nums';
const decimals = (v?: number | null) => (isNum(v) && v > 0 ? Math.min(8, Math.max(2, 5 - Math.floor(Math.log10(v)))) : 2);
const price = (v?: number | null) => formatNum(v, decimals(v));

export function freshQuote(row: MarketSnapshot | null, now: number, error: string | null) {
  return receipt(row?.tickerCloseTime, now, 15000) === 'received' && receipt(row?.quotedAt, now, 15000, error) === 'received';
}

export function Tick({ value, fresh }: { value?: number; fresh: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const prev = useRef<number | undefined>(undefined);
  useEffect(() => {
    const old = prev.current;
    prev.current = fresh ? value : undefined;
    if (!fresh || !isNum(old) || !isNum(value) || value === old || !window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches) return;
    const animation = ref.current?.animate?.(
      [{ backgroundColor: value > old ? 'var(--color-up-border)' : 'var(--color-down-border)' }, { backgroundColor: 'transparent' }],
      { duration: 160, easing: 'ease-out' },
    );
    return () => animation?.cancel();
  }, [value, fresh]);
  return (
    <span className={fresh ? numeric : numeric + ' text-ink-4'} ref={ref}>
      {price(value)}
    </span>
  );
}

interface Props {
  rows: MarketSnapshot[];
  now: number;
  selectedSymbol: MarketSymbol;
  onSelectSymbol: (s: MarketSymbol) => void;
  tickerError: string | null;
  favorites: string[];
  onToggleFavorite: (sym: string) => void;
}

type SortBy = 'abs_change' | 'turnover' | 'funding' | 'name';

export const WatchlistRail: React.FC<Props> = ({
  rows,
  now,
  selectedSymbol,
  onSelectSymbol,
  tickerError,
  favorites,
  onToggleFavorite,
}) => {
  const { locale, t } = useI18n();
  const d = locale === 'en' ? observer.en : observer.zh;
  const [query, setQuery] = useState('');
  const [onlyFav, setOnlyFav] = useState(false);
  const [sortBy, setSortBy] = useState<SortBy>('abs_change');

  const favSet = useMemo(() => new Set(favorites), [favorites]);
  const isFresh = (row: MarketSnapshot) => freshQuote(row, now, tickerError);

  const ranked = useMemo(() => {
    const q = query.trim().toUpperCase();
    return [...rows]
      .filter(r => {
        if (onlyFav && !favSet.has(r.symbol)) return false;
        if (q && !r.symbol.toUpperCase().includes(q)) return false;
        return true;
      })
      .sort((a, b) => {
        const af = isFresh(a) ? 1 : 0;
        const bf = isFresh(b) ? 1 : 0;
        if (af !== bf) return bf - af;
        if (sortBy === 'name') return a.symbol.localeCompare(b.symbol);
        if (sortBy === 'turnover') return (b.quoteVolume24h ?? -1) - (a.quoteVolume24h ?? -1);
        if (sortBy === 'funding') return Math.abs(b.fundingRate8h ?? 0) - Math.abs(a.fundingRate8h ?? 0);
        const ac = isNum(a.change24hPct) ? Math.abs(a.change24hPct) : -1;
        const bc = isNum(b.change24hPct) ? Math.abs(b.change24hPct) : -1;
        return bc - ac;
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, now, tickerError, query, onlyFav, favSet, sortBy]);

  const changes = rows.filter(isFresh).map(row => row.change24hPct).filter(isNum);
  const max = Math.max(0, ...changes.map(Math.abs));
  const segments = [
    [d.advances, changes.filter(x => x > 0).length, 'bg-up'],
    [d.flat, changes.filter(x => x === 0).length, 'bg-ink-4'],
    [d.declines, changes.filter(x => x < 0).length, 'bg-down'],
  ] as const;

  return (
    <aside className="border border-line bg-surface flex flex-col min-w-0" aria-label={d.breadth}>
      <div className="px-3.5 py-3 border-b border-line space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-ink">{d.breadth}</h3>
          <span className={`text-[11px] text-ink-4 ${numeric}`}>{rows.length} {t('workbench.watchlist.contracts')}</span>
        </div>

        {/* Breadth strip */}
        {changes.length > 0 ? (
          <div>
            <div className="flex h-1.5" aria-hidden="true">
              {segments.map(([label, count, color]) => (
                <div
                  key={label}
                  className={color + ' motion-safe:transition-[width] motion-safe:duration-150'}
                  style={{ width: `${(count / changes.length) * 100}%` }}
                />
              ))}
            </div>
            <div className="mt-1.5 flex justify-between text-xs text-ink-3">
              {segments.map(([label, count]) => (
                <span key={label}>
                  {label} <b className={`${numeric} text-ink`}>{count}</b>
                </span>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-xs text-ink-4">{d.pending}</p>
        )}

        {/* Search & sort */}
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-ink-4 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder={t('workbench.watchlist.filterPlaceholder')}
            aria-label={t('workbench.watchlist.filterAria')}
            className="sf-field w-full pl-8 py-1 text-xs"
          />
        </div>

        <div className="flex items-center justify-between gap-1.5 text-[11px]">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setOnlyFav(false)}
              aria-pressed={!onlyFav}
              className={`px-2 py-0.5 border cursor-pointer ${!onlyFav ? 'bg-tide-soft text-tide border-tide-border' : 'border-line text-ink-3'}`}
            >
              {t('workbench.watchlist.all')}
            </button>
            <button
              type="button"
              onClick={() => setOnlyFav(true)}
              aria-pressed={onlyFav}
              className={`px-2 py-0.5 border cursor-pointer ${onlyFav ? 'bg-tide-soft text-tide border-tide-border' : 'border-line text-ink-3'}`}
            >
              ★ {favorites.length}
            </button>
          </div>
          <select
            value={sortBy}
            onChange={e => setSortBy(e.target.value as SortBy)}
            aria-label={t('workbench.watchlist.sortAria')}
            className="border border-line bg-canvas px-1.5 py-0.5 text-[11px] text-ink-2"
          >
            <option value="abs_change">{t('workbench.watchlist.sortChange')}</option>
            <option value="turnover">{t('workbench.watchlist.sortVolume')}</option>
            <option value="funding">{t('workbench.watchlist.sortFunding')}</option>
            <option value="name">{t('workbench.watchlist.sortName')}</option>
          </select>
        </div>
      </div>

      {/* Compact scrollable contract list */}
      <div className="max-h-[680px] overflow-auto divide-y divide-line">
        {ranked.map(row => {
          const change = row.change24hPct;
          const valid = isFresh(row);
          const isFav = favSet.has(row.symbol);
          const stampStatus = receipt(
            receipt(row.quotedAt, now, 15000) === 'received' ? row.tickerCloseTime : row.quotedAt,
            now,
            15000,
            tickerError,
          );
          return (
            <div
              key={row.symbol}
              className={`px-2.5 py-2 transition-colors ${
                selectedSymbol === row.symbol ? 'bg-tide-soft/80' : 'hover:bg-hover'
              }`}
            >
              <div className="grid grid-cols-[auto_minmax(3.5rem,1fr)_auto_auto] items-center gap-x-2 text-right text-xs">
                <button
                  type="button"
                  onClick={() => onToggleFavorite(row.symbol)}
                  aria-label={isFav ? 'Unstar' : 'Star'}
                  className="text-ink-4 hover:text-warn cursor-pointer"
                >
                  <Star className={`w-3 h-3 ${isFav ? 'fill-warn text-warn' : ''}`} />
                </button>
                <button
                  type="button"
                  onClick={() => onSelectSymbol(row.symbol)}
                  aria-pressed={selectedSymbol === row.symbol}
                  className="truncate text-left cursor-pointer"
                  title={row.symbol}
                >
                  <span className={`font-semibold ${selectedSymbol === row.symbol ? 'text-tide' : 'text-ink'}`}>
                    {row.symbol.replace('/USDT', '')}
                  </span>
                  <span className="mt-0.5 block text-[10px] text-ink-4 truncate">
                    {isNum(row.fundingRate8h) ? `${formatNum(row.fundingRate8h * 100, 4, '%')}` : '--'}
                    {isNum(row.quoteVolume24h) ? ` · ${formatCompactUsd(row.quoteVolume24h)}` : ''}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => onSelectSymbol(row.symbol)}
                  className="cursor-pointer"
                >
                  <Tick value={row.tickerPrice} fresh={valid} />
                </button>
                <button
                  type="button"
                  onClick={() => onSelectSymbol(row.symbol)}
                  className={`${numeric} w-16 text-right cursor-pointer ${
                    !isNum(change) || !change || !valid ? 'text-ink-3' : change > 0 ? 'text-up' : 'text-down'
                  }`}
                >
                  {formatPercent(change)}
                </button>
              </div>
              {valid ? (
                <div className="relative mt-1 h-0.5 bg-inset" aria-hidden="true">
                  {max > 0 && isNum(change) && (
                    <span
                      className={`absolute inset-y-0 motion-safe:transition-[width] motion-safe:duration-150 ${
                        change >= 0 ? 'left-1/2 bg-up' : 'right-1/2 bg-down'
                      }`}
                      style={{ width: `${(Math.abs(change) / max) * 50}%` }}
                    />
                  )}
                </div>
              ) : (
                <div className="mt-1 text-[10px] text-warn">
                  {tickerError ? d.failed : d[stampStatus]} <span className={numeric}>{utcTime(row.quotedAt ?? row.tickerCloseTime)} UTC</span>
                </div>
              )}
            </div>
          );
        })}
        {ranked.length === 0 && (
          <div className="p-4 text-xs text-ink-4 text-center">{d.pending}</div>
        )}
      </div>
    </aside>
  );
};
