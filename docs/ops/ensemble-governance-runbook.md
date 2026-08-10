# Ensemble Governance Runbook (Sprint 12 / 16)

> Model portfolio & ensemble governance: append-only membership / weights /
> champion-challenger snapshots with deterministic fingerprints. Sprint 16
> adds admission constraints: **the ensemble champion must be admitted** and
> members are validated against promotion + lifecycle before recording.

## 1. Registry

- Append-only sqlite at `<data-dir>/model_governance/ensemble_registry.db`
  (profile data dir only; canonical `data/` is never written).
- `EnsembleSnapshot` fields: version, created_at, members (model_id /
  manifest_fingerprint / weight / role), weights_source, config_fingerprint,
  deterministic `ensemble_fingerprint` (excludes created_at AND excluded /
  champion-rejection metadata), plus `excluded_members` and
  `champion_rejected_reason` (auditable, not fingerprinted).

## 2. Champion constraint (Sprint 16)

- `validate_members_against_governance` accepts a member only when:
  - promotion `current_stage(model_id) >= target_stage`;
  - lifecycle state is `active` (when a lifecycle registry exists);
  - for `demo`/`small_live`, a missing lifecycle registry excludes every
    member (fail-closed, never "missing = active").
- `snapshot_from_weights` records validated members + excluded members; the
  champion must be a validated member. If the top-weight model is excluded,
  `champion_rejected_reason` is set and **no champion is claimed** (no
  silent selection of an un-promoted model).

## 3. Runtime wiring

- `_apply_forecast_weights` records a governance snapshot for profile data
  dirs (default repo `data/` is skipped), passing `config_dir` so the target
  stage resolves auditably.
- Runtime weights themselves are unchanged (unregistered model weights are
  inert); this module only governs provenance and champion claims.

## 4. CLI

```powershell
# Validated snapshot (champion must be admitted; fail-closed)
sig-forge admin ensemble-snapshot --model-weights '{"a":0.6,"b":0.4}' `
  --weights-source quality --config-fingerprint <cfp> `
  --manifests '{"a":"<mfp>","b":"<mfp>"}' --target-stage paper `
  --data-dir data/soak_testnet_v2 --json

# Read-only status (never writes)
sig-forge admin ensemble-status --data-dir data/soak_testnet_v2 --json
```

Without `--target-stage`, `ensemble-snapshot` records an advisory snapshot
(no validation); the factory runtime path is the sanctioned validated path.

## 5. Authority

| Layer | Owns |
| --- | --- |
| Promotion | stage qualification |
| Admission / Lifecycle | which members are runtime-usable |
| Ensemble governance | traceable membership/weights/champion (read-only record) |
| Safety / HITL / live_preflight / OMS | trading-level semantics (unchanged) |

Nothing auto-promotes, auto-suspends, or changes prediction/trading semantics.
