# HG-1 r5 PREPARATION — READ-ONLY READINESS + BBO LATENCY FINDING

> **Type:** Read-only preparation evidence (no r5 created, no order, no account change)
> **Date (UTC):** 2026-09-26T02:49–02:52Z · **Local (Asia/Shanghai):** 2026-09-26
> **Baseline HEAD:** `8c9d0e2931a93244095ebcf8dfc01e30b0ad1c56` (Fix A + Fix B) · ahead of origin/master 14 · no push
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER

## 1. Baseline confirmation

```text
FACT HEAD 8c9d0e2 = fix(futures): bind funding provenance to execution timestamps (Fix A + Fix B)
FACT branch master · origin/master behind by 14 · workspace clean except 3 previously-excluded untracked paths
FACT governance: frozen_zone_integrity PASS · architecture_boundary PASS · futures_measurement PASS
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · production registry records = 0
FACT r4 = 2b5f1170…ba26 (HG-1-SOLUSDT-2) · attempt consumed (ledger ABORTED) · replay DENIED
FACT attempt ledger = 5 rows: Attempt #1 ABORTED(reconstructed) · r4#1 RESERVED→SUBMITTING→SUBMITTED→ABORTED
FACT r5 = NOT CREATED · no new authorization_id created · no new window created
```

## 2. Fix A / Fix B — verified in the current code (not from reports)

```text
FACT Fix A: futures_declaration_measurement.funding_window(entry_bound, exit_bound) exists; the funding call is
     futures_funding_provenance(entry_ts_utc=funding_start, exit_ts_utc=funding_end, ...)
     · no "entry_ts_utc=now()" / "exit_ts_utc=now()" pair remains (grep: only unrelated now() uses for
       submitted_at / acknowledged_at / received_at / arrival_ts_utc / recorded_at_utc / observed_at_utc)
     · normal timestamps -> start < end (local receive timestamps)
     · same local tick -> venue timestamps disambiguate the window
     · both clocks degenerate -> window widened by FUNDING_WINDOW_MIN_MS = 1 ms
     · adapter cursor always decodable (asserted against the adapter's own _decode_cursor)
FACT Fix B: _flatten_or_raise -> _persist_failure_evidence -> existing evidence writer with status="FAILED"
     · record carries entry/exit venue truth, per-leg BBO diagnostics, flatten_report, ledger ABORTED block
     · sample=None / canonical_sequence=None / research_run_id="" -> never disguised as an EconomicSample
     · a failure to persist the failure record never masks the original failure (note appended to the raise)
     · attempt-consumption semantics untouched (ledger unchanged: 5 rows)
FACT targeted suite: 263 passed (16 HG-1 / futures / BBO / funding / evidence / ledger files), incl. the 8 new
     Fix A + Fix B regression tests
```

## 3. r5 — NOT CREATED (blocked on a human-specified window)

```text
FACT the canonical writer requires explicit bounds (--window-start / --window-end); it validates a 24 h span,
     cap range, attempt_cap = 1 and that the window is open (or future) - it does NOT invent a window.
FACT the repository's own window rule forbids deriving one:
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/t4_final_declaration.json ->
     "window_rule": "FIXED by Sample #1 Human Gate (2026-09-23): one bounded real round-trip; entry only
      within this window; no implicit now; no extension"
FACT therefore r5's window (and its authorization_id) are Human decisions; this round did not guess them and
     did not reuse r4's window:
     BLOCKER — HUMAN INPUT REQUIRED: r5 window_start_utc and window_end_utc (= start + 24 h)
     BLOCKER — HUMAN INPUT REQUIRED: r5 authorization_id (PROPOSAL: HG-1-SOLUSDT-3; must not reuse
               HG-1-SOLUSDT-2)
FACT writer readiness was proven with a DRY RUN that wrote nothing (placeholder window = r4's, explicitly
     labelled as a placeholder and NOT a proposal):
       supersedes r4 (2b5f1170…) · symbol SOLUSDT · direction LONG · 50 / 50 USDT · attempt_cap 1 ·
       hypothetical fingerprint 5e2a725e323f93917531442e2ee906c711d7a2e7acda38ae0b68d0d10f642534
       -> the canonical writer path can emit r5 immediately once the two human values above are given
```

## 4. Account-side read-only checks (signed) — ALL PASS

```text
FACT /fapi/v2/account          -> MAINNET · futures_permission True · canTrade True ·
                                  wallet 119.98238012 USDT · available margin 119.98238012 USDT
FACT /fapi/v1/positionSide/dual-> HEDGE
FACT /fapi/v2/positionRisk     -> read OK across the account; SOLUSDT LONG/SHORT positionAmt 0.00 (FLAT),
                                  leverage 20, marginType cross
FACT protocol declared {leverage 20, CROSS, HEDGE} == observed {20, CROSS, HEDGE}  (declared == observed True)
FACT account scope FUT-ACCT-SCOPE-1 (approved binding; key fingerprint matches)
FACT funding adapter: available True · REAL_VENUE_ACCOUNT_STATEMENT · the REAL Attempt #2 fill window
     (02:37:29.399Z → 02:37:30.970Z) encodes to a decodable cursor (1790390249399:1790390250970) and the
     income endpoint answers (0 records, error None) -> Fix A's window shape is accepted end to end
```

## 5. BBO read-only preview — FAILED one required check (venue→local latency)

```text
FACT bounded read-only captures for SOLUSDT (public stream, no credentials, no order):
     02:50:41-02:50:52Z  1064 obs · invalid 0 · duplicates 0 · gaps 0 · disconnects 0 ·
                          source_class REAL_VENUE_MARKET_STREAM · venue event time advancing ·
                          max_receive_latency_ms 1070.7
     02:51:16-02:51:35Z  1423 obs · invalid 0 · duplicates 0 · gaps 0 · disconnects 0 ·
                          source_class REAL_VENUE_MARKET_STREAM · venue event time advancing ·
                          max_receive_latency_ms 1089.0
     (earlier today: 402.8 ms at 02:26Z and 623.9 ms at 02:33Z)
FACT latency distribution of the 02:51 capture (venue event time -> local receive time, n = 1423):
     p50 129.7 ms · p90 806.9 ms · p99 1063.1 ms · max 1089.0 ms · 59 rows (4.1%) > 1000 ms
FAILED CHECK (as specified for this round): "max receive latency <= 1000 ms" is NOT satisfied in this
     environment; it exceeded 1 s in 2 of 3 captures today.
CONTRAST (FACT, contract semantics): the Gate's arrival-BBO binding does NOT use venue->local latency.
     gate's staleness rule = |observation.received_at_utc - fill_receive_time| <= MAX_STALENESS_MS (1000 ms)
     on the LOCAL receive clock (B3), and observations arrive at ~75/s, so a candidate observation exists
     within ~13 ms of any fill.  Attempt #2's real round-trip bound BOTH legs successfully, which is direct
     production evidence that the binding rule is satisfiable under this transport profile.
INFERENCE the >1 s values are transport/source delay (proxy/network path or the venue's event-time
     stamping), not a capture defect: the store shows zero gaps/disconnects/duplicates and a strictly
     advancing venue event clock.
DECISION REQUIRED (human): treat this as (a) an accepted interpretation caveat — the arrival quote used as
     the slippage benchmark can be up to ~1.1 s old in venue time, or (b) a blocker that requires a
     governance-level change to the binding freshness rule (venue-event age bound in addition to the
     local-receive rule).  This round did NOT change any BBO contract or threshold.
```

## 6. Preview side effects — NONE

```text
FACT before/after the canonical read-only preview (`--preview-only` on r4):
     attempt ledger rows 5 -> 5 (identical states) · evidence.jsonl still absent
FACT the preview path only validates the declaration and reads public venue data; it never touches the
     attempt ledger or the evidence writer (Fix B therefore cannot affect a preview)
FACT preview output: direction LONG · estimated notional 49.9093 USDT <= cap 50 · attempt/window 1/1 ·
     "STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED · NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED"
```

## 7. Non-actions this round

```text
NO --execute · NO live_confirmation · NO order endpoint · NO order · NO position opened or closed
NO account configuration change (no leverage / margin / position-mode change) · NO r5 created
NO new authorization_id · NO new window · NO EconomicSample / ResearchRun / ResearchResult / ResearchEvidence
NO Candidate / Certification / StrategyDecision / TradeIntent / C07 / C08 change
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · push NOT performed
```

## 8. State

```text
STATE C — BLOCKED BEFORE EXECUTION (two independent items)

BLOCKER-1 (human input)  r5 window_start_utc / window_end_utc (= start + 24 h)
                         and r5 authorization_id (PROPOSAL: HG-1-SOLUSDT-3)
                         observed: r5 NOT CREATED · declared rule: "no implicit now" (window is a Human Gate value)
                         correction: the human supplies both values; the canonical writer then emits r5 +
                         its fingerprint + the derived authorization identity, followed by the read-only preview
BLOCKER-2 (human decision) the round's required BBO check "max receive latency <= 1000 ms" was not met
                         (max 1089.0 ms · p99 1063.1 ms · 4.1% > 1 s), while the Gate's own local-receive
                         staleness rule is unaffected and real Attempt #2 bound both legs
                         correction: accept the interpretation caveat, or authorize a binding-rule change

Everything else that could be verified read-only PASSED: Fix A / Fix B in code + tests, account &
protocol consistency, funding readability and decodable real window, writer readiness, and zero preview
side effects on ledger/evidence.
```
