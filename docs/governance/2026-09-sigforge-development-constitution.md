# SigForge Development Constitution

> **Type:** Engineering + governance constitution (development process)
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Gate 2026-09-14, H1–H9 recorded)
> **Companion documents:** Development Roadmap, AI Anti-Drift Protocol,
> Research Audit Protocol, Change Ledger, Known Ambiguities Register,
> Forbidden Shortcuts Register (all under `docs/governance/`).

## 0. Precedence

~~~text
Accepted ADR
  > docs/architecture/constitution.md                          (architecture identity)
  > docs/governance/2026-09-sigforge-development-constitution.md   (process, this file)
  > docs/governance/2026-09-sigforge-development-roadmap.md        (sequencing)
  > task-level instructions and plans
~~~

This document governs **how development happens**. It never overrides an
Accepted ADR, the Architecture Constitution, the Frozen Zone, or threshold
invariants. Where it appears to conflict with runtime behaviour, record
`CONTRACT DRIFT` and escalate — do not silently pick one side.

## A. System mission

> SigForge 的职责不是"让交易发生"，而是让只有经过研究、验证、治理、认证和
> Human Gate 的策略，才能进入受控执行链。

SigForge is a gated system: research produces evidence, evidence must qualify,
qualification must be certified, and only certified, human-authorized strategies
may reach controlled execution. Increasing trade volume is never a goal in
itself.

## B. Architecture invariants

~~~text
AI / Research
    -> Research Evidence
    -> Qualification
    -> Candidate formation
    -> Certification Evaluation
    -> CertificationDecision
    -> Certified Candidate binding
    -> Production Strategy Authority
    -> StrategyDecision
    -> TradeIntent
    -> Policy
    -> OMS
    -> Execution
~~~

Hard separations that must never be collapsed:

~~~text
Research        != Execution
Executor        != Brain
BBO / Trade     != Alpha
TCA             != Alpha
Mainnet Pilot   != Alpha Proof
~~~

Consequences: the executor never originates strategy; research never places
orders; BBO/Trade/TCA data never becomes alpha evidence; a Mainnet round trip
measures venue cost and execution quality, and never retroactively manufactures
alpha evidence.

## C. Hard thresholds (governance-controlled)

~~~text
PRODUCTION_MIN_EDGE_BPS        = 22.0
certification minimum samples  = 50
claim plane sample_n_min       = 200      (claim_policy_v1)
claim plane min_oos_cycles     = 3        (claim_policy_v1)
OOS window                     = 35 days  (legacy oos_split calendar utility;
                                            NOT the OOS cycle identity — see AMB-001)
IC bucket width                = 1d       (measure.py)
~~~

These values are owned by `src/sigforge/layer7_evolution/alpha/` and pinned by
`config/governance.yaml` + `governance/checks/config_invariant.py`. Any change
requires a Human Gate, an explicit plan, and evidence. Lowering a threshold to
make a test or a run pass is forbidden.

## D. Fail-closed principles

Any of the following defaults to **BLOCK**, never "assume safe":

~~~text
missing / unknown / ambiguous / stale
fingerprint mismatch / uncertified / unqualified / insufficient evidence
~~~

Fail-closed also means: no silent retries of unknown errors, no fallback that
upgrades evidence level, and no default that turns an absence of evidence into
permission.

## E. Frozen Zone

The following must not be changed without explicit authorization recorded in the
Change Ledger and approved at the appropriate Human Gate:

~~~text
Safety Gate / HITL / OMS / Execution seam
Execution Truth / Ledger / Reconciliation
Layer 5 execution
config/governance.yaml frozen_paths (see the file for the authoritative list)
~~~

## F. Change classification

Every task must be classified before work starts:

| Type | Meaning | Human Gate |
|---|---|---|
| TYPE A | Documentation only | not required |
| TYPE B | Read-only audit | not required |
| TYPE C | Governance artifact (contracts, registers, ledgers) | required for adoption |
| TYPE D | Research-only implementation (no production state) | required |
| TYPE E | Candidate / Certification | required |
| TYPE F | Production boundary (production code) | required |
| TYPE G | Frozen Zone | required, explicit |
| TYPE H | Trading authorization | required, explicit |

No agent may upgrade its own authorization. If a task drifts from A/B toward
D–H, stop and request a Human Gate.

## G. Mandatory task flow

~~~text
 1  Read this Constitution
 2  Read the Development Roadmap
 3  Read the relevant Audit / Ambiguity / Forbidden Shortcut documents
 4  Inspect current HEAD (git status / branch / rev-parse)
 5  Inspect the actual code path (read-only, evidence first)
 6  Produce FACT / GAP / RISK
 7  Classify the requested change (TYPE A–H)
 8  Identify the Human Gates involved
 9  Present the plan
10  Only after approval -> implementation
11  Run tests / verification
12  Architecture boundary audit
13  Governance regression audit
14  Update the Change Ledger
15  STOP
~~~

Steps 1–9 are mandatory for every task, including documentation-only work.

## H. Required report structure

~~~text
## Executive Result
## FACTS
## Evidence
## Changes
## Governance Impact
## Architecture Impact
## Frozen Zone Impact
## Tests
## Remaining Gaps
## Known Ambiguities
## Human Gates
## Commit
## Push
~~~

`Push: NOT PERFORMED` unless explicitly authorized. `Commit` must state either
the commit SHA or that no commit was made.

## I. Evidence discipline

~~~text
Repository evidence > AI inference            (always)
Runtime behaviour and documentation conflict  -> mark CONTRACT DRIFT, escalate
Test failure vs governance invariant conflict -> the invariant wins
~~~

Passing tests are not governance proof; a code path existing is not proof that a
runtime path exists; a planned capability is not a current capability.

## J. Amendment

Amendments require: a Human Gate decision, a Change Ledger entry
(`docs/governance/CHANGE-LEDGER.md`), and the evidence that motivated the change.
Conflicts with higher-precedence documents are recorded, not silently resolved.
