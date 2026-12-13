import { defineMessages } from '../define';

export default defineMessages({
  title:'盘口与成交回放', note:'本地文件 · 历史或模拟，来源未核实。独立于上方市场，不代表本人交易。',
  open:'选择 JSONL 文件', hint:'单一合约，按事件时间排序。支持 bookTicker、snapshot 及 trade 或 aggTrade，最多 2 MiB、5,000 条。文件仅在本页读取。',
  error:'无法回放。请检查大小、合约、时间顺序、编号与盘口价量。暂不接受增量深度或混合成交类型。',
  play:'播放', pause:'暂停', next:'下一条', position:'回放位置', offline:'文件回放 · 非实时', clear:'清除',
  book:'最近盘口', tape:'最近成交', price:'价格', size:'数量', spread:'价差约', bid:'买盘', ask:'卖盘',
  sell:'主动卖', buy:'主动买', empty:'当前进度暂无记录', limit:'每侧最多十档，条长按本帧最大单档数量缩放。仅展示文件中的记录，间隙不补齐。',
}, {
  title:'Depth and prints', note:'Local replay · unverified history or simulation. Separate from the market above and your account.',
  open:'Choose JSONL file', hint:'One symbol, event order. Accepts bookTicker, snapshot, and either trade or aggTrade. Up to 2 MiB and 5,000 events. Read only in this page.',
  error:'Cannot replay. Check size, symbol, event order, IDs and levels. No depth deltas or mixed trade types.',
  play:'Play', pause:'Pause', next:'Step', position:'Replay position', offline:'File replay · offline', clear:'Clear',
  book:'Last book', tape:'Last prints', price:'Price', size:'Size', spread:'Spread ≈', bid:'Bid', ask:'Ask',
  sell:'Sell taker', buy:'Buy taker', empty:'No records yet', limit:'Up to ten levels per side scaled to the largest visible size. File events only. Gaps are preserved.',
});
