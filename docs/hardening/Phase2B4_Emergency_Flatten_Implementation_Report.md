# Phase 2B-4 Implementation Report — Emergency Flatten

| Field | Value |
|---|---|
| **Date** | 2026-07-25 |
| **Phase** | 2B-4 Emergency Flatten |
| **Status** | **COMPLETE** |
| **Depends** | 2B-1 · 2B-2 · 2B-3 |
| **Branch** | `develop/production-hardening` |

---

## Implementation Summary

### Flatten flow

```text
confirm=FLATTEN_POSITION
  → single-flight check (reject if state=REDUCING)
  → HALTED → REDUCING (+ lock)
  → fetch Venue Truth position (per symbol)
  → cancel open orders
  → create_entry_order(..., reduce_only=True)
  → reconcile venue size == 0
  → HALTED (never NORMAL)
```

### State changes

| Step | SafetyState |
|---|---|
| Start | HALTED (or pre-halt from NORMAL) |
| Campaign | **REDUCING** |
| End / fail | **HALTED** |
| Restart mid-REDUCING | **HALTED** (fail-closed; no auto Resume) |

### Files

| Path | Change |
|---|---|
| `safety/flatten.py` | **NEW** EmergencyFlatten engine |
| `cli/admin_flatten.py` | **NEW** CLI |
| `cli/admin.py` | `admin flatten` |
| `exchange/base.py` | `reduce_only` on `create_entry_order` |
| `exchange/fake.py` | reduce-only + fail hooks |
| `exchange/binance.py` | `params.reduceOnly` |
| `safety/store.py` | hydrate preserves interrupt lock semantics |
| `safety/__init__.py` | exports |
| `tests/test_emergency_flatten.py` | **NEW** |
| Report + Change_Log | docs |

### CLI

```text
sig-forge admin flatten --confirm=FLATTEN_POSITION --symbols=BTC/USDT --mode=testnet
```

---

## Tests

```text
tests/test_emergency_flatten.py + safety SM + kill
→ 41 passed
```

Covered: Normal flatten · No position · Cancel fail → HALTED · Truth fail · Single-flight · Confirm · Restart · Audit · Short reduce-only.

---

## Safety Review

| Question | Answer |
|---|---|
| 1. 完全基于 Venue Truth？ | **YES** — `fetch_position_size` only |
| 2. 禁止缓存仓位？ | **YES** — no OMS/local Position size |
| 3. 全部 reduce-only？ | **YES** — `reduce_only=True` / Binance `reduceOnly` |
| 4. 重复 Flatten 风险？ | **Mitigated** — reject while `state=REDUCING` |
| 5. 可能自动 Resume？ | **NO** — ends HALTED only |

---

## Final Decision

```text
Phase 2B-4 Emergency Flatten = COMPLETE
Next:
Start Phase 2B-5 Integration Hardening
```

### Blockers

**None.**
