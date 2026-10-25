# HG-AUDIT-1025 — Audit Recommendations Human Gate Decision

> **Type:** Governance decision record (materialization of a session-level Human Gate decision) + implementation authorization within the scopes below
> **Date (UTC):** 2026-10-25
> **gate_id:** HG-AUDIT-1025 over items `HG-AUDIT-1025-01 … -13`
> **Change Ledger:** CHG-2026-10-008
> **Status:** **APPROVED** — owner decision, 2026-10-25, verbatim: “同意2026-10-25-human-gate-recommendations.md中的所有human gate推荐”
> **approved_by:** IneffableGS (repository owner). This record was drafted by an AI assistant; the approval is the owner's, the assistant only records it.
> **Source proposal:** `docs/refactor/2026-10-25-human-gate-recommendations.md` (as of commit `55856b2`)
> **Baseline HEAD:** `55856b2`
> **Out of scope (unchanged by this record):** Frozen Zone paths; protected thresholds (22/50/200/35/3); `PRODUCTION_MIN_EDGE_BPS`; D7 / C06–C08 / HITL; P5 continuity chain; `EXPERIMENT0_REAL_EXECUTION_ENABLED`; any real order.

## 1. Decisions

| Item | Issue | Decision | Implementation authorized | Still requires a later Human Gate |
| --- | --- | --- | --- | --- |
| -01 | OI-18 model identity | `config_fingerprint` covers only fields that affect ml-direction training (features, label definition, horizons, calibration, tuning, minimum samples, training protocol version); ensemble membership and ensemble settings leave the fingerprint. A promotion record is bound to the run manifest fingerprint (artifact hashes included); a retrain is a new candidate and never inherits an earlier promotion silently. | Yes: identity rule change, one-time retrain of the existing ml-direction artifacts under the new rule, re-admission of exactly those artifacts at the stage they held before (no stage raised). | Any stage promotion above the previous stage. |
| -02 | OI-14 Kronos | Remove `kronos-small` from the default `forecast.models`; keep the `kronos:` block for evaluation runs. Do not use `kronos.enabled: false` as a bypass. | Yes, after -01 lands. | — |
| -03 | OI-11 ml-direction | ml-direction becomes a research signal: weight 0 in the default decision fusion. `layer_health.require_ml_direction_ok` unchanged. Entry rule for any L2 model into the default fusion: at least one target horizon significantly beats the best baseline in `scripts/research/l2_long_history_eval.py` (McNemar p < 0.05) **and** Brier better than climatology. | Yes: fusion weight 0 and the written entry rule. | Re-admitting any model to a non-zero default weight (needs evidence under the entry rule). |
| -04 | OI-22 default analyze | `sf analyze` without `--profile` resolves through the profile router and defaults to the fast profile (`watch_fast` semantics); deep analysis is explicit (`single_deep`, `live_credible`); `/trade` keeps requiring `live_credible`. LLM debate, scenario simulation and the LLM narrative must show decision-quality value in an evaluation before they stay in any profile's defaults. | Yes: CLI default change with golden update; the evaluation design. | Removing LLM components from deep profiles (after the evaluation). |
| -05 | OI-02 Sharpe / Calmar units | Annualize consistently with `periods_per_year` derived from the data frequency; rename fields to carry the unit. Use annualized Sharpe together with DSR and PBO. | Yes: unit fix behind a replay that compares old vs new pass sets. **The production gate keeps its current semantics until the threshold decision.** | The annualized threshold values (protected-gate change: Human Gate + CHANGE-LEDGER). |
| -06 | OI-04 IC window unit | Keep the historical meaning of `window_days` (count of panel timestamps), document it; introduce explicit `window_points` and a day-based window as a new evidence schema version; old evidence is not recomputed. | Yes. | — |
| -07 | OI-13 import cycle | Enforce `largest_scc_size ≤ 26` as BLOCK in `config/governance.yaml`; lower the ceiling whenever a package leaves the cycle. | Yes. | — (lowering is mechanical; raising is forbidden without a new Human Gate) |
| -08 | OI-10 toy backtests | Delete `application/backtest_service.py`, `application/walk_forward.py` and their CLI entry points; update the CLI golden. | Yes. | — |
| -09 | OI-15 bandit arms | Keep the four arm ids (ledger replay); mark `school_turtle` and `school_mean_reversion` reserved / not selectable; do not wire the two school agents until they pass research evaluation. | Yes. | Wiring either school. |
| -10 | OI-01 phase13 | Retire the phase13 accumulation task with a retirement record; historical evidence untouched; no guard change. | Yes. | — |
| -11 | OI-03 disabled tasks | Export each disabled SigForge scheduled task to `data/ops/archived_tasks/*.xml`, then unregister it; restore none. | Yes. | Re-registering any archived task. |
| -12 | OI-17 universe | Publish universe v2 replacing MATIC/USDT by POL/USDT with a new fingerprint; v1 unchanged for reproducing history; new research references v2. | Yes. | — |
| -13 | OI-21 / OI-24 environment | OI-21: session authentication is a hard precondition of any shared or remote deployment (deployment checklist). OI-24: build an ARM64-native environment in parallel; switch only after the full suite and the latency benchmark pass. | Yes (checklist entry; parallel environment, no switch without passing evidence). | — |

## 2. Order of execution

-01 → -02 → -03 (identity first, so Kronos removal and the fusion change do not orphan admissions), then -07, -08, -09, -10, -11, -12, -13, -06, -04, -05.

## 3. Evidence rules for the implementation

- Each item lands as its own commit referencing `HG-AUDIT-1025-NN`.
- Interface changes update `tests/characterization/golden/` in the same commit.
- Retrain and re-admission (-01) record the before/after model ids, manifest fingerprints and stages; nothing is promoted beyond its previous stage.
- Anything that cannot be completed is recorded in `docs/refactor/OPEN-ISSUES.md` with the reason.
