# 系统初衷与目标架构边界

> **DRAFT — NOT APPROVED — AUDIT OUTPUT**

## 目的、基线和授权状态

本文把项目既有目标和已批准边界与审计推断分开。基线：`master` / `139eef6ea6acc46680540503c587b11ab99b99c9`，2026-10-10。文中架构路线属于审计整理，不是架构批准。

## 系统是什么

### FACT：项目目标与两条业务主线

SigForge 的目标是 Crypto Alpha OS。它有两条互相连接但不可合并成一种真相的主线：

```text
Research truth:
data → replay/run → measurement → evidence → claim → qualification → certification

Production/execution truth:
authority → canonical decision → intent → C06/C07/C08 → OMS → venue → execution truth

Feedback:
verified execution lifecycle → EconomicSample → evaluation/finding
→ (only if approved) ResearchIntent → canonical research admission
```

Research 输出不能单凭自身资格变成可执行生产命令；预测信号不等于 StrategyDecision；经济/成交真相不等于研究真相。反馈也不是自动授权门。

### FACT：不可破坏的生产边界

项目执行合同要求生产操作至少具备 persisted canonical Decision、effective D7、C06/C07/C08、execution attempt、venue readiness 和人工批准。`Claim`、`Qualification`、`Candidate`、`Certification`、模型输出或 UI 状态都不能独立授权执行；UNKNOWN / INSUFFICIENT 不得被折叠成 PASS。人类批准以及 risk/HITL 不能由模型或前端替代。

历史证据不可变，Frozen Zone 在未授权时必须零差异。本审计不是授权 H03 重跑或对冻结记录做任何修补。

### FACT：知识与提案的权威层次

- `docs/system-knowledge/` 是导航和约束入口；知识文档中的 HEAD 验证时间可能早于当前 SHA，涉及事实须对当前 HEAD 作限定核验。
- 既有 contracts / 已批准 decisions 固定的语义不能由审计推翻。
- 历史实现或 DRAFT 不等同于批准的目标设计。
- 本目录所有目标架构、顺序、建议和取舍均为 `INFERENCE` / 提案；所有开放语义维持 `HUMAN-DECISION-REQUIRED`。

## 当前到目标的主要差距

| 维度 | 当前可确认事实 | 目标要求 | 差距性质 |
|---|---|---|---|
| 研究准入 | 有 intake/admission/lock/entry 的实现与测试；目前没有本轮获批输入和真实闭环运行证据。 | 输入、requirement、研究单位、数据版本和结果 lineage 可验证，缺来源就拒绝。 | 合同/身份/运行证据待闭合 |
| 证据到资格/认证 | 有部分 producer、consumer、registry 和测试。 | 所有状态由 canonical owner 产生，精确 ID/fingerprint 一致，失败保留 UNKNOWN/INSUFFICIENT。 | 端到端 caller / current master 证据不足 |
| 生产权限到 OMS | 静态实现路径可以到 Pipeline/OMS；审计没有订单/测试网/运行证据。 | 权威 Decision 经过 D7、C06/C07/C08、人审和 venue readiness 后唯一入 OMS。 | 测试网 lifecycle 和运行时证明未做 |
| 执行结果回流 | EconomicSample 和 evaluation helper/legacy evaluator 存在；新旧 evaluation owner 与连接方式未完全确定。 | 真实 fill lifecycle 支撑经济样本；有批准的回流意图再走 canonical research entry。 | owner/因果身份待决定 |
| 可观测性 | UI 展示市场、alpha、PnL、仓位及交易操作 API；有 health/metrics/auth 基础。 | 按 canonical source 展示阶段状态、身份、lineage、拒绝原因和未知态。 | 只读生命周期 API/UI 缺口 |
| 工程可重复性 | Python 环境与 CI 声明存在；同 SHA CI 失败，未发现锁定依赖文件。 | clean checkout 可重现环境与确定性验证；治理门通过。 | 当前 CI/依赖/架构治理阻塞 |

上述差距见 [CURRENT-ARCHITECTURE-AND-CAPABILITY-MATRIX.md](CURRENT-ARCHITECTURE-AND-CAPABILITY-MATRIX.md)、[ISSUE-REGISTER.md](ISSUE-REGISTER.md) 和 [TEST-CI-SECURITY-AND-OPERATIONS.md](TEST-CI-SECURITY-AND-OPERATIONS.md)。

## 推荐目标架构（提案）

建议维持既有的层次和权威 owner，先补齐从 canonical contract 到调用边再到持久化/可观察性的闭环。目标不是引入一套新的统一编排框架，也不是把现有 Research、Economic 与 Execution Truth 混成单一状态：

1. **Data & identity plane**：数据接入保留来源、时间、market/universe、质量、分区、版本和 hash；任何运行绑定显式 requirement/unit/lock/dataset。
2. **Research plane**：唯一受治理的 admission/entry 建立 ResearchRun，保留输入和配置 lineage，再由对应 evidence/claim/qualification consumer 按 canonical 身份消费。预测器是可替换旁路候选，不取得权威状态写权限。
3. **Certification/production authority plane**：只有经批准的资格和 lineage 才能成为候选/认证/authority 输入；canonical Decision 与 D7/intent 有明确关系和撤销/过期处理。
4. **Execution plane**：C06 决策映射、C07 policy/risk/HITL、C08 execution authority 继续汇入唯一 Pipeline/OMS；venue adapter 事实需 reconcile 后才产生 Execution Truth。
5. **Economic feedback plane**：完整可核验 fill lifecycle 生成为 EconomicSample；Evaluation 只能对已存在的经济事实做判定；回流到研究入口由明确 owner 和批准规则控制。
6. **Read API/UI plane**：API 只从各 canonical owner 提供身份/状态/拒绝原因，UI 不重算资格或授权，不复制 policy；读接口与有副作用操作显式分权。
7. **Governance/observability plane**：CI、合同和架构守卫、依赖解析、运行日志和恢复状态与以上各边界绑定；未完成事实以 UNKNOWN 暴露。

这是基于现有边界的整合提案，不是确定采用某个部署、事件总线、服务拓扑或数据库。开发前仍需核对对应 owner 的合同、调用者、历史语义和测试。

## 不采用的方案（本轮建议）

- 不整体引入 Hyper-Alpha-Arena：这会平行引入数据、账户、策略与执行产品面。
- 不先建“统一全能 agent/optimizer”：将模型建议、政策、权威决策和确定性执行混为一体会削弱可追踪性。
- 不把所有层面的状态写入同一新框架；优先复用已批准合同和 canonical stores。
- 不先接实盘 UI、自动策略激活或预测触发订单；这无法修复 research lineage、CI 与审批缺口。
- 不因为现有评估对象相似就删除 evaluator/adapter 或合并状态；先由 owner 明确 Evaluation 与 Evolution 职责。

## 未确认事项与责任

待确认：ResearchUnit/requirement 的正式权威和旧入口兼容语义；Certification/Authority 之间状态转换的 owner；Evaluation/Evolution/Finding/ResearchIntent 的唯一生产责任；read API 的 auth / data exposure 合同。相应 Research、Production、Evaluation、API owner 应给出决策。  
证据来源：项目执行合同、`docs/system-knowledge/README.md` 和分层知识文档、既有端到端矩阵及架构审计。下次架构提案复核由 architecture owner 负责，不能从本审计获得默认批准。
