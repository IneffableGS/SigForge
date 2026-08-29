# M2-E — Source-Neutral BBO Adapter Contract

* 日期：2026-08-30（UTC）
* 模式：设计 + 实现（新增 contract 层 + 两层验证）；TDD 17/17 PASS。
* 未改变现有研究 contract / Master Guide / BBO contract / Gate / evaluator。

## 1. Source-Neutral Contract（`SourceAdapterContract`）

每个 L2 source adapter 必须声明：

* `source_id`、`source_version`
* `object_identity`（对象键模式）
* `event_time_field`
* `source_sequence_fields`（序列字段列表）
* `snapshot_semantics`、`update_semantics`、`completeness_semantics`
* `update_id_semantics`（RESOLVED / PARTIALLY_RESOLVED / UNRESOLVED）
* `completeness_claimed`（bool）

**CryptoHFTData adapter 显式标记：**

```text
update_id_semantics = "UNRESOLVED"
completeness_claimed = false
```

在官方确认前**不得宣称 completeness proven**。

## 2. 两层验证（分离）

* **Source-native validation**（per-source 规则）：schema/parse、snapshot 锚点、
  update 应用、chain 校验（若 source 定义）。CryptoHFTData 声明：
  L0/L1/L2 可达；**L3/L4 不声明**。
* **Canonical BBO validation**（source 无关）：bucket 单调唯一、bid<ask、
  qty≥0、行数完整性 —— 由 `canonical_bbo_validation` 执行。

> 明确：L2（book 不变量）≠ L3（event completeness）≠ L4（source completeness）；
> 不得因“book 状态始终合理”宣称“无事件丢失”。

## 3. 实现

* `src/sigforge/research_data/orderbook_bbo.py`：
  `SourceAdapterContract`、`CRYPTOHFTDATA_ADAPTER_CONTRACT`、
  `source_native_validation()`、`canonical_bbo_validation()`。
* `tests/test_orderbook_bbo.py`：+4 测试（contract 标记 UNRESOLVED、L 层级、
  canonical 校验通过/失败 crossed & disorder）→ 17/17 PASS。

## 4. Git / Frozen / WIP / 合规

* HEAD：`feff6fc…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
