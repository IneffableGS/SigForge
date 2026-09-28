# Knowledge Operating Protocol — Installation Audit

> VERIFIED_AT_HEAD · HEAD `5d8b819` · 2026-09-28 · READ-ONLY audit (this doc + freshness bumps only).

## 1. Protocol

Knowledge (should-be) → CodeGraph (how-connected) → Source/Tests/Git/Runtime (is-it-true).
Session start: AGENTS.md → README + 00/01/32/40/41 → task layer doc → HEAD/frozen check
→ graph verify → source/test verify → then design. Milestone commits, push = NO.

## 2. Current State

- AGENTS.md pointer: PRESENT (system-knowledge first-class).
- Knowledge: 17 files, complete (00/01/10-15/20-21/30-32/40-41/README/GOVERNANCE).
- Graph: available, fresh (2192 files / 105k edges, sqlite local, offline).
- HEAD: 5d8b819; knowledge headers bumped 6068a87 → 5d8b819 (5 intermediate commits
  knowledge-only, zero src changes — substance was current, headers were stale).

## 3. Audit Results (§21, 20 checks)

1 pointer YES · 2 complete YES · 3 governance doc YES · 4 CLI available YES ·
5 fresh YES · 6 HEAD match after bump YES · 7 no stale substance YES ·
8-11 no contradictions (source/graph/tests/git) YES · 12-17 no drift
(competing/bypass/orphan-new/legacy/synthetic) YES · 18 frozen ZERO-DIFF YES ·
19 eligibility FALSE YES · 20 zero real orders YES (no data/canonical, no order rows).

## 4. Evidence

- Competing: form_candidate src callers = definition + foundation_assembly only.
- Bypass: `.oms.execute_*` callers = pipeline.py:492,1085 only.
- 210: 7 research-side files; layer5 + strategy_engine zero hits (re-verified).
- Eligibility: `evaluate_production_execution_eligibility(None).eligible = False`.

## 5. CodeGraph Verification

query/callers/callees/impact PASS (spot: build_qualification_result, form_candidate,
execute_intent); explore PASS (prior slices). Limits apply (test-ranked lists,
self-call gaps, no runtime truth) — recorded in KNOWLEDGE-GOVERNANCE.md.

## 6. Contradictions

None. One corrected drift from prior cycle ("210 天" phrasing) already fixed in VS-02C.1.

## 7. Drift Findings

None new. Known mapped states stand (orphans = left-half wiring gaps; feeders share owners).

## 8. Freshness

All docs VERIFIED_AT_HEAD 5d8b819 after this audit. Rule: src-arch change →
update doc + re-verify + milestone commit.

## 9. Required Future Workflow

Per AGENTS.md pointer + README protocol (§16 of task). No new human gate needed.

## 10. Remaining Unknowns

Evaluation/Evolution plane (BLACK, pre-existing). No new unknowns.

