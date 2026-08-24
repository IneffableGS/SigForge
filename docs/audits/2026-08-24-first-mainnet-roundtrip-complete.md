# First Live Mainnet Round-Trip — COMPLETE (P4 mainnet200)

- Date: 2026-08-24 (UTC); approval `appr-6b15fa574f`; run
  `cli-mainnet-20260824T074931Z` (entry) / `cli-mainnet-20260824T123325Z`
  (exit); HEAD `d0d8b24`.

## 1. Entry (LIVE VERIFIED)

- order_id `235159885598`, position `pos-4816927272`
- fill 0.06 SOL @ 94.18 (notional 5.6508 USDT), fee 0.0028254 USDT (5.00 bps)
- Protection created at entry: STOP_MARKET `4000001853616652` @ 91.35,
  TAKE_PROFIT_MARKET `4000001853616663` @ 99.83.

## 2. Protection verification (LIVE, pre-exit)

- venue position 0.06 SOL; regular open orders 0; algo open orders 2
- STOP + TP both in the algo namespace: side=SELL, positionSide=LONG,
  reduceOnly=True (triggers 91.35 / 99.83) — verified directly against the
  venue before exiting.

## 3. Exit (LIVE VERIFIED, sanctioned reduce-only)

- `sig-forge pilot exit --phase mainnet200 --consent-real` -> accepted=true,
  action=closed, close_execution_verified=true
- exit evidence `pev-3bcff99251854b07`: fill 0.06 @ 95.51; OMS exit order
  `oms-ext-exit-pos-sol_usdt-d878868a` filled (exchange `235227049194`).

## 4. TCA

- Entry 94.18 -> exit 95.51; gross PnL = 0.06 x 1.33 = +0.0798 USDT
- Entry fee 0.0028254 (5.00 bps); net (entry fee only) +0.07697 USDT
- `cost_complete=false` (close fee and spread UNKNOWN — no live-window L1);
  execution PnL is NOT alpha/certification evidence. Fail-closed TCA.

## 5. Final flat — Binance live truth + OMS + ledger

- Venue (live): position 0, regular open 0, algo open 0
- OMS: open positions 0; order rows terminal (entry filled, exit filled,
  one preserved -4164 rejected row)
- Ledger/reconciliation: 0 unresolved; safety state normal
- Read-only daily check: passed, flat_verified=True.

## 6. Prior failed attempt preserved

appr-e48cdd8961 (-4164 notional rejection) remains in the ledger as FAIL
evidence; no order, fill, position, or protection side effects.

## 7. Result

**MAINNET_ROUND_TRIP = COMPLETE / PASS** — first live Mainnet small-capital
manual/HITL round-trip closed flat, protected end-to-end, reconciled, with
audit/evidence preserved. REAL_TRADING_ELIGIBLE and CERTIFIED_CANDIDATE
unchanged (FALSE / NONE); execution PnL is not alpha.
