# Phase 3D Verification Report — Exposure / Margin Rules

| Field | Value |
|---|---|
| **Date** | 2026-07-27 |
| **Phase** | 3D — Exposure / Margin / Position-count rules |
| **Status** | **COMPLETE** |
| **Design** | RCAS §4.3 (Rules v1) |
| **Lab suite** | 8 exposure checks + 7 regression checks pass (Py3.12 direct load) |
| **Verdict** | **PASS** |

---

## Delivered

| Rule | Verdict/effect | Location |
|---|---|---|
| `EXPOSURE_NOTIONAL` (hard cap) | HALT (account) if total notional > `max_notional_hard_cap_usdt` | `risk/risk_rules.py` |
| `EXPOSURE_NOTIONAL` (leverage proxy) | deny-open if `notional/equity` > `max_leverage` | `risk/risk_rules.py` |
| `POSITION_COUNT` | deny-open if open symbols ≥ `max_open_positions` | `risk/risk_rules.py` |
| `POSITION_PCT` | deny-open if single-name notional/equity > `max_position_pct` | `risk/risk_rules.py` |
| Config | `max_notional_hard_cap_usdt: 5000` added | `config/sigforge_risk.yaml`, `config/soak_testnet` |

### Verdict/action separation

`RiskDecision.deny_open` (new, default False) distinguishes **position-level**
limit breaches that block opening new risk but must **not** trigger an
account-level Kill, from **account-level** HALT rules (DAILY_LOSS, MAX_DRAWDOWN,
degraded, EXPOSURE hard cap) that do request Safety Kill.

- `opens_blocked` = `verdict ∈ {HALT, EMERGENCY}` **or** `deny_open`.
- `actions.py` calls Safety **only** for HALT/EMERGENCY verdicts. deny-open rules
  never call Kill (Guard denies the open in-process).

### Precedence (evaluate_risk)

```text
degraded/untrusted HALT
  → DAILY_LOSS breach (HALT)
  → MAX_DRAWDOWN breach (HALT)
  → EXPOSURE hard cap (HALT)
  → EXPOSURE leverage proxy (deny-open)
  → POSITION_COUNT (deny-open)
  → POSITION_PCT (deny-open)
  → WARN zone (daily/dd approaching)
  → ALLOW
```

---

## Tests

| Suite | Count | Result |
|---|---|---|
| tests/test_risk_rules_exposure.py | 8 | ✅ PASS (direct load) |
| Regression (3C-2 base rules + actions) | 7 | ✅ PASS |

**Proof:** account HALT (daily loss) beats deny-open rules; hard cap → HALT;
leverage/count/pct → deny-open with `verdict != HALT`; base HALT rules still
trigger Kill via `actions.py`; WARN still permits opens.

---

## Known Gaps (explicit)

1. **True margin fields** — `margin_used/available_usdt` still None from 3B EquityEngine; MARGIN_SAFETY uses leverage proxy until venue margin fields wired (RCAS residual).
2. **Service wiring + persistence** — running these rules in `RiskStateService` + persisting `last_verdict`/`opens_blocked_by_risk` → Phase 3E.
3. **Testnet risk drills + P0-1 close** → Phase 3E.

```text
Phase 3D Exposure/Margin = COMPLETE
Next: Phase 3E — Integration + Testnet drills + P0-1 close
```
