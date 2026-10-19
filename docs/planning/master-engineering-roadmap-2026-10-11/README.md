# SigForge Master Engineering Roadmap

> **状态：DRAFT — 工程综合，不是实现授权、研究批准、生产准入或交易许可。**
>
> 原始路线图基线：2026-10-11（Asia/Shanghai）；Revision 1 工作树复核：2026-10-12 · `D:\SigForge` · `master` · HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。
>
> Revision 2（2026-10-12）：基于 Revision 1 独立复核，扩展 DEV-11/12/16 交付归属（paper persisted-ID 收敛、D8 执行准入接线、G-20 fill-source verifier）、细化 HD-06/HD-15 子项、新增 Gate-to-Evidence 可关闭性对照。数量不变：25 DEV / 9 MS / 21 Gate / 18 HD。状态仍为 `DRAFT — NOT APPROVED FOR EXECUTION`。
>
> Revision 3（2026-10-12）：新增 `HD-19`（Phase G Production Qualification 决策契约；主条目 18→19，`HUMAN_DECISION` 4→5）；`HD-04` 建立子项 `HD-04a/b`（D8 执行准入集成边界批准，待人类决定）；新增 D8 八项谓词→权威映射表（`venue_valid` 权威与 readiness 状态组装保持 UNKNOWN，fail-closed）。当前统计：25 DEV / 9 MS / 21 Gate / 19 HD。状态仍为 `DRAFT — NOT APPROVED FOR EXECUTION`。
>
> Revision 3 独立验收（2026-10-12）：`ACCEPTED_FOR_APPROVAL_PREPARATION`；验收将 `HD-04b` 拆分为 `HD-04b/c/d`（审批责任不同，均为待人类决定）。正式审批材料见下方审批材料索引；审批状态 `PENDING_HUMAN_AUTHORIZATION`——未经有权主体填写并确认审批记录前，本路线图不构成已批准文件。

## 目的

整合 2026-10-10 全周期系统审计、Foundation Review、用户已批准的 Sprint A/B 架构方向、当前源码与工作区状态，形成单一可追踪路线图。本轮只修订此目录内既有路线图规划文档，不实施业务代码或 Sprint，不执行测试、研究、采集、推理、服务、testnet、venue 或交易行为。

用户已明确批准的边界：**A** 独立策略协调入口负责用合法、可追溯输入生成并持久化 canonical `StrategyDecision`；`TradeService` 消费已持久化 `strategy_decision_id`。**B** Economic Feedback 按条人工审核释放；当前只建设身份、lineage、幂等和恢复基础，不自动启动研究。这些决策没有指定 Market/Risk provider、fill verifier、target resolver、scheduler owner 或审核授权契约。

## 当前结论

- 原始保全清单记录 36 tracked dirty、261 untracked、0 staged（2026-10-11）；本轮复核为 36 tracked dirty、271 untracked、0 staged（307 项），新增的 10 项正是本路线图目录文件。逐路径原始快照见 [baseline-worktree-manifest.md](baseline-worktree-manifest.md)，未改写。
- 多层源码和测试存在，但本轮未运行测试。CI/Governance 失败只引用 2026-10-10 审计快照，未重新查询远端。
- `/trade` 的 `strategy_decision_id` 透传已存在；live/testnet `TradeService` 使用 persisted-ID resolver，但 paper/candidate 分支仍走 `StrategyIntentResolver`。主要断点仍是 canonical orchestrator/provider 与合法资格链；paper 路径也须按 A 决策收敛。
- A：producer / registry / DecisionStore / C06 组件存在；producer→独立协调入口→持久化 Decision 的生产调用链未证实。
- B：untracked contract/store/test WIP 已包含完整样本快照 fingerprint、pending-review typed Intent、SQLite append-only/幂等骨架；无生产 caller、真实 fill source verifier、review/release adapter 或 scheduler 接线。
- D8 的 eligibility 函数定义与 fail-closed evaluator 存在，但 bounded 源码搜索未找到其生产执行调用者；`serve-trading --env mainnet --confirm-live` 已接入 startup preflight/factory 环境校验，尚不能证明 D8 或真实执行链闭环。相关 Gate 保持 BLOCKED/UNKNOWN。
- 没有路线图节点标为 `COMPLETE_VERIFIED`、`PRODUCTION_CHAIN_VERIFIED` 或 `LIVE_ENVIRONMENT_VERIFIED`。

## 文件索引

- [master-roadmap.md](master-roadmap.md) — 阶段和主线顺序。
- [development-node-registry.md](development-node-registry.md) — 唯一的 25 个开发节点，逐项显式记录主/支撑里程碑。
- [milestone-and-gate-registry.md](milestone-and-gate-registry.md) — 9 个里程碑、21 个 Gate（含 Phase F/G/H 与 fill-source verifier Gate）。
- [dependency-graph.md](dependency-graph.md) — DAG 和下一研究代际反馈边。
- [human-decision-register.md](human-decision-register.md) — 18 项人类决策/外部条件，按互斥类型分类。
- [evidence-and-audit-reconciliation.md](evidence-and-audit-reconciliation.md) — 两份审计、Sprint A/B WIP 与源码对照。
- [coverage-and-review-report.md](coverage-and-review-report.md) — 完整性、重复工作、证据等级和保护审查。
- [sprint-sequencing.md](sprint-sequencing.md) — 并行 Sprint 候选、未排期节点与退出条件。
- [approval-brief.md](approval-brief.md) — 正式审批执行摘要（C1）。
- [approval-decision-register.md](approval-decision-register.md) — 审批决策登记册（C2，未决字段为 UNKNOWN）。
- [execution-scope-authorization-matrix.md](execution-scope-authorization-matrix.md) — 执行范围与授权矩阵（C3）。
- [human-approval-record-template.md](human-approval-record-template.md) — 人类审批记录模板（C4，未填写不构成批准）。
- [human-decision-packet.md](human-decision-packet.md) — 统一人类决策包（一次性决策入口，待有权主体填写）。

## 统计口径

从唯一注册表复算：**25 开发节点、9 里程碑、21 Gate、19 决策/外部条件条目（5 `HUMAN_DECISION`、0 `EXTERNAL_CONDITION`、14 `MIXED`、0 `UNKNOWN`）、状态分布为 3 `BLOCKED` / 11 `PARTIAL` / 6 `IMPLEMENTED_NOT_RUN` / 4 `HUMAN_DECISION_REQUIRED` / 1 `DEFERRED`；主 Sprint 分布为 SP-00=2、SP-A1=5、SP-A2=3、SP-A3=3、SP-A4=2、SP-B1=2、SP-UI1=1、7 `UNSCHEDULED`**。新增 HD-18 是因已采纳 Phase H 明列 Handoff approval，而原登记册没有该 approval owner/record contract 决策项；见 2026-09 路线图 Phase H。节点按唯一 `primary_milestone_id` 计数，`supporting_milestone_ids` 不重复计数。Revision 2 未新增/删除 ID；`HD-06`/`HD-15` 内部建立子项（`HD-06a..e`、`HD-15a..c`），不计新条目。

`CURRENTLY_VERIFIED` 是本轮直接核对的路径/Git/源码事实；`AUDIT_REPORTED` 是旧审计快照；`EXECUTION_REPORTED` 仅表示交接报告过，非本轮复验；`TEST_VERIFIED` 需可追溯测试结果；`PRODUCTION_CHAIN_VERIFIED` / `LIVE_ENVIRONMENT_VERIFIED` 是独立更高证据等级。历史交接的 A=`114 passed`、B=`62 passed` 无原始执行日志，本轮不提升为 `TEST_VERIFIED`。

Frozen Zone 六组规定路径的 Git-visible tracked/untracked 状态为空（ignored 不在口径内）。`.venv`、`.env` 未访问。未 stage/commit/push；未改写历史研究与交易工件。