# HG-1 ATTEMPT #2 — HUMAN GATE READINESS (r4 / authorization / window / preview)

> **Type:** Gate-readiness evidence record (read-only analysis; no execution)
> **Date (local, Asia/Shanghai):** 2026-09-26 · **UTC:** 2026-09-26T02:1xZ
> **Baseline HEAD:** `50578db939cd4e4ba50b4576fc3bf2d0e50e4d3b` (ahead of origin/master by 5; NOT pushed)
> **Predecessor evidence:** `docs/audits/2026-09-26-hg1-attempt2-execution-readiness.md` (A/B/C/D closure)
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER (anti-drift protocol)

## 1. Baseline

```text
FACT HEAD = 50578db939cd4e4ba50b4576fc3bf2d0e50e4d3b · branch master · origin/master behind by 5 · push NOT performed
FACT workspace = clean except 3 previously-excluded untracked paths (.codex/,
     docs/audits/2026-09-25-hg1-fresh-preview-blocker.md, docs/research/rcs-15a/docs_corpus.json)
FACT Frozen Zone = ZERO-DIFF (governance check frozen_zone_integrity PASS, violations 0)
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY (registry records = [])
FACT r1 / r2 / r3 = unchanged (t4 5fcc579f… / bfa85dd0… / 40a56014…); no declaration file was written this round
FACT r4 = NOT CREATED · new authorization = NOT CREATED · new window = NOT CREATED
FACT fresh preview = NOT RUN · order = NOT SUBMITTED · order endpoint = NOT CALLED
FACT SOLUSDT governed floor record = docs/governance/2026-09-25-sol-governed-venue-floor.md (CHG-2026-09-049)
```

## 2. r3 state (existing / historical)

```text
FACT r3 = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json
     t4_fingerprint 40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705
     authorization_id HG-1-SOLUSDT-1 · symbol_allowlist ["SOLUSDT"] · measurement_direction LONG
     maximum_notional 50 · maximum_capital 50 · attempt_cap 1 · valid_sample_target 1 ·
     maximum_concurrent_open_measurement 1
     window 2026-09-25T14:50:29Z -> 2026-09-26T14:50:29Z (24 h)
     supersedes r2 (bfa85dd0…) -> r1 (5fcc579f…), historical chain unchanged
FACT r3 window is STILL OPEN at this writing (now_utc 2026-09-26T02:2xZ, remaining ~12 h 30 m)
INFERENCE the window being open does not make r3 reusable: its declared attempt_cap (1) is spent (§9)
```

## 3. r4 state (NOT CREATED — human values required)

```text
FACT the canonical producer exists and is sufficient: contracts/bootstrap_measurement_dataset
     .dataset_declaration_payload(...) + canonical_scope(...) + dataset_declaration_fingerprint(...)
FACT a declaration document = wrapper keys (kind / version / human_decision / approved_by /
     approved_at_utc / mapping_fingerprint / t4_fingerprint / supersedes) + the canonical payload;
     the fingerprint is computed over the payload only, and the runner strips the wrapper keys
FACT DRY RUN (in memory, nothing written): a hypothetical r4 carrying r3's unit/scope identities with
     authorization_id = "HG-1-SOLUSDT-2" and a PLACEHOLDER 24 h window
        · verify_dataset_declaration(payload) = True
        · dataset_declaration_fingerprint(payload) = 5ec9f0916bc53749a94af579301caae8ec9e08af1f4c547ff76887da480273e8
          (different from r3's 40a56014… -> a new declaration identity, as required)
        · futures_declaration_measurement.validate_declaration(document, now=<inside placeholder window>)
          = PASS (symbol SOLUSDT · authorization HG-1-SOLUSDT-2 · direction LONG · attempt_cap 1 ·
          window span 24 h · window open · unit/lock/identity/mapping/procedure/dataset binding all match)
   => the r4 *mechanism* is legal and complete; only human-owned VALUES are missing.
DECISION REQUIRED the following fields are declaration-level human decisions and were NOT chosen here:
     window_start / window_end (execution timing), direction (re-confirm), maximum_notional,
     maximum_capital, authorization_id, human_decision / approved_at_utc text
PROPOSAL (not decided, for the human to accept or change):
     authorization_id = HG-1-SOLUSDT-2 · direction = LONG · maximum_notional = 50 · maximum_capital = 50
     · attempt_cap = 1 · valid_sample_target = 1 · concurrency = 1 · window = 24 h from the human's
     intended session start · supersedes = r3 (path + fingerprint 40a56014… + reason)
PROPOSAL (separate, needs its own approval) a small deterministic r4 writer that emits the wrapper +
     payload through dataset_declaration_bytes(), so a declaration is never hand-edited
```

## 4. Authorization state (NOT CREATED)

```text
FACT the declaration plane has no separate authorization artifact: run_measurement derives the
     authorization record from the declaration (authorization_id / unit / procedure / notional /
     capital / window / symbol_allowlist + approved_by / approved_at_utc) and fingerprints it
     (application/futures_measurement_lifecycle.authorization_fingerprint)
FACT derived values (read-only computation):
     r3-derived authorization fingerprint              = 31c3fa1998449598d5f3b2afa567c7cc51ad2d2f19326b19e076feddd608769e
     hypothetical r4-derived authorization fingerprint = 40b14649f79b40f0df9ce448f00056893f02eb218df22b9692eb7c61d6cdd205
     -> a new authorization_id + new window yields a different authorization identity (as required)
FACT FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED = True (Gate-1 module constant) and the record must still
     carry approved_by + approved_at_utc; DECLARED_PROTOCOL_METADATA = {leverage 20, CROSS, HEDGE}
FACT the unit-level Gate-1 artifact authorization.json (BM-AUTH-2, BTC/ETH, attempt_cap 60) is a different
     artifact, is unchanged, and is NOT the authorization used by the declaration plane
MUST NOT: reuse HG-1-SOLUSDT-1 · edit r3 or any historical artifact · reset or edit the attempt ledger ·
     delete the consumed row (Attempt #1 consumption is irreversible)
```

## 5. Measurement window

```text
FACT required shape (runner-enforced): exactly 24 h span, and the window must be OPEN at validation time
FACT r3's window expires 2026-09-26T14:50:29Z (still open, ~12 h 30 m remaining)
FACT the window is part of the declaration payload (canonical_scope) and of the derived authorization,
     so a new window necessarily yields a new declaration fingerprint and a new authorization identity
HUMAN INPUT REQUIRED: start time / execution timing / window boundaries.  This round did NOT choose a real
     execution time (per the task rule that a real execution time is a human decision).  The dry-run window
     in §3 is a PLACEHOLDER for mechanism validation only and is NOT a proposal for execution.
```

## 6. Fresh preview

```text
FACT fresh preview = NOT RUN.  It is gated behind r4 + new authorization + a valid 24 h window (§3–§5),
     and neither exists yet, so no read-only venue call was made this round.
FACT every preview input is already available in the repository and was verified in the predecessor
     evidence: credentials resolution path, canonical account scope (FUT-ACCT-SCOPE-1), SOLUSDT venue
     filter/floor (governed floor 5 USDT), position/flat reader, BBO store + policy, attempt ledger guard,
     funding adapter interface, declaration/authorization binding
WHEN AUTHORIZED, the preview must prove (read-only, no order, no attempt consumption, no SUBMITTING row):
     credentials · account scope · symbol SOLUSDT · venue filters · position state · balance/capital ·
     risk constraints · BBO availability + freshness · declaration + authorization binding · window ·
     attempt availability · funding adapter availability · execution path readiness
     with BBO: source REAL_VENUE_MARKET_STREAM, authority local_receive_time, max staleness 1000 ms
```

## 7. BBO readiness + Attempt #1 anomaly (read-only evidence check)

```text
FACT contract (unchanged by capability D): authority clock = local_receive_time · max staleness = 1000 ms
     (MAX_STALENESS_MS == BENCHMARK_MAX_AGE_MS == 1000) · source must be REAL_VENUE_MARKET_STREAM
FACT Attempt #1 capture (data/orderbook_timeseries.db, symbol SOLUSDT, capture_id arrival-bbo-SOLUSDT):
     rows 2287 · distinct sequence (venue update id) 2287 · distinct observed_at (venue event time) 1020 ·
     distinct received_at (local) 2287 · observed 15:11:26.162Z→15:11:33.044Z · received 15:11:26.335Z→15:11:47.193Z
     => in the last ~14 s the venue update id kept advancing while the venue event time stopped advancing
NEW EVIDENCE (this round) the SAME pattern exists in the historical, accepted ETHUSDT capture of 2026-09-23:
     rows 5000 · distinct sequence 5000 · distinct observed 1905 · observed 12:42:19.405Z→12:42:48.979Z ·
     received 12:42:19.845Z→12:43:07.533Z (i.e. the same ~18 s of observed<received divergence)
INFERENCE the observed/received divergence is a property of this capture path (or of quiet books), not an
     Attempt-#1-specific defect: the local receive clock (the Gate authority) kept advancing in both captures
     and the historical capture bound both legs successfully
UNKNOWN the root cause of the venue-event-time plateau (venue-side `E` semantics vs the connector reusing a
     cached `E`) is NOT determinable from the store alone; the collector was NOT modified to explain it
NOT A BLOCKER no contract requires explaining the venue-event-time field; freshness authority stays
     local_receive_time and the 1000 ms rule is unchanged.  Recorded as an open diagnostic item, and as a
     caveat for interpreting slippage (a "fresh by receive clock" quote can be older in venue time).
```

## 8. Funding readiness

```text
FACT interface: application/binance_funding_income.BinanceFundingIncomeAdapter(
     client, symbol, account_scope, real_venue=True) is the only object that may claim
     evidence_class == REAL_VENUE_ACCOUNT_STATEMENT; it pages the read-only income endpoint
     (allowlist ('/fapi/v1/income', '/fapi/v1/time')) through a declared window and requires
     available == True and no error, plus an account_scope that matches the runtime's
     FUT-ACCT-SCOPE-1 · futures_funding_provenance() rejects any non-account-statement adapter
FACT a funding *rate* can never substitute for realized funding, and a missing/unknown funding component
     stays UNKNOWN (never zero) - the lifecycle then refuses a COMPLETE sample
UNKNOWN whether a ~30 s HEDGE round-trip inside the new window will actually yield REALIZED or
     NONE_OBSERVED attribution (8 h funding cycles make NONE_OBSERVED the expected outcome, but that is an
     expectation, not evidence).  No signed income read was performed this round: the read-only runtime
     check belongs to the authorized fresh preview.
```

## 9. Attempt ledger and Attempt #1 / Attempt #2

```text
FACT ledger data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/attempts.jsonl holds exactly 1 state row
     (unchanged this round): state ABORTED, consumed true, attempt_id HG-1-SOLUSDT-1#1,
     provenance.source = reconstructed_from_incident_record
FACT consumed_count(r3 fingerprint, HG-1-SOLUSDT-1) = 1 >= attempt_cap 1
     => the r3 + HG-1-SOLUSDT-1 key is machine-denied (replay = DENIED); r3 cannot be executed again
FACT a different key is not blocked: consumed_count(r3 fingerprint, "HG-1-SOLUSDT-2") = 0
     (and any new declaration fingerprint is a fresh key by construction)
FACT Attempt #1 = ABORTED / CONSUMED · POSITION = FLAT · EconomicSample = NOT PRODUCED (no artifact)
FACT Attempt #2 = NOT EXECUTED this round (no order, no consumption, no SUBMITTING row written)
```

## 10. Frozen Zone / REAL_TRADING_ELIGIBLE

```text
FACT Frozen Zone = ZERO-DIFF (layer5_execution · core/config/binance_env.py · core/secrets ·
     application/live_preflight.py · config/small_live · config/soak_demo) - no status, no diff
FACT governance checks this round: frozen_zone_integrity PASS · architecture_boundary PASS ·
     futures_measurement PASS (the 144 frozen-zone findings are pre-existing ignored __pycache__ artifacts)
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
FACT untouched: Candidate · Certification · StrategyDecision · TradeIntent · EvidencePackage contract ·
     C07/C08 · thresholds · production registry
```

## 11. Verification (this round)

```text
FACT declaration / authorization / window / identity: tests/test_futures_declaration_runner.py ·
     tests/test_futures_gate1_artifacts.py · tests/test_futures_measurement_lifecycle.py ·
     tests/test_futures_measurement_symbol_support.py · tests/test_funding_truth.py ·
     tests/test_funding_income_adapter.py · tests/test_binance_funding_income.py = 134 passed
FACT preview / evidence / ledger / BBO readiness: tests/test_hg1_measurement_entrypoint.py ·
     tests/test_futures_measurement_evidence.py · tests/test_futures_measurement_attempt_ledger.py ·
     tests/test_hg1_continuous_bbo_capture.py · tests/test_bbo_truth.py · tests/test_bbo_live_collector.py ·
     tests/test_futures_bbo_deployment.py = 78 passed
FACT r4 mechanism dry-run (in memory): verify_dataset_declaration True · validate_declaration PASS ·
     new fingerprint ≠ r3 fingerprint
FACT git diff --check = clean · touched-files compileall = clean · no code file changed this round
FULL SUITE = INCONCLUSIVE (full pytest was not run and is not claimed to pass)
KNOWN PRE-EXISTING (unchanged, reported not fixed): the three lint/syntax items and the preflight
     coverage failure recorded in the predecessor evidence document
```

## 12. Human Gate / remaining blockers

```text
STATE = HUMAN INPUT REQUIRED (not a technical blocker)

Required human decisions (all declaration-level):
  1. APPROVE / REJECT creating r4 as a new superseding declaration of r3
  2. window_start / window_end (24 h span; the real execution timing)
  3. direction (re-confirm LONG or choose SHORT)
  4. maximum_notional and maximum_capital (contract caps: > 0 and <= 50 USDT)
  5. authorization_id for the new attempt (PROPOSAL: HG-1-SOLUSDT-2 - must not reuse HG-1-SOLUSDT-1)
  6. whether one attempt is authorized, or several (attempt_cap per declaration is contract-fixed at 1)
  7. whether to approve the small deterministic r4 writer (PROPOSAL) so no declaration is hand-edited

After those values exist, the remaining path is deterministic and already verified:
  write r4 (new fingerprint) -> re-derive the authorization identity -> run the read-only fresh preview
  (§6 checks) -> STOP for the human execution approval.  No real order is placed by any of it.
IMMUTABLE: Attempt #1 = ABORTED / CONSUMED · replay DENIED · EconomicSample NOT PRODUCED ·
  r1/r2/r3 and all Gate-1 artifacts unchanged · Frozen Zone ZERO-DIFF · REAL_TRADING_ELIGIBLE FALSE ·
  production authority EMPTY.
```
