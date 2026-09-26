# HG-1 ATTEMPT #2 — INCIDENT RECORD（真实执行发生 · 测量在 funding 步骤失败 · 持仓平坦）

> **Type:** Incident record of one authorized real measurement attempt (venue truth, un-rewritten)
> **Date (UTC):** 2026-09-26T02:37:2x–02:39:4xZ · **Local:** 2026-09-26
> **Authorization:** Human token `APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER` (2026-09-26)
> **Declaration:** r4 · `2b5f117073ea8352d2d79864ab42b239c274a7885ea707751278d7a8f479ba26`
> **authorization_id:** HG-1-SOLUSDT-2 · window 2026-09-26T02:00:00Z → 2026-09-27T02:00:00Z (OPEN, 24 h)
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER

## 1. Pre-execution state (final execution-time preflight, 02:37:06Z — all PASS)

```text
FACT r4 validated (fingerprint 2b5f1170…ba26 · HG-1-SOLUSDT-2 · LONG · solo symbol SOLUSDT · attempt 1/1)
FACT window OPEN · account MAINNET · futures_permission True · canTrade True ·
     wallet / available margin 120.04048942 USDT
FACT protocol declared {leverage 20, CROSS, HEDGE} == observed {20, CROSS, HEDGE}
FACT SOLUSDT positionAmt 0.00 (both sides) -> flat True · venue filter TRADING · minNotional 5 · step 0.01
FACT reference price 121.6700 -> plan BUY/LONG 0.41 SOL -> estimated notional 49.8847 USDT <= cap 50
FACT attempt ledger: consumed(r4 key) 0 / 1 · ledger rows 1 (Attempt #1 reconstruction only)
FACT BBO store readable (10491 rows) · funding adapter available · account scope FUT-ACCT-SCOPE-1 approved
```

## 2. Execution facts (venue truth, un-rewritten)

```text
FACT ENTRY  order 244541185095 · trade 3554088213 · BUY / LONG · 0.41 SOL @ 121.7400
            fee 0.02495670 USDT · realizedPnl 0 · time 1790390249399 ms = 2026-09-26T02:37:29.399Z
FACT EXIT   order 244541191549 · trade 3554088249 · SELL / LONG · 0.41 SOL @ 121.7200
            fee 0.02495260 USDT · realizedPnl -0.00820000 · time 1790390250970 ms = 2026-09-26T02:37:30.970Z
FACT notional: entry 0.41 x 121.7400 = 49.9134 USDT · exit 0.41 x 121.7200 = 49.9052 USDT (<= 50 cap)
FACT fees total 0.04990930 USDT · realized PnL -0.00820000 USDT
FACT wallet 120.04048942 -> 119.98238012 USDT (delta -0.05810930)
     reconciliation: -0.00820000 - 0.04990930 = -0.05810930  EXACT MATCH
FACT position final state: SOLUSDT LONG/SHORT positionAmt 0.00 · uPnL 0 · leverage 20
     whole-account non-zero positions: NONE (fully flat)
FACT entry -> exit latency 1.571 s
FACT both legs were bound before the failure: the run reached the step AFTER the EXIT arrival-BBO bind
FACT this attempt's BBO capture (store evidence): 2119 observations for SOLUSDT, received
     02:37:20.252605Z -> 02:37:31.922076Z, venue event time 02:37:20.143Z -> 02:37:31.409Z (advancing
     normally, no plateau), capture_id arrival-bbo-SOLUSDT, 2119 distinct sequences, no gaps/disconnects
     -> the exit fill (02:37:30.970Z) is inside the capture window (EXIT bind had fresh evidence)
FACT NO protective close order was needed: the failure happened AFTER the exit leg had filled and the
     venue was already flat (flatten report: last_known_position_amt 0.00, flat_confirmed true,
     "position already flat; no close order sent") -> no period of naked exposure in this attempt
```

## 3. Failure point and exact error

```text
FACT the run ended with (console + ledger):
     MEASUREMENT FAILED: POST_ENTRY_FAILURE_FLATTENED:INVALID_REQUEST:query window not set
     (call set_query_window before fetching)
FACT failing step = funding provenance attribution inside the exit phase, i.e. AFTER
     exit fill -> exit project/reconcile -> EXIT arrival-BBO bind -> capture stop/await
FACT error origin = application/binance_funding_income.BinanceFundingIncomeAdapter.fetch_page:
     `_decode_cursor(...)` returned None -> BinanceIncomeError(INVALID_REQUEST,
     "query window not set (call set_query_window before fetching)")
```

## 4. Root cause (reproduced read-only)

```text
FACT run_measurement calls the funding provenance with the CHECK time for both bounds:
     application/futures_declaration_measurement.py  ->  futures_funding_provenance(
         entry_ts_utc=now(), exit_ts_utc=now(), ...)
     i.e. two consecutive `now()` calls instead of the two legs' real timestamps.
FACT on this host two consecutive `now()` calls are IDENTICAL: 200 of 200 samples returned the same
     string (Windows clock granularity).  So entry_ts_utc == exit_ts_utc in practice.
FACT with start == end the adapter's window cursor is undecodable:
     income_window_cursor("T","T") = "1790390261900:1790390261900" -> _decode_cursor requires
     end_ms > start_ms -> None -> fetch_page raises INVALID_REQUEST (reproduced exactly).
FACT counter-check with the REAL fill window (entry 02:37:29.399Z -> exit 02:37:30.970Z), same adapter:
     futures_funding_provenance(...) returns status NONE_OBSERVED · amount_usdt 0 · reasons ()
     -> i.e. the funding step would have SUCCEEDED and the sample could have been COMPLETE.
INFERENCE the funding step in the declaration runner is structurally unable to succeed: even when the two
     `now()` values differ (cross-tick), the window is a near-zero-length window at check time, whose
     coverage cannot be proven (my earlier repro returned FUNDING_COVERAGE_INCOMPLETE) -> UNKNOWN -> fail
     closed.  The observed raise is one of the two failure modes of the same defect.
FACT the historical Sample #1 path did it correctly (it passed the real entry/exit receive timestamps),
     which is why the defect was never seen before in that path.
```

## 5. Attempt consumption / ledger

```text
FACT ledger data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/attempts.jsonl now holds 5 rows:
     Attempt #1  HG-1-SOLUSDT-1#1  ABORTED  (reconstructed_from_incident_record)
     Attempt #2  HG-1-SOLUSDT-2#1  RESERVED -> SUBMITTING -> SUBMITTED (order 244541185095) -> ABORTED
                 failure = EXIT_PHASE_FAILURE:INVALID_REQUEST:query window not set ...
                 recorded_at 2026-09-26T02:37:41.955474+00:00
FACT consumed_count(r4 fingerprint, HG-1-SOLUSDT-2) = 1 >= attempt_cap 1
     -> the r4 attempt is CONSUMED and replay is machine-denied
FACT Attempt #1 remains ABORTED/CONSUMED (unchanged) · no ledger row was edited or deleted
```

## 6. Evidence persistence status (GAP)

```text
FACT data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/evidence.jsonl does NOT exist: no evidence
     record was persisted for this attempt.
     Reason: the persisted evidence record is written in the post-exit tail phase, which this run never
     reached; the failure path records the attempt state + failure text in the ledger only.
GAP the successful ENTRY/EXIT arrival-BBO bindings, the capture report and the reconciled fills of this
     attempt are therefore NOT durably recorded (only the venue rows in the BBO store and the Binance
     truth itself remain).  This contradicts the intent of capability B3 ("record the attempt's facts") for
     FAILED attempts.  PROPOSAL (needs its own authorization): persist a failure evidence record from the
     post-entry failure handler (same append-only writer, status FAILED + the failure classification).
```

## 7. What was NOT produced

```text
FACT EconomicSample = NOT PRODUCED · CanonicalSequence = NOT PRODUCED · ResearchRun = NOT PRODUCED
     · ResearchResult = NOT PRODUCED · ResearchEvidence = NOT PRODUCED · Candidate / Certification /
     StrategyDecision / TradeIntent = NOT PRODUCED · r5 = NOT CREATED
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY ·
     Frozen Zone = ZERO-DIFF · no additional account configuration change was made
FACT the HG-1 measurement plane submits through the measurement order client only; it does not traverse
     Policy / OMS / C07 / C08 / HITL order approval (measurement-only claim boundary).  "OMS reconciliation"
     is therefore N/A for this plane; the reconciliation performed is venue fill/fee/flat truth + ledger.
     INFERENCE-if the Human intended production-execution controls (C07/C08/HITL) to gate this measurement,
     that is a different (unimplemented) capability and should be stated explicitly at the next gate.
```

## 8. Required Human Decision (no further action taken)

```text
BLOCKER-1 (code defect, fail-closed): run_measurement passes the check time instead of the legs' real
     timestamps to the funding provenance.  Minimal fix (PROPOSAL, needs authorization):
        entry_ts_utc = str(entry_bound.local_timestamp)  ·  exit_ts_utc = str(exit_bound.local_timestamp)
     plus a regression test that the funding window spans the two legs (and that a same-tick pair can
     never produce an undecodable window).
BLOCKER-2 (persistence gap): failed attempts leave no evidence record (see §6).
FACT because r4's attempt_cap (1) is now consumed, no further attempt is possible under r4: any new attempt
     requires a new superseding declaration (e.g. r5) + new authorization id + a new 24 h window, i.e. a
     fresh Human Gate.  The current r4 window remains open until 2026-09-27T02:00:00Z but is now moot.
DECISION REQUIRED: (1) authorize the two fixes above, (2) decide whether to run a third attempt
     (new declaration/authorization/window), (3) if yes, provide the new window bounds.
```

## 9. Verification performed (read-only)

```text
FACT post-trade reads: wallet 119.98238012 · available margin 119.98238012 · canTrade True ·
     account fully flat · SOLUSDT LONG/SHORT flat (futures_hedge_flat_verification FLAT, no reasons)
FACT recent SOLUSDT userTrades returned exactly the two Attempt #2 rows plus the two Attempt #1 rows
FACT read-only income query over the REAL fill window returned NONE_OBSERVED / amount 0 (no funding event)
     -- informational only, NOT canonical evidence of the failed measurement
FACT same-tick reproduction: 200/200 consecutive now() calls identical; identical-pair window raises the
     exact observed error; real-window attribution succeeds -> root cause established, not inferred
FULL SUITE = INCONCLUSIVE (no full pytest run)
```
