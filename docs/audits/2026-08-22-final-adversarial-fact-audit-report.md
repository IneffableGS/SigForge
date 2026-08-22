# FINAL_ADVERSARIAL_FACT_AUDIT_REPORT

Assume every PASS may be false; attempts and outcomes (read-only probes,
2026-08-22):

- Execution truth: venue closed history contains all P3/P4 order ids with
  matching averages; OMS fills match; venue/OMS flat; no orphan/hidden orders
  (regular=0, algo=0). NOT FALSIFIED.
- Protection: no residual algo orders after any exit; creation-time algo
  namespace verification enforced (STOP/TP, SELL, reduceOnly, positionSide).
  NOT FALSIFIED.
- Exit: close fills in venue history; close_execution_verified=true; flat on
  venue and OMS. NOT FALSIFIED.
- Reconciliation: run_ledger_recovery=[]; truth verified/synced. NOT FALSIFIED.
- Risk/governance: cap/leverage/HITL enforced in code+tests; auto_confirm=[],
  force_open=False, no scheduler; switches as approved (mainnet200=True only
  after explicit enablement). NOT FALSIFIED.
- Evidence: 31+ records, all cert fields None, no promo/certification text,
  no backfill (timestamps monotonic), REJECTED rows preserved. NOT FALSIFIED.
- Alpha: no alpha/certification evidence; execution PnL not recorded as alpha.
  NOT FALSIFIED.
- Production: restart/recovery LIVE VERIFIED via stateless CLI; watchdog/kill/
  flatten TEST VERIFIED (no live drill). LIMITED, disclosed.
- Git/Frozen: application/contracts/layer5_execution diff=0; commits pilot/
  docs scoped; user WIP untouched; collector untouched. NOT FALSIFIED.

Conclusion: no PASS was successfully falsified; remaining gates are external
(time/data) or human (R2 route, certification decision), not code.
