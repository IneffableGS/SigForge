# 目标工程架构与阶段路线

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的与范围

提供可验收的建议顺序和依赖，不是已批准实施计划。基线：`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`；工作区 WIP 所有权未知。可以安全并行的只读研究见下文，所有写实现另需任务授权。

## 目标工程原则

- 复用 canonical contract、store、pipeline 和现存 owner；不另造第二 identity/pipeline/framework。
- Research、Economic 和 Execution Truth 独立，连接点由明确身份和批准 owner 管理。
- Deterministic business rules 保持 deterministic；model 输出不得决定身份、授权、状态跃迁或算术。
- 每个边界的 producer/consumer、source of truth、fail-closed 语义及持久化位置明确。
- 读 API/UI 是权威状态投影而非第二决策器；有副作用操作使用独立授权和审计。
- 先消除不可重现工程基础和一条可验证研究切片，再扩大 UI/model 能力；不并行推进实盘路径以规避阶段门。

## 阶段依赖

```text
G0 WIP/边界认领 ─┬─> G1 CI + dependency + governance recovery
                 └─> G2 Research contract / valid input decision
G1 + G2 + data manifest ─> G3 canonical Research→Evidence→Qualification
G3 + phase contracts ─────> G4 Qualification→Candidate→Certification/Authority
G4 + human approval ──────> G5 decision→C06/C07/C08→OMS (paper first)
G5 + actual/reconciled fills ─> G6 EconomicSample→Evaluation
G6 + owner decision ─────────> G7 approved ResearchIntent feedback
G0/G1/G3 read DTO contract ──> G8 read-only lifecycle API/UI
G3 + baseline + license/data decision ─> G9 offline model evaluation
```

图只表示依赖建议。G0 指 WIP 归属，不授权清理；G5 不能运行于本审计；G8 与 G9 可在符合边界的静态设计层面和别的工作并行，但不能把产品实现插队到 G1/G2 核心阻塞前。

## 阶段门与可观察验收

| 阶段 | 交付建议 | 完成条件 | 禁止提前做 |
|---|---|---|---|
| G0 基线/WIP 认领 | 路径 owner/批准状态清单，由文件负责人维护。 | HEAD 基线记录稳定；涉及目标切片的 WIP 有明确归属；数据/冻结路径排除。 | 全仓清理、移动、stage、假定 dirty 即废弃。 |
| G1 CI/Governance/依赖 | 失败簇 owner map、路径级治理归因、锁策略决策。 | required tests、dependency-audit、governance 在同 SHA、支持 Python/OS 通过；没有弱化 fail-closed。 | 改 skip、删除保护断言、忽略 advisory、回填 P5。 |
| G2 Research 合同与数据 | 一个经过批准的非保护 intent/requirement/unit 与 manifest。 | input identity、source/time、lock、dataset/hash 和 admission 合同有明确 owner；合法失败保持非 PASS。 | H03 旧请求重跑或合成结果。 |
| G3 Research vertical slice | 从入口到 run、evidence、claim/qualification 的持久结果与 provenance。 | clean HEAD/固定数据可重放；精确 ID binding、缺数据/tamper/不足边界通过。 | 用 WIP artifact 或测试单元断言冒充闭环。 |
| G4 Qualification 到 Certification/Authority | canonical transition 的 acceptance/rejection evidence。 | 合法 lineage 可前进；错身份/过期/撤销/不足均拒绝；无交易副作用。 | Qualification 自带 production 权限。 |
| G5 决策到 OMS | 单独审批的 paper/sandbox 垂直集成和执行恢复证据。 | canonical Decision + effective D7 + C06/C07/C08 + attempt + venue readiness + HITL；OMS/event 对账、幂等、故障恢复与 no-bypass 通过。 | 真实资金、绕过人审、把 venue adapter ack 当 fill。 |
| G6 Economic Evaluation | reconciliation 后的真实 lifecycle 样本和评估引用。 | fill/cost/lifecycle identity 一致，unknown/excluded诚实保留，Evaluation source 可重放。 | 估值输出冒充实际 fill/economic truth。 |
| G7 Research feedback | 经 owner 决定的 finding→new ResearchIntent contract。 | 显式 hypothesis/symbol/timeframe/causal source 和审批；只经 canonical admission。 | 静态 adapter 默认值直接自动研究。 |
| G8 只读 API/UI | 权威 ResearchRun→Evidence→Qualification read view。 | auth、ID、reason、unknown/error、可访问性和 browser/API tests；无按钮权限旁路。 | 交易/自动激活页面或 UI 自算资格。 |
| G9 候选模型比较 | Offline benchmark report + reproducibility manifest。 | 真实已批准数据、朴素/统计/当前基线、时间切分、许可/隐私/成本确认，保留失败与不确定度。 | 下载/部署未经批准模型、prediction→authorization。 |

## 关键路径和可并行工作

**关键路径建议**：G1 CI/依赖与 Governance → G2 合法研究输入/身份 → G3 Research→Qualification → G4 authority fail-closed → G5 单独授权的执行闭环 → G6 Economic Evaluation → G7 feedback。任何阶段失败只阻塞其下游，不应借旁路绕过。

可并行但不会冒充实现闭环：owner 清单梳理、只读 API DTO 设计、最新模型许可核验、metrics/readability/static UI 需求盘点。关键路径上游未满足时，UI/model 可准备证据，不应成为 master code 上新的依赖或实盘能力。

## 退出与重审原则

阶段只有满足具名 owner、artifact identity、测试/运行证据、最终 diff 和无意外变化时才可标 COMPLETE。只完成计划或单元测试标 PARTIAL。阶段门失败、证据不足继续保留 UNKNOWN。人类决策要独立记录选项、推荐、权衡及批准人，审计文档不能代签。

来源：[RECOVERY-ROADMAP.md](../system-wide-audit-2026-10-10/RECOVERY-ROADMAP.md)、现有 system-knowledge、旧全链路矩阵与本轮 issue register。路线 owner 建议由工程/领域负责人评审；更新时间依赖实际批准和完成的阶段证据。
