# HG-OPEN-1025 — Open issues: owner approval of the proposed fixes

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-25
> **Change Ledger:** CHG-2026-10-020
> **Status:** **APPROVED** — owner decision, 2026-10-25, verbatim: “docs/refactor/OPEN-ISSUES.md 里的未解决问题都可按你的方案进行修复、开发。授予你最高权限。” (together with “批准实验方案A.ARM64 环境中锁定旧版本”)
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Source:** `docs/refactor/OPEN-ISSUES.md` as of merge commit `f687004` (PR #15).
> **Out of scope (unchanged):** Frozen Zone paths; protected thresholds (22/50/200/35/3) and `PRODUCTION_MIN_EDGE_BPS`; D7 / C06–C08 / HITL; P5 continuity chain; `EXPERIMENT0_REAL_EXECUTION_ENABLED`; any real order; raising any model's promotion stage.

## Approved plans

| Issue | Approved plan | Still needs its own decision |
| --- | --- | --- |
| OI-26 | Factor hypotheses get a factor-portfolio return series for the risk gate (long top / short bottom quantile by factor value, net of a stated cost), introduced as a new evidence version; existing evidence is not recomputed. | — |
| OI-02 / OI-28 | Wire annualized metrics into the validation runner after OI-26; replay to inform thresholds. | The annualized threshold values (protected gate: Human Gate + CHANGE-LEDGER). |
| OI-27 | Evaluate the LLM components (debate, scenario, news LLM, CIO narrative) on the same historical points with each switched on/off. | Moving a component in or out of a profile after the evaluation. |
| OI-29 | Make CI green: tests needing git-ignored local data skip explicitly when it is absent; tests needing `api.binance.com` are marked as network tests; the OpenAPI export resolves paths from the repository root. | — |
| OI-09 | Assess folding `paper_exec` / `production_simulation` into the quote paper account; implement only where behaviour is equivalent. | — |
| OI-20 | Shared read-only fixtures for heavy integration tests. | — |
| OI-25 | Rewrite the corrupted config comments from their surrounding meaning (no mechanical decode). | — |
| OI-24 | Experiment A: ARM64 environment with `ccxt==4.5.64` / `cryptography==46.0.3` pinned in that environment only; research and computation only, never the order path. | Switching the main environment. |
| OI-06, OI-12, OI-07, OI-23, OI-17 (rest) | Continue as recorded (wait for data / observe / migrate v1 consumers at their next evidence version). | — |
