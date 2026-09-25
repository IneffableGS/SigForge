# HG-1 ATTEMPT #2 — EXECUTION READINESS REPAIR (A/B/C/D) EVIDENCE REPORT

> **Type:** Implementation + verification evidence record (capabilities A–D)
> **Date (local, Asia/Shanghai):** 2026-09-26 · **UTC writes:** 2026-09-25T16:3x–16:5xZ
> **Baseline HEAD:** `7d77bcc371373aac10fc56d216407b48b891a3a2`
> **Human Gate:** HG-1 Attempt #2 Execution Readiness, capabilities A/B/C/D approved (2026-09-25)
> **Claim labels** follow `docs/governance/2026-09-ai-development-anti-drift-protocol.md`
> (FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER).

## 1. Baseline

```text
FACT HEAD at start        = 7d77bcc371373aac10fc56d216407b48b891a3a2 (branch master, origin/master synced)
FACT HEAD after this round= 3b9cc4d3e37c  (4 capability commits, see §7); NOT pushed (this round forbids push)
FACT pre-existing local changes at start = 2 modified (scripts/bm_edge_futures_declaration_execute.py,
     src/sigforge/contracts/futures_measurement.py) + 5 untracked (.codex/, incident record,
     fresh-preview blocker, docs_corpus.json, symbol-support test)
FACT r1/r2/r3             = unchanged (t4 5fcc579f… / bfa85dd0… / 40a56014…; `git status` clean for those paths)
FACT r4                   = NOT CREATED · new authorization = NOT CREATED · new window = NOT CREATED
FACT Attempt #1           = ABORTED / CONSUMED · POSITION = FLAT · EconomicSample = NOT PRODUCED
FACT Attempt #2           = NOT EXECUTED · fresh preview = NOT RUN · order = NOT SUBMITTED
FACT REAL_TRADING_ELIGIBLE= FALSE · Production Strategy Authority = EMPTY (registry records = [])
FACT account scope        = FUT-ACCT-SCOPE-1 (binding artifact unchanged, approved 2026-09-23)
```

## 2. Capability A — SOLUSDT governed support

```text
FACT contract  src/sigforge/contracts/futures_measurement.py
   GOVERNED_MIN_NOTIONAL = {BTCUSDT: 50, ETHUSDT: 20, SOLUSDT: 5}      (USDT, USDⓈ-M venue floors)
   SUPPORTED_FUTURES_SYMBOLS = frozenset(GOVERNED_MIN_NOTIONAL)        (single symbol source)
   DEFAULT_RESEARCH_UNIVERSE = ("BTCUSDT", "ETHUSDT")                  (Gate-1 default universe)
   VenueFilter._symbol and FuturesScope._symbols validate against SUPPORTED_FUTURES_SYMBOLS;
   FuturesScope default symbols = DEFAULT_RESEARCH_UNIVERSE
FACT derived sites (single source, no second list)
   futures_research_identity.draft_futures_identity default symbols -> DEFAULT_RESEARCH_UNIVERSE
   futures_preflight.collect_account_facts protocol-fact rows -> SUPPORTED_FUTURES_SYMBOLS
   futures_preflight.run_preflight symbols default -> DEFAULT_RESEARCH_UNIVERSE
   futures_bbo_deployment.DEFAULT_SYMBOLS -> DEFAULT_RESEARCH_UNIVERSE
FACT one literal BTC/ETH pair remains in src/sigforge (the DEFAULT_RESEARCH_UNIVERSE definition itself):
   a repository-wide scan of src/sigforge for a literal ("BTCUSDT","ETHUSDT") pair returns exactly 1 site
FACT governance record = docs/governance/2026-09-25-sol-governed-venue-floor.md + CHANGE-LEDGER CHG-2026-09-049
   decision / source (fresh mainnet exchangeInfo MIN_NOTIONAL = 5 USDT) / scope / effective time /
   governed symbols / minimum notional / reason / immutability statement
FACT historical Gate-1 materialized artifacts untouched (admission / authorization / dataset_declaration /
   t4_final_declaration / identity / identity_binding / lock / evidence/sample1.json / declarations r1-r3)
DECISION recorded there: the unit's *declaration-plane measurement scope* includes SOLUSDT (authorized by the
   Human-approved declaration r3 / HG-1-SOLUSDT-1); the BM-AUTH-2 path and its artifacts stay unchanged.
BLOCKER (residual, for the human): widening the unit's *admitted* universe (admission.json) or the
   BM-AUTH-2 allowlist itself is NOT performed by this round and would need its own decision.
```

## 3. Capability B — canonical live entrypoint + evidence persistence

```text
FACT scripts/bm_edge_futures_declaration_execute.py
   · _run_live() no longer raises LIVE_BRANCH_NOT_EXERCISED_IN_THIS_ROUND
   · it is thin orchestration: credentials -> canonical account-scope ref -> measurement order client ->
     PositionRiskReader(FuturesReadOnlyAccountClient) -> BinanceFundingIncomeAdapter(real_venue=True) ->
     attempt store -> evidence recorder -> application.futures_declaration_measurement.run_measurement
   · no order / direction / risk / flatten / projection / BBO logic is copied; no legacy import
     (sample1 chain) and no raw transport (urllib) remain in the file
   · the unused _public_market_snapshot() helper added in an earlier round was removed
FACT human gate ordering: with --execute the exact confirmation string is checked BEFORE credentials,
   network or preview (`assert_order_confirmation` first); --preview-only remains the default path
FACT failure reporting: a denied replay / persistence failure / unresolved exposure prints
   `MEASUREMENT FAILED: <code>` and returns exit code 2 (never a silent success)
FACT evidence persistence application/futures_measurement_evidence.py
   record = declaration path+fingerprint, identity (unit/lock/identity/dataset/mapping/procedure),
   authorization (id/caps), scope (symbol/direction/notional/capital/window/account scope),
   entry+exit submission/ack/venue truth, entry/exit fill projections, per-leg arrival-BBO diagnostics
   (authority_clock=local_receive_time, venue_event_time, local_receive_time, arrival_age_ms, source,
   source_class, bid/ask, slippage), funding, flat, capture, projection probe, EconomicSample,
   canonical sequence, research_run_id, attempt ledger block, terminal status, safety flags
FACT writer = append-only JSONL under data/futures_measurement/<unit>/evidence.jsonl (fsync per append,
   never rewrite); `data/` is gitignored, so this is runtime state, not repository content
FACT B4 semantics: a recorder failure raises EVIDENCE_PERSISTENCE_FAILURE inside the post-exit phase, is
   routed through the existing F3 post-entry handler (venue truth decides; nothing is sent when already
   flat) and the run never returns a result
NOTE (deliberate split): failure classification of a failed attempt is recorded by the attempt ledger
   (capability C), not duplicated into the evidence record - one writer per fact.
```

## 4. Capability C — attempt ledger + replay prevention

```text
FACT application/futures_measurement_attempt_store.py, ledger =
   data/futures_measurement/<unit>/attempts.jsonl (append-only, fingerprint-stamped rows, derived counts,
   no mutable counter).  NOT the HG-BM store (different plane, different caps/identities).
FACT states: RESERVED -> SUBMITTING -> SUBMITTED -> ABORTED | COMPLETE
   consumption = SUBMITTING (written immediately BEFORE the order call) and later states; never refunded
   (HG-BM-04B semantics inherited through procedure_identity)
FACT key = (declaration_fingerprint, authorization_id); guard denies when consumed_count >= attempt_cap
   with ATTEMPT_ALREADY_CONSUMED, checked BEFORE any order
FACT crash semantics
   entry submit 前 crash  -> only RESERVED rows -> nothing consumed -> retry allowed (no order was sent)
   entry submit 后 crash  -> SUBMITTING/SUBMITTED already persisted -> replay denied
FACT runner integration: mark SUBMITTING before the venue call, SUBMITTED right after the ack, ABORTED from
   the single post-entry failure handler (only when the attempt actually crossed the boundary), COMPLETE
   only after sample + sequence + evidence record are durable; the evidence record embeds the ledger block
FACT local runtime state after this round (reconstructed Attempt #1 row, see §6):
   data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/attempts.jsonl -> 1 row, state ABORTED,
   provenance reconstructed_from_incident_record, consumed_count(r3, HG-1-SOLUSDT-1) = 1
   => the r3 + HG-1-SOLUSDT-1 key is now machine-denied for any further entry submission
```

## 5. Capability D — continuous bounded BBO capture (Option A)

```text
FACT contract UNCHANGED (D1): authority clock = local_receive_time, staleness = 1000 ms
   (asserted: MAX_STALENESS_MS == BENCHMARK_MAX_AGE_MS == 1000; bbo_live_status().arrival_semantics ==
   "local_receive_time"; source_class REAL_VENUE_MARKET_STREAM still required; no synthetic/fallback quote)
FACT lifecycle (D2): ONE bounded capture session now spans the whole round-trip -
   start capture -> entry preparation -> entry submission/fill -> ENTRY bind -> exit preparation ->
   exit submission/fill -> EXIT bind -> stop signal -> capture report
   (asserted by execution order: capture < entry:BUY/LONG and bind:EXIT < capture_stopped_by_signal)
FACT early stop: capture_book_ticker_bounded accepts a stop_event and ends the same bounded session on the
   signal (before deadline/message cap); CaptureReport.stopped_by_signal records the cause;
   run_bounded_capture forwards it; max_seconds stays the hard upper bound
FACT failure paths (D3): a pre-entry failure (probe / attempt-guard denial) closes the session;
   the post-entry handler sets the stop signal FIRST, then flattens, then closes the session (best effort,
   bounded by CAPTURE_STOP_GRACE_S) -> exposure safety wins and no session leaks;
   a capture task that fails after the exit bind is a hard failure (asserted), never swallowed
FACT diagnostics (D4/D5): per-leg venue_event_time / local_receive_time / arrival_age_ms recorded in the
   evidence record; the diagnostic never replaces the local-receive authority clock
ROOT CAUSE (FACT): the previous code awaited the single finite pre-execution capture BEFORE building the
   exit leg, so the exit fill could only bind within 1000 ms of the capture's last observation.  The
   recorded store (data/orderbook_timeseries.db) shows SOLUSDT observations received
   15:11:26.334879Z -> 15:11:47.192768Z with venue event times ending 15:11:33.044Z, while Attempt #1's
   closing fill is 15:12:18.661Z -> 31.468 s after the last observation -> EXIT BINDING was IMPOSSIBLE
   for that fill (so that round-trip could not have produced a COMPLETE sample even with F1 fixed).
UNKNOWN (recorded, not resolved): the same store shows repeated rows whose venue event time stopped
   ~14 s before the window ended while local receives continued -> the collector's venue-time freeze
   cause is not determinable from the store alone; the freshness rule (receive clock) is unaffected but
   this deserves a dedicated evidence check before relying on venue-time diagnostics.
```

## 6. Attempt #1 backfill

```text
FACT one row was written for (r3 fingerprint 40a56014…, authorization HG-1-SOLUSDT-1):
   state = ABORTED, consumed = true, attempt_id = HG-1-SOLUSDT-1#1,
   exchange_order_id = 244405184774 (historical entry order), detail.entry_trade_id = 3552680183,
   detail.exit_order_id = 244405309261, detail.exit_trade_id = 3552682854,
   detail.position_final_state = FLAT, detail.economic_sample = NOT_PRODUCED,
   detail.measurement_complete = false, failure = EXECUTION_FILL_ROW_MALFORMED (entry fill projection)
FACT provenance = {"source": "reconstructed_from_incident_record",
   "source_artifact": "docs/audits/2026-09-25-hg1-attempt1-incident-record.md",
   "reconstructed_from_incident_record": true}   -> never presented as a runtime-generated original row
FACT the row cannot express a COMPLETE sample / ResearchResult / Candidate / Certification (asserted)
FACT idempotent: a second backfill call writes nothing
FACT the incident record itself was NOT modified; it is now committed for traceability (see §7)
```

## 7. Verification

```text
COMMITS (no push, as instructed)
  0c76e0b feat(futures): govern SOLUSDT with a single measurement symbol source          (A)
  58d97c3 feat(futures): add the canonical live entrypoint and append-only evidence      (B)
  af07e5a feat(futures): enforce attempt consumption with an append-only ledger          (C)
  3b9cc4d fix(futures): cover the exit leg with one continuous bounded BBO capture        (D)
  + this evidence report (documentation, TYPE A)

TESTS (targeted only; full pytest NOT run -> FULL SUITE = INCONCLUSIVE)
  FACT A: tests/test_futures_measurement_symbol_support.py 8 · test_futures_research_identity.py ·
          test_futures_gate1_artifacts.py · test_futures_measurement_runtime.py -> 56 passed
  FACT B: test_hg1_measurement_entrypoint.py 5 · test_futures_measurement_evidence.py 6 ·
          test_hg1_live_branch_mock_matrix.py (entry/evidence/ledger/D cases) · F1/F2/F3 regressions
  FACT C: test_futures_measurement_attempt_ledger.py 10 (reserved-only retry, replay denial, crash on both
          sides of the submission boundary, append-only/derived counts, key isolation, cap>1, fail-closed
          write/corrupt/empty-key cases, backfill provenance + idempotence + blast radius)
  FACT D: test_hg1_continuous_bbo_capture.py 4 (contract unchanged, stop-before-deadline, no-signal
          deadline, report diagnostic) + mock-matrix lifecycle cases
  FACT aggregate run of 16 HG-1/futures/BBO files = 234 passed
  FACT governance suite tests/governance = 133 passed
  FACT ruff on all touched files = clean (after removing one unused import in the new D test file)
  GAP (pre-existing, NOT introduced here, NOT fixed - scope discipline):
     · src/sigforge/application/futures_measurement_order_client.py: unused imports `time`, `BinanceCredentials`
     · src/sigforge/application/bbo_live_collector.py: unused imports `field`, `Iterable`,
       `FillBenchmarkBinding`, `execution_slippage_bps`
     · scripts/research/rg05_v2_execute.py: pre-existing SyntaxError (walrus in keyword-argument position)
       -> `python -m compileall scripts` is therefore not clean repo-wide; all files touched by A-D compile
  FACT compileall clean for the files touched by A-D
  FACT git diff --check = clean
```

## 8. Frozen Zone result

```text
FACT Frozen Zone = ZERO-DIFF for all four commits:
   src/sigforge/layer5_execution · src/sigforge/core/config/binance_env.py · src/sigforge/core/secrets ·
   src/sigforge/application/live_preflight.py · config/small_live · config/soak_demo
   -> `git status --short` and `git diff` are empty for those paths
FACT governance check frozen_zone_integrity = PASS (violations 0; the 144 findings are pre-existing
   ignored __pycache__ artifacts under the frozen directories)
FACT architecture_boundary = PASS · futures_measurement = PASS · bootstrap_measurement = PASS
FACT governance_state = PENDING with PRE-EXISTING pending reasons unrelated to this work
   (p5 chain FAIL_CLOSED for missing days 2026-08-31..09-03; post-p5 readiness audit FAIL_CLOSED)
   -> reported, not touched
FACT no capability required a Frozen Zone change
```

## 9. REAL_TRADING_ELIGIBLE result

```text
FACT REAL_TRADING_ELIGIBLE = FALSE (unchanged; the readiness flag is emitted only by the small-live
   readiness surface and was not touched)
FACT Production Strategy Authority = EMPTY (config/production/strategy_registry.json records = [])
FACT canonical boundaries untouched: no Candidate, no Certification, no Authority, no EvidencePackage,
   no StrategyDecision, no TradeIntent, no Policy/OMS/Layer5 change
FACT claim_boundary stays measurement-only for this unit
```

## 10. Remaining Human Gate

```text
STATE = EXECUTION READINESS READY (A/B/C/D implemented, verified, committed; nothing executed for real)

NEXT HUMAN GATE (not started by this round):
   1. r4 declaration (new superseding declaration; r1/r2/r3 unchanged)
   2. new authorization id + attempt scope
   3. new measurement window (must be exactly 24 h and open at validation time)
   4. fresh preview (read-only) and the human order confirmation

EXPLICIT NON-ACTIONS this round
   Attempt #1 = ABORTED / CONSUMED · Attempt #1 = NO EconomicSample · Attempt #2 = NOT EXECUTED
   r4 = NOT CREATED · new authorization = NOT CREATED · new window = NOT CREATED
   fresh preview = NOT RUN · order = NOT SUBMITTED · order endpoint = NOT CALLED
   REAL_TRADING_ELIGIBLE = FALSE · push = NOT PERFORMED

REMAINING GAPS / UNKNOWNS (for the next gate)
   · the live path is verified with injected collaborators and a real runtime, NOT against Binance
     (FORBIDDEN-SHORTCUTS #15: a code path is not a verified runtime path) -> UNKNOWN until an authorized run
   · the funding adapter's real-venue availability/attribution is unproven for a ~30 s HEDGE round-trip
   · the venue-event-time freeze anomaly in Attempt #1's BBO store (§5) is unexplained
   · downstream of a COMPLETE sample (ResearchResult / ResearchEvidence handoff) is out of scope here
   · the attempt ledger and evidence files live under gitignored `data/` (runtime state, by design)
```
