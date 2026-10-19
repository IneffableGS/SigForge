# Sprint Sequencing — capability slices, not calendar commitments

> Sprint labels express engineering dependency ordering only. They are not estimates, fixed remaining Sprint count, approval, production-phase override, or commitment that blocked work will run. A milestone can be split if a separate reviewer can accept/reject a bounded capability independently.

## Sequence

| Sprint candidate | Candidate scope (primary assignment remains in DEV registry) | Entry / prerequisites | Exit / stop | Parallelism / status |
|---|---|---|---|---|
| `SP-00` — reproducibility & WIP boundary | `DEV-00, DEV-24` | `HD-01..05` for touched scope; capture current status; get maintainers/test/architecture owners for CI boundaries | isolate CI failure causes; decide dependency/fixture paths; retain failure assertions; no changes to frozen history | first recommended milestone; small deterministic CI repair can parallel with read-only decision work. `DEV-00` currently BLOCKED. |
| `SP-A1` — authorized offline Research vertical | `DEV-01..05` | `HD-06` approves a non-protected input, exact unit/requirement/source/window/output root; relevant clean verification environment | same input identity from admission through run, Evidence, Claim/Qualification; honest verdict and replayable artifacts | A critical path; requires research/data approval. Not H03 rerun. |
| `SP-B1` — isolated feedback identity/persistence verification | `DEV-17` primary plus `DEV-18` persistence slice (DEV-18 primary MS-07, supporting MS-06) | WIP owner approves exact untracked feedback files (`HD-01`); explicitly test-only synthetic fixtures in temporary storage; no Research/run or production DB | full-sample snapshot fingerprint and typed Finding/Intent round trip; duplicate/collision/rollback/concurrency tests; intent remains pending; no real-fill claim | **Independent of SP-A1**; once these own preconditions hold, B1 may run concurrently with A1 or without A1. It does not close G-20/G-12, release authorization, or scheduler gates. |
| `SP-A2` — Qualification to Authority | `DEV-06..08` | `SP-A1` produces exact eligible input; owner approves WIP/HEAD integration boundary | Candidate/package/Certification/Authority lineage and exact active grant verified | sequential with A1; no grant creation without human process. |
| `SP-A3` — StrategyContext and canonical orchestration | `DEV-09..11` (primary MS-03) | `SP-A2` output plus `HD-07..09`; `HD-18` is required for production handoff; exact sources/scope contract | isolated canonical producer/resolver/store integration and persisted ID read-back; exact-one authority; no unsafe writes. Production caller remains disabled until Phase H `G-19` and Phase I gates pass. DEV-11 paper/candidate persisted-ID convergence (Revision 2) is in this Sprint's delivery scope; convergence tests are exit evidence and remain NOT RUN until executed. | code preparation may precede later Phase F/G/H decisions; `SP-A3` does not claim production activation while those Gates are blocked. |
| `SP-A4` — safe execution chain / OMS simulation | `DEV-12..13` | persisted canonical Decision; effective D7 and C06/C07/C08 contracts; isolated simulation scope approved | policy/risk/HITL denial and positive simulation path plus recovery/idempotency; persisted ID contract; no venue call; D8 verdict must block before OMS; includes the DEV-12 D8 execution-admission wiring deliverable (Revision 2): predicate assembly from existing authorities and an auditable pre-OMS refusal point; wiring tests are exit evidence, not yet run | isolated simulation only; Phase I production execution requires prior G-04→G-17→G-18→G-19 and G-08 closure. |
| `SP-B2` — fill-backed economic evaluation | `DEV-14..16` plus `DEV-19` production linkage | `HD-10` verifier contract/G-20 and `HD-15` environment approval; `SP-A4` where actual execution path requires it | separately approved venue lifecycle reconciles to ExecutionTruth; authoritative fill source and full economics verified; evaluation owner identified; includes the DEV-16 authoritative fill-source verifier implementation and its independent tests (Revision 2) | **UNSCHEDULED** until human/source gates; synthetic B1 does not satisfy G-20 or real EconomicSample eligibility. |
| `SP-B3` — human review and authorized research dispatch | `DEV-20..21` | B1 durable pending records; B2 eligible Finding; `HD-12..14` | authenticated reviewer decision/release is append-only; explicit target resolution; only an approved canonical entry receives a released intent | **UNSCHEDULED**; user-approved policy remains manual per item; no automatic scheduler. |
| `SP-UI1` — read-only canonical status projection | `DEV-22` | stable status-owning stores and `HD-16` auth/data-scope approval | API/UI presents identity/source/status/reasons/UNKNOWN; tests cover access and errors; no action controls | conditional/parallel product track, not a production readiness substitute. |
| `SP-MODEL1` — candidate benchmark | `DEV-23` | `HD-17`, approved data and metric/time split from research baseline | reproducible model-vs-naive/current baseline report with license/privacy/cost; output stays research-only | **UNSCHEDULED**, not on A/B critical path; do not download/infer until separately approved. |

表格表示工作范围候选，不会重写 DEV 注册表中的主 Sprint。`SP-B2`、`SP-B3` 与 `SP-MODEL1` 下列出的节点目前仍为 primary `UNSCHEDULED`；只有对应 HD/source Gate 关闭并由注册表明确排期后才算已安排。

## Capability preparation partial order

```text
SP-00 → SP-A1 → SP-A2 → SP-A3 → SP-A4 → SP-B2 → SP-B3
HD-01 exact WIP scope + synthetic/temp-store isolation → SP-B1
SP-B1 is not downstream of SP-A1; its own prerequisites alone authorize its start.
SP-A1 + HD-16 → SP-UI1 (read-only, independent of trade authorization)
SP-A1 + HD-17 → SP-MODEL1 (research-only, separately approved)
```

## Adopted production activation order (not a sprint reshuffle)

```text
Phase E / G-04 → Phase F / G-17 → Phase G / G-18 → Phase H / G-19
→ Phase I / G-07 canonical StrategyDecision → G-08 TradeIntent execution admission
```

This is the adopted order in `docs/governance/2026-09-sigforge-development-roadmap.md`; bounded search found no formal superseding decision. Engineering and isolated test preparation may precede these gates, but a production caller cannot. G-17 is currently blocked because the Phase-F execution path is not shown to satisfy the current document-41 canonical Decision/D8 preconditions before Phase H/I. Do not infer a manual pilot exception, reorder phases, or treat historical manual round-trip as strategy qualification. TCA is execution-cost evidence, not alpha P&L.

## Seven unscheduled primary development nodes

`DEV-14`, `DEV-15`, `DEV-16`, `DEV-19`, `DEV-20`, `DEV-21`, `DEV-23` have no executable primary Sprint until their human authorization/source/mapping conditions close. These are mainline-critical, not optional: DEV-16 additionally carries the unscheduled G-20 verifier implementation deliverable (Revision 2), whose absence keeps G-20/G-12 blocked. DEV-19 remains primary in MS-06 / SP-B2 and supports MS-07; DEV-18 remains primary in MS-07 / SP-B1 and supports MS-06. Supporting membership does not increase the unique development-node or unscheduled-node count. `SP-UI1` is conditional, not counted as unscheduled because it has a scoped candidate bucket; it cannot proceed past DTO/access design without `HD-16`.

## First recommended milestone

Start at `MS-00 / SP-00`: assign WIP scope for the files to be touched; split CI causes instead of treating 89 failed test nodes as 89 root causes; confirm test fixture/network boundary and dependency policy; locate the Governance violation owner; keep P5 fail-closed unless a new day-0 is approved. Only the relevant CI/test/architecture owners can close those choices. Do not run tests whose behavior may contact external data/venue until their scope is reviewed.

## Sprint exit discipline

For each sprint, record exact HEAD, path-specific baseline, node IDs accepted, raw command/results, caller/contract impact, evidence level, Frozen Zone status and remaining decisions. A sprint exits `PARTIAL` if only source/tests exist; `COMPLETE_VERIFIED` requires all acceptance criteria in its node registry and gate. No sprint result authorizes the next human gate automatically.
