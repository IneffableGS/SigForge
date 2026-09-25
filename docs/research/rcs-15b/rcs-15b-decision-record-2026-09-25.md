# RCS-15B — HUMAN DECISION RECORD & EXECUTED ACTIONS (2026-09-25)

> **Type:** Governance decision record + execution evidence (TYPE B/C; the only product-touching
> item is a *move* into quarantine, explicitly authorized by D-JEV-08)
> **Date (UTC):** 2026-09-25T11:40Z (local 19:40)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文
> **Supersedes (file-location facts only):** `rcs-15b-closure-reconciliation.md` §6 and
> `rcs-15b-human-gate-packet.md` D-JEV-08 — those documents are historical records and are NOT rewritten.

---

## 1. DECISION MATRIX (verbatim from the Human)

```text
D-JEV-07 = T2
D-JEV-08 = QUARANTINE
D-JEV-09 = AUTHORIZED（但分阶段授权）
D-JEV-10 = APPROVE-PROPOSAL
D-JEV-11 = APPROVE-PROPOSAL
D-JEV-12 = NOT AUTHORIZED（暂缓）
```

## 2. Executed actions

### A1 — D-JEV-07 = T2 · temporal semantics (schema/documentation only)

```text
FACT file    docs/research/rcs-14/forecast-artifact-schema.json
             sha256 4C0D831556F609805710B64FA5FF65A3AC8ED5D512F6D808AC13716324123D14 · 3691 B
FACT changed 1. semantics.as_of
                old: "input data availability boundary; all input rows must have availability <= as_of"
                new: "input window end label: the label time of the LAST input bar (equals
                      input_window.end). It is NOT an availability boundary; see temporal_ruling"
             2. pt_contract.rule
                old: "input row availability <= as_of; exchange_ts<=as_of but received_time>as_of
                      => LOOK-AHEAD FAIL"
                new: "every input row availability <= data_availability_timestamp; exchange_ts<=as_of
                      but received_time>data_availability_timestamp => LOOK-AHEAD FAIL;
                      data_availability_timestamp <= T_entry is mandatory (a state whose last row
                      became available after T_entry must not enter a decision)"
             3. added temporal_ruling block: decision_id D-JEV-07 · option T2 · semantics_revision
                "v1.1-t2" · why (the frozen as_of/availability pair) · not_changed · consequences
FACT NOT changed  artifact field list/format (still forecast-artifact-v1; no field added/removed/retyped)
                  RCS-14c artifact values · RCS-15 validation fixture values · all fingerprints
                  T_exchange <= T_available <= T_forecast_created <= T_entry
FACT preserved    no historical artifact was repaired in place; no new fingerprint was computed
FACT premise check (re-derived this session, T2's own assumption):
                  artifact as_of == input_window.end            -> True
                  fixture as_of == artifact as_of               -> True
                  availability >= as_of (now allowed)           -> True
                  T_available <= T_forecast_created             -> True (2026-08-21T00:00Z <= 2026-09-25T00:00Z)
                  T_entry defined anywhere in artifact/fixture -> False (unchanged; entry boundary
                    remains undefined, so "state available before entry" is still unprovable)
CONTRACT DRIFT (recorded, NOT fixed)
             src/sigforge/layer2_forecast/forecast_artifact.py still states the OLD rule in its module
             docstring and still contains NO enforcement.  Editing that production module is not
             covered by D-JEV-07 (which authorizes schema/documentation semantics), so it was NOT
             touched.  Any code-side wording or fail-closed implementation needs its own authorization.
```

### A2 — D-JEV-08 = QUARANTINE · unauthorized DecisionArtifact-v1 implementation

```text
FACT action   MOVE ONLY (no edit, no delete), into
              docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/
              preserving the original relative paths (src/... and tests/...)
FACT hashes   (recomputed after the move — bytes identical to pre-move)
              41F4584444F9936D4AB279D22055256CCEF82C17D6D8FF797A8217DFDCB9348E  7871 B  decision_artifact.py
              9839CAFD61A47745EE5AF0D0F25FDF09C9C4F7AD741D8774A3E7EAFB39F27B35  3662 B  jev_adapter.py
              230A44A53ECE8A1FFBD9B04F7C37D76DBDA0BFFC42ED0201587A002119411444  5761 B  test_decision_artifact.py
FACT effects  1. the modules left the importable package paths -> cannot be imported as
                 sigforge.contracts.decision_artifact / sigforge.layer2_forecast.jev_adapter
              2. the test left tests/ -> no longer inside pytest testpaths (["tests"])
              3. nothing referenced them (repo-wide search excluding the three files = zero hits),
                 so no import / CLI / config / registry / Frozen Zone path is affected
FACT record   docs/research/rcs-15b/quarantine/decision-artifact-v1-unauthorized/README.md
              sha256 CCE9C31C76CD169EE77D0738A8325CD68B7BF58A990187BC9DBD3E76B9AF4877 · 4370 B
FACT kept     the execution traces (3 x __pycache__ pyc at 12:11:03, pytest nodeids/lastfailed)
              were retained as incident evidence; they are inert and not importable
FACT not done the F821 defects and the question-schema fingerprint mismatch were NOT fixed,
              the files were NOT deleted, NOT rewritten, NOT re-imported, NOT extended
STATUS        QUARANTINED — disposition (KEEP-UNREFERENCED / DELETE / REWORK) remains pending
```

### A3 — D-JEV-10 = APPROVE-PROPOSAL · fingerprint rule (frozen as a record; no code changed)

```text
FACT fingerprint_rule.schema_version = "jev-fingerprint-rule-v1"
FACT request_fingerprint  = definition A = sha256(canonical(request))
       canonicalizer      = sigforge.layer2_forecast.forecast_artifact.canonical
                            (json.dumps sort_keys=True, separators=(",",":"), ensure_ascii=False)
FACT response_fingerprint = definition B = sha256(verbatim response bytes)
                            (no canonicalizer; immune to re-serialization ambiguity)
FACT decision_fingerprint = explicit canonical fingerprint over the DecisionArtifact envelope
                            payload; the canonicalizer MUST be named in the envelope
                            (canonical_serialization.fingerprint / HG-13 only if the payload is
                            float-free and NFC-normalised, otherwise a named ObservationArtifact
                            canonicalizer — never both, never implicit)
FACT every envelope stores definition string + value + fingerprint_rule.schema_version
FACT legacy namespace (declared, NOT rewritten):
       docs/research/rcs-15b/determinism-runs.json (2026-09-25T03:58Z) uses definition A for
       RESPONSE fingerprints and stores no raw bytes -> A-values are not comparable with B-values;
       they remain as recorded, explicitly labelled legacy.
FACT not done: no canonicalizer was modified, no historical fingerprint was recomputed or rewritten,
       no cross-definition comparison was performed.
```

### A4 — D-JEV-11 = APPROVE-PROPOSAL · immutable observation storage policy (runner patch)

```text
FACT file     docs/research/rcs-15b/recovery-runtime-runner.py
              sha256 21CD5E000C0F074A8F9C1A9B3F842410D2B6D244A10C5D40E53250939817F7D4 · 9508 B
FACT changed  1. new helper observation_path(request_fp, response_fp)
                 = recovery-immutable-evidence/<request_fingerprint>/<response_fingerprint>.json
              2. observation writing now uses exclusive-create ("x" mode); on FileExistsError the
                 existing bytes are kept and the run record carries evidence_written = false
              3. the run record now also carries response_fingerprint_definition and evidence_file
              4. docstring documents the policy + the D-JEV-10/11 decision ids
FACT removed  the fixed filenames recovery-immutable-evidence/{A,B,C}.json are no longer written
FACT verified (runnable check, no API call)
              module imports cleanly (no network at import) · observation_path returns
              .../recovery-immutable-evidence/<req>/<resp>.json · exclusive-create refuses to
              replace an existing file (bytes preserved) · legacy A.json/B.json/C.json still present
              ruff --select F821,F401 on the runner -> clean (exit 0)
FACT not done no rerun, no API call, no legacy evidence file was moved, renamed or deleted;
              the two aggregate records (recovery-determinism-runs.json, recovery-fingerprint-
              verification.json) keep their fixed names on purpose — they are regenerable run
              indexes, not immutable observations.
```

## 3. D-JEV-09 = AUTHORIZED（分阶段）— phase plan (PROPOSAL, zero implementation this session)

```text
FACT  the Human authorized a PHASED implementation but did not enumerate the phase boundaries, and
      the packet (§10 of the continuation instruction) requires the spec — envelope schema,
      request/response/decision fingerprints, canonicalizer, fingerprint-rule schema_version,
      immutable storage semantics, test scope — to be fixed BEFORE any code ("不得先写代码再补规格").
      Therefore this session fixed the spec inputs (A3, A4) and wrote NO product code.
PROPOSAL  phases, each requiring its own explicit GO from the Human:
  P1  contract surface only — canonical DecisionArtifact envelope (pydantic model + schema doc)
      + fingerprint-rule constants (jev-fingerprint-rule-v1) + tests limited to the envelope and
      the fingerprint rule.  No Jev call, no integration, no storage writer.
  P2  observation builder — build a DecisionArtifact from an ALREADY-STORED immutable observation
      envelope (offline, no network).  Must fail closed on: missing model binding, missing
      state/question-schema binding, availability > T_entry, any forbidden field.
  P3  evidence-attachment compatibility — decision_fingerprint attachable through
      ResearchEvidence.evidence_fingerprints / oos_artifact_refs to a ResearchEvidence produced
      from a real LOCKED research unit's ResearchResult.  That unit does not exist for Jev, so P3
      can only ever be a compatibility analysis at this time.
  P4  RCS-16 / Qualification integration — blocked by D-JEV-12 = NOT AUTHORIZED.
FACT  the quarantined files are NOT a valid starting point (broken, unauthorized, wrong
      question-schema fingerprint semantics).  REWORK, if chosen, starts from the P1 spec.
FACT  no implementation was started; no file under src/ or tests/ was created by this session.
```

## 4. Bookkeeping corrections (this session)

```text
FACT byte sizes: the authoritative on-disk sizes of the quarantined files are 7871 / 3662 / 5761 B.
     Earlier records (closure reconciliation §6) printed 7870 / 3661 / 5760 B because they measured
     a text-mode read (newline normalisation).  Corrected here.
FACT workspace: 3 files left src/ + tests/; 4 paths added under docs/ (3 quarantined + README);
     + this decision record.  untracked (-uall) therefore moves 345 -> 342 -> 346 -> 347 (measured).
FACT Frozen Zone diff = 0 before and after all actions; REAL_TRADING_ELIGIBLE = FALSE (unchanged).
```

## 5. Explicitly NOT done (and why)

```text
NOT fixed   the 5 x F821 defects and the question-schema fingerprint mismatch in the quarantined
            files (quarantine is storage, not repair; REWORK needs the P1 spec + a GO)
NOT edited  src/sigforge/layer2_forecast/forecast_artifact.py (production code; the T2 ruling
            authorizes schema/documentation semantics, not a product-code change) -> CONTRACT DRIFT
            recorded in A1
NOT touched the RCS-14c artifact, the RCS-15 validation fixture, any immutable evidence file,
            any historical fingerprint, any canonicalizer, any schema field other than A1's wording
NOT run     no Jev API call, no determinism replay, no Research Run, no pytest, no full suite
NOT created no ResearchResult / ResearchEvidence / QualificationResult / Candidate / Certification /
            Authority; no JEV_* taxonomy implementation; no RCS-16 work
NOT done    no commit, no push, no deletion, no reset/restore/clean/stash/checkout/rebase
```

## 6. Verification summary & state

```text
FACT  HEAD unchanged · branch master · 0 behind / +3 ahead · staged 0 · unstaged 49 (pre-existing)
FACT  Frozen Zone (config/governance.yaml frozen_paths) = ZERO-DIFF
FACT  REAL_TRADING_ELIGIBLE = FALSE · H-OI-CASCADE-8H = CLOSED (untouched)
FACT  artifacts still on disk and unmodified: rcs-15b-final-report.md · rcs-15b-recovery-final-report.md
      · rcs-15b-recovery-verification-pass2.{md,py,json} · rcs-15b-closure-reconciliation.md
      · rcs-15b-human-gate-packet.md
VERIFIED this session: schema JSON parses · T2 premise checks · quarantine effects ·
      fingerprint rule recorded · runner import + observation path + exclusive-create + ruff clean

STATE  RCS-15B = DECISIONS APPLIED / AWAITING NEXT GATE (D-JEV-09 P1 GO)
       D-JEV-07 APPLIED (T2) · D-JEV-08 APPLIED (QUARANTINE) · D-JEV-09 OPEN (phased; P1 GO needed)
       D-JEV-10 APPLIED (rule frozen) · D-JEV-11 APPLIED (policy in runner) · D-JEV-12 NOT AUTHORIZED

RCS-16 = NOT AUTHORIZED
Candidate = NONE · Certification = NOT RUN · Production = UNCHANGED
TimesFM-3 = single-variable READY / multivariate UNKNOWN
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · NO COMMIT · NO PUSH

不变量（未改变）
  Jev runtime validation ≠ Qualification integration
  DecisionArtifact proposal ≠ DecisionArtifact implementation
  Jev observation ≠ ResearchEvidence ≠ QualificationResult
```
