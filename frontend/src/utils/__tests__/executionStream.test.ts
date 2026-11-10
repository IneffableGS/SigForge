import { describe, expect, it } from 'vitest';
import {
  accountFillsToStream,
  accountOrdersToStream,
  paperFillsToStream,
  paperOrdersToStream,
  summarizeFills,
} from '../executionStream';

// Real row shapes: GET /api/experimental/mainnet/fills and /orders (2026-11-10), GET /api/simulation/paper/state.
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
const PAPER_FILLS = [
  { fill_id: 'f1', order_id: 'o1', symbol: 'BTCUSDT', side: 'buy', qty: 0.001, price: 74000, fee: 0.0296, ts_s: 1794190000, decision_mid: 73990, slippage_bps: 1.35 },
  { fill_id: 'f2', order_id: 'o2', symbol: 'BTCUSDT', side: 'sell', qty: 0.001, price: 74100, fee: 0.0296, ts_s: 1794190100, decision_mid: null, slippage_bps: null },
];
const PAPER_ORDERS = [
  { order_id: 'o1', symbol: 'BTCUSDT', side: 'buy', qty: 0.001, status: 'FILLED', reason: null, decision_ts_s: 1794190000 },
  { order_id: 'o3', symbol: 'ETHUSDT', side: 'buy', qty: 0.5, status: 'EXPIRED', reason: 'no quote within 10 s', decision_ts_s: 1794190200 },
];

describe('account journal', () => {
  it('copies Binance fills verbatim and computes only the notional', () => {
    const [xrp, trx] = accountFillsToStream(ACCOUNT_FILLS);
    expect(xrp).toMatchObject({ symbol: 'XRP/USDT', side: 'SELL', qty: 25.8, price: 1.1159, fee: 0.01439511, feeAsset: 'USDT', realizedPnl: -3.59652, maker: false, slippageBps: null, orderRef: '166901652277' });
    expect(xrp.notional).toBeCloseTo(28.79022, 5);
    expect(trx.maker).toBe(true);
  });

  it('keeps each order outcome and its reason', () => {
    const [filled, failed] = accountOrdersToStream(ACCOUNT_ORDERS);
    expect(filled).toMatchObject({ status: 'FILLED', purpose: 'increase', executedQty: 44, notional: 14.03 });
    expect(failed).toMatchObject({ status: 'ERROR', detail: '-2019 Margin is insufficient.', executedQty: null, notional: null });
  });
});

describe('paper account', () => {
  it('lists fills newest first with the slippage the backend measured', () => {
    const [newest, oldest] = paperFillsToStream(PAPER_FILLS);
    expect(newest.id).toBe('f2');
    expect(newest.slippageBps).toBeNull();
    expect(oldest).toMatchObject({ side: 'BUY', notional: 74, fee: 0.0296, feeAsset: 'USDT', slippageBps: 1.35, realizedPnl: null });
  });

  it('lists orders newest first with the backend reason', () => {
    const [expired, filled] = paperOrdersToStream(PAPER_ORDERS);
    expect(expired).toMatchObject({ status: 'EXPIRED', detail: 'no quote within 10 s', side: 'BUY' });
    expect(filled.status).toBe('FILLED');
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
