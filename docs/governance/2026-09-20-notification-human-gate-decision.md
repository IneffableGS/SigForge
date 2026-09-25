# HG-NOTIFY — Notification Human Gate Governance Decision

> **Type:** Governance decision record (TYPE C — governance artifact materialization);
> no runtime, no code, no config, no scheduler, no threshold change
> **Date (UTC):** 2026-09-20
> **gate_id:** HG-NOTIFY-GOV-01 (materialization act) over `HG-NOTIFY-01 … HG-NOTIFY-14`
> **Change Ledger:** CHG-2026-09-036
> **Status:** **APPROVED** — Human Gate "Notification Human Gate Decision Closure +
> TYPE-C Governance Materialization" (task-issued authorization, 2026-09-20)
> **Baseline HEAD:** `612954d3440e6c5e2f93ca3906cbde2fa0eaa174`
> **Implementation:** NOT INCLUDED — implementation authorization is
> `BLOCKED UNTIL SEPARATE IMPLEMENTATION TASK / HUMAN GATE`
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this record

## 1. Purpose

This record does **not** implement, design or authorize the Notification
capability. Its single purpose is to turn decisions that already exist only as a
session-level Human Gate record into a traceable SigForge governance fact:

~~~text
Session-level Human Gate decision record
    -> repository governance decision (this document)
    -> Change Ledger row (CHG-2026-09-036)

Decision  !=  Implementation
This document defines boundaries. It implements nothing.
~~~

The scope of this record is the notification plane only:

~~~text
what deserves to disturb a human
what must stay silent / aggregated
which boundary Notification may never cross
~~~

It creates no Dispatcher, no policy code, no dedup state, no delivery ledger,
no channel adapter, no scheduler change and no runtime change. Every object of
that kind is listed in §4 as NOT DECIDED / NOT AUTHORIZED.

## 2. Facts verified at this Gate (read-only)

| # | FACT | Evidence |
|---|---|---|
| F-01 | Before this document, `HG-NOTIFY-01 … HG-NOTIFY-14` existed only as a session-level decision record; the repository contained no notification governance decision | repository-wide search for `HG-NOTIFY` returned 0 hits before this write; `docs/governance/` held no notification decision document |
| F-02 | The Change Ledger contained no Notification entry before this write | keyword search over `docs/governance/CHANGE-LEDGER.md` for notification/feishu terms returned 0 hits before this write |
| F-03 | Baseline identity at the time of this materialization | `git rev-parse HEAD` = `612954d3440e6c5e2f93ca3906cbde2fa0eaa174`; branch `master`; `origin/master` = same SHA; ahead/behind = 0/0 |
| F-04 | Frozen Zone was and remains untouched | `git status --porcelain -- src/sigforge/layer5_execution src/sigforge/core/config/binance_env.py src/sigforge/core/secrets src/sigforge/application/live_preflight.py config/small_live config/soak_demo` = empty |
| F-05 | Notification egress is direct and dispersed: business / CLI / API / script call sites reach the Feishu adapter without a policy layer | `src/sigforge/api/app.py:465,482,489,1184`; `src/sigforge/cli/analysis.py:102,200,476,678`; `src/sigforge/cli/admin_alpha_commands.py:57,121,139,182`; `src/sigforge/application/alerts/watch_service.py:320`; `src/sigforge/experiments/watcher.py:268-291`; `scripts/ops/watchdog.py:64`; `scripts/ops/daily_check.py:301`; `scripts/ops/restart_drill.py:254`; `scripts/ops/preview_feishu_dashboard.py:96` |
| F-06 | There are two independent Feishu egress implementations with different configuration sources, error handling and (unused) severity semantics | N1 `src/sigforge/notifications/feishu_app.py:71,94,100` + `src/sigforge/notifications/feishu.py:62,92,116,137`; N3 `tools/ops/notify.py:41,71,121,192`; `tools/ops/notify_config.py:52-88`; the `severity` parameter is accepted but never used in delivery |
| F-07 | The runtime watchdog has a structural path defect and repeats an alert that is not a real service failure | Scheduled Task `SigForge-Runtime-Watchdog` arguments contain a doubled prefix `D:\SigForge\D:\SigForge\data\...`; `--data-dir` is absent so the truth-drift branch is unreachable; the ghost state file carries `alert_count=557`; the real heartbeat `data/soak_demo/health/sigforge_heartbeat.json` was fresh with `process_status=running` |
| F-08 | The existing L4 alert is a signal-level notification, not a Candidate/Certification event | `src/sigforge/application/alerts/engine.py:31,126-151`; `src/sigforge/application/alerts/watch_service.py:161` (`risk_approved = result.intent is not None`); `src/sigforge/application/alerts/card_builder.py:6-38`; `src/sigforge/core/config/settings.py:306-316` |
| F-09 | HITL / PendingApproval has a canonical identity and durable persistence, but its expiry is lazily triggered (no scheduler) | `src/sigforge/contracts/execution.py:31`; `src/sigforge/layer5_execution/approval.py:38,45,52,69,86,107-128`; `src/sigforge/persistence/repository.py:36,316,334,345,366`; runtime read-only evidence: `pending_approvals` = 4 rows (all `confirmed`, all carrying `expires_at`), `approval_events` = 4 rows |
| F-10 | Execution Truth and Reconciliation are observable read-only; Protection failure is routed to the Safety kill path, not to a human channel | `src/sigforge/layer5_execution/truth/startup.py:312-324`; `src/sigforge/persistence/repository.py:790-811`; `src/sigforge/layer5_execution/truth/reconciliation.py:28,57`; `src/sigforge/layer5_execution/protector.py:129-176`; `src/sigforge/layer5_execution/protector_escalation.py:62`; runtime evidence: `app_state.execution_truth_state` (`truth_verified=true`, `recovery_state=synced`, `sev1_count=0`), `app_state.safety_state.audit_log` empty |
| F-11 | The event backbone exists but produced no persisted events in the running profile | `src/sigforge/core/events/catalog.py:8`; `src/sigforge/core/event_bus/inprocess.py:33,36,42-46`; `src/sigforge/layer5_execution/pipeline.py:939-956` (in-memory `spine_events` only); `src/sigforge/core/config/settings.py:842-850` (event flags default OFF); runtime read-only evidence: `data/soak_demo/sigforge_events.db` → `event_store` = 0 rows; `data/soak_demo/sigforge_decision_ledger.db` → `decision_ledger` = 0 rows |
| F-12 | Candidate has a canonical contract but no Candidate Registry / persistence | `src/sigforge/contracts/first_order_candidate.py:8,40-55`; `src/sigforge/application/candidate_lifecycle.py:13,62-73`; `src/sigforge/application/certified_candidate.py:29`; no candidate store, table or registry exists in the repository |
| F-13 | Certification has a unique authority and a canonical artifact contract, but zero canonical artifacts exist on disk | `src/sigforge/application/research_certification.py:57,213,294`; `src/sigforge/contracts/certification_decision.py:11`; `src/sigforge/application/decision_store.py:23,70,294`; the single on-disk file `docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json` is a non-canonical legacy report (no `decision_id` / `decision_fingerprint`) and is invisible to the canonical store |
| F-14 | The Production Strategy Authority registry exists and is durable but is currently empty; the app-level attributes are read but never assigned in `src/` | `src/sigforge/application/production_strategy_registry.py:60,89,126,141-144`; `config/production/strategy_registry.json` = `{"kind":"production_strategy_registry","version":1,"records":[]}`; `src/sigforge/application/trade_service.py:411,477,480` and `src/sigforge/application/strategy_engine/strategy_intent_resolver.py:120-124` (read-only `getattr` with fail-closed defaults) |
| F-15 | `min_confidence = 0.60` is an admission threshold, and no escalation threshold exists anywhere in the repository | `src/sigforge/core/config/settings.py:306-316`; `config/sigforge.yaml:333-343`; `config/soak_demo/sigforge.yaml:319-329`; repository-wide search for escalation-threshold identifiers returned nothing |
| F-16 | Change Ledger numbering convention and its current state | `docs/governance/CHANGE-LEDGER.md` entry format declares `CHG-YYYY-MM-NNN`; the 2026-09 series is contiguous `001…035` with no gap and **one pre-existing duplicate row ID (`CHG-2026-09-023` appears on two rows)**; no allocation-authority rule is documented, so this record takes the derived next value `CHG-2026-09-036` (see §11) |

## 3. Notification Governance Decisions (HG-NOTIFY-01 … HG-NOTIFY-14)

Each item states Decision / Status / Boundary / Evidence. Status values are
reproduced exactly as decided; nothing marked UNKNOWN, GAP or HUMAN DECISION
REQUIRED is presented as closed.

### HG-NOTIFY-01 — Notification Human-Disturbance Priority

* **Decision:** adopt a four-level human-disturbance priority — `P0` immediate
  critical safety / truth / execution-integrity events, `P1` important governance
  or business state changes and events needing a human decision, `P2`
  summary / progress / ordinary state, `P3` internal evidence / debug / research noise.
* **Status:** CLOSED (adopted).
* **Boundary:** `P0–P3` and the internal runtime severity `SEV1/SEV2/SEV3` coexist;
  they may not overwrite, redefine or substitute each other.
* **Evidence:** `src/sigforge/application/watchdog.py:50-62` (internal severity map,
  unchanged by this decision); F-05 / F-06 (no priority concept exists in the current
  notification paths).

### HG-NOTIFY-02 — Single Notification Dispatcher

* **Decision:** business code must not connect to Feishu directly. Target structure:
  `Business Event → Notification Dispatcher → Notification Policy →
  Dedup / Cooldown / Recovery / Aggregation → Channel Adapter → Feishu`.
  Human-initiated sending (CLI / API / preview) remains permitted but must carry
  `source = manual | api` and pass through the same dispatcher, routing and audit.
* **Status:** CLOSED (boundary adopted; implementation not authorized — see §8).
* **Boundary:** `manual` / `api` is a source label, never a policy bypass.
* **Evidence:** F-05, F-06; `docs/ops/notification-layers.md` (documents the current
  direct-call N1/N2/N3 layout and already registers the N1/N3 duplication as a future
  consolidation candidate).

### HG-NOTIFY-03 — Candidate notification semantics

* **Decision:** `Candidate Qualified`, `Candidate state materially changed`,
  `Candidate blocked / invalidated` → **P1**; the notification must reference real
  Qualification / Candidate evidence.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** `Candidate ≠ Certified`, `Candidate ≠ Strategy Authority`,
  `Candidate ≠ Tradeable`, `Candidate ≠ Production Eligible`. Notification may not
  manufacture a Candidate Registry (see §6 G-1).
* **Evidence:** F-12; `src/sigforge/application/qualification_result_producer.py`;
  `src/sigforge/application/qualification_result_store.py:26`.

### HG-NOTIFY-04 — Certification notification semantics

* **Decision:** `Certification decision created`, `CERTIFIED`, `NOT_CERTIFIED`,
  `INVALID` → **P1**; the notification must bind the real `CertificationDecision`
  (`decision_id`, `decision_fingerprint`, criteria / evidence).
* **Status:** CLOSED (notification semantics only).
* **Boundary:** the notification layer must never recompute, infer or upgrade a
  certification; it consumes the unique authority's artifact. A
  `CertificationDecision` is not current trading authorization.
* **Evidence:** F-13; `docs/governance/2026-09-16-certification-authority-consolidation.md`
  §4 / §6 / §7 / §11 (DEC-CERTAUTH-2026-09-16, unchanged by this record).

### HG-NOTIFY-04b — Certification revocation / invalidation / expiry

* **Decision:** **Explicit Non-Decision.** Recorded as
  `CERTIFICATION REVOCATION CANONICAL-SOURCE GAP`; the repository has no canonical
  revocation / expiry field or event.
* **Status:** GAP (registered only; not a business approval).
* **Boundary:** no revoked / expiry notification may be implemented or implied until a
  canonical source exists; the notification layer may not fabricate it (§6 G-2).
* **Evidence:** F-13; `src/sigforge/contracts/certification_decision.py:11` (no
  revocation / expiry field); DEC-CERTAUTH §10 (certification lifetime listed OPEN).

### HG-NOTIFY-05 — Strategy Authority notification semantics

* **Decision:** `Authority granted`, `Authority revoked`, `Authority materially
  changed` → **P1**, canonical source `ProductionStrategyRegistry`.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** notification may not grant, revoke, evaluate or invent Authority;
  `Certification ≠ Strategy Authority`.
* **Evidence:** F-14; `src/sigforge/application/strategy_engine/authority.py`
  (runtime authority evaluation, unchanged by this record).

### HG-NOTIFY-06 — TradeIntent notification semantics

* **Decision:** not every TradeIntent is notified. Only genuine human-boundary events
  enter the human channel: entering HITL, blocked, rejected, materially changed while
  awaiting human action → **P1**. Non-production intents (`EXPERIMENTAL`,
  `RESEARCH_ADVISORY`, `BACKTEST`, `SIMULATION`) never enter the immediate human channel.
* **Status:** CLOSED (notification semantics only); "materially changed while awaiting"
  is recorded as an unresolved semantics gap (D4, §4).
* **Boundary:** `TradeIntent exists` must never be derived into `trade allowed`.
* **Evidence:** `src/sigforge/application/strategy_engine/strategy_intent_resolver.py:37-71,120-152`;
  `src/sigforge/application/trade_service.py:470-494`;
  `src/sigforge/experiments/intent.py:33,139`; `src/sigforge/contracts/intent_source.py`.

### HG-NOTIFY-07 — HITL / PendingApproval notification semantics

* **Decision:** `PendingApproval created`, `Approved`, `Rejected`, `Expired`,
  `Approval blocked` → **P1**; truth failure, safety failure, protection failure and
  execution-integrity failure → **P0**. A future Feishu `CONFIRM / REJECT` action may be
  implemented only through the existing `ApprovalManager → Policy → Execution Spine` chain.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** `Feishu → OMS` and `Feishu → Binance` are forbidden; notification must
  never bypass Risk or Approval.
* **Evidence:** F-09; `src/sigforge/notifications/feishu_callback.py:9-17,112-124`;
  `src/sigforge/api/app.py:1056-1130`.

### HG-NOTIFY-08 — L4 Signal priority

* **Decision:** ordinary L4 OPEN signal → **P2** with aggregation / cooldown / digest;
  HOLD → **P3 / internal only**; a high-value or anomalous signal may be raised to
  **P1** only against explicit, auditable escalation conditions.
* **Status:** CLOSED (direction adopted); the escalation threshold itself is
  **NOT DECIDED** (D1, §4).
* **Boundary:** `min_confidence = 0.60` is a signal-candidate admission threshold and
  must not be used as the P1 escalation threshold; escalation conditions that require
  fields the system does not carry (open-position conflict, data-quality degradation)
  are recorded as gaps (D5, §4) and must not be implemented.
* **Evidence:** F-08, F-15.

### HG-NOTIFY-09 — Execution notification semantics

* **Decision:** normal Order / Fill / Position → **P2** digest / aggregation, not
  per-event interruption. The following → **P0**: OMS/Binance divergence, Execution
  Truth unverified, reconciliation failure, unexpected position, unexpected order
  state, protection failure, safety invariant breach.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** P0 notifications must cite a real evidence / truth reference; the
  notification layer never executes, retries or corrects anything.
* **Evidence:** F-10, F-11; `data/soak_demo/sigforge.db` tables `oms_orders`,
  `execution_fills`, `positions`.

### HG-NOTIFY-10 — Daily notification semantics

* **Decision:** normal daily summary → **P2**; major `BLOCKED` / `INCIDENT` → **P1**.
  A `PASS` verdict does not by itself justify a high-priority human alert.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** the existing unconditional daily push is current implementation
  behaviour, not a new notification policy; whether a normal daily summary is retained
  is an implementation-stage policy decision.
* **Evidence:** `scripts/ops/daily_check.py:286-303`;
  `tools/ops/report_render.py:470-481,488-505`; `tools/ops/notify.py:79-81`.

### HG-NOTIFY-11 — Experiment0 notification semantics

* **Decision:** HOLD → **P3 / internal**; LONG / SHORT requiring human action → **P1**;
  FAILED → **P1**; STALE_DATA → **P1**; DATA_INVALID → **P1**.
* **Status:** CLOSED (notification semantics only).
* **Boundary:** restoring "one 5-minute candle → one Feishu message" (288 per day) is
  forbidden; notification must not become the experiment's evidence stream.
* **Evidence:** `src/sigforge/experiments/watcher.py:204,231,245-265`; the canonical
  stream is the evidence ledger `data/experiment0/experiments/candle_evidence.jsonl`.

### HG-NOTIFY-12 — Watchdog DEFECT #6

* **Decision:** DEFECT #6 may proceed only in a **separate TYPE-G repair stage**; this
  notification record does not repair it.
* **Status:** CLOSED (authorization direction only) / repair **NOT STARTED**.
* **Boundary:** this record changes no Scheduled Task, no watchdog code, no ghost state
  file, no `--data-dir`, no heartbeat path and no runtime; the existing registration as
  `PROPOSED CHANGE / HUMAN GATE` (ARCH-RESET Phase 8 §4/§11; Phase 9 FINAL_AUDIT
  finding #6) is unchanged.
* **Evidence:** F-07.

### HG-NOTIFY-13 — API push

* **Decision:** API-initiated human push is retained, but must enter the Dispatcher with
  `source = api / manual`; the API must not become a `business event → direct Feishu` bypass.
* **Status:** CLOSED (boundary adopted).
* **Boundary:** authentication, rate limiting, audit, manual labelling, dedup and policy
  routing are implementation-stage obligations (not authorized here).
* **Evidence:** `src/sigforge/api/app.py:66-109,891-902,1183-1184`;
  `src/sigforge/api/auth.py:33-53`.

### HG-NOTIFY-14 — Read-only event hooks

* **Decision:** read-only notification event hooks may be added for Candidate,
  Certification, Strategy Authority, TradeIntent, HITL, Truth, Reconciliation and
  Protection, under the direction
  `Business state → read-only event emission → Notification Dispatcher`.
* **Status:** CLOSED (permission scope only).
* **Boundary:** hooks must not change execution, risk, policy, approval, OMS, truth or
  Frozen Zone semantics, and must not change HG-02 / HG-04. A hook is an observation,
  never a state producer.
* **Evidence:** F-11; `src/sigforge/core/events/catalog.py:8`;
  `src/sigforge/core/event_bus/inprocess.py:33,36`;
  `src/sigforge/application/factory_events.py:48-62` (existing subscriber pattern).

## 4. Explicit Non-Decisions (NOT DECIDED / NOT AUTHORIZED)

The following are explicitly **outside** this record's approval. They remain open and
must be handled by their own Human Gate. Registering them here is not an approval.

~~~text
D1  P1 escalation threshold for L4 signal                       UNKNOWN — HUMAN DECISION REQUIRED
D2  Delivery failure semantics (retry count / interval / fallback chain /
    degradation / delivery ledger)                              UNKNOWN — HUMAN DECISION REQUIRED
D3  HITL expiry duration canonical semantics                    UNKNOWN
D4  "TradeIntent materially changed while awaiting human action" semantics   GAP
D5  L4 escalation fields (open-position conflict, data-quality degradation)  GAP

OD-1  Candidate Registry persistence                            NOT DECIDED / NOT AUTHORIZED
OD-2  Certification revocation / expiry canonical source        NOT DECIDED / NOT AUTHORIZED
OD-3  Production Strategy Authority registry population and app assembly
                                                               NOT DECIDED / NOT AUTHORIZED
OD-4  Watchdog DEFECT #6 repair (TYPE G)                        NOT DECIDED / NOT AUTHORIZED

M-01  NotificationEvent contract implementation                 NOT AUTHORIZED
M-02  NotificationPolicy implementation                         NOT AUTHORIZED
M-03  NotificationDispatcher implementation                     NOT AUTHORIZED
M-04  Dedup / Cooldown / Recovery implementation                NOT AUTHORIZED
M-05  Feishu channel adapter implementation                     NOT AUTHORIZED
M-06  N3 (tools/ops/notify.py) convergence                      NOT AUTHORIZED
M-07 … M-15  domain / execution / truth / protection hooks      NOT AUTHORIZED
~~~

No numeric escalation threshold appears anywhere in this document, by design:
choosing one is D1 and belongs to a Human decision.

## 5. Architecture Invariants

Normative and non-negotiable:

~~~text
Notification cannot grant Authority.
Notification cannot revoke Authority.
Notification cannot certify a Candidate.
Notification cannot make a TradeIntent tradable.
Notification cannot approve Risk.
Notification cannot override Policy.
Notification cannot execute OMS.
Notification cannot call Binance.
Feishu cannot bypass ApprovalManager / the existing approval chain.
P0-P3 cannot redefine SEV1/SEV2/SEV3.
Notification cannot manufacture missing canonical state.
~~~

The only permitted direction is:

~~~text
Canonical domain state
    -> read-only event / observation
    -> Notification
~~~

## 6. Canonical Source Gaps

| ID | Gap | Current state | Consequence for notification |
|---|---|---|---|
| G-1 | Candidate Registry | no candidate store, table or registry exists (F-12) | Candidate notification cannot be derived from a canonical registry; the gap is owned by the research / candidate plane |
| G-2 | Certification revocation / expiry | `CertificationDecision` carries no revocation / expiry semantics; DEC-CERTAUTH §10 keeps lifetime OPEN (F-13) | revocation / expiry notification is an Explicit Non-Decision (HG-NOTIFY-04b) |
| G-3 | Production Strategy Authority registry / runtime assembly | the registry file exists but is empty and the app-level attributes are read with fail-closed defaults, never assigned in `src/` (F-14) | Authority notification has no events to observe until a Human-authorized grant exists |

**The notification layer cannot close these gaps**, and is forbidden from
manufacturing equivalent state through notification events.

## 7. Implementation Boundary

### This decision defines

~~~text
Notification Event semantics
Notification Human-Disturbance Priority (P0-P3 vs internal SEV1-SEV3)
Notification Policy boundary
Dispatcher boundary (single entry; source = runtime | scheduled | manual | api)
Dedup / Cooldown / Recovery / Aggregation boundary
Channel boundary (P0/P1 immediate, P2 digest, P3 not delivered)
Manual / API routing boundary
Notification semantics for Candidate
Notification semantics for Certification (including the revocation Non-Decision)
Notification semantics for Strategy Authority
Notification semantics for TradeIntent
Notification semantics for HITL / PendingApproval
Notification semantics for Execution (Order / Fill / Position)
Notification semantics for Truth
Notification semantics for Reconciliation
Notification semantics for Protection
Notification semantics for Daily
Notification semantics for Experiment0
~~~

### This decision does NOT authorize

~~~text
M-01, M-02, M-03, M-04, M-05, M-06
M-07 ... M-15 (domain / execution / truth / reconciliation / protection hooks)
any source, config, scheduler, adapter or state change
any Candidate Registry, Certification revocation, or Authority registry work
any DEFECT #6 repair
~~~

## 8. Implementation Authorization

~~~text
Implementation authorization:
  BLOCKED UNTIL SEPARATE IMPLEMENTATION TASK / HUMAN GATE
~~~

This TYPE-C adoption materializes governance decisions. It is **not** a notification
implementation authorization and it authorizes none of the objects listed in §4 or §7.

## 9. Human Approval Status

~~~text
Status:   APPROVED
Approver: Human Gate (task-issued authorization, 2026-09-20)
Gate:     HG-NOTIFY-GOV-01 — Notification Human Gate Governance Materialization

Approval scope: governance materialization only.
  - materialize HG-NOTIFY-01 ... HG-NOTIFY-14 as this governance decision record
  - append exactly one Change Ledger row (CHG-2026-09-036)

Explicitly NOT included in this approval:
  - M-01 ... M-06 implementation (and M-07 ... M-15)
  - DEFECT #6 repair
  - D1 / D2 / D3 / D4 / D5 decisions
  - OD-1 / OD-2 / OD-3 (Candidate Registry, certification revocation, Authority registry)
~~~

## 10. Evidence References

Prior audits (session-level; referenced, not duplicated):

~~~text
Notification Architecture Audit      (current state, egress inventory, event inventory, noise inventory)
Implementation Impact Analysis       (M-01...M-15, migration map, contracts)
Implementation Readiness Audit       (conclusion: B — READY WITH EXPLICIT BLOCKERS)
HG-NOTIFY-GOV-01                     (materialization readiness: READY FOR GOVERNANCE MATERIALIZATION)
~~~

Repository evidence (the FACT sources behind §2 / §3):

~~~text
src/sigforge/notifications/feishu_app.py, src/sigforge/notifications/feishu.py
tools/ops/notify.py, tools/ops/notify_config.py
src/sigforge/api/app.py, src/sigforge/api/auth.py
src/sigforge/cli/analysis.py, src/sigforge/cli/admin_alpha_commands.py
src/sigforge/application/alerts/engine.py, watch_service.py, card_builder.py
src/sigforge/application/watchdog.py, scripts/ops/watchdog.py, scripts/ops/daily_check.py
src/sigforge/experiments/watcher.py, src/sigforge/experiments/intent.py
src/sigforge/layer5_execution/approval.py, approval_policy.py, pipeline.py, protector.py
src/sigforge/layer5_execution/truth/startup.py, truth/reconciliation.py
src/sigforge/persistence/repository.py
src/sigforge/contracts/execution.py, intent.py, intent_source.py
src/sigforge/contracts/first_order_candidate.py, certification_decision.py
src/sigforge/application/candidate_lifecycle.py, certified_candidate.py,
  research_certification.py, decision_store.py, production_strategy_registry.py, trade_service.py
src/sigforge/core/config/settings.py, src/sigforge/core/events/catalog.py
config/governance.yaml, config/production/strategy_registry.json
docs/governance/2026-09-sigforge-development-constitution.md
docs/governance/2026-09-16-certification-authority-consolidation.md
docs/governance/2026-09-20-hg-bm-07-research-binding-decision.md
docs/ops/notification-layers.md, docs/ops/observability-runbook.md
docs/audits/2026-09-18-arch-reset-phase8-peripheral-classification/PHASE8_REPORT.md
docs/audits/2026-09-18-arch-reset-phase9-final-adversarial-audit/FINAL_AUDIT.md

Runtime read-only observations:
  data/soak_demo/sigforge.db            (app_state, pending_approvals, approval_events,
                                         oms_orders, execution_fills, positions)
  data/soak_demo/sigforge_events.db     (event_store = 0 rows)
  data/soak_demo/sigforge_decision_ledger.db (decision_ledger = 0 rows)
~~~

## 11. Change Ledger Relationship and Rollback

~~~text
Change Ledger: CHG-2026-09-036 (the row is appended by the same task)
Numbering basis: the 2026-09 series is contiguous 001...035 with no gap, so the
  derived next value is 036. No allocation-authority rule is documented in the
  repository; if the maintainer prefers a different identifier, only this header
  line and the Change ID cell of that row change.
Known pre-existing ledger hygiene issue (recorded, NOT fixed here):
  CHG-2026-09-023 appears on two rows dated 2026-09-17. Rows are append-only and
  corrections must be added as a new row referencing the earlier ID, never by
  editing history; fixing it is outside this record's write scope.

Affected boundary: governance / documentation only.
Implementation:    NOT INCLUDED.
Frozen Zone:       UNCHANGED (diff = 0 at materialization time).
Runtime:           UNCHANGED.
Thresholds:        UNCHANGED.
Rollback:          remove this document and revert the appended Change Ledger row;
                   no runtime, data or evidence migration is required.
~~~

## 12. D3 Closure — Policy-Owned Priority (HG-NOTIFY-DECISION-02, 2026-09-21)

This section is appended by `HG-NOTIFY-DECISION-02`. It closes the Priority
Ownership ambiguity that `HG-NOTIFY-IMPLEMENT-02` reported as the one design
judgment it had to default. Nothing in sections 1–11 is modified.

**IDENTIFIER COLLISION — recorded, not silently merged.** Section 4 of this
document uses `D3` for a different object (`HITL expiry duration canonical
semantics`). The decision closed here is the *Priority Ownership* decision
issued by the Human in `HG-NOTIFY-DECISION-02`. Cross-reference it as
`D3 (Priority Ownership)`; the section 4 `D3 (HITL expiry)` remains `UNKNOWN`
and is unaffected.

~~~text
D3 — Policy-Owned Priority                     DECIDED / APPROVED (Human, 2026-09-21)

Producer may provide:      severity_hint
Producer may NOT provide:  human_priority
Producer may NOT own:      any P0/P1/P2/P3 authority, directly or by side channel

NotificationPolicy is the sole authority for P0/P1/P2/P3.

NotificationEvent carries no P-level field at all: the P-level vocabulary is
defined only in `src/sigforge/notifications/policy.py`, and only
`NotificationDecision.human_priority` carries the resolved value.
~~~

Resolved semantics implemented under this closure:

~~~text
signal HOLD                          -> P3
signal OPEN (evidence present)       -> P2
direction reversal                   -> P1
OPEN with missing evidence_ref       -> P3   (fail-closed)
non-signal / operational state       -> P3   (canonical mapping NOT CLOSED)

severity_hint                        -> recorded; NEVER an escalation input
payload["human_priority"]            -> inert payload; never read by the policy
min_confidence = 0.60                -> candidate admission only (D1 unchanged)
~~~

Explicitly preserved:

* `P0/P1/P2/P3` = Human-Disturbance Priority. Not Business Severity, not
  `SEV1/SEV2/SEV3`; no `P0 == SEV1` style mapping exists or is introduced.
* D1 unchanged: HOLD -> P3, normal OPEN -> P2, authorized direction reversal ->
  P1; `0.60` remains an admission threshold.
* D2 unchanged: Human-Disturbance Policy and Delivery Reliability stay separate;
  delivery failure modifies no business state.
* `severity_hint` vocabulary is `INFO / NOTICE / WARNING / CRITICAL`. It is a new,
  minimal, notification-local hint vocabulary; it is NOT `SEV1/2/3` renamed and
  NOT a second P-level scale. A hint outside that vocabulary (e.g. `SEV1`, `P0`)
  is rejected at event construction.

Known open mapping (deliberately left open, fail-closed in the meantime):
operational / non-signal states (`degraded`, `stale`, `healthy`, …) resolve to
`P3` because no canonical operational-severity -> human-disturbance mapping has
been approved. Operational producers therefore cannot escalate until that
mapping is closed by its own Human Gate. This is a recorded blocker, not a
silent default.

~~~text
Affected boundary:  notification contract + notification policy only
Implementation:     src/sigforge/notifications/{event,policy,dedup,dispatcher}.py,
                    src/sigforge/notifications/adapters/{__init__,feishu}.py
Frozen Zone:        UNCHANGED (diff = 0)
Execution / Risk / Policy / OMS / Truth / HITL / Certification / Authority:
                    UNCHANGED
Runtime:            UNCHANGED (no producer migrated; no restart)
Thresholds:         UNCHANGED
Rollback:           revert the contract commit; sections 1–11 of this document
                    and the Change Ledger row remain valid history.
~~~

## 13. CORE-CONVERGENCE Supersession Note (2026-09-21)

The prior explicit non-decisions for:

```text
OD-1 Candidate Registry persistence
OD-3 Production Strategy Authority registry population / app assembly
```

are superseded **within the CORE-CONVERGENCE C02-C05 scope only** by
`CORE-CONVERGENCE-2026-09-21` / `CHG-2026-09-039`.

This note does not authorize notification implementation, C06-C08, TradeIntent
wiring, or any execution-plane change. All other notification decisions and
non-decisions in this record remain unchanged.
