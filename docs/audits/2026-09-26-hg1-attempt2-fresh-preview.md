# HG-1 ATTEMPT #2 — FRESH READ-ONLY PREVIEW RESULT (BLOCKED: SIGNED API AUTH)

> **Type:** Read-only preview evidence (no order, no attempt consumption, no live confirmation)
> **Date (UTC):** 2026-09-26T02:2x–02:27Z · **Local:** 2026-09-26 (Asia/Shanghai)
> **Declaration under preview:** r4 · `2b5f117073ea8352d2d79864ab42b239c274a7885ea707751278d7a8f479ba26`
> **Human decision authorized this preparation:** r4 APPROVED · window 2026-09-26T02:00:00Z→2026-09-27T02:00:00Z
> · authorization_id HG-1-SOLUSDT-2 · direction LONG · 50 / 50 USDT · attempt_cap 1 · r4 writer APPROVED
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER

## 1. Baseline

```text
FACT HEAD before this preview = 5628a1e (r4 created); branch master; push NOT performed
FACT attempt ledger = 1 row (ABORTED, reconstructed_from_incident_record); untouched by this preview
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · Production Authority = EMPTY
FACT no order endpoint was contacted; no live confirmation was opened; no attempt was consumed
```

## 2. Declaration / authorization / window (preview inputs)

```text
FACT r4 = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-4.json
     t4_fingerprint 2b5f1170…ba26 · sha256 c06ff5250dd3e85d05df3dd8bbe9f5f11beab5d8af2de3c0355b02f9d4b5fddd
     supersedes r3 (40a56014…04705) · symbol SOLUSDT · direction LONG · 50 / 50 USDT · attempt_cap 1
     window 2026-09-26T02:00:00Z -> 2026-09-27T02:00:00Z (exactly 24 h, OPEN)
FACT derived authorization identity = 1d935e7eb18708c0e2afafadf1500e0d107146bb1a1ae5e761dcebdd8f0bb183
FACT attempt availability: consumed_count(r4 fingerprint, HG-1-SOLUSDT-2) = 0 -> available
     (while consumed_count(r3 fingerprint, HG-1-SOLUSDT-1) = 1 -> replay DENIED)
FACT r1/r2/r3 file hashes unchanged (ef5448c6… / edefbe19… / 61486f02…)
```

## 3. Preview results

### 3.1 Canonical preview path — PASS

```text
COMMAND scripts/bm_edge_futures_declaration_execute.py --declaration <r4> --preview-only
FACT declaration validation PASS · fingerprint matches · authorization_id HG-1-SOLUSDT-2
FACT runtime base_url https://fapi.binance.com (MAINNET) · symbol SOLUSDT status TRADING (USDT-M PERPETUAL)
FACT reference price 121.9000 (/fapi/v1/ticker/price) -> quantity 0.41 SOL (step 0.01, minQty 0.01)
     -> estimated notional 49.9462 USDT <= cap 50
FACT direction = LONG (repo fix in this round: the preview now reports the declaration-level
     direction instead of the historical "DETERMINED AT EXECUTION" placeholder)
FACT entry/exit order types = MARKET (HEDGE) / MARKET reduce-only (HEDGE)
FACT attempt / window = 1/1 · 2026-09-26T02:00:00Z -> 2026-09-27T02:00:00Z
FACT output ended with STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED · NO ORDER SUBMITTED
```

### 3.2 Signed read-only account path — BLOCKED (401 / -2015)

```text
FACT credentials resolve (no secret printed): key length 64 · secret length 64 ·
     fingerprint feb7613d (matches the approved account-scope binding FUT-ACCT-SCOPE-1)
FACT public clock endpoint OK: /fapi/v1/time reachable; local-vs-server skew = 81 ms (not a timestamp issue)
FACT every SIGNED read-only call returns HTTP 401 with body
     {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action, request ip: 54.116.37.247"}
        · GET /fapi/v2/account              -> 401 -2015
        · GET /fapi/v1/positionSide/dual    -> 401 -2015
        · GET /fapi/v1/income               -> 401 -2015
     (retrying with the SERVER clock instead of the local clock gives the identical 401 -
      so this is not clock skew / recvWindow)
CONSEQUENCE unverified by this preview: position state (SOLUSDT LONG/SHORT), wallet / available margin,
     protocol metadata (declared 20x / CROSS / HEDGE vs observed), funding readability/attribution.
     The preflight's account facts are all UNKNOWN (it records an unreadable account as UNKNOWN, never as a
     fabricated value) and PositionRiskReader raises the same AUTH_ERROR.
INFERENCE the egress IP of this environment (54.116.37.247) is not authorized for this API key, or the key
     was disabled / its Futures permissions were changed after Attempt #1 succeeded from a different IP
     (2026-09-25T15:11Z).  Both are external state; nothing in the repository can or should fix them.
BLOCKER (external, human action required): signed venue reads - and therefore any real order - are
     impossible from this environment until the key's IP/permission state matches this egress.
```

### 3.3 Arrival-BBO path (public stream) — PASS

```text
COMMAND bounded read-only capture, symbols=("SOLUSDT",), max_seconds=20 (no order, no credentials)
FACT capture_id arrival-bbo-SOLUSDT · source_class REAL_VENUE_MARKET_STREAM
FACT valid_observations 1925 · invalid 0 · duplicates 0 · gaps 0 · disconnects 0 · reconnects 0
FACT local receive 2026-09-26T02:26:30.753Z -> 02:26:50.249Z (19.5 s)
FACT venue event time 2026-09-26T02:26:30.681Z -> 02:26:50.176Z (19.5 s - advancing normally)
FACT max receive latency (venue event -> local receive) = 402.8 ms << 1000 ms staleness budget
FACT store rows 7287 -> 9212 (append-only; data/ is gitignored runtime state)
CONTRACT authority unchanged: local_receive_time · staleness 1000 ms · REAL_VENUE_MARKET_STREAM required
```

### 3.4 Attempt #1 BBO anomaly — updated evidence (still UNKNOWN, still not a blocker)

```text
FACT Attempt #1 (2026-09-25) and the historical ETHUSDT capture (2026-09-23) both show a plateau in the
     venue event time while the update id and the local receive clock kept advancing
FACT THIS preview capture shows no plateau at all: venue event time tracked the receive clock for the whole
     19.5 s window
INFERENCE the plateau is intermittent (session-specific), not a structural property of the capture path
UNKNOWN root cause remains undetermined; the collector was NOT modified to explain it
NOT A BLOCKER the Gate authority clock is local_receive_time and the 1000 ms rule is unchanged; the
     observed/received divergence remains a caveat for interpreting venue-time diagnostics only
```

### 3.5 Funding readiness — interface verified, runtime attribution UNVERIFIED

```text
FACT BinanceFundingIncomeAdapter(real_venue=True) is the only object allowed to claim
     REAL_VENUE_ACCOUNT_STATEMENT evidence; it is constructed with the canonical scope FUT-ACCT-SCOPE-1
BLOCKER the read-only income query cannot be exercised while signed calls return 401 -2015 (§3.2),
     so funding readability/attribution for a ~30 s round-trip stays UNKNOWN - never assumed, never zero
PROPOSAL after the IP/permission blocker is cleared, re-run this preview; funding attribution then becomes a
     testable claim (REALIZED or NONE_OBSERVED) instead of an expectation
```

## 4. Verdict

```text
STATE C — BLOCKED BEFORE EXECUTION

blocking artifact : Binance API authorization for this environment's egress IP
blocking check    : signed read-only calls /fapi/v2/account · /fapi/v1/positionSide/dual · /fapi/v1/income
observed value    : HTTP 401 {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action,
                    request ip: 54.116.37.247"}
required correction (human / external): allowlist 54.116.37.247 for this API key (or remove the IP
                    restriction / run from the already-approved egress) and confirm the key still has
                    Futures permissions; then re-run this read-only preview.

Everything else that this preview could verify is PASS: declaration/authorization/window binding,
attempt availability (replay of Attempt #1 remains DENIED), symbol SOLUSDT, venue filter, sizing within the
50 USDT cap, direction LONG, order-type semantics, and the arrival-BBO path (fresh, real venue stream,
402.8 ms latency, zero gaps/disconnects).
```

## 5. Non-actions (this preview)

```text
NO order endpoint · NO order · NO live_confirmation · NO --execute · NO attempt consumption
NO ledger write (still exactly 1 reconstructed Attempt #1 row) · NO EconomicSample · NO r5
NO Candidate / Certification / StrategyDecision / TradeIntent / C07 / C08 change
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
Attempt #1 = ABORTED / CONSUMED · Attempt #2 = NOT EXECUTED · push NOT performed
```

## 6. Verification (this round)

```text
pytest tests/test_futures_declaration_runner.py tests/test_hg1_live_branch_mock_matrix.py
     tests/test_hg1_venue_projection_and_flatten.py -q = 63 passed
pytest tests/test_futures_declaration_writer.py = 15 passed · (writer+runner together) 27 passed
ruff clean on the touched file(s) · git diff --check clean
governance: frozen_zone_integrity PASS · architecture_boundary PASS · futures_measurement PASS
FULL SUITE = INCONCLUSIVE (full pytest not run)
```

## 7. Next step

```text
1. Human/external: clear the 401 -2015 IP/permission blocker (§4)
2. Re-run this read-only preview (same commands; no code change needed) and confirm §3.2/§3.5 turn PASS
3. Only then: HUMAN GATE — APPROVE / REJECT REAL MEASUREMENT EXECUTION (r4, authorization HG-1-SOLUSDT-2,
   window 2026-09-26T02:00:00Z -> 2026-09-27T02:00:00Z, attempt 1/1)
```

## 8. Re-run (2026-09-26T02:30Z) — 401 CLEARED, new blocker: SOLUSDT leverage mismatch

Same r4, same read-only commands, no code change, no r4 recreation, no order.

```text
FACT r4 unchanged: sha256 c06ff5250dd3e85d05df3dd8bbe9f5f11beab5d8af2de3c0355b02f9d4b5fddd ·
     t4_fingerprint 2b5f1170…ba26 · load_and_validate_declaration PASS at 02:30:51Z (window OPEN, ends
     2026-09-27T02:00:00Z)
FACT attempt ledger unchanged: 1 row (ABORTED, reconstructed) · consumed_count(r4 key) = 0 (still available)
     · consumed_count(r3 key) = 1 (replay still DENIED) · nothing was consumed by this re-run

PREVIOUSLY BLOCKED SIGNED CHECKS — NOW AVAILABLE (§3.2 CLEARED)
FACT credentials resolve (fingerprint feb7613d) and every signed call succeeds:
     · GET /fapi/v2/account        -> canTrade True · futures_permission True ·
                                      wallet 120.04048942 USDT · available margin 120.04048942 USDT
     · GET /fapi/v1/positionSide/dual -> HEDGE
     · GET /fapi/v2/positionRisk   -> 1814 rows read successfully
     · GET /fapi/v1/income         -> read-only page OK, coverage 2026-09-24T02:30:18Z ->
                                      2026-09-26T02:30:18Z, records 0, has_more False, error None
FACT account scope: binding FUT-ACCT-SCOPE-1 · CANONICAL_ACCOUNT_SCOPE_APPROVED True · key fingerprint
     matches the approved binding
FACT capital check: wallet 120.04048942 USDT vs required ~2.50 USDT margin (49.83/20) + fees -> sufficient
FACT funding adapter: available True · is_account_statement_adapter True (REAL_VENUE_ACCOUNT_STATEMENT)
     · the income endpoint is readable over a declared window; realized attribution for a ~30 s round-trip
       remains to be observed at execution (0 income rows in the last 48 h -> NONE_OBSERVED is the expected
       outcome, still an INFERENCE, never assumed as evidence)
FACT positions: SOLUSDT LONG positionAmt 0.00 · SHORT positionAmt 0.00 -> futures_hedge_flat_verification
     = FLAT (flat True, no reasons)
FACT canonical preview re-run: MAINNET · SOLUSDT TRADING · direction LONG · estimated notional 49.8314 USDT
     <= cap 50 · window/attempt 1/1 · ended "STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED ·
     NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED"

NEW BLOCKER — PROTOCOL METADATA DECLARED/OBSERVED MISMATCH (SOLUSDT)
FACT per-symbol venue leverage (GET /fapi/v2/positionRisk):
     BTCUSDT 20x · ETHUSDT 20x · SOLUSDT 37x   (all marginType cross, isolated False)
FACT the Gate-1 declared protocol metadata is leverage 20x / CROSS / HEDGE, and the Gate-1 decision
     package requires declared/observed agreement with mismatch FAIL-CLOSED
     (docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md §2 A4 / §6)
FACT the measured symbol (SOLUSDT) is therefore at 37x while the declaration says 20x; margin mode and
     position mode DO match (CROSS / HEDGE)
FACT the aggregated account-facts leverage now reports UNKNOWN (None) precisely because the governed
     symbols disagree ({20, 37}); before capability A the aggregation looked only at BTC/ETH, so this
     mismatch was invisible to the preflight even though SOLUSDT was already the measured symbol
INFERENCE Attempt #1's preflight "leverage = 20 ✔" recorded the BTC/ETH-derived aggregate, not SOLUSDT's
     own per-symbol leverage
GAP (recorded, not fixed): run_measurement itself does not enforce the declared protocol metadata - only
     the preflight report does - so this mismatch would NOT stop a live run mechanically

REQUIRED CORRECTION (human decision, no code change by this stage)
  option (a) set SOLUSDT leverage to 20x on the venue so observed == declared (a venue account setting,
             not an order; it is an account-state change and is NOT covered by the current authorization)
  option (b) approve a declared-protocol-metadata change (per-symbol leverage declaration) - this is a
             governance change to DECLARED_PROTOCOL_METADATA and needs its own Human Gate + Change Ledger row
  recommendation record whichever is chosen, then re-run this same preview; do not proceed to the
             execution gate while the measured symbol's leverage disagrees with the declaration

STATE after the re-run = STATE C — BLOCKED BEFORE EXECUTION (blocker moved from venue API authorization
to the SOLUSDT leverage mismatch)
```

## 9. Human-approved leverage correction + preview verification (2026-09-26T02:32–02:33Z)

Human decision: option (a) — set SOLUSDT leverage 37x -> 20x so the venue matches the approved declaration.
No other account state change was authorized or performed.

```text
FACT baseline read (BEFORE): SOLUSDT LONG/SHORT leverage 37 · marginType cross · positionAmt 0.00
FACT the ONE account-state call made (a leverage/account-config endpoint, NOT an order endpoint):
     POST /fapi/v1/leverage   symbol=SOLUSDT  leverage=20  (signed, recvWindow 5000)
     response 200 {"symbol":"SOLUSDT","leverage":20,"maxNotionalValue":"8000000"}
FACT read-back (AFTER, canonical read-only client): SOLUSDT LONG/SHORT leverage 20 · marginType cross ·
     positionAmt 0.00 ; BTCUSDT / ETHUSDT leverage unchanged (20)
FACT no order endpoint was called, no order created, no --execute, no live_confirmation, no position opened
     or closed, no Frozen Zone change, no REAL_TRADING_ELIGIBLE change, no DECLARED_PROTOCOL_METADATA change

REQUIRED VERIFICATION CHECKLIST (all after the change, 2026-09-26T02:32:59Z)
  1 SOLUSDT observed leverage = 20x ................ PASS (LONG 20 · SHORT 20)
  2 declared leverage = 20x ...................... PASS (DECLARED_PROTOCOL_METADATA unchanged)
  3 margin mode = CROSS .......................... PASS (declared CROSS · observed cross)
  4 position mode = HEDGE ........................ PASS (declared HEDGE · observed HEDGE)
  5 SOLUSDT position = FLAT ...................... PASS (LONG 0.00 · SHORT 0.00; hedge flat verification FLAT)
  6 account / balance / available margin ......... PASS (MAINNET · futures_permission True · canTrade True ·
                                                    wallet 120.04048942 · available margin 120.04048942)
  7 funding adapter / signed income .............. PASS (available True · REAL_VENUE_ACCOUNT_STATEMENT ·
                                                    read-only income page OK, 0 records, error None)
  8 BBO freshness ................................ PASS (fresh bounded capture: 1279 valid observations ·
                                                    REAL_VENUE_MARKET_STREAM · 0 invalid/duplicates/gaps/
                                                    disconnects · venue event time advancing ·
                                                    max receive latency 623.9 ms <= 1000 ms budget)
  9 attempt availability = 1/1 ................... PASS (consumed_count(r4 key) = 0 of cap 1 ·
                                                    ledger still exactly 1 reconstructed Attempt #1 row)
 10 window = OPEN ................................ PASS (r4 valid at 02:32:59Z; ends 2026-09-27T02:00:00Z)
FACT protocol declared/observed agreement now TRUE (was FALSE with 37x)
FACT canonical preview re-run (02:33Z): MAINNET · SOLUSDT TRADING · direction LONG · 0.41 SOL ·
     estimated notional 49.8683 USDT <= cap 50 · attempt/window 1/1 · ended "STATE B — REAL ORDER HUMAN
     CONFIRMATION REQUIRED · NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED"

STATE after this step = all preview checks PASS, measurement NOT executed.
NEXT = HUMAN GATE — APPROVE / REJECT REAL MEASUREMENT EXECUTION
       (r4 · authorization HG-1-SOLUSDT-2 · window 2026-09-26T02:00:00Z -> 2026-09-27T02:00:00Z ·
        attempt 1/1 · direction LONG · cap 50 USDT)
RESIDUAL NOTE (unchanged, non-blocking): run_measurement itself does not enforce declared protocol metadata
     - only the preflight report does.  The venue now matches the declaration, so this is a hardening item,
     not a blocker (PROPOSAL for a future capability, not implemented here).
```
