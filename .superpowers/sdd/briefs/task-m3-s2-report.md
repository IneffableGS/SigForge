# Task M3-S2 Report — Policy sequence wiring

**Status:** DONE  
**Branch:** `feat/m3-engine-boundary`  
**Base HEAD before task:** `2fe930a` (S1 PortfolioEngine)  
**Commit:** `39633e1` — `feat(policy): wire Pre-Size-Post-Approval spine behind flag`  
**Follow-up fix:** see § Important-concerns fix below  
**Date:** 2026-07-18

---

## Goal

Wire paper path behind `policy_spine_v1`:

```
TradeIntent → Risk Pre → Portfolio Size → Risk Post(sizing) → Approval
  → PolicyVerdict → OrderCommand → OMS.execute_command
```

Emit stage EventType values into `pipeline.spine_events`. Default flag **false**; live forced off. Spine implies OrderCommand (no separate `use_order_command` required).

---

## What changed

### Created

| File | Role |
|------|------|
| `src/sigforge/contracts/adapters/policy_verdict.py` | `build_policy_verdict(...)` — no evidence-free allow |
| `tests/test_policy_sequence.py` | Flag / happy path / pre-reject / hard invariant / live / projector |

### Modified

| File | Change |
|------|--------|
| `src/sigforge/core/config/settings.py` | `ExecutionSettings.policy_spine_v1: bool = False` |
| `src/sigforge/layer5_execution/pipeline.py` | Spine branch; `PortfolioEngine`; `spine_events`; live force-off |
| `src/sigforge/layer5_execution/order_command_factory.py` | `from_intent_and_policy(intent, verdict, ...)` |
| `src/sigforge/layer5_execution/risk/engine.py` | `post_check(..., *, sizing=None)` + max_position_pct sizing rule |
| `src/sigforge/persistence/decision_ledger_projector.py` | Map Pre/Size/Post/Approval/Verdict/Command stages |
| `src/sigforge/application/factory.py` | Pass `policy_spine_v1=settings.execution.policy_spine_v1` |

### Not touched (as required)

- Risk three-way split (S3)
- TradingState (S4)
- OMS truth strict / bridge rewrite (S5)
- `oms.py` (reuse existing `execute_command`)
- M1/M2 design docs

---

## Interface (as shipped)

```python
def build_policy_verdict(
    intent_id: str,
    *,
    risk_pre: RiskVerdict,
    sizing: PortfolioSizingResult | None,
    risk_post: RiskVerdict | None,
    approval_status: ApprovalStatus,
) -> PolicyVerdict:
    # allowed iff risk_pre.passed
    #   and (risk_post is None or risk_post.passed)
    #   and approval_status in {"not_required", "confirmed"}

def from_intent_and_policy(
    intent: TradeIntent,
    verdict: PolicyVerdict,
    *,
    equity: Decimal,
    price: Decimal,
) -> OrderCommand | None:
    # None if not verdict.allowed
    # authorized_* from verdict.sizing (fallback to requested if sizing missing)
    # policy_verdict_ref = verdict.verdict_id
```

Pipeline:
- `policy_spine_v1 = bool(flag) and not live_trading`
- `spine_events: list[str]` appended with EventType values
- Spine on → Pre→Size→Post; pending approval without OrderCommand until confirm
- Confirm re-runs Pre→Size→Post(confirm_price) then PolicyVerdict→OrderCommand→`oms.execute_command`

---

## TDD Evidence

### RED (tests first, module missing)

```text
$ pytest tests/test_policy_sequence.py -v
============================= test session starts =============================
collecting ... collected 0 items / 1 error

_______________ ERROR collecting tests/test_policy_sequence.py ________________
tests\test_policy_sequence.py:8: in <module>
    from sigforge.contracts.adapters.policy_verdict import build_policy_verdict
E   ModuleNotFoundError: No module named 'sigforge.contracts.adapters.policy_verdict'
ERROR tests/test_policy_sequence.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
============================== 1 error in 0.36s ===============================
```

### GREEN (after implementation)

```text
$ pytest tests/test_policy_sequence.py -v
7 passed
```

(One test adjusted after RED: pre-reject uses `daily_pnl_pct` halt because `EntrySpec.size_pct_equity` is capped at 0.10 — cannot use oversized entry to trip RiskEngine.)

---

## Regression

```text
$ pytest tests/test_policy_sequence.py tests/test_order_command_path.py \
    tests/test_policy_partial_invariants.py tests/test_portfolio_engine.py -q
21 passed in 0.61s

$ pytest tests/test_spine_events_emitted.py -q
3 passed in 0.89s
```

Also green locally: `test_ledger_projector.py`, `test_risk_engine.py` (with S2 suite → 42 passed).

---

## Acceptance checklist

- [x] paper + spine: events show Pre→Size→Post→…→OrderCommand
- [x] reject paths produce no OrderCommand
- [x] PolicyVerdict.allowed only with real pre+(post|None)+approval evidence
- [x] live forces spine off
- [x] flag default false; M1 paths green
- [x] Projector maps new stages (unit test in `test_policy_sequence.py`)

---

## Self-review

### Strengths

- Flag default false + live force-off mirrors M1 `use_order_command` safety pattern
- Spine implies OrderCommand without requiring a second flag
- `post_check` remains backward-compatible for positional callers
- Hard invariant: failed pre cannot produce allowed OrderCommand

### Concerns (non-blocking)

1. **Confirm event order:** `approval_approved` is emitted before re-running Pre→Size→Post on confirm. If post then fails, ledger/collector already has `approval_approved`. Acceptable for S2; S4 TradingState may tighten.
2. **Double post_check:** `oms.execute_command` → `execute_intent` still runs `post_check` without `sizing=`. Spine post already gated sizing; S3 should deepen and possibly avoid redundant checks.
3. **Reject-path verdicts unused:** `build_policy_verdict` is called on reject for evidence rules but not stored/emitted as `policy_verdict_recorded` (only executable path emits). Matches brief step 6; fine unless projector wants reject verdicts later.
4. **`build_policy_verdict` allows `risk_post=None`:** Locked interface; executable spine always supplies post. Acceptance “pre+post evidence” is satisfied on the execute path.

### Out of scope (correctly deferred)

- Risk file split / exposure rules (S3)
- TradingState (S4)
- OMS truth strict (S5)

---

## Commit

```
39633e1 feat(policy): wire Pre-Size-Post-Approval spine behind flag
```

Files in commit (8): adapter, pipeline, order_command_factory, risk/engine, projector, factory, settings, test_policy_sequence.py.

---

## Important-concerns fix (post-review)

**Commit message:** `fix(policy): OMS command post uses sizing; emit verdict on reject`

### Changes

1. **OMS `execute_command` sizing-aware Hard Risk** (`oms.py`)
   - After applying authorized size to intent, build `PortfolioSizingResult` from `authorized_size_pct` / `authorized_quantity`.
   - Pass `sizing=` into `execute_intent` → `post_check(..., sizing=sizing)`.
   - Does not bypass Hard Risk; only supplies the authorized size the Policy already approved.

2. **Reject paths emit `policy_verdict_recorded`** (`pipeline.py`)
   - Propose pre-reject / post-reject and confirm risk-reject now `_spine_emit(POLICY_VERDICT_RECORDED)` after `build_policy_verdict`.

3. **Confirm event order** (`pipeline.py`)
   - Confirm path now: Pre→Size→Post → `approval_approved` → PolicyVerdict → OrderCommand (was: approval before re-check).

### Tests

Added/adjusted in `tests/test_policy_sequence.py`:
- `test_execute_command_passes_authorized_sizing_to_post_check`
- pre-reject asserts `policy_verdict_recorded`
- happy path asserts confirm-time order (`last post < approval < verdict < command`)

### Regression

```text
$ pytest tests/test_policy_sequence.py tests/test_order_command_path.py \
    tests/test_policy_partial_invariants.py tests/test_portfolio_engine.py -q
22 passed in 0.67s
```

### Concerns resolved

| # | Concern | Resolution |
|---|---------|------------|
| 1 | Confirm `approval_approved` before Pre→Size→Post | Reordered |
| 2 | OMS double `post_check` without sizing | Sizing from command |
| 3 | Reject-path verdicts not emitted | Emit `policy_verdict_recorded` |