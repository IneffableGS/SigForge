# Basis / Carry Alpha Research — Results

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Phase: 12 — OFFLINE RESEARCH ONLY
- Status: **NO ROBUST TRADABLE EDGE**（H1 mechanistic evidence present; H2/H3 no robust tradable prediction）

Pre-registration: `docs/research/2026-09-09-basis-carry-preregistration.md`
Dataset: basis-v1（fingerprint `070aa1d3000e20bae244538a93bf0fa34243e355c100e65e45621f039cb5b7c2`）

## 1. DATA

```text
Basis-v1 common 1H dataset: BTC/ETH/SOL × 51,872 rows
Fingerprint verified before computation: PASS
Funding aligned strictly before candle close (no look-ahead)
No data modification or imputation
```

## 2. METHOD

Fixed pre-registered cells:

```text
H1: rolling z-basis windows {24,72,168}, extremes ±1.0, horizons {1,4,12}
H2: z-basis -> future spot/perp returns, OLS
H3: funding/basis single + both (basis controlling funding)
Splits: TRAIN 2020-24 / VALIDATION 2025 / OOS 2026-01..08
```

## 3. PRE-REGISTERED HYPOTHESES

```text
H1 basis mean reversion
H2 basis predicts future returns
H3 basis/funding carry information
```

## 4. RESULTS

### H1 — Basis Mean Reversion: MECHANISTIC EVIDENCE

- Positive extreme basis followed by negative future basis change in
  **54/54** symbol-window-horizon cells (VAL & OOS same direction).
- Negative extreme basis followed by positive future basis change similarly.
- Mean contraction magnitude ≈ 8–20 bps over 1–12H.
- This is a real, stable price-relationship mechanism.

### H2 — Basis → Future Returns: NO ROBUST EVIDENCE

- Same-sign VAL & OOS slopes: **22/54** cells.
- Slopes mostly negative for perp returns but inconsistent across symbols,
  windows, and horizons.
- No cross-symbol × window replication satisfying acceptance.

### H3 — Funding / Basis / Both: NO ROBUST EVIDENCE

- Basis slope negative or unstable across periods; positive cells rare and
  isolated.
- Funding slope negative/unstable; SOL@12H positive but single-symbol.
- Basis controlling funding: no consistent positive incremental signal
  (OOS 8/9 negative basis slopes).

## 5. ROBUSTNESS

- H1 mechanism is robust across all symbols/windows/horizons and VAL/OOS.
- H2/H3 fail cross-symbol and/or window robustness.
- Parameter neighborhood not the failure point for H2/H3; sign instability is.

## 6. COST ANALYSIS

- H1 contraction magnitude (8–20 bps) is below a conservative two-leg
  spot+perp round-trip cost (≈28 bps + funding).
- Therefore H1 is **mechanistic**, not tradable as a net-alpha under this
  dataset/assumption set.
- No tradable PnL simulation was constructed because no robust predictive
  mechanism passed preregistered gates.

## 7. LEAKAGE AUDIT

```text
PASS
- signal uses candle close prices of row t
- future measurements start at t+H close
- funding aligned strictly before close
- no forward-fill / imputation / resampling of future rows
```

## 8. LIMITATIONS

- Single dataset version basis-v1, 3 symbols, one common window.
- Spot/perp execution of a two-leg carry requires basis tradability that was
  not simulated.
- H1 magnitude measured on close-to-close research approximation.

## 9. CONCLUSION

```text
CLASSIFICATION: NO ROBUST TRADABLE EDGE

H1 = mechanistic evidence only (basis mean reversion)
H2 = no robust return prediction
H3 = no robust carry information beyond what prior funding tests showed

Basis/carry line: not promoted, not registered.
```

## 10. NEXT HUMAN GATE

```text
No automatic next step.
Options (require explicit Human Gate):
  - CLOSE BASIS/CARRY ALPHA LINE (recommended default)
  - AUTHORIZE NEW DATASET / NEW MECHANISM RESEARCH
  - KEEP ALPHA RESEARCH CLOSED
```

## Artifacts

```text
data/basis_research/research_results/basis_carry_h1.json  (162 cells)
data/basis_research/research_results/basis_carry_h2.json  (162 cells)
data/basis_research/research_results/basis_carry_h3.json  (81 cells)
```

## Verification

```text
Production code changed: NO
Experiment 0/1/1B changed: NO
Layer5/OMS/execution/governance/registry: NO
Listener/trading/order/proposal/approval: NO
Push/PR: NO
Research tests: 4 passed
```

STOP. WAIT FOR HUMAN DECISION.
