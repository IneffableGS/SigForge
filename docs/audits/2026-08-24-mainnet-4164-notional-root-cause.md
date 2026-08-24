# First Live Mainnet Order Rejection (-4164) — Root Cause Record

- Date: 2026-08-24 (UTC); approval `appr-e48cdd8961`; HEAD before fix
  `50d286e`; fix commit `4f4ec4e`.

## 1. What happened

Human HITL confirm executed; Binance rejected the market order:

```text
-4164 Order's notional must be no smaller than 5 (unless you choose reduce only).
```

No order was placed: success=false, order_id=None, fill_price=None, amount=None,
position_id=None, stop/take_profit order ids=None. Fail-closed and evidence
preserved (`pilot_data/pilot/evidence/cli-mainnet-20260824T040931Z.jsonl`,
audit ledger execution event).

## 2. Root cause (code defect — fixed-notional not preserved)

The request targeted **5.6 USDT** notional, but the intent stored only an
equity-percentage: `size_pct_equity = 5.6 / 200 (request-time assumed equity) =
0.028`. At confirm, both the OMS and the PortfolioEngine recomputed the amount
from the **LIVE account equity**:

```text
live equity = 119.97 USDT (not 200)
confirm price = 93.88 USDT
amount = 119.97 * 0.028 / 93.88 = 0.0358 SOL  (-> stepSize 0.001 -> 0.035)
notional at Binance = 0.035 * 93.88 = 3.29 USDT < 5  -> -4164
```

The account equity drifted from the request-time assumption (200 -> 119.97),
so percentage-of-equity sizing produced a sub-minNotional order.

## 3. Actual order parameters (reconstructed, read-only)

- symbol: SOL/USDT; side: long (market); leverage: 1
- quantity submitted: ~0.0358 SOL (pre-precision) -> 0.035 SOL (stepSize 0.001)
- actual notional: ~3.29 USDT (< Binance minNotional 5)
- target requested: 5.6 USDT

## 4. No side effects (read-only verified)

- Binance order = 0 (rejected at venue, exchange_order_id None)
- fill = 0; position = 0 (OMS position row remains the closed P4-3)
- regular open orders = 0; algo/protection orders = 0
- OMS flat; ledger unresolved = 0; safety state = normal
- approval `appr-e48cdd8961` consumed as rejected_or_failed (not replayable)

## 5. Minimal correctness fix (commit `4f4ec4e`)

- `EntrySpec.notional_usdt` (optional, additive): the absolute requested
  notional survives intent construction.
- `build_pilot_intent` stores the capped notional (5.6).
- `compute_order_amount(..., notional_usdt=...)` uses it when present.
- `OMS.execute_intent` passes the fixed notional -> amount = 5.6 / price.
- `PortfolioEngine._size_fixed_notional` (method `fixed_notional_v1`) sizes
  fixed-notional intents so the risk gate validates the same 5.6 notional the
  order submits.
- `harness._assert_notional_cap` uses the fixed notional when present.
- No Safety Gate / HITL / Kill Switch / Protection / Reconciliation / Ledger /
  Audit semantics changed; Binance min-notional is not lowered; target notional
  stays 5.6; no re-request/confirm performed.

## 6. Tests

- `test_fixed_notional_preserved_in_intent`
- `test_compute_order_amount_honors_fixed_notional` (min-notional >= 5,
  legacy equity-pct path reproduces the sub-5 bug)
- `test_fixed_notional_sizing_uses_absolute_notional`
- `test_fixed_notional_intent_uses_absolute_notional_not_live_equity` (OMS)
- 31 targeted / 140 affected-area tests passed.

## 7. Human action (after fix review)

Re-generate a fresh approval (`sig-forge pilot request --phase mainnet200
--consent-real --notional 5.6`) and perform the next HITL confirm. The order
should now submit amount = 5.6 / price (>= minNotional).

## 8. Refinement — precision ceil (commit `56e8c54`)

Initial verification against the REAL venue revealed an additional precision
issue: SOLUSDT stepSize is 0.01, and ccxt `amount_to_precision` truncates, so
5.6/94.06 = 0.0594 -> 0.05 -> notional 4.71 < 5 (still -4164). Fixed-notional
orders now round UP to the venue step via `amount_to_precision_ceil`:
0.06 -> notional 5.66 >= 5. Live-verified with real venue parameters
(equity 119.97, price 94.27: truncate 0.05/4.71 < 5, ceil 0.06/5.66 >= 5).
Legacy percentage-of-equity orders keep truncation semantics.

Full pytest after all fixes: **4701 passed / 0 failed / 2 skipped**.
