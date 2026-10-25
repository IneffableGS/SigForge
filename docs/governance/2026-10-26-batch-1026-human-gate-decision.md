# HG-BATCH-1026 — OI-11 steps 2/4/5 and four engineering items

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-26
> **Change Ledger:** CHG-2026-10-032
> **Status:** **APPROVED** — owner decision, 2026-10-26, verbatim: “1、批准OI-11 第 2、4、5 步。 2、QQ邮箱：……你伴我配置。 3、批准4项“现在就能做的工程”。”, corrected by the owner: “我批准所有的“现在就能做的工程”，而非只有4项” — i.e. all five listed items: OI-31, OI-13, per-timeframe regime thresholds, OI-14 remainder, keyed source probes.
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Out of scope (unchanged):** Frozen Zone; protected thresholds (22/50/200/35/3) and `PRODUCTION_MIN_EDGE_BPS`; D7 / C06–C08 / HITL; real orders; promotion stages beyond what evidence allows.

| # | Item | Scope / boundary |
| --- | --- | --- |
| 1 | OI-11 step 2 — calibrate or abstain | Direction probabilities that are not better than climatology are reported as such (calibrated / base rate / abstain); no new threshold on trading. |
| 2 | OI-11 step 4 — new information | One preregistered hypothesis per new source, frozen before its evaluation window; prospective only. |
| 3 | OI-11 step 5 — ml-direction | Owner decision delegated: retire or replace based on the evidence on record. |
| 4 | OI-31 | Find and remove the remaining test that touches the repo's `data/sigforge_chroma`. |
| 5 | OI-13 | Remove reverse dependency edges; lower the approved import-cycle ceiling only to what is measured. |
| 6 | Regime thresholds per timeframe | Replay first; the canonical engine changes only if the replay supports it, as a new engine version (historical labels untouched). |
| 7 | OI-14 remainder + keyed source probes | Bounded exit wait; chromadb load evaluated against L6 semantics; keyed probes read credentials from the environment in memory only, never stored or logged. |

E-mail: the owner supplied the QQ Mail account and authorization code; they are stored only in the git-ignored `data/notifications/config.json` (SMTP login verified, nothing sent).
