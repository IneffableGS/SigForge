import { defineMessages } from '../define';

export default defineMessages(
  {
    title: '市场状态看板',
    subtitle: 'RegimeEngineV3 · universe v2 · 仅作研究参考，不构成交易意图',
    newestBar: ' · 最新 K 线 {age}',
    stale: ' · 数据已过期',
    unavailable: '暂无市场状态数据',
    reasonLabel: '原因：',
    refresh: '刷新',
    col: {
      symbol: '交易对',
      state: '状态',
      confidence: '置信度',
      trendGap: '趋势差',
      range: '波动区间（14）',
      invalidation: '失效条件',
    },
    state: {
      trendDown: '趋势下行',
      trendUp: '趋势上行',
      trend: '趋势',
      ranging: '震荡',
      highVol: '高波动',
      warmup: '预热中',
    },
  },
  {
    title: 'Market Regime Board',
    subtitle: 'RegimeEngineV3 · universe v2 · research reference only, never a trade intent',
    newestBar: ' · newest bar {age}',
    stale: ' · data stale',
    unavailable: 'Regime data not available',
    reasonLabel: 'Reason: ',
    refresh: 'Refresh',
    col: {
      symbol: 'Symbol',
      state: 'State',
      confidence: 'Conf.',
      trendGap: 'Trend gap',
      range: 'Range (14)',
      invalidation: 'Invalidation',
    },
    state: {
      trendDown: 'Trending down',
      trendUp: 'Trending up',
      trend: 'Trending',
      ranging: 'Ranging',
      highVol: 'High volatility',
      warmup: 'Warming up',
    },
  },
);
