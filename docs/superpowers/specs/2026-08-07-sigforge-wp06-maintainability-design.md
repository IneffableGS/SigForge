# WP-06 Maintainability / Documentation Alignment / Minimal Abstraction Consolidation — Design

> **Status:** DRAFT — awaiting approval. No implementation may start before approval.
> **Date:** 2026-08-07
> **Baseline:** `master @ 334dab0` (WP-05)
> **Related:** `docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md`,
> `docs/superpowers/specs/2026-08-06-sigforge-post-audit-gap-closure-design.md`,
> `docs/superpowers/specs/2026-08-06-fill-id-design-review.md`

---

## 1. Context

WP-01 ~ WP-05 closed the P0/P1/P2 correctness, runtime, approval, Feishu and
observability gaps:

| WP | Commit | Scope |
| --- | --- | --- |
| WP-01 | `cc830c0` | Intent Submission Ledger, default-profile fail-closed |
| WP-02 | `725bb03` | Windows runtime baseline, heartbeat, /health, NSSM scripts |
| WP-03 | `ab907a4` | Approval atomicity, cross-process persistence, idempotency |
| WP-04 | `8c152b9` | Feishu callback adapter, signature, replay protection |
| WP-05 | `334dab0` | Runtime watchdog / alerting |

The code, tests and config moved ahead of several documents. WP-06 aligns the
documentation and closes only the **minimal, evidence-backed** maintainability
items. It is explicitly **not** a refactor and **not** a new trading feature.

## 2. Current Repository Evidence

### 2.1 Git / baseline

```text
HEAD = 334dab0776aa3b9b6d3675c37073318ebdb554a6 (wp05)
branch = master
working tree = phase13 pre-existing uncommitted changes only (untouched)
```

Phase13 working-tree files (must NOT be staged/committed/modified):
`scripts/_sigforge_launch.vbs`, `scripts/ops/daily_check.py`,
`scripts/ops/restart_drill.py`, `scripts/ops/run_scheduler.py`,
`scripts/phase13_health.py`, `scripts/phase13_register_cron.ps1`,
`src/sigforge/application/freqtrade_worker.py`, `src/sigforge/cli/sf.py`,
`src/sigforge/layer1_data/sources/web_scrape/obscura_client.py`,
`src/sigforge/layer2_forecast/training/kronos_runtime.py`,
`scripts/phase13_accumulate_hidden.ps1`, `src/sigforge/core/subproc.py`,
`docs/superpowers/plans/2026-08-05-small-capital-live-experiment-plan.md`.

### 2.2 Test baseline (WP-05, recorded)

```text
full: 2625 passed, 1 skipped, 5 deselected
known baseline issues (NOT caused by WP-05):
  - test_ccxt_registry.py::test_register_ccxt_sources_fetches_snapshot (network)
  - test_phase13_accumulate.py::test_heartbeat_schema_fields_present
    (data-dependent C1_remaining count assertion; no import/dependency link to WP-05)
```

### 2.3 Runtime facts (must be stated truthfully in docs)

- `sig-forge serve` starts: FastAPI + optional alert **watch loop**
  (analysis/scan only, emits no orders) + fill-ingest (freqtrade backend) +
  heartbeat writer. **There is no trading loop inside serve.**
- Startup Recovery / `ExecutionTruthStartup` is **not** wired into `serve`.
- NSSM service, reboot recovery, crash recovery, sleep/wake drills:
  **NOT VERIFIED** (WP-08).
- `config/` = `analysis` profile (live execution blocked by WP-01 validation);
  `config/soak_testnet/` = `trading` profile.

## 3. WP-06 Scope

1. **Documentation alignment** — bring audit/design/ops/README statements in
   line with WP-01 ~ WP-05 reality; record NOT VERIFIED items without
   fabricating verification.
2. **strategy_port_v0 alignment** — correct the documentation positioning of
   StrategyPort (experimental/backtest track, flag-gated OFF). No strategy
   refactor.
3. **Notification minimal consolidation** — document the three notification
   layers and their boundaries; define the minimal shared contract as
   documentation. Code consolidation only where trivially safe and approved.
4. **Workflow / experimental-track alignment** — mark stale plans as
   historical/superseded; record phase13 as future work.
5. **Evidence-backed dead-code/duplication disposition** — document or
   deprecate, delete only with full call-site evidence and approval.

## 4. Non-Goals

- ❌ No changes to Execution Truth, OMS, RiskGuard, SafetyStateMachine,
  Fill/Outcome, PositionSync, Reconciliation, ApprovalPolicy,
  Submission Ledger semantics, Approval atomic semantics,
  Feishu callback signature/replay semantics.
- ❌ No strategy / architecture refactor; no forced unification of the three
  notification implementations.
- ❌ No 3Commas / Bot / DCA / Grid / TP-BE-TSL (WP-07).
- ❌ No Windows service install/reboot/sleep-wake drills (WP-08).
- ❌ No phase13 cleanup (recorded as future work only).
- ❌ No live trading changes.
- ❌ No speculative deletion: every removal candidate requires runtime/CLI/test
  call-site evidence and explicit approval.

## 5. Findings

### 5.1 strategy_port_v0 (audit evidence)

| # | Finding | Evidence | Verdict |
| --- | --- | --- | --- |
| F1 | `StrategyPort` contract exists, is enforced and tested | `contracts/strategy_port.py`; `tests/test_strategy_port_no_oms_dep.py` (AST no-OMS/Exchange imports, supervisor-is-StrategyPort, propose→TradeIntent) | Real contract |
| F2 | Only consumer is the backtest spine | `backtest_spine.py:119` is the sole `_strategy.propose(...)` call site; gated by `execution.strategy_port_v0` (default `False`) | Backtest-only |
| F3 | `ExecutionSupervisorAgent` has no production call site | `supervisor.py` implements `propose`; only tests reference it | Experimental implementation |
| F4 | Production strategy path is not StrategyPort | Production path = L4 `DecisionOrchestrator` → `TradeIntent` → `pipeline.propose` (`execution_handler.py`, `execution_backtest.py`) | Fact to document |
| F5 | Config is consistently OFF | `settings.py: strategy_port_v0=False`; `config/sigforge.yaml` commented; `config/soak_testnet/sigforge.yaml: false` | Consistent |
| F6 | Docs position StrategyPort as a core capability without flag-gated caveat | audit §3 “Already Exists”; `Live_MVP_WP_Checklist.md` WP-09 “Complete”; design doc NF-P3-3 already flags the drift | **Documentation must change; code must not** |

**Answers to the WP-06 questions:**
1. Doc API vs code API: consistent at the contract level (`propose(snapshot, context) → TradeIntent | None`).
2. Interface vs implementation: consistent (`ExecutionSupervisorAgent` satisfies the Protocol; AST test enforces).
3. Dead interface / unused interface / stale example: the interface is **used** by the backtest spine; it is an **experimental-track** interface, not dead.
4. Code changed but docs describe old behavior: docs do not describe the flag-gated/experimental reality.
5. Workflow/experiment track overlapping main path: StrategyPort overlaps conceptually with the L4 decision path but is **not wired into** the main path; no conflict today.
6. Is StrategyPort “no longer carrying real responsibility but still documented as main architecture?”: it carries a **backtest-only** responsibility and is documented as a general strategy abstraction — **docs overstate its role**.
7. Fix: **docs should change** (position as experimental/backtest track, flag-gated OFF); code unchanged. Do not unify.

### 5.2 Notification layers (audit evidence)

| Layer | Module | Consumers | Role | Status |
| --- | --- | --- | --- | --- |
| N1 Production Feishu | `src/sigforge/notifications/feishu.py` (+`feishu_app.py`) | `api/app.py`, `application/alerts/watch_service.py`, `cli/analysis.py`, `cli/admin.py`, WP-05 `watchdog.py` | Trading/ops message + alert delivery; WP-04 failure logging | Active, hardened |
| N2 Ops plane | `layer5_execution/ops/notifier.py` (`Alert`/`NullNotifier`/`FileNotifier`) | `OpsReliabilityService` (flag-gated `ops_alerts_v0`), tests | Structured ops alert sink (audit/incident plane) | Active, flag-gated |
| N3 Soak tooling | `tools/ops/notify.py` (`OpsNotifier`) | `scripts/ops/daily_check.py`, `restart_drill.py`, `preview_feishu_dashboard.py` | Batch/ops notifications (Feishu + SMTP); **duplicates FeishuAppClient token/send logic**; no test coverage | Active, duplicated Feishu client |

Findings:
- N1 vs N3: `OpsNotifier._tenant_access_token` / `_send_feishu_app` /
  `_send_feishu_webhook` duplicate `FeishuAppClient` / `FeishuNotifier`
  semantics with a different config source (`NotifyConfig` env vs
  `ProviderEnvSettings`). **Duplication, not dead code.**
- N3 has **zero test coverage** (no test imports `tools.ops.notify`).
- `tools/` is a repo-root package outside `src/sigforge`, imported by scripts
  via cwd-dependent paths (`# noqa: E402`).
- Different responsibilities (production delivery vs ops alert audit vs soak
  tooling) justify keeping three layers; **forced unification is not justified**.

### 5.3 Workflow / experimental track

| Doc | State | Disposition |
| --- | --- | --- |
| `docs/superpowers/plans/2026-07-18-wp06-wp07-adr-dualtrack.md` | checkbox plan, no status | Mark historical/superseded |
| `docs/superpowers/plans/2026-07-19-personal-live-trading-mvp.md` | checkbox plan (WP-09 StrategyPort) | Mark historical; add flag-gated note |
| `docs/implementation/Live_MVP_WP_Checklist.md` | “WP-09 Complete” without flag caveat | Add “implemented, flag-gated OFF (experimental)” |
| `docs/implementation/Native_Soak_WP_Checklist.md` | historical soak status | Keep, no change needed |
| `docs/ops/phase13-long-running-ops.md` | phase13 ops doc | Record only; phase13 is future work |
| `docker-compose.yml` + `docker-compose.yaml` | **two compose files, different services** (`sigforge` vs `sigforge-api`) | Document canonical file; deprecate the other (no deletion without approval) |

### 5.4 Dead code / duplication candidates (no action without approval)

| Candidate | Runtime caller | CLI caller | Test caller | Public API | Verdict |
| --- | --- | --- | --- | --- | --- |
| `tools/ops/notify.py` Feishu duplication | scripts (daily/restart/preview) | — | none | no | **Duplication** → document; optional adapter later |
| `docker-compose.yaml` vs `.yml` | — | compose | — | n/a | **Duplicate config** → document canonical |
| `execution_backtest.py` | — | `cli/forecast.py` | `test_p1_p2.py` | no | **Keep** (active) |
| `execution_handler.py` | factory-built | — | g01b harness | no | **Keep** (active) |
| stale checkbox plans | — | — | — | n/a | **Document status**, keep history |

### 5.5 Documentation drift

| # | Doc | Claim | Reality | Fix |
| --- | --- | --- | --- | --- |
| D1 | `README.md` line 12 | `sig-forge serve` = “后台 30 分钟开仓扫描” | serve runs an analysis/alert watch; **no orders** | Reword |
| D2 | post-audit design doc §5 | R10 = OPEN; R8/R9 = PARTIAL | R10 “silent” part resolved (WP-04/05 logging); R8/R9 still NOT VERIFIED (WP-08) | Update status matrix |
| D3 | audit doc line 488 | watchdog uses “OpsNotifier + FeishuNotifier” | WP-05 watchdog uses `FeishuNotifier` only | Correct |
| D4 | NF-P3-3 | “profile 矩阵写入 docs/ops” promised | No profile matrix exists in `docs/ops` | Add profile matrix |
| D5 | `config/soak_testnet/sigforge_risk.yaml` | `approval_timeout_sec: 90` | WP-03 approved 600; `pipeline.py:179` reads `limits.approval_timeout_sec`; default config is 600 | **Config fix: 90 → 600** (approved WP-03 decision; config-only) |
| D6 | `Live_MVP_WP_Checklist.md` WP-09 | “Complete” | implemented but `strategy_port_v0=False` everywhere | Add flag-gated/experimental note |

## 6. Options A / B / C

### Option A — Documentation-first (docs + comments only)

- **What:** fix D1–D4, D6; add profile matrix and NOT VERIFIED list; mark stale
  plans historical. No config change; no consolidation; no dead-code disposition.
- **Pros:** lowest risk; zero behavior change.
- **Cons:** leaves D5 (soak approval timeout 90s, contradicts approved WP-03
  decision) and the notification duplication / dual compose files unresolved;
  maintainers still must rediscover them.
- **Fits when:** user prefers zero config/code changes this round.

### Option B — Minimal Maintainability Consolidation（推荐）

- **What:** everything in A **plus**:
  1. D5 config fix: `config/soak_testnet/sigforge_risk.yaml`
     `approval_timeout_sec: 90 → 600` (aligns to approved WP-03 decision;
     config-only, no code semantics).
  2. Notification: add `docs/ops/notification-layers.md` defining the three
     layers, the minimal shared contract (`send_text`/`send_alert` return
     `{ok: bool, ...}`, failures must be logged), and the boundary rule
     “tooling/ops must not bypass Risk/Safety/Approval/OMS”. No notifier code
     change in this WP unless explicitly approved.
  3. Duplication disposition: mark `docker-compose.yaml` as deprecated in favor
     of `docker-compose.yml` (comment header only; no deletion).
  4. strategy_port_v0: docs-only repositioning + a one-line docstring note in
     `contracts/strategy_port.py` clarifying “experimental/backtest track,
     flag-gated OFF” (comment-level, no behavior).
- **Pros:** closes real drift (D5), gives operators one authoritative
  notification map, no frozen-zone or semantic changes, fully reversible.
- **Cons:** small approved config change; requires the soak regression to
  confirm no test depends on 90s.
- **Fits when:** user accepts “minimal, evidence-backed cleanup” as designed.

### Option C — Broad Refactor

- **What:** unify N1/N2/N3 behind one notification abstraction; rewire
  StrategyPort into the main path; consolidate workflows.
- **Why not recommended:** contradicts the frozen-zone protection and the
  “no duplicate abstraction / no speculative refactor” discipline; the three
  notification layers have different responsibilities and config sources;
  StrategyPort is a deliberate experimental track; repository evidence does
  not show A/B failing to solve the stated problems.

## 7. Recommended Approach

**Option B.** Rationale: the only real behavior-level drift found is D5 (soak
approval timeout), which is a config alignment to an already-approved WP-03
decision; everything else is documentation/positioning. Option B closes the
drift with minimal, reversible, evidence-backed changes and explicitly keeps
the frozen zone untouched.

## 8. Architecture / Boundary

WP-06 changes live in:

```text
docs/          (status matrix, README wording, ops docs, plans status)
config/        (soak_testnet/sigforge_risk.yaml approval_timeout_sec 90→600 ONLY)
src/sigforge/contracts/strategy_port.py  (docstring-only note)
```

Explicitly out of scope: `src/sigforge/layer5_execution/**`,
`src/sigforge/persistence/**`, `src/sigforge/notifications/feishu_callback.py`,
`src/sigforge/application/confirm_outcome.py`, submission ledger files.

## 9. strategy_port_v0 Alignment

- Document `StrategyPort` as: experimental/backtest track; single consumer
  `BacktestSpineRunner`; flag `execution.strategy_port_v0` default OFF;
  production strategy path is L4 DecisionOrchestrator → TradeIntent.
- Update `Live_MVP_WP_Checklist.md` WP-09 note.
- **No code change** to the contract, supervisor, or backtest spine.

## 10. Notification Consolidation

Minimal contract (documented, not enforced by a new interface in this WP):

```text
deliver(message) -> {"ok": bool, ...}
  - failure MUST be logged (never silent)
  - failure MUST NOT affect trading state
  - no channel may execute orders or bypass Risk/Safety/Approval/OMS
```

Layers and boundaries documented in `docs/ops/notification-layers.md`.
Optional future work (NOT this WP): an adapter letting `OpsNotifier` reuse
`FeishuAppClient`/`FeishuNotifier` (requires config-key mapping and soak
regression; separate approval).

## 11. Workflow / Experimental Track Alignment

- Add `Status: historical / superseded` headers to the 2026-07-18 dual-track
  plan and the 2026-07-19 MVP plan (no content rewrite).
- Record phase13 as future work in the WP-06 design; do not modify phase13
  working-tree files.
- Document `docker-compose.yml` as canonical; mark `docker-compose.yaml`
  deprecated via header comment.

## 12. Dead Code Policy

- No deletion in this WP without explicit approval.
- Candidates with evidence (duplicated Feishu client in `tools/ops/notify.py`,
  dual compose files) get **documented disposition**, not deletion.
- Verified-active modules (`execution_backtest.py`, `execution_handler.py`) are
  kept and recorded as active.

## 13. Documentation Changes

1. `docs/superpowers/specs/2026-08-06-sigforge-post-audit-gap-closure-design.md`:
   update §5 finding-status matrix:
   - R1/R2/R4/R7 RESOLVED via WP-03 (atomic transition, cross-process
     read-back, `approval_events` idempotency);
   - R6 RESOLVED via WP-04 (signature/token + fail-closed callback);
   - R10 RESOLVED for the silent-failure part via WP-04/05 (notification
     failures logged; watchdog alert; retry remains an explicit non-goal);
   - R3 PARTIAL (quote timestamp on confirmation card not implemented);
   - R5 PARTIAL (design review complete in
     `2026-08-06-fill-id-design-review.md`; implementation deferred);
   - R8/R9 PARTIAL/NOT VERIFIED until WP-08;
   add a WP-01~05 implementation-status section.
2. `README.md`: correct serve description (analysis/alert watch; no trading
   loop; no startup recovery; NSSM NOT VERIFIED).
3. `docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md`: add a
   “Finding status after WP-01~05” appendix (R1–R10 with the same mapping as
   above); correct watchdog description (FeishuNotifier only).
4. `docs/ops/notification-layers.md` (new): three layers + minimal contract +
   boundary rule.
5. `docs/ops/runtime-status.md` (new): serve responsibilities, profile
   semantics, NOT VERIFIED list (NSSM/reboot/crash/sleep-wake, Feishu
   production E2E, live trading).
6. `docs/ops/`: add profile matrix (analysis vs trading) per NF-P3-3.
7. Stale plans: status headers; `Live_MVP_WP_Checklist.md` WP-09 note.
8. `contracts/strategy_port.py`: docstring note (experimental/backtest track).
9. `docker-compose.yaml`: deprecation header.

## 14. Testing Strategy

If WP-06 lands as Option B (docs + one config value):

- **Targeted:** config-load test asserting
  `load_risk_limits(ConfigCenter("config/soak_testnet")).approval_timeout_sec == 600`
  (new test in `tests/test_wp06_config_alignment.py`); existing approval tests
  still pass (they inject their own limits).
- **Regression:** approval / golden-chain / live-MVP-gate / API / WP-04 / WP-05
  suites + full pytest.
- **Frozen-zone audit:** `git diff --name-only` must show no
  `layer5_execution/**`, `persistence/**`, `contracts/execution.py`,
  `notifications/feishu_callback.py`, submission-ledger files.
- If only documentation changes are approved (Option A), no new business tests
  are required; verification is a docs-review + frozen-zone git audit.

## 15. Frozen Zone Protection

Forbidden in WP-06 (even for evident issues):

```text
Execution Truth, OMS semantics, RiskGuard, SafetyStateMachine,
Fill/Outcome, PositionSync, Reconciliation, ApprovalPolicy,
Submission Ledger semantics, Approval atomic transition semantics,
Feishu callback signature/replay semantics, live execution semantics
```

Any discovery inside these zones is recorded as a finding for a future WP.

## 16. Migration / Rollback

- **Migration:** config change (soak risk yaml 90→600) is a single value edit;
  docs are additive/edits.
- **Rollback:** revert the config value to 90 and re-run approval tests; docs
  revert via git. No schema migration, no data migration, no service restart
  required.

## 17. Acceptance Criteria

1. `docs/` no longer claim verified runtime behavior that is NOT VERIFIED.
2. strategy_port_v0 docs position it as experimental/backtest track, flag-gated
   OFF; no code change to contract/supervisor/spine.
3. Notification layers documented with boundaries and minimal contract; no
   new duplicate abstraction introduced.
4. Soak risk `approval_timeout_sec == 600` (config aligns to approved WP-03).
5. Full regression green; no new failures; baseline flakes isolated-rerun and
   classified.
6. Frozen-zone git audit clean.
7. phase13 working-tree changes untouched.
8. Single WP-06 commit containing only WP-06 files.

## 18. Known Remaining Gaps

- `tools/ops/notify.py` still duplicates the Feishu client (documented;
  consolidation deferred to an approved future WP).
- Dual `docker-compose.yml`/`docker-compose.yaml` remains on disk (one
  deprecated via header; deletion requires approval).
- `strategy_port_v0` remains OFF everywhere (deliberate).
- phase13 track remains an uncommitted working tree (future work).

## 19. Explicit NOT VERIFIED Items

```text
Windows Service install/start/stop               NOT VERIFIED (WP-08)
SCM crash restart                                NOT VERIFIED (WP-08)
Windows reboot recovery                          NOT VERIFIED (WP-08)
Sleep(S3)/wake behavior                          NOT VERIFIED (WP-08)
Task Scheduler registered watchdog               NOT VERIFIED (WP-08)
Feishu production E2E (real webhook/card)        NOT VERIFIED (requires real Feishu config)
Live trading                                     NOT VERIFIED (never claimed)
```

## 20. WP-07 / WP-08 Boundary

- **WP-07** (3Commas Bot/DCA/Grid/TP-BE-TSL): separate work package; requires
  separate approval. WP-06 must not implement any of it.
- **WP-08** (integration hardening, real service/reboot/sleep-wake drills):
  not part of WP-06; WP-06 only records NOT VERIFIED status accurately.

---

## Appendix — Self-Review Checklist

- [x] No TODO/TBD placeholders left in scope.
- [x] No contradictory requirements.
- [x] NOT VERIFIED items are not written as VERIFIED.
- [x] phase13 is not included in WP-06 scope (recorded as future work).
- [x] No execution semantics changes proposed.
- [x] WP-07 (3Commas) not included.
- [x] WP-08 drills not included.
- [x] Notification consolidation is documentation/minimal, not an architecture
  refactor.
- [x] Every dead-code/duplication disposition has evidence.
