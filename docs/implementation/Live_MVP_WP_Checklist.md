# Personal Live Trading MVP — WP Checklist

**Plan:** `docs/superpowers/plans/2026-07-19-personal-live-trading-mvp.md`  
**Spec:** `docs/superpowers/specs/2026-07-19-personal-live-trading-mvp-design.md`（**Status: Accepted**）

## Non-claim（始终成立）

本 MVP **不**宣称：

- production live readiness  
- PnL / 收益正确性  
- OKX 执行就绪  
- Freqtrade 作为主执行路径或 StrategyPort  

Human HITL（testnet/live 开仓类）为**运营要求**，不是自动化 Golden。

## Baseline (T0) — must stay green every WP

```bash
pytest tests/integration/test_wp_g01b_golden_chain.py \
       tests/integration/test_pew_exit_smoke.py \
       tests/test_pew0_intent_wiring.py \
       tests/test_pew1_outcome_wiring.py \
       tests/test_live_mvp_flags_default_off.py -q
```

**Constraints:** G01-B Golden and PEW boundaries unchanged; `PAPER_SPINE_ON` acceptance profile unchanged; all MVP flags default OFF unless a WP explicitly enables one.

---

## Work packages

| WP | Title | Status |
|----|-------|--------|
| WP-00 | Baseline Freeze & Flag Scaffold | Complete |
| WP-01 | Contracts — TradingContext · ExecutionQuote · Kill/State | Complete |
| WP-02 | Outcome lifecycle | Complete |
| WP-03 | Fill immutable · OMS ACK≠Filled | Complete |
| WP-04 | Approval Expired | Complete |
| WP-05 | RiskGuard · PositionSizer · Kill | Complete |
| WP-06 | ModeRuntime paper↔testnet↔live | Complete |
| WP-07 | Binance idempotency · ExecutionQuote source | Complete |
| WP-08 | Fill Recovery · Position Sync · Exchange Failure | Complete |
| WP-09 | StrategyPort · BacktestPort (full spine) | Complete（implementation）；**flag-gated OFF / experimental track**（见下注） |
| WP-10 | MVP Exit Gate · Docs · Ops Checklist | Complete |

## Feature flags (`execution.*`, default OFF)

| Flag | WP |
|------|-----|
| `mode_runtime_v0` | WP-01 |
| `execution_quote_v0` | WP-01 |
| `kill_switch_v0` | WP-01 / WP-05 |
| `oms_lifecycle_v0` | WP-02 |
| `outcome_lifecycle_v0` | WP-02 |
| `fill_immutable_v0` | WP-03 |
| `approval_expired_v0` | WP-04 |
| `risk_guard_v0` | WP-05 |
| `adapter_idempotency_v0` | WP-07 |
| `recovery_v0` | WP-08 |
| `strategy_port_v0` | WP-09 |

> **WP-09 status note（2026-08-07）：** StrategyPort 契约已实现并有测试保护
> （`tests/test_strategy_port_no_oms_dep.py`、`tests/integration/test_backtest_full_spine_smoke.py`），
> 但属于 **experimental / backtest track**：唯一消费者是 `BacktestSpineRunner`
> （backtest-only），`execution.strategy_port_v0` 默认 OFF 且两个 shipped config
> 均为 OFF；**production execution 不经过 StrategyPort**（生产路径为
> L4 `DecisionOrchestrator → TradeIntent → pipeline.propose`）。
> 本项不等于“production-ready / enabled”，也不等于“Incomplete”；
> 它是已实现但默认关闭的实验轨能力。

**Rollback:** 关对应 flag / demote mode；**不删除** EventStore / Ledger / OMS Fill 历史事实。

---

## Gate suites

### CI 硬门 — T0 + T1 + T3（每 PR）

| ID | 内容 | 代表测试（可扩展） |
|----|------|-------------------|
| T0 | G01-B Golden + PEW（禁 glue）+ flags default OFF | `test_wp_g01b_golden_chain` · `test_pew_exit_smoke` · `test_pew0_*` · `test_pew1_*` · `test_live_mvp_flags_default_off` |
| T1 | 硬拒 / Approval 拒绝无 OrderCommand、无 Fill；ModeRuntime / Kill 纪律 | `test_wp_it1_reject_paths` · `test_mode_runtime` · `test_risk_guard_kill_switch` · `test_approval_policy_matrix` |
| T3 | OMS 状态机；ACK≠Filled；仅 `record_fill` | `test_oms_ack_not_filled` · `test_oms_fill_immutable` · `test_oms_truth_source` |

CI job：`.github/workflows/ci.yml` → `live-mvp-hard-gate`（与全量 `test` job 并存；不把 Exit 重套件绑进默认 PR 硬门）。

```bash
# CI hard-gate (T0+T1+T3)
pytest \
  tests/integration/test_wp_g01b_golden_chain.py \
  tests/integration/test_pew_exit_smoke.py \
  tests/test_pew0_intent_wiring.py \
  tests/test_pew1_outcome_wiring.py \
  tests/test_live_mvp_flags_default_off.py \
  tests/integration/test_wp_it1_reject_paths.py \
  tests/test_mode_runtime.py \
  tests/test_risk_guard_kill_switch.py \
  tests/test_approval_policy_matrix.py \
  tests/test_oms_ack_not_filled.py \
  tests/test_oms_fill_immutable.py \
  tests/test_oms_truth_source.py \
  -q
```

### MVP Exit — T2 + T4 + T5 + T6

| ID | 内容 | 代表测试 |
|----|------|----------|
| T2 | TradingContext 矩阵；开仓 HITL；ExecutionQuote 绑定 venue | `tests/integration/test_trading_context_matrix.py` |
| T4 | StrategyPort → 完整脊柱 → Fake fill → Outcome/Ledger | `tests/integration/test_backtest_full_spine_smoke.py` |
| T5 | Fill Recovery、Position Sync、Exchange Failure | `test_fill_recovery` · `test_position_sync_blocks_open` · `test_exchange_failure_states` |
| T6 | testnet/live 过期 ExecutionQuote 硬拒开仓 | `tests/test_execution_quote_stale_gate.py` |

```bash
# Exit suite (T2+T4+T5+T6) — run at exit / release, not required as sole PR hard-gate
pytest \
  tests/integration/test_trading_context_matrix.py \
  tests/integration/test_backtest_full_spine_smoke.py \
  tests/test_fill_recovery.py \
  tests/test_position_sync_blocks_open.py \
  tests/test_exchange_failure_states.py \
  tests/test_execution_quote_stale_gate.py \
  -q
```

---

## Native Soak 升档（Ops 主路径）

> Native Shadow / Testnet / Small-Capital Live 升档以
> [`docs/ops/native-shadow-testnet-live-runbook.md`](../ops/native-shadow-testnet-live-runbook.md)
> 为**唯一升档手册**，配套 [`docs/implementation/Native_Soak_WP_Checklist.md`](Native_Soak_WP_Checklist.md)。
> 旧 Freqtrade P0 runbook 已 **DEPRECATED for promotion**（仅作 `ft_shadow_alpha` 参考）。
## Ops checklist（运营项 · 非自动化 Golden）

> 下列步骤用于人工升档 / 试跑。通过本清单**不**等于 production live ready，也**不**证明 PnL 正确。

### ModeRuntime promote ≠ 适配器热切换（重要）

`ModeRuntime.promote` / `demote`（及 CLI `mode-promote` / `mode-demote`）**只**更新 `TradingContext` / mode 字段（venue、allow_real_order、risk_profile、approval_policy 等）。

它们**不会**热切换 Fake ↔ Binance 执行适配器，也**不会**把当前进程里的 paper FakeExchange 换成 testnet/live Binance 客户端。

真实 testnet / live 下单必须用工厂按档位重建应用：

- `build_demo_app` / `build_live_app`
- 或 CLI：`serve-trading --env demo` / `sigforge trade --live`（及对应 `trade-confirm`；`--testnet` 已退役）

进程内 promote 后若仍挂着 FakeExchange，只能用于 Context / 门禁演练，**不能**当作已接上真实 venue。

### 升档前（promote）

- [ ] 确认目标 mode：`paper` → `testnet` → `live`（显式确认）
- [ ] 若需真实下单：用 `build_demo_app` / `build_live_app`（或 `serve-trading --env demo` / `--live`）重建，而非仅依赖 promote
- [ ] API key / venue preflight 通过；`allow_real_order` 与 mode 一致
- [ ] Risk limits / capital_limit 已按档位收紧
- [ ] 可选：Position Sync 已跑且无 opens_blocked
- [ ] MVP flags 仅开启本档所需能力；其余保持 OFF 可一键回滚
- [ ] Kill switch / trading state 可用（HALTED 时禁止新开仓）

### HITL（testnet / live）

- [ ] OPEN_LONG / OPEN_SHORT / ADD / REVERSE：**必须**人工确认（ApprovalPolicy）
- [ ] CLOSE / REDUCE：按配置可自动；确认失败安全路径
- [ ] 过期 Approval（Expired）不得再 confirm 进 OrderCommand
- [ ] 主网试跑记录：correlation_id / order_id / fill_id / quote_id 可审计

### 降档（demote）

- [ ] 随时可 demote；**仅**改 mode / TradingContext（及可选关 flag）——**不**热切换适配器
- [ ] **不删除** EventStore / DecisionLedger / OMS Fill 历史事实

### 明确不做（本 MVP）

- [ ] 不以收益 / Alpha 指标作为架构验收门
- [ ] 不把 OKX / Freqtrade 当作主路径验收
- [ ] 不宣称 FullStore 全量 Policy 进 EventStore

