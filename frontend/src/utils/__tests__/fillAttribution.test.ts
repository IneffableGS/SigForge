import { describe, expect, it } from 'vitest';

import { parseFillAttribution } from '../fillAttribution';

describe('parseFillAttribution', () => {
  it('reads totals, books and contracts as the backend gives them', () => {
    const v = parseFillAttribution({
      totals: { fills: 22, notional_usdt: 342.88, realized_pnl_usdt: -6.79, fees_usdt: 0.17, net_usdt: -6.96, other_fee_fills: 0 },
      by_book: [{ book: 'weekly_book', symbols: ['XRPUSDT', 'ETHUSDT'], fills: 22, notional_usdt: 342.88, realized_pnl_usdt: -6.79, fees_usdt: 0.17, net_usdt: -6.96 }],
      by_symbol: [{ symbol: 'XRPUSDT', book: 'weekly_book', fills: 6, buy_qty: 10, sell_qty: 12, notional_usdt: 80, realized_pnl_usdt: -3.6, fees_usdt: 0.03, net_usdt: -3.63, last_ms: 1794190339872 }],
      since_ms: 1793891607343,
      until_ms: 1794190339872,
    });
    expect(v.totals?.net_usdt).toBe(-6.96);
    expect(v.byBook[0].symbols).toEqual(['XRPUSDT', 'ETHUSDT']);
    expect(v.bySymbol[0]).toMatchObject({ symbol: 'XRPUSDT', book: 'weekly_book', net_usdt: -3.63 });
    expect(v.sinceMs).toBe(1793891607343);
  });

  it('keeps everything missing when there is no fill journal', () => {
    expect(parseFillAttribution({ totals: null, by_book: [], by_symbol: [], since_ms: null, until_ms: null })).toEqual({
      totals: null,
      byBook: [],
      bySymbol: [],
      sinceMs: null,
      untilMs: null,
    });
    expect(parseFillAttribution(null).totals).toBeNull();
  });

  it('drops rows with an unknown book or no net instead of inventing values', () => {
    const v = parseFillAttribution({
      totals: { fills: 1, notional_usdt: 1, realized_pnl_usdt: 0, fees_usdt: null, net_usdt: 0 },
      by_book: [{ book: 'mystery', net_usdt: 1 }],
      by_symbol: [{ symbol: 'X', book: 'other' }],
    });
    expect(v.totals).toBeNull();
    expect(v.byBook).toEqual([]);
    expect(v.bySymbol).toEqual([]);
  });
});
