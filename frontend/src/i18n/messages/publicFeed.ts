import { defineMessages } from '../define';

export default defineMessages(
{
  "title": "公共行情 · 只读",
  "disconnect": "断开",
  "connect": "连接 live.json",
  "unsupported": "浏览器不支持本地文件句柄，请使用安全上下文的 Chromium。",
  "prompt": "选择隔离采集器的 live.json。仅在本机读取，来源未经认证。",
  "invalid": "未收到有效更新 · 已停止、过期或文件不可用",
  "local": "本地采集快照，非账户数据",
  "spread": "价差",
  "imbalance": "深度不平衡",
  "gaps": "原始逐笔缺号",
  "unavailable": "盘口未同步或已过期",
  "tape": "聚合成交", "raw": "原始逐笔",
  "tradeTime": "REST 成交时间 · 主动方", "eventTime": "WS 事件时间 · 主动方"
},
{
  "title": "Public feed \u00b7 read only",
  "disconnect": "Disconnect",
  "connect": "Connect live.json",
  "unsupported": "Use Chromium in a secure context.",
  "prompt": "Select live.json from the isolated collector. Local, unauthenticated input.",
  "invalid": "No valid update \u00b7 stopped, stale or unavailable",
  "local": "Local capture, independent of account data",
  "spread": "Spread",
  "imbalance": "Imbalance",
  "gaps": "Raw trade ID gaps",
  "unavailable": "Depth unavailable or stale",
  "tape": "Aggregate", "raw": "Raw trades",
  "tradeTime": "REST trade time · taker", "eventTime": "WS event time · taker"
}
);
