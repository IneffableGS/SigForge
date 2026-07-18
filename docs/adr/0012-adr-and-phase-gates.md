# ADR-0012: ADR 与阶段门禁流程

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

无流程则 ADR 停留 Draft，阶段可被口头宣称进入。

## Decision

1. 仅 **Accepted** ADR 具备冲突裁决力。  
2. 架构负责人（仓库维护者）审阅后更新 Status；聊天确认可作信号，**以文件 Status 为准**。  
3. **强制新建 ADR** 的情形：改变产品身份、硬边界、Intent/生命周期语义、Policy 权威、执行适配器定位、主旁路径、Benchmark 政策、阶段门禁本身。  
4. **阶段门禁**：未满足该 Phase Exit Criteria 并完成 Exit 记录前，不得宣称进入下一 Phase。  
5. 违规（绕过 ADR / 伪称 Exit）：升级为架构缺陷，须补 ADR 或回退宣称。  

## Consequences

- 正面：E0.6/E0.8 可操作  
- 负面：增加文档门禁成本（可接受）  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Draft 即可约束实现 | 无裁决力 |
| 口头宣布进入 Phase N | 不可审计 |

## Phase Applicability

Phase 0+ 全阶段。

## Review Trigger

- 变更 ADR 流程本身  
- Phase Exit 争议  
