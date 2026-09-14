# H-BBO-CD-BTCUSDT-H6 — Contract Rebinding / Governance Recovery Materialization

> **Type:** Governance provenance artifact (contract rebinding record)
> **Date (UTC):** 2026-09-14
> **Human Decisions applied:** H-R1, H-R2, H-R3, H-R4, H-R5 (authorized 2026-09-14)
> **Nature:** This record ADDS a new binding. It edits no history and overwrites no hash.

## 1. Purpose

Materialize the previously completed read-only Governance Recovery into a formal,
auditable rebinding record so that the current canonical contract binding is
explicit, while every historical artifact remains exactly as it was.

~~~text
old hash = the historical binding that was valid at its time of record
new hash = the current canonical contract binding
~~~

Neither statement is a correction of the other; they describe two different
points in the contract's lineage.

## 2. Contract lineage

~~~text
commit 5f0c43e  governance(contract): activate btc-only current-data contract
    path   docs/research/2026-09-05-btc-only-current-data-contract-draft.md
    sha256 8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8
    note   created the contract (417 lines) and the activation audit record
        |
        |  +67 / -0 lines
        v
commit 369f906  feat(research): implement pre-lock discovery observation governance
    sha256 06381AE2DF0758EF79F7D7DF91C6F9F930A605902A1758B20DFE1D71D6F9630E
    note   inserted section 7A (Discovery Observation Semantics, 7A.1-7A.4) only;
           also added discovery_observation.py, exploration_accounting.py,
           tests/test_discovery_observation_governance.py
        |
        |  unchanged
        v
HEAD    0cef1ea0a4ba8d9ad702d4175040f64c2aeb84d1
    sha256 06381AE2DF0758EF79F7D7DF91C6F9F930A605902A1758B20DFE1D71D6F9630E
~~~

Hash method: `git cat-file blob <rev>:<path>` raw bytes to SHA-256, lowercase
hex. Working-tree bytes, git-blob bytes and LF-normalized bytes were all verified
identical, so this is a content revision and not a line-ending artifact.

## 3. Contract change classification

~~~text
CLASSIFICATION = B. SEMANTIC EXTENSION - BACKWARD COMPATIBLE   (H-R1)

added sections      : 7A.1 Discovery Observation / 7A.2 Exploratory Conditional
                      Analysis / 7A.3 Formal Alpha Boundary / 7A.4 post-LOCK
                      D1-D60 boundary
removed lines       : 0
modified sections   : none
thresholds changed  : none (60d / n_gate / C9-R / n>=50 / 22 bps untouched)
identity changed    : none
evaluation changed  : none
data-source changed : none
~~~

The inserted text itself states that it changes no core gate. The extension adds
only a pre-LOCK semantics boundary: Discovery Observation and Exploration are not
Alpha, not Validation and not Certification Evidence.

## 4. Binding state

~~~text
HISTORICAL BINDING (valid at time of record, preserved unchanged)
    revision 5f0c43e
    sha256   8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8

CANONICAL BINDING (current, per H-R1)
    revision 369f906 (= HEAD content)
    sha256   06381AE2DF0758EF79F7D7DF91C6F9F930A605902A1758B20DFE1D71D6F9630E
~~~

This record does not rewrite any file that cites the historical hash. Sixteen
such references exist across ten files and are preserved as immutable historical
provenance (H-R2); see `evidence.json` for the full list with roles.

## 5. Historical state classification (H-R3)

| Historical declaration / observation | Classification | Preserved as |
|---|---|---|
| `INITIALIZED / NOT STARTED` (unit initialization, 2026-09-05T16:10:45Z) | historical declaration, now stale | historical provenance |
| `DATA ACQUISITION = ACTIVE` (2026-09-05T16:43:36Z, PID 5212) | historical observed event | historical provenance |
| `DISCOVERY = ACTIVE` (2026-09-05T16:48:37Z) | historical declared/observed event | historical provenance |
| discovery ledger `state=ACTIVE`, counters 0/0/0, `last_updated=2026-09-05T16:48:37Z` | stale state (never updated) | historical provenance |
| heartbeat `running=true` (last write 2026-09-07T07:40:15Z) | historical runtime snapshot | historical provenance |
| no collector process exists (audited 2026-09-14T13:23Z) | current runtime fact | this record |
| Run 2 termination reason | **UNKNOWN** (empty err log; no graceful-shutdown claim) | recorded as UNKNOWN |
| Run 1 termination | observed: `RuntimeError: collector reconnect failed after 5 attempts` | historical provenance |
| Run 3 termination | observed: `RuntimeError: today's WORM files already exist for: ['BTCUSDT']` | historical provenance |

No historical state is rewritten and no graceful shutdown is fabricated.

## 6. Existing data classification (H-R4)

~~~text
root            D:/sigforge_research/h-bbo-cd-btcusdt-h6
days            2026-09-05 (partial start), 2026-09-06, 2026-09-07 (partial stop)
sealed manifest 1  (2026-09-05.json, manifest_id 591658cb0df5af054616324d)
clean days      0
role            CONTEXT / EXPLORATORY provenance only
               NOT ALPHA_EVIDENCE; not re-sealed; no clean day / coverage /
               watermark / clock PASS is asserted or fabricated
~~~

Any future use of this data as ALPHA_EVIDENCE requires a new Admission, LOCK and
an explicit `evidence_role` declaration.

## 7. New baseline boundary (H-R5)

~~~text
NEW CLEAN ADMISSION BASELINE = AUTHORIZED BUT NOT ESTABLISHED

boundary:
    old history    != new admission
    old hash       != new binding
    old discovery  != new discovery
    old data       != automatic ALPHA_EVIDENCE

the new baseline requires its own, freshly completed governance chain
(preregistration + admission + lock + new discovery start).

current status: NOT ESTABLISHED - blocked at Human Gate A/C
    Gate A: hypothesis_family_id / factor_family_ids / strategy_logic_fingerprint
            cannot be determined from repository evidence without invention
    Gate C: RUAC v1 section 7 requires an explicit Human Admission decision
            (approver, decided_at_utc) which this run cannot self-issue
~~~

## 8. Non-actions (explicit)

~~~text
no historical artifact modified
no contract file modified
no collector config modified
no discovery ledger modified
no data collected, downloaded, deleted, moved or re-sealed
no Research Unit directory created (docs/research/<research_unit_id>/)
no preregistration.md / admission.json / lock.json created
no Claim Plane / CPOL-V1 / OOS semantics / threshold modified
no candidate, no certification, no trading
~~~
