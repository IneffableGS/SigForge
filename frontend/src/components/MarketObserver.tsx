import { useCallback, useMemo, useRef, useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { usePolling } from '../hooks/usePolling';
import { useI18n } from '../i18n';
import observer from '../i18n/messages/observer';
import type { KlineBar, MarketSnapshot, TimeFrame } from '../types';
import { apiFetch } from '../utils/api';
import { klineFreshness } from '../utils/klineFreshness';
import { parseKlineRows } from '../utils/klineHistory';
import { closedReturns, compareBars, histogram, receipt, utcTime } from '../utils/marketObserver';
import { formatBps, formatCompactUsd, formatNum, formatPercent, isNum, NO_DATA } from '../utils/math';
import { MarketOverviewView } from './MarketOverviewView';
import PublicFeed from './PublicFeed';
import MarketTapeReplay from './MarketTapeReplay';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';

const useLabels = () => useI18n().locale === 'en' ? observer.en : observer.zh;
const frames: TimeFrame[] = ['1m', '5m', '15m', '1h', '4h', '1d', '1w'];
const views = ['compare', 'overview', 'feed', 'replay'] as const;
const empty: KlineBar[] = [];
const decimals = (v?: number | null) => isNum(v) && v > 0 ? Math.min(8, Math.max(2, 5 - Math.floor(Math.log10(v)))) : 2;
const price = (v?: number | null) => formatNum(v, decimals(v));
const small = 'flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-ink-3';
const control = 'px-2 py-2 text-sm aria-pressed:text-tide aria-pressed:bg-tide-soft hover:bg-hover disabled:text-ink-4';
const numeric = 'font-code tabular-nums';

function Stamp({ at, now, ttl = 15000, error }: {
  at?: number | null; now: number; ttl?: number; error?: string | null;
}) {
  const d = useLabels();
  const status = receipt(at, now, ttl, error);
  return <span className={status === 'stale' || error ? 'text-warn' : 'text-ink-3'}>
    {error ? d.failed : d[status]} <span className={numeric}>{utcTime(at)} UTC</span>
  </span>;
}

// Animate actual tick changes only. Mount, symbol switch, stale read and unchanged poll are silent.
function Tick({ value, fresh }: { value?: number; fresh: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const prev = useRef<number | undefined>(undefined);
  useEffect(() => {
    const old = prev.current;
    prev.current = fresh ? value : undefined;
    if (!fresh || !isNum(old) || !isNum(value) || value === old || !window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches) return;
    const animation = ref.current?.animate?.([
      { backgroundColor: value > old ? 'var(--color-up-border)' : 'var(--color-down-border)' },
      { backgroundColor: 'transparent' },
    ], { duration: 160, easing: 'ease-out' });
    return () => animation?.cancel();
  }, [value, fresh]);
  return <span className={fresh ? numeric : numeric + ' text-ink-4'} ref={ref}>{price(value)}</span>;
}

function freshQuote(row: MarketSnapshot | null, now: number, error: string | null) {
  return receipt(row?.tickerCloseTime, now, 15000) === 'received' && receipt(row?.quotedAt, now, 15000, error) === 'received';
}

function Watchlist({ rows, now }: { rows: MarketSnapshot[]; now: number }) {
  const d = useLabels();
  const { selectedSymbol, setSelectedSymbol, tickerFeed } = useSigForge();
  const fresh = (row: MarketSnapshot) => freshQuote(row, now, tickerFeed.error);
  const ranked = [...rows].sort((a, b) => {
    const af = fresh(a) ? 1 : 0;
    const bf = fresh(b) ? 1 : 0;
    if (af !== bf) return bf - af;
    const ac = isNum(a.change24hPct) ? Math.abs(a.change24hPct) : -1;
    const bc = isNum(b.change24hPct) ? Math.abs(b.change24hPct) : -1;
    return bc - ac;
  });
  const changes = ranked.filter(fresh).map(row => row.change24hPct).filter(isNum);
  const max = Math.max(0, ...changes.map(Math.abs));
  const segments = [
    [d.advances, changes.filter(x => x > 0).length, 'bg-up'],
    [d.flat, changes.filter(x => x === 0).length, 'bg-ink-4'],
    [d.declines, changes.filter(x => x < 0).length, 'bg-down'],
  ] as const;
  return <>
    {changes.length > 0 ? <>
      <div className="mt-4 flex h-2" aria-hidden>
        {segments.map(([label, count, color]) => <div key={label}
          className={color + ' motion-safe:transition-[width] motion-safe:duration-150'}
          style={{ width: count / changes.length * 100 + '%' }} />)}
      </div>
      <div className="mt-2 mb-3 flex justify-between text-sm">
        {segments.map(([label, count]) => <span key={label}>{label} <b className={numeric}>{count}</b></span>)}
      </div>
    </> : <p className="sf-empty">{d.pending}</p>}
    <div className="max-h-80 overflow-auto divide-y divide-line">
      {ranked.map(row => {
        const change = row.change24hPct;
        const valid = fresh(row);
        return <button key={row.symbol} type="button" onClick={() => setSelectedSymbol(row.symbol)}
          aria-pressed={selectedSymbol === row.symbol}
          className="grid w-full grid-cols-[minmax(4rem,1fr)_auto_auto] items-center gap-x-2 px-2 py-2 text-right text-sm hover:bg-hover aria-pressed:bg-tide-soft aria-pressed:text-tide">
          <span className="truncate text-left" title={row.symbol}>
            {row.symbol.replace('/USDT', '')}
            {isNum(row.fundingRate8h) && <span className="mt-0.5 block text-[11px] text-ink-4">
              {d.funding} {formatNum(row.fundingRate8h * 100, 4, '%')}
            </span>}
          </span>
          <Tick value={row.tickerPrice} fresh={valid} />
          <span className={numeric + ' w-20 ' + (!isNum(change) || !change || !valid ? 'text-ink-3' : change > 0 ? 'text-up' : 'text-down')}>
            {formatPercent(change)}
          </span>
          {valid ? <span className="relative col-span-3 mt-1 h-1 bg-inset" aria-hidden>
            {max > 0 && isNum(change) && <span className={'absolute inset-y-0 motion-safe:transition-[width] motion-safe:duration-150 ' +
              (change >= 0 ? 'left-1/2 bg-up' : 'right-1/2 bg-down')} style={{ width: Math.abs(change) / max * 50 + '%' }} />}
          </span> : <span className="col-span-3 text-xs"><Stamp
            at={receipt(row.quotedAt, now, 15000) === 'received' ? row.tickerCloseTime : row.quotedAt}
            now={now} error={tickerFeed.error} /></span>}
        </button>;
      })}
    </div>
  </>;
}

interface BarsProps { bars: KlineBar[]; frame: TimeFrame }

function Distribution({ bars, frame }: BarsProps) {
  const d = useLabels();
  const samples = useMemo(() => closedReturns(bars, frame).slice(-120).map(p => p.value), [bars, frame]);
  const counts = histogram(samples);
  const peak = Math.max(...counts);
  const extent = Math.max(...samples.map(Math.abs));
  return <div className="min-w-0">
    <h3>{d.distribution}</h3>
    <p className="sf-panel-meta">{d.bins} · n = {samples.length}</p>
    {counts.length ? <figure className={'mt-4 text-xs ' + numeric} aria-label={d.distribution}>
      <div className="flex h-40 items-end gap-1 border-b border-line">
        {counts.map((count, i) => <div key={i} className="flex h-full min-w-0 flex-1 flex-col justify-end text-center">
          <span>{count || ''}</span>
          <div className={'motion-safe:transition-[height] motion-safe:duration-150 ' + (i === 6 ? 'bg-ink-4' : i < 6 ? 'bg-down' : 'bg-up')}
            style={{ height: count / peak * 85 + '%' }} />
        </div>)}
      </div>
      <figcaption className="mt-2 flex justify-between text-ink-3">
        <span>{formatPercent(-extent)}</span><span>0</span><span>{formatPercent(extent)}</span>
      </figcaption>
    </figure> : <p className="sf-empty">{frame.endsWith('M') ? d.unsupported : d.pending}</p>}
  </div>;
}

function PairedReturns({ bars, frame, symbol, other, now }: BarsProps & { symbol: string; other: string; now: number }) {
  const d = useLabels();
  const [data, setData] = useState<{ at?: number; bars: KlineBar[]; error?: string }>({ bars: empty });
  const load = useCallback(async () => {
    const clean = other.replace('/', '');
    const query = new URLSearchParams({ symbol: clean, interval: frame, limit: '90' });
    try {
      const res = await apiFetch('/api/binance/klines?' + query, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const payload = await res.json();
      const candles = parseKlineRows(payload?.klines);
      if (payload?.symbol !== clean || payload.interval !== frame || !candles.length || payload.error) throw new Error('No matching bars');
      setData({ at: Date.now(), bars: candles });
    } catch (error) {
      setData(prev => ({ ...prev, error: String(error) }));
    }
  }, [other, frame]);
  usePolling(load, 60_000);
  const { n, r, pairs } = useMemo(() => compareBars(bars, data.bars, frame), [bars, data.bars, frame]);
  const extent = Math.max(...pairs.flatMap(p => [Math.abs(p.x), Math.abs(p.y)])) || 1;
  const last = data.bars.at(-1)?.timestamp;
  return <>
    <div className={small + ' mt-3'}>
      <strong className={'text-xl text-ink ' + numeric}>r = {formatNum(r, 3)}</strong>
      <span>n = {n}</span>
      <span>{d.receivedPair} <Stamp at={data.at} now={now} ttl={75000} error={data.error} /></span>
      {isNum(last) && (last > now || klineFreshness(last, frame, now) === 'stale') && <span className="text-warn">{d.stale}</span>}
    </div>
    {n ? <figure className="mt-2 flex flex-wrap items-center gap-4">
      <svg viewBox="-105 -105 210 210" width="174" height="174" role="img" aria-label={symbol + ' × ' + other}>
        <path d="M-100 0H100 M0 -100V100" className="stroke-line-strong" />
        <path d="M-100 -100H100V100H-100Z" className="stroke-line fill-none" />
        {pairs.map((p, i) => <circle key={p.time} cx={100 * p.x / extent} cy={-100 * p.y / extent}
          r={i === n - 1 ? 4 : 2.8} className={i === n - 1 ? 'fill-ink' : 'fill-tide'} opacity={i === n - 1 ? 1 : .6}>
          <title>{utcTime(p.time, true)} UTC · {formatPercent(p.x)} / {formatPercent(p.y)}</title>
        </circle>)}
      </svg>
      <figcaption className={'text-xs leading-6 text-ink-3 ' + numeric}>
        X · {symbol}<br />Y · {other}<br />±{formatNum(extent * 100, 3)}%<br />
        {utcTime(pairs[0].time, true)} UTC<br />→ {utcTime(pairs[n - 1].time, true)} UTC
      </figcaption>
    </figure> : <p className="sf-empty">{d.pending}</p>}
  </>;
}

function Analytics({ rows, bars, frame, now }: BarsProps & { rows: MarketSnapshot[]; now: number }) {
  const d = useLabels();
  const { selectedSymbol, setSelectedTimeframe } = useSigForge();
  const [choice, setChoice] = useState('');
  const options = rows.map(row => row.symbol).filter(s => s !== selectedSymbol);
  const other = options.includes(choice) ? choice : options[0];
  return <Panel title={d.compare} meta={d.note} actions={
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label={d.timeframe} className="flex flex-wrap">
        {frames.map(tf => <button key={tf} type="button" className={control} aria-pressed={frame === tf}
          onClick={() => setSelectedTimeframe(tf)}>{tf}</button>)}
      </div>
      {other && !frame.endsWith('M') &&
        <label className={small}>{d.pair} <select value={other} onChange={e => setChoice(e.target.value)}>
          {options.map(s => <option key={s}>{s}</option>)}
        </select></label>}
    </div>
  }>
    <div className="grid gap-8 md:grid-cols-2">
      <div>{frame.endsWith('M') ? <p className="sf-empty">{d.unsupported}</p> :
        other ? <PairedReturns key={other + frame} symbol={selectedSymbol} other={other} frame={frame} bars={bars} now={now} />
          : <p className="sf-empty">{d.needPair}</p>}</div>
      <Distribution bars={bars} frame={frame} />
    </div>
  </Panel>;
}

export default function MarketObserver() {
  const d = useLabels();
  const { selectedSymbol, currentSnapshot: snap, selectedTimeframe: frame, marketSnapshots, backendConnected, safetyState, environment, tickerFeed } = useSigForge();
  const [view, setView] = useState<typeof views[number]>('compare');
  const [, refresh] = useState(0);
  usePolling(useCallback(async () => refresh(x => x + 1), []), 1000);
  const now = Date.now();
  const rows = Object.values(marketSnapshots).filter(row => isNum(row.tickerPrice));
  const bars = snap?.klineInterval === frame ? snap.klines : empty;
  const { low24h: low, high24h: high, tickerPrice: last } = snap ?? {};
  const key = selectedSymbol + '|' + frame;
  const status = receipt(snap?.tickerCloseTime, now, 15000);
  const fresh = freshQuote(snap, now, tickerFeed.error);
  const changeTone = !fresh || !isNum(snap?.change24hPct) || snap.change24hPct === 0 ? undefined : snap.change24hPct > 0 ? 'up' as const : 'down' as const;
  return <div className="grid min-w-0 gap-4">
    <ScreenHead title={d.title + ' · ' + selectedSymbol} lede={d.lede}
      actions={<div className={small}>
        <span className={numeric}>{environment}</span>
        <span className={!backendConnected ? 'text-warn' : ''}>{backendConnected ? d.backend : d.disconnected}</span>
        <span className={safetyState !== 'NORMAL' ? 'text-warn' : ''}>{d.safety} · {safetyState}</span>
      </div>}>
      <Readout label={selectedSymbol}>
        <ReadoutItem lead label={d.ticker} value={<Tick key={selectedSymbol} value={last} fresh={fresh} />} note={formatPercent(snap?.change24hPct) + ' · 24h'} tone={changeTone} />
        <ReadoutItem label={d.mark} value={price(snap?.markPrice)} note={d.index + ' ' + price(snap?.indexPrice)} />
        <ReadoutItem label={d.basis} value={formatBps(snap?.basisBps)} />
        <ReadoutItem label={d.funding} value={isNum(snap?.fundingRate8h) ? formatNum(snap.fundingRate8h * 100, 5, '%') : NO_DATA}
          note={d.next + ' ' + utcTime(snap?.nextFundingTime, true) + ' UTC'} />
        <ReadoutItem label={d.oi} value={formatCompactUsd(snap?.openInterestUsd)} note={formatPercent(snap?.openInterestDelta24h) + ' · 24h'} />
        <ReadoutItem label={d.turnover} value={formatCompactUsd(snap?.quoteVolume24h).replace('$', '')} note="USDT" />
        <ReadoutItem label={d.range} value={isNum(low) && isNum(high) ? `${price(low)} – ${price(high)}` : NO_DATA} />
      </Readout>
      <div className={small + ' pt-3'}>
        <span>{d.ticker} · <Stamp at={snap?.quotedAt} now={now} error={tickerFeed.error} /></span>
        <span className={status === 'stale' ? 'text-warn' : ''}>{d.source} · {utcTime(snap?.tickerCloseTime, true)} UTC {status === 'stale' && d.stale}</span>
        <span>{d.oi} · <Stamp at={snap?.oiReceivedAt} now={now} ttl={75_000} /></span>
      </div>
    </ScreenHead>
    <Panel title={d.breadth} meta={d.sample}>
      <Watchlist rows={rows} now={now} />
    </Panel>
    <div className="border-y border-line bg-surface px-6 py-4">
      <div role="group" aria-label={d.tabs} className="flex flex-wrap gap-1">
        {views.map(id => <button type="button" key={id} className={control} aria-pressed={view === id}
          onClick={() => setView(id)}>{d[id]}</button>)}
      </div>
      <p className="sf-panel-meta">{d.viewNote}</p>
    </div>
    {view === 'compare' && <Analytics key={key} rows={rows} frame={frame} bars={bars} now={now} />}
    {view === 'overview' && <MarketOverviewView />}
    {view === 'feed' && <PublicFeed />}
    {view === 'replay' && <MarketTapeReplay />}
  </div>;
}
