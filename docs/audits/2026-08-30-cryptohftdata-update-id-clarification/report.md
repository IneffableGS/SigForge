# M2-C — CryptoHFTData 官方 Update-ID Semantics Clarification（提交准备 + 阻塞）

* 日期：2026-08-30（UTC）
* 状态：**`SUBMISSION_BLOCKED_AWAITING_CONTACT_EMAIL`**
* Verdict：**`SEMANTICS_UNRESOLVED`**（官方回复尚未取得；提交已准备未发送）
* 模式：只读 + 官方渠道调查；未发送任何外部消息（缺少联系邮箱，未伪造）；
  未改 production/Master Guide/BBO contract/Gate/evaluator/validator；未触碰
  P5/Frozen/USER WIP；未 acquisition；未生成 canonical；未 prereg/Discovery/OOS；
  未 push/PR。

## 1. 官方渠道调查（真实抓取）

* 支持页：`https://www.cryptohftdata.com/support`（HTTP 200，Next.js SPA）。
* 表单字段：`email`（必填，客户端正则校验）、`subject`（必填，≥5 字符，
  ≤200）、`message`（必填，≥20 字符，≤2000）。
* 成功文案：“Your support request has been sent successfully! We will get
  back to you within 24 hours.”
* 备选联系：`support@cryptohftdata.com`（OpenAPI contact；本环境无邮件发送能力）。
* 提交端点：SPA 前端 JS 处理，未在抓取 chunk 中暴露稳定路径；认证账户可自动
  填充邮箱。

## 2. 提交载荷（已准备，未发送）

**Subject**：`Update-ID semantics in binance_futures orderbook hourly parquet (need official field definitions / completeness guarantee)`

**Message（1298 字符，≤2000）**：

> We are evaluating your binance_futures orderbook hourly parquet dataset for
> deterministic order-book replay and need the official semantics of the
> update-id fields plus a completeness guarantee. Empirically (2026-08-28 h11,
> AVAXUSDT/NEARUSDT/UNIUSDT/ADAUSDT/LINKUSDT): (1) consecutive events satisfy
> u == pu+1 in 0% of cases (u=first_update_id, pu=prev_final_update_id);
> (2) final_update_id - first_update_id + 1 (870-4952) greatly exceeds the
> number of level rows in the event (3-12); (3) snapshot rows carry
> last_update_id X, but the first update after the hour-start snapshot has
> pu != X and no event satisfies U <= X+1 <= u; (4) the hour-boundary chain
> holds (h11 final == h12 prev_final) but its meaning is unclear.
>
> Q1 Official definition of first_update_id/final_update_id/prev_final_update_id/
> last_update_id in orderbook objects?
> Q2 Why does final-first+1 far exceed the event row count - provider batching,
> id re-mapping, or per-level-position allocation?
> Q3 Is there a required event-to-event id relationship? Should u == pu+1 hold?
> If not, what is the correct loss/gap detection rule?
> Q4 Does the orderbook object capture the COMPLETE Binance diff-depth stream
> (no filtering/dedup/batching of events or levels)?
> Q5 What is the official snapshot->update anchoring rule? Does
> snapshot.last_update_id anchor following updates?
> Q6 Is there an official per-symbol-hour completeness/gap detection mechanism
> beyond /v1/status min_objects?
> Q7 Are update ids Binance-native ids or provider-remapped?
> Q8 Does the dataset include every price-level update, or only a subset
> (e.g., best levels)?
> Please answer each question explicitly; if you cannot confirm an item,
> please state so.

## 3. 阻塞原因

官方表单**强制要求有效联系邮箱**（用于回复）。当前未提供任何邮箱；伪造邮箱
不可接受（回复无法到达、身份不实）。因此提交未执行。

## 4. 结论

`SEMANTICS_UNRESOLVED` —— 官方回复未取得；M2-B 继续 BLOCKED；未放宽任何
fail-closed 条件；未修改任何契约/语义。

## 5. 下一个人工输入 / Gate

请提供：**用于提交的联系邮箱**（或明确授权使用某个邮箱地址）。收到后我会：
① 立即通过官方支持表单提交上述载荷；② 记录时间戳/渠道/请求体；③ 等待并记录
官方回复（含原始回答）与最终结论（RESOLVED / PARTIALLY_RESOLVED /
UNRESOLVED）。若官方无法确认 → 保持 `SEMANTICS_UNRESOLVED`。

## 6. Git / Frozen / WIP / 合规

* HEAD：`64f18b8de1e779574fa1892b87311dc01f3a7c03`（本 evidence 将独立 commit）
* production/Frozen/P5/USER WIP 均 0 touch/0 diff/原样；acquisition NO；
  canonical NO；prereg/Discovery/OOS NO；push/PR NO。
