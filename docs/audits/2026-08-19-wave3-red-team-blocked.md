# Wave 3 — Red-Team Review (BLOCKED)

- Date: 2026-08-19
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `8e1f9be`
- Mode: adversarial review, no implementation

## Verdict

```text
RED_TEAM_FINAL = BLOCKED
P1_FINDINGS = candidate control-effective promotion would block all execution without certified candidate
P2_FINDINGS = candidate modules remain partially TEST_ONLY; universe expansion data-blocked
```

## Attack Results

### A. Candidate bypass

Current candidate authorization result is observational. If made control-effective,
the existing candidate-less/legacy execution path must be disabled. Without a
real certified candidate, that would block every execution path, including the
explicit Demo/soak force-open driver.

Finding: P1. Do not auto-promote until a real certified candidate exists or a
human-approved staged flag controls the transition.

### B. Legacy bypass

Legacy symbol-level execution path is still the only execution path. It is not
yet a bypass of a canonical Candidate path because Candidate path is not
control-effective.

Finding: P2 (architectural), not a safety bypass today.

### C. Evidence fail-open

No production evidence lookup is wired to a positive evidence provider. Missing
evidence currently produces `certified=false`. No fail-open found.

### D. Statistical bypass

No change to 22 bps, TCA, CI, or certification. No bypass found.

### E. Ranking bypass

Ranking filters by `is_first_order_eligible`; uncertified candidates are
excluded. No bypass found in contract/tests.

### F. Safety bypass

Candidate path does not write to Risk/Safety/HITL/execution. No bypass found.

### G. Universe coupling

SOL failure is represented as a local uncertified candidate. Other candidate
opportunities remain independently processable at the binding layer.

Finding: no global-block coupling found.

### H. Fake-positive contamination

Production `TradeService` default evidence provider is None. No production fake
positive evidence found.

## Conclusion

```text
WAVE_3_IMPLEMENTATION = STOPPED_AT_P1
NEXT_REQUIRED_ACTION = HUMAN_DECISION_OR_REAL_CERTIFIED_CANDIDATE
FROZEN_ZONE = ZERO_DIFF
REAL_TRADING = NO
PUSH = NO
PR = NO
```

Do not retire legacy semantics or promote the Candidate route until the P1
condition is resolved.
