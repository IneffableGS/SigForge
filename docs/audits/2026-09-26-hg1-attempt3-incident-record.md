# HG-1 ATTEMPT #3 (r5) — INCIDENT RECORD（真实执行 · 本地磁盘满 · F3 保护性平仓成功 · 无裸露敞口）

> **Type:** Incident record of one authorized real measurement attempt (venue truth, un-rewritten)
> **Date (UTC):** 2026-09-26T03:04–03:06Z · **Local (Asia/Shanghai):** 2026-09-26
> **Authorization:** Human token `APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER` (2026-09-26, after r5)
> **Declaration:** r5 · `24d45e04a49fdfba7ee8c9f964bc7588005268a56c4e3c8eef65479347a22335`
> **authorization_id:** HG-1-SOLUSDT-3 · window 2026-09-26T02:00:00Z → 2026-09-27T02:00:00Z (OPEN)
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER

## 1. Final execution-time preflight (03:04:44Z — all PASS)

```text
FACT r5 validated (24d45e04…22335 · HG-1-SOLUSDT-3 · LONG · SOLUSDT · caps 50/50 · attempt 1/1 · window OPEN)
FACT MAINNET · futures_permission True · canTrade True · wallet 119.98238012 · available margin 119.98238012
FACT protocol declared {20, CROSS, HEDGE} == observed {20, CROSS, HEDGE}
FACT SOLUSDT positionAmt 0.00 (FLAT) · leverage 20 · marginType cross
FACT venue filter TRADING · minNotional 5 · step 0.01 · plan BUY LONG 0.41 SOL -> 49.7822 USDT <= cap 50
FACT attempt ledger: consumed(r5 key) 0 / 1 · BBO store readable (17281 rows) · funding adapter available
```

## 2. Execution facts (venue truth, un-rewritten)

```text
FACT ENTRY  order 244545423927 · trade 3554118426 · BUY / LONG · 0.41 SOL @ 121.4300
            fee 0.02489315 USDT · realizedPnl 0 · time 1790391921928 ms = 2026-09-26T03:05:21.928Z
FACT CLOSE (F3 protective flatten, same canonical order client, ONE attempt)
            order 244545440426 · client_order_id HG1-PF-1790391923861 · 3 fills, all @ 121.4100:
              trade 3554118510  SELL LONG 0.05  fee 0.00303525  realizedPnl -0.00099999
              trade 3554118511  SELL LONG 0.05  fee 0.00303525  realizedPnl -0.00099999
              trade 3554118512  SELL LONG 0.31  fee 0.01881855  realizedPnl -0.00619999
            total qty 0.41 (= entry qty) · total fee 0.02488905 USDT · total realizedPnl -0.00819997
            time 1790391924642 ms = 2026-09-26T03:05:24.642Z
FACT entry -> close latency 2.714 s
FACT position final state: SOLUSDT LONG/SHORT positionAmt 0.00 · uPnL 0.00000000 -> FLAT
FACT wallet 119.98238012 -> 119.92439795 USDT (delta -0.05798217)
     reconciliation: -0.00819997 (realized PnL) - 0.04978220 (fees 0.02489315 + 0.02488905)
                     = -0.05798217  EXACT MATCH
FACT no period of unmanaged exposure: the entry filled at 03:05:21.928Z and the protective close
     completed at 03:05:24.642Z inside the same runner invocation (F3 ran automatically because the
     failure surfaced after the entry fill)
```

## 3. Failure point, exact error and root cause

```text
FACT the run ended with:
     MEASUREMENT FAILED: POST_ENTRY_FAILURE_FLATTENED:database or disk is full
     (flatten report: entry_order_id 244545423927 · position_side LONG · close_side SELL ·
      close_order_id 244545440426 · close_fill_rows 3 · quantity 0.41 · last_known_position_amt 0.41 ·
      flat_confirmed True)
FACT failing step = ENTRY phase, after the entry fill was received and projected, while the runner was
     binding the entry arrival-BBO against the local arrival-BBO store (a local SQLite operation)
FACT root cause (local resource, not a logic defect):
     · C:\ = 218.7 GB total, FREE 0.000 GB   (C:\Users\LBW_R\AppData\Local\Temp = same volume, 0.000 GB free)
     · D:\ = 107.4 GB total, free 28.343 GB  (the repository AND the BBO store live here)
     · TEMP / TMP both point at the full C: volume; SQLITE_TMPDIR is unset; sqlite3 3.45.1 with
       PRAGMA temp_store = 0 (FILE) -> any SQLite operation that needs a spill file writes into the full
       temp volume and fails with SQLITE_FULL, whose message is exactly "database or disk is full"
FACT the store itself is healthy: data/orderbook_timeseries.db = 7.84 MB, WAL/SHM absent,
     PRAGMA quick_check = ok, 18222 rows, and an ORDER BY query on it succeeds when no spill is required
INFERENCE the C: volume became full between Attempt #2 (02:37Z, which succeeded to the funding step) and
     this attempt (03:05Z); nothing in this repository's writes targets C: (all measurement state is on D:)
BLOCKER (environment, human action): free space on C: (or point TEMP/TMP/SQLITE_TMPDIR at D:) before any
     further attempt.  No file on C: was inspected further, modified or deleted by this round.
PROPOSAL (not implemented): add a pre-order local-resource check to the measurement preflight
     (free space on the temp volume + store writability + quick_check), so a full disk is reported BEFORE
     an entry order is submitted.
```

## 4. Capability behaviour observed in a real emergency（首次真实触发）

```text
FACT F3 protective flatten (CHG-2026-09-049/052 family) executed exactly as designed: ONE close attempt,
     through the same canonical order client, only after reading the real venue position (0.41 LONG),
     then confirmed flat by re-reading the venue (flat_confirmed True) - no second close, no naked exposure
FACT Fix B (8c9d0e2) persisted a FAILED evidence record despite the disk condition:
     data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/evidence.jsonl now holds 1 record with
       status = "FAILED" · failure = "ENTRY_PHASE_FAILURE:database or disk is full" ·
       economic_sample = null · canonical_sequence = null · research_run_id = "" ·
       flatten_report.flat_confirmed = true · flatten_report.close_order_id = 244545440426 ·
       entry.venue_row = the entry trade row · exit = null (the failure preceded any exit leg)
     -> a failed attempt is now durably auditable, and it is never disguised as an EconomicSample
FACT continuous bounded capture (capability D) started normally and the failure was local, not capture-side
```

## 5. Attempt consumption / ledger

```text
FACT ledger data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/attempts.jsonl now holds 9 rows:
     Attempt #1  HG-1-SOLUSDT-1#1  ABORTED (reconstructed)
     Attempt #2  HG-1-SOLUSDT-2#1  RESERVED -> SUBMITTING -> SUBMITTED -> ABORTED
     Attempt #3  HG-1-SOLUSDT-3#1  RESERVED(03:05:21.365) -> SUBMITTING(03:05:21.368) ->
                 SUBMITTED(order 244545423927, 03:05:22.076) -> ABORTED(03:05:22.815)
                 failure = ENTRY_PHASE_FAILURE:database or disk is full
FACT consumed_count(r5 fingerprint, HG-1-SOLUSDT-3) = 1 >= attempt_cap 1 -> r5 is CONSUMED, replay DENIED
FACT r4 remains consumed/ABORTED; no ledger row was edited or deleted
```

## 6. Not produced

```text
FACT EconomicSample = NOT PRODUCED · CanonicalSequence = NOT PRODUCED · ResearchRun / ResearchResult /
     ResearchEvidence = NOT PRODUCED · Candidate / Certification / StrategyDecision / TradeIntent /
     ProductionStrategyAuthority = NOT PRODUCED · r6 = NOT CREATED
FACT REAL_TRADING_ELIGIBLE = FALSE · Frozen Zone = ZERO-DIFF · no account configuration change
     (leverage / margin mode / position mode untouched) · no additional order beyond the authorized
     entry + its protective close
```

## 7. Required Human Decision

```text
1. local environment: free space on C: (0.000 GB free) or point TEMP / TMP / SQLITE_TMPDIR at D:
   — until then, any further real attempt will fail the same way after its entry order is placed
2. whether to run a fourth attempt: r5's attempt is now consumed, so a new attempt requires
   a new superseding declaration (r6) + new authorization_id + a new 24 h window (Human Input)
3. optional: approve the PROPOSAL to add a pre-order local-resource check to the measurement preflight
```

## 8. Non-actions this round

```text
no r6 · no new authorization_id · no new window · no account configuration change · no order endpoint call
other than the authorized entry and its protective close · no Frozen Zone change · no REAL_TRADING_ELIGIBLE
change · no C: file deleted or modified · push NOT performed
```
