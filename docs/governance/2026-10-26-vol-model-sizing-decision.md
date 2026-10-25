# HG-VOL-SIZING-1026 — HAR volatility forecast as the sizing volatility input (pre-approved, conditional)

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-26
> **Change Ledger:** CHG-2026-10-031
> **Status:** **APPROVED (conditional)** — owner decision, 2026-10-26: "批准" to "if it is a PASS, consider using the volatility forecast for position sizing", clarified by the owner's choice "预先批准，PASS 后自动生效".
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Depends on:** HG-VOL-PAPER-1026 (single prospective evaluation, paper promotion on PASS).

## Decision

The `volatility_pct` input of `layer4_decision.sizing.risk_based_size` (`risk_budget_v0`) becomes the HAR 24 h volatility forecast of `model_182d97fc78b49df8` **only when all of these hold**, checked at every sizing call:

1. the model's current stage for its manifest in `data/promotion/promotion_registry.db` is `paper` or later;
2. `data/models/volatility/har_rv/prospective_verdict.json` reads `PASS` for that manifest;
3. the symbol has frozen coefficients;
4. ≥ 721 closed 1h bars exist (the analysed snapshot's own 1h bars, else the local v2 store) and the newest is ≤ 3 h old.

Otherwise the previous 20-bar close-dispersion estimate is used unchanged. Every sizing rationale records `volatility_source` and, on fallback, `har_unavailable_reason`.

## Unchanged

The sizing formula, risk budget, caps, stop, confidence and edge tilt; the frozen RiskGuard / PortfolioEngine path (the only hard sizing truth); D7 / C06–C08 / HITL; any live order still needs the existing human approvals. Until the condition holds (earliest 2026-11-24) behaviour is identical to today; a FAIL verdict keeps it identical permanently.
