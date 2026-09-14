# Known Ambiguities Register

> **Type:** Register of unresolved governance / contract ambiguities
> **Date (UTC):** 2026-09-14
> **Status:** ACTIVE

Rule: an ambiguity is never resolved silently by an agent. On discovery:

~~~text
REGISTER -> STOP -> REQUEST HUMAN DECISION
~~~

## AMB-001 — OOS window vs sample-count semantics

| Field | Content |
|---|---|
| Status | **OPEN — Governance Blocker** |
| Discovered | 2026-09-14 (research unit admission audit session) |
| Statement | Three frozen rules cannot all hold under the current implementation: (a) OOS windows are 35 calendar days (`alpha/oos_split.py`, `OOS_WINDOW_DAYS = 35`); (b) each complete window must contain `>= 200` samples (`alpha/claim_policy.py`, `sample_n_min = 200`, and `validation_runner.min_oos_samples = 200`); (c) IC points are produced with `bucket_width="1d"` only (`alpha/measure.py`). At most one IC point per calendar day exists, so a 35-day window cannot contain 200 daily IC points unless `sample_counts` aggregates multi-day runs into one window. |
| Why unresolved | Deciding which rule is authoritative changes research semantics; guessing would silently redefine a frozen contract. |
| Forbidden resolutions | changing 35 / 200 / 3; creating a second OOS policy; reinterpreting `sample_n` without a decision; using a Research Unit to bypass the claim plane |
| Consequence while open | no new Claim Qualification may be declared complete; no Candidate or Certification may be declared passed; `REAL_TRADING_ELIGIBLE` must remain `false` |
| Owner | Human Gate |
| Required decision | which of window-length or sample-count is authoritative, and how multi-day runs are counted |
| Evidence | `src/sigforge/layer7_evolution/alpha/oos_split.py`; `alpha/claim_policy.py`; `alpha/measure.py`; `alpha/validation_runner.py` |

## AMB-002 — No runtime enforcement of CLOSED research lines

| Field | Content |
|---|---|
| Status | **OPEN — governance gap (mitigated by artifact rule)** |
| Statement | `1H RULE-BASED ALPHA LINE = CLOSED` exists only as a document-level decision record (`docs/research/2026-09-08-1h-rule-based-alpha-line-closure.md`). No governance check, registry or runtime path enforces it. |
| Mitigation | Research Unit Admission Contract v1 rules R1–R5 require an explicit Human classification for any unit sharing the hypothesis/factor/logic triple with a CLOSED line. Enforcement is therefore procedural, not automatic. |
| Consequence while open | a future unit could be admitted without machine detection of overlap; the mitigation depends on the classification step being performed and recorded. |
| Owner | Human Gate (Phase 2 may propose a governance check — see H8) |
| Evidence | `config/governance.yaml` (`checks_enabled` contains no research-line check); repository-wide search for a research-unit registry returns no implementation |

## AMB-003 — TradeIntent carries no timeframe

| Field | Content |
|---|---|
| Status | **OPEN — future architecture item (H9)** |
| Statement | `TradeIntent` has no `timeframe` field (`src/sigforge/contracts/intent.py`). Timeframe information lives in `strategy_source` / decision provenance / the analysis report only, so cross-timeframe attribution in replay and audit is ambiguous. |
| Severity | MEDIUM (no functional blocker for research; would rise if exit/sizing logic became timeframe-dependent) |
| Forbidden resolution in this phase | modifying `TradeIntent` / Policy / OMS / Layer 5 / execution spine |
| Owner | Human Gate (future architecture item) |
| Evidence | `src/sigforge/contracts/intent.py`; `src/sigforge/layer4_decision/reports/schema.py`; `docs/governance/2026-09-research-unit-admission-contract-v1.md` §14 |
