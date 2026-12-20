import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { setLocale } from '../../i18n';
import { useSigForge } from '../../context/SigForgeContext';
import MarketObserver from '../MarketObserver';

vi.mock('../../context/SigForgeContext', () => ({ useSigForge: vi.fn() }));
const now = Date.UTC(2026, 1, 1);
function render(current: Record<string, unknown> | null = null, error: string | null = null) {
  vi.setSystemTime(now);
  const snapshot = current ? { symbol: 'AAA/USDT', ...current } : null;
  vi.mocked(useSigForge).mockReturnValue({
    selectedSymbol: 'AAA/USDT', selectedTimeframe: '1m', environment: 'TESTNET', safetyState: 'UNKNOWN',
    backendConnected: false, currentSnapshot: snapshot, marketSnapshots: snapshot ? { 'AAA/USDT': snapshot } : {},
    tickerFeed: { updatedAt: null, error }, klineError: null,
  } as unknown as ReturnType<typeof useSigForge>);
  return renderToStaticMarkup(<MarketObserver />);
}

afterEach(() => {
  vi.useRealTimers();
  setLocale('zh-CN');
});

describe('Market observer display boundaries', () => {
  it('shows disconnected and missing states without fabricating trades, samples or a working chart', () => {
    const html = render();
    expect(html).toContain('后端快照不可用');
    expect(html).toContain('UNKNOWN');
    expect(html).toContain('暂无可用样本');
    expect(html).toContain('研究台账和账户成交不在这一页');
    expect(html).not.toContain('价格与成交量');
    expect(html).not.toContain('0.00%');
  });
  it('keeps the last ticker independent of a K-line close or a previous timeframe', () => {
    const html = render({ lastPrice: 4321, tickerPrice: 1234, fundingRate8h: 0.0001,
      klineInterval: '5m', klines: [{ timestamp: now, close: 4321 }], tickerCloseTime: now, quotedAt: now });
    expect(html).toContain('1234.00');
    expect(html).not.toContain('4321');
    expect(html).not.toContain('价格与成交量');
    expect(html).toContain('0.01000%');
  });
  it('excludes old upstream closes and transport errors from breadth even on recent local receipt', () => {
    setLocale('en');
    const fresh = { tickerPrice: 23, tickerCloseTime: now, quotedAt: now, change24hPct: .15 };
    expect(render(fresh)).toContain('Up <b');
    expect(render({ ...fresh, tickerCloseTime: now - 15_001 })).not.toContain('Up <b');
    expect(render(fresh, 'HTTP 503')).toContain('Read failed');
    expect(render(fresh, 'HTTP 503')).not.toContain('Up <b');
    const stale = render({ ...fresh, quotedAt: now - 15001 });
    expect(stale).toContain('Stale');
    expect(stale).not.toContain('Up <b');
    expect(stale).toContain('text-ink-4">23.0000');
  });
  it('uses at most 120 valid closed returns and omits the oldest or gapped observations', () => {
    const klines = Array.from({ length: 126 }, (_, i) => ({
      timestamp: now - (125 - i) * 60_000, close: 12 + i, high: 12 + i, low: 12 + i, open: 12 + i, volume: 1,
    }));
    klines.splice(90, 1);
    const html = render({ klineInterval: '1m', klines });
    expect(html).not.toContain('价格与成交量');
    expect(html).toContain('n = 120');
    expect(render({ klineInterval: '1m', klines: klines.slice(-121) })).toContain('n = 117');
  });
  it('binds the distribution to the selected market and hides it without a closed successor', () => {
    setLocale('en');
    const klines = [0, 1, 2, 3].map(i => ({
      timestamp: now - (3 - i) * 60_000, close: 10 + i, high: 10 + i, low: 10 + i, open: 10 + i, volume: 2,
    }));
    const matching = { klineInterval: '1m', klines };
    const html = render(matching);
    expect(html).toContain('aria-label="Closed returns"');
    expect(html).toContain('n = 2');
    for (const stale of [
      { ...matching, symbol: 'BBB/USDT' },
      { ...matching, klineInterval: '5m' },
      { ...matching, klines: klines.slice(0, 2) },
      { ...matching, klines: klines.map(b => ({ ...b, timestamp: b.timestamp + 300_000 })) },
    ]) {
      expect(render(stale)).not.toContain('aria-label="Closed returns"');
    }
  });
});
