# M2-C — CryptoHFTData 官方 Update-ID Semantics Clarification（已提交）

* 日期：2026-08-30（UTC；提交时间 2026-08-29T17:33:08Z）
* 状态：**`SUBMITTED_AWAITING_OFFICIAL_REPLY`**
* Verdict：**`SEMANTICS_UNRESOLVED`**（官方回复尚未取得；提交已成功发送）
* 模式：只读 + 官方渠道提交（HTTP 200）；未改 production/Master Guide/BBO
  contract/Gate/evaluator/validator；未触碰 P5/Frozen/USER WIP；未 acquisition；
  未生成 canonical；未 prereg/Discovery/OOS；未 push/PR。

## 1. 官方渠道调查（真实抓取）

* 支持页：`https://www.cryptohftdata.com/support`（HTTP 200，Next.js SPA）。
* 表单字段：`email`（必填）、`subject`（≥5，≤200）、`message`（≥20，≤2000）。
* 提交端点（从前端 chunk 逆向确认，非猜测）：
  `POST https://api.cryptohftdata.com/support`
  body：`{"email", "subject", "message", "isAuthenticated"}`。
* 成功文案：`Your support request has been sent successfully! We will get back
  to you within 24 hours.`

## 2. 提交记录（成功）

* 端点：`POST https://api.cryptohftdata.com/support`
* 时间：2026-08-29T17:33:08Z；HTTP 200；耗时 3.57s
* 联系邮箱：`ineffable_gs@qq.com`（用户提供）；`isAuthenticated=false`
* Subject：`Update-ID semantics in binance_futures orderbook hourly parquet
  (need official field definitions / completeness guarantee)`
* Message：Q1–Q8 澄清问题 + 实证摘要（1680 字符 ≤2000）
* 官方响应：`Your support request has been sent successfully. We will get back
  to you within 24 hours.`
* 完整记录：`submission_record.json`

## 3. 提交的 Q1–Q8（基于真实 evidence）

实证（2026-08-28 h11，AVAX/NEAR/UNI/ADA/LINK）：
`u==pu+1` 0%；`final-first+1`(870–4952) ≫ 事件行数(3–12)；snapshot
`last_update_id` 无法作为 Binance diff-depth 锚点；小时边界链成立但语义未知。

问题：Q1 字段官方定义；Q2 span≫rows 原因（batching/重映射/level-position）；
Q3 event-to-event 应有关系（u==pu+1 是否应成立 + 正确 gap 检测）；Q4 是否完整
捕获 Binance diff-depth（无过滤/去重/批处理）；Q5 snapshot→update 官方锚定规则；
Q6 是否有官方 per-symbol-hour 完整性机制（超越 /v1/status min_objects）；
Q7 id 是否 Binance 原生；Q8 是否包含每个档位更新（还是 best levels 子集）。

## 4. 结论

`SEMANTICS_UNRESOLVED`（官方回复未取得，提交已发送）；M2-B 继续 BLOCKED；
未放宽任何 fail-closed 条件；未修改任何契约/语义。如需改变验证语义，仅记录为
PROPOSED CONTRACT CHANGE 并等待人工批准（本轮无新记录）。

## 5. 下一人工输入 / Gate

官方回复预计 24h 内发送至 `ineffable_gs@qq.com`。收到后请将**原始回复**粘贴给
我，我将记录时间戳/原始回答并给出最终 verdict（`SEMANTICS_RESOLVED` /
`PARTIALLY_RESOLVED` / `UNRESOLVED`）。若官方无法确认 → 保持
`SEMANTICS_UNRESOLVED`，M2-B 维持 BLOCKED。

## 6. Git / Frozen / WIP / 合规

* HEAD：`11cc21c257692857861a27d1b844568e106c37bc`（本更新将独立 commit）
* production/Frozen/P5/USER WIP：0 touch/0 diff/原样；acquisition/canonical/
  prereg/Discovery/OOS：NO；push/PR：NO。
