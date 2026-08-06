# First-Live Bootstrap Safety Revision — Implementation & Commit Report

**Date:** 2026-08-06
**Branch:** `codex/small-live-experiment`
**Scope:** R1-B Durable Execution Reservation · R2-A Verified Release Proof ·
Late-fill / Recovery Fill Lifecycle Reconciliation · I1–I13
**Status:** READY_FOR_COMMIT（≠ READY_FOR_LIVE）· 已提交，未 push/merge

---

## 1. Commits（相对 baseline `fb8ee3e`）

| Commit | 内容 |
|---|---|
| `4c47ee9` | `feat(safety): add durable execution reservation`（`execution_reservation.py` + `tests/test_execution_reservation.py`） |
| `dbea9c6` | `feat(bootstrap): enforce atomic confirm, verified release proof, and unified fill reconciliation`（其余 8 个允许文件） |
| `cb09d27` | `fix(bootstrap): reject future-dated release proof timestamps`（proof 新鲜度硬化） |

拆分说明：因共享测试文件与跨文件依赖闭包（pipeline↔first_live_bootstrap↔fill_recovery↔release_proof 互引、release 签名变更迫使 admin/trade_service 同步），无法在不产生“不绿中间树”的前提下拆成 4 个独立 commit；按“不要强行拆”收敛为 3 个逻辑 commit。`test_execution_reservation.py` 中依赖 pipeline hook 的 OMS 测试移入 `test_first_live_bootstrap.py`（覆盖不变）。

## 2. 实现摘要

### R1-B Durable Execution Reservation（I12）
- `execution_reservations(approval_id PRIMARY KEY, status reserved|executed, ...)`；`acquire` = `BEGIN IMMEDIATE + INSERT OR IGNORE`，多线程/多进程恰一成功；`mark_executed` 仅限 reserved 状态；`clear` 仅人工（operator+reason+audit）；无任何自动 clear。
- `pipeline.confirm_and_execute` 顺序：approval/bootstrap validation → **reservation acquire（失败 DENY，绝不进 OMS）** → RiskGuard.pre → ExecutionQuote → RiskGuard.post → OMS；成功后 `mark_executed`。
- 机械证据：2/4/8-way 线程恰 1、2 真实 subprocess 恰 1、stale snapshot 拒绝、crash/restart 持久、`reservation_success_count==1` 且 `oms_execution_count==1`（OMS spy）。

### R2-A Verified Release Proof（I13）
- `ReleaseProofService` 复用现有 truth/reconciliation/local order/fill + venue 只读查询；verdict `VERIFIED_NO_FILL_NO_ORDER | UNKNOWN`；UNKNOWN/timeout/API unavailable/order/position UNKNOWN 一律 DENY（“没发现订单 ≠ 证明没订单”）。
- `release(auth_id, proof, operator, reason)`：proof 机械绑定 verdict/auth_id/symbol/correlation_id，新鲜度 ≤5min、未过期、7 项 evidence 全真；reason 仅 audit；reason-only 彻底禁止。
- **硬化（cb09d27）**：拒绝未来 `generated_at`（允许 ≤60s 时钟偏差）。

### Late-fill / Unified Fill Reconciliation
- 所有真实 fill 来源（`pipeline._record_fill` 与 `FillRecovery.recover_order`）在 `oms.record_fill` 成功后进入同一个 `reconcile_after_fill`。
- `IN_FLIGHT + fill → CONSUMED`（partial 也立即）；`AUTHORIZED + late fill → INVALIDATED(permanent)`；consumed/invalidated 终态；UNKNOWN 不变更；linkage 缺失/歧义 → audit + fail-closed；幂等。

## 3. 测试证据

- `tests/test_execution_reservation.py`：11 passed（I12 并发/进程/崩溃矩阵）
- `tests/test_release_proof.py`：29 passed（I13 valid=1 + 拒绝矩阵含 future generated_at）
- `tests/test_first_live_bootstrap.py`：70 passed（lifecycle/CLI/late-fill R1–R10/crash 12 场景/普通路径/OMS spy）
- 定向回归（approval/kill/truth/quote/risk/thin-capital/native-recovery/outcome/ops-gate/profile）：217 passed
- Full pytest（提交后重跑）：**2631 passed / 2 failed / 13 skipped / 3 deselected**
  - `test_phase13_accumulate::test_heartbeat_schema_fields_present`：隔离复现失败——Phase13 独立 accumulator 数据漂移（硬编码 `C1_remaining==210` vs 实时 205→206），diff 不含 phase13 文件 → 环境性。
  - `test_ccxt_registry::test_register_ccxt_sources_fetches_snapshot`：全量网络 timeout，隔离通过 → 环境性。

## 4. 安全边界

- 禁改区（factory/oms/exchange/ops_gate/contracts/repository/approval/store/config/small_live/data）相对 `fb8ee3e` 零 diff。
- canonical/Phase10 hash MATCH；`data/small_live/sigforge.db` mtime 未变；`data/soak_testnet` 无写入。
- `force_open=false` 未动；ops_gate verdict 仍 `no_go`；50 samples / 14d soak / live_alpha 语义未动；cap 4→5 未动；BTC candidate 未动。

## 5. Live-Readiness Blockers（人工/运营项，非代码缺陷）

1. Kill switch 仍 HALTED（`safety_state=halted, kill_switch=true`）——需人工 resume（独立授权）。
2. 账户权益 0 USDT——需充值 [100,200]。
3. 首笔 ≤4 USDT cap 与 Binance USDT-M venue min 5 USDT 冲突未决。
4. ops-gate Phase2 仍 no_go；bootstrap exception 是唯一首笔准入路径，但**尚未在真实 small_live profile 上演练**（request/authorize/status 只跑过 tmp 环境）。
5. 无真实信号（候选 10/10 HOLD，event_risk regime + 数据源降级）。
6. 候选标的缺 ml-direction 产物（仅 BTC/ETH 有）。

## 6. 结论

- 代码/安全层：**READY_FOR_COMMIT（已提交）**。
- 系统层：**NOT_READY_FOR_LIVE**——Live Review 前必须由人工逐项裁决 §5 的 blockers；在全部通过前禁止任何真实/testnet 订单。

---

CODE MODIFIED: YES（3 commits，仅允许文件）· PUSH: NO · MERGE: NO · LIVE/ TESTNET TRADE: NO · FUNDING: NO · RESUME: NO
