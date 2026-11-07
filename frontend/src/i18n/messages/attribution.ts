import { defineMessages } from '../define';

export default defineMessages(
  {
    kind: {
      live_alpha: '成交（execution truth，含 testnet/demo）',
      paper_alpha: 'Paper（非经济真相）',
    },
    table: {
      bySymbol: '按标的',
      byRegime: '按市场状态',
      byAlpha: '按 Alpha',
    },
    key: {
      symbol: '交易对',
      regime: '市场状态',
      alpha: 'Alpha',
    },
    col: {
      trades: '交易数',
      wins: '盈利数',
      winRate: '胜率',
      totalPnlPct: '总盈亏 %',
      avgPnlPct: '平均盈亏 %',
      totalPnlUsdt: '总盈亏 USDT',
    },
    loading: '加载中…',
    requestFailed: '请求失败：{error}',
    unavailable: '不可用：{reason}',
    footer: '记录 {records} · 跳过 {skipped} · 来源 {source}',
    byFactor: '按因子',
    factorUnwired: '未接线：成交记录无因子标签',
    readOnly: '只读归因，不参与任何门禁或授权。',
  },
  {
    kind: {
      live_alpha: 'Fills (execution truth, incl. testnet/demo)',
      paper_alpha: 'Paper (not economic truth)',
    },
    table: {
      bySymbol: 'By Symbol',
      byRegime: 'By Regime',
      byAlpha: 'By Alpha',
    },
    key: {
      symbol: 'Symbol',
      regime: 'Regime',
      alpha: 'Alpha',
    },
    col: {
      trades: 'Trades',
      wins: 'Wins',
      winRate: 'Win rate',
      totalPnlPct: 'Total PnL %',
      avgPnlPct: 'Avg PnL %',
      totalPnlUsdt: 'Total PnL USDT',
    },
    loading: 'Loading…',
    requestFailed: 'Request failed: {error}',
    unavailable: 'Unavailable: {reason}',
    footer: 'records {records} · skipped {skipped} · source {source}',
    byFactor: 'By Factor',
    factorUnwired: 'Not wired: fill records carry no factor tags',
    readOnly: 'Read-only attribution; it never feeds any gate or authorization.',
  },
);
