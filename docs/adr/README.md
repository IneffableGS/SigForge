# Architecture Decision Records (ADR)

> SigForge 架构决策记录。Accepted ADR 是文档冲突的最高裁决源（高于 Constitution / Language Pack / Blueprint / 旧 docs）。

## 何时必须新建 ADR

- 改变产品身份、硬边界、合同脊柱或 Policy 权威
- 引入新执行后端 / Agent Tool / Workflow 触达执行面的能力
- Roadmap 标明触发条件的决策点（见 Bootstrap 与 Phase 1+ 列表）
- 发现「对标 Plus」倾向或身份漂移争议

## 文件命名

`NNNN-kebab-title.md`

- Phase 0 Bootstrap：`0001`–`0012`
- Phase 1：`0101`+
- Phase 2：`0201`+
- Phase 3：`0301`+
- Phase 4：`0401`+
- Phase 5（B — Autonomous Alpha Operating System）：`0501`+

## 状态机

`Proposed` → `Accepted` → `Deprecated` | `Superseded`

- 以文件头部 **Status** 字段为准
- 架构负责人审阅通过后改为 `Accepted`
- 被替代时改为 `Superseded`，并在文首链接新 ADR

## 必含章节（每个 ADR）

1. Context
2. Decision
3. Consequences（含负面）
4. Alternatives Rejected
5. Phase Applicability
6. Review Trigger

## 权威顺序

Accepted ADR > Constitution / trade-intent-spine & execution-lifecycle > Language Pack > Blueprint > 旧 docs

Phase 0 发现文档与代码冲突时：登记差距，不偷偷改代码。

## Bootstrap 索引（ADR-0001–0012）

| ID | 标题 | 状态 |
|---|---|---|
| 0001 | 产品身份：Alpha OS / Quant OS | Accepted |
| 0002 | AI 权限宪法：无直接执行权 | Accepted |
| 0003 | TradeIntent 作为决策—执行边界合同 | Accepted |
| 0004 | 执行生命周期分段语义 | Accepted |
| 0005 | 外部执行适配器定位（含 Freqtrade 等） | Accepted |
| 0006 | 分析行情与执行环境分离 | Accepted |
| 0007 | Policy Plane 分层：软门禁 / 硬风控 / Approval | Accepted |
| 0008 | 中心化 Orchestrator，拒绝默认 Swarm | Accepted |
| 0009 | Analyze 主路径 vs Workflow 旁路 | Accepted |
| 0010 | 统一语言：Risk / Portfolio / Signal / Strategy | Accepted |
| 0011 | Benchmark 使用政策 | Accepted |
| 0012 | ADR 与阶段门禁流程 | Accepted |

## 模板

```text
# ADR-NNNN: Title

- Status: Proposed | Accepted | Deprecated | Superseded
- Date: YYYY-MM-DD
- Phase: 0 | 1 | 2 | 3 | 4

## Context
## Decision
## Consequences
## Alternatives Rejected
## Phase Applicability
## Review Trigger
```

## Target Architecture 索引（ADR-0201–0206）

> 源自 `docs/architecture/SigForge_Target_Architecture.md`。  
> **编号说明：** Bootstrap 已占用 `0001`–`0012`（Accepted），故目标架构决策使用 Phase 2 段 `0201`+，避免覆盖既有裁决。

| ID | 标题 | 状态 |
|---|---|---|
| 0201 | Four Plane Architecture | Accepted |
| 0202 | Contract Spine Design | Accepted |
| 0203 | Event Driven Architecture（Contract + Event + Orchestrator） | Accepted |
| 0204 | Plugin Host Architecture | Accepted |
| 0205 | AI Permission Boundary | Accepted |
| 0206 | OMS / Execution Separation | Accepted |

与 Bootstrap 关系（摘要）：

- 0205 **细化** ADR-0002（不削弱）
- 0206 **细化** ADR-0004/0005（OMS 真相 vs Adapter）
- 0203 **细化** ADR-0008（拒绝 Swarm；保留 Orchestrator）
- 0202 **扩展** ADR-0003 脊柱至 AlphaAssessment / Outcome 一级合同等

## 研究与运行边界提案

- [0518 研究比较、只读观察与离线恢复](0518-research-observation-and-recovery.md) · Accepted，限研究比较、只读隔离与离线验证。

## 参考

- `SigForge_Evolution_Roadmap.md` §4
- `docs/architecture/constitution.md`
- `docs/architecture/ubiquitous-language.md`
- `SigForge_Architecture_Blueprint.md`
- `docs/architecture/phase0-exit-report.md`
- `docs/architecture/Phase1_Runtime_Citizens_Plan.md`
- `docs/architecture/SigForge_Target_Architecture.md`
