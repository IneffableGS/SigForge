# M2-F — Evidence / Integrity Level Model

* 日期：2026-08-30（UTC）
* 模式：设计/文档（只读，不实现 acquisition）。

## 1. 证据等级定义

| 等级 | 定义 | CryptoHFTData BBO 路径当前状态 |
|---|---|---|
| **L0** | metadata existence（对象存在、symbol/hour 覆盖可枚举） | ✅ 可达（S3/API 元数据 + /v1/status 抽查） |
| **L1** | schema / parse validity（parquet 可读、schema 有效、price/qty 可解析） | ✅ 可达（实测 schema + decode 校验） |
| **L2** | book-state invariants（bid<ask、qty≥0、known-level deletion、snapshot/replay 在观测数据上确定性） | ✅ 可达（pipeline 已实现并验证） |
| **L3** | event completeness（无缺失事件、无重复、无乱序、无无法解释的 gap） | ❌ **NOT PROVEN**（update-id 语义 UNRESOLVED；u==pu+1 0%；span≫rows） |
| **L4** | source completeness（provider 完整捕获、transformation/filtering/batching 已知、hourly completeness 有官方保证） | ❌ **UNRESOLVED**（官方未确认；/v1/status 仅 exchange-hour min_objects=5） |
| **L5** | independent cross-validation（独立源 / forward live 对照） | ❌ NOT DONE（仅 forward 设计，见 M2-G） |

## 2. 关键原则

```text
L2 ≠ L3 ≠ L4
```

* book 状态始终合理（bid<ask、qty≥0、event_time 单调）**只能证明 L2**；
* 不能由此宣称“无事件丢失”（L3）或“source 完整”（L4）；
* forward validation（L5）只能证明 forward 窗口一致，不能证明历史完整性。

## 3. Evidence Matrix（逐项）

| 检查 | 等级 | 状态 | 证据 |
|---|---|---|---|
| 对象存在 / symbol / hour 覆盖 | L0 | ✅ | S3 元数据 + /v1/status（exchange-hour 级） |
| parquet 可读 / schema / 精度 | L1 | ✅ | decode_orderbook_bytes + 实测 schema |
| snapshot 锚点 / book 不变量 / 确定性重放（观测级） | L2 | ✅ | replay_to_bbo + canonical_bbo_validation |
| 无缺失事件 / 无重复 / 无乱序 / 无 gap | L3 | ❌ NOT PROVEN | update-id semantics UNRESOLVED；u==pu+1 0%（5 symbols） |
| provider 完整捕获 / transformation 已知 / hourly 保证 | L4 | ❌ UNRESOLVED | 官方未确认；无 per-symbol-hour 完整性信号 |
| 独立源 / forward 交叉验证 | L5 | ❌ NOT DONE | 仅 M2-G 设计 |

## 4. 结论

当前可达证据上限 = **L2**。任何 Dataset Contract 若宣称 L3/L4，必须先解决
M2-B 语义问题（官方回复或人工批准的新验证语义，记 PROPOSED CONTRACT CHANGE）。

## 5. Git / Frozen / WIP / 合规

* HEAD：`23daa1e…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
