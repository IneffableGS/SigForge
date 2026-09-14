# AI Development Anti-Drift Protocol

> **Type:** Mandatory behaviour protocol for AI/agent development
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Gate 2026-09-14)
> **Applies to:** every Codex / agent task on this repository

## 1. Statement classification (mandatory)

Every claim in a report must be labelled as one of:

~~~text
FACT        verified in the repository, with file:line evidence
INFERENCE   derived reasoning from facts; must not be presented as fact
PROPOSAL    a design or plan not yet approved
UNKNOWN     cannot be determined from the repository
BLOCKER     prevents progress without a Human decision
~~~

Presenting an INFERENCE as a FACT is a protocol violation. Absence of evidence
must be reported as UNKNOWN, never as a negative or positive fact.

## 2. Mandatory pre-development questions

Before any change, answer in writing:

~~~text
 1 Which parts of the system really exist today?
 2 Which file / code / test proves it?
 3 Which contract already exists?
 4 Which contract does NOT exist?
 5 Which of my statements are inference?
 6 Where is the ambiguity?
 7 Does the change cross an architecture boundary?
 8 Does it touch the Frozen Zone?
 9 Does it change governance semantics?
10 Does it require a Human Gate?
~~~

If any answer is UNKNOWN, stop and request the missing evidence or decision.

## 3. Evidence hierarchy

~~~text
1. Runtime behaviour / machine-readable artifacts
2. Source code and tests in the repository
3. Contracts, schemas and configuration
4. Documentation
5. Model inference   <- lowest; never sufficient alone
~~~

Rules:

* Documentation vs runtime conflict → mark `CONTRACT DRIFT` and escalate; never
  silently choose one.
* Passing tests are not governance proof.
* A code path existing is not proof the runtime path is exercised.
* A capability marked "future" is not a current capability.

## 4. Ambiguity handling

When an ambiguity is discovered:

~~~text
REGISTER -> STOP -> REQUEST DECISION
~~~

* Register it in `docs/governance/KNOWN-AMBIGUITIES.md`.
* Never silently adopt a "reasonable-looking" interpretation.
* Never resolve a contract conflict by changing one side of it.

## 5. Forbidden reasoning patterns

| Pattern | Why it is forbidden |
|---|---|
| "The tests pass, therefore the system is compliant" | tests verify code, not governance |
| "The code exists, therefore the capability is live" | runtime path may be unreachable |
| "We will need it later" as justification now | speculative scope |
| "Just relax this threshold so the run passes" | changes governance semantics |
| "The pilot traded profitably, so the alpha is proven" | Mainnet ≠ alpha proof |
| "BBO/Trade data is price data, so it is alpha evidence" | role taxonomy forbids it |
| "Renaming the unit makes it new research" | R1/R4 forbid it |
| "The document says X but the code does Y, so I'll follow Y" | requires CONTRACT DRIFT escalation |

## 6. Scope discipline

* Do exactly the authorized scope; report adjacent findings instead of fixing
  them.
* Never expand a read-only task into a write task.
* Never modify the Frozen Zone while doing unrelated work.
* Never rewrite history or push without explicit authorization.

## 7. Required output discipline

~~~text
FACT / EVIDENCE / GAP / DECISION / PLAN     (preferred chain)
ASSUMPTION / CODE                            (forbidden chain)
~~~

Every report must include: what was verified, what was not verified, what
remains unknown, and which decisions require a Human.

## 8. Stop conditions

Stop immediately and report `BLOCKER / EVIDENCE / IMPACT / OPTIONS / REQUIRED
HUMAN DECISION` when:

~~~text
an approved Human decision conflicts with repository reality
a contract's semantics cannot be determined from the implementation
completing the task would require changing production code or the Frozen Zone
existing governance documents disagree with runtime behaviour
a claimed authorization cannot be evidenced
~~~
