# First Live Trade Report — Small-Capital Live Experiment

**Date:** 2026-08-06 (Asia/Shanghai) · UTC capture: 2026-08-06T02:58Z
**Branch:** `codex/small-live-experiment` @ `016849d` (worktree `D:\SigForge\.worktrees\small-live-experiment`)
**Profile:** `config/small_live` + `data/small_live` (isolated)
**Authorization:** Single-trade, ≤4 USDT, HITL, one-shot (no auto-trading, no position increase, no second order)
**Verdict:** **PRE-TRADE CHECK FAILED → STOPPED. No order submitted. No approval created. No code/config/database change.**

---

## Summary

The final pre-trade check was executed (read-only) against Binance USDT-M mainnet with the `small_live`
profile. Three hard blockers were found, any one of which independently forbids the trade:

1. **Kill switch is ACTIVE** — safety state persisted as `halted`, `kill_switch=true`, `opens_allowed=false`
   (left by the 2026-08-06 flatten drill at 02:45:33Z; not resumed afterwards).
2. **Venue futures equity = 0 USDT** — required `equity ∈ [100, 200] USDT`.
3. **≤4 USDT notional is below the Binance BTCUSDT venue minimum** —
   `LOT_SIZE.minQty = 0.001 BTC` and `MIN_NOTIONAL = 50 USDT` (≈64.5 USDT at the current ~64,532 price).
   The authorized size cap cannot be satisfied on this venue/symbol at all.

Per the explicit instruction "任意一项 FAIL：立即停止；不要自动修复；报告具体 blocker",
no resume / funding / order / workaround was attempted.

---

## PRE-TRADE (final check)

| # | Check | Result | Evidence |
|---|-------|--------|----------|
| 1 | mode=live | PASS | `build_live_app(config/small_live, data/small_live)` → `app.mode = live` |
| 2 | backend=native | PASS | `app.settings.execution.backend = native` |
| 3 | venue=Binance mainnet | PASS | Adapter `BinanceExchange`; `build_live_app` forces `testnet=False` (mainnet); raw exchange `defaultType=future` |
| 4 | symbol=BTC/USDT | PASS | `config/small_live/sigforge.yaml` → `symbols: [BTC/USDT]`; trade target BTC/USDT |
| 5 | account equity ∈ [100,200] USDT | **FAIL** | Binance futures account: `totalWalletBalance = 0.00000000`, `availableBalance = 0.00000000`, `totalMarginBalance = 0.00000000` |
| 6 | BTC/USDT no existing position | PASS | Venue `fetch_position_size("BTC/USDT") = 0`; OMS `positions` table = 0 rows |
| 7 | BTC/USDT no unknown orders | PASS | Venue `fetch_open_orders("BTC/USDT") = []`; OMS `oms_orders` table = 0 rows |
| 8 | opens_blocked=false | **FAIL (effective)** | Truth projection `opens_blocked=false`, but effective `opens_allowed=false` because kill switch is active |
| 9 | truth_verified=true | PASS | `execution_truth_state` (last native-recovery 2026-08-06T02:46:06Z): `truth_verified=true` |
| 10 | reconciliation_pass=true | PASS | Same recovery: `reconciliation_pass=true`, `recover_count=0`, `sev1_count=0` |
| 11 | kill switch inactive | **FAIL** | `kill-status`: `state=halted`, `kill_switch=true`, `kill_armed=true`, `opens_allowed=false` |
| 12 | safety state=NORMAL | **FAIL** | Persisted `safety_state` = `halted` (last event `flatten_no_symbols`, 02:45:33Z) |
| 13 | quote fresh | NOT EVALUATED | ExecutionQuote gate not reached (pre-trade blocked) |
| 14 | data_gate=allow | NOT EVALUATED | Pipeline not run (pre-trade blocked) |
| 15 | risk pre-check=PASS | NOT EVALUATED | Pipeline not run (pre-trade blocked) |
| 16 | position size ≤4 USDT | NOT EVALUATED (constraint impossible) | Any BTCUSDT order must be ≥0.001 BTC and ≥50 USDT notional; ≤4 USDT cannot be placed |

**Result: FAIL → immediate stop.**

---

## ORDER SUBMITTED

**NOT EXECUTED.**

- `order_id`: none generated
- `client_order_id`: none generated
- No `trade` / `trade-confirm` command was run; no pending approval was created
  (`pending_approvals` table remains 0 rows)

---

## FILL

**N/A** — no order was submitted.

- symbol: BTC/USDT
- side: N/A
- quantity: N/A
- notional: N/A (required ≤4 USDT; venue minimum 50 USDT / 0.001 BTC)
- execution price: N/A
- fee: N/A
- fill_id: N/A

---

## OMS

State unchanged (read-only verification, `data/small_live/sigforge.db`):

- `positions` = 0 rows
- `oms_orders` = 0 rows
- `execution_fills` = 0 rows
- `pending_approvals` = 0 rows

---

## TRUTH

Last native-recovery (2026-08-06T02:46:06Z, `data/small_live/ops/recovery-report-20260806T024606Z.json`):

- `truth_verified=true`
- `reconciliation_pass=true`
- `recovery_state=synced`
- `opens_blocked=false` (truth projection; effective opens still denied by kill switch)

---

## RECONCILIATION

`reconciliation_pass=true` as of the last recovery run. Not re-run after the trade because no trade occurred.
No position/fill/order mismatch present (all zero on both venue and OMS).

---

## LIVE_ALPHA

**N/A** — no fill, so no `live_alpha` projection row was created.

---

## POST-TRADE POSITION

**None.** Venue BTC/USDT position = 0; OMS position = 0. Account untouched.

---

## Stop-condition status

**STOPPED at pre-trade check** (per authorization). Defensive state was already active
(kill switch halted), and the account is unfunded (0 USDT). No second trade, no auto-trading,
no position increase, no recovery/claim/lifecycle action, no push/merge.

---

## Blockers (specific, with evidence)

### Blocker 1 — Kill switch active (safety state = halted)

Command (read-only): `kill-status --data-dir data/small_live`

```json
{"state": "halted", "kill_switch": true, "kill_armed": true,
 "opens_allowed": false, "promotion_locked": true,
 "last_reason": "flatten_no_symbols", "last_source": "cli"}
```

The 2026-08-06 flatten drill ended in `halted` at 02:45:33Z and the profile was never resumed.
Per the authorization ("不要自动修复"), no `resume` was executed.

### Blocker 2 — Futures account equity = 0 USDT

Binance USDT-M futures account (read-only):

```json
{"totalWalletBalance": "0.00000000", "availableBalance": "0.00000000",
 "totalMarginBalance": "0.00000000", "totalUnrealizedProfit": "0.00000000",
 "positions": []}
```

Required range is [100, 200] USDT.

### Blocker 3 — ≤4 USDT cap is below the venue minimum for BTCUSDT

Binance `fapiPublicGetExchangeInfo` for `BTCUSDT` (PERPETUAL, TRADING):

```json
{"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"}
{"filterType": "MARKET_LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"}
{"filterType": "MIN_NOTIONAL", "notional": "50"}
```

At the observed ticker (~64,532.3 USDT), the minimum 0.001 BTC order ≈ 64.5 USDT notional.
A ≤4 USDT BTC/USDT order on Binance USDT-M mainnet cannot be placed; the venue would reject it
(below `minQty` / `MIN_NOTIONAL`).

---

## Isolation verification

- Canonical / Phase10 / Phase13 files in `D:\SigForge\data` were re-hashed:
  `alpha_lifecycle.db`, `alpha_drafts.json`, `phase10_r1/*`, `factor_panel_phase10.db`,
  `ohlcv_history_phase13.db`, `factor_panel_phase13.db`, `phase13_accumulation.ndjson` —
  all match the `live-gate-after.json` baseline.
- `phase13_accumulation_status.json` (mtime 2026-08-06 09:06:59 CST, before this session) is
  updated by the independently running Phase 13 accumulator (design: Phase 13 continues
  independently); its bytes vary slightly between reads (non-atomic write). Not written by this session.
- This session only read; runtime app builds touched nothing outside `data/small_live`.

## Actions explicitly NOT taken

- No config/code/DB modification (no workaround for any failed check)
- No `resume` / `kill` / `flatten` (no auto-fix)
- No `trade` / `trade-confirm` (no approval, no order)
- No `force` / `override` / `bypass` flags
- No Phase 10 / Phase 13 / Claim / lifecycle / validate / cycle-advance / claim-assess
- No push / merge
- No interpretation of this attempt as Alpha Validity / Profitability / Production Promotion

## Required to unblock (human decisions; not executed by this session)

1. Human operator to explicitly resume the kill switch (`admin resume --confirm RESUME_TRADING`) —
   requires new human authorization.
2. Human operator to fund the Binance USDT-M futures wallet to [100, 200] USDT.
3. Human decision on the ≤4 USDT cap vs venue minimum (50 USDT / 0.001 BTC):
   the cap and the venue constraint are mutually incompatible on BTC/USDT USDT-M mainnet.

---

CODE MODIFIED: NO · DATABASE MODIFIED: NO (canonical) · LIVE TRADE: NO · PUSH: NO · MERGE: NO
