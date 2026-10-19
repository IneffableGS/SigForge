# UI Batch Improvements Plan — 2026-10-20

> Status: APPROVED by user (8-item feedback batch). Mode: IMPLEMENT (bounded UI changes).
> Scope guard: frontend only; no backend contract changes; no Frozen Zone paths.

## Items & Disposition

| # | Request | Disposition |
|---|---|---|
| 1 | Universe Scanner: page "X / Y" with X editable | IMPLEMENT — number input clamped 1..totalPages |
| 2 | Leverage ↔ volatilityPercentile explanation; can it be 50x/100x? | ANSWER ONLY (see implementation doc) |
| 3 | "Formulate TradeIntent" toast 700ms → 1500ms | BLOCKED-LOOKUP — no 700ms timer exists in code; need user pointer |
| 4 | HOLD vs HITL TARGET(BUY/SELL) inconsistency | ANSWER ONLY |
| 5 | Alert center custom number input can't be deleted at 1 digit | IMPLEMENT — SMTP port input: allow empty while typing, clamp >0 int, default 587 on blur |
| 6 | What is Models & Compute Engine; can TimesFM/Jev be added? | ANSWER ONLY |
| 7 | Unrealized PnL / Tier 6 / Open Positions placement | ANSWER ONLY (Tier 6 deletion = HUMAN-DECISION, not executed) |
| 8 | Adjustable MACD below candlestick; adjustable RSI | IMPLEMENT — MACD sub-panel (12/26/9 editable, toggle) + RSI period editable 2..50 |

## Acceptance Criteria

- `tsc --noEmit` clean; `vite build` succeeds.
- No fabricated data: scanner/pagination show only real backend values.
- Frozen Zone paths zero-diff.

## Files Touched

- `frontend/src/components/UniverseScannerView.tsx` (#1)
- `frontend/src/components/SettingsChannelCenter.tsx` (#5)
- `frontend/src/components/CandleChart.tsx`, `frontend/src/utils/math.ts` (#8)
- `docs/implementation/2026-10-20-ui-batch-improvements.md` (record + answers)
