# HG-AUDIT-1025-01 — Model identity rule: retrain and re-admission record

> **Decision:** `docs/governance/2026-10-25-audit-recommendations-human-gate-decision.md`, item -01 (owner IneffableGS, 2026-10-25)
> **Change Ledger:** CHG-2026-10-009
> **Scope executed:** identity rule change, one-time retrain of the existing ml-direction artifacts, re-admission at the stage they held before (research). No stage was raised.

## 1. Rule change

- `training/manifest.py config_fingerprint`: training inputs only — `training_protocol` (= 2), `multi_horizon.horizons`, and `prediction.{backend, feature_set, calibrate, tune, min_train_samples, purge_gap, embargo_pct, fetch_funding_history, graph_features_enabled}`. Removed: `forecast.models` and `forecast.ensemble`. Added fields `backend`, `purge_gap`, `embargo_pct`, `fetch_funding_history`, `graph_features_enabled` were training inputs missing from the old fingerprint.
- Promotion is bound to the run manifest: `PromotionRegistry.history/current_stage(manifest_fingerprint=…)`; admission, the admission receipt, the doctor report and ensemble governance read the stage of the manifest that lists the artifact on disk. Promotion (`sf admin model-promote`) selects an explicit manifest (`--manifest-fingerprint`) and refuses an ambiguous one; stage order is tracked per manifest, so a retrain starts again at research.
- Default config fingerprint: `2e3a7249c116…` → `bc149ba250bc…`.

## 2. Finding that motivated the binding

Before the change, the six served artifacts (retrained 2026-10-21 17:39–17:41 UTC) had **no** promotion record of their own: the six research promotions (2026-10-20/21) are bound to the first runs' manifests, and admission accepted the retrained artifacts by model_id alone. That inheritance is what the rule removes.

## 3. Retrain and re-admission

Command: `sf forecast-train {BTC/USDT,ETH/USDT} --all-horizons` with the unchanged default config (same procedure as the 2026-10-21 runs). Previous artifacts and manifests are kept byte-for-byte in `data/models_archive/20261025_pre_HG-AUDIT-1025-01/` (local data, git-ignored). Re-admission: `sf admin model-promote --to-stage research --data-dir data --evidence-dir data/models --manifest-fingerprint <fp> --promoted-by "IneffableGS (owner; HG-AUDIT-1025-01 re-admission at previous stage research)"`.

| Symbol | h | Old model_id | Old served manifest | New model_id | New manifest | Stage | Promotion receipt |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BTC/USDT | 6 | `model_236c61872e9781d0` | `d4f7adcc3a21fabb` (unpromoted, inherited) | `model_d0b622724e373256` | `721b21da4390ae34` | research | `da2d4488c360e755` |
| BTC/USDT | 12 | `model_f4a40a2527729955` | `802180697e506b1b` (unpromoted, inherited) | `model_d290f3896cff4705` | `8f97e27206b454bb` | research | `ac5100606addcdb4` |
| BTC/USDT | 24 | `model_bd08cbcf5dc88b9e` | `15f923492474bda3` (unpromoted, inherited) | `model_22868b1dded430bc` | `cb3ce40d85376675` | research | `14bf9aa91762b79f` |
| ETH/USDT | 6 | `model_947cd3bcb0ad8073` | `5d2db4188351ca3d` (unpromoted, inherited) | `model_ac6195011641f416` | `0bf84958bbb9c05d` | research | `ee6c70218a6a0607` |
| ETH/USDT | 12 | `model_c6508ec59cfe2ec9` | `83dd1a9f53c2249c` (unpromoted, inherited) | `model_ad8a5966640506e6` | `bc9079ad5bc7e550` | research | `f18a69ebfc914e87` |
| ETH/USDT | 24 | `model_fa3387601d05bd0c` | `41895cb990fbef0e` (unpromoted, inherited) | `model_dcd3546d5d17fde8` | `f2f7e3130e144fb3` | research | `8508b0c95b03e374` |

Fingerprints are shown as their first 16 hex characters; the registries hold the full values. The append-only promotion registry keeps the six earlier records unchanged.

Runtime check after re-admission (`build_app("paper")`, default config, target stage research): all six artifacts admitted.

## 4. Model quality (unchanged conclusion)

Walk-forward out-of-sample on 26–32 points per horizon: direction accuracy 0.41–0.63, Brier 0.28–0.40 (climatology ≈ 0.25). Together with the one-year evaluation (`data/research/l2_eval_20261024/`) this supports HG-AUDIT-1025-03: ml-direction stays a research signal with weight 0 in the default fusion.
