import { defineMessages } from '../define';

// Text produced by the context and hooks (analysis status, audit-log entries, desk errors).
// Audit-log entries are rendered in the language that was active when they were written.
export default defineMessages(
  {
    status: {
      ready: '就绪',
      running: '{symbol}：后端分析中（单次请求，后端不分阶段回报进度，通常 10–20 秒）...',
      done: '{symbol} 分析完成：{regime}（{direction}）',
      failed: '分析失败 - 请检查服务器连接',
      stale: '{symbol} 的分析结果已丢弃：分析期间当前币种已切换为 {current}',
    },
    consensus: {
      volTierLev: '按波动率百分位分档（本次快照内 {vol}%，ATR {atr}）；只是建议，不是委员会投票的结果。',
    },
    role: {
      technical: 'MA20/MA50、RSI 与预测趋势的规则打分',
      flow: '多空比、清算、链上与 DeFi 资金流的规则打分',
      macro: '资金费率、全市场市值、美元与美债的规则打分',
      sentiment: '新闻情绪与情景推演',
      trend_follower: 'MA20/MA50、RSI 与预测趋势（规则代理）',
      funding_carry: '资金费率、持仓量与预测趋势（规则代理）',
      onchain_flow: '交易所净流量代理与鲸鱼活动（规则代理）',
    },
    audit: {
      analyzing: '正在通过服务端分析管线分析 {symbol}。',
      analysisDone: '{symbol} 的分析管线已完成。市场状态：{regime}，共识：{direction}（评分：{score}，信心：{conviction}%）。',
      analysisError: '{symbol} 分析出错：{error}。没有生成新的结论。',
      analysisStale: '{symbol} 的分析结果未采用：分析返回时当前币种已是 {current}，席位与共识不会写到另一个币种名下。',
      levUpdated: '执行杠杆已更新为 {lev}x。{rationale}',
      killEngaged: '已通过后端 SafetyStateMachine 启用 Kill Switch。原因：{reason}',
      killFailed: 'Kill Switch 启用失败：{error}',
      resumeOk: '后端已接受恢复交易。原因：{reason}',
      resumeRejected: '恢复交易被拒绝：{error}',
      backendFailed: '后端连接失败',
    },
    kline: {
      unsupported: '周期 {tf} 不受支持：{detail}',
      noBars: '未返回 K 线',
      noOlder: '后端没有返回更早的 K 线（后端可能还是旧版本，需要重启后才能分页）',
    },
    ticker: {
      empty: '行情接口没有返回任何交易对',
    },
  },
  {
    status: {
      ready: 'Ready',
      running: '{symbol}: backend analysis running (one request; the backend reports no per-stage progress, usually 10–20 s)...',
      done: '{symbol} analysis completed: {regime} ({direction})',
      failed: 'Analysis failed - check server connection',
      stale: 'Discarded the {symbol} analysis: the active symbol changed to {current} while it ran',
    },
    consensus: {
      volTierLev: 'Volatility-percentile tier (in-snapshot {vol}%, ATR {atr}); advisory only, not a council vote.',
    },
    role: {
      technical: 'Rule score from MA20/MA50, RSI and the forecast trend',
      flow: 'Rule score from long/short ratio, liquidations, on-chain and DeFi flow',
      macro: 'Rule score from funding, total market cap, USD and Treasury yields',
      sentiment: 'News sentiment and scenario simulation',
      trend_follower: 'MA20/MA50, RSI and the forecast trend (rule agent)',
      funding_carry: 'Funding rate, open interest and the forecast trend (rule agent)',
      onchain_flow: 'Exchange netflow proxy and whale activity (rule agent)',
    },
    audit: {
      analyzing: 'Analyzing {symbol} through the server-side analysis pipeline.',
      analysisDone: 'Analysis pipeline completed for {symbol}. Regime: {regime}, Consensus: {direction} (Score: {score}, Conviction: {conviction}%).',
      analysisError: 'Analysis error for {symbol}: {error}. No new verdict was produced.',
      analysisStale: 'The {symbol} analysis was not applied: the active symbol was already {current} when it returned, so its seats and consensus are not shown under another symbol.',
      levUpdated: 'Updated execution leverage to {lev}x. {rationale}',
      killEngaged: 'Kill switch engaged via backend SafetyStateMachine. Reason: {reason}',
      killFailed: 'Kill switch engage FAILED: {error}',
      resumeOk: 'Resume trading accepted by backend. Reason: {reason}',
      resumeRejected: 'Resume trading REJECTED: {error}',
      backendFailed: 'Backend connection failed',
    },
    kline: {
      unsupported: 'Interval {tf} unsupported: {detail}',
      noBars: 'No bars returned',
      noOlder: 'The backend returned no older bars (it may predate paging and need a restart)',
    },
    ticker: {
      empty: 'The ticker endpoint returned no symbols',
    },
  },
);
