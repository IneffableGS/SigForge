# Deflated Sharpe Ratio — Implementation Record — 2026-10-20

> Authority: user approved the DSR proposal (Python math + p1 endpoint + claim enrichment).
> Reference: Bailey & López de Prado 2014, "The Deflated Sharpe Ratio".

## Implemented

1. **`src/sigforge/layer7_evolution/research/deflated_sharpe.py`** — pure stdlib:
   - `sharpe_ratio` / `skewness` (g1) / `kurtosis` (raw, normal=3) moments
   - `sharpe_std_error` — σ(SR) with skew/kurt correction: `sqrt((1 − γ3·SR + (γ4−1)/4·SR²)/(n−1))`
   - `expected_maximum_sharpe` — Euler-Mascheroni approximation of E[max SR] under N trials
   - `evaluate_deflated_sharpe` (returns series) / `evaluate_deflated_sharpe_from_stats` (contract moments)
   - `DSR = Φ((SR − (benchmark + E[max SR]))·sqrt(n−1)/σ(SR))`; `p_value = 1 − DSR`
   - Fail-closed input errors (`DeflatedSharpeError`): zero dispersion, non-finite, n<2, trials<1
2. **REST** — `POST /api/research/p1/deflated-sharpe` replaces the explicit 501: accepts
   `returns[]` or pre-computed moments; 422 `DSR_INPUT_INVALID` on bad input.
3. **Claim enrichment (informational only)** — `directional_claim.build_directional_claim_measurement`
   now includes a `deflated_sharpe` block in the measurement payload. **Claim gate semantics
   are unchanged** — DSR is evidence enrichment, not a pass/fail input. Promoting DSR into the
   claim gate is a governance-semantics decision and is intentionally deferred (HUMAN-DECISION).

## Verification (actual runs)

- `tests/test_deflated_sharpe.py` → 7 passed: closed-form PSR match, trials monotonicity,
  skew directionality, saturation-safe, fail-closed inputs, E[max] monotonic in N.
- Claim regression: `test_a2_directional_claim + test_claim_evidence + test_claim_policy +
  test_claim_stats + test_claim_verdict` → 69 passed, 3 skipped.
- Bridge: fusion suite 11 passed (incl. DSR endpoint compute + validation tests).
- Frozen Zone: zero-diff. Not run: full suite, browser E2E.

## Known limits (shortcut: documented)

- `shortcut: E[max SR] uses the same-point-in-time σ(SR) estimate instead of a cross-trial
  SR variance; upgrade when per-trial SR samples are persisted.`
- Non-annualized per-period SR throughout; callers annualize upstream if needed.
