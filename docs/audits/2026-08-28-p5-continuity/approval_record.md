# P5 day-0 Human Approval Record

* Approved by: user (explicit instruction in this mainline conversation)
* Approval timestamp (UTC): 2026-08-28 (received before day-0 daily check at
  2026-08-28T14:43:25Z)
* Approved day-0: **2026-08-28 UTC**
* Approved scope:
  * New P5 continuous soak, duration >= 7 x 24h
  * One formal read-only daily check per UTC day using
    `scripts/pilot_soak_daily_check.py` (MAINNET; no orders, no approvals)
  * Old 2026-08-22 P5 chain formally FAIL-CLOSED / void
  * No backfill or reconstruction of 2026-08-25/26/27 P5 evidence
  * Heartbeat/runtime evidence before 2026-08-28 must not anchor the new chain
* Explicit exclusions (approved scope is NOT expanded):
  * NOT a real-trading authorization
  * No real trading, no `--consent-real`, no automatic orders
  * No sanctioned live round-trip authorization (if the P5 contract requires
    one, stop and request a separate human approval)
  * No Research / Discovery / Alpha / Candidate search / Replication /
    Robustness / new preregistration / parameter search during P5
* Anchoring rule: the chain is anchored at the post-approval day-0 daily check
  `pilot_data/pilot/soak_daily_20260828T144325Z.json` (ts
  `2026-08-28T14:43:25Z`). The pre-approval exploratory check
  `soak_daily_20260828T142733Z.json` is excluded from the chain evidence.
* Fail-closed: any failed/missing day -> P5 FAIL-CLOSED; no backfill; no
  automatic restart of a new 7-day chain.
