import { parseTape, frameAt } from './marketTape';

export const contracts = ['BTCUSDT','ETHUSDT'] as const;
export type Contract = typeof contracts[number];

export function fresh(now: number, event: number, ttl = 5000) {
  return Number.isSafeInteger(event) && event <= now && now - event <= ttl;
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
  const missing = data.counters?.[symbol]?.trade_missing_ids;
  return {
    stamp: data.updated_ms as number, depth,
    prints: tape(trades,'aggTrade'), raw: tape(raw_trades,'trade'),
    funding: fresh(now,funding?.E,10000) ? number(funding.r) : null,
    interest: fresh(now,oi?.E,30000) && interest !== null && interest >= 0 ? interest : null,
    missing: Number.isSafeInteger(missing) && missing >= 0 ? Number(missing) : null,
  };
}
