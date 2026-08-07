# Personal Live Trading MVP Implementation Plan

> **Status: HISTORICAL / SUPERSEDED（2026-08-07 标注）**
> 本计划描述 2026-07-19 的 Personal Live Trading MVP 工作（含 WP-09 StrategyPort）。
> 相关实现已完成并默认 flag-gated OFF（见
> `docs/implementation/Live_MVP_WP_Checklist.md` WP-09 注）。
> 当前 gap-closure 以 `docs/superpowers/specs/2026-08-06-sigforge-post-audit-gap-closure-design.md`
> 为准；WP-07 3Commas capability 仍未实施。
> 保留本文件仅为历史记录；内容未被改写。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.  
> **本计划约定：** 只描述工程步骤与验收；实现时代码由执行者编写。禁止在本计划范围内进入 FullStore、Replay Engine、AI Runtime、Freqtrade 主路径。

**Goal:** 在不破坏 G01-B / PEW 的前提下，按最小可回滚 WP 硬化单一交易脊柱，交付 Personal Live Trading MVP（Binance Native OMS · paper→testnet→live）。

**Architecture:** ModeRuntime 输出 TradingContext，驱动同一条 `TradeIntent → RiskGuard → ApprovalPolicy → PositionSizer → OrderCommand → LiveOMS → Adapter → record_fill → Outcome` 脊柱；Fill 为不可变成交事实，Position 为自 Fill 派生的计算状态；无独立 live_spine。

**Tech Stack:** Python 3.11+ · Pydantic · 现有 `layer5_execution` / `contracts` / PEW · pytest（`m1_m5_integration`）· ccxt Binance USDT-M

**Spec:** `docs/superpowers/specs/2026-07-19-personal-live-trading-mvp-design.md`

## Global Constraints

- G01-B Golden（`tests/integration/test_wp_g01b_golden_chain.py`）与 PEW 边界（Pipeline 不发 Intent/Outcome）必须保持绿；禁止 glue / bus forge。
- 单一交易脊柱；不创建 parallel live_spine / FullStore / Replay / AI / Freqtrade 主路径工作项。
- Flag / 能力默认 OFF；每个 WP 必须可一键 Rollback（关 flag 或 demote mode），且不删除 EventStore / Ledger / Fill 事实。
- **Fill** = 不可变事实（append-only / idempotent upsert by fill_id）；**Position** = 由 Fill（与订单生命周期）计算/投影的状态，不得与 Fill 双真相。
- **Outcome** 有显式生命周期（见 WP-02）；不得用 `OrderResult.success` 冒充 Outcome 或 Filled。
- **Approval Expired** 为 ApprovalPolicy 一等终态；过期不得 confirm 进 OrderCommand。
- **ExecutionQuote** 必须含 `quote_id`；RiskGuard.post / PositionSizer 引用 quote_id 以便审计。
- **Binance** 提交使用稳定 `client_order_id` 幂等；重试不得产生重复真实订单。
- **TradingContext** 含 kill switch / trading state（NORMAL|REDUCING|HALTED 或等价），Kill 时禁止新开仓类 Intent 进入真单。
- CI 硬门：T0 + T1 + T3；MVP Exit：T2 + T4 + T5 + T6（定义见 Spec §5.5）。

### 计划级修订（相对 Spec 的增量，实现时一并落地）

| 修订 | 计划落点 |
|------|----------|
| Fill 不可变 · Position 计算态 | WP-03 |
| Outcome 生命周期 | WP-02 |
| Approval Expired | WP-04 |
| ExecutionQuote.quote_id | WP-01 |
| Binance client_order_id 幂等 | WP-07 |
| TradingContext kill/state | WP-01 · WP-05 |

### 文件地图（预期触及；按 WP 收窄）

| 区域 | 路径 |
|------|------|
| 合同 | `src/sigforge/contracts/`（新建 trading_context、execution_quote、order_lifecycle、outcome 扩展） |
| 配置 | `src/sigforge/core/config/settings.py`、`config/sigforge.yaml`（仅 flag，默认 OFF） |
| Mode / Context | `src/sigforge/application/` 或 `src/sigforge/layer5_execution/runtime/` |
| Risk / Size / Approval | `src/sigforge/layer5_execution/risk/`、`portfolio/`、`approval.py` |
| OMS / Repo | `src/sigforge/layer5_execution/oms.py`、`persistence/repository.py` |
| Adapter | `src/sigforge/layer5_execution/exchange/` |
| PEW（只读边界） | `application/trade_intent_publish.py`、`outcome.py`、`confirm_outcome.py` — **不改变生产入口契约** |
| 测试 | `tests/integration/`、`tests/test_*`；G01-B / PEW 文件仅作回归，不改语义 |

---

## WP-00: Baseline Freeze & Flag Scaffold

**目标:** 锁定回归命令与默认 OFF 的 MVP feature flag，确保后续 WP 可回滚且不改 G01-B/PEW 语义。

**修改文件:**
- Create: `docs/implementation/Live_MVP_WP_Checklist.md`（可选：门禁命令清单）
- Modify: `src/sigforge/core/config/settings.py`（新增 `ExecutionSettings` / `EventSettings` 旁的 MVP flags，全默认 `False`）
- Modify: `config/sigforge.yaml`（注释示例，默认不开启）
- Modify: `tests/integration/flags.py`（仅增加文档化常量；**不得**改 `PAPER_SPINE_ON` 使 G01-B 行为变化）

**建议 flag 名（默认 OFF）:**
- `execution.mode_runtime_v0`
- `execution.oms_lifecycle_v0`
- `execution.execution_quote_v0`
- `execution.risk_guard_v0`
- `execution.fill_immutable_v0`
- `execution.outcome_lifecycle_v0`
- `execution.approval_expired_v0`
- `execution.kill_switch_v0`
- `execution.adapter_idempotency_v0`
- `execution.recovery_v0`
- `execution.strategy_port_v0`（BacktestPort 同批或下一批）

**测试门禁:**
- [ ] T0: `pytest tests/integration/test_wp_g01b_golden_chain.py tests/integration/test_pew_exit_smoke.py tests/test_pew0_intent_wiring.py tests/test_pew1_outcome_wiring.py -q`
- [ ] 断言：新产品 flag 在默认 Settings 上均为 False

**Rollback:** 删除/保持 flag 为 False；无行为变化。

**步骤:**
- [ ] 记录 T0 基线命令与当前绿状态
- [ ] 添加默认 OFF flags
- [ ] 跑 T0；确认 G01-B/PEW 未改语义
- [ ] Commit: `chore: scaffold live mvp flags default off`

---

## WP-01: Contracts — TradingContext · ExecutionQuote · Kill/State

**目标:** 落地运行时合同：`TradingContext`（含 kill switch / trading state）、`ExecutionQuote`（含 `quote_id`）；分析快照字段约定不破坏现有 MarketSnapshot 消费者。

**修改文件:**
- Create: `src/sigforge/contracts/trading_context.py`
- Create: `src/sigforge/contracts/execution_quote.py`
- Modify: `src/sigforge/layer1_data/models.py`（可选：`analysis_venue` / `captured_at` 规范化；保持向后兼容）
- Create: `tests/test_trading_context_contract.py`
- Create: `tests/test_execution_quote_contract.py`

**合同要点:**
- `TradingContext`: `mode`, `venue`, `execution_backend`, `risk_profile`, `approval_policy`, `capital_limit`, `allow_real_order`, `kill_switch: bool`, `trading_state`（NORMAL|REDUCING|HALTED）
- `ExecutionQuote`: `quote_id`（稳定 ID）, `symbol`, `venue`, `price`, `mark_price?`, `ts`, `source`, `stale`
- `kill_switch=true` 或 `trading_state=HALTED` ⇒ 后续 WP 中 RiskGuard 拒绝开仓类 Intent

**测试门禁:**
- [ ] 单元：quote_id 必填；venue 必填；TradingContext 枚举合法
- [ ] T0 回归（无集成行为变化）

**Rollback:** 不引用新合同的代码路径；删除合同文件或保留未引用。

**步骤:**
- [ ] 写合同失败用例（缺 quote_id / 非法 mode）
- [ ] 实现最小 Pydantic 模型
- [ ] 跑合同测试 + T0
- [ ] Commit: `feat: add TradingContext and ExecutionQuote contracts`

---

## WP-02: Outcome Lifecycle（不改 PEW 入口）

**目标:** 定义 Outcome 生命周期状态机与幂等推进规则；PEW 仍是唯一发布入口，本 WP 只硬化状态语义与补偿钩子接口（默认 OFF）。

**Outcome 生命周期（冻结）:**

```
Pending        # Fill 已发生或路径成功，审计尚未确认写入
→ Recorded     # EventStore/Ledger 已成功投影
→ FailedAudit  # 成交已存在但审计写入失败（需补偿）
→ Compensated  # 补偿队列成功补写 → 回到 Recorded 语义

（非成交路径可不产生 Outcome；Reject/Cancel 不强制 Outcome）
```

规则：
- Outcome **不**创造 Fill；Fill 已存在是 Recorded 的前置（对成交类）
- `FailedAudit` 不得回滚或删除 Fill
- 补偿键：`correlation_id` + `fill_id`/`order_id` 幂等

**修改文件:**
- Modify: `src/sigforge/contracts/outcome.py`（或旁路 `outcome_lifecycle.py`）
- Modify: `src/sigforge/application/outcome.py`（flag OFF 时行为与现网一致；ON 时写 lifecycle 字段 / 补偿标记）
- Create: `src/sigforge/application/outcome_compensation.py`（队列接口 stub + 幂等 API，可先内存/sqlite）
- Create: `tests/test_outcome_lifecycle.py`

**测试门禁:**
- [ ] flag OFF：现有 PEW-1 测试全绿
- [ ] flag ON：模拟 Ledger 失败 → FailedAudit；重试 → Compensated/Recorded；Fill 仍在
- [ ] T0

**Rollback:** `outcome_lifecycle_v0=false`。

**步骤:**
- [ ] 固化生命周期枚举与状态转移测试
- [ ] flag 门控接入 ensure_outcome_published 周边（不移动发布入口）
- [ ] 补偿 stub + 幂等测试
- [ ] T0 + PEW 测试
- [ ] Commit: `feat: outcome lifecycle and audit compensation hook`

---

## WP-03: OMS — Fill Immutable · Position Derived · Lifecycle States

**目标:** OMS 状态机落地；Fill 不可变；Position 仅由 Fill/订单事件计算；ACK≠Filled。

**OMS 订单状态（与 Spec 对齐）:**
`Created → PendingApproval → Accepted → Submitted → PartialFilled → Filled`  
异常：`Rejected | Canceled | Failed | Expired`

**修改文件:**
- Create: `src/sigforge/contracts/order_lifecycle.py`（OrderStatus 枚举）
- Modify: `src/sigforge/layer5_execution/oms.py`
- Modify: `src/sigforge/persistence/repository.py`（orders 表或等价；fills 仅 insert/idempotent；position 重算 API）
- Modify: `src/sigforge/layer5_execution/pipeline.py`（仅在 flag ON 路径使用新语义；默认路径保持 G01-B）
- Create: `tests/test_oms_fill_immutable.py`
- Create: `tests/test_oms_ack_not_filled.py`

**规则:**
- `record_fill`：同一 `fill_id` 重复调用不改写金额/数量（或严格 no-op）；禁止 update-in-place 篡改历史
- Position：`recompute_position(symbol)` 自 fills 投影；业务读路径以投影为准
- Adapter accept / Submitted **不得**调用会写 Fill/开仓 Position 的路径（延续 `oms_truth_strict`）

**测试门禁:**
- [ ] **T3:** ACK≠Filled；仅 record_fill 产生成交；Fill 不可变
- [ ] Position 在多笔 Fill 后可重算一致
- [ ] T0（G01-B 默认 flag 路径）

**Rollback:** `oms_lifecycle_v0=false` + `fills_immutable_v0=false`；Repository 新表可保留空闲。

**步骤:**
- [ ] 状态枚举与非法转移测试
- [ ] record_fill 幂等/不可变测试（先红后绿）
- [ ] Position 重算与 pipeline 门控
- [ ] T0+T3
- [ ] Commit: `feat: oms lifecycle with immutable fills`

---

## WP-04: ApprovalPolicy — HITL Matrix · Approval Expired

**目标:** 按 mode×IntentType 的 HITL；PendingApproval **Expired** 终态不可 confirm。

**修改文件:**
- Modify: `src/sigforge/layer5_execution/approval.py`
- Modify: `src/sigforge/layer5_execution/risk/routing.py`（或新建 `approval_policy.py`）
- Modify: `src/sigforge/contracts/execution.py`（PendingApproval.status 含 `expired` — 已有则接线）
- Modify: `src/sigforge/layer5_execution/pipeline.py` / `confirm_outcome.py`（confirm 前校验）
- Create: `tests/test_approval_expired.py`
- Create: `tests/test_approval_policy_matrix.py`

**矩阵（MVP）:**
- testnet/live：OPEN_LONG / OPEN_SHORT / ADD / REVERSE → 必须 HITL
- CLOSE / REDUCE（FORCE_REDUCE）：可自动（可配置）
- paper：可 auto（保持现有 auto_confirm_modes 行为可配置）
- `expired`：timeout 后 status=expired；`confirm_and_execute` / `confirm_and_ensure_outcome` 必须失败且无 OrderCommand

**测试门禁:**
- [ ] **T1:** 拒绝 / expired → 无 OrderCommand、无 Fill
- [ ] 矩阵单测
- [ ] T0

**Rollback:** `approval_expired_v0=false`；HITL 矩阵 flag 关闭后回 legacy `requires_approval`。

**步骤:**
- [ ] Expired 用例（先红后绿）
- [ ] ApprovalPolicy 矩阵
- [ ] 接入 confirm 路径
- [ ] T0+T1
- [ ] Commit: `feat: approval policy matrix and expired terminal state`

---

## WP-05: RiskGuard · PositionSizer · Kill Switch

**目标:** 拆清资格否决 vs 仓位计算；TradingContext.kill_switch / trading_state 生效；ExecutionQuote（含 quote_id）进入 post/sizing。

**修改文件:**
- Create: `src/sigforge/layer5_execution/risk/guard.py`（RiskGuard 门面）
- Modify: `src/sigforge/layer5_execution/portfolio/engine.py`（PositionSizer 角色命名/接口）
- Modify: `src/sigforge/layer5_execution/pipeline.py`（flag ON：pre → approval → size → post；引用 quote_id）
- Modify: `src/sigforge/layer5_execution/risk/engine.py`（被 Guard 调用，避免复制规则）
- Create: `tests/test_risk_guard_kill_switch.py`
- Create: `tests/test_position_sizer_uses_execution_quote.py`

**规则:**
- RiskGuard 不计算数量；PositionSizer 不算否决
- `kill_switch` 或 HALTED → 开仓类硬拒；REDUCING 仅允许减仓类（与现有 trading_state 目标对齐）
- post/sizing 必须带 `ExecutionQuote.quote_id`；缺失且 allow_real_order → 拒

**测试门禁:**
- [ ] T1（硬拒可审计）
- [ ] kill_switch 单测
- [ ] T0（默认 OFF）

**Rollback:** `risk_guard_v0=false`、`kill_switch_v0=false`、`execution_quote_v0=false`。

**步骤:**
- [ ] Guard/Sizer 接口测试
- [ ] kill/state 与 quote_id 强制
- [ ] pipeline flag 路径接线
- [ ] T0+T1
- [ ] Commit: `feat: risk guard position sizer and kill switch`

---

## WP-06: ModeRuntime — paper / testnet / live

**目标:** ModeRuntime 组装 TradingContext；升档门禁；降档不删事实；无第二脊柱。

**修改文件:**
- Create: `src/sigforge/application/mode_runtime.py`（或 `layer5_execution/runtime/mode_runtime.py`）
- Modify: `src/sigforge/application/factory.py`（build_*_app 经 ModeRuntime 注入 Context；行为在 flag OFF 时与现网一致）
- Modify: CLI `src/sigforge/cli/trade.py` / admin（可选：promote/demote 显式确认）
- Create: `tests/test_mode_runtime.py`
- Create: `tests/integration/test_trading_context_matrix.py`（T2）

**规则:**
- promote：显式确认 + 检查（keys、allow_real_order、kill_switch off、资本）
- demote：只改 mode/flags；禁止 delete fills/ledger/events
- G01-B 继续 `build_paper_app` + PAPER_SPINE_ON，不强制 ModeRuntime

**测试门禁:**
- [ ] **T2:** Context 矩阵 paper Fake / testnet mock
- [ ] demote 后 Fill/Ledger 行仍在
- [ ] T0

**Rollback:** `mode_runtime_v0=false`；factory 走旧组装。

**步骤:**
- [ ] ModeRuntime 纯函数/类单测
- [ ] 升档/降档集成
- [ ] T0+T2
- [ ] Commit: `feat: mode runtime paper testnet live context`

---

## WP-07: Exchange Adapter — Binance Idempotency · ExecutionQuote Source

**目标:** Adapter 纯执行；Binance `client_order_id` 幂等；提供/校验 ExecutionQuote；OKX/FT 不做。

**修改文件:**
- Modify: `src/sigforge/layer5_execution/exchange/base.py`（协议方法语义对齐 submit/cancel/query/fill_stream；保持 Fake 兼容）
- Modify: `src/sigforge/layer5_execution/exchange/binance.py`
- Modify: `src/sigforge/layer5_execution/exchange/fake.py`
- Create: `src/sigforge/layer5_execution/exchange/execution_quotes.py`（自 venue 拉 quote + quote_id）
- Create: `tests/test_binance_client_order_id_idempotency.py`（mock ccxt）
- Create: `tests/test_execution_quote_stale_gate.py`（T6 预备）

**规则:**
- 同一业务键（intent/command id 派生）→ 同一 `client_order_id`；重试先 query 再决定是否 submit
- Adapter 不写 Repository fills/positions、不发 Outcome
- stale quote → 开仓硬拒（testnet/live 配置）

**测试门禁:**
- [ ] 幂等单测（mock）
- [ ] **T6:** 过期 ExecutionQuote 硬拒开仓
- [ ] T0

**Rollback:** `adapter_idempotency_v0=false`、`execution_quote_v0=false`。

**步骤:**
- [ ] client_order_id 生成与重试策略测试
- [ ] quote 拉取 + stale 门
- [ ] Fake 路径保持 G01-B
- [ ] T0+T6
- [ ] Commit: `feat: binance client order id idempotency and execution quotes`

---

## WP-08: Recovery — Fill · Position Sync · Exchange Failure

**目标:** 重启对账、仓位不一致阻断开仓、交易所失败分类；全部默认 OFF。

**修改文件:**
- Create: `src/sigforge/layer5_execution/recovery/fill_recovery.py`
- Create: `src/sigforge/layer5_execution/recovery/position_sync.py`
- Modify: `src/sigforge/layer5_execution/oms.py`（失败态转移）
- Create: `tests/test_fill_recovery.py`
- Create: `tests/test_position_sync_blocks_open.py`
- Create: `tests/test_exchange_failure_states.py`

**规则:**
- Recovery 只通过 `record_fill` 写入成交
- Position Sync 不一致 → 告警 + testnet/live 阻断开仓；不静默改 Fill
- 超时/限流 → 保持 Submitted 后 Failed；硬拒 → Rejected/Failed

**测试门禁:**
- [ ] **T5:** Recovery / Sync / Failure
- [ ] T0

**Rollback:** `recovery_v0=false`。

**步骤:**
- [ ] Fill recovery 幂等测试
- [ ] Position sync 阻断开仓
- [ ] Failure 状态映射
- [ ] T0+T5
- [ ] Commit: `feat: oms fill recovery and position sync`

---

## WP-09: StrategyPort · BacktestPort（全脊柱烟雾）

**目标:** Strategy 只产 TradeIntent；Backtest 走完整脊柱 + Fake；不接 FT/AI。

**修改文件:**
- Create: `src/sigforge/contracts/strategy_port.py`（Protocol）
- Create: `src/sigforge/application/backtest_spine.py`（完整脊柱 runner）
- Modify: `src/sigforge/layer4_decision/agents/supervisor.py`（适配 Protocol，不注入 OMS/Exchange）
- Create: `tests/test_strategy_port_no_oms_dep.py`（AST 或构造约束）
- Create: `tests/integration/test_backtest_full_spine_smoke.py`（T4）

**规则:**
- Backtest：RiskGuard→Approval(可模拟)→Sizer→OMS→Fake→record_fill→Outcome
- Legacy pnl-backtest 不改、不宣称等价

**测试门禁:**
- [ ] **T4**
- [ ] Strategy 无 OMS/Exchange 依赖检查
- [ ] T0

**Rollback:** `strategy_port_v0=false`；不调用 backtest_spine。

**步骤:**
- [ ] Protocol + Supervisor 适配
- [ ] 全脊柱烟雾
- [ ] T0+T4
- [ ] Commit: `feat: strategy and backtest ports on trade spine`

---

## WP-10: MVP Exit Gate · Docs · Ops Checklist

**目标:** 汇总 CI/Exit 门禁；更新 Spec 状态与运营升档清单（非 Golden）；明确 Non-claim。

**修改文件:**
- Modify: `docs/superpowers/specs/2026-07-19-personal-live-trading-mvp-design.md`（Status=Accepted；纳入本计划修订表）
- Modify: `docs/implementation/Live_MVP_WP_Checklist.md`（或新建）
- Optional: `.github/workflows/ci.yml` 增加硬门 job（T0+T1+T3）— 若改 CI，保持默认 PR 仍跑全量或分 job

**测试门禁:**
- [ ] 全量：T0+T1+T3（CI 硬门）
- [ ] Exit：T2+T4+T5+T6
- [ ] 文档列出：主网人工 HITL 试跑为运营项，非自动化 Golden

**Rollback:** 文档回滚；CI job 可关。

**步骤:**
- [ ] 跑齐硬门与 Exit 套件
- [ ] 更新 Spec 修订记录（Fill/Position/Outcome/Expired/quote_id/idempotency/kill）
- [ ] Commit: `docs: live mvp exit checklist and accepted spec`

---

## 执行顺序与依赖

```
WP-00 → WP-01 → WP-02
              → WP-03 → WP-04 → WP-05 → WP-06
                              → WP-07 → WP-08
WP-05/06/07 → WP-09 → WP-10
```

- WP-02 与 WP-03 可部分并行，但合并前各自保持 T0 绿。  
- WP-07 依赖 WP-01（quote_id）与 WP-03（Submitted/Filled）。  
- WP-09 依赖 WP-05 + WP-03 + Fake Adapter。

## 每 WP 通用回归命令

```text
# CI 硬门（每个 WP 结束必跑）
pytest tests/integration/test_wp_g01b_golden_chain.py \
       tests/integration/test_pew_exit_smoke.py \
       tests/test_pew0_intent_wiring.py \
       tests/test_pew1_outcome_wiring.py -q

# 按 WP 附加 T1/T3/T5/T6 对应用例
```

## Out of Scope（本计划禁止开启）

- FullStore EventStore spine  
- Replay Engine 集成门禁  
- M5 AI Runtime / Evolution activate  
- Freqtrade 主路径、fill_ingest 双账本统一（非本 MVP）  
- OKX 执行 Adapter 实现  

---

## Plan Self-Review

| Spec / 修订项 | 覆盖 WP |
|---------------|---------|
| ModeRuntime / TradingContext | WP-01, WP-06 |
| ExecutionQuote + quote_id | WP-01, WP-05, WP-07 |
| RiskGuard / PositionSizer / Approval | WP-04, WP-05 |
| OMS 状态机 · ACK≠Filled | WP-03 |
| Fill 不可变 · Position 计算态 | WP-03 |
| Outcome 生命周期 · 补偿 | WP-02 |
| Approval Expired | WP-04 |
| Kill switch / trading state | WP-01, WP-05 |
| Binance client_order_id 幂等 | WP-07 |
| Fill Recovery / Position Sync / Failure | WP-08 |
| Strategy/Backtest 全脊柱 | WP-09 |
| G01-B / PEW / CI·Exit 门 | WP-00, WP-10 + 每 WP T0 |
| 无 FullStore/Replay/AI/FT | Out of Scope 节 |

无 TBD 占位；各 WP 含目标 / 文件 / 门禁 / Rollback。

---

**Plan complete and saved to `docs/superpowers/plans/2026-07-19-personal-live-trading-mvp.md`.**

**Two execution options:**

1. **Subagent-Driven（推荐）** — 每 WP 新开 subagent，WP 间审查  
2. **Inline Execution** — 本会话按 executing-plans 批量推进并设检查点  

需要我先把 Spec 状态改成 Accepted 并 commit 文档吗？或直接选一种执行方式开始 WP-00？
