# Model Governance & Reproducibility Runbook (Sprint 6)

> Read-only operational runbook for model identity / provenance / lineage.

## 1. Model version identity

- Every trained ml-direction artifact carries:
  - `model_id` (stable: sha256(symbol + horizon + config_fingerprint)[:16])
  - `artifact_fingerprint` (sha256 of the joblib file)
  - `config_fingerprint` (sha256 of the training-relevant config subset,
    deterministic, secret-free)
  - `data_provenance` (bars count / first_ts / last_ts)
- These are written into the artifact `.meta.json` (additive; existing
  artifacts without them remain compatible).

## 2. Reproducible run manifest

```powershell
# After forecast-train, a manifest per artifact is written to the artifact dir:
# run_manifest-<manifest_fingerprint[:12]>.json

# Inspect manifests (read-only):
sig-forge admin model-manifest --config-dir config --data-dir data --json
```

- `manifest_fingerprint` is deterministic over (model_id, symbol, horizon,
  config_fingerprint, feature_schema_version, data, artifact_fingerprints);
  `generated_at` is excluded so identical inputs always produce the same
  fingerprint.
- `load_run_manifests` validates the fingerprint on load (tamper/repro check).

## 3. Provenance in predictions / evidence

- ml-direction predictions carry `details.model_id` (from the loaded artifact
  metadata); the prediction adapter forwards it into
  `Prediction.model_outputs[].details.model_id`.
- `alpha-report` includes a `model_provenance` section
  (model_id / config_fingerprint / artifact_fingerprint per symbol).
- This is traceability only; it never changes trading or decision semantics.

## 4. Lineage across environments

- `model_id` is the cross-environment lineage key: the same config + symbol +
  horizon always resolves to the same model_id, so a manifest can be traced
  from research training to paper/demo/live artifacts.
- Hypothesis-level lineage remains in the alpha layer
  (`alpha.lineage` / knowledge graph / governance gates).

## 5. Safety

- Nothing here modifies Frozen Zone safety semantics, live execution, or
  evidence; all commands are read-only diagnostics.
