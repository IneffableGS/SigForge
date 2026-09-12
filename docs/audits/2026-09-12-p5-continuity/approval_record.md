# P5 Day-0 Human Approval Record (chain 2026-09-12)

* Approved by: user (explicit instruction in this mainline conversation,
  2026-09-12: "P5 New Day-0: APPROVED — 立即建立新的 P5 Continuity Chain")
* Approval timestamp (UTC): 2026-09-12, received before the Day-0 daily check
* Approved day-0: **established by the Day-0 evidence timestamp of this chain**
  (see `p5_continuity_state.json` → `day0_anchor_ts_utc`)
* Approved scope:
  * New P5 continuous soak, duration >= 7 x 24h (168h)
  * One formal read-only daily check per UTC day using
    `scripts/pilot_soak_daily_check.py` (MAINNET; no orders, no approvals)
  * Previous chain `docs/audits/2026-08-28-p5-continuity/` is
    `P5_FAIL_CLOSED` and is **not** reused: no backfill, no reconstruction,
    no evidence stitching, no inheritance of qualifying days
  * Daily verification driven by Task Scheduler
    (`SigForge-P5-DailyVerify`, `SigForge-P5-Watchdog`)
* Explicit exclusions (scope is NOT expanded):
  * NOT a real-trading authorization
  * No real trading, no `--consent-real`, no automatic orders
  * No sanctioned mainnet round-trip: **each round-trip requires its own
    separate Human Authorization**
  * No Research / Discovery / Alpha / Candidate / Certification work during P5
  * The S4U task upgrade is a reliability change only and grants no trading
    authority of any kind
* Fail-closed: any failed/missing day -> `P5_FAIL_CLOSED`; no backfill; no
  automatic restart of a new chain.

## Day-0 attempt outcome on 2026-09-12 (BLOCKED — chain NOT established)

The authorisation above stands, but the Day-0 evidence could not be produced:
the sanctioned read-only MAINNET check
(`scripts/pilot_soak_daily_check.py`) fails closed at
`ensure_live_startup_truth_and_risk` with:

```text
LiveStartupTruthError: MAINNET truth/reconciliation not verified:
startup recovery failed; execution truth unverified (recovery_state=failed)
recovery_error: futures position fetch failed for SOL/USDT:
  binance {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action,
  request ip: 60.249.27.68"}
error_class: auth_or_permission   retry_attempts: 3
```

Therefore **no P5 state file and no Day-0 evidence envelope were created**
(fail-closed bootstrap: no evidence -> no chain). Required human action:
repair the MAINNET API key/permissions (Futures read) and/or add the current
egress IP to its whitelist, then re-run
`python scripts/p5_continuity_supervisor.py init --state <this dir>/p5_continuity_state.json --approval-record <this file>`.
