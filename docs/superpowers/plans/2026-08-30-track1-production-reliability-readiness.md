# Track 1 — Production Reliability & Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 收口 M1 P5 连续 soak（独立 verifier + Post-P5 Readiness Audit），并完成 North Star Track 1 的 candidate-independent Production Hardening A 类项。

**Architecture:** 全部复用既有机制（`scripts/pilot_soak_daily_check.py`、`docs/audits/2026-08-28-p5-continuity/verifier.py`、`layer5_execution/oms.py`、`application/live_preflight.py`、`application/alerts/`），不重写；仅新增最小工程（TDD）。

**Tech Stack:** Python 3.11, pytest, 既有 sigforge 模块, git。

**Spec:** `docs/superpowers/specs/2026-08-30-sigforge-current-technical-direction.md`（Track 1）＋ `docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`（M1/§8/§9/§11/§12/§13）。

## Global Constraints

- 不改 Gate / evaluator / cost / evidence semantics；不改 Frozen Zone / Master Guide / M2 contract / P5 day-0。
- 不执行 live kill / flatten / watchdog drill；不真实交易；不 push/PR。
- P5：day-0 `2026-08-28T14:43:25Z` 固定；每 UTC 日仅一次正式日检；不回填；任一日失败 → FAIL-CLOSED。
- USER WIP 原样（不 stage/不 commit）；每个 major 模块独立 commit；TDD（先红后绿）。
- 不把 M2 / Research / live execution 纳入本 plan。

## File Structure

- `scripts/pilot_soak_daily_check.py`（既有；M1 日检，只读运行，不改）
- `docs/audits/2026-08-28-p5-continuity/verifier.py`（既有；独立 P5 verifier，只读运行，不改）
- `src/sigforge/layer5_execution/oms.py`（TCA 修复点，minimal modify）
- `tests/test_tca_reduce_only_close.py`（新建）
- `scripts/restart_recovery_evidence.py`（新建；dry-run 证据生成，非 live）
- `tests/test_restart_recovery_evidence.py`（新建）
- `src/sigforge/application/alerts/engine.py`（monitoring/alerting contract，extend）
- `tests/test_alerting_contract.py`（新建）
- `src/sigforge/application/live_preflight.py`（preflight 覆盖补强，extend）
- `tests/test_live_preflight_profile.py`（新建）
- `docs/audits/2026-08-30-credential-isolation-verification/`（新建 evidence）
- `docs/audits/2026-08-30-post-p5-production-readiness-audit/`（新建 evidence）

## Tasks

### Task 1: M1 — 08-30..09-03 P5 正式日检（运行类，非代码）

**Files:** `docs/audits/2026-08-28-p5-continuity/`（state/daily evidence 更新，由既有脚本写入）

**Interfaces:** 依赖 `scripts/pilot_soak_daily_check.py`（已有 CLI）；产出 `pilot_data/pilot/soak_daily_*.json`。

- [ ] **Step 1:** 当 UTC 进入对应日检窗口（08-30T00:00Z 起，每日一次），运行：
  `python scripts/pilot_soak_daily_check.py`
  预期：只读主网检查，orders/approvals=0，truth/recovery/reconciliation/flat/safety 全通过。
- [ ] **Step 2:** 校验 evidence 文件存在且时间戳为当日（不提前生成、不回填）。
- [ ] **Step 3:** 更新 `p5_continuity_state.json`（qualifying/pending/failed/missing），
  运行既有 `verifier.py`，预期 `problems=[]`。
- [ ] **Step 4:** 独立 commit：`audit(ops): p5 day-N daily check PASS (YYYY-MM-DD UTC)`。

### Task 2: M1 — Post-P5 Production Readiness Audit（09-04 后）

**Files:**
- Create: `scripts/post_p5_readiness_audit.py`
- Create: `tests/test_post_p5_readiness_audit.py`
- Create: `docs/audits/2026-08-30-post-p5-production-readiness-audit/report.md`（由脚本生成）

**Interfaces:** Consumes `p5_continuity_state.json` + 7 份日检 evidence；Produces `audit.json`（7-day PASS、verifier PASS、readiness 判定）。

- [ ] **Step 1 (RED):** 写失败测试

```python
def test_audit_requires_seven_qualifying_days(tmp_path):
    from post_p5_readiness_audit import audit_p5
    state = {"qualifying_days": ["2026-08-28", "2026-08-29"], "failed_days": [], "missing_days": []}
    out = audit_p5(state)
    assert out["verdict"] == "INCOMPLETE"  # only 2 days
```

- [ ] **Step 2:** `pytest tests/test_post_p5_readiness_audit.py -q` → 预期 FAIL（模块不存在）。
- [ ] **Step 3 (GREEN):** 实现 `audit_p5(state)`：要求 qualifying==7、failed/missing==[]、无 backfill 标记；否则 `INCOMPLETE`；脚本生成 `audit.json`。
- [ ] **Step 4:** `pytest ... -q` → PASS。
- [ ] **Step 5:** Commit：`audit(prod): post-p5 production readiness audit runner + tests`。

### Task 3: TCA — reduce-only close 的 close-fee None 限制（最小修复）

**Files:**
- Create: `tests/test_tca_reduce_only_close.py`
- Modify: `src/sigforge/layer5_execution/oms.py`（`execute_reduce_only_close` 的 TCA 记录路径；minimal）

**Interfaces:** Consumes `OMS.execute_reduce_only_close`（既有签名）＋ fake exchange（`layer5_execution/exchange/fake.py`）；Produces TCA 记录中 `realized_fee_bps`（有 fee 数据时非 None；无数据时保持 None=UNKNOWN，不静默归零）。

- [ ] **Step 1 (RED):**

```python
def test_reduce_only_close_records_realized_fee_when_known():
    # 使用 fake exchange 填充一笔 reduce-only close；fee 已知时 TCA 必须记录非 None。
    from sigforge.layer5_execution.oms import OMS
    oms = OMS(repository=..., exchange=fake, ...)  # 按现有构造方式
    result = oms.execute_reduce_only_close(symbol="BTC/USDT", qty=Decimal("0.001"), reason="test")
    assert result["tca"]["realized_fee_bps"] is not None
```

- [ ] **Step 2:** 运行 → 预期 FAIL（当前为 None 或路径缺记录）。
- [ ] **Step 3 (GREEN):** 在 close 完成路径补记 realized fee（读取 exchange 返回的 fee 字段；无 fee 数据时保留 None，不做 0 推断）。
- [ ] **Step 4:** 运行 → PASS；确认不触碰 cost/Gate 语义。
- [ ] **Step 5:** Commit：`fix(exec): record realized close fee for reduce-only close (UNKNOWN stays None)`。

### Task 4: restart/recovery — dry-run evidence runner

**Files:**
- Create: `scripts/restart_recovery_evidence.py`
- Create: `tests/test_restart_recovery_evidence.py`
- Create: `docs/audits/2026-08-30-restart-recovery-evidence/evidence.json`

**Interfaces:** dry-run（非 live）：启动→truth→venue 3/3→reconciliation=0 的可重复证据生成；Produces JSON。

- [ ] **Step 1 (RED):** `test_dry_run_reports_reconciliation_zero()` → 预期 FAIL（模块不存在）。
- [ ] **Step 2:** 实现 `run_dry_recovery_evidence()`：调用既有 startup/truth/venue/reconciliation 只读检查并记录结果；失败项 → evidence `ok=false`。
- [ ] **Step 3:** 运行脚本生成 evidence；`pytest` PASS。
- [ ] **Step 4:** Commit：`audit(prod): restart/recovery dry-run evidence runner + tests`。

### Task 5: monitoring / alerting contract

**Files:**
- Create: `tests/test_alerting_contract.py`
- Modify: `src/sigforge/application/alerts/engine.py`（extend：contract 校验入口）
- Create: `docs/audits/2026-08-30-alerting-contract/contract.json`

**Interfaces:** Consumes `alerts.engine`；Produces `contract.json`（必选 alert 类别清单）+ 校验函数。

- [ ] **Step 1 (RED):** `test_contract_requires_heartbeat_and_kill_alert()` → FAIL。
- [ ] **Step 2 (GREEN):** 实现 `validate_alert_contract(config)`：heartbeat、reconciliation、flat、venue、safety 类别必须存在；缺 → 失败列表。
- [ ] **Step 3:** PASS；生成 contract.json（真实类别，不新增生产 alert）。
- [ ] **Step 4:** Commit：`feat(ops): alerting contract validation + evidence`。

### Task 6: live preflight coverage（目标 profile）

**Files:**
- Create: `tests/test_live_preflight_profile.py`
- Modify: `src/sigforge/application/live_preflight.py`（补 target-profile 检查）

**Interfaces:** Consumes `live_preflight.run_preflight(profile)`；Produces 覆盖矩阵（profile/backend/safety/HITL/risk limits/credential isolation 全在列）。

- [ ] **Step 1 (RED):** `test_preflight_covers_target_profile_invariants()` → FAIL（缺项）。
- [ ] **Step 2 (GREEN):** 补 `_check_target_profile()`（引用既有 `_check_isolation_config`/`_check_risk_rule_limits`，不新建语义）。
- [ ] **Step 3:** PASS；Commit：`feat(ops): live preflight target-profile coverage + tests`。

### Task 7: credential isolation audit / verification（只读）

**Files:**
- Create: `scripts/credential_isolation_verify.py`
- Create: `tests/test_credential_isolation_verify.py`
- Create: `docs/audits/2026-08-30-credential-isolation-verification/report.md`

**Interfaces:** 只读校验 profile/环境变量隔离（不打印 secret）；Produces PASS/FAIL 矩阵。

- [ ] **Step 1 (RED):** `test_verify_requires_no_secret_leak()` → FAIL。
- [ ] **Step 2 (GREEN):** 实现：检查目标 profile 的 key 来源 env/config 隔离、不在日志/evidence 出现；只返回布尔与长度。
- [ ] **Step 3:** 运行生成 evidence；PASS；Commit：`audit(prod): credential isolation verification evidence`。

## Commit Boundaries

Task 1–2（M1 P5）→ 各自独立 commit；Task 3–7（Hardening）→ 每任务独立 commit；本 plan 执行时不合并。

## Explicit Exclusions

live kill / live flatten / watchdog live drill；真实交易；Gate/evaluator/cost/evidence-semantics 修改；M2 任何改动；Master Guide / Frozen Zone / P5 day-0 修改；push/PR。

## Execution Prerequisites

人工批准本 plan；P5 日检按其既有机制独立运行（不依赖本 plan 批准）；TCA/alert/preflight 均为 dry-run/test 级，不触达 live 账户。
