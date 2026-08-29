# CryptoHFTData Update-ID Semantics Clarification Audit（只读）

* 日期：2026-08-30（UTC）
* Verdict：**`SEMANTICS_UNRESOLVED`（C）**
* 结论：官方/SDK 未定义 update-id 字段语义；实证行为与 Binance diff-depth
  文档语义矛盾；无法证明数据完整性 → **不能安全改变验证契约，M2-B 保持 BLOCKED**。
* 模式：只读；未下载大规模数据（仅 headers/内存探测）；未改 production code /
  Master Guide / BBO contract / Gate / evaluator / validator；未触碰 P5 /
  Frozen Zone / USER WIP；未 push/PR。

## 1. 一手材料调查

* **SDK 0.7.0 源码**：无任何字段级文档（first/final/prev_final/last_update_id、
  event_type 均无注释定义）；`models.py` 将 orderbook 描述为
  “Level-by-level order book snapshots”（与实际 update 事件不符）。
* **OpenAPI**（www.cryptohftdata.com/.well-known/openapi.json）：仅
  `/v1/status`、`/v1/symbols`、`/v1/download`、`/v1/jwt-token`；
  **无 orderbook 字段 schema**；`/download` 声明 hourly 对象 immutable。
* **developers 页面**：SPA，未发现 update-id/orderbook/snapshot 字段文档。
* **/v1/status**：exchange-hour 级对象计数，`min_objects=5`
  （binance_futures orderbook 751 objects/hour）——**弱信号**，非 per-symbol-hour
  完整性。
* **独立 `depth_snapshot` 对象**：不存在（hourly/daily 变体均 404）。

## 2. 逐字段分类（PROVEN / SUPPORTED_BY_SOURCE / EMPIRICALLY_OBSERVED / UNKNOWN / CONTRADICTED）

| 字段/问题 | 分类 | 证据 |
|---|---|---|
| first/final_update_id | UNKNOWN（官方未定义） | SDK/OpenAPI 无文档 |
| prev_final_update_id | UNKNOWN | 同上 |
| last_update_id | SUPPORTED_BY_SOURCE（仅 snapshot 行有值）但作为 Binance 锚点 **CONTRADICTED** | AVAX h11 snapshot X=11412769769975；首 update pu=11412769778700 ≠ X；0 事件满足 U≤X+1≤u |
| event_type | SUPPORTED_BY_SOURCE | 实测值 {update, snapshot} |
| snapshot 行语义 | EMPIRICALLY_OBSERVED | 整点完整盘口行 + last_update_id |
| 多行事件 | EMPIRICALLY_OBSERVED | 行共享 (u,f)，行为事件内变更档位 |
| span >> rows | EMPIRICALLY_OBSERVED；原因 UNKNOWN | span 870–4952 vs rows 3–12；与行数/价格区间无关 |
| event-to-event 连续性 | **CONTRADICTED** | u==pu+1 为 0%（AVAX 0/55,011；5 symbol 全 0%）；id 区间不相交且递增 |
| 官方 gap/loss 检测 | NONE（仅弱 /v1/status） | — |
| batching/transformation | UNKNOWN | 实证与 Binance 原生 id 语义不符，疑似 provider 变换 |
| 完整捕获保证 | UNKNOWN | 无官方声明 |
| 小时边界 final==next prev_final | EMPIRICALLY_OBSERVED；语义 UNKNOWN | h11.final == h12.prev_final |
| snapshot→update 确定性重放 | EMPIRICALLY SUPPORTED（仅 best-level）；**NOT PROVEN** | 缺事件无法检测 |
| 更强的 source-native 完整性不变量 | NONE | — |

## 3. 明确不能证明

* update-id 连续语义；
* 无市场事件丢失；
* per-symbol-hour 完整性；
* 确定性 completeness validation。

**注意**：`event_time 单调 + bid<ask + qty≥0` 只能证明 book 状态满足基本不变量，
**不能证明没有丢失市场事件**。

## 4. 结论

`SEMANTICS_UNRESOLVED`。当前证据不足以安全改变验证契约；M2-B 维持
**BLOCKED**，不继续 acquisition，不生成 canonical dataset。

## 5. 给 CryptoHFTData 官方支持团队的澄清问题清单（不自行联系）

1. first/final/prev_final/last_update_id 的官方定义？
2. 为什么 final-first+1 远大于事件行数（870–4952 vs 3–12）？
3. event-to-event 是否存在官方要求的 id 关系？u==pu+1 是否应成立？
4. orderbook 对象是否完整捕获 Binance diff-depth 流（无过滤/去重/批处理）？
5. snapshot→update 的官方锚定规则？snapshot.last_update_id 是否锚定后续 update？
6. 除 /v1/status（min_objects=5）外，是否有官方 per-symbol-hour 完整性/缺口检测？
7. update id 是 Binance 原生 id 还是 provider 重映射？
8. 数据集是否包含每个价格档位更新，还是仅子集（如 best levels）？

## 6. Git / Frozen / WIP / 合规

* 未落盘数据；未改任何代码/契约/语义；Frozen 0 diff；P5 0 touch；
  USER WIP 原样；未 push/PR。
* 本 evidence 将独立 commit。
