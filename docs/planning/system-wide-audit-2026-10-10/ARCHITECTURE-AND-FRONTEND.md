# 架构与前端盘点

> **DRAFT — 只记录证据、适配性和待决事项；不定义新合同。**

审计日期：2026-10-10；分支 `master`；HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。开始时工作区有 28 tracked modifications、231 untracked 项，包含多处代码/测试/研究工件 WIP；以下把当前 HEAD 与工作区候选区分。来源包括 CodeGraph 限定调用图、当前代码、UI 请求与 API 路由、测试名及 [EXTERNAL-REFERENCES.md](EXTERNAL-REFERENCES.md) 的一手来源链接。代码内容是 `FACT`，适配性/精简判断是 `INFERENCE`，需授权的方案是 `HUMAN-DECISION-REQUIRED`。未启动 API/browser、未运行测试/安全演练/外部模型或交易。未决项：Evaluation 两条路径 owner、只读 API 业务合同/权限、模型许可与成本；本轮仅记录，不改架构或生产代码。

## 架构边界事实

- C06 adapter 将 canonical `StrategyDecision` 映射成 `TradeIntent`；策略决策 store 做身份与 fingerprint 校验。具体代码：`strategy_decision_to_intent.py`、`strategy_decision_store.py:42-84`。
- C08 `ProductionExecutionAuthority` 通过既有 Pipeline 做唯一常规生产入口；live/testnet 模式校验 canonical intent，确认前二次读取 pending approval identity，并调用 `pipeline.confirm_and_execute`（`production_execution_authority.py:14-21,80-143`）。
- Layer 5 Pipeline 把授权命令交 OMS；OMS 是 Order/Fill/Position 的唯一 truth 面，adapter/bridge 接受不等于 fill（`pipeline.py:1026-1089`、`oms.py:81-85,742-`）。这些是静态实现事实，不是本次 runtime 证明。
- `EconomicSample` 将 lifecycle identity、research unit、lock、dataset/hypothesis identity 绑定为样本 identity；数值成本是测量字段，`COMPLETE` 要求完整 exit 与 economics（`contracts/economic_sample.py:38-69,117-187`）。
- `economic_evaluation_boundary.py:20-24` 明确拒绝把 Evaluation 侧边界扩成 ledger/Evolution/optimizer/Certification/OMS/订单/配置写入；该模块是 read-only predicate。
- 一条旧 Layer 7 `Evaluation/Reflection/Proposal` 路径与新的 EconomicSample → Finding → ResearchIntent 适配路径具有不同对象和职责。代码本身禁止把后者视为真实演进闭环；本轮未将其合并/判定为冗余。
- 若要将回流接入生产，应先判定 M24 边界为何不含 Evolution/ledger side effect，再由合同 owner 决定外部 orchestrator 的责任；不能让一个模块同时创建 ResearchIntent 并绕过 canonical admission。

## 基于证据的简化候选（本轮仅登记）

| 候选 | 证据与可能收益 | 风险/消费者 | 所需验证 |
|---|---|---|---|
| 明确 Layer 7 旧评估器与 M24 Economic Evaluation 的责任图，不先删除任何一条。 | 两种对象/边界并存；明确入口、持久化 owner 与状态词汇可避免重复“evaluation”语义。 | 老调用者、研究工具、评估 ledger 和治理合同可能依赖历史对象；尚不能断言二者功能重复。 | 对使用者、imports、数据/schema 和合同分别建映射；跨层行为一致性测试；owner 批准后再决定整合或保留。 |
| 固定唯一 canonical Research entry 与锁身份入口，隔离 legacy no-unit 标记和 dirty binding 增量。 | 当前 dirty `canonical_research_entry.py` 扩展了 market/ResearchUnit binding；远程 HEAD 与本地的语义不同。 | 研究运行身份、旧研究兼容性与受保护历史；不可直接替换既有路径。 | 对 HEAD 及获批 WIP 分别证明兼容/身份不可伪造；不触碰历史产物。 |
| 建立稳定只读生命周期查询面，避免前端复制业务规则。 | UI 只有分析/市场/交易类查询；没有 canonical Research/Qualification/Authority timeline。 | 需要权限模型、PII/账户隔离和 owner 决定的 status DTO。 | API 合同、auth tests、unknown/error cases、真实只读数据对照。 |
| 清理死代码前做消费者与反射/CLI/workflow 的引用核验。 | CodeGraph 能定位调用关系；一些治理扫描列有 WARN，但不能仅据此删除。 | 动态 import、注册表、CLI entry points 会让简单静态搜索漏 caller。 | 全调用图、测试/配置、history 和 runtime guard；本轮不执行删除。 |

当前证据**不支持**直接合并 evaluator、删除兼容层、重命名身份字段或把用户工作区 WIP 全量纳入 master。

## 前端现状

### 已有

- 实际有轻量静态前端：`src/sigforge/ui/static/index.html`、`app.js`、`styles.css`；无独立 frontend package manifest/构建链在本次限定检查中发现。FastAPI 从 `/ui` 挂载静态目录，`/ui/config` 提供配置（`api/app.py:1368-1396`）。
- UI 请求分析、K 线、symbol/universe、factor report/rank/IC/leaderboard/correlation/heatmap、alpha report/execution gap、PnL、positions、trade/pending/confirm 等。调用位于 `app.js:19-31,54-64,178-240,389-495,551-575,595-657`；对应 API decorators 在 `api/app.py:449-548,571-825,843-1056,1146,1349-1396`。
- UI 具有请求错误提示/状态更新，但 CodeGraph 未发现此 bundle 有直接测试覆盖；本轮未启动 FastAPI/浏览器验证。
- API 含 `/health`、`/metrics` 与 auth middleware。具备 API/auth 功能不代表已有 canonical lifecycle 查询权限设计。

### 未证实/缺少

- `ResearchRun → Evidence → Qualification → Candidate → Certification → Production Authority → StrategyDecision → attempt → ExecutionTruth → EconomicSample` 的只读完整 lineage 页面。
- 每个页面状态的 canonical source owner、精确 identity、拒绝原因、过期态与 UNKNOWN/INSUFFICIENT 呈现合同。
- 当前浏览器 API 请求的完整 auth/CSRF/敏感交易操作策略与可访问性动态检查。
- 浏览器刷新/网络失败、权限不足、无样本/UNKNOWN、长列表和重复提交的 UI 回归覆盖。

### 最小真实垂直切片建议

在 IMPLEMENT 获批后，先做只读 **ResearchRun → Evidence → Qualification** 页面：复用现存后端 canonical stores/serializers；API 原样返回 `run_id`、unit/lock/dataset/evidence identity、状态、来源与明确的 unknown/reason；不在 UI 计算任何门槛，不含交易按钮。测试覆盖 ID 绑定、无数据、身份缺失、未授权和 API failure。扩展 Candidate/Certification/Authority 需要各自 owner contract 和权限边界先成立。

后置：实盘下单 UI、策略参数编辑/自动激活、AI 对话控制、任何基于预测自动改变 authority 的功能。

## 外部候选适配性

完整来源和限制见 [EXTERNAL-REFERENCES.md](EXTERNAL-REFERENCES.md)。简表：

| 候选 | 可核实事实 | SigForge 可能价值 | 当前不引入理由 |
|---|---|---|---|
| Hyper-Alpha-Arena | Apache-2.0 全栈加密交易平台，支持其 README 所述 exchange / AI Trader / workflow。 | 交互、dashboard、研究工作流参考。 | 整个平台含另一套数据/策略/账户/执行栈，会复制系统面并触及生产 authority/Risk/HITL；本轮不直接集成。 |
| Kronos | 面向 OHLCVA 的预测模型；公开模型 MIT；官方性能数据未独立复现。 | 离线 K 线预测基线候选，四者中输入域最贴近。 | 尚无 SigForge 时间切分/成本/算力/延迟测量；不放入默认依赖或执行路径。 |
| TimesFM-3 | Google 官方描述为 330M 多变量预测；自托管 3.0 权重为非商业、非生产 license；BigQuery 路线另依商业条款。 | 多变量/协变量研究比较。 | 许可边界需法务确认；成本/时延/数据外发尚未核算；不下载用于生产。 |
| Jev / TypeSafe AI | 托管 typed-decision 模型，HTTP API + key；厂商 early access 价格/延迟未独立复核；未见公开自托管权重。 | 仅可能用于不敏感文本的旁路分类/评分。 | 外部数据处理、限流、成本、时延和保留风险；不用于路由、授权或精确计算。 |

未来若授权评估，必须有可追溯真实输入、固定时间切分/基线/成本/指标、可复现 model/version/preprocess/参数，以及分离的许可和运行成本核算。模型结果不能替代 Signal、StrategyDecision、Claim、Qualification、Certification 或 Authority。
