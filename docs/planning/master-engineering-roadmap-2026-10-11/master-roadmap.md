# Master Roadmap — SigForge Strategy-Driven System

> **DRAFT — NOT APPROVED FOR EXECUTION.** 路线顺序不是运行或资金授权。

## 北极星与已固定约束

```text
ResearchIntent[n] → ResearchRun / Dataset / Replay → Evidence / Claim / Qualification
→ Candidate → Certification → Production Strategy Authority
→ authoritative StrategyContext → StrategyEngine → canonical StrategyDecision + DecisionStore
→ persisted Decision ID → TradeIntent → Policy / Risk / HITL → C08 / attempt → OMS
→ venue truth / reconciliation → EconomicSample → EvaluationFinding / Evolution proposal
→ pending, human-reviewed ResearchIntent[n+1] → canonical Research entry
```

Research、Economic、Execution truth 不可互相冒充。Qualification/Candidate 不等于生产权限；Certification 只有通过有效 Authority grant 间接约束可用策略。生产执行仍要求 persisted canonical Decision、有效 D7、C06/C07/C08、attempt、venue readiness 与人工批准（`docs/system-knowledge/41-research-to-production-boundary.md`）。Decision 生成不授予交易授权。

A/B 方向已批准，但不能据此臆造 provider、resolver、owner、阈值或交易运行范围。本路线图不另建身份/调度/交易框架。

## 当前关键源码事实

- `src/sigforge/api/app.py::TradeRequest` 与 `/trade` 已透传 `strategy_decision_id`；live/testnet `TradeService._trade_from_canonical_production_decision()` 经 `resolve_canonical_production_intent()` 读取 persisted ID，缺失则拒绝。paper 路径仍调用 `StrategyIntentResolver`，需与“TradeService 仅消费 ID”的已批准范围校准。Revision 2 将 paper/candidate 收敛交付归属 `DEV-11`（`SP-A3`，`G-09` 验证）；收敛完成前 legacy 分支为显式未合规残余。
- `production_provenance_assembly.py` / `factory.py` 组装现有 stores、`FoundationProvenanceResolver`、C06 adapter、authorization store 和 attempt ledger。C06 重新读取 Decision 并核验 provenance、scope、Authority/definition、D7，再生成 TradeIntent。
- `produce_canonical_strategy_decision_from_evidence()` 在 tracked-dirty `production_strategy_decision.py`；源码搜索只找到定义/内部调用，未找到生产 caller。`decide_with_canonical_authority()` 当前只有 dirty `authority.py` 中定义；`evaluate_strategy_authority()` 被旧 cycle/resolver 调用不等于 canonical producer 接线。
- 当前 untracked B WIP 的 `sample_snapshot_fingerprint()` 对完整 EconomicSample JSON 取 fingerprint；其 SQLite store append-only、原子持久化 pending Finding/Intent，但无生产调用者、fill verifier、审核 release 或 scheduler。


- `production_execution_eligibility.py::evaluate_production_execution_eligibility()` 的八项 D8 谓词默认均为 false，`current_production_execution_eligibility()` 读取既有 readiness/invariants；bounded `rg` 在 `src/sigforge` 未找到生产调用者（直接引用仅为模块内部与测试）。因此 `G-08` 不可因 evaluator 或测试存在而通过。`cli/analysis.py` 的 `serve-trading --env mainnet --confirm-live` 会将显式参数传入 live preflight，`factory.py::resolve_environment_credentials()` 再以 `confirm_live` 校验主网环境；这是独立 startup 条件，不替代 D8 caller、D7/C06/C07/C08 或真实环境证据。Revision 2 将 D8 生产消费点的交付归属定为 `DEV-12`（`G-08` 生产者，`SP-A4`）；接线实现仍不存在。
- 已采纳 Phase E/F/G/H/I 顺序没有在本轮限定的治理、审计和 post-A2 决策材料中发现正式 superseding decision。Master roadmap 将保留顺序，并把生产激活 Gate 单独列为 `G-04 → G-17 → G-18 → G-19 → G-07 → G-08`；能力/离线准备顺序不构成激活许可。

当前基线 `master / 139eef6ea6acc46680540503c587b11ab99b99c9`；36 tracked dirty、271 untracked、0 staged。CI/Governance 旧失败仅为 2026-10-10 审计证据，本轮未确认远端是否更新。

## 里程碑顺序

| 阶段 | 里程碑 | 目标 / 退出条件 |
|---|---|---|
| 0 | `MS-00` Engineering baseline & CI | WIP/HEAD 区分及目标 WIP 归属清楚；失败簇、依赖策略、Governance 来源可追溯；required CI/扫描/治理按批准语义通过。 |
| 1 | `MS-01` Offline Research → Qualification | 经批准非保护输入可重放；ResearchUnit/requirement/lock/dataset/replay/evidence identity 精确一致；不足状态诚实保留。 |
| 2 | `MS-02` Qualification → Candidate → Certification → Authority | 有合法 qualified lineage；authority grant 由人类授权且 exact-bound；过期/撤销/错配拒绝。 |
| 3 | `MS-03` StrategyContext → canonical StrategyDecision | 先定 Market/Risk snapshot provider、source/as-of/scope 与 composition owner；独立 orchestrator 调 engine、canonical producer/resolver/store 并返回已存 ID。 |
| 4 | `MS-04` Decision → Intent → Policy/Risk/HITL → OMS simulation | 保留 persisted ID 消费路径；现有 C06/C07/C08 与唯一 OMS 在隔离且获批的非 venue 环境有集成/恢复证据。 |
| 5 | `MS-05` Venue lifecycle → Execution Truth | paper/testnet/live 分别经独立批准；覆盖 partial fill、reject、cancel、timeout、重启及 reconciliation。 |
| 6 | `MS-06` EconomicSample → Evaluation/Evolution | 可核验 fill lifecycle 生成内容/来源绑定的样本；Evaluation/Evolution owner 与 identity/source 明确。 |
| 7 | `MS-07` Human-gated Research feedback | append-only、幂等、可恢复；每条 Intent 显式映射并经审核/授权后才进入 canonical Research admission。 |
| 8 | `MS-08` Read model & model evaluation | 只读 API/UI 从 canonical owners 提供身份/状态/原因；候选模型仅在合法数据、许可与评估范围批准后作研究比较。 |


## 已采纳生产阶段与 Master Milestone 的 crosswalk

权威顺序来自 `docs/governance/2026-09-sigforge-development-roadmap.md`（Phase E–I）。在限定核查的治理/审计/post-A2 决策材料中未发现正式 superseding decision；Sprint A/B 的局部架构方向不替代该顺序。

| 已采纳阶段 | Master 映射 | 顺序与可审计退出 | 当前边界 |
|---|---|---|---|
| Phase E — Certification | `MS-02 / G-04` | 精确 Candidate/EvidencePackage 的 Certification 人类决定；状态由权威 artifact 回读。 | 不产生交易许可；当前未证明有效认证记录。 |
| Phase F — Human Pilot Mainnet + TCA | `MS-05 / G-17`，另需 `G-10` 环境 Gate | E 退出后，精确 pilot scope、逐单 HITL/人类授权、live preflight、D8 与主网 `--confirm-live` 均需留证；输出只作为 venue-cost/TCA/execution 证据。 | 不得称 alpha P&L 或策略资格。当前 `G-17 BLOCKED`：尚无证据表明既有 Phase F 路径如何在 Phase H/I 之前同时满足文档 41 的 canonical Decision/D7/C06/C07/C08/D8 执行边界。不得臆造手动例外或重排阶段；由 `HD-15` 明确适用路径/是否需正式 superseding decision。Revision 2 将正式解除所需 artifact 要求登记为 `HD-15c`（签发主体、被批准路径与文档 41 前置关系、生效/撤销语义、下游约束）；artifact 出现前 `G-17` 与 Phase-F 主网执行保持阻断。 |
| Phase G — Production Qualification | `MS-05 / G-18` | 严格在 E 与 F 后，逐项审查 readiness/operational evidence，由人类 grant/refuse production qualification。 | Pilot “表现良好”不等于批准；当前 BLOCKED。Revision 3：决策契约登记为 `HD-19`（与 `HD-18` 不同决策，不得合并）；owner/artifact schema 待人类定义，未决前保持 BLOCKED。 |
| Phase H — Strategy Handoff | `MS-03 / G-19` | 严格在 G 后，对精确 strategy definition/version/evidence/Candidate/Certification/Authority binding 作独立 handoff approval。 | 与 Certification 或 Authority grant 是否共享 artifact/批准者 UNKNOWN；不得假定等同。`HD-18` 记录授权角色和审计记录契约。 |
| Phase I — StrategyDecision → TradeIntent | `MS-03 / G-07` → `MS-04 / G-08` | 严格在 H 后才允许生产调用链启用；持久化 canonical Decision 经已批准路径解析为 TradeIntent，再检查执行准入。 | 离线集成测试和隔离准备可提前；生产 activation 必须等待前序 gates，D8 必须在执行决策前 fail-closed 生效。 |

Milestone 编号表示能力准备与集成依赖，不授权越过上述生产激活偏序。Phase F 与 Phase I 之间的 D8/StrategyDecision 调用兼容性尚未证明时，保持 `BLOCKED/UNKNOWN`，不通过把阶段顺序悄然改成新的架构决定来消除冲突。

## 优先级和并行关系

**最优先工程阻塞：**可重复 CI/Governance 与 WIP/HEAD 区分；其后是合法 Research→Qualification 输入闭环。**最优先架构阻塞：**权威 Market/Risk provider 及其 scope/provenance、StrategyContext composition owner 未确定。**生产准入阻塞：**没有当前可核验的 Candidate→Certification→Authority→D7→venue/HITL 联合运行证据。

先启动建议 `MS-00` 的 owner/失败簇裁定；没有 WIP 所有权决定时，不把 dirty 源码并入主线。满足各自的 WIP scope 与隔离条件后，A1 与 B1 可并行，B1 不依赖 A1 完成。B 的 fixture 只证明 typed persistence，不是经济真相，也不关闭 G-20/G-12。H03 的 `NOT APPROVED — BLOCKED` 只限该请求；H04 仍为 DRAFT，不能当作新研究授权。

UI read-only/auth 澄清可并行设计但不自算状态。Kronos、TimesFM-3、Jev 等候批准数据、baseline、许可/隐私/费用和评估契约；Hyper-Alpha-Arena 只作 UX 参考，不整栈接入。

## 全局完成定义

每个里程碑需要：明确 scope/owner 与授权、canonical identity 链、原始聚焦测试结果、真实调用链证据、必要时隔离 runtime、拒绝/失败/恢复验证、最终 diff 与 Frozen Zone 检查。静态调用、单测、历史报告和合成 fixture 均不能替代生产/真实环境证据。无证据保持 `UNKNOWN`。