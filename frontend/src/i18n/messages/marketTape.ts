import { defineMessages } from '../define';

export default defineMessages({
  title:'盘口与成交回放', note:'本地文件 · 历史或模拟，来源未核实。独立于上方市场，不代表本人交易。',
  open:'选择 JSONL 文件', hint:'本地单合约文件，按事件时间排序，最多 2 MiB、5,000 条。支持 bookTicker、snapshot、规范化 depthUpdate 及 trade 或 aggTrade。增量需以快照为起点，每侧最多保留 1,000 档。',
  error:'无法回放。请检查大小、合约、时间顺序、编号与盘口价量。不可混合成交类型。',
  broken:'无法回放。深度链缺失或断开，请从快照重新导出。pu 必须等于前次更新编号，U 必须等于 pu + 1。',
  imbalance:'可见量失衡', relative:'相对价差',
  play:'播放', pause:'暂停', next:'下一条', position:'回放位置', offline:'文件回放 · 非实时', clear:'清除',
  book:'最近盘口', tape:'最近成交', price:'价格', size:'数量', spread:'价差约', bid:'买盘', ask:'卖盘',
  sell:'主动卖', buy:'主动买', empty:'当前进度暂无记录', limit:'每侧最多十档，条长按本帧最大单档数量缩放。仅展示文件中的记录，间隙不补齐。',
}, {
  title:'Depth and prints', note:'Local replay · unverified history or simulation. Separate from the market above and your account.',
  open:'Choose JSONL file', hint:'Local file, one symbol in event order, up to 2 MiB and 5,000 events. Accepts bookTicker, snapshot, normalized depthUpdate and either trade or aggTrade. Deltas require a snapshot, with up to 1,000 levels per side.',
  error:'Cannot replay. Check size, symbol, event order, IDs and levels. No mixed trade types.',
  broken:'Cannot replay a missing or broken depth chain. Export from a snapshot. pu must equal the previous update ID and U must equal pu + 1.',
  imbalance:'Visible size imbalance', relative:'Relative spread',
  play:'Play', pause:'Pause', next:'Step', position:'Replay position', offline:'File replay · offline', clear:'Clear',
  book:'Last book', tape:'Last prints', price:'Price', size:'Size', spread:'Spread ≈', bid:'Bid', ask:'Ask',
  sell:'Sell taker', buy:'Buy taker', empty:'No records yet', limit:'Up to ten levels per side scaled to the largest visible size. File events only. Gaps are preserved.',
});
