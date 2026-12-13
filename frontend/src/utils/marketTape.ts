// Standalone browser replay. No shared feed, account, or persistence.
export const MAX_BYTES = 2 * 1024 * 1024;
type Stamp = { E: number; symbol: string; id: number };
type Level = { price: string; qty: string };
type Book = Stamp & { kind: 'snapshot' | 'bookTicker'; bids: Level[]; asks: Level[] };
type Print = Stamp & Level & { kind: 'trade' | 'aggTrade'; sell: boolean };
export type TapeRow = Book | Print;

function requireValid(value: unknown): asserts value {
  if (!value) throw Error('INVALID_TAPE');
}
function decimal(v: unknown): string {
  requireValid(typeof v === 'string' && /^\d{1,18}(?:\.\d{1,18})?$/.test(v) && Number(v) > 0);
  return v;
}
function levels(raw: unknown, sign: number): Level[] {
  requireValid(Array.isArray(raw) && raw.length && raw.length <= 1000);
  let prev: number | undefined;
  return raw.map(pair => {
    requireValid(Array.isArray(pair) && pair.length === 2);
    const price = decimal(pair[0]);
    requireValid(prev === undefined || (Number(price) - prev) * sign > 0);
    prev = Number(price);
    return { price, qty: decimal(pair[1]) };
  }).slice(0, 10);
}

export function parseTape(text: string): TapeRow[] {
  requireValid(text.length <= MAX_BYTES && new TextEncoder().encode(text).length <= MAX_BYTES);
  const events: TapeRow[] = [];
  let symbol: string | undefined;
  let tradeType: string | undefined;
  let bookId = -1, tradeId = -1;
  for (const line of text.trim().split('\n')) {
    requireValid(events.length < 5000 && line.trim());
    const parsed = JSON.parse(line);
    const row = parsed.data ?? parsed;
    const { e, E, s } = row;
    requireValid(typeof s === 'string' && /^[A-Z0-9_]{1,32}$/.test(s));
    symbol ??= s;
    requireValid(symbol === s && Number.isSafeInteger(E) && E >= 1e12 && E < 1e13 &&
      E >= (events.at(-1)?.E ?? 0));
    if (e === 'trade' || e === 'aggTrade') {
      tradeType ??= e;
      const id = e === 'trade' ? row.t : row.a;
      requireValid(tradeType === e && Number.isSafeInteger(id) && id > tradeId && typeof row.m === 'boolean');
      tradeId = id;
      events.push({ E, symbol, kind:e, id, sell:row.m, price:decimal(row.p), qty:decimal(row.q) });
    } else {
      requireValid(e === 'snapshot' || e === 'bookTicker');
      const snapshot = e === 'snapshot';
      const id = snapshot ? row.lastUpdateId : row.u;
      requireValid(Number.isSafeInteger(id) && id > bookId);
      bookId = id;
      const bids = levels(snapshot ? row.bids : [[row.b,row.B]], -1);
      const asks = levels(snapshot ? row.asks : [[row.a,row.A]], 1);
      requireValid(Number(bids[0].price) < Number(asks[0].price));
      events.push({ E, symbol, kind:e, id, bids, asks });
    }
  }
  return events;
}

export function frameAt(rows: TapeRow[], index: number) {
  let book: Book | undefined;
  const prints: Print[] = [];
  for (let i = index; i >= 0 && (!book || prints.length < 10); --i) {
    const item = rows[i];
    if ('bids' in item) book ??= item;
    else if (prints.length < 10) prints.push(item);
  }
  return { book, prints };
}
