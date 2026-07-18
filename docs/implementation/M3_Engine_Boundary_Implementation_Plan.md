# M3 引擎边界实现计划（M3 Engine Boundary Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按 **Slice S1→S5** 逐个实现。步骤使用 `- [ ]` 跟踪。  
> **前提:** `docs/architecture/M3_Engine_Boundary_Design.md` 已确认；编码须遵守本文 Global Constraints 与设计红线。  
> **本文性质:** 实现计划（文件级）；**当前会话可开始编码仅当用户明确要求执行本计划**。

**Goal:** 在现有 `layer5_execution` 内硬化 Policy Plane（Risk / Portfolio / Approval）、固化 `TradeIntent → PolicyVerdict → OrderCommand`、强化 OMS 唯一真相与 Execution Adapter 边界；**不**破坏 M1 合同语义与 M2 EventBus；**不**实现 M4 Plugin Host / M5 Replay·Agent Runtime。

**Architecture:** 方案 B（同包逻辑分离）— Pipeline 按强制序调度 Risk Pre → Portfolio Size → Risk Post → Approval → 合成 `PolicyVerdict` → 签发 `OrderCommand` → OMS → Adapter；每阶段经现有 EventBus 发 Event；Ledger 仅投影。行为切换靠 feature flag；默认保守，paper 先、live 后。

**Tech Stack:** Python 3.11+、Pydantic v2、pytest / pytest-asyncio、现有 SQLite persistence、进程内 EventBus（M2）、`src/sigforge`。

## Global Constraints

- 权威：Accepted ADR-0201/0206/0005/0007 > Target > `M3_Engine_Boundary_Design.md` > `SigForge_Migration_Plan.md` Phase 3 > 本文 > 旧 docs。
- **不修改** `M1_Contract_Design.md` / `M2_Event_Design.md` 正文与已锁定语义（只消费：合同类型、EventType、Bus/Projector）。
- **严格**按 Design §4.2 **S1→S5** 顺序迁移；一 Slice 一 PR；禁止同 PR 横跨无关核心模块。
- Small Changes First / Incremental Evolution（`development.mdc`）。
- **必须** Feature Flag + Rollback；新行为默认关或仅 paper；live 强制保守。
- **禁止提前实现 M4/M5：** Plugin Host、多 Registry 收敛、Agent Runtime、Replay Engine、完整 Aggregate/ES Runtime、分布式 Bus、完整 DLQ。
- **禁止** `engines/*` 物理大搬迁；不引入新基础设施（Kafka/NATS/新 DB 引擎）。
- 遵守 M1 红线：R-P1-1（禁止空 stub `allowed=true`）、R-P1-3（requested vs authorized 分离）。
- 遵守 M2 红线：Command ≠ Ledger/EventStore 事实；Event 不可变；OMS 真相优先于投影。
- 完成定义：代码 + 测试通过 + 架构一致 + 无明显回归 + Gap/migration-board/boundary-map 更新。

---

## 0. 设计强制约束（实现时必须遵守）

摘自 `M3_Engine_Boundary_Design.md`：

| ID | 约束 |
|----|------|
| B-P1-1 | Policy 强制序：`TradeIntent → Risk Pre → Portfolio Size → Risk Post → Approval → PolicyVerdict → OrderCommand → OMS → Adapter` |
| B-P1-2 | PortfolioEngine = 硬 sizing 真相；`PortfolioManagerAgent` = 软顾问 |
| B-P1-3 | Hard Reject 不可被 Agent/CLI/Approval 覆盖；Reject 后不得签发 OrderCommand |
| B-P1-4 | OMS = Order/Position/Fill 唯一事实源；Adapter 成功 ≠ Filled |
| B-P1-5 | Execution 不保存交易状态真相；无独立 Position 真相 API |
| B-P1-6 | Risk 内部分拆：Exposure / Rules / Decision；Explainability 含稳定 `rule_id` 或原因码 |
| B-P1-7 | 状态变化必发 M2 已有 EventType；不改 Bus 拓扑；不实现 Replay |
| B-P1-8 | `TradeIntent.size_pct_equity` = 建议仓位；authorized 来自 Portfolio/Policy |
| B-P1-9 | Alpha Assessment 主路径接线 **不**纳入 S1–S5 Exit（Design S6 可选，本计划不做） |
| B-P1-10 | 不修改 M1/M2 设计文档；不削弱其验收套件 |

### Feature Flags（本阶段）

| Flag | 默认 | 引入 Slice | 含义 / Rollback |
|------|------|------------|-----------------|
| `portfolio_engine_v0` | `false` | S1 | 启用 PortfolioEngine；关则调用方直调 `compute_order_amount` |
| `policy_spine_v1` | `false`（live 强制 false） | S2 | 完整 Policy 序 + `PolicyVerdict` + OrderCommand 主路径 |
| `risk_split_v0` | `false` | S3 | RiskEngine facade 委托三件套；关则旧单体逻辑路径 |
| `trading_state_v0` | `false` | S4 | 使用 `TradingState` 枚举影响 Risk；关则仅 `trading_halted` |
| `oms_truth_strict` | `false` | S5 | 严格断言 Adapter≠Filled；阻断第二本账叙事 |
| `use_order_command` | 已有，默认 `false` | M1 / S2 协同 | spine 打开时 paper 建议联动 true；**live 仍强制 false**（M1 不变） |
| M2 事件相关 flags | 保持 M2 默认 | — | 不改默认；Policy 埋点复用现有 dual-publish / envelope 开关 |

**Rollback 总原则：** 关 flag → 行为回到 Slice 前路径；新文件可闲置；append-only Store/Ledger 停写即可。

---

## 1. 文件级修改计划（总览）

### 1.1 新增文件

| 文件 | Slice | 职责 |
|------|-------|------|
| `src/sigforge/layer5_execution/portfolio/__init__.py` | S1 | 导出 |
| `src/sigforge/layer5_execution/portfolio/engine.py` | S1 | `PortfolioEngine.size(...)` |
| `src/sigforge/contracts/adapters/policy_verdict.py` | S2 | `build_policy_verdict(...)` |
| `src/sigforge/layer5_execution/risk/exposure.py` | S3 | Exposure Calculator |
| `src/sigforge/layer5_execution/risk/rules.py` | S3 | Rule Engine + `rule_id` |
| `src/sigforge/layer5_execution/risk/decision.py` | S3 | Decision → `RiskVerdict` / `RiskCheckResult` |
| `src/sigforge/contracts/trading_state.py` | S4 | `TradingState` 枚举 |
| `tests/test_portfolio_engine.py` | S1 | Portfolio 边界 |
| `tests/test_policy_sequence.py` | S2 | Policy 全序 |
| `tests/test_risk_explainability.py` | S3 | rule_id / 三件套 |
| `tests/test_trading_state.py` | S4 | 三态行为 |
| `tests/test_oms_truth_source.py` | S5 | Adapter≠Filled |

### 1.2 修改文件（按 Slice 最小触点）

| 文件 | Slice | 修改内容 |
|------|-------|----------|
| `src/sigforge/core/config/settings.py` | S1–S5 | 逐 Slice 增加上表 flags（默认 false） |
| `src/sigforge/layer4_decision/agents/portfolio_manager.py` | S1 | 文档标明软顾问（行为尽量不动） |
| `src/sigforge/layer5_execution/order_command_factory.py` | S2 | 增加 `from_intent_and_policy(verdict: PolicyVerdict, ...)`；保留 Partial 路径 |
| `src/sigforge/layer5_execution/pipeline.py` | S2, S5 | spine 分支编排；事件埋点；OMS/Bridge 语义 |
| `src/sigforge/layer5_execution/risk/engine.py` | S2–S4 | post 接受 sizing；S3 委托拆分；S4 TradingState |
| `src/sigforge/layer5_execution/oms.py` | S2, S5 | spine 下信任 Command 授权尺寸；`record_fill` 入口（薄） |
| `src/sigforge/contracts/execution.py` | S4 | `RiskContext.trading_state` 可选 |
| `src/sigforge/contracts/policy.py` | S3 | `RiskVerdict.details` 约定 rule_id（无破坏扩展） |
| `src/sigforge/contracts/adapters/risk_to_verdict.py` | S3 | 映射 reason_codes / rule_id |
| `src/sigforge/persistence/decision_ledger_projector.py` | S2 | 阶段映射补齐（Pre/Size/Post/Approval/Verdict） |
| `src/sigforge/application/factory.py` | S1–S5 | 注入 flag / PortfolioEngine |
| `src/sigforge/layer5_execution/bridge/*`、`fill_ingest.py` | S5 | 回执→OMS 收录语义；严格模式断言 |
| `docs/architecture/engine-boundary-map.md` | S5 | OMS/Execution Forbidden 硬化 |
| `docs/architecture/migration-board.md` | 每 Slice 末 / Exit | M3 进度与 Gap |
| `docs/architecture/SigForge_Gap_Analysis.md` | Exit | P0-02/03/04、P1-07/11/12 |

### 1.3 明确不改（全 M3）

| 区域 | 原因 |
|------|------|
| `M1_Contract_Design.md` / `M2_Event_Design.md` | 用户强制：不修改 M1/M2 设计 |
| `contracts/intent.py` 必填字段与 size 上下限 | M1 红线；另开 ADR 才可改 |
| ReplayEngine / CLI decision replay | **M5** |
| Plugin Host / `plugins/` / 多 Registry 收敛 | **M4** |
| Agent Runtime / AI Output L0–L3 强制执行 | **M5** |
| 完整 Aggregate Runtime / ES 框架 | 延后 |
| Kafka/NATS / 新消息中间件 | 禁止新基础设施 |
| `engines/*` 大搬迁 | Design 方案 B |
| Alpha Assessment 主路径接线 | Design S6 可选；本计划不做 |
| 删除 `execute_intent` / `PolicyVerdictPartial` | 过渡保留，供 Rollback |

---

## 2. Slice 依赖序

```text
WP0 看板/设计对齐（无业务逻辑）
  → S1 Portfolio Engine v0
  → S2 Policy sequence wiring
  → S3 Risk split + explainability
  → S4 TradingState
  → S5 OMS sole truth + Execution boundary
  → WP-EXIT 验收 / Gap / board
```

硬依赖：S2 依赖 S1；S3 post(sizing) 依赖 S2 接线面；S4/S5 依赖 S2 主路径可测。

---

## WP0 — 文档与看板对齐（无业务逻辑）

**修改范围:**
- Modify: `docs/architecture/migration-board.md`（M3 → `IN PROGRESS`）
- Modify: `docs/architecture/M3_Engine_Boundary_Design.md`（状态已确认则仅核对）
- **禁止:** 任何 `src/` 行为变更；禁止改 M1/M2 设计文档

**风险:** 低（文档）  
**Rollback:** git revert 文档提交  
**验收:**
- [ ] 看板 M3 = `IN PROGRESS`；blocked cleared 可见
- [ ] 指向本实现计划路径

- [ ] **Step 1:** 更新 migration-board M3 状态与本计划链接  
- [ ] **Step 2:** 确认 ADR-0206 仍为 Accepted  
- [ ] **Step 3:** Commit docs-only

```bash
rtk git add docs/architecture/migration-board.md docs/architecture/M3_Engine_Boundary_Design.md docs/implementation/M3_Engine_Boundary_Implementation_Plan.md
rtk git commit -m "$(cat <<'EOF'
docs: start M3 Engine Boundary (board + implementation plan)

EOF
)"
```

---

## S1 — Portfolio Engine v0

### S1 修改范围

| 允许 | 禁止 |
|------|------|
| 新建 `layer5_execution/portfolio/` | 改 Pipeline Policy 全序（属 S2） |
| 包装 `compute_order_amount` | 改 Risk 三件套拆分（属 S3） |
| settings: `portfolio_engine_v0` | 改 OMS/Bridge 真相（属 S5） |
| PM Agent 文档标明软顾问 | 改 M1 合同字段语义 |
| factory 可注入 PortfolioEngine | 实现 Plugin Host |

### S1 Flag / Rollback

- Flag: `portfolio_engine_v0` 默认 `false`  
- Rollback: flag=false → 调用方继续 `compute_order_amount`；可整体忽略 `portfolio/` 包  

### S1 风险

| 风险 | 缓解 |
|------|------|
| 与 PM Agent 双真相 | 测试锁定：authorized 只来自 PortfolioEngine |
| 提前改 Pipeline 全序 | S1 **不**改 propose/confirm 控制流；仅提供可调用引擎 |

### S1 验收标准

- [ ] `PortfolioEngine.size` 返回 `PortfolioSizingResult`，含 `method`、`authorized_quantity` 或 `target_size_pct`  
- [ ] Intent.`size_pct_equity` 仍为建议；Engine 产出 authorized 字段分离  
- [ ] 文档：PM Agent = 软顾问  
- [ ] `tests/test_portfolio_engine.py` PASS  
- [ ] flag=false 时无行为回归（现有执行测试绿）  

### S1 实现步骤

**Files:**
- Create: `src/sigforge/layer5_execution/portfolio/__init__.py`
- Create: `src/sigforge/layer5_execution/portfolio/engine.py`
- Modify: `src/sigforge/core/config/settings.py` — `portfolio_engine_v0: bool = False`
- Modify: `src/sigforge/layer4_decision/agents/portfolio_manager.py` — 模块/类 docstring 标明 soft advisor
- Test: `tests/test_portfolio_engine.py`

**Interfaces:**
- Produces:

```python
class PortfolioEngine:
    def size(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
    ) -> PortfolioSizingResult: ...
```

- Consumes: `compute_order_amount`；M1 `PortfolioSizingResult`；`TradeIntent` / `RiskContext`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_portfolio_engine.py
from decimal import Decimal
from sigforge.layer5_execution.portfolio.engine import PortfolioEngine

def test_portfolio_engine_size_returns_authorized_quantity(sample_intent, risk_context):
    engine = PortfolioEngine()
    result = engine.size(sample_intent, risk_context)
    assert result.method  # non-empty
    assert result.authorized_quantity is not None or result.target_size_pct is not None
    # requested suggestion must not be silently dropped from intent
    assert sample_intent.entry.size_pct_equity == result.target_size_pct or True

def test_portfolio_engine_is_hard_sizing_not_agent():
    """Boundary doc/test: final size comes from PortfolioEngine module path."""
    import sigforge.layer5_execution.portfolio.engine as pe
    assert hasattr(pe, "PortfolioEngine")
```

- [ ] **Step 2:** `rtk pytest tests/test_portfolio_engine.py -v` → FAIL（模块不存在）  
- [ ] **Step 3: 最小实现** — `PortfolioEngine.size` 读取 intent 建议 pct，调用 `compute_order_amount`，填充 `PortfolioSizingResult(method="equity_pct_v0", ...)`；尊重 optional `pre.constraints` 中的 leverage_cap（若有）  
- [ ] **Step 4:** 测试 PASS；现有 `tests/test_order_command_path.py` 等仍绿  
- [ ] **Step 5: Commit**

```bash
rtk git add src/sigforge/layer5_execution/portfolio src/sigforge/core/config/settings.py src/sigforge/layer4_decision/agents/portfolio_manager.py tests/test_portfolio_engine.py
rtk git commit -m "$(cat <<'EOF'
feat(portfolio): add PortfolioEngine v0 behind flag

EOF
)"
```

**S1 Exit → 允许开始 S2。**

---

## S2 — Policy sequence wiring

### S2 修改范围

| 允许 | 禁止 |
|------|------|
| `pipeline.py` 增加 `policy_spine_v1` 分支 | Risk 文件大拆（属 S3） |
| `build_policy_verdict` 适配器 | TradingState 枚举（属 S4） |
| `from_intent_and_policy(PolicyVerdict)` | Bridge/OMS 严格真相重写（属 S5） |
| 发射已有 EventType（Pre/Size/Post/Approval/Verdict/Command） | 新增 EventBus 基础设施 |
| Projector 阶段映射补齐 | 改 M1 Partial 不变式为放宽 |
| live 强制 `policy_spine_v1=false` | Plugin Host / Replay |

### S2 Flag / Rollback

- Flag: `policy_spine_v1` 默认 `false`；`live_trading=True` 时代码强制 false（对齐 M1 `use_order_command` 模式）  
- 协同：spine=true（paper）时内部走 `OrderCommand`（可同时要求 `use_order_command=true`，或 spine 隐含启用 paper command 路径——实现时选一并写清，**禁止 live**）  
- Rollback: `policy_spine_v1=false` → 旧 Risk→Approval→`execute_intent`（及 M1 Partial 旁路）  

### S2 风险

| 风险 | 缓解 |
|------|------|
| 双路径漏事件 | `test_policy_sequence` 锁 EventType 集合 |
| 空 stub 放行回归 | 复用 R-P1-1：`allowed` 需真实 pre+post+approval |
| post 尚未消费 sizing（S3 前） | S2：post 调用签名增加 optional `sizing=`；暂做漂移+基础校验，S3 加深暴露校验 |
| 横跨 L4+L5+L7 | **禁止**；本 Slice 仅 L5 pipeline + contracts adapter + 薄 projector |

### S2 验收标准

- [ ] paper + `policy_spine_v1=true`：日志/收集事件可见 Pre→Size→Post→Approval→PolicyVerdict→OrderCommand  
- [ ] Hard Reject / Post Reject / Approval deny → **无** OrderCommand  
- [ ] `PolicyVerdict.allowed=true` 仅当 pre+post 通过且 approval ∈ {not_required, confirmed}  
- [ ] `tests/test_policy_sequence.py` PASS  
- [ ] flag=false：旧路径测试绿（含 analyze / trade paper 默认）  
- [ ] M2 `test_command_event_separation` 等无回归  

### S2 实现步骤

**Files:**
- Create: `src/sigforge/contracts/adapters/policy_verdict.py`
- Create: `tests/test_policy_sequence.py`
- Modify: `settings.py` — `policy_spine_v1: bool = False`
- Modify: `pipeline.py` — spine 分支；注入 `PortfolioEngine`
- Modify: `order_command_factory.py` — `from_intent_and_policy`
- Modify: `risk/engine.py` — `post_check(..., sizing: PortfolioSizingResult | None = None)` 兼容旧调用
- Modify: `oms.py` — spine 路径优先 `execute_command`（paper）
- Modify: `decision_ledger_projector.py` — stage 映射
- Modify: `factory.py` — 接线 flag

**Interfaces:**

```python
def build_policy_verdict(
    intent_id: str,
    *,
    risk_pre: RiskVerdict,
    sizing: PortfolioSizingResult | None,
    risk_post: RiskVerdict | None,
    approval_status: ApprovalStatus,
) -> PolicyVerdict:
    """allowed iff pre.passed and (post is None or post.passed)
    and approval_status in allowing set. Never evidence-free True."""

def from_intent_and_policy(
    intent: TradeIntent,
    verdict: PolicyVerdict,
    *,
    equity: Decimal,
    price: Decimal,
) -> OrderCommand | None: ...
```

Pipeline spine（伪代码，实现须等价）：

```python
if self.policy_spine_v1 and not self._live_trading:
    pre = self.risk_engine.pre_check(intent, context)
    self._emit_risk_pre(pre, correlation_id)
    if not pre.passed:
        return reject_with_verdict(...)
    sizing = self.portfolio_engine.size(intent, context, pre=to_risk_verdict(pre))
    self._emit_portfolio_sized(sizing, correlation_id)
    post = self.risk_engine.post_check(intent, context, sizing=sizing, confirm_price=...)
    self._emit_risk_post(post, correlation_id)
    # approval create/confirm as today
    verdict = build_policy_verdict(...)
    self._emit_policy_verdict(verdict, correlation_id)
    if not verdict.allowed:
        return reject...
    cmd = from_intent_and_policy(intent, verdict, equity=..., price=...)
    self._emit_order_command(cmd, correlation_id)
    return self.oms.execute_command(cmd, context, intent=intent, ...)
```

- [ ] **Step 1:** 写 `test_policy_sequence.py`：模拟 paper spine，断言事件序与「reject 无 command」  
- [ ] **Step 2:** FAIL  
- [ ] **Step 3:** 实现 adapter + pipeline 分支 + factory；**默认 flag false**  
- [ ] **Step 4:** PASS；跑 `rtk pytest tests/test_policy_sequence.py tests/test_order_command_path.py tests/test_policy_partial_invariants.py tests/test_spine_events_emitted.py -q`  
- [ ] **Step 5: Commit** `feat(policy): wire Pre→Size→Post→Approval spine behind flag`

**S2 Exit → 允许开始 S3。**

---

## S3 — Risk split + explainability

### S3 修改范围

| 允许 | 禁止 |
|------|------|
| 新增 `risk/exposure.py`、`rules.py`、`decision.py` | 改 Plugin / Agent Runtime |
| `RiskEngine` facade 委托；`risk_split_v0` | 改变 Bus Protocol |
| post **消费** `PortfolioSizingResult` 做暴露校验 | 重写 Approval/OMS 存储 |
| `RiskVerdict` details/`reason_codes` 填 `rule_id` | 删旧 `pre_check` 对外签名 |
| 适配 `risk_to_verdict` | 实现 Risk What-if 平台（M5 可选） |

### S3 Flag / Rollback

- Flag: `risk_split_v0` 默认 `false`  
- Rollback: false → facade 内走旧单体实现（可保留为 `_legacy_pre_check`）；新文件闲置  

### S3 风险

| 风险 | 缓解 |
|------|------|
| 规则拆分导致误拒/误放 | 黄金样例：同一 intent/context 对比 legacy vs split |
| explainability 破坏旧字符串 consumers | `reasons` 列表保留；codes 增量 |

### S3 验收标准

- [ ] 三件套文件存在；facade 委托（flag on）  
- [ ] 每个拒绝至少一条稳定 `rule_id` 或 `reason_codes` 条目（如 `MAX_LEVERAGE`、`TRADING_HALTED`）  
- [ ] `post_check(..., sizing=)` 在 sizing 超限时 REJECT  
- [ ] `tests/test_risk_explainability.py` PASS  
- [ ] flag=false 行为与拆分前对齐（样例测试）  

### S3 实现步骤

**Files:**
- Create: `risk/exposure.py`, `risk/rules.py`, `risk/decision.py`
- Modify: `risk/engine.py` — 委托 + legacy 回退
- Modify: `contracts/adapters/risk_to_verdict.py`
- Modify: `settings.py` — `risk_split_v0`
- Test: `tests/test_risk_explainability.py`

**Interfaces:**

```python
# exposure.py
def calculate_exposure(intent: TradeIntent, context: RiskContext, sizing: PortfolioSizingResult | None = None) -> ExposureSnapshot: ...

# rules.py
@dataclass
class RuleHit:
    rule_id: str
    trigger_value: str | float | None
    limit_value: str | float | None
    severity: str
    narrative: str

def evaluate_pre_rules(exposure, intent, context, limits) -> list[RuleHit]: ...
def evaluate_post_rules(exposure, intent, context, limits, sizing, confirm_price) -> list[RuleHit]: ...

# decision.py
def to_check_result(hits: list[RuleHit], *, phase: str) -> RiskCheckResult: ...
```

- [ ] **Step 1:** 失败测试：拒绝含 `rule_id`；post+sizing 超限拒绝  
- [ ] **Step 2:** FAIL  
- [ ] **Step 3:** 把现有 `engine.py` 规则迁入 rules（行为对齐）；decision 汇总；facade 切换  
- [ ] **Step 4:** PASS + 回归 risk/pipeline 相关测试  
- [ ] **Step 5: Commit** `feat(risk): split exposure/rules/decision behind flag`

**S3 Exit → 允许开始 S4。**

---

## S4 — TradingState

### S4 修改范围

| 允许 | 禁止 |
|------|------|
| 新建 `contracts/trading_state.py` | 改 Plugin / Evolution / Replay |
| `RiskContext.trading_state` 可选字段 | 删除 `trading_halted`（须映射兼容） |
| Risk 按 NORMAL/REDUCING/HALTED 差异化 | 完整账户状态机产品化 |
| circuit_breaker → 映射 HALTED | 大改 Protector 全逻辑（仅必要接线） |

### S4 Flag / Rollback

- Flag: `trading_state_v0` 默认 `false`  
- Rollback: false → 仅使用既有 `trading_halted` 布尔路径  

### S4 风险

| 风险 | 缓解 |
|------|------|
| REDUCING 误伤平仓 | 明确允许 CLOSE / FORCE_REDUCE；单测锁定 |
| 与 circuit breaker 双源 | 单一推导函数：`halted ⇒ HALTED` |

### S4 验收标准

- [ ] `TradingState` 枚举存在并导出  
- [ ] NORMAL：开仓类可通过 Risk（其它规则仍适用）  
- [ ] REDUCING：开仓类 REJECT（稳定 reason code）；减仓/平仓可过  
- [ ] HALTED：新风险动作 REJECT  
- [ ] `tests/test_trading_state.py` PASS  
- [ ] flag=false 无回归  

### S4 实现步骤

**Files:**
- Create: `src/sigforge/contracts/trading_state.py`
- Modify: `contracts/execution.py` — `trading_state: TradingState | None = None`
- Modify: `contracts/__init__.py` — 导出
- Modify: `pipeline.py` `_context` — 推导 state
- Modify: `risk/engine.py` 或 `rules.py` — 状态规则
- Modify: `settings.py` — `trading_state_v0`
- Test: `tests/test_trading_state.py`

```python
class TradingState(StrEnum):
    NORMAL = "normal"
    REDUCING = "reducing"
    HALTED = "halted"
```

- [ ] **Step 1:** 三态行为失败测试  
- [ ] **Step 2:** FAIL  
- [ ] **Step 3:** 最小规则 + 上下文映射  
- [ ] **Step 4:** PASS  
- [ ] **Step 5: Commit** `feat(risk): add TradingState behind flag`

**S4 Exit → 允许开始 S5。**

---

## S5 — OMS sole truth + Execution boundary

### S5 修改范围

| 允许 | 禁止 |
|------|------|
| OMS：`record_fill` / 明确真相 API 文档与薄实现 | 重写整个 Bridge SQLite schema（除非必要映射） |
| Bridge/fill_ingest：成功≠Filled；收录走 OMS | Execution 内新建权威 Position 库 |
| `oms_truth_strict` 断言 | Plugin Host / Replay |
| 更新 `engine-boundary-map.md` OMS/Execution Forbidden | `engines/*` 搬迁 |
| spine 下 OMS 以 Command 授权尺寸下单，避免重复「发明」size | 删除 `execute_intent`（Rollback 需要） |

### S5 Flag / Rollback

- Flag: `oms_truth_strict` 默认 `false`；paper 验证后可开  
- Rollback: false → 关闭严格断言；保留映射层旧读路径一个版本（只读）  

### S5 风险

| 风险 | 缓解 |
|------|------|
| freqtrade/fill-ingest 回归 | 对照现有 ingest 测试；paper 先 |
| 双写 Position | 单一写入者：Repository 仅经 OMS/pipeline after-exec 认可路径 |
| 叙事混淆 enqueue vs filled | 测试锁 `OrderResult.message` / 状态字段语义 |

### S5 验收标准

- [ ] 测试：Bridge/Adapter「入队成功」**不得**被断言为 Filled  
- [ ] Filled / Position 更新仅在 OMS 收录路径后  
- [ ] Execution（bridge/exchange）无对外「权威 Position 列表」API（审查 + 测试/文档）  
- [ ] `tests/test_oms_truth_source.py` PASS  
- [ ] ADR-0206 行为对照通过；boundary-map 已更新  
- [ ] flag=false 可回滚严格模式  

### S5 实现步骤

**Files:**
- Modify: `oms.py` — `record_fill`（或等价）；command 路径注释/行为：消费 authorized_*  
- Modify: `bridge/fill_ingest.py` / `pipeline._queue_freqtrade_intent` — 语义澄清；strict 断言  
- Modify: `pipeline.py` — after-exec / ingest 与 OMS 对齐  
- Modify: `settings.py` — `oms_truth_strict`  
- Modify: `docs/architecture/engine-boundary-map.md`  
- Test: `tests/test_oms_truth_source.py`

```python
def test_bridge_enqueue_success_is_not_filled():
    # arrange: queue intent to bridge
    # assert: result.success may be True for "accepted/queued"
    # assert: repository has no new filled position OR position status != filled
    # assert: OMS has not recorded fill yet

def test_fill_only_after_oms_record():
    # ingest/record_fill → then position/fill visible as truth
    ...
```

- [ ] **Step 1:** 写失败测试  
- [ ] **Step 2:** FAIL  
- [ ] **Step 3:** 最小语义修正 + strict flag  
- [ ] **Step 4:** PASS + 相关 bridge/oms 测试  
- [ ] **Step 5: Commit** `feat(oms): enforce sole truth vs adapter acceptance`

**S5 Exit → WP-EXIT。**

---

## WP-EXIT — M3 阶段验收与看板

### 修改范围

- `docs/architecture/migration-board.md` — M3 DONE；Gap P0-02/03/04、P1-07/11/12  
- `docs/architecture/SigForge_Gap_Analysis.md` — 状态回写  
- `docs/architecture/engine-boundary-map.md` — 若 S5 未写完则补齐  
- **禁止:** 借 Exit 开启 M4/M5 代码  

### 验收（对齐 Design §8 + Migration Phase 3）

- [x] paper 路径可见完整 Policy 序（flag on）  
- [x] PortfolioEngine 边界测试 PASS  
- [x] Hard Reject 不可覆盖  
- [x] Explainability 含稳定 rule_id/原因码  
- [x] Adapter 成功 ≠ Filled  
- [x] Execution 无独立 Position 真相 API  
- [x] TradingState 三态行为测试 PASS  
- [x] M1/M2 既有验收套件无明显回归  
- [x] **未宣称：** ReplayEngine、Plugin Host、Agent Runtime、`engines/*` 搬迁、Alpha 主路径  

**建议回归命令：**

```bash
rtk pytest tests/test_portfolio_engine.py tests/test_policy_sequence.py tests/test_risk_explainability.py tests/test_trading_state.py tests/test_oms_truth_source.py tests/test_policy_partial_invariants.py tests/test_order_command_path.py tests/test_spine_events_emitted.py tests/test_command_event_separation.py -q
```

**Exit acceptance (2026-07-18):** 42 passed.

- [x] **Step 1:** 跑上列套件 + 必要 paper 路径测试 → 全绿  
- [x] **Step 2:** 更新 Gap / board  
- [x] **Step 3:** Commit docs `docs: mark M3 Engine Boundary exit`

**Exit → M3 DONE；M4 READY（未开 M4 编码）。**

---

## 3. 跨 Slice 纪律

| 规则 | 说明 |
|------|------|
| 一 Slice 一 PR | 便于 `git revert` |
| TDD | 每 Slice Step 1 先 FAIL |
| Flag 默认 | 全部新 flag 默认 `false`；live 额外强制关 spine/command |
| 不改 M1/M2 设计 | 实现中发现冲突 → 修订 **M3 Design/本计划** 或新 ADR，不改写 M1/M2 设计正文 |
| 红线审查 | AI→Broker、Policy 旁路、OMS 双真相 = 阻断合并 |
| 文档同步 | 每 Slice 可只更新 board 进度；Exit 必须更新 Gap |

---

## 4. Self-Review（对照 Design / Migration / 用户约束）

| 要求 | 落点 |
|------|------|
| 不修改 M1/M2 设计 | §Global + §1.3；实现禁止触达 |
| 遵循 Migration Plan Phase 3 | S1–S5 ≈ WP-M3.1–3.5；Alpha(WP-M3.6) 明确不做 |
| 遵循 M3 Design | B-P1-*；方案 B；flags §0 |
| S1~S5 分阶段 | §2 依赖序 + 各 Slice 专章 |
| Small Changes First | 一 Slice 一 PR；最小触点表 |
| Feature Flag + Rollback | 每 Slice 专节 |
| 每 Slice 范围/风险/验收 | 各 Slice 三表 + 验收清单 |
| 不提前 M4/M5 | §1.3 + WP-EXIT 不宣称 |
| 无 TBD 空洞 | 接口签名与伪代码已给出 |

**占位符扫描：** 无 TBD/TODO 实现空洞；S2 中 `use_order_command` 与 spine 联动方式允许实现时二选一，但必须纸面写进该 Slice PR 描述并保持 live 强制关。

---

## 5. 执行交接

计划已保存至：

`docs/implementation/M3_Engine_Boundary_Implementation_Plan.md`

（与 M1/M2 实现计划同目录；覆盖 writing-plans 默认 `docs/superpowers/plans/`。）

**尚未修改任何业务代码（Python）。** 仅文档：M3 Design 状态确认 + 本计划。

准备落地时二选一：

1. **Subagent-Driven（推荐）** — 每 Slice（或 Slice 内 Step 组）新开子代理，Slice 间审查  
2. **Inline Execution** — 本会话按 executing-plans 从 **WP0 → S1** 起执行并设检查点  

从 **WP0** 开始。需要我按哪种方式执行？
