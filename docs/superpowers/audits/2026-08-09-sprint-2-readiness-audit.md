# SIGFORGE Sprint 2 Readiness / Remaining Work Audit

> **Type:** Read-only audit artifact (no code/config/test changes)
> **Date:** 2026-08-09
> **Baseline:** `master @ af2c97f6f412c23d3add949f15b4420cb3333c51`（= origin/master；Sprint 1 PR #7 已 MERGED）
> **Method:** Evidence-first — code + tests + configs + git history + codegraph + runtime wiring, re-verified against current master (not prior reports).
> **Scope check:** working tree has only untracked audit/plan docs; no frozen-zone diff; no credential/data mutation; no trade side effects.

---

## A. Executive Summary

Sprint 1 交付后，SigForge 的真实状态可概括为：**live-ready 安全执行内核（冻结）+ 强研究脚手架 + 一批“实现但未生产化”的 Alpha 能力**。

- **已闭环（production-wired + CI-verified）**：P0-E3 安全执行基线（OMS/HITL/kill/flatten/recovery/risk/truth）、L1 数据平面、L2 factor/forecast、L4 council、L7 alpha lifecycle/claim gate、serve/serve-trading 运行时、CI 六项全绿（coverage 79.93%）、fill-ingest 隔离 + R/R wiring（Sprint 1）、Windows 部署测试分层（Sprint 1）。
- **实现但未生产化（flag OFF / 未启用 / 仅研究）**：Prediction v2（字段与 R/R wiring 已通，`rr_gate_enabled=false`）、Strategy Bandit（观察-only，`bandit_runtime.enabled=false`，不参与 selection）、Regime v2（默认 profile 开启，`small_live` OFF、无 HMM）、Orderbook factor（无 profile 启用）、多资产组合（advisory-only）、online learning（ADR-0303 DEFERRED）。
- **未完成工程**：canonical 写入残留路径（`doctor`、`serve` 默认 profile、`data/models` CWD 相对 artifact）、`force_open: true` 默认/soak 配置、SignalStore/SignalBridge 同名文件、Monte Carlo/stress、drift detection、model versioning/rollback、`_fill_seq` 持久化、News PIT、backup 自动化。
- **结论**：不存在阻塞首笔 HITL 订单的 P0；Sprint 2 的最高价值是“收尾 canonical 隔离 + Orderbook 研究轨道”，而非继续扩大 Alpha 开关。

---

## B. Completion Matrix

| Domain | Status | Evidence | Gap | Priority |
| ------ | ------ | -------- | --- | -------- |
| L0 Config/DI/lifecycle | COMPLETE (TECH-DEBT) | `core/config/*`、`application/factory.py`（手动装配，无容器） | factory 过大，DI 靠约定 | P2 |
| L0 Ops（NSSM/tasks/watchdog） | COMPLETE | `scripts/ops/*`、`test-windows` CI job | 无自动化备份 | P2 |
| L1 数据平面 | COMPLETE | `layer1_data/*`，fallback 链 + data gate | 无实时 orderbook 流 | P1 |
| L1 Orderbook | PARTIAL | REST 快照 + 5 静态 factor（未启用） | `depth@`/OFI/CVD/slope 缺失 | P1 |
| L1 Regime v2 | PARTIAL | `regime_engine_v2.py` 已接线（默认 profile）；small_live OFF | 无 HMM/transition/liquidity | P1 |
| L2 Factors | COMPLETE | engine/IC/panel/decay/validation | orderbook set 未启用 | P1 |
| L2 Forecast | COMPLETE | multi-horizon、purged CV、calibration、walk-forward | 无 Monte Carlo/stress | P2 |
| L2 Prediction v2 | PARTIAL | 字段 + adapter + gate wiring（Sprint 1，[decision_pipeline.py](D:/SigForge/src/sigforge/application/decision_pipeline.py:489)）；`rr_gate_enabled=false` | 无 magnitude 字段；R/R 未启用 | P1 |
| L3 Research | COMPLETE | plugins/trust gate/Gemini grounding | — | P2 |
| L4 Council | COMPLETE | council/debate/supervisor/PM/JSON seats | 无 formal arbitration metrics | P3 |
| L5 Execution/Safety | COMPLETE (FROZEN) | OMS/approval/ledger/truth/recovery/kill/flatten | — | P0 |
| L5 Portfolio | PARTIAL | 硬 sizing 单标的；advisor advisory-only | 无 HRP/constraints；live 单标的 | P2 |
| L6 Memory | COMPLETE | chroma/in-memory/RAG/layers | ops CLI 已跳过（Sprint 1）；doctor 未跳 | P2 |
| L7 Alpha lifecycle | COMPLETE | gates/scorecard/claim/pruning/knowledge graph | — | P1 |
| L7 Bandit | PARTIAL | LinUCB + recorder 已 wiring（观察-only，runtime OFF） | 不参与 production selection | P1 |
| L7 Online learning | DEFERRED | ADR-0303；rule-based tick + batch optimizer | 无 river/FTRL/drift/rollback | P2 |
| Ops fill-ingest 隔离 | COMPLETE（Sprint 1） | 轻量路径 + `--config-dir/--data-dir` + `with_memory=False` | serve loop/doctor 仍走全量 App | P2 |
| Ops canonical 残留 | PARTIAL | `doctor` 用 `Path("data")`（[admin.py](D:/SigForge/src/sigforge/cli/admin.py:1170)）；serve 默认 profile；`data/models` CWD 相对 | 需收尾 | P1/P2 |
| Ops force_open 配置 | TECH-DEBT | 默认 + soak_demo 为 `true`（small_live=false，preflight 强制） | 需改回 false | P1 |
| Research | COMPLETE | backtest/walk-forward/OOS/disclosure | Monte Carlo/stress 缺失 | P2 |
| CI | COMPLETE（Sprint 1） | 6/6 green，coverage 79.93%，Windows 分层 | 本地 ccxt 网络 flake（CI PASS） | P2 |

---

## C. Production Path Map

真实 runtime 链路（analyze/trade 主路径 + alpha 层）：

```text
L1 hub (OHLCV/funding/OI/orderbook-snapshot/liq-ws)        [implemented]
  → L2 factors (technical/derivatives; orderbook set 未启用) [implemented / orderbook DISCONNECTED]
  → L2 forecast (heuristic/structural/ml-direction/kronos)   [implemented]
  → regime router (v2 默认 profile; small_live OFF)          [implemented / live DISCONNECTED]
  → L3 research + news + scenario                            [implemented]
  → L4 council → TradeIntent                                 [implemented]
  → run_alpha_gate (edge + R/R fields wired, flag OFF)       [implemented / R/R gating DISABLED]
  → run_alpha_decision (audit_only/enhance) + bandit observe [implemented / bandit selection DISCONNECTED]
  → publish intent → L5 approval(HITL) → safety → risk → OMS → Binance → fill
    → submission ledger / fill immutable / truth / recovery   [implemented, FROZEN]
  → fill-ingest → EvaluationLedger → alpha scorecard/decay   [implemented, isolated (Sprint 1)]
  → optimizer (batch, CLI-gated) / retrain scheduler / online tick  [implemented / auto-apply DISCONNECTED by design]
  → serve/serve-trading runtime: health/metrics/watchdog/trace [implemented]
```

标注：**placeholder** = `maybe_stash_bandit`（kept, deprecated）、`rl/placeholder.py`（实为 rule-based sizer）；**unverified** = Binance 真实订单链路（首单前）、live PnL accounting、real-fill bandit reward；**bypass** = 无（P0-E3 后 approval 是唯一真实下单入口）。

---

## D. Open Work Inventory

### P0
无。首笔 HITL 订单不被任何 open item 阻塞（Sprint 1 + post-merge 验证后无已知 P0）。

### P1
1. **Orderbook Alpha 生产化前置**：research profile 启用 factor set → IC/OOS → governance；实时 depth 流 + OFI/CVD（依赖新数据层）。
2. **Bandit production selection 设计**（先观察/replay 证据，禁止直接开 live）。
3. **Regime v2 收敛 + small_live 启用前置**（HMM 候选，需数据验证）。
4. **Prediction v2 R/R 启用证据链**（flag 保持 OFF，先 shadow 评估）。
5. **`force_open: true` 默认/soak 配置改回 false**（[sigforge.yaml](D:/SigForge/config/sigforge.yaml:270)、[soak_demo](D:/SigForge/config/soak_demo/sigforge.yaml:250)）。

### P2
1. `doctor` canonical 写入（`data_dir=Path("data")` + `_build_memory_store`，[admin.py](D:/SigForge/src/sigforge/cli/admin.py:1220)）。
2. `serve` 默认 profile 的 fill-ingest loop / chroma（[app.py](D:/SigForge/src/sigforge/api/app.py:165)）。
3. `prediction.artifact_dir="data/models"` CWD 相对写入（[settings.py](D:/SigForge/src/sigforge/core/config/settings.py:84)）——需解析到 data_dir。
4. SignalStore 与 SignalBridge 同名文件（`sigforge_signals.db`）命名碰撞（factory 4 处 `SignalStore(data_dir/...)` vs resolver bridge 路径）——建议重命名 SignalStore 文件。
5. Monte Carlo / stress testing（`src` 零实现）。
6. Drift detection（master 无模块，仅 stale `.pyc`）。
7. Model versioning / rollback（仅 `feature_schema_version`）。
8. Backup 自动化（仅手工 `data/archive`）。
9. `_fill_seq` 持久化（PARTIAL/DEFERRED）。
10. News PIT（ADR-0514，block event_risk claim）。
11. 本地 `test_ccxt_registry` 网络 flake（CI PASS，master baseline 同失败；独立跟踪）。

### P3
Thompson Sampling、UCB1、whale-wallet、stablecoin feature、formal council arbitration、FinRL runtime、notification consolidation（N3）、Feishu AES。

---

## E. Frozen / Protected Zone

（与 Sprint 1 报告一致，未变）
- `layer5_execution/**`（OMS/approval/submission/truth/recovery/safety/risk）
- `core/config/binance_env.py`、`core/secrets/`、`application/live_preflight.py`
- `config/small_live/`、`config/soak_demo/`（safety semantics）
- live credentials / `.env` / NSSM / Scheduled Tasks / `data/soak_testnet_v2`
- 语义：approval、capital limits、risk thresholds、kill/flatten、order lifecycle、fill accounting、position truth、recovery

任何改动必须 `git diff af2c97f` 显式声明 Frozen Zone 接触；非 P0 一律禁止。

---

## F. Dead Config / Dead Code Disposition

| Item | 现状 | Disposition |
| ---- | ---- | ----------- |
| `forecast.bandit_enabled` | deprecated（validator 告警；runtime 开关=`bandit_runtime.enabled`） | **DEPRECATE**（已完成，保留兼容） |
| `bandit_alpha/gamma/lambda_*` | 已 WIRE 进 `_build_bandit_recorder`（Sprint 1） | **WIRE**（已完成） |
| `bandit_horizon_bars` | 无 consumer | **DEFER**（保留，context v2 预留） |
| `evolution.finrl.enabled` | 无 runtime consumer | **KEEP**（文档化 deferred，勿删） |
| `maybe_stash_bandit()` | zero runtime caller，test-guarded | **KEEP**（文档化 deprecated seam） |
| `force_open: true`（default/soak config） | 默认/soak 仍为 true | **WIRE→FIX**：改回 false（P1，改 config 前需批准） |
| `admin doctor` 默认 data_dir | `Path("data")` canonical | **WIRE**：接受显式 dirs 或隔离 |
| `prediction.artifact_dir` | CWD 相对 `data/models` | **WIRE**：相对 data_dir 解析 |
| `SignalStore` 文件名 | 与 SignalBridge 同名 | **REMOVE→RENAME**（独立 WP） |
| `use_order_command/policy_spine_v1/risk_split_v0/...` 等 `_v0` flags | 全默认 false、live force-off | **KEEP**（rollback 路径，勿删） |
| `registry_legacy.py` / `plugin_registry_legacy.py` | 实为 canonical 实现 | **KEEP**（后续重命名，非本 sprint） |
| coinglass/glassnode 源码 | 保留但 config 禁用 | **DEPRECATE** |
| freqtrade backend | 次要执行后端（legacy） | **KEEP**（secondary, documented） |

---

## G. Test Gap Matrix

| 关键生产路径 | 现状 | 缺口 |
| ------------ | ---- | ---- |
| Orderbook factor → panel/IC | 有单测，无 profile 启用 | 无生产路径测试（factor set 未启用） |
| Bandit → selection | 观察-only 测试全 | 无“selection 优于 baseline”测试 |
| Regime v2 in small_live | 组件测试 | 无 live-profile 集成测试（flag OFF） |
| R/R gate 启用态 | 有 production-path 测试（test settings ON） | 无 shipped-config 启用的集成证据（flag OFF 属预期） |
| OMS→Binance 真实下单 | 由 HITL 人工首单验证 | 真实链路未自动测试（设计如此） |
| fill→ledger→PnL 真实闭环 | fill-ingest 单测 + smoke | 无 real-fill 端到端 PnL accounting 测试 |
| doctor canonical 隔离 | 无 | 需隔离测试 |
| serve 默认 profile chroma | 无 | 需隔离测试 |
| `data/models` 隔离 | 无 | 需解析测试 |
| Windows ops 脚本 | 8 个 dry-run 测试（CI windows job） | 无真实 NSSM/task 安装验证（设计如此） |
| 多资产组合 | advisory 组件测试 | 无组合级回测/压力测试 |
| 监控/告警生产路径 | 组件测试 | 无 serve 长跑集成测试 |

**coverage 79.93% ≠ 关键路径充分验证**：高覆盖率主要来自契约/组件测试；生产链路（live order、real fill PnL、scheduled ops）仍依赖人工/HITL 验证。

---

## H. Recommended Sprint 2

> 基于审计结果提出，非预设假设。

### 1. Objective
**“隔离收尾 + Alpha 研究轨道”**：把剩余 canonical 写入路径全部关闭，同时在不触碰 Frozen Zone/live flags 的前提下，让 Orderbook/Regime/Bandit 进入可证伪的研究轨道。

### 2. Scope
- P2 隔离收尾：`doctor` 显式 dirs、serve loop 隔离语义、`artifact_dir` 解析、SignalStore 重命名、`force_open` 默认 config 改回 false（单独批准）。
- 研究轨道（独立 worktree）：Orderbook research profile + IC/OOS；Regime v2 收敛研究；Bandit offline replay/scorecard。

### 3. Non-scope
- 打开 `rr_gate_enabled` / `bandit_runtime.enabled` / small_live regime-v2。
- 修改 `layer5_execution`、OMS、approval、risk thresholds、`config/small_live`、credentials、NSSM/tasks。
- Monte Carlo / online learning / FinRL runtime。

### 4. Tasks（草案）
1. `doctor`/serve 隔离 + `artifact_dir` 解析 + 测试。
2. SignalStore 重命名（P2 hygiene）。
3. `force_open` 默认/soak 改 false（需你批准）。
4. Orderbook research profile（factor set 启用于 research-only profile）→ IC → decay → OOS。
5. Bandit offline replay（现有 ledger）→ scorecard 证据报告。
6. Regime v2 收敛（三入口统一 → transition/liquidity 研究）。

### 5. TDD test matrix
- 隔离类：canonical sha/mtime 不变、显式 dirs、无 CWD 写入（沿用 Sprint 1 模式）。
- Orderbook：factor 计算/注册/引擎合并/panel IC 生产路径。
- Bandit：replay 确定性、scorecard 指标、rollback。
- 回归：Sprint 1 74 + full suite（CI 六项）。

### 6. Dependencies
- Orderbook research 无依赖（除 research profile）。
- Bandit 证据依赖已有 EvaluationLedger 样本（少量）。
- 隔离收尾无依赖。

### 7. Risks
- `force_open` 默认值改动影响 soak/默认 profile 语义 → 需 preflight 回归。
- SignalStore 重命名影响历史 DB 路径 → 需迁移/兼容。
- 任何研究轨道不得触碰 live flags。

### 8. Rollback
- 每个子项独立 commit；`git revert` 粒度到子项；Frozen Zone 零接触保证回滚无安全影响。

### 9. Definition of Done
- 所有 canonical 写入路径关闭（doctor/serve/models/SignalStore）；
- `force_open` 默认 false（若批准）；
- Orderbook research profile 有 IC/OOS 证据（或明确不通过）；
- CI 六项 green；Sprint 1 74 回归全绿；
- Frozen Zone `git diff af2c97f` 零接触。

---

## I. Recommendation

1. **是否进入 Sprint 2：是**（Sprint 1 已稳定合并，无 P0 blocker）。
2. **最优先**：剩余 canonical 写入收尾（doctor/serve/models/SignalStore）+ `force_open` 默认值卫生（P1/P2），其后是 Orderbook 研究轨道。
3. **P0/P1 blocker**：无；首笔 HITL 订单不依赖 Sprint 2。
4. **禁止塞进 Sprint 2**：打开 R/R gate、bandit production selection、small_live regime-v2、任何 OMS/execution/PnL/risk 语义改动、live credentials、`config/small_live` 修改、Monte Carlo 之外的在线学习实现。
