import { describe, expect, it } from 'vitest';
import {
  accountFillsToStream,
  accountOrdersToStream,
  summarizeFills,
} from '../executionStream';

// Real row shapes: GET /api/experimental/mainnet/fills and /orders (2026-11-10).
const ACCOUNT_FILLS = [
  {
    symbol: 'XRPUSDT', trade_id: '3403269793', order_id: '166901652277', client_order_id: 'sfx-202611090211-5',
    side: 'SELL', position_side: 'BOTH', qty: '25.8', price: '1.1159', commission: '0.01439511',
    commission_asset: 'USDT', maker: false, realized_pnl: '-3.59652', trade_ms: 1794190339000, source: 'stream',
  },
  {
    symbol: 'TRXUSDT', trade_id: '723281588', order_id: '19292596028', client_order_id: 'sfx-202611090211-6',
    side: 'BUY', position_side: 'BOTH', qty: '44', price: '0.31889', commission: '0.0001', commission_asset: 'BNB',
    maker: true, realized_pnl: '0', trade_ms: 1794190339872, source: 'stream',
  },
];
const ACCOUNT_ORDERS = [
  {
    at: '2026-11-09T02:12:20.058360+00:00', client_order_id: 'sfx-202611090211-6', symbol: 'TRXUSDT', side: 'BUY',
    quantity: '44', purpose: 'increase', notional_usdt: 14.03, reduce_only: false, outcome: 'FILLED', detail: null,
    executed_qty: '44', avg_price: null, exchange_order_id: 19292596028,
  },
  { at: '2026-11-09T02:12:21+00:00', client_order_id: null, symbol: 'ZECUSDT', side: 'SELL', quantity: '0.01', purpose: 'exit', outcome: 'ERROR', detail: '-2019 Margin is insufficient.' },
];
describe('account journal', () => {
  it('copies Binance fills verbatim and computes only the notional', () => {
    const [xrp, trx] = accountFillsToStream(ACCOUNT_FILLS);
    expect(xrp).toMatchObject({ symbol: 'XRP/USDT', side: 'SELL', qty: 25.8, price: 1.1159, fee: 0.01439511, feeAsset: 'USDT', realizedPnl: -3.59652, maker: false, orderRef: '166901652277' });
    expect(xrp.notional).toBeCloseTo(28.79022, 5);
    expect(trx.maker).toBe(true);
  });

  it('keeps each order outcome and its reason', () => {
    const [filled, failed] = accountOrdersToStream(ACCOUNT_ORDERS);
    expect(filled).toMatchObject({ status: 'FILLED', purpose: 'increase', executedQty: 44, notional: 14.03 });
    expect(failed).toMatchObject({ status: 'ERROR', detail: '-2019 Margin is insufficient.', executedQty: null, notional: null });
  });
});

describe('summarizeFills', () => {
  it('sums USDT fees only and counts the rest instead of converting them', () => {
    const s = summarizeFills(accountFillsToStream(ACCOUNT_FILLS));
    expect(s.count).toBe(2);
    expect(s.feesUsdt).toBeCloseTo(0.01439511, 8);
    expect(s.otherFeeCount).toBe(1);
    expect(s.realizedPnl).toBeCloseTo(-3.59652, 5);
    expect(s.lastTime).toBe(1794190339872);
  });

  it('reads unknown as null, not zero', () => {
    expect(summarizeFills([])).toEqual({ count: 0, notional: null, feesUsdt: null, otherFeeCount: 0, realizedPnl: null, lastTime: null });
  });
});
