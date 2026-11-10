import { defineMessages } from '../define';

export default defineMessages(
  {
    derivatives: {
      title: '跨市场衍生品雷达',
      feed: '主网数据源',
      col: {
        asset: '资产',
        lastPrice: '最新价',
        change24h: '24h 涨跌',
        funding8h: '8h 资金费率',
        openInterest: '持仓量（OI）',
        oiDelta: 'OI 24h 变化',
        basis: '永续基差',
        liquidations: '24h 爆仓',
      },
      long: '多',
      short: '空',
    },
    news: {
      title: '叙事雷达：精选快讯与宏观触发',
      empty: '该来源暂无快讯。',
      cat: {
        all: '全部来源',
        etf: 'ETF 资金流',
        crypto_fast: '加密快讯',
        macro_fed: '美联储宏观',
        regulatory: '监管',
      },
      sentiment: {
        BULLISH: '看涨',
        BEARISH: '看跌',
        NEUTRAL: '中性',
      },
    },
  },
  {
    derivatives: {
      title: 'Cross-Market Derivatives Radar',
      feed: 'Mainnet Data Feed',
      col: {
        asset: 'Asset',
        lastPrice: 'Last Price',
        change24h: '24h Chg',
        funding8h: '8h Funding',
        openInterest: 'Open Interest',
        oiDelta: 'OI 24h Delta',
        basis: 'Perp Basis',
        liquidations: '24h Liquidations',
      },
      long: 'L',
      short: 'S',
    },
    news: {
      title: 'Narrative Radar: Curated Flash News & Macro Triggers',
      empty: 'No headlines from this feed yet.',
      cat: {
        all: 'All Feeds',
        etf: 'ETF Flows',
        crypto_fast: 'Crypto Fast',
        macro_fed: 'Fed Macro',
        regulatory: 'Regulatory',
      },
      sentiment: {
        BULLISH: 'BULLISH',
        BEARISH: 'BEARISH',
        NEUTRAL: 'NEUTRAL',
      },
    },
  },
);
