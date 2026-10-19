# Executive Approval Brief — Master Engineering Roadmap

> 本文件是审批材料（C1）。它不是批准，也不授予任何执行权限。路线图状态保持 `DRAFT — NOT APPROVED FOR EXECUTION`，审批状态 `PENDING_HUMAN_AUTHORIZATION`。
>
> 版本基线：Revision 3（含独立验收拆分 `HD-04a..d`）· `D:\SigForge` · `master` · HEAD `139eef6ea6acc46680540503c587b11ab99b99c9` · 36 tracked dirty / 271 untracked / 0 staged（验收时点历史值；签署任何审批时必须绑定当时实测基线）。

## 1. 路线图目标、主线与边界

- 主线：Research → Evidence → Qualification → Candidate → Certification → Production Strategy Authority → StrategyDecision → TradeIntent → Policy/Risk/HITL → OMS → Venue Execution → Execution Truth → EconomicSample → Evaluation/Evolution → ResearchIntent → Research。
- 能力准备顺序与生产激活偏序（Phase E Certification → F Human Pilot Mainnet/TCA → G Production Qualification → H Strategy Handoff → I StrategyDecision→TradeIntent）分离；前者不授权后者。
- 已批准约束：A（独立 StrategyDecision orchestration，TradeService 消费 persisted ID）；B（Economic Feedback 逐条人工审核释放）。A/B 不指定 provider/owner/fill verifier/reviewer/scheduler。
- 文档范围：25 DEV / 9 MS / 21 Gate / 19 HD（5 HUMAN_DECISION + 14 MIXED，子项 `HD-04a..d`、`HD-06a..e`、`HD-15a..c` 不计主条目）。

## 2. Revision 3 独立验收结论

- 结论：`ACCEPTED_FOR_APPROVAL_PREPARATION`（经 B1 受控修复与复验）。
- 修复项：`HD-04b` 拆分为 `HD-04b/c/d`（审批责任不同：D8 集成边界 / `venue_valid` 权威 / readiness 组装者）。
- 复核确认：D8 八项谓词映射有源码依据；`venue_valid` 权威与 readiness 组装者保持 UNKNOWN 且 fail-closed；无测试执行、无生产行为。
- 详细记录：`evidence-and-audit-reconciliation.md` §10、`coverage-and-review-report.md` §11。

## 3. 关键证据与已知缺口（截至验收时点）

| 主题 | 已确认事实（源码/静态） | 缺口 / UNKNOWN |
|---|---|---|
| D8 执行准入 | evaluator fail-closed、无 override（`production_execution_eligibility.py:82-146`）；七项谓词有源码级权威 | 无生产 caller；`venue_valid` 权威 UNKNOWN（`HD-04c`）；readiness 组装者 UNKNOWN（`HD-04d`） |
| persisted-ID | live/testnet `TradeService` 消费 persisted ID；C06 fail-closed | paper/candidate 仍走 `StrategyIntentResolver`，收敛未实现（DEV-11） |
| G-20 fill source | `admin_fill_correction`/`ExecutionTruthStartup` 均非 G-20 verifier | verifier 未实现（DEV-16）；`G-20`→`G-12` 阻塞 |
| Phase F | 文档 41 前置与 E→F→G→H→I 顺序存在未决契约冲突 | 需 `HD-15c` 正式 superseding/exception artifact；未决前 Phase-F 主网执行全阻断 |
| Phase G/H 决策 | 决策契约已登记（`HD-19`/`HD-18`） | owner/artifact schema 均待人类定义 |
| CI/工程基线 | 2026-10-10 审计快照（AUDIT_REPORTED） | 远端最新状态 UNKNOWN；Sprint A/B 原始执行记录未找到 |

## 4. 当前 Gate 与依赖（摘要）

- 能力 DAG 与生产激活偏序分别无环；无环仅是结构性质，不等于可执行。
- `G-17` BLOCKED（HD-15a/b/c 未决）；`G-18` BLOCKED（HD-19 未决）；`G-19` HUMAN_DECISION_REQUIRED（HD-18 未决）；`G-08` BLOCKED（D8 caller 未实现 + `HD-04b/c/d` 未决）；`G-09` NOT_RUN（paper 收敛未实现）；`G-20` BLOCKED（verifier 未实现）→ `G-12` 阻塞。
- 详细对照：`milestone-and-gate-registry.md`（含 Gate-to-Evidence closability 与 D8 映射表）。

## 5. 建议批准状态（供有权主体审议）

- 建议：批准本路线图（Revision 3 + 验收记录）为**工程规划基线**，即允许据此排期与准备后续 Sprint 授权申请；批准本身不授权任何 Sprint 执行、不改变任何生产/交易权限、不关闭任何 Gate。
- 备选：有条件批准（附加条件由有权主体在审批记录中列明）；拒绝（记录理由后按指示修订）。
- 本简报不预设批准结果；`human-approval-record-template.md` 未被有权主体填写并确认前，不存在有效批准凭据。

## 5b. 统一人类决策包

- 一次性决策入口：`human-decision-packet.md`（包含路线图批准选项、全部 PAD-01..24 选项、10 个 Sprint 授权选项、排除项与影响映射）。
- 登记册与权限模型：`approval-decision-register.md`（PAD-01..24 + 七类审批权限模型）。
- 逐项证据细节仍以 `human-decision-register.md` 与各注册表为准。

## 6. 需要有权主体明确作出的决定（阻断项汇总）

1. `HD-15a/b/c`：Phase F 环境批准框架、执行路径裁定、superseding artifact 签发机制（阻断 `G-17` 及 Phase F/G/H/I 全链）。
2. `HD-19`：Phase G production qualification 决策 owner/流程/artifact schema（阻断 `G-18`）。
3. `HD-18`：Phase H handoff approver 与审计契约（阻断 `G-19`）。
4. `HD-04b/c/d`：D8 集成边界、`venue_valid` 权威、readiness 组装者（阻断 `G-08` 实现关闭）。
5. Sprint 执行范围授权（见 `execution-scope-authorization-matrix.md`；路线图批准不自动授权任何 Sprint）。
6. `HD-01..03/05..14/16/17` 按各条目阻断范围（详见 `human-decision-register.md`）。

## 7. 本次审批明确不包含的事项

- 任何 research run、数据采集、模型推理、服务启动、testnet/venue 访问或真实交易。
- 任何源码/测试/配置修改（Sprint 执行属后续独立授权）。
- 任何 Gate 关闭：Gate 关闭只能由其注册证据独立达成，不由本审批产生。
- Frozen Zone 任何变更；`.venv`/`.env` 访问；历史工件改写。
- 将 TCA/pilot 证据用作 alpha 证明；将本包任何文字视为生产交易授权。
