# Promotion & Validation Control Plane Runbook (Sprint 7)

> Governance / orchestration runbook for the Research to Backtest to Paper
> to Dry-run to Demo to Small-live promotion ladder. Promotion **never
> executes orders, never opens live, and never re-implements** Safety Gate /
> HITL / live_preflight / evidence judgment.

## 1. Promotion stages and evidence requirements

Stages are strictly ordered and promotion is strictly sequential (no
skipping; the first promotion must be `research`):

```text
research -> backtest -> paper -> dry_run -> demo -> small_live
```

Per-stage required evidence (presence-checked by the gate; the gate does not
judge the quality of the evidence itself):

| Target stage | Required evidence |
| --- | --- |
| `research` | `manifest` |
| `backtest` | `manifest`, `backtest_disclosure` |
| `paper` | `manifest`, `backtest_disclosure`, `oos_ic` |
| `dry_run` | `manifest`, `backtest_disclosure`, `oos_ic`, `governance_pass` |
| `demo` | `manifest`, `backtest_disclosure`, `oos_ic`, `governance_pass`, `risk_evidence`, `tca` |
| `small_live` | `manifest`, `backtest_disclosure`, `oos_ic`, `governance_pass`, `risk_evidence`, `tca`, `live_preflight`, `human_approval` |

Notes:

- `manifest` is bound to the model via `model_id`: the evidence provider
  looks for `run_manifest-*.json` whose `model_id` matches the promoted
  model. A missing or mismatched manifest blocks promotion.
- `human_approval` is **not** a file: it is the explicit `--human-approve`
  CLI flag, mandatory for `small_live` only.
- Evidence files are looked up as `<name>.json` inside the evidence directory
  and must be **EvidenceEnvelope** documents (Sprint 8). File existence alone
  is never sufficient: the gate verifies the envelope binds to the promoted
  `model_id + manifest_fingerprint + evidence_name + stage + scope`.
  Quality/validity is owned by the evidence producers (backtest / OOS /
  governance / risk / TCA / live_preflight modules).

## 2. CLI usage

### Promote a model (fail-closed)

```powershell
# Research entry (requires manifest only)
sig-forge admin model-promote --model-id <model_id> --to-stage research `
  --data-dir data/soak_testnet_v2 --evidence-dir <evidence_dir> --json

# Sequential promotion (e.g. research -> backtest)
sig-forge admin model-promote --model-id <model_id> --to-stage backtest `
  --data-dir data/soak_testnet_v2 --evidence-dir <evidence_dir> --json

# Small-live promotion REQUIRES explicit human approval
sig-forge admin model-promote --model-id <model_id> --to-stage small_live `
  --data-dir data/small_live --evidence-dir <evidence_dir> `
  --human-approve --promoted-by <operator> --json
```

Flags:

| Flag | Meaning |
| --- | --- |
| `--model-id` | model lineage key (must match the manifest) |
| `--to-stage` | target stage; any unknown/out-of-order target is BLOCKED |
| `--data-dir` | profile data dir (default `data/soak_testnet_v2`); promotion registry is written under `<data-dir>/promotion/` |
| `--evidence-dir` | evidence directory (default `<data-dir>/promotion/evidence`) |
| `--human-approve` | explicit human approval (mandatory for `small_live`) |
| `--promoted-by` | operator identity recorded on the receipt (default `ops`) |
| `--json` | machine-readable output |

Exit codes:

- `0` — promotion ALLOWED and an append-only receipt was written.
- `1` — promotion BLOCKED (fail-closed); no receipt is written. Reasons are
  itemized in the verdict.

### Read promotion history (read-only)

```powershell
sig-forge admin promotion-history --model-id <model_id> `
  --data-dir data/soak_testnet_v2 --json
```

`promotion-history` is strictly read-only: it never creates or modifies the
registry. If no registry exists for the profile, it returns an empty history
with exit code `0`.

## 3. Fail-closed and human-approval boundary

- **No skipping:** `research -> paper` (or any non-adjacent jump) is BLOCKED.
- **First promotion:** the first recorded promotion for a model must be
  `research`.
- **Unknown stage:** any unrecognized `--to-stage` is BLOCKED (the gate never
  raises a raw error; the CLI exits `1`).
- **Missing evidence / manifest mismatch:** BLOCKED.
- **Unbound evidence (Sprint 8):** a present evidence file whose envelope does
  not bind to the promoted model/manifest/stage/scope is BLOCKED with
  itemized binding reasons.
- **`small_live` human approval:** entering `small_live` without
  `--human-approve` is BLOCKED. Approval is a deliberate, explicit operator
  action; there is no automatic path into `small_live`.
- A blocked promotion writes **no** registry record, so the ledger only ever
  contains successful promotions.

## 4. Evidence envelope & binding (Sprint 8)

Every promotion-required evidence artifact is wrapped in an
`EvidenceEnvelope`:

```json
{
  "model_id": "…",
  "manifest_fingerprint": "…",
  "evidence_name": "backtest_disclosure",
  "stage": "backtest",
  "scope": "model",
  "produced_at": "…",
  "data": { },
  "research_only": false,
  "envelope_fingerprint": "…"
}
```

- `envelope_fingerprint` is a deterministic SHA-256 over
  `model_id + manifest_fingerprint + evidence_name + stage + scope +
  research_only + data`. `produced_at` is intentionally excluded, so identical
  evidence always fingerprints identically and tampering breaks the
  fingerprint.
- The promotion gate parses each `<name>.json`, verifies the fingerprint, and
  requires:
  - `model_id` and `manifest_fingerprint` equal to the promoted manifest;
  - `evidence_name` equal to the required evidence name;
  - `stage` equal to the target promotion stage;
  - `scope` matching the declared policy.
- **Scope policy:** `backtest_disclosure`, `oos_ic`, `governance_pass` are
  `scope="model"` (must bind model + manifest). `risk_evidence`, `tca`,
  `live_preflight` are `scope="system"` by design — they are portfolio /
  execution / environment-level and are **never** presented as model-bound.
- **Research-only:** envelopes with `research_only: true` (e.g. orderbook
  IC/OOS replay, `SIMULATED / RESEARCH_ONLY`) can never be used for
  `small_live`.
- Producers can stamp envelopes additively without changing their original
  outputs via the emitters in
  `sigforge.layer7_evolution.promotion.evidence`
  (`backtest_disclosure_envelope`, `factor_ic_envelope`,
  `governance_envelope`, `risk_evidence_envelope`, `tca_envelope`,
  `orderbook_evidence_envelope`) and `write_evidence_envelope()`.

## 5. Receipt / history / lineage

- Every successful promotion writes an append-only record to
  `<data-dir>/promotion/promotion_registry.db` (SQLite, profile-isolated).
- The registry exposes only INSERT + SELECT — there is no update/delete API,
  making the ledger auditable and tamper-evident.
- Each record carries a deterministic `receipt_hash`: SHA-256 over the
  canonical JSON of the stored row (`id`, `model_id`, `from_stage`,
  `to_stage`, `evidence_refs`, `manifest_fingerprint`, `promoted_at`,
  `promoted_by`, `human_approved`). Recomputing the hash from the row
  reproduces the stored receipt, so any record can be independently verified.
- `manifest_fingerprint` on the receipt links the promotion to the exact
  Sprint 6 model manifest (which itself binds config / data / artifact
  fingerprints), giving a full research to production lineage per `model_id`.
- `evidence_refs` on the receipt stores each evidence envelope's
  `envelope_fingerprint`, pinning the exact evidence snapshot used for that
  promotion even if the `<name>.json` file is later re-emitted.
- `promotion-history` lists all records in order and reports
  `current_stage` (the most recent `to_stage`).

## 6. Responsibility boundary (do not blur)

| Layer | Owns | Promotion control plane does NOT |
| --- | --- | --- |
| Promotion gate (Sprint 7/8) | stage order, manifest binding, evidence envelope binding, human-approval flag, append-only receipt | judge evidence quality |
| Safety Gate / risk / kill / flatten (frozen P0-E3) | live safety semantics, risk limits, kill/flatten | modify or bypass them |
| HITL gate (Sprint 4) | pre-trade `READY/BLOCKED` verdict + human approval boundary | produce or consume HITL verdicts |
| `live_preflight` | live production preflight checks | anything beyond referencing the `live_preflight` evidence name for `small_live` |
| Evidence producers | backtest / OOS / governance / risk / TCA quality | anything beyond emitting bound envelopes for the gate |

Promotion records governance intent; it does **not** automatically start
trading, open live, or alter any frozen safety/execution semantics.

## 7. Safety

- Nothing in this module touches `layer5_execution`, `config/small_live`,
  `config/soak_demo`, credentials, or live execution paths.
- No command executes orders; no live flag is toggled.
- Canonical `data/` is never written by default — always pass a profile
  `--data-dir` (e.g. `data/soak_testnet_v2` or `data/small_live`) for the
  promotion ledger.
