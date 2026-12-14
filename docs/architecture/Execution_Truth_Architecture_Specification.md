# Execution Truth Architecture Specification — SigForge Phase 1A

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-ETAS-2026-07 |
| **Phase** | 1A — Execution Truth Plane Design Review |
| **Status** | **DESIGN FROZEN** |
| **Freeze Date** | 2026-07-25 |
| **Baseline** | `v0.1.0-audit-baseline` |
| **Parent** | [`Production_Architecture_Specification.md`](./Production_Architecture_Specification.md) (**FROZEN**) |
| **Roadmap** | Phase 1 Execution Truth Plane |
| **Freeze Review** | [`../history/hardening-2026-07-summary.md`](../history/hardening-2026-07-summary.md)（原 2026-07 评审稿见 tag `pre-refactor-baseline`） |
| **Code changes** | **None** in Phase 1A |

---

## 0. Design Verdict

### Philosophy (FROZEN from PAS; refined here)

```text
Venue Is Truth
    ↓
Fill Is Truth          (venue trade / fill records)
    ↓
Position Is Derived    (projection from confirmed fills)
    ↓
OMS Is Ledger          (local durable projection + order lifecycle book)
    ↓
Risk / Safety consume Truth — they do not invent it
```

### Explicit prohibitions

| Forbidden claim | Why |
|---|---|
| Local cache is truth | Restart / race / bug drift |
| OMS state is truth | OMS is **ledger**, must reconcile to Venue |
| Strategy / Intent state is truth | Cognitive output ≠ execution fact |
| Adapter accept = fill | Accepted ≠ Filled |
| Invent fills to force position match | Contaminates Fill Truth |

### Current codebase gap (as-of baseline; design target)

Existing Native path already has partial Truth building blocks (`FillRecovery`, `PositionSync`, `OMS.record_fill`, `fill_immutable_v0`, `recompute_position`), but:

- Truth is **flag-gated**, not a productized Plane contract  
- OMS docstring still says “sole truth” — **must be reframed** to Ledger under Venue authority  
- No first-class **Reconciliation Report** product contract  
- Recovery / Truth Verified → Trading Enabled is ops-CLI heavy, not a single Plane state machine  
- `INSERT OR REPLACE` path exists when immutability off — Phase 1 must make immutable fills the Live/Testnet contract  

---

# 1. Fill Truth Model

## 1.1 What is Fill Truth?

**Fill Truth** = a durable, idempotent record of a venue-confirmed trade execution, keyed by a stable venue-derived identity (or a recovery key that embeds venue trade id).

Not Fill Truth:

- Order submit ACK  
- Adapter/HTTP 200  
- Intent approval  
- Strategy “assumed fill”  
- Locally invented adjustment rows (except explicitly typed, audited **non-fill adjustments** — Phase 1 default: **disallow**)

## 1.2 Lifecycle

```text
Order Submitted          (local OMS order row; not a fill)
        ↓
Venue Accepted           (exchange_order_id bound; status ACK/SUBMITTED)
        ↓
Venue Filled             (venue trade/fill event exists — PARTIAL or FULL)
        ↓
Fill Confirmed           (system has retrieved/verified venue fill payload)
        ↓
Fill Persisted           (execution_fills row written via OMS.record_fill only)
        ↓
Position Updated         (recompute_position from fills — derived)
```

## 1.3 Design answers

| Question | Decision |
|---|---|
| **唯一真相来源** | **Venue fill/trade records** (Binance user trades / order fills). Local OMS stores a **projection ledger**, never invents fills. |
| **何时允许更新本地状态** | **Fills:** only after Venue fill/trade Confirmed, via `OMS.record_fill` only. **Order status:** may advance from venue order query. **Positions:** only via `recompute_position` from fills — **never** from order.filled alone and **never** from wallet balance. |
| **是否必须幂等** | **YES.** Same `fill_id` → idempotent no-op. Immutable contract **MUST be ON** for testnet/live (Phase 1 Complete gate). |
| **是否允许修改** | **NO** for fill economic fields (qty, price, side, symbol, fill_id). Corrections = compensating process + audit, not in-place mutate. |
| **是否允许人工合成 Fill** | **NO** on testnet/live trading path. No synthetic/adjustment fills to force rematch. |
| **是否必须持久化** | **YES** before Position Updated is trusted for trading decisions. |
| **如何保证一致性** | (1) immutable + unique fill_id (2) single writer path `OMS.record_fill` (3) position = f(fills) (4) Venue Position Sync verifies projection (5) mismatch → fail-closed |
| **OMS 更新路径** | Position/fill ledger updates for truth **only** through `OMS.record_fill` (+ `recompute_position`). Bypass writers on testnet/live = HALT. |

## 1.4 Fill identity contract

Preferred `fill_id` sources (priority):

1. Venue `trade_id` / `fill_id` (stable)  
2. Recovery key: `recovery:{oms_order_id}:{venue_trade_id}`  
3. **Forbidden as sole id:** random UUID per ingest attempt (breaks idempotency)

## 1.5 Partial fills

- Each partial venue trade → its own fill row  
- Order status may be `PARTIAL_FILLED` until venue shows complete  
- Position projection sums fills; never “assume remaining qty filled”

## 1.6 Duplicate fills

- Immutable ledger: duplicate `fill_id` ignored (count as success for recovery progress, zero new rows)  
- Different fill_id with same economic twin → treat as data incident; do not auto-merge; halt opens if position drift detected

---

# 2. Position Truth Model

## 2.1 Authority

```text
Venue Position     = verification authority (signed size for symbol)
Fill Ledger        = constructive authority for how we got here
Local Position     = derived projection: Position = Project(Fills)
```

**Working rule for Personal Grade (Binance futures):**

- **Trading decisions that need size** use Local Position **only if** last Sync = MATCHED / Truth Verified  
- On mismatch: Local Position is **untrusted for opens**; Venue Position is used for halt decisions and flatten planning inputs (Phase 2 consumes this; Phase 1 only exposes truth flags)

## 2.2 Pipeline (corrected — Freeze Amendment)

```text
Venue Fills / Trades
        ↓
  Fill Persisted (record_fill)
        ↓
  Position Projection = Project(Fills)  →  Local Position snapshot
        ↓
  Position Sync: compare Local Projection ↔ Venue Position
        ↓
  MATCHED → may contribute to Truth Verified
  MISMATCH / FAILED → HALT opens (no invented fills)
```

**Note:** Sync **consumes** projection; it does not precede projection. Venue position never overwrites local size without a fill trail.

## 2.2a Position mode assumption (FROZEN)

Phase 1 Personal Grade assumes **net / one-way position semantics** per symbol (single signed size).

- **Hedge mode** (separate long+short positions per symbol) = **OUT OF SCOPE** for Phase 1  
- If venue account is in hedge mode → Truth Verified **FAIL** until mode is one-way/net or Phase amendment

## 2.2b Sync universe (FROZEN)

Mandatory sync set at startup / Truth Verified =

```text
Union(
  symbols with non-zero local projected position,
  symbols with recoverable local orders,
  configured trade universe symbols for this runtime
)
```

Soak / promotion drills **SHOULD** use `--all-symbols` (or equivalent) over the configured universe.  
Omitting a non-zero venue position symbol from the set = **Verification Failure**.
## 2.3 Design answers

| Question | Decision |
|---|---|
| **权威来源** | Venue for **verification**; Fills for **construction**. Neither strategy nor raw OMS snapshot without sync. |
| **如何恢复** | Startup: Fill Recovery (open orders) → recompute positions → Position Sync per symbol in universe → Reconciliation report → Truth Verified or HALT |
| **如何同步** | Explicit Sync API: fetch venue size (contract position, **not** wallet balance) vs projected signed size |
| **状态漂移** | Mark `MISMATCH` / `FAILED`; `opens_blocked=true` on testnet/live; **never invent fills** to force match |
| **部分成交** | Projection includes all persisted partial fills; sync compares net size |
| **重复成交** | Idempotent fill_id prevents double count; if drift remains → investigate missing/extra venue trades |

## 2.4 Rematch policy (no invented fills)

Allowed paths to clear mismatch:

1. Recover missing venue fills into ledger → recompute → sync match  
2. Confirm both flat (venue 0 & projection 0) after legitimate closes  

**No manual “force synced” without rematch evidence.**  
Ops may trigger re-recovery / re-sync jobs; they may **not** flip `opens_blocked=false` while sizes differ.

Forbidden:

- `save_position` overwrite from venue without fill trail (except explicit audited migration tool out of Live path)

## 2.5 Symbol / wallet pitfall (known production bug class)

Venue size **must** come from futures position endpoint for the contract symbol.  
**Wallet coin balance is not position.** Phase 1 acceptance must include a regression test for this class.

---

# 3. Startup Recovery Model

## 3.1 Flow

```text
Application Startup
        ↓
Load persisted OMS ledger (orders / fills / positions / recovery flags)
        ↓
Venue Connection (auth + connectivity probe)
        ↓
Enter Recovery Mode (Trading Disabled / opens blocked)
        ↓
Fill Recovery (SUBMITTED / PARTIAL_FILLED → venue fills_stream + status refresh)
        ↓
Position Projection refresh
  - recompute **all** symbols in Sync Universe (§2.2b)
  - not only symbols touched by this recovery pass
        ↓
Position Sync (Sync Universe — mandatory; soak may widen to all configured symbols)
        ↓
Reconciliation Report (orders + fills + positions vs venue)
        ↓
Execution Truth Verified?
  (= recovery_state SYNCED
     ∧ opens_blocked false
     ∧ last_reconciliation PASS with no Sev-1
     ∧ immutable fills ON
     ∧ position_source = futures_position)
        ──NO──► remain HALT / opens_blocked (Fail Closed)
        │
       YES
        ↓
Trading Enabled (Truth plane only unlocks open-path eligibility;
                 Safety/Risk planes still apply in later phases)
```

## 3.2 Trading Enabled preconditions (Truth Plane)

All must hold:

1. Venue connection healthy for required market type  
2. Fill Recovery completed without unhandled failure  
3. Position Sync for required symbols = MATCHED (or verified flat)  
4. Reconciliation report status = PASS (no Sev-1 diffs)  
5. Recovery state persisted as `SYNCED` **and** Truth Verified predicate true (§3.1)  
6. No unknown position state (`INIT_REQUIRED` cleared)  
7. `fill_immutable` (+ lifecycle as required) **ON** for testnet/live  

### 3.2a Truth Verified predicate (FROZEN)

```text
TRUTH_VERIFIED ≜
    recovery_state == SYNCED
    AND opens_blocked == false
    AND reconciliation_result == PASS  (no Sev-1)
    AND immutable_fills_enabled == true   # testnet/live
    AND position_fetch_mode == futures_position
    AND position_mode == net_one_way
```

`TRUTH_VERIFIED` is a **predicate / exported signal**, not a substitute for skipping Sync.  
Do not persist “verified” without the underlying SYNCED + recon PASS evidence.

## 3.3 Fail Closed anomalies

| Condition | Action |
|---|---|
| Venue connection failure | HALT opens; stay in recovery |
| Fill Recovery failure | HALT opens; state FAILED |
| Position Sync mismatch | HALT opens; MISMATCH |
| Reconciliation Sev-1 | HALT opens |
| Unknown / INIT_REQUIRED | HALT opens |
| Repository missing / corrupt | HALT opens |
| Venue size source ambiguous (wallet vs position) | HALT opens + alert |

## 3.4 Skip Recovery?

| Mode | Skip allowed? |
|---|---|
| Paper / research (non-mandatory) | May skip if plane flag off — **not** production path |
| Shadow | Prefer recovery ON |
| Testnet / Live | **NO skip.** Mandatory Startup Recovery |

---

# 4. Reconciliation Model

## 4.1 Objects

```text
Venue
  ├── Open / recent Orders
  ├── Fills / trades
  └── Positions
        ↓
Local State (oms_orders, execution_fills, positions)
        ↓
Reconciliation Report
```

## 4.2 Frequency (Personal Grade recommendation)

| Trigger | Frequency |
|---|---|
| Startup / Restart | **Mandatory** full reconcile |
| Promotion (Shadow→Testnet→Live) | **Mandatory** |
| Periodic | Testnet default **30 min**; Live default **15 min** (runbook default; Truth plane exposes job) |
| Event-driven | After fill burst / order terminal state / sync mismatch |

## 4.3 Must-check fields

| Object | Checks |
|---|---|
| Orders | Local open/recoverable vs venue; status drift; dual-id bind (client + exchange id) |
| Fills | Venue trades subset covered by local fill_ids; qty/price equality |
| Positions | Signed size equality per symbol; side consistency |

## 4.4 On inconsistency

| Severity | Examples | Trading | State |
|---|---|---|---|
| Sev-1 | Position size mismatch; missing fills causing drift; unknown venue position; hedge mode detected | **No opens** (CLOSE/REDUCE/RECOVERY only) | HALT opens / Truth not verified |
| Sev-2 | Benign order-status lag **while Sync still MATCHED** and sizes equal | Opens allowed **only if** Truth Verified still holds | Alert + retry |
| Sev-3 | Report formatting / non-trading metadata | Continue | Log |

**Hard rule:** Sev-2 **never** clears a HALT and **never** overrides Sync MISMATCH.  
**Default Personal Grade:** any position size mismatch = Sev-1.

## 4.5 HALT conditions (Truth-driven)

Enter Truth HALT (opens blocked) when:

- Sync MISMATCH or FAILED  
- Reconciliation Sev-1  
- Recovery incomplete  
- Venue unreachable during mandatory sync window  
- Fill ledger immutable contract violated / writer bypass detected  

Clear HALT only when Truth Verified again (rematch path).

---

# 5. State Persistence Model

## 5.1 Must persist

| State | Why |
|---|---|
| Orders (`oms_orders`) | Lifecycle + recovery candidates |
| Fills (`execution_fills`) | Fill Truth ledger |
| Positions (projection snapshot) | Fast read; must be recomputable from fills |
| Execution State | Truth-relevant runtime: mode, immutable/lifecycle flags snapshot, last Truth Verified timestamp / report ids |
| Recovery Status | INIT_REQUIRED / SYNCED / MISMATCH / FAILED (+ timestamps, reason) |
| Reconciliation Status | last report id, result, Sev, timestamp |
| Dual IDs | client_order_id + exchange_order_id |

## 5.2 May cache (ephemeral)

| State | Note |
|---|---|
| In-memory opens_blocked latch | Must rebuild from persisted recovery status on restart |
| Last venue REST payloads | Debug only |
| Health probe counters | Ops plane later |

## 5.3 Restart restore

1. Load DB ledger  
2. Restore recovery state machine from persisted status (**do not** default to SYNCED on testnet/live)  
3. Run Startup Recovery flow  
4. Only then consider Trading Enabled  

**Rule:** In-memory “synced” without persisted + verified recovery is forbidden on testnet/live.

---

# 6. Fail Closed Design

## 6.1 Trading Allowed Conditions (Truth Plane)

```text
Trading Allowed (open-path eligibility) IFF:
  - mode in {paper*} OR (
      venue_connected
      AND TRUTH_VERIFIED predicate (§3.2a)
      AND opens_blocked == false
      AND fill_writer_path == OMS.record_fill only
      AND position_source_contract == futures_position (not wallet)
      AND position_mode == net_one_way
    )
* paper may run with flags off for research; not a production claim.
```

CLOSE / REDUCE / RECOVERY may remain allowed under HALT (Safety plane will refine; Truth plane must not require opens to fix state).

## 6.2 Trading Halt Conditions

```text
HALT opens when ANY:
  - Venue Connection Failure (mandatory window)
  - Position Sync Failure / MISMATCH / Position Drift
  - Fill Recovery Failure
  - Reconciliation Sev-1 Failure
  - Unknown Position State / INIT_REQUIRED
  - Startup Verification Failure (Truth Verified predicate false after recovery attempt)
  - Repository unavailable
  - Immutable fill contract off on testnet/live (config fault)
  - Venue position fetch semantics ambiguous (wallet-as-position)
  - Hedge / unsupported position mode detected
```

---

# 7. Dependency Analysis (Phase 2 readiness)

## 7.1 Does Phase 1 satisfy Phase 2 dependencies?

**Not until Phase 1 Complete + Truth Testnet Verification PASS.**

Phase 2 (Safety) **requires** from Truth:

| Safety capability | Truth dependency |
|---|---|
| **Kill Switch** | Trusted local position projection + venue verify path; ability to know whether flat/open; durable state so kill ≠ “amnesia” |
| **Live Safety Gate** | Truth Verified bit; recovery_state; reconciliation PASS; venue connected; immutable fills ON |
| **Emergency Flatten** | Venue+projection sizes; dual-id orders; reduce-only capable order path grounded in true size; must not flatten using wallet-balance false position |

### Missing until Phase 1 Complete

- Single **Execution Truth Verified** state exported to Gate  
- First-class Reconciliation Report artifact  
- Mandatory startup state machine (not only CLI discipline)  
- Guaranteed futures-position fetch contract  
- Persistence of recovery/reconciliation status across restart  

Phase 1A design covers these; Phase 1B implements; Phase 1C verifies on testnet.

---

# 8. Acceptance Criteria (Phase 1)

## 8.1 Functional

- [ ] Fill Truth: venue fills enter only via idempotent `record_fill`; accepted ≠ filled  
- [ ] Position Truth: position = project(fills); sync vs venue signed size  
- [ ] Startup Recovery: mandatory flow on testnet/live; skip forbidden  
- [ ] Reconciliation: report covers orders/fills/positions; Sev-1 blocks opens  

## 8.2 Reliability

- [ ] Venue Truth verifiable (fixture + testnet)  
- [ ] State Persistence: kill process mid-recovery → restart remains blocked until verified  
- [ ] Recovery verifiable via deterministic drills  

## 8.3 Safety (Truth-scoped)

- [ ] Fail Closed: each Halt condition covered by tests  
- [ ] Trading Enable Conditions enforced in code path (not docs-only)  

## 8.4 Production — Phase 1 Complete

```text
Phase 1 Complete IFF:
  1. Phase 1B implementation meets Functional+Reliability+Safety criteria
  2. Execution Truth Testnet Verification Checklist PASS
  3. Soak / Drill evidence archived (see §10)
  4. Docs + Change Log + Tracker updated
  5. Execution Truth Verified signal available for Phase 2 Gate consumption
```

---

# 9. Test Plan

## 9.1 Unit Tests

- fill_id idempotency (immutable)  
- recompute_position from partial/duplicate/out-of-order fills  
- PositionSync match / mismatch / failed / init_required  
- Order status transitions from venue payloads  
- Wallet-balance-as-position rejection / correct futures position parsing  
- Recovery state persistence round-trip  

## 9.2 Integration Tests

- Submit → venue fill stream → persist → project → sync MATCH  
- Restart with SUBMITTED order → FillRecovery writes fills → FILLED  
- Multi-symbol sync policy  
- Reconciliation report PASS/FAIL wiring to opens_blocked  

## 9.3 Failure Injection

| Case | Expect |
|---|---|
| API Failure / Venue Timeout | HALT opens; FAILED/retry policy |
| Position Drift | MISMATCH; opens blocked; no invented fills |
| Partial Fill | projection partial; order PARTIAL; sync uses net |
| Restart Recovery Failure | remains INIT/FAILED blocked |
| Missing Fill Event | mismatch or recovery rewrite path; eventually match or HALT |
| Duplicate Fill Event | idempotent; no double size |
| Venue Timeout on sync | Fail Closed |

## 9.4 Testnet Verification (mandatory before Phase 2)

**Decision: Phase 1 完成后不得直接进入 Phase 2。**  
必须通过 **Execution Truth Testnet Verification**.

### Checklist

- [ ] Fresh process start on soak_testnet config → opens blocked until recovery  
- [ ] Recovery drill PASS (all required symbols)  
- [ ] Intentional mismatch drill → opens blocked; alert recorded  
- [ ] Rematch after legitimate flat/recover → opens allowed again  
- [ ] Fill recovery of a live SUBMITTED/PARTIAL order  
- [ ] Reconciliation report artifact stored  
- [ ] Process kill mid-state → restart still fail-closed correctly  
- [ ] Wallet vs position regression not reproducible on BTC/USDT futures  

### Soak Requirements (Personal Grade minimum — FROZEN)

| Item | Minimum (blocking) | Recommended |
|---|---|---|
| Drill set | **Mandatory PASS:** ≥3 full restart recovery drills + ≥1 intentional mismatch drill + ≥1 missing/partial fill drill + ≥1 API/timeout injection (test or testnet) | — |
| Continuous soak | Not strictly blocking if drill set PASS | ≥72h testnet with periodic sync |
| Sev-1 unexplained | **0** open at verification sign-off | — |
| Evidence | reports under ops path + Change Log pointer | — |

**Blocking Conditions (cannot enter Phase 2):**

- Any checklist item FAIL  
- Unexplained Sev-1 open  
- Immutable fills OFF on soak_testnet  
- Wallet-as-position reproducible  
- Truth Verified signal not exportable  

### Acceptance to enter Phase 2

```text
Enter Phase 2 IFF Phase 1 Complete (§8.4) AND Testnet Verification Checklist PASS
```

---

# 10. Approaches considered (Phase 1A)

| Approach | Summary | Verdict |
|---|---|---|
| **A. Venue overwrite position** | Sync copies venue size into local position | **Reject** — breaks Fill Truth |
| **B. Ledger + Verify (recommended)** | Fills construct; Venue verifies; mismatch fail-closed; recover fills to rematch | **Adopt** |
| **C. Synthetic fill adjuster** | Auto invent fills to match venue | **Reject** — contaminates truth |

---

# 11. Phase 1 work breakdown (design only; not started)

| Sub-phase | Work | Allowed now? |
|---|---|---|
| **1A** | This design review / spec | **YES (current)** |
| **1B** | Implementation on `develop/production-hardening` | Only after `Start Phase 1B` |
| **1C** | Testnet Verification | After 1B |

---

# 12. Deliverables Index

| # | Deliverable | Location |
|---|---|---|
| 1 | Execution Truth Architecture Specification | This document |
| 2 | Fill Truth Model | §1 |
| 3 | Position Truth Model | §2 |
| 4 | Startup Recovery Model | §3 |
| 5 | Reconciliation Model | §4 |
| 6 | State Persistence Model | §5 |
| 7 | Fail Closed Design | §6 |
| 8 | Dependency Analysis | §7 |
| 9 | Acceptance Criteria | §8 |
| 10 | Test Plan | §9 |
| 11 | Testnet Verification Requirements | §9.4 |
| 12 | Phase 1 Completion Criteria | §8.4 |

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 0.1 | 2026-07-25 | Phase 1A design proposed |
| 1.0 | 2026-07-25 | **DESIGN FROZEN** after Freeze Review + amendments (§2.2 order, sync universe, TRUTH_VERIFIED predicate, Sev-2 hard rule, soak blocking drills) |

```text
Execution Truth Design = FROZEN
Phase 1A = COMPLETE
Design Gate for Phase 1B = OPEN
Implementation MUST NOT start until explicit: Start Phase 1B
```
