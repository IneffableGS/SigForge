# M1 合同层实现计划（M1 Contract Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按工作包逐个实现。步骤使用 `- [ ]` 跟踪。  
> **前提:** `M1_Contract_Review.md` 裁决为 **有条件通过**；编码前须落实本文「评审强制约束」。  
> **本文性质:** 实现计划（文件级）；**当前会话不修改业务代码**。

**Goal:** 在不大爆炸重写 `layer*` 的前提下，落地 Quant OS 合同脊柱类型、Adapter、TradeIntent Builder、Decision Ledger v0，以及 **默认关闭** 的 OrderCommand 双路径，并满足 Review 的 P1 不变量。

**Architecture:** 层内类型（Forecast/Research/TradeOutcome）经纯函数 Adapter 映射为 `contracts/*` 脊柱合同；Builder 统一多源 Intent；Policy 完整序仍属 M3——M1 仅允许基于**真实** Risk/Approval 结果合成 `PolicyVerdictPartial`，禁止空 stub 放行；Intent 仓位为建议，OrderCommand 区分 requested vs authorized。

**Tech Stack:** Python 3.11+、Pydantic v2、现有 pytest、SQLite（Ledger v0）、feature flag（settings/yaml）。

## Global Constraints

- 小步演进；单 PR 不横跨无关核心模块（`development.mdc`）。
- 不删除 `layer0`–`layer7`；不强制 `engines/*` 搬迁。
- `use_order_command` **默认 false**；禁止默认对 live 开启。
- 不扩大 `workflow/bridge_paper` 权限；不新增 AI→Broker 边。
- TradeIntent 必填字段与 `IntentType` / `size_pct_equity` 上下限：M1 不改（除非另开 ADR）。
- 完成定义：代码 + 测试通过 + 架构一致 + 无明显回归 + 文档/看板更新。
- 权威：Accepted ADR-0202/0205/0206 > Target > `M1_Contract_Design.md` + 本计划（含 Review 约束）。

---

## 0. 评审强制约束（编码前写入设计/本计划，实现时必须遵守）

来自 `M1_Contract_Review.md`，升级为硬规则：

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

## 1. 文件级修改计划

### 1.1 新增文件

| 文件 | 职责 |
|------|------|
| `src/sigforge/contracts/prediction.py` | `Prediction`、`ModelOutput`、`PredictionDirection` |
| `src/sigforge/contracts/research.py` | `ResearchEvidence` |
| `src/sigforge/contracts/alpha.py` | `AlphaAssessment`（未接线债务） |
| `src/sigforge/contracts/signal.py` | `SignalBundle`（未接线债务） |
| `src/sigforge/contracts/policy.py` | `RiskVerdict`、`PortfolioSizingResult`、`PolicyVerdictPartial`、完整 `PolicyVerdict`（后者可先定义、M3 填满） |
| `src/sigforge/contracts/order_command.py` | `OrderCommand`（含 requested/authorized 尺寸字段） |
| `src/sigforge/contracts/outcome.py` | `Outcome` 多维质量字段 |
| `src/sigforge/contracts/intent_source.py` | `IntentSource` |
| `src/sigforge/contracts/ai_output.py` | `AiOutputLevel` |
| `src/sigforge/contracts/adapters/__init__.py` | 导出 |
| `src/sigforge/contracts/adapters/forecast_to_prediction.py` | `to_prediction` + 降级策略 |
| `src/sigforge/contracts/adapters/research_to_evidence.py` | `to_research_evidence` |
| `src/sigforge/contracts/adapters/risk_to_verdict.py` | `to_risk_verdict` |
| `src/sigforge/contracts/adapters/policy_partial.py` | 自真实 Risk/Approval 合成 `PolicyVerdictPartial`（禁止空放行） |
| `src/sigforge/contracts/adapters/trade_outcome_to_outcome.py` | `to_outcome` / `from_outcome` |
| `src/sigforge/layer4_decision/intent_builder.py` | `TradeIntentBuilder` |
| `src/sigforge/layer5_execution/order_command_factory.py` | Intent + PartialVerdict → OrderCommand |
| `src/sigforge/persistence/decision_ledger.py` | Ledger v0 append/get_chain |
| `tests/test_contracts_spine.py` | 合同构造与不变量 |
| `tests/test_contract_adapters.py` | Adapter 与降级 |
| `tests/test_intent_builder.py` | Builder / IntentSource |
| `tests/test_policy_partial_invariants.py` | **空 stub 不得放行** |
| `tests/test_order_command_path.py` | flag 路径 + sizing 字段分离 |
| `tests/test_decision_ledger.py` | Ledger v0 |
| `tests/test_outcome_contract.py` | Outcome 最低写入 |

### 1.2 修改文件（最小触点）

| 文件 | 修改内容 |
|------|----------|
| `src/sigforge/contracts/__init__.py` | 导出新合同 |
| `src/sigforge/contracts/intent.py` | **仅增量**可选：`intent_source`、`correlation_id`、`prediction_ref`、`signal_ref` |
| `src/sigforge/layer4_decision/agents/supervisor.py` | `to_trade_intent` 委托 Builder；保留 validate |
| `src/sigforge/layer5_execution/oms.py` | 新增 `execute_command`；`execute_intent` 保持默认 |
| `src/sigforge/layer5_execution/pipeline.py` | flag 打开时：用真实 risk/approval → `PolicyVerdictPartial` → OrderCommand → OMS；默认旧路径 |
| `src/sigforge/core/config/settings.py`（及/或 `config/sigforge.yaml`） | `use_order_command: bool = false` |
| `src/sigforge/application/factory.py` 或 `trade_service.py` / decision_pipeline | paper：Ledger 追加 Intent/Prediction/Outcome 引用；**不改成交算法** |
| `docs/architecture/M1_Contract_Design.md` | 同步 Review 约束（若尚未改） |
| `docs/architecture/migration-board.md` | M1 进行中 / Gap 状态 |

### 1.3 明确不改（M1）

| 文件/区域 | 原因 |
|-----------|------|
| `layer2_forecast/engine.py` 核心算法 | 仅边界可选调用 adapter |
| `layer3_research` 插件逻辑 | 同上 |
| `layer5_execution/risk/engine.py` 公式 | M3 再拆 |
| `layer5_execution/bridge/*` 真相模型 | M3 |
| `workflow/nodes/bridge_paper.py` | 不扩大能力 |
| 删除任何 `layer*` | 禁止 |

---

## 2. 迁移步骤（工作包顺序）

### WP0 — 设计文档对齐（无业务逻辑）

- [x] 将 R-P1-1…R-P3-1 写回 `M1_Contract_Design.md`（或本计划附录已足够则勾选确认）  
- [x] 更新 `migration-board.md`：M1 = IN PROGRESS  
- [x] 确认 ADR-0202/0205/0206 仍为 Accepted  

**退出标准:** Review P1 约束可在仓库文档中引用。

---

### WP1 — 脊柱合同类型（无接线）

**依赖:** WP0  

- [x] 新增 §1.1 所列 `contracts/*.py`（含 `PolicyVerdictPartial`、OrderCommand 双尺寸字段、Outcome 多维可选 + 状态机注释）  
- [x] 更新 `contracts/__init__.py`  
- [x] `tests/test_contracts_spine.py`：TDD  
  - Prediction 无 BUY/SELL 动作枚举  
  - OrderCommand 同时具备 requested/authorized 字段  
  - PolicyVerdictPartial 无法在无 risk 证据时构造为 allowed  

**退出标准:** `pytest tests/test_contracts_spine.py -v` PASS  

**回滚:** 删除新文件，恢复 `__init__.py`

---

### WP2 — Adapters

**依赖:** WP1  

- [x] 实现 `forecast_to_prediction`（含 direction_prob 缺失降级）  
- [x] 实现 `research_to_evidence`、`risk_to_verdict`、`trade_outcome_to_outcome`、`policy_partial`  
- [x] `tests/test_contract_adapters.py` + `tests/test_policy_partial_invariants.py`  

**不变量测试（必须）:**

```text
test_policy_partial_rejects_empty_stub_allow
test_policy_partial_requires_risk_pass_for_allowed
test_to_prediction_none_prob_does_not_keep_full_confidence
```

**退出标准:** Adapter 测试 PASS  

**回滚:** 删除 `contracts/adapters/`

---

### WP3 — TradeIntent 增量字段 + Builder

**依赖:** WP1  

- [x] `intent.py` 增加可选字段（不改必填）  
- [x] 实现 `TradeIntentBuilder.build(source, decision|payload, *, prediction_ref=None, ai_output_level=None, ...)`  
- [x] Supervisor 委托 Builder；行为与旧 `to_trade_intent` 黄金样例对齐  
- [x] `tests/test_intent_builder.py` + 现有 intent 相关测试  

**退出标准:** Builder 测试 PASS；analyze 相关回归抽样 PASS  

**回滚:** Supervisor 恢复内联映射；去掉可选字段（若已发布则保留可选字段为 None）

---

### WP4 — Decision Ledger v0

**依赖:** WP1；建议 WP2/WP3 后接入写入  

- [x] 实现 SQLite/`decision_ledger` 表：`append` / `get_chain`  
- [x] paper 路径追加阶段：`PREDICTION`（若有 Forecast）、`TRADE_INTENT`、`ORDER_RESULT`/`OUTCOME`（若有）  
- [x] 文档注释：范围 = 决策-执行段最小投影  
- [x] `tests/test_decision_ledger.py`  

**退出标准:** 可按 correlation/trace 取回至少 Intent 段  

**回滚:** 停止写入；表可保留

---

### WP5 — OrderCommand 双路径（flag）

**依赖:** WP2、WP3  

- [x] settings：`use_order_command: false`  
- [x] `order_command_factory`：填充 requested vs authorized  
- [x] `PolicyVerdictPartial` 仅从真实 risk/approval 构建  
- [x] `oms.execute_command`；pipeline flag 分支  
- [x] **禁止** live 默认开启；测试仅 paper/fake exchange  
- [x] `tests/test_order_command_path.py`  

**退出标准:** flag=false 行为与基线一致；flag=true paper 单测 PASS；空 stub 放行测试失败（即拒绝）  

**回滚:** `use_order_command=false`（配置级即时回滚）

---

### WP6 — Outcome 桥接与最低写入

**依赖:** WP2、WP4  

- [x] paper/评价路径经 `to_outcome` 满足最低字段  
- [x] `tests/test_outcome_contract.py`  
- [x] L7 仍可写 `TradeOutcome`（双写或桥接）  

**退出标准:** 最低写入测试 PASS  

**回滚:** 停止 Outcome 写入，保留 TradeOutcome

---

### WP7 — 文档与看板收尾

- [x] 更新 Gap：P0-01/05/07/08、P1-01…04 合同层状态  
- [x] `migration-board.md`：M1 Exit 检查  
- [ ] 可选：补 `tests/architecture/` 导入守卫（allowlist `layer2_factor→layer5` 债务）— 非阻断  

**退出标准:** M1 Exit 清单全部勾选（见 §5）

---

## 3. 测试方案

### 3.1 层级

| 层级 | 内容 | 命令示例 |
|------|------|----------|
| 单元 | 合同构造、Adapter、Builder、Partial 不变量 | `pytest tests/test_contracts_spine.py tests/test_contract_adapters.py tests/test_policy_partial_invariants.py tests/test_intent_builder.py -v` |
| 路径 | OrderCommand flag / Ledger / Outcome | `pytest tests/test_order_command_path.py tests/test_decision_ledger.py tests/test_outcome_contract.py -v` |
| 回归 | 默认路径不破 | `pytest tests/test_contracts_intent.py tests/test_analyze_service.py tests/test_approval.py -q` |
| 架构（可选） | AI 不 import exchange order API | 新建 `tests/architecture/test_no_ai_broker_import.py` |

### 3.2 关键不变量用例（必须实现）

| 用例 | 期望 |
|------|------|
| `test_prediction_has_no_order_action_enum` | PASS |
| `test_order_command_has_requested_and_authorized_size` | PASS |
| `test_policy_partial_rejects_empty_stub_allow` | PASS（构造失败或 allowed=false） |
| `test_order_command_requires_real_risk_pass` | PASS |
| `test_to_prediction_none_prob_reduces_confidence` | PASS |
| `test_execute_intent_still_default_when_flag_false` | PASS |
| `test_ledger_v0_chain_contains_intent` | PASS |
| `test_outcome_min_fields_on_paper_bridge` | PASS |

### 3.3 非目标测试（M1 不做）

- 完整 Pre→Size→Post 序（M3）  
- Event Schema Registry / DLQ（M2）  
- Plugin Host（M4）  
- Agent Runtime L0–L3 强制（M5）  
- Workflow live OrderCommand（禁止）

---

## 4. 回滚方案

### 4.1 分级回滚

| 级别 | 触发 | 动作 | 数据影响 |
|------|------|------|----------|
| L0 配置 | flag 路径异常 | `use_order_command=false` | 无 |
| L1 写入 | Ledger/Outcome 异常 | 关闭 append 开关 | 表可留 |
| L2 代码 | Builder 回归 | Supervisor 回退内联 `to_trade_intent` | 无 |
| L3 切片 | 合同层整体失败 | `git revert` 对应 WP commit | 新表停写 |
| L4 核按钮 | 多 WP 污染 | 回退至 M0 Exit 文档标签对应提交 | 评估 DB |

### 4.2 每 WP 提交纪律

- 一 WP 一逻辑提交（或一 PR）  
- 提交信息前缀建议：`feat(m1-contracts): …`  
- 禁止与 M3 Policy 重排、bridge 真相改写同 PR  

### 4.3 兼容承诺

- 默认配置下对外行为 ≈ M1 之前（除可选字段为 null、Ledger 额外写入）  
- CLI/API 不删除字段  

---

## 5. M1 Exit 验收标准

- [x] Review 强制约束 R-P1-1…R-P1-3 有测试锁定  
- [x] 五焦点合同 + 配套类型存在于 `contracts/`  
- [x] Adapters 含 Prediction 降级与 Partial 不变量  
- [x] TradeIntentBuilder + IntentSource；Supervisor 委托  
- [x] Ledger v0 可查决策-执行段；范围已文档化  
- [x] OrderCommand 路径 flag 默认 false；paper 可测；无空 stub 放行  
- [x] Outcome 最低写入义务有测试  
- [x] `analyze` / `trade --paper` 默认路径无明显回归  
- [x] 无 layer 删除；无 AI→Broker 新边  
- [x] Gap / migration-board 已更新  
- [x] **未**宣称 Policy 完整序或 Quant OS 运行时闭环完成  

---

## 6. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 双真理 Forecast/Prediction | 唯一 Adapter；禁止手写映射 |
| Partial 被当成完整 Policy | 类型命名 + 不变量测试 |
| sizing 语义固化错误 | requested/authorized 分离 |
| factory.py 顺手大改 | WP 禁止无关重构 |
| flag 误开 live | 默认 false；代码/配置双检 |

---

## 7. 依赖与后续阶段

```text
WP0 文档 → WP1 类型 → WP2 Adapter → WP3 Builder
                              ↘ WP4 Ledger
                WP2+WP3 → WP5 OrderCommand flag → WP6 Outcome → WP7 收尾
```

- **M2** 可消费合同事件化（Envelope/目录）  
- **M3** 将 `PolicyVerdictPartial` 升级为完整序 + Portfolio Engine  
- **M5** 强制 `AiOutputLevel`  

---

## 8. 执行交接

计划路径：

`docs/implementation/M1_Contract_Implementation_Plan.md`

**当前状态:** M1 WP0–WP7 已在 `feat/m1-contracts` 落地；默认运行时路径未变（`use_order_command=false`）。
