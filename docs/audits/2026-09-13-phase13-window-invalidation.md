# Phase 13 — Window Invalidation + Recovery/Gap Root-Cause Fix (2026-09-13)

- Date (UTC): 2026-09-13 · Baseline HEAD: `c255e68` (master)
- Scope: research-only Phase13 infrastructure. No Layer5 / OMS / Risk / Policy /
  P5 / I4 / R7 / Candidate / Certification / Production Authority /
  REAL_TRADING_ELIGIBLE / Frozen Zone change.

## 1. Invalid window (governance outcome)

```text
window_id  = phase13-20260912T063744Z
status     = INVALID_DISCARDED   (was RUNNING since 2026-09-12T06:52:47Z)
collection stopped = 2026-09-12T09:19:09Z  (no data for ~18.27h; no 2026-09-13 partition)
continuous = false               interruptions = 79   restarts = 1   resumes = 0
raw evidence = preserved unchanged (per-UTC-day partitions; window membership is by
               timestamp range, so nothing is stitched into any future window)
```

The window was never a valid 48h dataset (it already had `continuous=false` from
four short interruptions on 2026-09-12 morning) and must not be presented as one.

## 2. Root causes (two real defects, both fixed)

### R1 — recovery was impossible (PROVEN)

```text
Symptom : supervisor task Last Result = 4 every 5 minutes; 82 watchdog START attempts,
          all "supervisor started but wrote no fresh heartbeat"; collector never returned.
Evidence: task Arguments = "supervisor.py --window-id phase13-20260912T063744Z --hours 48"
          (no --resume) — registered by the operator; the watchdog reuses the existing
          task definition (an S4U task cannot be re-registered without elevation), so the
          missing --resume was never corrected.
Mechanism: `supervisor.py --window-id X --hours 48` takes the NEW-window path; the
          anti-clobber guard refused because the window record already exists
          (`refused: window ... already exists`) -> exit 4.
Fix     : `start_decision(existing, now)` -> new | adopt | refuse. Starting a window by
          id now ADOPTS an existing RUNNING, unexpired window (keeps start/end, bumps
          resumes) instead of refusing; terminal or expired windows are still refused,
          and an unreadable manifest is refused fail-closed (never overwritten).
```

### R2 — interruption/gap double counting (PROVEN)

```text
Symptom : gap_seconds_total = 2,010,903s (~23 days) for an ~18h outage; 79 interruptions
          each measuring `now - last_known_alive` from the SAME frozen origin.
Fix     : `record_interruption` now records the non-overlapping interval (from the
          previous interruption's detected_at, or from last_known_alive for the first)
          and caps the running total at the window's elapsed time. The caller's
          cumulative value is no longer trusted.
Note    : the historical (pre-fix) totals in the discarded manifest are left untouched;
          `gap_seconds_total_corrected = 65751` was added with its derivation.
```

## 3. Explicitly UNKNOWN

The cause of the supervisor process death at `2026-09-12T09:19:09Z` is **UNKNOWN**.
No evidence identifies it: the supervisor was already S4U / session 0 / parented by
svchost (Task Scheduler), so this is not the earlier interactive-shell class, and no
exit record exists. No speculation is recorded here.

## 4. Tests (TDD, red → green)

```text
tests/test_research_microstructure.py
  + test_start_decision_adopts_a_running_window            (RED before fix)
  + test_record_interruption_does_not_double_count_repeated_gaps (RED -> GREEN)
  + test_record_interruption_total_is_capped_by_window_elapsed   (RED -> GREEN)
87 passed across test_research_microstructure.py / test_p5_continuity.py /
test_production_simulation_chain.py / test_production_simulation_evidence.py
```

## 5. Non-goals

No new Phase13 window was started; no Mainnet activity; no thresholds or governance
semantics changed; no architecture refactor. A future clean 48h window requires its own
Human Gate (and its supervisor task must be registered with `--resume`, or rely on the
new adopt path).
