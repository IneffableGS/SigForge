# LIVE_EXECUTION_PILOT — P3/P4 Mainnet Runbook

- Date: 2026-08-22
- Baseline: HEAD `ad421f6` (pilot CLI with unified sanctioned runtime init)
- Status: P3 first Mainnet round-trip = ROUND_TRIP_PASS (verified); P4 NOT STARTED.

## 1. Sanctioned runtime initialization (unified)

Every mainnet `request` / `confirm` / `exit` CLI invocation runs, in-process:

`ensure_live_startup_truth_and_risk` (truth/reconciliation/risk) + `ensure_live_venue_readiness` (3 rounds; sets adapter `hedge_mode` from venue).

This mirrors the `trade --live` startup sequence and prevents the -4061
(hedge positionSide) and [POSITION_SYNC] init_required class of failures.
Demo phases use `run_trading_startup_recovery`; paper is a no-op.

## 2. P3 Mainnet (cap=60 USDT) — verified sequence

1. `pilot runtime-truth --phase demo --consent-real` (demo truth; optional)
2. Fresh mainnet runtime truth (read-only): startup truth + venue readiness 3/3
   + reconciliation (`mainnet_runtime_truth_<ts>.json`)
3. `P3_ENABLEMENT_READY` 22/22 (`evaluate_p3_enablement`)
4. Verify equity / MIN_NOTIONAL / position mode; plan 1% floor OR
   `MIN_NOTIONAL <= notional <= 60` sizing (e.g. equity~120 -> ~6 USDT @ 5%)
5. `pilot request --phase mainnet50 ... --consent-real` -> approval_id -> STOP
6. HUMAN confirm `pilot confirm --phase mainnet50 --approval-id <id> --consent-real`
7. Verify entry fill truth + STOP_MARKET/TAKE_PROFIT_MARKET in algo namespace
   (algoId, triggerPrice, SELL, reduceOnly=true, positionSide per venue mode)
8. `pilot exit --phase mainnet50 --symbol SOL/USDT --consent-real`
9. Verify close_execution_verified=true, venue/OMS flat, regular+algo open=0,
   reconciliation unresolved=0, TCA/evidence.

## 3. P4 Mainnet (cap=200 USDT) — NOT STARTED

Entry conditions (all must hold; no automatic promotion):

- P3 complete + P3 human review PASS (this runbook + closure audit = review basis)
- Independent human approval for P4
- P4 software readiness 22/22 (verified with P4 config on 2026-08-22)
- `PILOT_REAL_EXECUTION_ENABLED.mainnet200 = True` (requires explicit human
  approval; currently False)

P4 rules:

- cap=200 USDT, leverage=1, symbol=SOL/USDT, HITL per OPEN
- auto_confirm_modes=[], force_open=False, no scheduler
- Same sanctioned init + request -> approval -> HUMAN confirm -> protection ->
  exit -> reconciliation -> TCA flow as P3.

## 4. Fail-closed rules

- Any entry/protection/exit/reconciliation failure -> STOP; no retry, no
  supplement, no second OPEN.
- Entry filled but protection failed -> use the sanctioned reduce-only close /
  venue-truth recovery exit path; never assume flat because OMS lacks a fill.
- Residual algo protections must be canceled after close (regular + algo open
  orders both 0); cleanup failure is surfaced, never fabricated as flat.

## 5. Evidence / isolation

- All pilot evidence -> `pilot/` namespace only; cert fields always None.
- No promotion/certification writes; REAL_TRADING_ELIGIBLE/CERTIFIED_CANDIDATE
  never changed by the pilot.
