# Engine Boundary Map

> **类型:** 引擎边界图  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > 本图 / Charter / spine > Language Pack > Blueprint > 旧 docs  
> **相关:** ADR-0002、ADR-0005、ADR-0006、ADR-0007

## 1. 目的

将 Blueprint 十一引擎映射到现状主包，标明 Responsible / Forbidden，登记差距。Phase 0 **不**搬迁代码。

## 2. 十一引擎映射

| Engine | 平面 | 现状主包 | Responsible | Forbidden |
|---|---|---|---|---|
| CLI Engine | Control | `cli/`、`application/`（入口用例） | 触发用例、展示结果 | 不拥有业务真相；不直连 Broker 绕过 Policy |
| Data Engine | Cognition | `layer1_data/`、`layer0_universe/` | MarketSnapshot、数据质量、血统输入 | 不发 OrderCommand；不决策下单 |
| Research Engine | Cognition | `layer3_research/`、`layer3_scenario/` | ResearchReport / AgentEvidence | 不直达执行 / OMS |
| AI Engine | Cognition | `layer4_decision/`、`intelligence/`、`layer6_memory/` | 合规向 TradeIntent 提出 | 不调用 Broker（ADR-0002） |
| Signal Engine | Cognition | `layer2_factor/`、`layer2_forecast/`、`layer2_graph/` | SignalBundle / 评分信号 | 用散文替代合同；直接下单 |
| Risk Engine | Policy | `layer5_execution/risk/` | Hard Risk 预检与否决 | 直连交易所；冒认 Approval |
| Portfolio Engine | Policy | 目标一等公民；现状碎片含 `layer4_decision/agents/portfolio_manager.py` 等 | 组合约束 / 配置目标 | Agent 建议当已执行配置；直连交易所 |
| OMS Engine | Execution | `layer5_execution/oms.py` + Repository（pipeline after-exec / `record_fill`） | Order / Fill / Position **唯一**真相（ADR-0206）；收录 Adapter 回执 | 研究推理；改 Signal 权重；把 Adapter 入队成功称为 Filled |
| Execution Engine | Execution | `layer5_execution/bridge/`、exchange 适配 | 路由与 Adapter 执行；enqueue/accept 回执 | alpha 决策；绕过 OMS 真相（ADR-0005）；第二本账 / 权威 Position API；Filled≠accepted（ADR-0206） |
| Backtest Engine | Evolution | `application/*backtest*`、replay 相关 | 合同同构仿真与重放 | 私有不可映射 success 指标 |
| Plugin Engine | Cross-cutting | 各 `*registry*` / plugin 包 | 发现 / 注册 / 权限声明 | 拥有策略主权或放行权 |

## 3. 旁路（非十一引擎）

| 组件 | 现状 | Forbidden |
|---|---|---|
| Workflow | `workflow/` | 未达 parity 前写 live OrderCommand（细则 ADR-0009） |

## 4. 禁止依赖边（红线）

| 禁止边 | 原因 |
|---|---|
| AI / Research / Signal → Broker | 宪法 / ADR-0002 |
| CLI → Broker（绕过 Policy） | 控制面旁路 |
| Research → OMS | 研究不可下单 |
| Signal → Execution | 信号不可下单 |
| Execution → AI（决策回调改 Intent 并成交） | 执行器变大脑 |
| Adapter 内 alpha / Policy 放行 | ADR-0005 |

## 5. 分析 vs 执行（指针）

分析行情与执行环境分离见 **ADR-0006**。Data Engine 服务认知主网快照；Execution 服务可换执行环境。

## 6. 差距附录（E0.7）

| 项目 | 说明 | 阶段 |
|---|---|---|
| Portfolio 非一等包 | 语义分散 | Phase 1 |
| OMS / Execution 同包 | 边界叙述需硬化 | Phase 1 |
| 多 Registry | Plugin 生命周期未统一 | Phase 3/4 |
| OrderCommand 未物化 | 见 trade-intent-spine §7 | Phase 1 |
| Workflow live/compare 执行对照 | 原则见 ADR-0009 / dual-track；代码路径对照见 gap backlog GAP-011/012 | Phase 1/2 |
