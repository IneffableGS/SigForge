# Small-Capital Live Safety Closure — Implementation Plan (Rev. 2, post pre-implementation review)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans
> to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Close the two live-safety holes identified by the Mainline Readiness
Audit (HEAD `7b1744b`): (1) wire the EXISTING Risk Rule Engine
(`RiskStateService.refresh → evaluate_and_enact → apply_risk_action`) into the
trading runtime as a periodic, fail-closed auto-HALT loop; (2) enable
`protector_stops_v0` in `small_live` / `soak_demo`; (3) enforce both via the
live preflight gate. No new risk-judgement/kill path, no Frozen Zone semantics
change.

**Architecture (Rev. 2 — pre-implementation review applied):**

- **A — Use the existing Risk Rule Engine; NO second risk/kill path.**
  The periodic task only orchestrates:
  `refresh(require_trusted=True)` → `RiskRuleConfig.from_limits(risk yaml)` →
  `RiskStateService.evaluate_and_enact(...)` → existing `evaluate_risk` /
  `apply_risk_action` enact existing Kill/Flatten semantics.
  `RiskStateService` remains the only risk-action caller.
- **A-wiring gap (verified in review):** `RiskGuard.risk_rules_v0` /
  `risk_decision_provider` are NOT currently wired (pipeline constructs
  `RiskGuard` without them; `risk_rules_v0` has no settings field). The plan
  therefore wires the EXISTING hooks: pipeline gains `risk_rules_v0` +
  `risk_decision_provider` pass-through; factory constructs ONE
  `RiskStateService` and injects `latest_decision` as the provider; the
  periodic task reuses that instance.
- **B — Kill source:** delegated to `apply_risk_action`, which already uses
  `source="auto:risk"` (HALT) / `"auto:risk_unrecoverable"` (EMERGENCY) — both
  match `_CONFIRM_OPTIONAL_PREFIXES` (`auto:`). We never pass a manual source
  and never use `risk_halting_auto`. No change to `risk/actions.py`.
- **C — Single authoritative threshold source = risk yaml.** Daily loss =
  `max_daily_loss_pct = 0.03` (% of day-start equity), drawdown =
  `max_drawdown_pct = 0.10` — both via `RiskRuleConfig.from_limits(risk yaml)`.
  `capital_thin_limits.max_daily_loss_percent (0.10, % of live_capital_max_usdt
  = 200 → 20 USDT)` is a DIFFERENT gate (LIVE thin-capital constraint) and is
  NOT used as the automatic daily-loss HALT threshold. `capital_thin_limits`
  values/semantics are not modified. See §"C 双口径说明".
- **D — Trusted fail-closed:** `refresh(require_trusted=True)`; catch
  `RiskStateUntrustedError` → audit + skip; any refresh/evaluate/enact
  exception → audit + skip. Untrusted/error NEVER auto-HALT (no false kills).
- **E — Periodic wiring:** add `run_periodic_risk_halting(sf)` to the existing
  ledger/fill-recovery/truth-healing task block in `app.py` lifespan
  (`asyncio.create_task` + shutdown cancellation); sync
  refresh/evaluate/enact via `asyncio.to_thread`; trading profile only;
  `risk_check_interval_sec >= 10` (default 300); never blocks serve-trading
  startup.

**Tech Stack:** Python 3.11, pydantic settings, pytest, asyncio; existing
RiskStateService / RiskRuleConfig / apply_risk_action / KillSwitch /
RiskGuard hooks.

**Baseline:** `master` @ `7b1744b` (clean). No commit until approved.

---

## Verified contracts (read-only review, 2026-08-08)

- `RiskStateService.refresh(require_trusted=True) -> RiskSnapshot`; raises
  `RiskStateUntrustedError` when truth/venue untrusted; snapshot persisted even
  when untrusted. `evaluate_and_enact(snapshot, RiskRuleConfig, kill_switch,
  emergency_flatten)` → `evaluate_risk` + `apply_risk_action` (the ONLY
  Kill/Flatten caller; `source="auto:risk"`).
- `RiskSnapshot`: `daily_pnl_usdt`, `daily_pnl_pct`, `drawdown_pct`,
  `day_start_equity_usdt`, `peak_equity_usdt`, `trusted`, `degraded`, `mode`,
  `sources`, `error`. UTC-midnight day boundary; day-start/peak carried
  intra-day, reset cross-day.
- `RiskRuleConfig.from_limits(risk yaml)`: `max_daily_loss_pct=0.03`,
  `max_drawdown_pct=0.10`, `max_position_pct=0.08`, etc.
- `RiskGuard(risk_rules_v0=..., risk_decision_provider=...)` — hook exists
  (guard.py L49-62, L263-267) but **not currently wired**; must be wired.
- `KillSwitch.trigger` idempotent (HALTED→HALTED no-op); manual sources need
  confirm, auto:`*` sources skip.
- `capital_thin_limits.max_daily_loss_percent=0.10` (of live_capital_max_usdt)
  vs risk yaml `max_daily_loss_pct=0.03` (of day-start equity) — different
  bases, different roles (see C 双口径说明).

## C 双口径说明（防混淆，写死进实现与测试）

| 配置 | 值 | 基准 | 职责 |
|---|---|---|---|
| risk yaml `max_daily_loss_pct` | 0.03 | day-start equity | **Risk Rule Engine 自动日亏 HALT 阈值（唯一权威）** |
| risk yaml `max_drawdown_pct` | 0.10 | daily peak equity | **Risk Rule Engine 自动回撤 HALT 阈值（唯一权威）** |
| `capital_thin_limits.max_daily_loss_percent` | 0.10 | `live_capital_max_usdt`(200) | **LIVE 薄资本门禁**；不定义 Risk Rule Engine daily-loss threshold |

`RiskRuleConfig.from_limits` 只读 risk yaml；实现与测试一律不得引用
`capital_thin_limits.max_daily_loss_*` 作为 HALT 阈值。`capital_thin_limits`
数值与语义保持原样。

## Tasks

### Task 1: settings flags + profile enablement

**Files:** `src/sigforge/core/config/settings.py`, `config/small_live/sigforge.yaml`,
`config/soak_demo/sigforge.yaml`, `tests/test_settings.py`,
`tests/test_small_live_config.py`, `tests/test_config_soak_demo.py`

- [ ] **Step 1 (RED):** tests assert `ExecutionSettings` gains
  `risk_halting_v0` (default False), `risk_rules_v0` (default False),
  `risk_check_interval_sec` (default 300, ≥10); small_live/soak_demo enable
  `risk_halting_v0: true`, `risk_rules_v0: true`, `protector_stops_v0: true`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3 (GREEN):** add fields (defaults OFF) + enable flags in both YAMLs.
- [ ] **Step 4:** run config/settings tests → PASS.

### Task 2: wire existing Risk Rule Engine into runtime (A + B + D + E)

**Files:** `src/sigforge/layer5_execution/pipeline.py` (pass-through),
`src/sigforge/application/factory.py` (RiskStateService instance + provider
wiring), `src/sigforge/application/trading_runtime.py`
(`should_run_risk_halting` / `run_periodic_risk_halting`),
`src/sigforge/api/app.py` (lifespan task), `src/sigforge/audit/logger.py`
(`log_risk_halting`), `tests/test_risk_halting_runtime.py` (new)

- [ ] **Step 1 (RED):** write tests:
  - `should_run_risk_halting`: False when `risk_halting_v0` off / analysis
    profile / interval not elapsed; True when trading + on + elapsed.
  - `run_periodic_risk_halting`: **rule-engine** verdicts (NOT hand-rolled
    thresholds): trusted + daily loss breach → `evaluate_and_enact` produces
    HALT via `apply_risk_action` (kill triggered, source inside actions =
    `auto:risk`); trusted + drawdown breach → HALT; below threshold → no-op;
    `RiskStateUntrustedError` → audit + skip (no kill); refresh/evaluate/enact
    exception → audit + skip; already-HALTED → idempotent no-op; interval
    throttling (no re-run within interval); audit fields present.
  - `RiskGuard` wiring: with `risk_rules_v0` + provider, `latest_decision`
    feeds RiskGuard open-blocking (existing hook behavior).
- [ ] **Step 2:** run → FAIL (functions/hooks unwired).
- [ ] **Step 3 (GREEN):**
  - pipeline: add `risk_rules_v0: bool = False` +
    `risk_decision_provider: Callable | None = None` params → pass to
    `RiskGuard(...)` (existing hook, no semantic change).
  - factory: `SigForgeApp` gains `config_dir: Path = Path("config")` field
    (set at build — currently absent); construct ONE
    `RiskStateService(repository, exchange, symbols=...)`;
    wire provider `service.latest_decision`; store on app
    (`sf.risk_state_service`) for the periodic task.
  - trading_runtime: `should_run_risk_halting(sf)` (flag + trading profile +
    interval via persisted last-run timestamp);
    `run_periodic_risk_halting(sf)`: skip if off; `to_thread` refresh
    (`require_trusted=True`); `RiskRuleConfig.from_limits(load_risk_limits(
    ConfigCenter(sf.config_dir)))` — `from_limits` takes the parsed
    `sigforge_risk.yaml` dict (`ConfigCenter(sf.config_dir).load(
    "sigforge_risk")`); `kill_switch=KillSwitch(repository)` (same pattern as
    pipeline L257; RiskGuard does not expose a kill_switch attribute);
    `emergency_flatten` from pipeline when available, else None;
    `service.evaluate_and_enact(snapshot, config, kill_switch=..., emergency_flatten=...)`; catch
    `RiskStateUntrustedError` + generic exceptions → `log_risk_halting`
    audit + skip.
  - app.py: schedule in the existing periodic block (trading profile only),
    `asyncio.create_task` + shutdown cancellation.
- [ ] **Step 4:** run risk-halting + ledger/truth-healing periodic regression →
  PASS.

### Task 3: preflight / safety gates

**Files:** `src/sigforge/application/live_preflight.py`,
`tests/test_live_preflight.py`

- [ ] **Step 1 (RED):** preflight FAILS when `protector_stops_v0` /
  `risk_halting_v0` / `risk_rules_v0` off (tmp config); FAILS when risk yaml
  daily-loss/drawdown limits absent; PASSES with small_live (post Task 1).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3 (GREEN):** add the three flags to `REQUIRED_SAFETY_FLAGS` + a
  `risk_rule_limits` check (risk yaml `max_daily_loss_pct > 0` and
  `max_drawdown_pct > 0`).
- [ ] **Step 4:** run preflight tests + `admin live-preflight` smoke → PASS.

### Task 4: regression + demo soak verification

- [ ] Targeted (Task 1–3) + WP-08 + `test_risk_state_*` + `test_risk_rules*`
  + `test_kill_switch*` + full pytest (A/B the 4 known baseline/flakes).
- [ ] ruff changed files; `git diff --check`.
- [ ] Demo soak read-only smoke: `/health` truth=True; heartbeat fresh; no
  restart; no real trade.
- [ ] Report; STOP for commit approval.

## Files

- Modify: `src/sigforge/core/config/settings.py`,
  `src/sigforge/layer5_execution/pipeline.py`,
  `src/sigforge/application/factory.py`,
  `src/sigforge/application/trading_runtime.py`,
  `src/sigforge/application/live_preflight.py`, `src/sigforge/audit/logger.py`,
  `src/sigforge/api/app.py`, `config/small_live/sigforge.yaml`,
  `config/soak_demo/sigforge.yaml`, `tests/test_settings.py`,
  `tests/test_small_live_config.py`, `tests/test_config_soak_demo.py`,
  `tests/test_live_preflight.py`
- Create: `tests/test_risk_halting_runtime.py` (new), this plan.
- **Not modified:** `risk/actions.py`, `risk/risk_rules.py`,
  `safety/kill.py`, Safety State Machine, OMS, Truth, Execution Lifecycle,
  `capital_thin_limits` values, NSSM, Scheduled Tasks, `.env`, credentials,
  `data/soak_testnet_v2`.

## TDD test matrix (Task 2)

| Case | Expectation |
|---|---|
| flag off | no run |
| interval throttling | no re-run within interval |
| trusted + daily loss | existing rule verdict → HALT via `apply_risk_action` (kill, source `auto:risk`) |
| trusted + drawdown | existing rule verdict → HALT |
| below threshold | no-op (ALLOW/WARN) |
| `RiskStateUntrustedError` | audit + skip, no kill |
| refresh/evaluate/enact exception | audit + skip, no kill |
| already HALTED | idempotent no-op |
| source | `auto:risk` (inside actions), never manual / `risk_halting_auto` |
| `latest_decision` / RiskGuard | provider wired; open-blocking uses persisted decision when `risk_rules_v0` on |
| audit fields | reason/source/rule_id/snapshot summary recorded |

Rule-engine semantics are NOT modified to make tests pass.

## Risks & rollback

| Risk | Mitigation |
|---|---|
| False HALT on untrusted data | `require_trusted=True` + exception → audit+skip (never false-kill) |
| Duplicate/rapid kills | KillSwitch idempotent; interval ≥10s |
| Periodic task breaks startup | exceptions caught+audited; never blocks serve-trading |
| Config drift (flags off in live) | preflight REQUIRED_SAFETY_FLAGS |
| Wiring regression (provider) | TDD pins `latest_decision`/RiskGuard hook; no new logic |
| Frozen Zone violation | only reads snapshot + triggers existing action layer; no state-machine/OMS/Truth change |

Rollback: set flags false → behavior off (code defaults OFF); kill state
reversible via existing `admin resume`; per-slice `git revert`; no new schema
or migration.
