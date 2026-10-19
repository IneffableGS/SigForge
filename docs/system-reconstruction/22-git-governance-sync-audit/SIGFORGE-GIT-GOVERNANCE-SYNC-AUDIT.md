# SigForge — Git History + Governance Guidance Synchronization Audit

> **Type:** READ-ONLY audit. No code change, no doc change to existing files, no
> commit, no push, no reset/clean/stash/checkout/restore/rebase/merge.
> This file is the only artefact the audit produces (a NEW path; nothing existing
> was overwritten or modified).
> **Baseline:** `master` @ `35a784f`, 2026-09-30.

---

## 1. Executive Result

```text
Git History:                SYNCED      (linear, ahead 38 / behind 0, no divergence)
Guidance:                   PARTIAL     (canonical knowledge layer stale; new H03
                                         facts exist only in untracked reports)
All Local Commits Push-Safe: NO         (commit CONTENT is clean; the blockers are
                                         governance-synchronization blockers)
Frozen Zone:                ZERO-DIFF
User WIP:                   SAFE        (untouched; never staged/committed/cleaned)
Overall:                    BLOCKED BEFORE VS-02C
                            (blocker = the H03 closed-candle / measurement work is
                             uncommitted and its guidance is untracked)
```

---

## 2. Git Baseline

```text
branch          master
HEAD            35a784f919e12e124e17dbb15c7141bb11b0bd47
upstream        origin/master  (git@github.com:IneffableGS/SigForge.git)
remote          origin (fetch + push)
ahead           38
behind          0
diverged        NO   -> a push would be a pure fast-forward (no rebase required)
staged          (none)
unstaged        18 tracked files modified  (12 user WIP + 6 from the H03 slices)
untracked       90 entries  (includes the new H03 modules/tests/reports and the
                             user's own untracked docs/audits/*, docs/governance/*)
Frozen Zone     ZERO-DIFF (see §5)
other branches  18 local branches, several checked out in other worktrees
                (D:/SigForge/.worktrees/*, C:/Users/LBW_R/.codex/worktrees/*);
                each has its own upstream or none — NOT part of this push scope
```

---

## 3. Commit Classification (the 38 local-only commits)

| Commit | Date | Subject (truncated) | Files | Type | Push |
|---|---|---|---|---|---|
| 35a784f | 09-30 | feat(h03): lock H03 statistical contract (VS-02C) | 4 | FORMAL | PUSH_SAFE |
| 26130fa | 09-30 | feat(a2): close qualification persistence boundary | 3 | FORMAL | PUSH_SAFE |
| dde4007 | 09-30 | docs(post-a2): architecture reconciliation | 1 | DOC | PUSH_SAFE |
| 8585326 | 09-30 | feat(a2): implement directional return claim path | 5 | FORMAL | PUSH_SAFE |
| 4d0ec44 | 09-30 | docs(a2): materialize/approve directional claim contract | 1 (−522) | DOC | PUSH_SAFE |
| 06692c9 | 09-30 | docs(governance): materialize A1=B + A2 approval | 4 | GOVERNANCE | PUSH_SAFE |
| 1c2b07b | 09-29 | feat(research): close canonical research admission binding | 7 | FORMAL | PUSH_SAFE |
| da74a1f | 09-29 | test(qualification): downstream compatibility | 1 | FIX(test) | PUSH_SAFE |
| 513d738 | 09-29 | feat(qualification): canonical event qualification producer | 2 | FORMAL | PUSH_SAFE |
| 599bb34 | 09-29 | feat(qualification): verdict aggregation | 2 | FORMAL | PUSH_SAFE |
| 660f12e | 09-29 | feat(qualification): event directional statistics | 3 | FORMAL | PUSH_SAFE |
| 0d1e13c | 09-29 | feat(qualification): event qualification policy contract | 2 | GOVERNANCE | PUSH_SAFE |
| 8eb4399 | 09-29 | fix(qualification): allow NOT_APPLICABLE | 3 | FIX | PUSH_SAFE |
| 764aa5d | 09-29 | H03 v1 directional evidence + regime filter | 2 | FORMAL (superseded lineage) | PUSH_SAFE |
| 2973430 | 09-29 | H03 v1 run binding with futures replay provider | 2 | FORMAL (superseded lineage) | PUSH_SAFE |
| 757489f | 09-29 | H03 v1 SOL futures dataset materialized | 1 | FORMAL (superseded lineage) | PUSH_SAFE |
| 53eaf64 | 09-29 | Generic MA event crossover + directional measurement | 4 | FORMAL | PUSH_SAFE |
| 49c0181 | 09-29 | Economic evaluation boundary read-only predicate | 3 | FORMAL | PUSH_SAFE |
| 6ca794d | 09-29 | Evaluation identity + cross-run comparison | 2 | FORMAL | PUSH_SAFE |
| d96b45b | 09-29 | Evaluation/Evolution plane read-only audit | 1 | DOC | PUSH_SAFE |
| 903bbe9 | 09-29 | Research canonical end-to-end verification | 2 | FIX | PUSH_SAFE |
| 991bf20 | 09-29 | Research orchestration Certification implemented | 2 | FORMAL | PUSH_SAFE |
| 805370e | 09-29 | Research orchestration Claim Qualification | 2 | FORMAL | PUSH_SAFE |
| bae25ef | 09-29 | Slice C Measurement Evidence implemented | 5 | FORMAL | PUSH_SAFE |
| 6e0168a | 09-29 | Slice B Admission Run Binding implemented | 8 | FORMAL | PUSH_SAFE |
| 83b2a7b | 09-29 | Slice A Canonical Research Entry implemented | 5 | FORMAL | PUSH_SAFE |
| 783e8a6 | 09-28 | system-knowledge: research canonical orchestration plan | 1 | DOC | PUSH_SAFE |
| e9a5481 | 09-28 | system-knowledge: install operating protocol audit | 1 | DOC | PUSH_SAFE |
| 5d8b819 | 09-28 | system-knowledge: final delivery + README/AGENTS pointer | 2 | DOC | PUSH_SAFE |
| 43e14a7 | 09-28 | system-knowledge: governance, invariants, boundary | 5 | DOC | PUSH_SAFE |
| 48dc0e5 | 09-28 | system-knowledge: production and execution complete | 2 | DOC | PUSH_SAFE |
| 54245e4 | 09-28 | system-knowledge: research architecture complete | 6 | DOC | PUSH_SAFE |
| a030986 | 09-28 | system-knowledge: baseline structure | 2 | DOC | PUSH_SAFE |
| 6068a87 | 09-28 | docs(vs02c1): audit claim plane panel contract | 2 | DOC | PUSH_SAFE |
| b8edb20 | 09-28 | VS-02C: close claim-plane vertical slice | 1 | FIX | PUSH_SAFE |
| d56316f | 09-28 | VS-02C: wire real evidence into claim plane | 3 | FORMAL | PUSH_SAFE |
| e32c0ec | 09-28 | VS-02C: record claim-plane audit baseline | 1 | DOC | PUSH_SAFE |
| 9d9eea3 | 09-28 | feat(certification): canonical economic binding at entry | 7 | FORMAL | PUSH_SAFE |

```text
Evidence used for the classification (not the commit messages alone):
  * `git log --shortstat origin/master..HEAD` — every commit has a coherent,
    bounded diff (no dump-all commits, no binary blobs, no reverted-then-relanded
    noise);
  * the union of files touched by all 38 commits is 89 files: AGENTS.md,
    config/research/requirements.jsonl, docs/{governance,system-knowledge,
    system-reconstruction}, src/sigforge/{application,contracts,layer2_factor,
    layer7_evolution}, tests/certauth_helpers.py;
  * no risky path appears in ANY of the 38 commits: no `.env`, no `.codex/`,
    no `.vscode/`, no `data/`, no `secret*`, no `*.key`, no `*.pem`, no
    `scratch*`/`tmp*`;
  * secret-pattern scan over the FULL diff of the 38 commits
    (api_key / API_SECRET / private_key / BEGIN … PRIVATE KEY / password=)
    -> 0 matches => SECRET_RISK = NO;
  * no commit in the range touches a Frozen Zone path (§5);
  * the range does not contain merge commits or a divergent history.
=> no commit is classified WIP / EXPERIMENT / SCRATCH / DO_NOT_PUSH.
```

---

## 4. Push Recommendation

```text
Recommendation: SELECTED COMMITS = the 38 existing local-only commits (a single
                 fast-forward of master), and NOTHING from the working tree.
Overall decision: PUSH-CONDITIONAL

why conditional (governance, not git mechanics):
  the 38 commits themselves are clean, linear and secret-free (§3), but the
  project's AUTHORITY LAYER is not synchronized with HEAD (§7) and the newest
  H03 work is uncommitted (§6/§10). Pushing first would publish a HEAD whose
  canonical guidance still describes HEAD 6068a87.
NOT recommended: pushing anything from the working tree (18 modified tracked
  files — 12 of them user WIP — and 90 untracked entries). Those are not commits;
  committing them is a separate, governed action with its own scope.
No push was performed (forbidden by this audit).
```

---

## 5. Frozen Zone

```text
CURRENT DIFF      layer5_execution · core/config/binance_env.py · core/secrets ·
                  application/live_preflight.py · config/small_live · config/soak_demo
                  -> EMPTY  =  ZERO-DIFF
STAGED            (none)
HISTORICAL        `git log --oneline -- <frozen paths>` shows the frozen paths were
                  last changed by commits that belong to the ALREADY-PUBLISHED
                  history (f4710bf, 3e7fc96, 1e8bac2, 9838835 …), including three
                  explicitly authorized changes whose subjects carry the gate ids
                  9ba78c9 (C1-FZ-001), 99b1883 (C1-FZ-002), e84f518 (C1-FZ-003) —
                  these match the `exceptions` block of config/governance.yaml
                  (approved_id C1-FZ-001..003 with paths and approver recorded).
AUTHORIZATION     the three C1-FZ changes = AUTHORIZED (governance.yaml exceptions).
                  Older execution/risk commits predate the current frozen-path list
                  in this audit's evidence => UNKNOWN (not re-litigated here; they
                  are outside the 38 local-only commits and outside this push scope).
LOCAL-ONLY COMMITS touching the Frozen Zone: NONE.
```

---

## 6. Governance Inventory (key artefacts)

| File | Category | Authority | Current? |
|---|---|---|---|
| `docs/governance/2026-09-sigforge-development-constitution.md` · `…-sigforge-development-roadmap.md` · `…-ai-development-anti-drift-protocol.md` (plus `docs/architecture/constitution.md`) | CONSTITUTION / ROADMAP / ANTI_DRIFT | HUMAN_DECISION (adopted 2026-09-14) | CURRENT (frozen; the H03 work did not amend them) |
| `docs/governance/KNOWN-AMBIGUITIES.md` | GOVERNANCE register | GOVERNANCE | CURRENT for AMB-001..003; **AMB-004/AMB-005 added this session are UNCOMMITTED** |
| `docs/governance/FORBIDDEN-SHORTCUTS.md` | GOVERNANCE register | GOVERNANCE | CURRENT |
| `docs/governance/CHANGE-LEDGER.md` | GOVERNANCE ledger | GOVERNANCE | **CARRIES UNCOMMITTED ROWS (CHG-063/064/068/069)** + earlier rows; the H03 lock row is still pending |
| `docs/governance/2026-09-16-certification-authority-consolidation.md` | GOVERNANCE decision | HUMAN_DECISION | CURRENT (states 22 bps is the net-edge CI-low threshold, NOT a cost) |
| `docs/governance/2026-09-29-h03-v1-contract-freeze.md` | VERTICAL_SLICE contract freeze (status FROZEN) | GOVERNANCE | **UNTRACKED** (exists only in the working tree) — describes the H03 v1 SOL-futures EVENT contract |
| `docs/system-knowledge/**` (15 docs + README) | SYSTEM_KNOWLEDGE / architecture guidance | CANONICAL_CONSUMED-BY-PROTOCOL (`AGENTS.md` requires reading README first) | **STALE: every file is stamped HEAD `6068a87`** (a few at e9a5481/5d8b819/903bbe9) while HEAD is `35a784f` (32+ commits of A2/H03 work unreflected) |
| `docs/system-reconstruction/00-index … 21-…` | SYSTEM_RECONSTRUCTION / slice reports | RECONSTRUCTION | CURRENT for the H03 line, but **the newest slices (19/20/21) are UNTRACKED** |
| `AGENTS.md` | IMPLEMENTATION_GUIDE | PROJECT RULE | CURRENT (points future sessions at `docs/system-knowledge/README.md`) |
| `config/research/requirements.jsonl` (v1) and `config/research/requirements-h03-v2.jsonl` (v2, NEW) | CANONICAL_CONTRACT | CONTRACT | v1 tracked & unchanged; **v2 untracked** |
| `config/governance.yaml` | GOVERNANCE config (thresholds + frozen_paths + exceptions) | GOVERNANCE | CURRENT (22.0 / 50 / frozen_paths / C1-FZ-001..003) |

---

## 7. Guidance Drift

| # | Class | File / section | Current truth (HEAD) | Guidance says | Authority source | Action |
|---|---|---|---|---|---|---|
| D1 | **STALE** | `docs/system-knowledge/README.md` + all 15 `docs/system-knowledge/*.md` headers | HEAD `35a784f`; A2 directional claim, canonical admission binding and the whole H03 closed-candle/measurement line exist | `VERIFIED_AT_HEAD · HEAD 6068a87` (2026-09-28) | `AGENTS.md` makes this layer the mandatory first read | refresh the freshness stamps and the affected sections (P1, but the H03-facing parts are P0) |
| D2 | **STALE (specific)** | `docs/system-knowledge/RESEARCH-CANONICAL-ORCHESTRATION.md:55` | `build_entry_run` mints `ResearchDataAdmission` via `produce_admission` and binds it (`ENTRY_BINDING_MISSING` guard); the new run is `CANONICAL_BOUND` | "G1 Admission producer: **no code mints ResearchDataAdmission** (contract + validator only)" | code at HEAD + this audit | correct the statement (P0) |
| D3 | **MISSING** | whole `docs/system-knowledge/**` + `docs/governance/**` | closed-candle acquisition policy (H1-H8), `req-h03-direct-v2`, the acquisition manifest, the H03 statistical contract v2, the locked MBB inference artifacts, run `b50a4cbc…` | zero mentions of "closed candle" / "closed-candle" / `req-h03-direct-v2` / v2 contract in the authority layer | this audit's grep | add the H03 current-state block (P0) |
| D4 | **MISSING / UNCOMMITTED** | `docs/governance/2026-09-29-h03-v1-contract-freeze.md` | an H03 v1 contract freeze exists with status FROZEN, but it is **untracked** and describes SOLUSDT futures 1h EVENT/horizon 9 | not part of any commit; not referenced by the knowledge layer | `git status` | decide: commit it as governance history, or supersede it explicitly (P0) |
| D5 | **CONFLICTING (naming)** | commit subjects | the H03 statistical contract lock is labelled "VS-02C" (`35a784f`), while `e32c0ec/d56316f/b8edb20` already used "VS-02C" for the claim-plane slice | two different slices share one slice label | `git log --grep=VS-02C` | disambiguate the slice naming in guidance/ledger (P1) |
| D6 | **AMBIGUOUS / INCOMPLETE** | `docs/system-knowledge/13-evidence-and-claim.md` (Claim Plane section) | the claim plane today includes the **A2 DIRECTIONAL_RETURN** claim type and the canonical admission binding (both post-6068a87) | describes the IC claim plane lifecycle only | code at HEAD (directional_claim.py, claim_evidence.py) | extend the claim-plane section with the directional type + admission (P0, because the next slice IS the claim plane) |
| D7 | **UNRESOLVED (recorded, not drift)** | H03 follow-ups | LONG/SHORT share one MBB seed (no direction axis); Holm p-value basis undefined; entry/exit semantics are not contract fields; inference consumer wiring absent | partially recorded in the untracked slice reports; absent from the authority layer | slice reports 19/20/21 | carry them into the knowledge layer as explicit OPEN ISSUES (P1) |
| D8 | **DUPLICATED (by design, must be flagged)** | H03 statistical contract v1 vs v2 | v1 is IMMUTABLE (50ce0726… chain), v2 is ACTIVE for run b50a4cbc… | no guidance distinguishes them | slice report 21 | state the v1/v2 split and which run each describes (P0) |
| D9 | **NO CONFLICT FOUND** | threshold semantics | 22 bps = net-edge CI-low threshold (not a cost); 17 bps = CONSERVATIVE_MODEL cost | guidance already says exactly that (`2026-09-16-certification-authority-consolidation.md:163`) | — | none |
| D10 | **NO CONFLICT FOUND (conditional)** | AlphaEvidence CI vs MBB CI | the AlphaEvidence envelope carries the legacy normal-approximation CI; the LOCKED H03 interval is the MBB percentile CI bound to v2 | no guidance file conflates them (the conflation risk exists only inside the new untracked reports, which state the distinction) | slice report 21 §6 | keep the distinction when syncing (P0) |

---

## 8. H03 Synchronization

```text
closed-candle        IMPLEMENTED (code) · guidance MISSING
ResearchRun          b50a4cbc… CANONICAL_BOUND (real) · guidance MISSING; old run
                     50ce0726… still LEGACY_UNBOUND and unchanged
Evidence             REAL AlphaEvidence (gross 105.741 / net 88.741, n 14) · untracked
EvidenceIdentity     bc69f60d… (real) · untracked
contract v1          IMMUTABLE, fingerprint 366c93e4…, file sha 602447e9… · guidance
                     does not yet distinguish v1 from v2
contract v2          c3dbf40d… (h03-statistical-contract-v2) bound to b50a4cbc… /
                     the new dataset_ref / bc69f60d… · untracked
MBB                  L=3 · R=5000 · PERCENTILE central 95%, LONG net 88.741182 CI
                     [15.484059, 166.233235], SHORT net -7.250895 CI [-30.977157,
                     33.922550] · untracked
Claim                NOT RUN (unchanged): the claim plane code exists and is
                     committed, and the directional claim type is committed, but no
                     claim was evaluated on the new evidence
Qualification        NOT RUN
```

```text
The H03 current state lives ONLY in three untracked slice reports
(19-h03-closed-candle-admission, 20-h03-closed-candle-acquisition,
21-h03-real-measurement-locked-inference). Until they are committed, a fresh clone
or another worktree cannot see them — and `AGENTS.md` points future sessions at the
(stale) knowledge layer instead.
```

---

## 9. Minimal Synchronization Plan

```text
P0 — must happen before VS-02C (Research Evidence → Claim → Qualification)
  P0-1  commit the H03 closed-candle/admission/measurement work (modules, config,
        tests) TOGETHER WITH its slice reports 19/20/21, so the claim-plane slice
        builds on a pinned state. Scope: the 6 modified tracked files owned by the
        H03 slices + their untracked new files; explicitly EXCLUDE the 12 user-WIP
        files and the unrelated untracked material.
  P0-2  add the H03 current-state block to the authority layer (knowledge layer
        §13 evidence/claim + a short H03 status section): closed-candle policy,
        req-h03-direct-v2, v1 immutable / v2 active, run b50a4cbc…, evidence
        bc69f60d…, MBB results, and the AlphaEvidence-CI ≠ MBB-CI distinction.
  P0-3  correct the stale admission statement (D2) so the knowledge layer matches
        `build_entry_run`'s real behaviour.
  P0-4  decide the fate of the untracked `2026-09-29-h03-v1-contract-freeze.md`
        (commit as history with an explicit superseded note, or supersede it in a
        new governance record) — do not delete it.
  P0-5  record the H03 Change Ledger rows (contract lock + closed-candle +
        measurement) that were deliberately deferred while the ledger carried
        unrelated uncommitted rows.

P1 — should happen soon after
  P1-1  refresh the system-knowledge freshness stamps (README + 15 docs) to the
        post-H03 HEAD and re-verify only the sections the A2/H03 work changed.
  P1-2  disambiguate the VS-02C label collision (D5) in guidance/ledger naming.
  P1-3  list the H03 follow-ups as explicit OPEN ISSUES (D7): seed direction axis,
        Holm p-value basis, entry/exit as contract fields, inference consumer
        wiring.
  P1-4  extend the claim-plane guidance with the A2 DIRECTIONAL_RETURN type and the
        canonical admission binding (D6).

P2 — optional cleanup
  P2-1  consolidate the many `docs/system-reconstruction/*` slice directories into
        an index that states which slice is authoritative for which contract.
  P2-2  normalise the older non-conventional commit subjects (e.g. the "H03 v1 …",
        "Slice A/B/C …", "VS-02C: …" commits) via documentation rather than
        history rewriting (rewriting published or local history is out of scope).
  P2-3  decide whether the superseded scratch run roots under
        `data/foundation_runs/` (vs02c-h03-closed-candle, vs02c-h03-measurement)
        should be removed out-of-band by the operator (deletion is blocked here).
```

```text
Safety rules for every future sync action (from the audit order):
  do not rewrite historical evidence · do not change contract semantics ·
  do not change governance decisions · do not touch the Frozen Zone ·
  do not create new identities · do not delete audit history.
```

---

## 10. VS-02C Readiness

```text
READINESS: BLOCKED

Real blockers (all governance/synchronization, none technical):
  1. the H03 closed-candle acquisition, admission, measurement, contract v2 and
     locked inference work exists ONLY in the working tree (6 modified tracked
     files + untracked modules/tests/config), so a VS-02C slice would build on an
     unpinned, unpushed state;
  2. the authority layer (docs/system-knowledge, mandated first-read by AGENTS.md)
     is stamped HEAD 6068a87 and contains a statement that is now false (no
     admission producer) and no mention of the closed-candle policy, req-h03-direct-v2
     or the v1/v2 contract split;
  3. the H03 v1 contract-freeze governance document is untracked, so the governance
     record of H03 is split between git and the local disk.

NOT blockers (verified):
  * Git mechanics: master is a clean fast-forward (ahead 38 / behind 0, no divergence);
  * Frozen Zone: ZERO-DIFF;
  * secrets: 0 findings across the 38 local-only commits;
  * user WIP: intact and untouched;
  * Claim Plane code: implemented and committed (IC claim plane + A2 directional type);
  * real evidence exists for the new canonical run (AlphaEvidence + EvidenceIdentity).
```

---

## 11. Final Verdict

```text
GIT + GOVERNANCE SYNC AUDIT = BLOCKED

Meaning of this verdict: the audit itself is complete — git state, push scope,
working tree, Frozen Zone, governance authority, guidance drift and the minimal
synchronization plan are all established (§1-§9). The verdict is BLOCKED because an
unresolved blocker prevents the next slice: the current H03 work is uncommitted and
the authority layer still describes an older HEAD.

PASS would require: no unresolved blocker preventing the next slice (§37). That is
not yet the case.

No code was changed, no existing document was modified, nothing was committed and
nothing was pushed. This audit produced exactly one new file (this report).
```
