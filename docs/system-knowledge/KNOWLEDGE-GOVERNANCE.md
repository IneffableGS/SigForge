# Knowledge Governance (incl. Code Intelligence Assessment 0A)

> VERIFIED_AT_HEAD · HEAD `5d8b819` · 2026-09-28 · Assessment: READ-ONLY, zero writes outside this file.

## Code Intelligence

Current capability: Available (local CodeGraph CLI + rg + git + pytest)

Graph capabilities (verified live this session):
forward call graph YES (`callees`) · reverse call graph YES (`callers`) ·
symbol references YES (`query`) · module dependency YES (index) ·
producer → consumer YES · path reachability PARTIAL (`explore`, static only) ·
boundary crossing INDIRECT (graph + source + tests combined) ·
interface implementation PARTIAL · runtime call graph NO.

Validated queries (all read-only, results match Knowledge Base):
A ResearchRun producer → test-only callers (ORPHAN pattern = IMPLEMENTED ≠ WIRED, confirms 40).
B AlphaEvidence → production_evidence provider → Qualification (matches 13).
C evaluate_claim → callers: scripts/phase11 + CLI + tests (single producer, no competitor).
D build_qualification_result → callers incl. research_evidence_qualification.py:72
  (second feeder; both delegate to the same producer = same owner, NOT drift — recorded).
E StrategyDecision producer → adapter → admission chain (C06/C07/C08) → OMS (impact: 90 symbols; matches 21).
F OMS execute_intent → caller display test-skewed; pipeline self-call
  (pipeline.py:492,1085) known from grep, NOT surfaced by graph.

Known limitations:
graph supplements, never replaces source (0A.3); caller lists rank tests first;
self/dynamic calls may be missed (verify bypass questions with grep);
no MCP binding in this environment (CLI only); no runtime/governance truth.

Recommended integration (0A.5): Knowledge (should-be) → Graph (how-connected)
→ Source/Tests/Git (is-it-true). Standard flow recorded in AGENTS.md pointer.

External MCP: NOT REQUIRED. Reason: local CLI covers AST + references +
callers/callees + impact; offline, Git-aware, Windows-clean, no source egress.
Re-evaluate only if cross-language or dynamic-dispatch analysis becomes necessary.

Decision: reuse local CodeGraph CLI; no new tooling; no architecture judgments
from graph edges alone (0A.9).

## Drift Detection Rules (0A.6, active)

- Competing producer (two owners for one X) → HIGH-RISK DRIFT.
- Bypass (A → OMS skipping the admission chain) → HIGH-RISK DRIFT.
- Orphan producer (production capability, zero production callers) → IMPLEMENTED ≠ WIRED.
- Research-only artifact (210/Claim gate) entering execution path → HIGH-RISK BOUNDARY DRIFT.
- Spot-checks this session: no bypass (matches 41); feeders share one owner (no drift);
  orphans as previously mapped (no change).

## Knowledge Freshness Protocol (§26)

Per-doc header (Status / HEAD / date / source / scope / gaps).
States: VERIFIED_AT_HEAD / STALE / PARTIAL / UNKNOWN.
Update rule: architecture change → update doc + re-verify + milestone commit.

