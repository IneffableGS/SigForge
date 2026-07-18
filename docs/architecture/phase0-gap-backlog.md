# Phase 0 Gap Backlog（E0.7）

> **日期:** 2026-07-18  
> **相关:** ADR-0012、Phase 0 Exit Report  
> **裁决:** Accepted ADR > 本 backlog 登记 > 口语差距  
> **规则:** 本表只登记、不在 Phase 0 改代码关闭；关闭动作属后续 Phase。

## 1. 字段说明

| 字段 | 含义 |
|---|---|
| GAP-ID | 稳定标识 |
| 优先级 | P0=进 Phase 1 必碰；P1=Phase 1 内；P2=Phase 2+ |
| 来源 | 原差距附录路径 |

## 2. Backlog

| GAP-ID | 标题 | 说明 | 来源 | 阶段 | 优先级 | 关联 |
|---|---|---|---|---|---|---|
| GAP-001 | OrderCommand 未物化 | 无独立代码合同；Pipeline 直接 TradeIntent→OrderResult | trade-intent-spine §7；execution-lifecycle §5；policy-plane-charter §6；engine-boundary-map §6 | Phase 1 | P0 | ADR-0103 周边 |
| GAP-002 | OrderResult.success 命名 | 单布尔无法表达六段生命周期 | trade-intent-spine §7；execution-lifecycle §5 | Phase 1 | P0 | ADR-0103 |
| GAP-003 | Intent 统一撤回 API | 目标态撤回语义；需确认是否缺失 | trade-intent-spine §7 | Phase 1 | P1 | ADR-0003 |
| GAP-004 | Portfolio 非一等公民 | 组合约束语义分散；偏单标的 Intent | ubiquitous-language §7；engine-boundary-map §6 | Phase 1 | P0 | ADR-0101 |
| GAP-005 | Cache ≠ Snapshot 未硬化 | 命名/消费者可能混淆 | ubiquitous-language §7 | Phase 1 | P0 | ADR-0102 |
| GAP-006 | TradingState 未一等 | NORMAL/REDUCING/HALTED 需核对代码是否一等公民 | ubiquitous-language §7；policy-plane-charter §6 | Phase 1 | P0 | ADR-0104 |
| GAP-007 | OMS 生命周期可审计叙述 | 禁止 success 混用；需纸面/实盘样例按六段讲述 | ubiquitous-language §7；execution-lifecycle §5 | Phase 1 | P0 | ADR-0103；E1.3 |
| GAP-008 | OMS / Execution 同包边界 | 边界叙述需硬化 | engine-boundary-map §6 | Phase 1 | P1 | ADR-0103 |
| GAP-009 | 预交易拦截点未收敛 | 多拦截点；Soft→Hard 提升规则待按 mode 核对 | policy-plane-charter §6 | Phase 1 | P0 | ADR-0106 |
| GAP-010 | 数据血统 metadata 一致性 | 全路径降级标记未统一 | data-provenance-rules §4 | Phase 1 | P1 | ADR-0006 |
| GAP-011 | Workflow live 禁止点代码对照 | Phase 0 仅原则；需对照路径登记 | dual-track-policy §5 | Phase 1 | P1 | ADR-0009 |
| GAP-012 | Workflow↔Analyze compare 产品化 | 对照流程程度不一 | dual-track-policy §5；trade-intent-spine（publish_intent） | Phase 2 | P2 | ADR-0009 |
| GAP-013 | 多 Registry / Plugin 生命周期 | 未统一 | engine-boundary-map §6 | Phase 3/4 | P2 | Plugin Engine |
| GAP-014 | AI Evidence Contract | 引用/证据合同强化 | data-provenance-rules §4 | Phase 3 | P2 | ADR-0301 |
| GAP-015 | 旧路线图 FT=肌肉张力 | 与路径 A / ADR-0001 冲突叙述 | ubiquitous-language §7 | 文档清理 | P1 | ADR-0001 |
| GAP-016 | TradeIntent 合同巩固 | 代码已有 intent.py；需与 spine 持续对齐 | ubiquitous-language §7 | Phase 1 | P1 | ADR-0003 |

## 3. 覆盖声明

上述条目覆盖 Language Pack、Intent Spine、Lifecycle、Policy Charter、Engine Boundary、Dual-Track、Provenance 在 Phase 0 已登记的差距；engine-boundary「Workflow 旁路纪律 / 待 ADR-0009」已由 ADR-0009 Accepted 关闭原则层，剩余执行对照见 GAP-011/012。
