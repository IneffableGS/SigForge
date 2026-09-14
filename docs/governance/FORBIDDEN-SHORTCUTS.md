# Forbidden Shortcuts Register

> **Type:** Register of prohibited development shortcuts
> **Date (UTC):** 2026-09-14
> **Status:** ACTIVE

Each entry states the shortcut, why it is forbidden, how to detect it, and the
correct path.

| # | Shortcut | Why forbidden | Detection | Correct path |
|---|---|---|---|---|
| 1 | Executor directly produces strategy | destroys the research → certification boundary | strategy logic inside execution modules; orders without intent provenance | strategy must enter via the research/candidate/certification chain |
| 2 | Research places orders directly | research is not authorized to trade | order calls reachable from research modules | all orders flow through Policy/OMS under Human authorization |
| 3 | BBO/Trade replaces OOS alpha evidence | mixes context with alpha evidence | CONTEXT role cited as claim evidence | evidence roles: CONTEXT ≠ ALPHA_EVIDENCE |
| 4 | TCA replaces alpha evidence | execution measurement is not alpha | pilot/TCA artifacts cited as edge proof | TCA is EXECUTION_COST/TCA role only |
| 5 | Mainnet round trip replaces alpha qualification | a fill is not a validated edge | pilot PnL presented as qualification | qualification comes from the claim plane only |
| 6 | Changing thresholds to fix a failing test | alters governance semantics | diff touching 22 / 50 / 200 / 35 / 3 | fix the test or the code; thresholds need a Human Gate |
| 7 | Changing a Gate to fix a failed admission | gates are the control, not the obstacle | gate logic edited with no Change Ledger row | record the blocker and request a decision |
| 8 | Editing candidate state to pass certification | certification must be earned | state mutation without new evidence | produce evidence or report NOT CERTIFIED |
| 9 | Reviving a CLOSED line by changing `research_unit_id` | concealment of lineage | identical hypothesis/factor/logic triple under a new id | classification R1 = CONTINUATION, recorded |
| 10 | Renaming the timeframe to evade a closed research line | timeframe is not identity | same triple, different `timeframe` label only | R1–R3 classification by triple, not timeframe |
| 11 | Using Phase13 as a shortcut implementation path | Phase13 is an isolated collection window | Phase13 manifest/raw/supervisor modified for research | separate research namespace, Phase13 untouched |
| 12 | Forging production truth with mocks/fixtures | mocks cannot certify reality | test fixtures cited as production evidence | label fixtures as tests; verify against runtime |
| 13 | Claiming a future capability as current | planned ≠ implemented | "will be implemented" written as a fact | classify as PROPOSAL / UNKNOWN |
| 14 | Substituting test passage for governance proof | tests verify code, not governance | "all tests pass" used to justify a governance claim | governance evidence must be governance artifacts |
| 15 | Substituting code existence for a verified runtime path | dead code is not a capability | capability claimed from a symbol that is never exercised | show the runtime path or mark UNKNOWN |

## Enforcement

* Detecting a shortcut requires recording it, not patching around it.
* Any change that removes a control (gate, threshold, check, human approval) is
  itself a shortcut and requires a Human Gate plus a Change Ledger entry.
* This register is append-only; add entries rather than rewriting existing ones.
