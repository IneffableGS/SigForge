# Mainnet Startup Recovery Blocker — Root Cause Record

- Date: 2026-08-23 (UTC); HEAD `50d286e`.
- Failure: `sig-forge pilot request --phase mainnet200 --consent-real
  --notional 5.6` -> fail-closed:
  `MAINNET truth/reconciliation not verified: startup recovery failed;
  execution truth unverified (recovery_state=failed)`.

## 1. Root cause (venue/credential boundary — NOT a code defect)

The sanctioned startup recovery failed because Binance rejected the MAINNET
API key on an authenticated read:

```text
binance {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action,
request ip: 59.125.60.83"}
```

- Reproduced on a read-only balance call and on `fetch_position_size`
  (leverageBracket endpoint). The venue refuses the key from the current
  egress IP `59.125.60.83`.
- The fail-closed behavior is CORRECT: without venue truth, the startup
  recovery must not proceed and no order may be placed. No gate was bypassed
  or weakened.
- Not a code regression: the same path worked at 08:12Z (approval
  `appr-dd0167f8f2` created, flat verified). No recent commit touches the
  exchange/credential path (latest relevant commits: pilot gate, conftest
  executor lifecycle, supplemental acquisition — all unrelated).

## 2. Failure chain

`cmd_request -> _ensure_mainnet_runtime_truth_in_process ->
ensure_live_startup_truth_and_risk -> run_trading_startup_recovery ->
ExecutionTruthStartup.run -> position_sync venue fetch ->
AuthenticationError(-2015) -> position_sync.mark_failed ->
recovery_state=failed -> truth_verified=False -> fail-closed`.

## 3. Evidence / state verification (read-only)

- Startup recovery diagnostic (`scripts/diag_startup_recovery.py`):
  `recovery_state=failed`; venue probes raise
  `-2015 Invalid API-key, IP, or permissions ... request ip: 59.125.60.83`.
- Local OMS (`pilot_data/sigforge.db`): 1 position row = `closed`
  (P4-3, opened 2026-08-22T11:50:56Z / closed 11:51:27Z); 20 terminal order
  rows; **no open positions, no open orders**.
- Audit ledger 2026-08-23: **0 execution events** (no real orders placed);
  5 pending-approval records (all expired without confirm, none consumed).
- Last live flat verification before the failure: 2026-08-23T08:12Z (flat:
  venue position 0, regular 0, algo 0; OMS flat; ledger unresolved 0).
- Live venue re-verification is currently IMPOSSIBLE (auth blocked) — this is
  the honest limitation; no claim of live flat is made beyond the last
  verified state + zero executions since.

## 4. Required human action (venue-side, external)

1. Add the current egress IP **59.125.60.83** to the Binance MAINNET API
   key's IP allowlist (or restore the previously allowed IP / verify key
   permissions), then re-run:
   `sig-forge pilot request --phase mainnet200 --consent-real --notional 5.6`
2. After the request creates a valid approval, the standing HITL confirm
   applies: `sig-forge pilot confirm --approval-id <id> --consent-real`.

No code change is warranted: the fail-closed startup recovery is functioning
as designed.
