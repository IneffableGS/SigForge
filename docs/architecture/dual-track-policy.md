# Dual-Track Policy（Analyze vs Workflow）

> **日期:** 2026-07-18  
> **相关 ADR:** ADR-0009  
> **裁决:** Accepted ADR > 本政策 > Language Pack > Blueprint

## 1. 定义

| 轨道 | 角色 | 现状锚点 |
|---|---|---|
| **Analyze 主路径** | 生产主路径 | `AnalyzeService` / CLI analyze·trade 等用例 |
| **Workflow 旁路** | 实验 / 镜像编排 | `workflow/` YAML DAG |

## 2. 规则

1. **生产结论与可交易意图以 Analyze 主路径为准。**  
2. Workflow 用于实验、对照与工程探索，**不得**在未达 parity 前替代主路径成为唯一生产入口。  
3. **未达 parity 前，Workflow 不得写 live `OrderCommand` / 触发 live 开仓执行。**  
4. 发布或扩大 Workflow 能力前，须有与 Analyze 的对照（compare）检查项。  
5. 旁路产出若进入交易，仍必须经 TradeIntent → Policy（不得 Adapter 直达）。  

## 3. Parity（概念）

Parity = 同输入下主路径与旁路在 Intent/Risk/关键副作用上的可接受一致性。阈值与场景集见后续 Phase 2；本政策冻结**纪律**而非数值。

## 4. 禁止

- 宣称「Workflow 已是生产主路径」而未完成 Exit/parity 门禁  
- 用 Workflow 绕过 Hard Risk / Approval  
- 未标记降级数据的旁路结果当作完整生产结论（见 Data Provenance）  

## 5. 差距

- compare 流程产品化程度不一 → Phase 2  
- live 禁止点需对照代码路径登记（Phase 0 只原则）  
