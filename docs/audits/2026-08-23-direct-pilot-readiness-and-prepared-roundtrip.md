# Direct Mainnet Pilot — Final Readiness + Prepared Round-Trip

- Date: 2026-08-23 (UTC); HEAD (wave start) `c30e4a9`.
- Purpose: final readiness audit of the Direct (manual/HITL small-capital)
  Mainnet pilot path, fully isolated from the Research/Certification chain.

## 1. Readiness gate — 13/13 PASS (offline, with runtime-truth evidence)

`sig-forge pilot readiness --phase mainnet200 --runtime-truth
pilot_data/pilot/mainnet_runtime_truth_20260822T120147Z.json`

config_valid, symbol_allowlist (SOL/USDT), leverage_one, notional_cap=200,
auto_confirm_modes=[], force_open=False, capital_band 100-200, risk_yaml,
data_isolation, credential_boundary (present; values never read), watchdog
enabled, live_preflight offline PASS, runtime_truth evidence present.
`trading_authorized=False` (per-approval HITL is the authorization; the
global flag is never auto-set).

## 2. Prepared single Mainnet round-trip (STOPPED at human confirm)

- `sig-forge pilot request --phase mainnet200 --consent-real --notional 5.6`
- **approval_id: `appr-b1dc061459`** (run `cli-mainnet-20260823T055653Z`,
  SOL/USDT open_long, leverage=1, size 0.028, valid until 06:06:53Z)
- Pre-trade safety gate passed in-process (incl. safety_state=normal, 0
  pending before this approval). NO order was placed; NO confirm executed.
- Read-only re-verification: venue flat (position 0, regular 0, algo 0),
  OMS flat, ledger unresolved 0.
- **Next human action**: `sig-forge pilot confirm --approval-id
  appr-b1dc061459 --consent-real` (per-approval human consent), then the
  standard protection/exit/reconciliation chain.

## 2b. Fresh prepared approval (2026-08-23T07:10:33Z)

- The first prepared approval (`appr-b1dc061459`) expired at 06:06:53Z
  without human confirm (10-minute HITL window; the approval manager refused
  a post-expiry reject, fail-closed). A fresh request was created:
- **approval_id: `appr-a22316c731`** (run `cli-mainnet-20260823T071033Z`,
  SOL/USDT, leverage=1, notional 5.6, valid until 2026-08-23T07:20:33Z)
- Pre-trade safety gate passed in-process; read-only re-verification: venue
  flat (position 0, regular 0, algo 0), OMS flat, ledger unresolved 0,
  orders_placed 0.
- **Status: MAINNET_READY / PREPARED_AWAITING_HUMAN_CONFIRM.** No order was
  placed; no approval was consumed; no REAL_TRADING_ELIGIBLE change.
- **Human action (within validity window):**
  `sig-forge pilot confirm --approval-id appr-a22316c731 --consent-real`

## 2c. Fresh prepared approval (2026-08-23T07:21:50Z)

- `appr-a22316c731` expired at 07:20:33Z without human confirm. A fresh
  request was created per the standing procedure:
- **approval_id: `appr-172575f5b6`** (run
  `cli-mainnet-20260823T072149Z`, SOL/USDT, leverage=1, notional 5.6,
  valid until 2026-08-23T07:31:49Z)
- Pre-trade gate passed in-process; read-only re-verification: venue flat
  (position 0, regular 0, algo 0), OMS flat, ledger unresolved 0,
  orders_placed 0.
- **Status: MAINNET_READY / PREPARED_AWAITING_HUMAN_CONFIRM.** No order, no
  confirm, no REAL_TRADING_ELIGIBLE change.
- **Human action (within validity window):**
  `sig-forge pilot confirm --approval-id appr-172575f5b6 --consent-real`

## 3. Isolation

- This path is NOT a CERTIFIED_CANDIDATE promotion; it never writes
  certification/promotion evidence and never sets REAL_TRADING_ELIGIBLE.
- R2 (PASS) and R3 (COMPLETED-NO-CANDIDATE) do not block or gate this path.
