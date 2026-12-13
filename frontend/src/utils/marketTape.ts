// Standalone browser replay. No shared feed, account, or persistence.
export const MAX_BYTES = 2 * 1024 * 1024;
type Stamp = { E: number; symbol: string; id: number };
type Level = { price: string; qty: string };
type Book = Stamp & { kind: 'snapshot' | 'bookTicker' | 'depthUpdate'; bids: Level[]; asks: Level[] };
type Print = Stamp & Level & { kind: 'trade' | 'aggTrade'; sell: boolean };
export type TapeRow = Book | Print;

function requireValid(value: unknown): asserts value {
  if (!value) throw Error('INVALID_TAPE');
}
function decimal(v: unknown, allowZero = false): string {
  requireValid(typeof v === 'string' && /^\d{1,18}(?:\.\d{1,18})?$/.test(v) && (allowZero || Number(v) > 0));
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
  });
}

// Preserve exact decimal identity even for alternate spellings of the same price.
function priceKey(price: string) {
  const [whole, fraction = ''] = price.split('.');
  return BigInt(whole + fraction.padEnd(18, '0'));
}

// Mutate only the private working ladder. Each emitted frame retains its own top ten.
function updateSide(side: Level[], raw: unknown, sign: number) {
  requireValid(Array.isArray(raw) && raw.length <= 1000);
  const seen = new Set<bigint>();
  for (const pair of raw) {
    requireValid(Array.isArray(pair) && pair.length === 2);
    const price = decimal(pair[0]);
    const qty = decimal(pair[1], true);
    const key = priceKey(price);
    requireValid(!seen.has(key));
    seen.add(key);
    let lo = 0, hi = side.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if ((Number(side[mid].price) - Number(price)) * sign < 0) lo = mid + 1;
      else hi = mid;
    }
    const match = lo < side.length && Number(side[lo].price) === Number(price);
    if (match) requireValid(priceKey(side[lo].price) === key);
    if (Number(qty) === 0) {
      if (match) side.splice(lo, 1);
    } else side.splice(lo, match ? 1 : 0, { price, qty });
  }
  requireValid(side.length > 0 && side.length <= 1000);
}

export function bookMetrics(book: Book) {
  const bid = Number(book.bids[0].price), ask = Number(book.asks[0].price);
  const size = (side: Level[]) => side.reduce((total, level) => total + Number(level.qty), 0);
  const buy = size(book.bids), sell = size(book.asks);
  return { spreadBps: 20000 * (ask - bid) / (ask + bid), imbalance: (buy - sell) / (buy + sell) };
}

export function parseTape(text: string): TapeRow[] {
  requireValid(text.length <= MAX_BYTES && new TextEncoder().encode(text).length <= MAX_BYTES);
  const events: TapeRow[] = [];
  let symbol: string | undefined;
  let tradeType: string | undefined;
  let bookId = -1, tradeId = -1;
  let ladder: {bids: Level[]; asks: Level[]} | undefined;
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
      requireValid(e === 'snapshot' || e === 'bookTicker' || e === 'depthUpdate');
      const snapshot = e === 'snapshot';
      const id = snapshot ? row.lastUpdateId : row.u;
      requireValid(Number.isSafeInteger(id) && id > bookId);
      let bids: Level[], asks: Level[];
      if (e === 'depthUpdate') {
        // Normalized replay format: previous update ID must match, no skipped range.
        if (!ladder || row.pu !== bookId || row.U !== bookId + 1) throw Error('BROKEN_DEPTH_CHAIN');
        updateSide(ladder.bids, row.b, -1);
        updateSide(ladder.asks, row.a, 1);
        ({ bids, asks } = ladder);
      } else {
        bids = levels(snapshot ? row.bids : [[row.b,row.B]], -1);
        asks = levels(snapshot ? row.asks : [[row.a,row.A]], 1);
        ladder = snapshot ? { bids, asks } : undefined;
      }
      bookId = id;
      requireValid(Number(bids[0].price) < Number(asks[0].price));
      events.push({ E, symbol, kind:e, id, bids:bids.slice(0,10), asks:asks.slice(0,10) });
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
