import { matchedReturns } from './marketObserver';
import { parseTape, frameAt } from './marketTape';

export const contracts = ['BTCUSDT','ETHUSDT'] as const;
export type Contract = typeof contracts[number];

export function fresh(now: number, event: number, ttl = 5000) {
  return Number.isSafeInteger(event) && event <= now && now - event <= ttl;
}

type Sample = { time:number; mid:number; imbalance:number };
function observations(source:unknown, now:number) {
  const samples:Sample[] = [];
  const returns:{time:number;value:number}[] = [];
  if (source != null && (!Array.isArray(source) || source.length>61)) throw Error('window');
  for (const row of (source ?? []) as unknown[]) {
    if (!Array.isArray(row) || row.length!==3) throw Error('sample');
    const [stamp, mid, imbalance] = row;
    const prev = samples.at(-1);
    if (!Number.isSafeInteger(stamp) || !Number.isFinite(mid) || mid<=0 || !Number.isFinite(imbalance)
      || Math.abs(imbalance)>1 || (prev && stamp<=prev.time)) throw Error('sample');
    if (!fresh(now, stamp*1000,61000)) continue;
    samples.push({time:stamp,mid,imbalance});
    if (prev && stamp===prev.time+1) returns.push({time:stamp,value:mid/prev.mid-1});
  }
  return {samples, returns};
}

export async function readServerFeed(signal:AbortSignal) {
  const response = await fetch('/ui/react/observation/live.json', {
    method:'GET', cache:'no-store', credentials:'same-origin', mode:'same-origin', redirect:'error', signal,
  });
  if (response.status!==200 || response.headers.get('content-type')?.split(';')[0] !== 'application/json' ||
      Number(response.headers.get('content-length'))>262144 || !response.body) throw Error('unavailable');
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8', {fatal:true});
  let bytes=0, output='';
  try {
    for (;;) {
      const {value, done} = await reader.read();
      if (done) return output + decoder.decode();
      bytes += value.byteLength;
      if (bytes>262144) throw Error('size');
      output+=decoder.decode(value,{stream:true});
    }
  } finally {
    await reader.cancel();
  }
}

export function readFeed(text: string, symbol: Contract, now: number) {
  const data = JSON.parse(text);
  if (data.status !== 'RUNNING' || !fresh(now, data.updated_ms)) throw Error('offline');
  const { book, trades, raw_trades, funding, oi, status } = data.symbols[symbol];
  const depth = status === 'SYNCED' && book && fresh(now, book.E)
    ? frameAt(parseTape(JSON.stringify({ ...book, s:symbol, e:'snapshot' })),0).book : undefined;
  function tape(source: {e:string;s:string}[] = [], kind: 'trade' | 'aggTrade') {
    const rows = source.slice(0,10).reverse();
    if (rows.some(row => row.e !== kind || row.s !== symbol)) throw Error('symbol');
    if (!rows.length) return [];
    const parsed = parseTape(rows.map(r => JSON.stringify(r)).join('\n'));
    return frameAt(parsed,parsed.length-1).prints.filter(p => fresh(now,p.E,15000));
  }
  const number = (value: unknown) => typeof value === 'string' && /^-?\d+(\.\d+)?$/.test(value) && Number.isFinite(+value) ? +value : null;
  const interest = number(oi?.openInterest);
  const counters = data.counters?.[symbol] ?? {};
  const quality = data.quality?.[symbol] ?? null;
  const count = (value:unknown) => typeof value==='number' && Number.isSafeInteger(value) && value>=0 ? value : null;
  const finite = (value:unknown) => typeof value==='number' && Number.isFinite(value) ? value : null;
  const missing = counters.trade_missing_ids;
  const series = contracts.map(s=>({
    symbol:s, ...observations(data.symbols[s]?.status==='SYNCED' && fresh(now,data.symbols[s]?.book?.E) ?
      data.window?.[s] : undefined, now)
  }));
  const {n,r} = matchedReturns(series[0].returns,series[1].returns);
  return {
    stamp: data.updated_ms as number, depth,
    prints: tape(trades,'aggTrade'), raw: tape(raw_trades,'trade'),
    funding: fresh(now,funding?.E,10000) ? number(funding.r) : null,
    interest: fresh(now,oi?.E,30000) && interest !== null && interest >= 0 ? interest : null,
    missing: count(missing), applied:count(counters.applied), snapshot:count(counters.snapshot),
    gaps:count(counters.agg_break), rawCount:count(counters.trade_unique),
    segment:data.rolling===true ? count(data.segment) : null,
    coverageRatio: finite(quality?.raw_trade_coverage_ratio),
    gapCount: count(quality?.raw_trade_gap_count),
    headClipped: count(quality?.head_clipped_agg_trades ?? counters.agg_head_clipped),
    resyncCount: count(quality?.depth_resync_count ?? counters.depth_retry),
    depthP95Ms: finite(quality?.latency_ms?.depth?.p95),
    age:depth ? now-depth.E : null, series, n, r,
  };
}
