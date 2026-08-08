# Safety Control Plane — Testnet Drill Evidence Pack

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-SAFETY-TESTNET-DRILL-2026-07 |
| **Phase** | 2B-5 Integration Hardening |
| **Date** | 2026-07-25 |
| **Mode** | Binance Testnet (no mainnet / no real capital) |
| **Branch** | `develop/production-hardening` |

---

## Lab suite (automated) — PASS

```text
pytest tests/test_phase2b5_safety_integration.py \
  tests/test_kill_switch.py tests/test_emergency_flatten.py \
  tests/test_trading_safety_gate.py tests/test_safety_state_machine.py -q
→ 65 passed (2026-07-25)
```

Live Testnet rows below are **Ops-executed**; archive outputs under `data/soak_testnet_v2/ops/safety_drill_YYYYMMDD/`.

---

## Drill Procedure

### Preconditions

- [ ] `config/soak_testnet` + Testnet API keys configured  
- [ ] Native backend (no Freqtrade bridge)  
- [ ] `admin native-recovery` → Truth Verified  
- [ ] `admin kill-status` → NORMAL (or document starting state)

### D1 — Kill

```text
sig-forge admin kill --confirm=KILL_HALT --reason=drill --data-dir=data/soak_testnet_v2
sig-forge admin kill-status --data-dir=data/soak_testnet_v2 --json
```

| Check | Expected | Result | Evidence path |
|---|---|---|---|
| State HALTED | yes | ☐ | |
| Open intent DENY | Gate / RiskGuard reject | ☐ | |
| CLOSE still possible | yes | ☐ | |

### D2 — Flatten

```text
sig-forge admin flatten --confirm=FLATTEN_POSITION --symbols=BTC/USDT \
  --mode=testnet --config-dir=config/soak_testnet --data-dir=data/soak_testnet_v2 --json
```

| Check | Expected | Result | Evidence path |
|---|---|---|---|
| Venue position → 0 | yes | ☐ | |
| End state HALTED | yes | ☐ | |
| Audit campaign recorded | kill_audit / flatten_audit | ☐ | |

### D3 — Restart

```text
# With HALTED persisted: restart process / rebuild app
sig-forge admin kill-status --data-dir=data/soak_testnet_v2 --json
```

| Check | Expected | Result | Evidence path |
|---|---|---|---|
| Remains HALTED | yes | ☐ | |
| No silent NORMAL | yes | ☐ | |

### D4 — Duplicate Flatten

```text
# While REDUCING (or simulate concurrent): second flatten must fail single-flight
```

| Check | Expected | Result | Evidence path |
|---|---|---|---|
| Second campaign rejected | FlattenInFlightError / CLI error | ☐ | |

### D5 — Reconcile / Resume

```text
sig-forge admin native-recovery --mode=testnet --config-dir=config/soak_testnet --data-dir=data/soak_testnet_v2
sig-forge admin resume --confirm=RESUME_TRADING --data-dir=data/soak_testnet_v2
```

| Check | Expected | Result | Evidence path |
|---|---|---|---|
| Resume without Truth | rejected | ☐ | |
| Resume after Truth OK | NORMAL | ☐ | |

---

## Sign-off

| Role | Name | Date | Sign |
|---|---|---|---|
| Ops | | | ☐ |
| Owner | | | ☐ |

**Lab gate:** PASS (automated).  
**Live Testnet pack:** complete when all D1–D5 checked and artifacts archived.
