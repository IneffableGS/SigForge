# Runtime Model Admission & Deployment Control Runbook (Sprint 9)

> Read-only operational runbook for the runtime admission barrier on
> ml-direction artifacts. Admission answers ONE question:
> **"May THIS concrete artifact be used by the runtime?"** It never promotes,
> never trains, never generates evidence, and never modifies artifacts.

## 1. Responsibility boundary (do not blur)

| Layer | Owns | Must NOT |
| --- | --- | --- |
| **Promotion** (Sprint 7/8) | whether a `model_id` has qualification to enter a stage (evidence, approval, registry) | decide per-artifact runtime use |
| **Admission** (Sprint 9) | whether a concrete artifact passes the identity chain + stage + bootstrap policy at runtime | re-implement promotion evidence / envelope binding / Safety / preflight |
| **Safety** | whether trading is allowed right now | anything about model identity |
| **HITL** | human approval of the first live order | model identity/stage |
| **live_preflight** | production environment preflight | model identity/stage |

Admission is **read-only**: it never writes the promotion registry, never
auto-promotes, never trains, never generates evidence, and never modifies
artifacts or manifests.

## 2. Identity chain

```text
requested (symbol, horizon)
    -> expected model_id = model_id(symbol, horizon, config_fingerprint(current settings))
    -> artifact metadata model_id (.meta.json)
    -> manifest model_id (run_manifest-*.json)
    -> manifest artifact_fingerprints
    -> actual artifact fingerprint (sha256 of the joblib bytes)
```

`config_fingerprint` covers the training inputs only (HG-AUDIT-1025-01,
2026-10-25): training protocol version, `multi_horizon.horizons` and
`prediction.{backend, feature_set, calibrate, tune, min_train_samples,
purge_gap, embargo_pct, fetch_funding_history, graph_features_enabled}`.
Ensemble membership (`forecast.models`) and ensemble settings are not part of
the identity, so adding or removing another model does not orphan admissions.

The promotion stage is read for the run manifest that lists the served
artifact. A retrain keeps the model_id but writes a new manifest, and that
manifest starts unpromoted: earlier runs' promotions are never inherited.

Every link must match. Any mismatch is fail-closed (BLOCKED) with itemized
reasons:

- `artifact metadata model_id mismatch` — artifact trained under a different
  config/symbol/horizon than the runtime expects;
- `manifest model_id mismatch` — manifest not for this model;
- `artifact fingerprint not present in manifest artifact_fingerprints` —
  manifest/artifact drift;
- `artifact metadata fingerprint mismatch with actual artifact` — the stored
  `.meta.json` fingerprint does not match the file bytes (tamper/rewrite);
- `horizon identity mismatch` — artifact was trained for a different horizon
  (see fallback below);
- `manifest missing` / `artifact horizon unknown` — identity cannot be
  verified; treated as BLOCKED, never guessed.

## 3. Fail-closed rules

Admission BLOCKED means the model is **not registered** (registration barrier)
or the artifact is **not loaded** (resolve-time barrier). A rejected artifact
**never** reaches `load_artifact`, and admission never falls through to
another candidate after a BLOCKED one.

Registration barrier (ml-direction only):

- target stage cannot be resolved from profile / explicit value -> not
  registered;
- config fingerprint unavailable -> not registered (identity chain
  incomplete);
- promotion registry missing -> not registered (cannot verify stage);
- no `*_h*.joblib` artifacts -> not registered (existing behavior preserved).

Resolve-time barrier (`MLDirectionForecastModel._resolve_artifact`): every
candidate (joint, requested horizon, default-horizon fallback) is admitted
before loading; any BLOCKED candidate stops resolution.

## 4. target stage / profile mapping

`resolve_target_stage(config_dir, explicit_stage)`:

- explicit stage wins when provided;
- otherwise the config_dir basename is mapped (unique, auditable):

| profile dir | target stage |
| --- | --- |
| `config/research` | `research` |
| `config/backtest` | `backtest` |
| `config/paper` | `paper` |
| `config/dry_run` | `dry_run` |
| `config/demo`, `config/soak_demo` | `demo` |
| `config/small_live` | `small_live` |

Unknown profiles resolve to `None`; callers must fail closed. There is no
fuzzy default that treats a runtime as demo/small_live implicitly.

## 5. Bootstrap artifact policy

Bootstrap artifacts (trained by `ensure_ml_artifacts` from synthetic OHLCV,
marked `bootstrap=true` / `bootstrap_source=synthetic_ohlcv` in `.meta.json`
and in an explicitly marked run manifest) are startup/research helpers only.
They must **never** be presented as production-validated models.

| stage | bootstrap artifact |
| --- | --- |
| `research` | ALLOWED |
| `backtest` | ALLOWED — requires explicit `bootstrap_source` |
| `paper` | BLOCKED |
| `dry_run` | BLOCKED |
| `demo` | BLOCKED |
| `small_live` | BLOCKED |

Bootstrap provenance is complete: `model_id`, `config_fingerprint` and
`artifact_fingerprint` are stamped consistently (the artifact bytes are never
rewritten after save, so the fingerprint stays valid).

## 6. Default-horizon fallback cannot bypass admission

`_resolve_artifact` falls back to the default-horizon artifact when the
requested horizon is missing. The fallback candidate still runs the full
identity chain: its own metadata horizon is compared against the requested
horizon, so a fallback to an artifact trained for a different horizon is
**BLOCKED** (`horizon identity mismatch`) instead of silently accepted.

## 7. Config / manifest / artifact drift

The expected `model_id` is derived from the **current** config fingerprint at
runtime. If the training config changed since the artifact/manifest were
produced, the derived `model_id` differs from the artifact metadata and the
manifest -> BLOCKED. This makes "old artifact still loaded after config
change" impossible without an explicit retrain + promote cycle.

Operational recovery: retrain under the current config, write a new manifest,
re-run `admin model-promote --model-id <id> --to-stage <stage>
--manifest-fingerprint <fp>` with bound evidence envelopes (the fingerprint of
the manifest listing the new artifact; required whenever the model_id has
several runs), then restart the runtime so admission re-reads the registry.

## 8. Registry missing behavior

If `<data-dir>/promotion/promotion_registry.db` does not exist, registration
is fail-closed (model not registered) and no registry file is created by
admission. Doctor status reports `available=false` with reasons; it never
creates the registry.

## 9. Doctor admission status (read-only)

`admin doctor --model-health --config-dir <profile> --data-dir <profile-data>`
includes `forecast_admission` entries with:

- `available` / `allowed`
- `model_id` / `target_stage` / `current_stage`
- `manifest_fingerprint` / `artifact_fingerprint`
- `bootstrap`
- `reasons`

Missing information is reported as `available=false` / `None` — never
guessed. Doctor never trains, never promotes, never writes artifacts, never
writes the registry, never performs venue calls, and never changes the
runtime admission verdict.

## 10. Deployment impact (current demo/soak)

The demo/soak environment currently has **no promotion records**, so with
`config/soak_demo` (target stage `demo`) ml-direction artifacts will be
BLOCKED by admission until operators:

1. train/verify the model under the current config (manifest + artifact);
2. emit bound evidence envelopes (Sprint 8) for the required stages;
3. run `admin model-promote --model-id <id> --to-stage <stage>` up the ladder
   (human approval required at `small_live`);
4. restart the runtime and confirm `forecast_admission` shows `allowed: true`.

This is intentional fail-closed behavior, not a defect: un-promoted artifacts
must not run at demo/live stages.

## 11. Scope

Admission applies to `ml-direction` / artifact-backed forecast models only.
`heuristic` / `structural` / external forecast models keep their existing
semantics (they have no complete model_id/manifest/artifact identity today and
are not force-fitted into pseudo-governance).

Nothing in this module touches `layer5_execution`, `config/small_live`,
`config/soak_demo`, credentials, Safety Gate, HITL, or live_preflight.

## 12. Joint artifacts (multi-horizon identity, Sprint 14)

Joint artifacts (`*_joint.joblib`) are an independent `artifact_kind` with an
explicit multi-horizon identity:

- Both the artifact metadata (`joint: true` + `horizons: [...]`) and the run
  manifest (`data.joint: true`) must declare joint; any mismatch is BLOCKED
  (`joint provenance mismatch`).
- The expected `model_id` is derived from the joint first horizon
  (`model_id(symbol, horizons[0], config_fingerprint)`), never from a single
  requested horizon - joint cannot impersonate a per-horizon model.
- A requested horizon must be covered by `metadata.horizons`, otherwise
  BLOCKED (`horizon not covered by joint artifact`).
- The manifest horizon must equal the metadata first horizon, otherwise
  BLOCKED (`joint manifest horizon mismatch`).
- Whether joint enters higher stages is decided by joint-specific validation
  evidence and promotion like any other model - there is **no hardcoded
  demo/small_live block**.
- Resolve-time selection prefers joint only when it declares coverage of the
  requested horizon; otherwise the per-horizon candidate is selected and the
  normal `fallback -> admission -> load` chain applies (admission is never
  bypassed).
