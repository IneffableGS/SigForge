# P5 Completion + Small-Capital Pilot Readiness — Independent Verification

* Date: 2026-08-28 · Mode: read-mostly; executed only the sanctioned
  read-only P5 daily check (`scripts/pilot_soak_daily_check.py`, MAINNET,
  no orders, no approvals). No research, no candidate fabrication, no Gate
  change, no real trading, no push.

## 1. P5

* **Verdict: `P5_WAITING_FOR_EXTERNAL_CONDITION`** (NOT PASS).
* Day-0: `2026-08-22T11:48:05Z`; now: `2026-08-28T14:27:33Z`; elapsed
  **6.11 days**; remaining to 7 days **~21.3h** (target `2026-08-29T11:48:05Z`).
* Continuity: **not established** — `pilot_data/pilot/soak_daily_*.json`
  exists for 08-22/23/24/28, **missing 08-25/26/27** (cannot be fabricated).
* P4 prerequisites: **met** — 4 sanctioned mainnet round-trips (P3 + P4-1..3),
  protection/exit/flat/reconciliation verified (`post-p4-controlled-execution-report`).
* Restart drill: **LIVE VERIFIED** (stateless CLI; every invocation re-establishes
  startup truth + venue 3/3 + reconciliation).
* Today's daily check (executed this task): **passed=true**,
  truth_verified, recovery=synced, venue_ready 3/3, flat_verified,
  approvals_created=0, orders_placed=0 (evidence: `p5_daily_check_20260828T142733Z.json`).
* Note: the current heartbeat (`data/soak_demo/health/sigforge_heartbeat.json`)
  is a **demo/testnet** runtime started `2026-08-27T07:41Z`
  (`BINANCE_DEMO_API_KEY`), separate from the mainnet P5 chain.

## 2. Small-Capital Pilot

* **Status: `SMALL_CAPITAL_PILOT_NOT_READY`** (blockers below). Even when
  prerequisites clear, the correct terminal state is
  `READY_FOR_HUMAN_APPROVAL` — never an auto-authorized order.
* LIVE VERIFIED: P1–P4 execution spine (mainnet market+notional entry,
  STOP/TP reduceOnly, reduce-only exit, flat, reconciliation=0, truth),
  restart/recovery, venue readiness 3/3, today's daily check, credential
  boundary present.
* TEST VERIFIED only: watchdog heartbeat, kill switch, emergency flatten,
  failure injection, restart-under-failure.
* CODE PRESENT / NOT EXERCISED: Alpha path
  `StrategyEngine -> strategy_decision_to_intent -> OMS` (dry-run only,
  with **MUST_FIX** entry semantics bug: probability used as limit price /
  inflated qty — does not affect the pilot path); Outcome/Attribution/
  Evolution advisory; live watchdog daemon (none by design).
* EXTERNAL CONDITION: P5 7-consecutive-day chain (evidence gap + 21.3h);
  live-account kill/flatten/watchdog drills.
* HUMAN APPROVAL REQUIRED: per-approval HITL confirm (`--consent-real`),
  standing approval, first-order human decision.
* BLOCKED: `CERTIFIED_CANDIDATE = NONE` (research side, out of scope);
  `REAL_TRADING_ELIGIBLE = FALSE` (authority-locked; pilot readiness never
  flips it).

## 3. Candidate

* `CERTIFIED_CANDIDATE = NONE`; no legal candidate exists.
* `RESEARCH_CANDIDATE_REQUIRES_NEW_HUMAN_AUTHORIZED_RESEARCH` — no
  Discovery/alpha scan/parameter search/pre-registration started.

## 4. REAL_TRADING_ELIGIBLE

* **FALSE** (unchanged). Pilot readiness must not and does not set it.

## 5. Shortest actual paths

* Pilot (isolated): `当前状态 → P5 日检连续完成（缺口需人工决定补齐/重做）+ ≥7 天
  → pre-trade safety gate（08-23 已 13/13 离线 PASS）→ per-approval HITL +
  --consent-real → 人工批准的第一笔小资本 pilot 单`
* Certification: `R2(完成) → Research Candidate(无，需人工批准新研究) →
  Replication → Robustness → Certification → CERTIFIED_CANDIDATE → R3–R7 →
  REAL_TRADING_ELIGIBLE → Human Approval`

## 6. Top Blockers (ordered)

1. P5 连续 7 天证据链不成立（08-25..08-27 缺日检，且距 7 天还差 ~21.3h）；
2. live 账户 kill/flatten/watchdog 演练仅 TEST VERIFIED →
   `REQUIRES_SANCTIONED_LIVE_EXECUTION`；
3. 第一笔 pilot 单需要人工逐笔 HITL + standing approval + `--consent-real`
   （本任务禁止）；
4. Alpha 路径 entry 语义 MUST_FIX bug（阻塞未来 alpha 候选，不影响 pilot）；
5. `CERTIFIED_CANDIDATE = NONE`（阻塞认证 promotion；需人工批准新研究）。

## 7. Git / Safety

* HEAD = origin/master = `0a5e3569…`（本任务提交前 ahead 0）。
* 本任务产生独立 evidence（本目录）后将做独立 milestone commit；不 push。
* Frozen Zone、USER WIP、dataset 未改动（见 commit 后最终审计）。

Machine-readable: `p5_pilot_readiness.json`, `verify_report.json`,
`p5_daily_check_20260828T142733Z.json`; harness: `verifier.py`.
