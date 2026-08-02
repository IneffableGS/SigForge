# 概率化 Regime 权重迁移 — Design Spec

> Status: Approved (brainstorming). Next step: writing-plans.
> Date: 2026-08-02
> Scope: Adaptive Alpha Engine — probabilistic regime weight optimization (data foundation first).

## Goal

Make the probabilistic regime-weight optimization path genuinely usable end-to-end.
Today `RegimeWeightOptimizer` already has probabilistic math (`_compute_probabilistic_adjustments`,
`_apply_adjustments` with dict regime), but the data foundation does not exist:

- `TradeEvaluator.evaluate()` drops `TradeOutcome.regime` when building `Evaluation`.
- `Evaluation` / `AgentAttribution` models have no `regime` field.
- `RegimeWeightOptimizer._filter_by_regime()` is a placeholder that returns all attributions.
- `_use_probabilities` flag is never read by `propose_update`.
- OUTCOME payload carries only the dominant regime label, not the probability distribution.

All changes ship flag-gated (`optimizer_use_probabilities` default OFF) with zero live impact.

## Agreed Design Decisions (brainstorming)

1. **Granularity**: regime label lives at the `Evaluation` level (inherited from
   `TradeOutcome.regime`); `AgentAttribution` carries a `regime` copy too so filtering
   works per-attribution. *(chosen: eval_level)*
2. **Default behavior**: new `EvolutionSettings.optimizer_use_probabilities: bool = False`.
   When OFF, behavior is byte-identical to today (single-regime string path).
   When ON, `propose_update` builds a probability distribution from evaluations.
   *(chosen: flag_gated)*
3. **Filter semantics**: `_filter_by_regime` uses **exact match** — only attributions
   whose `regime == target` count toward that regime's adjustment. *(chosen: exact_match)*
4. **Distribution source**: the distribution travels **with the outcome** — a new
   `TradeOutcome.regime_probability: dict[str, float] | None` field, populated by
   `trade_service` from `result.snapshot.metadata["regime_v2"]` (already stashed by
   `decision_pipeline.maybe_stash_regime_v2`). *(chosen: ledger_distribution → outcome_carry)*
5. **OUTCOME payload compat**: `regime_probability` is an **additive** optional field
   (default None). Existing OUTCOME payload shape unchanged; fully backward compatible. *(chosen: additive)*

---

## Existing Context (verified in code)

### Data flow today (single-regime)

```
snapshot.metadata["regime_v2"]           # stashed by maybe_stash_regime_v2 (decision_pipeline.py:156)
  → trade_service.trade()                # reads it for _record_analysis_decisions (to_prediction)
  → ensure_outcome_published(regime=...) # only the dominant string label (trade_service.py:284)
  → OUTCOME event payload                # TradeOutcome.regime (string only)
  → EvolutionService.handle_outcome      # uses outcome.regime as single-regime string
  → RegimeWeightOptimizer.propose_update(regime=outcome.regime)  # legacy path
```

### Verified gaps

1. **`TradeOutcome`** (`layer7_evolution/schema.py:8-18`) — has `regime: str = ""` only.
   No `regime_probability` field. Unknown keys are dropped by `model_validate` (no `model_extra`).
2. **`build_outcome` / `_outcome_payload` / `ensure_outcome_published`**
   (`application/outcome.py`) — accept only `regime: str`. No distribution parameter.
3. **`TradeEvaluator.evaluate()`** (`layer7_evolution/evaluator.py:19-34`) — builds
   `Evaluation` without `regime`; `_build_attributions` builds `AgentAttribution`
   without regime.
4. **`Evaluation` / `AgentAttribution`** (`layer7_evolution/schema.py:20-34`) — no regime field.
5. **`RegimeWeightOptimizer._filter_by_regime`** (`layer7_evolution/optimizer.py:139-143`)
   — returns all attributions (placeholder).
6. **`RegimeWeightOptimizer.propose_update`** (`optimizer.py:32-86`) — `_use_probabilities`
   is set in `__init__` but never read. Only the caller's `regime` argument type
   (str vs dict) selects the path.
7. **`_apply_adjustments`** (`optimizer.py:145-169`) — already handles dict regime
   (probability-weighted application across regimes, normalizes each regime to sum 1.0).
8. **`EvolutionPlanner._dry_run_patch_sync`** (`planner.py:166-186`) — calls
   `_compute_adjustments` directly (single-regime only), bypassing the optimizer's
   probabilistic path. Must stay in sync.
9. **`optimizer_run.py`** (`layer7_evolution/alpha/optimizer_run.py:15-53`) — the alpha
   offline optimize entry uses only `outcomes[-1].regime` (single regime).
10. **`EvolutionSettings`** (`core/config/settings.py:403-413`) — has
    `optimizer_dry_run/auto_apply/min_trades` but no `optimizer_use_probabilities`.
11. **`config/sigforge.yaml`** (`:181-187`) — evolution block; new flag defaults OFF.
12. **Tests** — `test_regime_weight_optimizer_v2.py` and `test_regime_v2_integration.py`
    exercise `_compute_probabilistic_adjustments` with bare attributions (no regime labels);
    they must keep passing (filter falls back to "all" when labels are empty).

---

## Section 1 — Schema: additive `regime` + `regime_probability`

`src/sigforge/layer7_evolution/schema.py`:

- `TradeOutcome` gains `regime_probability: dict[str, float] | None = None`.
- `Evaluation` gains `regime: str = ""` **and** `regime_probability: dict[str, float] | None = None`.
- `AgentAttribution` gains `regime: str = ""`.

Backward compatible: all new fields optional with safe defaults. No Pydantic
`model_extra` hacks; `regime_probability` is an explicit field so it survives
OUTCOME event round-trip through `model_validate`.

## Section 2 — Outcome plumbing: carry distribution to Evolution

`src/sigforge/application/outcome.py`:

- `build_outcome(..., regime_probability: dict[str, float] | None = None)`.
- `_outcome_payload(..., regime_probability=...)`.
- `ensure_outcome_published(..., regime_probability=...)` — thread through both
  legacy and lifecycle paths.

`src/sigforge/application/trade_service.py`:

- `trade()` passes `regime_probability=result.snapshot.metadata.get("regime_v2")`
  to `ensure_outcome_published` (the value is already read at line ~200 for
  `_record_analysis_decisions`; reuse it).

`src/sigforge/application/confirm_outcome.py`:

- `confirm_and_ensure_outcome(..., regime_probability: dict | None = None)`,
  thread to `ensure_outcome_published`. Callers (OMS confirm path) pass None for now;
  the auto-confirm path in `trade_service` is the primary populated source.

## Section 3 — Evaluator: propagate regime into Evaluation / Attribution

`src/sigforge/layer7_evolution/evaluator.py`:

- `evaluate()` passes `regime=outcome.regime` into `Evaluation`.
- `_build_attributions()` stamps each `AgentAttribution(regime=outcome.regime)`.
- `evaluate_record()` legacy branch already delegates to `evaluate()`; no change needed there.

## Section 4 — Optimizer: real filtering + flag-gated distribution

`src/sigforge/layer7_evolution/optimizer.py`:

1. `_filter_by_regime(attributions, regime)`:
   - Empty `regime` → return all (preserves existing tests with unlabeled attributions).
   - Else → `[a for a in attributions if a.regime == regime]` (exact match).
2. `_use_probabilities` becomes effective in `propose_update`:
   - When `_use_probabilities is True`:
     - Caller passed `regime: dict` → use it directly (existing behavior).
     - Caller passed `regime: str` → build the distribution from evaluations via
       `_regime_distribution_from_evaluations(evaluations, fallback=regime)`:
       prefer the carried `evaluation.regime_probability` from the most recent
       evaluation that has one; if none carry a distribution, fall back to
       `{fallback: 1.0}` (single-hot). This honors the
       *ledger_distribution → outcome_carry* decision — the distribution that
       was stashed at decision time (snapshot.metadata["regime_v2"]) is the
       source of truth.
   - Legacy string path unchanged when flag OFF (byte-identical).
3. Keep `_compute_probabilistic_adjustments` / `_apply_adjustments` as-is; they now
   operate on genuinely filtered per-regime attributions.

## Section 5 — Planner sync

`src/sigforge/layer7_evolution/planner.py`:

- `_dry_run_patch_sync` mirrors the optimizer's flag behavior: when the optimizer is
  built with `use_probabilities=True`, compute per-regime adjustments and combine.
  To avoid drift, refactor to delegate to the shared optimizer instance
  (`self._optimizer._compute_probabilistic_adjustments` + filter) instead of duplicating.

## Section 6 — Configuration + wiring

- `EvolutionSettings` gains `optimizer_use_probabilities: bool = False`.
- `config/sigforge.yaml` evolution block gains `optimizer_use_probabilities: false`.
- `factory.py` `_build_cognitive_stack` passes `optimizer_use_probabilities=settings.evolution.optimizer_use_probabilities`
  to `EvolutionService`.
- `EvolutionService.__init__` gains the kwarg and forwards to
  `RegimeWeightOptimizer(use_probabilities=...)`.
- `optimizer_run.py` reads `settings.evolution.optimizer_use_probabilities` and
  passes dict distribution (from `outcomes`) when enabled.

## Error Handling

- `regime_probability` may be None / partial (e.g. keys not covering the 4 regimes):
  - Optimizer normalizes whatever distribution it receives; missing regimes simply
    get 0 weight (existing `_apply_adjustments` skips `prob <= 0`).
  - Distribution sums are re-normalized defensively in `_apply_adjustments`.
- Empty evaluations / insufficient min_trades already handled by existing early-return.
- `_filter_by_regime` with empty regime labels returns all attributions — no data loss.

## Testing Strategy

1. **Unit — optimizer** (`test_regime_weight_optimizer_v2.py`):
   - `_filter_by_regime` exact-match with labeled attributions.
   - Flag ON + string regime → builds normalized distribution from evaluation labels.
   - Flag ON + dict regime → uses dict directly.
   - Flag OFF → byte-identical to legacy (single-regime) path.
2. **Unit — schema**: `TradeOutcome`/`Evaluation`/`AgentAttribution` serialization
   with new optional fields (default None/"" survives round-trip).
3. **Unit — outcome plumbing**: `build_outcome` carries `regime_probability`;
   OUTCOME payload includes it only when non-None.
4. **Unit — evaluator**: `evaluate()` stamps regime on Evaluation + attributions.
5. **Integration — service**: `EvolutionService.handle_outcome` with flag ON routes
   dict distribution; flag OFF keeps single regime (existing behavior).
6. **Regression**: existing `test_regime_weight_optimizer_v2.py`,
   `test_regime_v2_integration.py`, `test_evolution_propose.py`,
   `test_evolution.py` pass unchanged (flag default OFF).

## Out of Scope

- Regime-aware `TradeOutcome.regime` correctness at decision time (that's
  ADR-0308, already implemented).
- Position-level regime attribution (only trade-level for now).
- Recomputing distributions from snapshot at Evolution time (carry-through only).
- Live activation / production proposals (already dry-run by design).

## Verification / Definition of Done

- `pytest tests/test_regime_weight_optimizer_v2.py tests/test_regime_v2_integration.py
  tests/test_evolution_propose.py tests/test_evolution.py tests/test_agent_evaluation.py -q`
  green, plus new tests for filter/distribution/carry-through.
- `optimizer_use_probabilities` default OFF; with it OFF, existing tests and
  behavior unchanged.
- OUTCOME payload backward compatible (no required fields added).
