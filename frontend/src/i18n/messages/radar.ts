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
  },
);
