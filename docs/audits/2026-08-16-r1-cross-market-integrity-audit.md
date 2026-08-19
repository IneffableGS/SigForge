# R1 Cross-Market Evidence-Chain Integrity Audit

Date: 2026-08-16
HEAD at start: `ed2f137`
Mode: read-only audit after R1 research

## Audit Verdict

```text
R1_RESEARCH_INTEGRITY = CLEAN
```

## Checks

1. Contract source

```text
production_contract.PRODUCTION_MIN_EDGE_BPS = 22.0
production_contract.PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0
```

No duplicate production threshold source introduced.

2. Certification semantics

```text
evidence_pipeline.certified = CI lower >= min_edge_bps
research report uses same criterion.
```

3. TCA

```text
17 bps unchanged.
```

4. Locked OOS isolation

```text
research / calibration / locked split was chronological.
Threshold selection used calibration only.
Locked OOS evaluated once.
```

5. Calibration contamination

```text
No locked-OOS data used in calibration or threshold selection.
```

6. BTC/ETH role

```text
BTC/ETH used only as explanatory features.
SOL close-to-close return remains the only label.
```

7. Selection bias

```text
24 combinations tested; 0 certified.
No positive candidate to cherry-pick.
```

8. Data leakage

```text
Features use t and past only.
Label uses t+6h.
No future feature leakage identified.
```

9. Legacy 8 bps bypass

```text
No production path uses 8 bps.
R1 research used 22 bps.
```

10. measured_edge -> authority bypass

```text
No certified candidate.
Authority remains CLOSED.
```

11. Frozen Zone

```text
No layer5 / OMS / Risk / Truth / Venue / HITL / execution changes.
```

12. Side effects

```text
No approval, order, submit, execute, or authority write.
```

13. Provenance

```text
Raw acquisition manifest present.
Research results artifact present.
```

## Final Status

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
```
