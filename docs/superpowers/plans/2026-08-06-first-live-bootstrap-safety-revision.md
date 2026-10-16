# First-Live Bootstrap Safety Revision — Implementation Plan

**Date:** 2026-08-06
**Worktree:** `D:\SigForge\.worktrees\small-live-experiment` (branch `codex/small-live-experiment`)
**Baseline commits:**
`350b8b2` module · `d4f77a8` wiring · `476b260` cli · `fb8ee3e` test matrix
**Approved design:** Safety Revision / Remediation Design（R1-B Durable Execution Reservation ＋ R2-A Release Evidence Proof ＋ Late-fill 加固）
**Status:** PLAN ONLY — 等待审阅，未开始实现（不写 src/config/db）

---

## 0. Scope & Hard Boundaries

### 本轮新增/修改（仅这些）

| 文件 | 动作 | 职责 |
|---|---|---|
| `src/sigforge/application/execution_reservation.py` | 新增 | R1-B：durable reservation（acquire/mark_executed/get/clear，SQLite 原子，audit） |
| `src/sigforge/layer5_execution/pipeline.py` | 修改 | `confirm_and_execute` 前置 reservation acquire；成功后 `mark_executed`；`_record_fill` late-fill 加固 |
| `src/sigforge/layer5_execution/recovery/release_proof.py` | 新增 | R2-A：ReleaseProof 生产（复用现有 truth/recovery/reconciliation + venue 只读查询） |
| `src/sigforge/application/first_live_bootstrap.py` | 修改 | `release(proof, operator, reason)`：proof 机械校验，reason 仅 audit |
| `src/sigforge/cli/admin.py` | 修改 | `reservation-status / reservation-clear`；`bootstrap-release --proof` |
| `tests/test_execution_reservation.py` | 新增 | I12 / reservation 矩阵 |
| `tests/test_release_proof.py` | 新增 | I13 / proof 矩阵 |
| `tests/test_first_live_bootstrap.py` | 修改 | late-fill、crash/restart 矩阵、I1–I13 汇总 |
| `docs/superpowers/plans/2026-08-06-first-live-bootstrap-safety-revision.md` | 本文件 | plan |

### 禁改区（零 diff）

`application/factory.py` · `layer5_execution/oms.py` · `layer5_execution/exchange/*` ·
`layer7_evolution/alpha/ops_gate.py` · `contracts/*` · `persistence/repository.py` ·
`approval.py` · `store.py` · `config/small_live/*` · Phase10 · Phase13 · claim ·
canonical · 现有 `data/*` · `data/soak_testnet/*`

### 禁止行为（整个实施期间）

`force_open=true` · 修改 RiskGuard 参数 · max_position_pct · leverage · capital band ·
thin-capital · daily loss · venue constraints · first-order cap 4→5 · BTC candidate ·
ops_gate verdict · 50 samples · 14d soak · live_alpha 统计语义 · funding · resume kill ·
创建真实 approval · confirm · live/testnet 真实订单 · push · merge

---

## 1. R1-B — Durable Execution Reservation（TDD）

### 1.1 模块规格（`execution_reservation.py`）

- 表：`execution_reservations(approval_id TEXT PRIMARY KEY, status TEXT NOT NULL, acquired_at TEXT NOT NULL, correlation_id TEXT, execution_id TEXT, updated_at TEXT)`，模块自有连接 `CREATE TABLE IF NOT EXISTS`（惰性，无既有表迁移）。
- 状态：`absent → reserved → executed`。`reserved` 由原子 acquire 建立；`executed` 由 `mark_executed` 写入。
- `acquire(approval_id, correlation_id) -> ReservationResult`：
  `BEGIN IMMEDIATE; INSERT OR IGNORE ... (status='reserved'); COMMIT`；rows affected==1 → success；==0 → already reserved（deny）。多线程/多进程由 SQLite 写锁串行。
- `mark_executed(approval_id, execution_id=None)`：reserved→executed（仅 reservation owner 路径调用）。
- `get(approval_id) -> Reservation | None`：状态查询（status/acquired_at/correlation_id/execution_id）。
- `clear(approval_id, *, operator, reason)`：**显式人工**删除/终结 reservation；要求 operator 非空＋reason 非空＋audit；`clear` 不是自动恢复机制。
- **绝无自动 clear**：crash / timeout / exception / network error / venue UNKNOWN / local UNKNOWN 一律保持 `reserved`。
- audit：acquire/mark_executed/clear 全写（approval_id, correlation_id, operator, reason, state transition）。

### 1.2 Batch 1 — RED（先证明 I12）

`tests/test_execution_reservation.py`（先写，确认失败）：

1. `test_acquire_then_get_reserved`（单线程基本路径）
2. `test_two_threads_same_approval_exactly_one_acquire`（真实 threading + SQLite）
3. `test_two_subprocesses_same_approval_exactly_one_acquire`（2 个真实 `subprocess`，各自独立连接，同一 DB 文件）
4. `test_stale_snapshot_acquire_denied`（陈旧视图下 acquire 仍被拒）
5. `test_barrier_controlled_race_exactly_one`（Barrier 同步后并发 acquire）
6. `test_four_way_acquire_exactly_one`
7. `test_eight_way_acquire_exactly_one`
8. `test_reservation_survives_crash_restart`（acquire 后新建连接/新实例 → 仍 reserved；第二次 acquire 拒绝）
9. `test_only_owner_completes_execution_lifecycle`（owner 可 mark_executed；非 owner 无法 acquire）
10. `test_second_confirm_never_reaches_oms`（pipeline 级：两个并发 confirm 同一 approval_id，OMS spy 计数 == 1）

关键断言（不是只断言 second==False）：

```python
assert reservation_success_count == 1
assert oms_execution_count == 1
```

### 1.3 最小实现 → GREEN

实现 `execution_reservation.py`（自有 SQLite 连接；`INSERT OR IGNORE` 原子 acquire；无自动 clear）＋ `pipeline.confirm_and_execute` hook（见 §2）。运行 Batch 1 → 全绿。

---

## 2. R1 pipeline hook（`confirm_and_execute`）

### 2.1 前置语义（严格执行顺序）

```text
bootstrap/approval validation
        ↓
execution reservation acquire（approval_id 唯一）
        ↓
失败 → DENY（OrderResult success=False），绝不进入 OMS
        ↓
现有 RiskGuard.pre
        ↓
现有 ExecutionQuote
        ↓
现有 RiskGuard.post
        ↓
现有 OMS execution
```

`reservation ≠ authorization ≠ risk approval ≠ order ≠ fill`——它只表达「该 approval_id 当前只有一个执行进程拥有执行权」。

### 2.2 Reservation 生命周期

```text
absent → acquire → reserved →（执行成功）→ executed
```

crash/timeout/exception/network/UNKNOWN 一律保持 `reserved`，交由 recovery/reconciliation/人工流程；`admin reservation-clear`（operator+reason+audit）是唯一显式出路。

### 2.3 RED（并入 Batch 1）

- `test_confirm_acquire_failure_denies_before_oms`
- `test_confirm_success_marks_executed`
- `test_ordinary_approval_single_confirm_unchanged`（无 bootstrap intent 的普通 confirm 行为不变）
- `test_ordinary_approval_double_confirm_now_denied_at_reservation`（修复性行为：第二次 confirm 提前拒绝）

### 2.4 最小实现 → GREEN

- `pipeline.confirm_and_execute` 顶部（现有 bootstrap validate 之后、`approval_manager.confirm` 之前）：
  `reservation.acquire(approval_id, correlation_id)`；失败 → 返回 `OrderResult(success=False, message="execution reservation denied")`。
- 执行成功后（`_after_execution`/`_record_fill` 完成路径）`reservation.mark_executed(approval_id, execution_id=...)`。
- `repository is None` 时保持原行为（不改变无 repo 场景语义）。

---

## 3. R2-A — Release Evidence Proof（TDD）

### 3.1 模块规格（`release_proof.py`）

`ReleaseProofService` 复用现有事实模型（`execution_truth_state` / native-recovery 报告字段 / `execution_fills` / `oms_orders` / adapter 只读查询），不创建第二套 recovery：

```python
ReleaseProof(
    verdict="VERIFIED_NO_FILL_NO_ORDER",   # 或 "UNKNOWN"
    auth_id=..., symbol=..., generated_at=..., expires_at=...,
    evidence={
        "truth_verified": True,
        "reconciliation_pass": True,
        "opens_blocked": False,
        "local_order_absent": True,
        "local_fill_absent": True,
        "venue_order_absent": True,
        "venue_position_verified": True,
    },
)
```

字段以项目现有 truth/recovery/reconciliation 数据结构为准（复用 `execution_truth_state` 的
`truth_verified/reconciliation_pass/opens_blocked/sev1_count/recover_count/symbols_synced`；
本地事实用 `execution_fills`/`oms_orders`；venue 用 adapter 只读 `fetch_open_orders` /
`query_order` / `fetch_position_size`）。

### 3.2 Proof 有效性（全部 AND）

```text
verdict == VERIFIED_NO_FILL_NO_ORDER
AND auth_id == 当前 auth_id
AND symbol == 当前 symbol
AND generated_at 有效
AND expires_at > now
AND expires_at - generated_at <= 300 秒
AND truth verified AND reconciliation pass
AND local order absent AND local fill absent
AND venue order absent AND venue position 可证明安全
```

任一条件无法证明（UNKNOWN / timeout / API unavailable / partial response / position UNKNOWN /
reconciliation incomplete / truth mismatch / recovery mismatch / order unknown / fill unknown）：
**DENY，保持 in_flight**。原则：`没有发现订单 ≠ 证明没有订单`。

### 3.3 Batch 2 — RED（先证明 I13）

`tests/test_release_proof.py`（先写，确认失败）：

**允许 release：**
- `test_valid_fresh_proof_allows_release`（VERIFIED_NO_FILL_NO_ORDER、正确 auth_id/symbol、新鲜）

**必须拒绝（逐项，断言 `in_flight` 保持、绝不 authorized）：**
- missing proof · invalid proof（verdict 非 VERIFIED）· expired proof（expires_at < now）·
  freshness 超 5 分钟 · wrong auth_id · wrong symbol · wrong correlation_id ·
  truth false · reconciliation false · local order exists · local fill exists ·
  venue order exists · venue UNKNOWN · venue API timeout · venue API unavailable ·
  position UNKNOWN · recovery mismatch · reason-only（无 proof）

### 3.4 最小实现 → GREEN

`release_proof.py`（只读探针 + 复用 truth 状态；产出 proof JSON）+ `first_live_bootstrap.release`
机械校验（§4）。运行 Batch 2 → 全绿。

---

## 4. first_live_bootstrap.release 改造

```python
release(
    proof: ReleaseProof,
    operator: str = "",
    reason: str = "",       # 仅 audit
) -> dict
```

- 拒绝 reason-only release（无 proof → `BootstrapDenied`）。
- 机械校验：`proof.verdict / auth_id / symbol / freshness(≤5min, 未过期) / evidence` ＋ 当前状态 `in_flight`。
- `reason` 只写入 audit（`release_reason` 字段保留，但不再参与授权）。
- 拒绝：过期 proof、错 auth_id、错 symbol、UNKNOWN、缺字段、人工 reason 替代 proof。

**RED（并入 Batch 2）**：`test_release_reason_only_denied`、`test_release_with_proof_allows`、
`test_release_expired_proof_denied`、`test_release_wrong_auth_symbol_denied`。

---

## 5. Late-fill 加固（`_record_fill`）

```text
in_flight + fill  → consumed（正常）
authorized + late fill → invalidated + audit（加固）
```

- 绝不把 `authorized + late fill` 重新变成 `authorized → in_flight → 第二笔 bootstrap order`。
- 实现：`_record_fill` 的 consume hook 中，若 intent 携带 auth_id 且当前状态为 `authorized`（release 后迟到 fill）→ `invalidate(auth_id, reason="late fill after release")`（audit）。

**RED（并入 Batch 3）**：`test_late_fill_after_release_invalidates_and_audits`、
`test_late_fill_never_reauthorizes_second_claim`（invalidated 后 claim/request 全拒）。

---

## 6. Crash / Restart 真实矩阵（SQLite + subprocess）

至少真实 SQLite ＋ `subprocess`（子进程对同一 DB 执行 claim/acquire 后退出）：

1. claim 后 crash → restart：in_flight 持久；claim 拒；release 仅凭 proof。
2. approval created 后 crash：approval pending 持久；confirm 可（reservation 未占）。
3. reservation 后 crash：reserved 持久；第二次 acquire 拒；人工 clear（凭 recovery 证明）后恢复。
4. venue submitted 后 crash：confirm 拒；release 拒（venue order 存在）；fill 后 consume。
5. venue filled、本地未写：recovery 补录 fill → consume。
6. venue rejected：无 fill；凭 proof release。
7. venue UNKNOWN：fail-closed（confirm/claim/release 全拒）。
8. network partition：release 拒（proof 无法新鲜生成）；reservation 保持。
9. delayed fill：release 前到达 → consume；release 后迟到 → invalidated（加固）。
10. partial fill：立即 consumed。
11. recovery 后发现 fill：consume。
12. recovery 后证明无 order/fill：凭 proof release → authorized。

每行断言：state / confirm / claim / release / consume / 是否人工 / 是否 fail-closed。

**RED（Batch 3）**：`tests/test_first_live_bootstrap.py` 增加 12 场景测试（复用真实 Repository/SQLite；
subprocess 场景用 `python -c` 子进程对同一 DB 做 claim/acquire 后退出）。→ 最小实现 → GREEN。

---

## 7. 普通交易回归（Batch 4）

证明无 bootstrap intent 时现有路径不变：

- approval create / confirm / reject / expiry（`test_approval*.py`）
- kill switch / truth / recovery / stale quote / RiskGuard / thin capital / venue constraints
  （`test_kill_switch.py` `test_execution_truth_*.py` `test_execution_quote_stale_gate.py`
  `test_capital_thin_limits_settings.py` `test_native_recovery_wiring.py` `test_outcome_lifecycle.py`）
- ops gate soft-block（`test_ops_gate_soft_block.py` `test_ops_gate_phases.py`）
- first-live lifecycle（`test_first_live_bootstrap.py`）
- 数据隔离 hash（canonical/phase10/claim 不变）

---

## 8. I1–I13 汇总断言

I1–I11 沿用既有测试；新增：

- **I12**：`tests/test_execution_reservation.py`（§1.2 十项）＋ pipeline 级 OMS spy 断言
  `reservation_success_count == 1` 且 `oms_execution_count == 1`。
- **I13**：`tests/test_release_proof.py`（§3.3 全部拒绝项断言 `in_flight` 保持）＋ release 机械校验单测。

---

## 9. Git 策略（执行阶段，本轮不 commit）

按建议拆 6 个 commit，每个 commit 前：

```text
targeted pytest → regression pytest → git diff --check
```

1. `feat(safety): add durable execution reservation`（模块＋Batch1 单测）
2. `feat(safety): enforce atomic confirm reservation`（pipeline hook＋OMS spy 测试）
3. `feat(bootstrap): require verified release proof`（release_proof＋release 改造＋Batch2）
4. `feat(bootstrap): invalidate on late fill`（_record_fill 加固＋测试）
5. `test(safety): add multi-process confirm race matrix`
6. `test(bootstrap): add release proof and crash matrix`

无 push / 无 merge。

---

## 10. Migration / Compatibility

- R1-B：新增 `execution_reservations` 表（惰性 `CREATE TABLE IF NOT EXISTS`），无既有表迁移。
- R2-A：`ReleaseProof` 为无状态 JSON；`bootstrap-release` 增加 `--proof` 必填。
- 普通单次 confirm 语义不变；双 confirm 由“放行”变为“reservation 拒绝”（修复性行为变化）。
- ops_gate / RiskGuard / cap / BTC / config 零变更；`force_open=false`；verdict 仍 `no_go`；
  live_alpha 生成链不变。

---

## 11. 最终 Gate（执行完成后输出，不能仅凭“测试绿”宣布完成）

```text
I12 = PASS / FAIL
I13 = PASS / FAIL
Concurrent confirm: threads=… processes=… max OMS executions=…
Release proof: valid=… invalid=… UNKNOWN=… expired=…
Crash/restart: PASS / FAIL
Ordinary path: PASS / FAIL
Forbidden-area diff: CLEAN / DIRTY
Full pytest: passed=… failed=… skipped=…
Final: READY_FOR_LIVE_REVIEW | BLOCKED
```

进入下一阶段的条件（全部满足）：
I12/I13 机械性质被真实测试证明（含多进程）· 禁改区 CLEAN · 普通路径无回归 ·
不依赖 adapter 幂等作为 approval 正确性保障 · release 不再接受 reason-only 授权 ·
crash/UNKNOWN 全部 fail-closed · 12 场景 crash/restart 矩阵通过。

---

**本轮状态：PLAN ONLY，等待审阅。未修改任何 src/config/db；未 commit/push/merge；未进行任何真实交易操作。**
