# HG-VOL-PAPER-1026 — Prospective evaluation and paper promotion of the HAR volatility model

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-26
> **Change Ledger:** CHG-2026-10-030
> **Status:** **APPROVED** — owner decision, 2026-10-26, verbatim: “允许运行前瞻检验，并按结果推进到 paper 一级”.
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Model:** `model_182d97fc78b49df8`, manifest `43b5a55c8a040f07fcbdfe5d1d8d3506917e2f2cf795344ccaaa02b647c05d61` (coefficients frozen at 2026-10-25T15:00Z; research and backtest receipts in `data/promotion/promotion_registry.db`, CHG-2026-10-029).

## Decision

1. The prospective out-of-sample check runs automatically (task `SigForge-Vol-Paper-Advance`, daily 10:30 local from 2026-11-24 until 2027-02-28) via `scripts/research/vol_model_qualify.py advance`.
2. It is evaluated **once**: the first run with ≥ 30 post-cutoff days per symbol records the final verdict in `data/models/volatility/har_rv/prospective_verdict.json`; every later run returns that verdict unchanged. A FAIL cannot be re-tested into a PASS.
3. Rule (fixed before any prospective data existed): PASS if the frozen coefficients beat the trailing-24h baseline on MSE of log realized variance for at least two thirds of the symbols.
4. PASS → paper-stage evidence (the backtest disclosure frozen at fit time + `oos_ic`) and promotion to `paper` through the canonical gate (`promote`, fail-closed). FAIL → no promotion.

## Out of scope (unchanged)

Using the forecast for position sizing or any decision (separate owner decision); stages beyond `paper`; protected thresholds; trading.
