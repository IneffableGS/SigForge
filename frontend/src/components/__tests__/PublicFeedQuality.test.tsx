import { describe, expect, it } from 'vitest';
import { readFeed } from '../../utils/publicFeed';

describe('PublicFeed quality & coverage parsing (M01/M02)', () => {
  it('parses coverage ratio, gap count, head-clipped aggTrades, resyncs and depth P95', () => {
    const now = 1_700_000_005_000;
    const payload = {
      status: 'RUNNING',
      updated_ms: now - 500,
      rolling: true,
      segment: 2,
      symbols: {
        BTCUSDT: {
          status: 'SYNCED',
          book: {
            E: now - 400,
            lastUpdateId: 100,
            bids: [['50000', '1.0']],
            asks: [['50001', '1.2']],
          },
          trades: [],
          raw_trades: [],
          funding: { E: now - 1000, r: '0.0001', T: now + 3600_000 },
          oi: { E: now - 2000, openInterest: '12345.6' },
        },
        ETHUSDT: {
          status: 'SYNCING',
          trades: [],
          raw_trades: [],
        },
      },
      counters: {
        BTCUSDT: {
          applied: 465,
          snapshot: 1,
          agg_break: 0,
          trade_unique: 9108,
          trade_missing_ids: 233,
          agg_head_clipped: 58,
          depth_retry: 2,
        },
        ETHUSDT: {},
      },
      quality: {
        BTCUSDT: {
          raw_trade_unique: 9108,
          raw_trade_missing_ids: 233,
          raw_trade_coverage_ratio: 0.975056,
          raw_trade_gap_count: 1,
          head_clipped_agg_trades: 58,
          depth_resync_count: 2,
          latency_ms: { depth: { count: 465, p50: 180, p95: 288, max: 880 } },
        },
      },
      window: { BTCUSDT: [], ETHUSDT: [] },
    };

    const parsed = readFeed(JSON.stringify(payload), 'BTCUSDT', now);
    expect(parsed.missing).toBe(233);
    expect(parsed.coverageRatio).toBeCloseTo(0.975056, 6);
    expect(parsed.gapCount).toBe(1);
    expect(parsed.headClipped).toBe(58);
    expect(parsed.resyncCount).toBe(2);
    expect(parsed.depthP95Ms).toBe(288);
  });
});
