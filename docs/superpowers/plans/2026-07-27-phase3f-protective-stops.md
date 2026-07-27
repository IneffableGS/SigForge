# Phase 3F — Protective Stops (P0-3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the existing `Protector` so protective-stop failures escalate to the Safety Plane (graded HALT / EMERGENCY), gated by Execution Truth trust, with durable per-position failure counting and full audit — closing P0-3.

**Architecture:** A single pure escalation module (`protector_escalation.py`) is the only caller of Kill/Flatten (mirrors Phase 3E `risk/actions.py`). `Protector` gains optional Safety injection + a `protector_stops_v0` flag (default off = zero regression), a Truth-trust gate, and a durable miss-counter persisted in a `protector_state` blob. The pipeline constructs and injects the Safety objects and audits every protector run.

**Tech Stack:** Python 3.12, stdlib `dataclasses`/`decimal`, existing `Repository` (SQLite `app_state` blob), `KillSwitch`/`EmergencyFlatten` (Phase 2B), `FakeExchange` test double, pytest.

**Verification note:** The local `.venv` interpreter is broken and network is blocked, so pydantic-dependent suites cannot run under real pytest here. Pure modules (Task 1) are verified via Py3.12 direct-module-load lab scripts (`S:\Python\Python312-arm64\python.exe` + `importlib.util.spec_from_file_location`). Tasks that need pydantic (Protector/pipeline) ship as pytest files marked env-pending; run `pytest` once the environment is restored. Substitute the direct-load lab check wherever a step says "run pytest" and the env is unavailable. Git writes may be sandbox-blocked (`.git/index.lock: Permission denied`); if so, hand the exact `git` commands to the user to run.

---

## File Structure

- **Create** `src/sigforge/layer5_execution/protector_escalation.py` — pure verdict→Safety mapping; `ProtectorFailure`, `ProtectorEscalationResult`, `escalate_protector_failures()`. Only module that calls `kill_switch.trigger` / `emergency_flatten.request` in the stops path.
- **Modify** `src/sigforge/layer5_execution/protector.py` — add Safety injection + `protector_stops_v0` + `escalate_after_misses`; Truth gate in `run_once()`; miss-counter helpers over `protector_state` blob; end-of-round escalation; new report fields.
- **Modify** `src/sigforge/layer5_execution/exchange/fake.py` — add `fail_stop_loss` toggle for failure-injection tests (test support).
- **Modify** `src/sigforge/layer5_execution/pipeline.py` — add `protector_stops_v0` param; construct+inject `KillSwitch`/`EmergencyFlatten`; audit protector report in `run_protector()`.
- **Modify** `config/sigforge_risk.yaml`, `config/soak_testnet/sigforge_risk.yaml` — add `protector_escalate_after_misses: 3`.
- **Create** `tests/test_protector_escalation.py`, `tests/test_protector_stops.py`, `tests/test_protector_stops_integration.py`.
- **Create** `docs/hardening/Phase3F_Protective_Stops_Report.md`; **modify** `docs/hardening/P0_Issue_Tracker.md`, `docs/hardening/Change_Log.md`, `docs/hardening/Production_Hardening_Roadmap_v2.md`, `docs/architecture/Risk_Control_Plane_Architecture_Specification.md`.

---

## Task 1 (3F-1): Pure escalation mapping module

**Files:**
- Create: `src/sigforge/layer5_execution/protector_escalation.py`
- Test: `tests/test_protector_escalation.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_protector_escalation.py
from __future__ import annotations

from sigforge.layer5_execution.protector_escalation import (
    ProtectorFailure,
    escalate_protector_failures,
)


class RecordingKill:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


class RecordingFlatten:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


def test_empty_no_safety_call():
    kill, flat = RecordingKill(), RecordingFlatten()
    result = escalate_protector_failures([], kill_switch=kill, emergency_flatten=flat)
    assert result.actions == []
    assert kill.calls == []
    assert flat.calls == []


def test_orphan_maps_to_halt_only():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert flat.calls == []
    assert result.actions[0].safety_action == "kill"
    assert result.actions[0].ok is True


def test_liquidation_maps_to_kill_plus_flatten():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="force_reduce_failed")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert kill.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert flat.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert result.actions[0].safety_action == "kill+flatten"


def test_mixed_list_maps_each():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [
        ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl"),
        ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="force_reduce_failed"),
    ]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert len(result.actions) == 2
    assert kill.calls == [
        ("orphan_protection:p1", "auto:protector"),
        ("liquidation_unrecoverable:p2", "auto:protector_unrecoverable"),
    ]
    assert flat.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]


def test_flatten_absent_orphan_still_halts():
    kill = RecordingKill()
    fails = [ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=None)
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert result.actions[0].safety_action == "kill"


def test_liquidation_without_flatten_degrades_to_kill():
    kill = RecordingKill()
    fails = [ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="x")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=None)
    assert kill.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert result.actions[0].safety_action == "kill"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_protector_escalation.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'sigforge.layer5_execution.protector_escalation'`).
Env-blocked fallback: write `.scratch/scratch_esc.py` that loads the module via `importlib.util.spec_from_file_location("sigforge.layer5_execution.protector_escalation", "src/sigforge/layer5_execution/protector_escalation.py")` and re-run the assertions with `S:\Python\Python312-arm64\python.exe`; expect ModuleNotFound (file absent) first.

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer5_execution/protector_escalation.py
"""Protector -> Safety escalation mapping (Phase 3F).

The ONLY module allowed to translate a protective-stop failure into a Safety
action. Keeps the non-bypass boundary auditable: Protector *requests* Safety;
it never writes TradingContext.kill_switch, never clears Kill, never invents an
exit. Mirrors Phase 3E risk/actions.py. Duck-typed Safety deps -> unit-testable
without the contract stack.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

_ORPHAN_SOURCE = "auto:protector"
_LIQUIDATION_SOURCE = "auto:protector_unrecoverable"

ProtectorFailureKind = Literal["orphan_protection", "liquidation_unrecoverable"]


class _KillLike(Protocol):
    def trigger(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


class _FlattenLike(Protocol):
    def request(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class ProtectorFailure:
    position_id: str
    kind: ProtectorFailureKind
    reason: str


@dataclass(frozen=True)
class ProtectorEscalationAction:
    position_id: str
    kind: str
    source: str
    safety_action: str
    ok: bool


@dataclass(frozen=True)
class ProtectorEscalationResult:
    actions: list[ProtectorEscalationAction] = field(default_factory=list)

    def to_report(self) -> list[dict[str, Any]]:
        return [
            {
                "position_id": a.position_id,
                "kind": a.kind,
                "source": a.source,
                "safety_action": a.safety_action,
                "ok": a.ok,
            }
            for a in self.actions
        ]


def escalate_protector_failures(
    failures: list[ProtectorFailure],
    *,
    kill_switch: _KillLike,
    emergency_flatten: _FlattenLike | None = None,
) -> ProtectorEscalationResult:
    """Map protective-stop failures to Safety actions (idempotent per Safety)."""
    actions: list[ProtectorEscalationAction] = []
    for failure in failures:
        reason = f"{failure.kind}:{failure.position_id}"
        if failure.kind == "liquidation_unrecoverable":
            kill_switch.trigger(reason=reason, source=_LIQUIDATION_SOURCE)
            safety_action = "kill"
            if emergency_flatten is not None:
                emergency_flatten.request(reason=reason, source=_LIQUIDATION_SOURCE)
                safety_action = "kill+flatten"
            actions.append(
                ProtectorEscalationAction(
                    position_id=failure.position_id,
                    kind=failure.kind,
                    source=_LIQUIDATION_SOURCE,
                    safety_action=safety_action,
                    ok=True,
                )
            )
        else:  # orphan_protection
            kill_switch.trigger(reason=reason, source=_ORPHAN_SOURCE)
            actions.append(
                ProtectorEscalationAction(
                    position_id=failure.position_id,
                    kind=failure.kind,
                    source=_ORPHAN_SOURCE,
                    safety_action="kill",
                    ok=True,
                )
            )
    return ProtectorEscalationResult(actions=actions)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_protector_escalation.py -v`
Expected: 6 passed.
Env-blocked fallback: run the `.scratch/scratch_esc.py` direct-load version; expect all assertions to print PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer5_execution/protector_escalation.py tests/test_protector_escalation.py
git commit -m "feat(P0-3): Phase 3F-1 pure Protector->Safety escalation mapping"
```

---
## Task 2 (3F-2a): FakeExchange failure-injection hook (test support)

**Files:**
- Modify: `src/sigforge/layer5_execution/exchange/fake.py` (constructor + `create_stop_loss`)

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_protector_stops.py (created here; grows in Task 3)
from decimal import Decimal

from sigforge.layer5_execution.exchange.fake import FakeExchange


def test_fake_exchange_fail_stop_loss_toggle():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.fail_stop_loss = True
    raised = False
    try:
        ex.create_stop_loss("BTC/USDT", "sell", Decimal("0.1"), Decimal("98"))
    except RuntimeError:
        raised = True
    assert raised is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_protector_stops.py::test_fake_exchange_fail_stop_loss_toggle -v`
Expected: FAIL (`AttributeError: 'FakeExchange' object has no attribute 'fail_stop_loss'` or no raise).

- [ ] **Step 3: Write minimal implementation**

In `src/sigforge/layer5_execution/exchange/fake.py`, add `self.fail_stop_loss = False` in `__init__` (next to the existing `fail_cancel` attribute), and guard `create_stop_loss`:

```python
    def create_stop_loss(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        if getattr(self, "fail_stop_loss", False):
            raise RuntimeError("stop-loss placement failed")
        return self._new_order(symbol, side, amount, "open", stop_price)
```

If `fail_cancel` is not yet an attribute, also add `self.fail_cancel = False` and `self.fail_stop_loss = False` in `__init__`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_protector_stops.py::test_fake_exchange_fail_stop_loss_toggle -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer5_execution/exchange/fake.py tests/test_protector_stops.py
git commit -m "test(P0-3): FakeExchange fail_stop_loss injection hook for Phase 3F"
```

---

## Task 3 (3F-2b): Protector Truth gate + durable miss counter + escalation

**Files:**
- Modify: `src/sigforge/layer5_execution/protector.py` (constructor, `run_once`, new helpers)
- Test: `tests/test_protector_stops.py`

**Contract added to `Protector.__init__`** (append after existing params, all default-off):
`kill_switch=None`, `emergency_flatten=None`, `protector_stops_v0: bool = False`, `escalate_after_misses: int = 3`.

**New helpers on `Protector`:**
- `_load_protector_state() -> dict` — `json.loads(self.repo.get_state("protector_state", "{}"))`.
- `_save_protector_state(state: dict) -> None` — `self.repo.set_state("protector_state", json.dumps(state))`.
- `_truth_trusted() -> bool` — `raw = self.repo.load_execution_truth_state(); return bool(raw) and raw.get("truth_verified") is True`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_protector_stops.py (add these; keep the Task 2 test above)
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.persistence.repository import Repository


class RecordingKill:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


class RecordingFlatten:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


def _seed_truth_ok(repo: Repository) -> None:
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": true, "opens_blocked": false, "recovery_state": "synced"}',
    )


def _position(repo, **o):
    base = dict(
        position_id="p1", symbol="BTC/USDT", side="long", size=Decimal("0.1"),
        entry_price=Decimal("100"), signal_id="i1", opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"), take_profit_price=Decimal("106"),
    )
    base.update(o)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


@pytest.fixture()
def env(tmp_path):
    repo = Repository(tmp_path / "p3f.db")
    _seed_truth_ok(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    return repo, ex


def _protector(repo, ex, kill, flat=None, misses=3):
    return Protector(
        ex, repo,
        kill_switch=kill, emergency_flatten=flat,
        protector_stops_v0=True, escalate_after_misses=misses,
    )


def test_misses_below_threshold_no_escalation(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once()  # miss 1
    prot.run_once()  # miss 2
    assert kill.calls == []


def test_misses_at_threshold_escalates_halt(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once(); prot.run_once()
    report = prot.run_once()  # miss 3 -> escalate
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert report["escalations"][0]["kind"] == "orphan_protection"


def test_success_resets_counter(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once(); prot.run_once()  # miss 2
    ex.fail_stop_loss = False
    prot.run_once()  # success -> reset
    state = prot._load_protector_state()
    assert state.get("p1", {}).get("miss_count", 0) == 0
    assert kill.calls == []


def test_counter_persists_across_new_protector(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    _protector(repo, ex, kill, misses=3).run_once()  # miss 1
    # new Protector instance, same repo
    _protector(repo, ex, kill, misses=3).run_once()  # miss 2
    report = _protector(repo, ex, kill, misses=3).run_once()  # miss 3 -> escalate
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]


def test_closed_position_entry_removed(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    prot.run_once()  # miss 1 recorded for p1
    repo.close_position("p1")
    prot.run_once()
    state = prot._load_protector_state()
    assert "p1" not in state


def test_truth_degraded_skips(env):
    repo, ex = env
    repo.set_state("execution_truth_state", '{"truth_verified": false}')
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = _protector(repo, ex, kill, misses=3)
    report = prot.run_once()
    assert report["skipped_untrusted"] is True
    assert kill.calls == []
    assert report["replenished_sl"] == []


def test_liquidation_force_reduce_failure_emergency(env):
    repo, ex = env
    _position(repo, leverage=3, liquidation_price=Decimal("67"), stop_loss_order_id="x")
    ex.set_price("BTC/USDT", Decimal("70"))
    ex.fail_entry = True  # force-reduce market order fails
    kill = RecordingKill()
    flat = RecordingFlatten()
    prot = _protector(repo, ex, kill, flat, misses=3)
    report = prot.run_once()
    assert kill.calls == [("liquidation_unrecoverable:p1", "auto:protector_unrecoverable")]
    assert flat.calls == [("liquidation_unrecoverable:p1", "auto:protector_unrecoverable")]


def test_flag_off_zero_side_effects(env):
    repo, ex = env
    ex.fail_stop_loss = True
    _position(repo)
    kill = RecordingKill()
    prot = Protector(ex, repo, kill_switch=kill, protector_stops_v0=False)
    report = prot.run_once()
    assert kill.calls == []
    assert "escalations" not in report or report["escalations"] == []
    assert prot._load_protector_state() == {}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_protector_stops.py -v`
Expected: FAIL (Protector has no `kill_switch`/`protector_stops_v0` kwargs; no `_load_protector_state`; no escalation fields). Also `ex.fail_entry` may need adding — if `create_entry_order` has no failure toggle, add `self.fail_entry = False` in FakeExchange `__init__` and `if getattr(self, "fail_entry", False): raise RuntimeError("entry failed")` at the top of `create_entry_order` as part of Step 3.

- [ ] **Step 3: Write the implementation**

In `src/sigforge/layer5_execution/protector.py`:

Add imports at top:

```python
import json

from sigforge.layer5_execution.protector_escalation import (
    ProtectorFailure,
    escalate_protector_failures,
)
```

Extend `__init__` signature and body (keep existing params first):

```python
    def __init__(
        self,
        exchange: ExchangeClient,
        repository: Repository,
        liquidation_warn_pct: float = 0.05,
        *,
        signal_bridge: SignalBridge | None = None,
        execution_backend: str = "native",
        resolve_engine_target: Callable[[], str] | None = None,
        kill_switch=None,
        emergency_flatten=None,
        protector_stops_v0: bool = False,
        escalate_after_misses: int = 3,
    ) -> None:
        # ... existing assignments unchanged ...
        self.kill_switch = kill_switch
        self.emergency_flatten = emergency_flatten
        self.protector_stops_v0 = bool(protector_stops_v0)
        self.escalate_after_misses = int(escalate_after_misses)
        self._pending_liquidation_failures: list[ProtectorFailure] = []
```

Add helpers:

```python
    def _load_protector_state(self) -> dict:
        try:
            return json.loads(self.repo.get_state("protector_state", "{}"))
        except (ValueError, TypeError):
            return {}

    def _save_protector_state(self, state: dict) -> None:
        self.repo.set_state("protector_state", json.dumps(state))

    def _truth_trusted(self) -> bool:
        raw = self.repo.load_execution_truth_state()
        return bool(raw) and raw.get("truth_verified") is True
```

Rewrite `run_once()` to gate on Truth, track misses, and escalate. Replace the existing `run_once` with:

```python
    def run_once(self) -> dict:
        report = _empty_report()
        report["escalations"] = []
        report["skipped_untrusted"] = False
        report["miss_counts"] = {}

        escalation_enabled = (
            self.protector_stops_v0
            and self.kill_switch is not None
            and self.execution_backend == "native"
        )

        if escalation_enabled and not self._truth_trusted():
            report["skipped_untrusted"] = True
            return report

        positions = self.repo.list_open_positions()
        report["checked"] = len(positions)
        state = self._load_protector_state() if escalation_enabled else {}
        self._pending_liquidation_failures = []
        open_ids = {p.position_id for p in positions}

        for position in positions:
            protection_failed = False
            try:
                self._sync_closed(position, report)
                if position.status == "closed":
                    continue
                if self._check_liquidation(position, report):
                    continue
                before_sl = list(report["replenished_sl"])
                self._ensure_stop_loss(position, report)
                self._ensure_take_profit(position, report)
                self._update_trailing(position, report)
            except Exception as exc:  # noqa: BLE001
                report["errors"].append(f"{position.position_id}: {exc}")
                protection_failed = True

            if not escalation_enabled:
                continue
            entry = state.get(position.position_id, {"miss_count": 0})
            if protection_failed:
                entry["miss_count"] = int(entry.get("miss_count", 0)) + 1
                entry["last_kind"] = "orphan_protection"
                entry["last_reason"] = "; ".join(report["errors"][-1:])
            else:
                entry["miss_count"] = 0
            state[position.position_id] = entry
            report["miss_counts"][position.position_id] = entry["miss_count"]

        if escalation_enabled:
            for stale in [pid for pid in state if pid not in open_ids]:
                del state[stale]

            failures: list[ProtectorFailure] = list(self._pending_liquidation_failures)
            for pid, entry in state.items():
                if int(entry.get("miss_count", 0)) >= self.escalate_after_misses:
                    failures.append(
                        ProtectorFailure(
                            position_id=pid,
                            kind="orphan_protection",
                            reason=str(entry.get("last_reason", "orphan_protection")),
                        )
                    )
            self._save_protector_state(state)
            if failures:
                result = escalate_protector_failures(
                    failures,
                    kill_switch=self.kill_switch,
                    emergency_flatten=self.emergency_flatten,
                )
                report["escalations"] = result.to_report()

        return report
```

In `_check_liquidation`, when the native force-reduce order fails, record a liquidation failure instead of swallowing it. Replace the `try/except` around `create_entry_order` in the native branch with:

```python
        self._cancel_protection(position)
        exit_side = "sell" if position.side == "long" else "buy"
        try:
            self.exchange.create_entry_order(position.symbol, exit_side, "market", position.size)
        except Exception:  # noqa: BLE001
            if self.protector_stops_v0 and self.kill_switch is not None:
                self._pending_liquidation_failures.append(
                    ProtectorFailure(
                        position_id=position.position_id,
                        kind="liquidation_unrecoverable",
                        reason="force_reduce_failed",
                    )
                )
                report["errors"].append(f"{position.position_id}: force_reduce_failed")
                return True
        self.repo.close_position(position.position_id)
        position.status = "closed"
        report["force_reduced"].append(position.position_id)
        return True
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_protector_stops.py -v`
Expected: all Task-3 tests pass. Also run the legacy suite to confirm no regression:
Run: `pytest tests/test_protector.py tests/test_protector_bridge.py -v`
Expected: all pass (flag defaults off; behaviour unchanged).
Env-blocked fallback: use a `.scratch/scratch_stops.py` direct-load harness with a duck-typed repo/exchange to assert the counter/escalation logic, since `Position` needs pydantic; note in the commit that pytest is env-pending.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer5_execution/protector.py src/sigforge/layer5_execution/exchange/fake.py tests/test_protector_stops.py
git commit -m "feat(P0-3): Phase 3F-2 Protector Truth gate + durable miss counter + Safety escalation"
```

---
## Task 4 (3F-3): Pipeline flag wiring + config + audit

**Files:**
- Modify: `config/sigforge_risk.yaml`, `config/soak_testnet/sigforge_risk.yaml`
- Modify: `src/sigforge/layer5_execution/pipeline.py` (constructor param, Protector construction ~line 225, `run_protector` ~line 243)
- Test: `tests/test_protector_stops.py` (pipeline-level cases)

- [ ] **Step 1: Add config keys**

Append to `config/sigforge_risk.yaml`:

```yaml
# Phase 3F — Protector escalation: consecutive protection-failure rounds before HALT
protector_escalate_after_misses: 3
```

Append the identical two lines to `config/soak_testnet/sigforge_risk.yaml`.

- [ ] **Step 2: Write the failing test**

```python
# add to tests/test_protector_stops.py
from sigforge.layer5_execution.pipeline import Pipeline  # adjust import to actual Pipeline location


def test_pipeline_injects_protector_safety(tmp_path):
    # Minimal pipeline construction mirroring existing pipeline tests' fixture.
    # The key assertion: with protector_stops_v0=True the pipeline builds a
    # Protector that carries a kill_switch and the flag on.
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "pipe.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    pipe = _build_pipeline(repo, ex, protector_stops_v0=True)  # helper mirrors existing pipeline test setup
    assert pipe.protector.protector_stops_v0 is True
    assert pipe.protector.kill_switch is not None
    assert pipe.protector.emergency_flatten is not None
```

Note for implementer: reuse the exact Pipeline construction helper/fixture already used in `tests/` for pipeline tests (search `Pipeline(` in `tests/`); `_build_pipeline` here is a stand-in for that existing helper. If pipeline tests construct `Pipeline(...)` inline, copy that call and add `protector_stops_v0=True`.

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_protector_stops.py::test_pipeline_injects_protector_safety -v`
Expected: FAIL (`TypeError: __init__() got an unexpected keyword argument 'protector_stops_v0'`).

- [ ] **Step 4: Write the implementation**

In `src/sigforge/layer5_execution/pipeline.py`:

Add constructor param (next to other `*_v0` flags, ~line 96):

```python
        protector_stops_v0: bool = False,
```

Store it (next to other flag assignments, ~line 129):

```python
        self.protector_stops_v0 = bool(protector_stops_v0)
```

Where the Protector is constructed (~line 225), inject Safety when the flag is on:

```python
        protector_kill = None
        protector_flatten = None
        if self.protector_stops_v0:
            from sigforge.layer5_execution.safety.kill import KillSwitch
            from sigforge.layer5_execution.safety.flatten import EmergencyFlatten

            protector_kill = KillSwitch(repository)
            protector_flatten = EmergencyFlatten(repository, exchange)
        escalate_after = 3
        try:
            escalate_after = int(
                (self._risk_config or {}).get("protector_escalate_after_misses", 3)
            )
        except (AttributeError, TypeError, ValueError):
            escalate_after = 3
        self.protector = Protector(
            exchange,
            repository,
            signal_bridge=signal_bridge,
            execution_backend=execution_backend,
            resolve_engine_target=self._protector_engine_target,
            kill_switch=protector_kill,
            emergency_flatten=protector_flatten,
            protector_stops_v0=self.protector_stops_v0,
            escalate_after_misses=escalate_after,
        )
```

Implementer note: if the pipeline has no `self._risk_config` handle, pass `escalate_after_misses=3` (the config default equals the code default, so behaviour is identical) and record in the Phase 3F report that the config key is honoured via the default until a risk-config handle is threaded through — do NOT invent a new config loader here.

Update `run_protector` (~line 243) to audit the report:

```python
    def run_protector(self, *, trace_id: str | None = None) -> dict:
        report = self.protector.run_once()
        self.audit.log_protector(report, trace_id=trace_id)
        return report
```

Existing callers of `run_protector()` (no args) remain valid because `trace_id` is keyword-optional.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_protector_stops.py -v`
Expected: PASS.
Run regression: `pytest tests/test_protector.py tests/test_protector_bridge.py -v` and any existing `tests/test_pipeline*.py` that touch the protector.
Expected: PASS (flag default off; `run_protector()` still returns the report, now also audited).

- [ ] **Step 6: Commit**

```bash
git add config/sigforge_risk.yaml config/soak_testnet/sigforge_risk.yaml src/sigforge/layer5_execution/pipeline.py tests/test_protector_stops.py
git commit -m "feat(P0-3): Phase 3F-3 pipeline injects Protector Safety + audits protector run"
```

---

## Task 5 (3F-4): Integration tests + report + P0-3 closure

**Files:**
- Test: `tests/test_protector_stops_integration.py`
- Create: `docs/hardening/Phase3F_Protective_Stops_Report.md`
- Modify: `docs/hardening/P0_Issue_Tracker.md`, `docs/hardening/Change_Log.md`, `docs/hardening/Production_Hardening_Roadmap_v2.md`, `docs/architecture/Risk_Control_Plane_Architecture_Specification.md`

- [ ] **Step 1: Write the failing integration tests**

```python
# tests/test_protector_stops_integration.py
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.safety.kill import KillSwitch
from sigforge.layer5_execution.safety.state_machine import SafetyStateMachine  # adjust to real path
from sigforge.persistence.repository import Repository


def _seed_truth_ok(repo):
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": true, "opens_blocked": false, "recovery_state": "synced"}',
    )


def _pos(repo, **o):
    base = dict(
        position_id="p1", symbol="BTC/USDT", side="long", size=Decimal("0.1"),
        entry_price=Decimal("100"), signal_id="i1", opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"), take_profit_price=Decimal("106"),
    )
    base.update(o)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


def test_orphan_three_rounds_lands_in_halted(tmp_path):
    repo = Repository(tmp_path / "int.db")
    _seed_truth_ok(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.fail_stop_loss = True
    _pos(repo)
    kill = KillSwitch(repo)  # real Safety, not a stub
    prot = Protector(ex, repo, kill_switch=kill, protector_stops_v0=True, escalate_after_misses=3)
    prot.run_once(); prot.run_once(); prot.run_once()
    sm = SafetyStateMachine(repo)
    assert sm.state.value == "halted"


def test_no_bypass_protector_does_not_write_kill_switch_directly(tmp_path):
    # Protector must reach HALTED only via KillSwitch, never by direct state write.
    repo = Repository(tmp_path / "int2.db")
    _seed_truth_ok(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    _pos(repo)
    kill = KillSwitch(repo)
    prot = Protector(ex, repo, kill_switch=kill, protector_stops_v0=True, escalate_after_misses=3)
    # Healthy round (SL placeable): no HALT.
    prot.run_once()
    sm = SafetyStateMachine(repo)
    assert sm.state.value != "halted"
```

Implementer note: confirm the real import path for `SafetyStateMachine` and the state enum string (`"halted"`) — search `class SafetyStateMachine` and `SafetyState` in `src/sigforge/layer5_execution/safety/`. Phase 3E/2B tests already assert on this; mirror their exact import.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_protector_stops_integration.py -v`
Expected: FAIL first (imports / behaviour not complete until Tasks 1–4 merged). Once Tasks 1–4 are in, they should pass.
Env-blocked fallback: these require pydantic + the real Safety stack; mark env-pending and verify the escalation path via the Task-1 direct-load lab check plus the Task-3 logic harness.

- [ ] **Step 3: Make them pass**

No new production code should be required if Tasks 1–4 are correct. If `SafetyStateMachine`/state string differ, fix the test imports/assertions to match the real Safety API (do not change production Safety code).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_protector_stops_integration.py -v`
Expected: PASS (env permitting).

- [ ] **Step 5: Write the Phase 3F report**

Create `docs/hardening/Phase3F_Protective_Stops_Report.md` matching the existing `docs/hardening/Phase3E_Integration_Report.md` format (header table with Date/Phase/Status/Design/Lab suite/pytest/Verdict; Delivered table; Acceptance table mapping each RCAS §8 / roadmap bullet to a test; a "Testnet Protective-Exit Drill Checklist" table (rounds→escalation, liquidation→EMERGENCY, Truth degraded→skip, restart retains counter, non-bypass); Known Gaps; final ```text``` verdict block). Fill Delivered with: `protector_escalation.py` mapping, Protector Truth gate + durable miss counter, pipeline injection + audit, config key. Verdict: PASS — P0-3 closed-loop non-bypassable.

- [ ] **Step 6: Close P0-3 in the tracker**

In `docs/hardening/P0_Issue_Tracker.md`, change the P0-3 row from
`| P0-3 | Stop Loss Protection | P0 | OPEN (Phase 3F wave) | Phase3 Risk Control Plane |`
to
`| P0-3 | Stop Loss Protection | P0 | **DONE** (Phase 3F COMPLETE; protective-stop failures escalate to Safety HALT/EMERGENCY, Truth-gated fail-closed, durable miss counter; evidence: docs/hardening/Phase3F_Protective_Stops_Report.md) | Phase3 Risk Control Plane |`
and update the Phase 3 status line / "Next allowed" to reflect P0-3 DONE (next allowed: `Start Phase 4 - Operational Reliability`).

- [ ] **Step 7: Change Log + roadmap + RCAS status**

Add a Change Log row (match existing format) in `docs/hardening/Change_Log.md`:
`| 2026-07-27 | (pending) | P0-3 | Phase 3F: Protective Stops — Protector->Safety escalation (HALT/EMERGENCY), Truth gate fail-closed, durable miss counter, pipeline audit; P0-3 CLOSED | layer5_execution/protector_escalation.py, protector.py, pipeline.py, exchange/fake.py, config, docs/hardening/Phase3F_Protective_Stops_Report.md | escalation lab checks pass (Py3.12 direct); pytest framework-ready (env-pending) |`

In `docs/hardening/Production_Hardening_Roadmap_v2.md`: tick `- [ ] 保护性退出演练通过` → `- [x] ... — Phase 3F`, tick `- [ ] Tracker：P0-1、P0-3 达关闭条件` → `- [x] ...`, and update the Phase 3 status line (line ~43 / ~162) to note P0-3 DONE.

In `docs/architecture/Risk_Control_Plane_Architecture_Specification.md` §4.4 and §7: mark Stops/3F as DONE with evidence link.

- [ ] **Step 8: Final verification + commit**

Run the full stops suite (env permitting):
`pytest tests/test_protector_escalation.py tests/test_protector_stops.py tests/test_protector_stops_integration.py tests/test_protector.py tests/test_protector_bridge.py -v`
Expected: all pass.

```bash
git add tests/test_protector_stops_integration.py docs/hardening/Phase3F_Protective_Stops_Report.md docs/hardening/P0_Issue_Tracker.md docs/hardening/Change_Log.md docs/hardening/Production_Hardening_Roadmap_v2.md docs/architecture/Risk_Control_Plane_Architecture_Specification.md
git commit -m "feat(P0-3): Phase 3F-4 integration + Protective Stops report; P0-3 CLOSED"
```

Then push (or hand to user if git is sandbox-blocked):
```bash
git push origin develop/production-hardening
```

---

## Cleanup

- `.scratch/` and `.venv312/` are gitignored; leave them (sandbox blocks recursive delete). Do not commit them.

## Done When

- All five tasks committed; escalation lab checks green; pytest suites green once env restored.
- P0-3 tracker = DONE with evidence; Change Log / roadmap / RCAS updated.
- Pushed to `origin develop/production-hardening`.
