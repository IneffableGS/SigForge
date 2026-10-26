# HG-KEYED-1026 — 新增 LunarCrush、Arkham（按 key 启用），撤销 Dune

> **类型：** 治理决定记录（把会话中所有者的决定落成文件）
> **日期（UTC）：** 2026-10-26
> **变更台账：** CHG-2026-10-041
> **状态：** **已批准** — 所有者 2026-10-26 原话："新增数据源：lunarcrush、arkm，删除dune（因为免费创建不了API）。完成后批准合并。"
> **approved_by：** IneffableGS（仓库所有者）。本文由 AI 助手起草，只负责记录决定。

## 调研结论（2026-10-26）

| 来源 | 免费情况 | 没有 key 时的实测结果 |
| --- | --- | --- |
| LunarCrush | 免费档（Hobby / Discover）每分钟 4 次、每天 100 次，且只开放行情类接口；社交指标需要 Individual 档（每月 90 美元）及以上 | API v4 返回 401 |
| Arkham | 没有免费档，需要申请；按用量计费，每月 100 美元起 | 被 Cloudflare 拦截 |
| Dune | 所有者无法用免费账号创建 API key | — |

## 实施

- LunarCrush（`/public/coins/list/v2`，记录标的池币种的 galaxy score、alt rank、社交占比、互动量、情绪）与 Arkham（6 家交易所实体余额，`/balances/entity/{entity}`）只在 `.env` 配置了 `LUNARCRUSH_API_KEY` / `ARKHAM_API_KEY` 时运行，否则报告 `no_key`。
- 两者的响应结构没法在没有 key 时核实，所以每次快照都保存原始 JSON；关键字段尽量解析，解析不到就留空。401 / 402 / 403 记为"权限或套餐不足"，不会被当作数据写入。
- 两者都由 `SigForge-Research-Sources`（每 6 小时）一并运行，存储为 `data/research_sources/keyed_sources.db`；也已加入带 key 的健康探测（同样只在有 key 时探测）。
- 只采集，不进入决策。
- 同时修复：同步脚本对连接类错误（TLS 意外断开、协议错误）最多重试 3 次。此前每次连到维基媒体的第一个请求都会失败，导致 BTC 缺数据。
- Dune 不接入；OI-39 撤销。
