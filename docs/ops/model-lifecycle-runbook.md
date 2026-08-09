# Model Lifecycle & Suspension Runbook (Sprint 15)

> Human-driven model lifecycle: suspension / revalidation are explicit CLI
> events. Nothing auto-suspends, auto-demotes, auto-kills, or auto-promotes.
> The registry is append-only and profile-isolated; admission consumes the
> effective state at runtime.

## 1. State model

```text
active  --(suspend)-->  suspended  --(revalidate)-->  active
```

- A model with no events is `active`.
- The latest per-model event decides the state: `SUSPENDED` unless a later
  `REVALIDATED` exists.
- `INITIALIZED` is a registry-level marker (model_id `*`) proving explicit
  initialization; it never affects per-model state.

## 2. Explicit initialization (required, never "missing = active")

For `demo` / `small_live` target stages, the lifecycle registry MUST be
explicitly initialized before ml-direction can register or load:

```powershell
sig-forge admin model-lifecycle init --data-dir data/soak_testnet_v2 --operator ops --json
```

If the registry is missing for `demo`/`small_live`, admission and registration
are fail-closed (`lifecycle registry unavailable`). `research` / `backtest` /
`paper` / `dry_run` do not require lifecycle.

## 3. Suspension (human action)

```powershell
# Advisory first (read-only; never writes, never suspends)
sig-forge admin model-health-check --decay 0.7 --oos-ic-mean 0.01 --json

# Human-executed suspension
sig-forge admin model-lifecycle suspend --model-id <model_id> --reason "decay breach" --operator ops --data-dir data/soak_testnet_v2 --json
```

Once suspended, admission BLOCKS the model at runtime even if promotion
records still allow the stage.

## 4. Revalidation (human action)

```powershell
sig-forge admin model-lifecycle status --model-id <model_id> --data-dir data/soak_testnet_v2 --json
# after revalidation evidence is accepted:
sig-forge admin model-lifecycle revalidate --model-id <model_id> --reason "revalidation passed" --operator ops --data-dir data/soak_testnet_v2 --json
```

> Note: Sprint 15 ships SUSPENDED/REVALIDATED only. Demotion / kill / expiry /
> admission receipts are Sprint 17 scope.

## 5. Audit

- Every event is append-only with a deterministic `receipt_hash`
  (created_at excluded) and operator identity.
- `model-lifecycle status` is strictly read-only (registry bytes unchanged).
- The lifecycle registry lives at `<data-dir>/model_governance/model_lifecycle.db`
  (profile data dir; canonical `data/` is never written by this module).

## 6. Authority boundary

| Layer | Owns |
| --- | --- |
| Promotion | stage qualification |
| Admission | artifact runtime use + lifecycle state consumption |
| Lifecycle | suspension / revalidation (human-executed only) |
| Safety / HITL / live_preflight / OMS | trading-level semantics (unchanged) |

Nothing here modifies Frozen Zone, trading, or safety semantics.
