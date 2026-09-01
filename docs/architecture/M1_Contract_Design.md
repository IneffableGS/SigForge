# M1 合同层设计（Contract Layer Design）

> **阶段:** M1 Contract Layer（设计 + 实现计划对齐）  
> **日期:** 2026-07-18  
> **状态:** 设计已评审（有条件通过）— **允许** `M1_Contract_Implementation_Plan.md` 驱动编码（WP0+）；Review 约束见 §0.1  
> **依据:** `SigForge_Target_Architecture.md`、`SigForge_Implementation_Plan.md` WP-M1.*、`M1_Contract_Review.md`、`M1_Contract_Implementation_Plan.md`、M0 基线、ADR-0202/0205/0206（均为 **Accepted**）、当前 `src/sigforge`  
> **代码变更:** WP0 起由实现计划驱动；本文仍不含业务代码 diff  

---

> **Status Note (2026-09-01):** C5（Contract Spine Decoupling）已将
> `forecast_to_prediction` / `research_to_evidence` / `trade_outcome_to_outcome`
> 从 `sigforge.contracts.adapters` 迁移至 `sigforge.application.adapters`；
> `risk_to_verdict` / `policy_partial` 仍保留在 `sigforge.contracts.adapters`。
> 同时 C1-REM-003 已清除 `contracts→layer1/2/3/7` architecture baseline。
> 本文为历史设计记录，路径与 baseline 描述以当前代码为准。

## 0. M1 设计目标

M1 引入**合同脊柱类型**与**适配器**，使运行时能在不大爆炸重写的前提下**表达**目标态链路：

```
… → Prediction → … → TradeIntent → PolicyVerdict → OrderCommand → … → Outcome
```

原则（沿用 M0 / `development.mdc`）：

- 小步演进；行为切换靠 feature flag  
- 保留 `layer*` 包；双叙事（逻辑引擎 vs 现包名）  
- 先 Adapter，后迁移消费者  
- flag 打开前，默认路径保持向后兼容  

M1 实现启动后仍**不包含**（留给后续阶段）：完整 Policy「Pre→Portfolio→Post」接线（M3）、Event Schema Registry（M2）、Plugin Host（M4）。

### 0.1 评审强制约束（编码前锁定）

来自 `M1_Contract_Review.md`，已写入 `M1_Contract_Implementation_Plan.md` §0；实现时必须遵守：

| ID | 约束 |
|----|------|
| R-P1-1 | 使用 `PolicyVerdictPartial`（或等价命名），**禁止**用空 stub 的 `allowed=true` 放行。OrderCommand 仅当真实 `RiskCheckResult.passed` 且 Approval 允许（或明确 paper 免审策略与现网一致）时生成。 |
| R-P1-2 | AlphaAssessment / SignalBundle：M1 **仅类型 + 债务标签**；主路径至少把 `Prediction` 写入 Ledger；Intent 尽力填 `prediction_ref`；**禁止** Prediction 充当 Signal/Intent。 |
| R-P1-3 | Intent.`size_pct_equity` = **建议仓位**；OrderCommand 必须含 `requested_size_pct` 与 `authorized_quantity`（或 `authorized_size_pct`）分离字段；M1 可暂使 authorized≈requested，语义不得合并。 |
| R-P2-1 | paper Outcome 最低写入：`success` 或 `pnl_*` 之一 + `correlation_id` 或 `intent_id` 之一；`market_regime` 允许 `""` 但字段必须存在。 |
| R-P2-2 | `to_prediction`：`direction_prob is None` 时不得静默高置信方向；须降级 confidence 并记录 reason。 |
| R-P2-3 | Ledger v0 = **决策-执行段最小投影**；认知全链属后续增量（看板挂账）。 |
| R-P3-1 | 各合同注明「状态机 M1 不做」；Builder 预留可选 `ai_output_level`（M1 不强制校验）。 |

---

## 1. 合同与当前代码对应关系

### 1.1 Prediction 合同

| | |
|--|--|
| **目标职责** | 认知面输出：方向 / 概率 / 置信度 / 预期收益；**不是** BUY/SELL |
| **现状最近类型** | `sigforge.layer2_forecast.schema.Forecast`（及 `RawForecast`、`HorizonSlice`） |
| **现状位置** | `src/sigforge/layer2_forecast/schema.py` |
| **现状生产者** | `ForecastEngine`（`layer2_forecast/engine.py`） |
| **现状消费者** | `application` 决策流水线 / AnalyzeService；L4 orchestrator；进化侧 forecast store |

**字段映射（建议）：**

| 目标 `Prediction` | 现状 `Forecast` | 说明 |
|-------------------|-----------------|------|
| `symbol` | `symbol` | 直接对应 |
| `horizon` | `horizon` | 直接对应 |
| `direction` | 由 `trend` / `direction_prob` 映射 | `up→LONG`，`down→SHORT`，`flat→NEUTRAL` |
| `probability` | `direction_prob` | 现状可为 `None` → Adapter **降级** confidence 并记录 reason（R-P2-2）；禁止静默高置信 LONG/SHORT |
| `confidence` | `confidence` | 直接对应 |
| `expected_return` | `forecast_return` | 直接对应 |
| `model_outputs[]` | `model_ensemble` + path/quantiles | dict 规范为成员列表 |
| `model_health` | `model_health` | 直接对应 |
| `snapshot_ref` / `feature_ref` | *缺失* | M1 可选；有 Ledger/correlation 后再填 |
| `asof` | *缺失* | Adapter：墙钟或 snapshot 时间 |
| — | `forecast_price`、`volatility`、`risk_score`、`term_structure` | 保留在 Forecast；可放入 Prediction.`extensions` |

**差距：** 无 `contracts.Prediction`；Forecast 归属 layer。二者并存时若无 Adapter 纪律，易产生双真理。

**M1 立场：** 新增 `contracts/prediction.py`；**不删除** `Forecast`；提供 `to_prediction(Forecast) -> Prediction`。

---

### 1.2 TradeIntent 合同

| | |
|--|--|
| **目标职责** | 统一交易意图；**非 AI 专属**；所有来源经 TradeIntent Builder → Policy |
| **现状类型** | `sigforge.contracts.intent.TradeIntent`（及 `IntentType`、`EntrySpec`、`ExitSpec`） |
| **现状位置** | `src/sigforge/contracts/intent.py` — **已在 contracts/** |
| **现状生产者** | `ExecutionSupervisorAgent.to_trade_intent`（由 `TradeDecision` 映射） |
| **现状消费者** | EventBus `TRADE_INTENT`；`ExecutionPipeline` / OMS `execute_intent`；Approval；Bridge |

**对齐情况：**

| 目标要求 | 现状 | M1 动作 |
|----------|------|---------|
| 已是边界合同 | 是 | **保留并谨慎扩展** |
| 多源（`SIGNAL/AI/HUMAN/EXTERNAL`） | 实质仅 AI 合议 | 新增 `IntentSource` + Builder |
| Builder 强制 | 逻辑嵌在 Supervisor | 抽出 `TradeIntentBuilder` |
| 不是 Order / OrderCommand | 是（正确） | 保持分离；旁路新增 OrderCommand |

**建议非破坏扩展（可选字段）：**

- `intent_source: IntentSource`  
- `prediction_ref` / `signal_ref` / `correlation_id`  
- 现有必填字段保持不变  

**M1 内勿擅自改动** `size_pct_equity` 上下限或 `IntentType` 枚举（除非另开 ADR）——属行为敏感面。

**仓位语义（R-P1-3）：** `size_pct_equity` = **建议仓位**（认知/合议侧）；最终授权仓位由 Policy → OrderCommand 的 `authorized_*` 字段表达，M1 可暂使 authorized≈requested，但字段不得合并。

**状态机：** M1 不做（R-P3-1）。

---

### 1.3 PolicyVerdict 合同

| | |
|--|--|
| **目标职责** | 聚合 Risk Pre + Portfolio Sizing + Risk Post + Approval |
| **现状最近类型** | `RiskCheckResult`、`PendingApproval`（`contracts/execution.py`）；Alpha/Ops/Data gate 在合同包外 |
| **现状位置** | 分散：`contracts/execution.py`、`application/data_gate.py`、`layer7_evolution/alpha/*`、`layer5_execution/approval.py` |
| **现状生产者** | `ExecutionPipeline.propose` 内隐式分支（非单一对象） |
| **现状消费者** | Pipeline 按布尔值 / 审批状态分支 |

**建议形态（M1 仅类型；完整接线在 M3）：**

| 类型 | 用途 | M1 |
|------|------|-----|
| `PolicyVerdictPartial` | flag 路径：自**真实** Risk + Approval 合成 | **必须**；禁止空 `allowed=true` 放行（R-P1-1） |
| `PolicyVerdict` | 完整 Pre→Size→Post→Approval 聚合 | 可先定义类型；M3 填满 |
| `RiskVerdict` | 嵌于 Policy | 自 `RiskCheckResult` 适配 |
| `PortfolioSizingResult` | 嵌于 Policy | M3 前可为 `None` |

`PolicyVerdictPartial` 最小字段：`intent_ref`、`risk_pre`、`approval_status`、`allowed`（须可追溯到真实 `RiskCheckResult` / `PendingApproval`）。

**差距：** 无一等完整裁决对象；Policy 序尚未 Pre→Size→Post。

**M1 立场：** 引入 `contracts/policy.py` + `adapters/policy_partial.py`；**Pipeline 仍走旧控制流**，flag 打开时仅用 `PolicyVerdictPartial`（自真实 Risk/Approval 合成）→ OrderCommand。

**状态机：** M1 不做（R-P3-1）。

---

### 1.4 OrderCommand 合同

| | |
|--|--|
| **目标职责** | Policy 通过后的授权执行指令；OMS 输入；**不是** TradeIntent |
| **现状最近类型** | **无** — OMS `execute_intent(TradeIntent, …)` |
| **现状位置** | 逻辑在 `layer5_execution/oms.py`、`pipeline.py` |
| **现状生产者** | 隐式：审批后的 Intent 交给 OMS |
| **现状消费者** | OMS → `ExchangeClient.create_entry_order`；Bridge 入队 |

**建议 `OrderCommand` 最小字段（M1）：**

| 字段 | 派生自 | 说明 |
|------|--------|------|
| `command_id` | 新 uuid | |
| `intent_id` | TradeIntent.intent_id | |
| `policy_verdict_ref` | PolicyVerdictPartial id / hash | |
| `symbol`、side / intent_type | TradeIntent | |
| `order_type`、`price` | EntrySpec | |
| `requested_size_pct` | TradeIntent.`size_pct_equity` | **建议仓位**（R-P1-3） |
| `authorized_quantity` 或 `authorized_size_pct` | Policy 后最终授权 | M1 可≈requested，语义独立 |
| `leverage`、`margin_mode` | TradeIntent | |
| `exit` 约束 | ExitSpec | |
| `valid_until` | TradeIntent | |
| `correlation_id` | trace / run id | |

**禁止出现在 OrderCommand：** 券商密钥、以 LLM 原文作权威、把 Prediction 当可执行载荷。

**M1 立场：** 新增 `contracts/order_command.py` + `order_command_factory.from_intent_and_policy`；OMS 增加 `execute_command`（**flag 后**）；保留 `execute_intent`。生成条件见 R-P1-1。

**状态机：** M1 不做（R-P3-1）。

---

### 1.5 Outcome 合同

| | |
|--|--|
| **目标职责** | 一级结果：PnL + 预测准确度 + Alpha 质量 + 风控决策质量 + 执行质量 + 市场状态 |
| **现状最近类型** | `sigforge.layer7_evolution.schema.TradeOutcome`（及 `Evaluation`） |
| **现状位置** | `src/sigforge/layer7_evolution/schema.py` |
| **现状生产者** | Evolution / fill-ingest / evaluation 路径 |
| **现状消费者** | `EvaluationLedger`、alpha 报告 |

**字段映射：**

| 目标 `Outcome` | 现状 `TradeOutcome` | M1 |
|----------------|---------------------|-----|
| PnL | `pnl_usdt`、`pnl_pct` | 映射 |
| Market Regime | `regime` | 映射 |
| success / message | `success`、`message` | 映射 |
| Prediction Accuracy | *缺失* | 可选；默认 `None` |
| Alpha Quality | *缺失* | 可选 |
| Risk Decision Quality | *缺失* | 可选 |
| Execution Quality | *缺失* | 可选 |
| 引用（intent/order/prediction） | 主要为 `trace_id` | 扩展可选引用 |

**paper 最低写入（R-P2-1）：** `success` 或 `pnl_*` 之一 + `correlation_id` 或 `intent_id` 之一；`market_regime` 允许 `""` 但字段必须存在。

**M1 立场：** 以 `contracts/outcome.py` 为规范；桥接 `TradeOutcome` ↔ `Outcome`，L7 可暂时继续写旧类型。

**状态机：** M1 不做（R-P3-1）。

---

## 2. 配套合同（用户未点名，但 M1 需要）

| 合同 | 为何 M1 需要 | 现状 | M1 范围 |
|------|--------------|------|---------|
| `ResearchEvidence` | 脊柱上位于 Prediction 之前 | `layer3_research.schema.Research` | 类型 + Adapter |
| `AlphaAssessment` | Prediction 与 Signal 之间 | 缺失（L7 alpha gate ≠ 评估合同） | **仅类型 + 债务标签**（R-P1-2） |
| `SignalBundle` | Alpha 与 Intent 之间 | `StoredSignal` / bridge 行 ≠ Bundle | **仅类型 + 债务标签**（R-P1-2） |
| `IntentSource` / `AiOutputLevel` | Builder 与 AI 分级治理 | 缺失 | 类型；Builder 预留 `ai_output_level`（R-P3-1） |
| `PortfolioSizingResult` / `RiskVerdict` | 嵌在 PolicyVerdict 内 | 部分等价于 RiskCheckResult / sizing | 类型 + Adapter |
| Decision Ledger 条目类型 | 链路持久化 | 缺失（存储分散） | v0 = 决策-执行段最小投影（R-P2-3） |

应与五个焦点合同一并设计，避免 Adapter 受阻。**禁止**用 Prediction 直接充当 SignalBundle 或 TradeIntent（R-P1-2）。

---

## 3. 文件影响矩阵

### 3.1 需要**新增**的文件（M1 实现波次）

| 路径 | 用途 |
|------|------|
| `src/sigforge/contracts/prediction.py` | `Prediction` |
| `src/sigforge/contracts/policy.py` | `PolicyVerdict`、`RiskVerdict`、`PortfolioSizingResult` |
| `src/sigforge/contracts/order_command.py` | `OrderCommand` |
| `src/sigforge/contracts/outcome.py` | `Outcome` |
| `src/sigforge/contracts/research.py` | `ResearchEvidence` |
| `src/sigforge/contracts/alpha.py` | `AlphaAssessment` |
| `src/sigforge/contracts/signal.py` | `SignalBundle` |
| `src/sigforge/contracts/intent_source.py` | `IntentSource` |
| `src/sigforge/contracts/ai_output.py` | `AiOutputLevel` |
| `src/sigforge/contracts/adapters/forecast_to_prediction.py` | Forecast → Prediction |
| `src/sigforge/contracts/adapters/research_to_evidence.py` | Research → ResearchEvidence |
| `src/sigforge/contracts/adapters/risk_to_verdict.py` | RiskCheckResult → RiskVerdict |
| `src/sigforge/contracts/adapters/policy_partial.py` | 真实 Risk/Approval → `PolicyVerdictPartial`（R-P1-1） |
| `src/sigforge/contracts/adapters/trade_outcome_to_outcome.py` | TradeOutcome → Outcome |
| `src/sigforge/layer4_decision/intent_builder.py` | 强制 Builder |
| `src/sigforge/layer5_execution/order_command_factory.py` | Intent+Policy → OrderCommand |
| `src/sigforge/persistence/decision_ledger.py` | Ledger v0 |
| `tests/test_contracts_spine.py` | 合同单测 |
| `tests/test_contract_adapters.py` | Adapter 测试 |
| `tests/test_policy_partial_invariants.py` | Partial 禁止空 stub 放行（R-P1-1） |
| `tests/test_intent_builder.py` | Builder 测试 |
| `tests/test_order_command_path.py` | flag 路径测试 |
| `tests/test_decision_ledger.py` | Ledger 测试 |
| `tests/test_outcome_contract.py` | Outcome schema 测试 |

### 3.2 需要**Adapter**的文件（映射为主，行为改动最小）

| 文件 | Adapter 角色 |
|------|----------------|
| `layer2_forecast/schema.py` | 继续作为源模型；边界调用 `to_prediction` |
| `layer3_research/schema.py` | 源模型；`to_research_evidence` |
| `contracts/execution.py` | `RiskCheckResult` 作为 → `RiskVerdict` 的输入 |
| `layer7_evolution/schema.py` | `TradeOutcome` ↔ `Outcome` |
| `layer4_decision/agents/supervisor.py` | 委托 Builder（兼容包装） |
| `layer5_execution/oms.py` | `execute_intent` → 可选 `execute_command` |
| `layer5_execution/pipeline.py` | flag 打开时：真实 Risk/Approval → `PolicyVerdictPartial` → OrderCommand（R-P1-1） |
| `persistence/signal_store.py` | 未来映射 SignalBundle（M1 可先薄 stub） |
| `application/decision_pipeline.py`（或 AnalyzeService） | 可选：为 Ledger 挂上 Prediction 适配结果 |

### 3.3 需要**保持兼容**的文件（M1 不破坏对外形状）

| 文件 | 兼容规则 |
|------|----------|
| `contracts/intent.py` | 必填字段不变；仅允许新增可选字段 |
| `contracts/execution.py` | 保留 `RiskCheckResult`、`OrderResult`、`PendingApproval` |
| `contracts/position.py` | M1 不改 |
| `layer2_forecast/schema.py` 的 `Forecast` | 仍由 ForecastEngine 产出 |
| `layer3_research/schema.py` 的 `Research` | 仍由 ResearchEngine 产出 |
| `layer7_evolution/schema.py` 的 `TradeOutcome` | 现有 ledger 路径仍可写入 |
| `layer5_execution/oms.py` 的 `execute_intent` | 仍为默认入口 |
| `layer4_decision/schema.py` 的 `TradeDecision` | 仍为合议输出 |
| CLI / API 响应形状 | M1 不删除破坏性 JSON 字段 |
| EventType `TRADE_INTENT` 载荷 | 继续可用；新类型只做增量 |

**默认 flag：** `use_order_command=false`；Ledger 仅追加写入。

### 3.4 **未来需要迁移**的文件（M1 类型落地之后）

| 文件 / 区域 | 迁移时机 | 迁移意图 |
|-------------|----------|----------|
| `layer2_forecast/engine.py` | M1 末期 / M2 | 边界产出 Prediction（或双返回） |
| `layer3_research/engine.py` | M1 末期 / M2 | 边界产出 ResearchEvidence |
| `layer4_decision/orchestrator.py` | M2–M5 | 消费 Prediction/SignalBundle；AI 输出分级 |
| `layer5_execution/pipeline.py` | **M3** | 真实 PolicyVerdict 序 Pre→Size→Post→Approval |
| `layer5_execution/oms.py` | M3 | 以 OrderCommand 为入口；弃用 execute_intent |
| `layer5_execution/bridge/*` | M3 | Command/Fill → OMS 真相 |
| `layer7_evolution/*` | M1 桥接 → M5 | 原生 Outcome 多维质量 + EvolutionUpdate |
| `application/factory.py` | M2–M5 | Orchestrator 瘦身；接 Ledger 投影 |
| `workflow/nodes/*` | M3 + ADR-0009 | 与脊柱 parity 或隔离 |
| `layer7_evolution/alpha/*` | M3 | Assessment 引擎与 ops gate 分离 |
| 物理 `engines/*` 目录 | M3–M5 可选 | 合同稳定后再做目录双叙事落地 |

---

## 4. 建议的 M1 类型草图（设计级）

> 供实现者对齐；精确校验器在开始编码时用测试锁定。

### Prediction

```text
Prediction:
  prediction_id, symbol, horizon, asof
  direction: LONG|SHORT|NEUTRAL
  probability: float | None
  confidence: float
  expected_return: float
  model_outputs: list[ModelOutput]
  model_health: dict[str, str]
  snapshot_ref: str | None
  extensions: dict  # 可携带 forecast_price、term_structure 等
```

### TradeIntent（兼容增强）

```text
TradeIntent:  # 现有字段不变；size_pct_equity = 建议仓位（R-P1-3）
  + intent_source: IntentSource | None
  + correlation_id: str | None
  + prediction_ref: str | None   # 主路径尽力填充（R-P1-2）
  + signal_ref: str | None
# Builder 预留 ai_output_level（R-P3-1）；状态机 M1 不做
```

### PolicyVerdict / PolicyVerdictPartial

```text
RiskVerdict: stage PRE|POST, passed, reason_codes[], details, constraints?
PortfolioSizingResult: target_size / notional / leverage_cap / method
PolicyVerdictPartial:  # M1 flag 路径；禁止空 allowed=true
  partial_id, intent_id
  risk_pre, approval_status
  allowed: bool  # 须追溯到真实 RiskCheckResult + Approval
PolicyVerdict:  # 完整形态；M3 填满
  verdict_id, intent_id
  risk_pre, sizing?, risk_post?, approval_status
  allowed: bool
# 状态机：M1 不做（R-P3-1）
```

### OrderCommand

```text
OrderCommand:
  command_id, intent_id, policy_verdict_ref
  symbol, intent_type / side
  entry (order_type, price)
  requested_size_pct          # 来自 Intent 建议仓位
  authorized_quantity | authorized_size_pct  # Policy 后授权；M1 可≈requested
  exit, leverage, margin_mode, valid_until
  correlation_id
# 状态机：M1 不做（R-P3-1）
```

### Outcome

```text
Outcome:
  outcome_id, correlation_id, intent_id?, order_id?
  pnl_usdt, pnl_pct, success, message
  market_regime
  prediction_accuracy: float | None
  alpha_quality: float | None
  risk_decision_quality: float | None
  execution_quality: float | None
```

---

## 5. 兼容策略

```
层内类型（Forecast、Research、TradeOutcome、TradeDecision）
        │
        ▼ 适配器（纯函数）
脊柱合同（Prediction、ResearchEvidence、Outcome、…）
        │
        ▼ 可选双写 / flag
消费者（Ledger、Pipeline、OMS）
```

| 模式 | 行为 |
|------|------|
| M1 默认 | 仍产出层内类型；Adapter 可用；Ledger 可存合同快照 |
| M1 flag | paper 走 OrderCommand 路径 |
| M3+ | Policy 序落地；OMS 优先 OrderCommand |
| 更后期 | 引擎原生产出脊柱合同 |

---

## 6. M1 合同专项风险

| 风险 | 缓解 |
|------|------|
| Forecast / Prediction 双真理 | 单一 Adapter 模块；禁止手写两套映射 |
| 破坏 TradeIntent 调用方 | 仅增量字段 |
| M3 前 Partial 被当成完整 Policy | 类型命名 `PolicyVerdictPartial` + R-P1-1 不变量测试；禁止空 stub 放行 |
| Outcome 可选字段长期为空 | Gap 看板跟踪，M5 填实 |
| 范围滑向 M3 Policy 接线 | 冻结范围：类型 + Adapter + flag |

---

## 7. M1 编码验收标准（对齐 Review / Implementation Plan）

与 `M1_Contract_Implementation_Plan.md` §5 一致；Review 强制约束须有测试锁定：

- [ ] R-P1-1…R-P1-3 有测试（Partial 禁止空放行；Prediction≠Signal/Intent；requested vs authorized 分离）  
- [ ] 五个焦点合同（及配套）存在于 `contracts/`，并有测试  
- [ ] Adapter：Forecast→Prediction（含 direction_prob 缺失降级 R-P2-2）、Research→Evidence、TradeOutcome→Outcome、RiskCheck→RiskVerdict、`policy_partial`  
- [ ] TradeIntentBuilder + IntentSource；Supervisor 委托；Builder 预留 `ai_output_level`（R-P3-1）  
- [ ] OrderCommand factory + flag 路径（默认 false）；`execute_intent` 仍为默认；authorized 字段语义独立  
- [ ] Decision Ledger v0 = 决策-执行段最小投影（R-P2-3）；paper 可串联 Intent→Partial→OrderResult/Outcome  
- [ ] Outcome paper 最低写入（R-P2-1）有测试  
- [ ] `analyze` / `trade --paper` 默认路径无明显回归  
- [ ] 无新增 AI→Broker 边；不删除 layer  
- [ ] **未**宣称 Policy 完整序或 Quant OS 运行时闭环完成  

---

## 8. 追溯关系

| 设计项 | ADR / 文档 |
|--------|------------|
| 脊柱 | ADR-0202（**Accepted**），Target §1.3 |
| AI / Builder | ADR-0205（**Accepted**），Target §6 |
| OMS / OrderCommand | ADR-0206（**Accepted**），Target §3.9 |
| 评审约束 | `M1_Contract_Review.md` → §0.1；`M1_Contract_Implementation_Plan.md` §0 |
| 工作包 | `M1_Contract_Implementation_Plan.md` WP0–WP7 |
| 差距 | `SigForge_Gap_Analysis.md` P0-01/05/07/08，P1-01…04 |
| 冻结基线 | `Architecture_Baseline.md` |

---

## 9. 结论

| 合同 | 与现状对应 | M1 设计动作 |
|------|------------|-------------|
| **Prediction** | ≈ `Forecast` | 新建合同 + Adapter；保留 Forecast |
| **TradeIntent** | **已存在**于 `contracts/intent.py` | 兼容扩展 + 抽出 Builder |
| **PolicyVerdict** | 碎片（`RiskCheckResult`、Approval、gates） | `PolicyVerdictPartial` + 完整类型；M3 接线 |
| **OrderCommand** | **缺失**（Intent→OMS） | 新建合同 + factory；requested/authorized 分离 |
| **Outcome** | ≈ `TradeOutcome`（偏 PnL） | 新建多维质量合同 + 桥接 + 最低写入 |

**M1 合同设计已对齐 Review 约束（WP0）。编码由 `M1_Contract_Implementation_Plan.md` 驱动。**
