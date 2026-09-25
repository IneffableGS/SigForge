# QUARANTINE RECORD — unauthorized DecisionArtifact-v1 implementation

> **Type:** Quarantine record (TYPE C materialisation of Human Decision D-JEV-08)
> **Date (UTC):** 2026-09-25T11:40Z (local 19:40)
> **Authorization:** Human Decision `D-JEV-08 = QUARANTINE` (2026-09-25, this session)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` (unchanged)

## 1. What was quarantined, and why

Three files were written into the worktree on 2026-09-25 12:09–12:11 local, **after** the
12:00 RCS-15B final report that declared *"DecisionArtifact production implementation =
FORBIDDEN"*. They were never mentioned in that report. Their status was established by
RCS-15B verification pass 2 + the closure reconciliation record:

```text
PRESENT = YES · REFERENCED = YES (only by each other) · EXECUTED = YES · PRODUCTION-INTEGRATED = NO
static defects (read-only ruff): 5 x F821 undefined name
  decision_artifact.py:53 hashlib · jev_adapter.py:53,90,101 canonical · test_decision_artifact.py:102 st
semantic defect: jev_adapter fingerprints the question schema over {schema_version, questions}
  = dae73821… while the frozen fixture value 6aad7417… is over `questions` alone
execution evidence: __pycache__ pyc at 12:11:03 (incl. a pytest-tagged pyc) · pytest nodeids
  collected 11 ids from tests/test_decision_artifact.py · lastfailed (12:11:06) recorded 10 failures
```

## 2. Disposition performed (move only — nothing deleted, nothing edited)

```text
FROM  src/sigforge/contracts/decision_artifact.py        (7871 B)
TO    docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/src/sigforge/contracts/decision_artifact.py

FROM  src/sigforge/layer2_forecast/jev_adapter.py        (3662 B)
TO    docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/src/sigforge/layer2_forecast/jev_adapter.py

FROM  tests/test_decision_artifact.py                    (5761 B)
TO    docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/tests/test_decision_artifact.py
```

### sha256 (recomputed after the move — bytes identical to the pre-move values)

```text
41F4584444F9936D4AB279D22055256CCEF82C17D6D8FF797A8217DFDCB9348E  src/sigforge/contracts/decision_artifact.py
9839CAFD61A47745EE5AF0D0F25FDF09C9C4F7AD741D8774A3E7EAFB39F27B35  src/sigforge/layer2_forecast/jev_adapter.py
230A44A53ECE8A1FFBD9B04F7C37D76DBDA0BFFC42ED0201587A002119411444  tests/test_decision_artifact.py
```

## 3. Effect of the move (verified)

```text
1. the modules left the importable package paths  src/sigforge/contracts/ and
   src/sigforge/layer2_forecast/  → they can no longer be imported as
   sigforge.contracts.decision_artifact / sigforge.layer2_forecast.jev_adapter
2. the test left tests/ → it is no longer inside pytest's configured testpaths (["tests"])
3. nothing referenced them (repo-wide search excluding the three files = zero hits), so no
   import, CLI, config, registry or Frozen Zone path is affected
4. no file was edited or deleted; no byte of content changed
5. NOT fixed: the F821 defects, the question-schema fingerprint mismatch, the docstrings that
   reference "RCS-16".  Quarantine is storage, not repair — see D-JEV-09 phase plan.
```

## 4. Residual traces left in place on purpose (evidence, not capability)

```text
src/sigforge/contracts/__pycache__/decision_artifact.cpython-311.pyc            (12:11:03)
src/sigforge/layer2_forecast/__pycache__/jev_adapter.cpython-311.pyc            (12:11:03)
tests/__pycache__/test_decision_artifact.cpython-311-pytest-9.0.3.pyc           (12:11:03)
.pytest_cache/v/cache/nodeids · .pytest_cache/v/cache/lastfailed                (12:11:06)
```

These are execution traces of the incident and are retained; a bare `.pyc` without its source in
the package tree is not importable, and the pytest cache is inert. If the Human later prefers them
removed, that is a separate authorization.

## 5. Status of this quarantine

```text
state                = QUARANTINED (not deleted, not repaired, not referenced, not extended)
disposition pending  = KEEP-UNREFERENCED / DELETE / REWORK (only under a future Human decision,
                       and REWORK additionally requires the D-JEV-09 phase specification)
Frozen Zone impact   = none (the quarantined paths were never in config/governance.yaml frozen_paths)
REAL_TRADING_ELIGIBLE = FALSE (unchanged)
```
