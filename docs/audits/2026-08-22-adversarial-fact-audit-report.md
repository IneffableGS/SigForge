# ADVERSARIAL_FACT_AUDIT_REPORT

- Date: 2026-08-22; HEAD `0a313df`
- Assumption: "all PASS may be false; attempt to falsify them."

## Execution truth

Attempted falsification: venue position/orphan orders, hidden algo orders,
OMS-vs-venue divergence. Result: venue position=0, regular open=0, algo open=0;
P3 orders `234591589449`/`234592782973` present in venue closed history with
averages 92.77/92.86; OMS fills match (entry fee 0.0027831, close fee None).
NOT FALSIFIED (PASS), with close-fee limitation noted.

## Protection

Attempted: residual STOP/TP after cleanup. Result: algo open orders=0; no
conditional orders remain; P3 protection verified at creation (algo namespace,
STOP_MARKET/TAKE_PROFIT_MARKET, SELL, reduceOnly, positionSide, NEW). PASS.

## Exit

Attempted: fabricated close. Result: close fill real in venue history;
close_execution_verified=true; flat on venue AND OMS. PASS.

## Reconciliation

Attempted: hidden unresolved entries. Result: run_ledger_recovery=[] (0);
truth_verified=true, recovery=synced, reconciliation_pass=true. PASS.

## Risk / governance

Attempted: cap/leverage/HITL bypass. Result: cap=60(P3)/200(P4), leverage=1,
HITL mandatory (live OPEN requires approval; no auto-confirm), force_open=False,
no scheduler (only checker literal in enablement.py), mainnet200 switch=False.
PASS (enforced in code + tests).

## Evidence

Attempted: backfill/duplication/tamper. Result: 25 files / 31 records, all
cert fields None, no promotion/certification text, timestamps monotonic,
REJECTED order rows preserved (4). PASS.

## Alpha

Attempted: execution PnL recorded as alpha. Result: no alpha/certification
evidence; evidence kinds are proposal/confirm/exit/exit_replay/protection_audit
only. PASS.

## Production

Attempted: watchdog/restart/kill/flatten live verification. Result: covered by
hermetic tests (kill switch, emergency flatten, truth startup, watchdog,
fill/recovery), but NO live-mainnet kill/flatten/watchdog failure drill was
performed (no position risk taken). LIMITED (test-verified only).

## Git / Frozen

Attempted: unauthorized Frozen changes / user WIP overwrite. Result:
application/contracts/layer5_execution diff=0; commits scoped to pilot layer;
user WIP untouched; untracked = user docs + audit docs. PASS.

## Overall

No PASS was successfully falsified. Remaining non-code limitations: close-fee
resolution, live failure drills, soak window, and L1/alpha data.
