# SigForge Ubiquitous Language Pack

> **类型:** 统一语言包  
> **日期:** 2026-07-17  
> **总册:** `SigForge_Architecture_Blueprint.md`  
> **裁决:** Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs

## 0. 使用规则

1. 每个术语仅一义；禁止用口语「success」覆盖生命周期分段
2. 不发明 Blueprint 未有的核心概念；次要别称可进附录「待补」
3. 与代码冲突：写入「差距附录」，Phase 0 不改代码

## 1. 合同脊柱

| 英文 | 中文 | 唯一义 | 不是什么 | 典型产出者/所有者 |
|---|---|---|---|---|
| MarketSnapshot | 市场快照 | 认知面标准化市场/特征视图 | Trading Cache | Data Engine |
| ResearchReport / AgentEvidence | 研究报告/证据 | 角色化投研产物与可引用证据 | 订单或放行凭证 | Research Engine |
| SignalBundle | 信号包 | 可评分信号合同（score/confidence/reason） | 自然语言评级终点 | Signal Engine |
| TradeIntent | 交易意图 | 决策—执行边界合同；AI 认知最高可提交产物 | Order / Fill | AI/Supervisor（提出） |
| RiskDecision | 风控裁决 | 对 Intent 的放行/拒绝/约束结果 | 组合优化建议本身 | Risk Engine |
| PortfolioAllocation | 组合配置 | 约束下的目标暴露或 Intent 调整 | 已成交持仓 | Portfolio Engine |
| OrderCommand | 订单命令 | Policy 授权后的下单/改单/撤单指令 | TradeIntent | Policy → OMS |
| Fill / FillEvent | 成交 | 成交事实事件 | 入队成功、Intent 提出 | OMS / Execution |
| Position / PositionState | 持仓 | OMS 维护的持仓真相 | Agent 口头仓位 | OMS |
| Outcome / Reflection | 结果/反思 | 进化面归因与反思产物 | 下单 success | Evolution |

> 字段主权与创建/失效细则：`docs/architecture/trade-intent-spine.md`（ADR-0003）。

## 2. 执行生命周期分段（指针）

完整定义与反例集：`docs/architecture/execution-lifecycle.md`（WP-0.3 / ADR-0004）。此处保留分段名速查：

| 段 | 含义 | 禁止 |
|---|---|---|
| IntentProposed | Intent 已提出 | 称作已下单/已成交 |
| Authorized | Policy 已授权 | 称作已成交 |
| Enqueued | 已进入执行队列/适配器接收 | 称作 Filled |
| Submitted | 已向 venue/经纪提交 | 称作 Filled |
| Filled | 成交已发生（可部分） | 与 Enqueued 混用 |
| Outcome | 结果已进入进化/评估 | 用其他代替 Fill 真相 |

**禁止**用单一「success」覆盖以上任一段。

## 3. Policy / 控制面

| 英文 | 中文 | 唯一义 | 不是什么 |
|---|---|---|---|
| Policy Plane | 治理面 | 软门禁 + 硬风控 + Approval 的总称 | 单一函数名 |
| Soft Gate | 软门禁 | 可降权/提示/延迟；默认不单独等于硬拒绝权威 | Hard Risk |
| Hard Risk | 硬风控 | 可一票否决交易的硬约束 | 研究建议 |
| Approval / HITL | 审批 | 人工批准权威层 | 自动 soft gate |
| TradingState | 交易状态 | NORMAL / REDUCING / HALTED 全局运行语义 | 单个订单状态 |

> 决策权矩阵与层级权威：`docs/architecture/policy-plane-charter.md`（ADR-0007）。  
> 外部执行适配器边界：ADR-0005。

## 4. 十一引擎

| Engine | 一句话职责 | Forbidden（一句话） |
|---|---|---|
| CLI Engine | 人机入口与命令编排 | 不拥有业务真源；不直连 Broker 绕过 Policy |
| Data Engine | 市场/另类数据与质量 | 不发 OrderCommand |
| Research Engine | 角色化投研证据 | 不直达执行 |
| AI Engine | 多 Agent 编排与记忆（无执行权） | 不调用 Broker；最高产物为 TradeIntent |
| Signal Engine | 数值/模型信号融合 | 不用散文替代 SignalBundle；不下单 |
| Risk Engine | 预交易与硬约束 | 不直连交易所 |
| Portfolio Engine | 配置/再平衡/约束 | 自然语言建议 ≠ 已执行配置；不直连交易所 |
| OMS Engine | 订单/成交/持仓真相 | 不做研究推理；不改 Signal 权重 |
| Execution Engine | 路由与经纪适配 | 不做 alpha 决策；不绕过 OMS 真相 |
| Backtest Engine | 历史仿真与重放 | 不发明不可映射的私有成功指标 |
| Plugin Engine | 插件生命周期与契约 | 不拥有策略主权 |

> 现状主包映射与禁止依赖边：`docs/architecture/engine-boundary-map.md`（WP-0.5 / ADR-0006）。  
> Analyze 主路径 vs Workflow 旁路：`docs/architecture/dual-track-policy.md`（ADR-0009）。  
> 数据降级/血统：`docs/architecture/data-provenance-rules.md`（配合 ADR-0006）。

## 5. 基础设施

| 英文 | 中文 | 唯一义 | 不是什么 |
|---|---|---|---|
| EventBus | 事件总线 | 解耦与审计通道（Cognition vs Execution）；认知面 best-effort+可审计，执行面幂等/可拦截 | 策略大脑 |
| Clock | 时钟 | Live/Paper 墙钟；Backtest 可控历史钟 | 散落的隐式 now() |
| Cache | 交易缓存 | 订单/持仓/账户等运行时低延迟视图 | MarketSnapshot |
| Scheduler | 调度器 | 触发用例/巡检；不直接下单 | 执行路由器 |
| Plugin | 插件 | 可替换能力注册 | 策略主权或放行权威 |

## 6. 禁止同义词 / 混用表

| 禁止混用 | 裁定 |
|---|---|
| Risk vs Portfolio | Risk=约束/否决；Portfolio=配置与暴露目标 |
| Signal vs Intent | Signal=评分输入；Intent=可提交决策合同 |
| Intent vs Order | Intent ≠ 已下单 |
| Snapshot vs Cache | Snapshot 服务认知；Cache 服务交易运行时 |
| 笼统 success | 必须写明生命周期段 |
| 外部适配器「成交」vs OMS Fill | 成交真相以 OMS 为准（映射细节见后续 ADR-0005） |

## 7. 差距附录（E0.7 预登记）

> 正式汇总：`docs/architecture/phase0-gap-backlog.md`（E0.7）。Exit：`phase0-exit-report.md`。

| 项目 | 文档目标义 | 现状观察 | 建议阶段 |
|---|---|---|---|
| TradeIntent | 决策—执行边界合同 | 已存在 `src/sigforge/contracts/intent.py` | 巩固（Phase 1） |
| Portfolio Engine | 一等公民组合约束 | 审计指出偏单标的 Intent | Phase 1 |
| TradingState | NORMAL/REDUCING/HALTED | 目标语义，需核对代码是否一等公民 | Phase 1 |
| Cache ≠ Snapshot | 分层 | 需核对命名与消费者是否混淆 | Phase 1 |
| OMS 生命周期分段 | 六段不可用 success 混称 | 需对照执行路径措辞 | Phase 1 |
| 旧路线图 FT=肌肉 | 与路径 A / ADR-0001 张力 | `docs/superpowers/specs/2026-07-05-evolution-roadmap-design.md` | 以 ADR-0001 为准 |

## 附录：待补（仅次要别称）

（落地时若 Blueprint 仍有偶发别称未入主表，列于此；**不得**将本节用于核心合同词。）
