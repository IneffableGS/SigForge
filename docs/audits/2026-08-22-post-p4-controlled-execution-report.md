# POST_P4_CONTROLLED_EXECUTION_REPORT

- Date: 2026-08-22; HEAD `b60e39f` -> (see git)

## Status: P4 = PASS (controlled sample met)

Three sanctioned mainnet200 round-trips completed, each independent
request -> approval -> confirm -> protection -> exit -> reconciliation:

| # | approval | entry fill | exit fill | flat | protection | recon |
|---|---|---|---|---|---|---|
| P3 (cap60) | appr-f3923ef31f | 234591589449 @92.77 | 234592782973 @92.86 | 0/None | algo STOP/TP verified | 0 |
| P4-1 | appr-ee2d607dc6 | 234599203755 @93.38 fee 0.0028014 | 234599347254 @93.34 | 0/None | verified | 0 |
| P4-2 | appr-efb9230415 | 234600502803 @93.31 fee 0.0027993 | 234600618777 @93.31 | 0/None | verified | 0 |
| P4-3 | appr-89dfdbb1d3 | 234600900428 @93.25 fee 0.0027975 | 234600971489 @93.29 | 0/None | verified | 0 |

All: actual notional ~5.6-6.0 USDT in [MIN_NOTIONAL 5, cap 200]; leverage=1;
SOL/USDT; HITL; auto_confirm=[]; force_open=False; regular+algo open orders=0
after every exit; ledger recovery=0; truth verified/synced.

## Restart / Recovery drill

LIVE VERIFIED (stateless CLI: every invocation is a fresh process; startup
truth + venue readiness 3/3 + reconciliation re-established in-process; no
phantom position/orphan order; pending approvals survive in repo).
Watchdog: TEST VERIFIED (no live daemon by design).

## Classification

- LIVE VERIFIED: execution/protection/exit/reconciliation/truth (4 round-trips)
- TEST VERIFIED: kill/flatten/watchdog/restart-under-failure
- NOT VERIFIED: long-running soak

