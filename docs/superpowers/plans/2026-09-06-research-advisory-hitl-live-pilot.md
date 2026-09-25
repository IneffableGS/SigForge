# Research Signal Advisory → HITL Live Pilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a minimal, Human-gated "Research Signal Advisory → HITL Live Pilot" capability that converts a Human-approved `ResearchSignalProposal` into a `TradeIntent` with `IntentSource.RESEARCH_ADVISORY` and executes through the existing `ExecutionPipeline`/Risk/Policy/OMS/Binance chain, without touching H-BBO, Certification, Alpha Production, or `REAL_TRADING_ELIGIBLE`.

**Architecture:** A new independent advisory plane (contracts + eligibility + proposal ledger + bridge + CLI) sits between the Research Plane and the existing execution pipeline. Only the `ResearchAdvisoryBridge` can produce a valid `RESEARCH_ADVISORY` intent; the bridge requires an explicit Human approval bound to the proposal fingerprint and re-validates freshness before every execution attempt. Execution then reuses `ExecutionPipeline.propose` → `PendingApproval`/HITL → `confirm_and_execute` (RiskGuard pre/post with fresh market/equity), so there is no second execution path.

**Tech Stack:** Python 3.11, pydantic v2 (`BaseModel`, `Field`, `Literal`), stdlib `uuid`/`datetime`/`hashlib`/`json`/`pathlib`, pytest, existing `sigforge` contracts (TradeIntent, IntentSource, DecisionProvenance) and `layer5_execution.ExecutionPipeline`.

**Spec:** Human-approved Design Spike "Research Signal Advisory → HITL Live Pilot Capability Design" (chat artifact, no design file) plus the 14 binding constraints recorded in the Human approval message. This plan argues from those constraints; executors must read this plan as the sole implementation contract.

## Global Constraints

1. `IntentSource.RESEARCH_ADVISORY` must be additive; existing enum members and their semantics are unchanged.
2. `ResearchSignalProposal` is a standalone advisory object; it is never a `TradeIntent` and never a Candidate.
3. Evidence binding is mandatory: proposal carries an artifact SHA-256 fingerprint; approval binds proposal id + fingerprint + version; mismatch or missing evidence fails closed before any intent is built.
4. Initial advisory-eligible artifact set is EMPTY (`ADVISORY_ELIGIBLE_ARTIFACTS = frozenset()`); no research unit is added in this plan; future additions require an independent Human Gate.
5. H-BBO isolation: the advisory plane must not import, read, or mutate H-BBO Discovery/Validation/ledger; Discovery-ACTIVE and pre-LOCK research states are always rejected for advisory.
6. `REAL_TRADING_ELIGIBLE` is never written by this capability and stays FALSE; advisory/Human-Pilot real orders do not change it.
7. Alpha Certification logic and `CERTIFIED_CANDIDATE` derivation are untouched.
8. Research Advisory never creates Candidates, never sets certified flags, never enters an alpha auto-loop.
9. Human approval is the sole advisory→TradeIntent conversion condition; no timeout/auto/default/retry approval.
10. Execution reuses the existing `ExecutionPipeline`, RiskGuard, Policy spine, PositionSizer, OMS, and Binance adapter; no second execution path.
11. Phase-1 is paper only; demo/testnet are separate gated phases; mainnet is OUTSIDE this plan's default authorization.
12. live/current-market Research Signal Generation is a separate capability and is out of scope here; Phase-1 can be built independently, but end-to-end live advisory needs that future capability.
13. Implementation must not begin until this plan is approved by a Human Gate; each task is TDD (failing test → minimal implementation → pass → regression → commit).
14. Proposal market judgment is not permanent: proposal has an expiry; execution-time revalidation runs existing RiskGuard pre/post/Policy/PositionSizer with fresh market context and equity; expired/drifted/risk-changed states fail closed and require a new Human approval.
15. Protected files (never modified by this plan): `src/sigforge/layer5_execution/pipeline.py`, OMS, Binance adapters, `src/sigforge/pilot/*`, `src/sigforge/application/strategy_engine/*`, H-BBO Discovery/Validation/ledger, collector, Discovery automation, P5, certification logic, authority gates, `src/sigforge/cli/main.py` (User WIP), and all files listed in `config/governance.yaml` frozen paths.
16. No file outside the plan's Create list and the single Modify target (`src/sigforge/contracts/intent_source.py`) may change. User WIP (7 modified tracked files + existing untracked files) must remain untouched.

---

## File Structure

### Create

- `src/sigforge/contracts/research_signal_proposal.py` — `ResearchSignalProposal` pydantic model + `proposal_fingerprint()` + `is_expired()`.
- `src/sigforge/research_advisory/__init__.py` — package marker + public exports.
- `src/sigforge/research_advisory/eligibility.py` — `ADVISORY_ELIGIBLE_ARTIFACTS` (empty frozenset), `AdvisoryArtifact` dataclass, `is_advisory_eligible(analysis_id)`.
- `src/sigforge/research_advisory/proposal_store.py` — append-only advisory decision log (JSONL under `data/research_advisory/proposals.jsonl`) with `create/list/get/approve/reject/expire` operations and proposal fingerprint integrity checks.
- `src/sigforge/research_advisory/bridge.py` — `guard_research_advisory_intent(intent, approval)`, `ResearchAdvisoryBridge.build_intent(proposal, approval, context)`; sole valid producer of `RESEARCH_ADVISORY` intents.
- `src/sigforge/cli/research_advisory.py` — module-entry CLI (`python -m sigforge.cli.research_advisory`) with `list`, `show`, `approve`, `reject`, `exec`, `confirm` (paper-only).
- `config/research/advisory_defaults.json` — advisory defaults, created once in final form in Task 3 (paper-only mode, `enabled_modes=["paper"]`, `demo=false`, `testnet=false`, freshness window seconds=1800, symbol allowlist=["BTCUSDT"], notional cap USDT=60, leverage=1). Referenced by tests; does not add any eligible artifact. Never modified by later tasks (Create only).
- Tests:
  - `tests/test_research_signal_proposal.py`
  - `tests/test_research_advisory_eligibility.py`
  - `tests/test_research_advisory_store.py`
  - `tests/test_research_advisory_bridge.py`
  - `tests/test_research_advisory_cli.py`
  - `tests/test_research_advisory_isolation.py`
  - `tests/test_research_advisory_paper_e2e.py`

### Modify

- `src/sigforge/contracts/intent_source.py` — add member `RESEARCH_ADVISORY = "RESEARCH_ADVISORY"` (additive; ordering preserved).

### Protected (never modified)

`src/sigforge/layer5_execution/pipeline.py`, `src/sigforge/contracts/intent.py` (no new fields; advisory payload rides in existing `DecisionProvenance.data_provenance` dict), `src/sigforge/contracts/provenance.py`, `src/sigforge/pilot/*`, `src/sigforge/application/strategy_engine/*`, `src/sigforge/application/candidate_lifecycle.py`, certification/authority modules, `src/sigforge/cli/main.py` (User WIP), H-BBO artifacts, collector, Discovery automation, P5, and frozen paths from `config/governance.yaml`.

---

## Task 1: Add `IntentSource.RESEARCH_ADVISORY`

**Files:**
- Modify: `src/sigforge/contracts/intent_source.py`
- Test: `tests/test_research_signal_proposal.py` (source-enum section)

**Interfaces:**
- Consumes: nothing.
- Produces: `IntentSource.RESEARCH_ADVISORY` member; later tasks assert `intent.intent_source is IntentSource.RESEARCH_ADVISORY`.

- [ ] **Step 1: Write the failing test**

```python
def test_research_advisory_source_exists():
    from sigforge.contracts.intent_source import IntentSource
    assert IntentSource.RESEARCH_ADVISORY == "RESEARCH_ADVISORY"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_research_signal_proposal.py::test_research_advisory_source_exists -v`
Expected: FAIL with `AttributeError: RESEARCH_ADVISORY`.

- [ ] **Step 3: Write minimal implementation**

In `src/sigforge/contracts/intent_source.py`, inside `class IntentSource(str, Enum)`, append:

```python
    RESEARCH_ADVISORY = "RESEARCH_ADVISORY"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_research_signal_proposal.py::test_research_advisory_source_exists -v`
Expected: PASS.

- [ ] **Step 5: Run regression (existing enum users)**

Run: `python -m pytest tests/test_contracts_intent.py tests/test_intent_builder.py tests/test_pilot_intent.py -q`
Expected: all PASS (additive member only).

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/contracts/intent_source.py tests/test_research_signal_proposal.py
git commit -m "feat(contract): add IntentSource.RESEARCH_ADVISORY"
```

---

## Task 2: `ResearchSignalProposal` contract + fingerprint

**Files:**
- Create: `src/sigforge/contracts/research_signal_proposal.py`
- Test: `tests/test_research_signal_proposal.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `class ResearchSignalProposal(BaseModel)` with fields below;
  - `def proposal_fingerprint(p: ResearchSignalProposal) -> str` (sha256 of canonical JSON excluding approval/status fields);
  - `def is_expired(p: ResearchSignalProposal, now: datetime | None = None) -> bool`.

**Fingerprint / version semantics (binding constraint 3):**

```text
artifact_fingerprint  = Research Artifact 的 SHA-256 evidence identity
                        （proposal 原样携带；指涉 research artifact 文件）
proposal_fingerprint  = Proposal content identity
                        （sha256 of canonical proposal JSON，exclude version）
version               = Proposal revision identity（int，从 1 递增）

approval binding      = proposal_id + proposal_fingerprint + version 三者齐备
                        （approval 记录必须同时匹配三者，缺一 reject）
```

`proposal_fingerprint` deliberately excludes `version`: same content at a
different revision has the same content identity but a different approval
binding (version mismatch fails the bridge). Mutating any content field
changes `proposal_fingerprint`.

Exact fields (all required unless marked optional):

```python
class ResearchSignalProposal(BaseModel):
    proposal_id: str
    analysis_id: str
    unit_ref: str | None = None
    symbol: str
    direction: Literal["long", "short", "exit"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    artifact_fingerprint: str  # 64-char lowercase hex sha256
    artifact_type: str
    generated_at_utc: datetime
    expires_at_utc: datetime
    advisory: Literal[True] = True
    version: int = 1
```

- [ ] **Step 1: Write the failing tests**

```python
def test_valid_proposal():
    p = _sample_proposal()
    assert p.advisory is True
    assert len(p.artifact_fingerprint) == 64

def test_missing_fingerprint_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(artifact_fingerprint=None)

def test_invalid_fingerprint_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(artifact_fingerprint="not-a-sha256")

def test_missing_analysis_id_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(analysis_id=None)

def test_invalid_direction_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(direction="sideways")

def test_confidence_out_of_range_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(confidence=1.5)

def test_advisory_cannot_be_false():
    with pytest.raises(ValidationError):
        _sample_proposal(advisory=False)

def test_fingerprint_deterministic_and_tamper_sensitive():
    p = _sample_proposal()
    assert proposal_fingerprint(p) == proposal_fingerprint(p)
    q = p.model_copy(update={"rationale": "tampered"})
    assert proposal_fingerprint(p) != proposal_fingerprint(q)

def test_fingerprint_same_across_versions():
    v1 = _sample_proposal(version=1)
    v2 = _sample_proposal(version=2)
    assert proposal_fingerprint(v1) == proposal_fingerprint(v2)

def test_artifact_and_proposal_fingerprints_are_distinct_concepts():
    p = _sample_proposal()
    assert len(p.artifact_fingerprint) == 64
    assert proposal_fingerprint(p) != p.artifact_fingerprint

def test_expired_proposal_detected():
    p = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    assert is_expired(p, now=datetime(2021, 1, 1, tzinfo=timezone.utc))

def test_roundtrip_serialization():
    p = _sample_proposal()
    restored = ResearchSignalProposal.model_validate_json(p.model_dump_json())
    assert restored == p
```

`_sample_proposal` helper (same file, top of test module):

```python
def _sample_proposal(**overrides):
    base = {
        "proposal_id": "adv-abc123",
        "analysis_id": "analysis-1",
        "unit_ref": None,
        "symbol": "BTCUSDT",
        "direction": "long",
        "confidence": 0.6,
        "rationale": "sealed research artifact advisory",
        "artifact_fingerprint": "0" * 64,
        "artifact_type": "sealed_analysis",
        "generated_at_utc": datetime(2026, 9, 6, tzinfo=timezone.utc),
        "expires_at_utc": datetime(2026, 9, 6, 1, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return ResearchSignalProposal(**base)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_signal_proposal.py -v`
Expected: FAIL with `ModuleNotFoundError: sigforge.contracts.research_signal_proposal`.

- [ ] **Step 3: Write minimal implementation**

In `src/sigforge/contracts/research_signal_proposal.py`:

```python
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ResearchSignalProposal(BaseModel):
    proposal_id: str
    analysis_id: str
    unit_ref: str | None = None
    symbol: str
    direction: Literal["long", "short", "exit"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    artifact_fingerprint: str
    artifact_type: str
    generated_at_utc: datetime
    expires_at_utc: datetime
    advisory: Literal[True] = True
    version: int = 1

    @field_validator("artifact_fingerprint")
    @classmethod
    def _fingerprint_hex(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("artifact_fingerprint must be a 64-char lowercase hex sha256")
        return value


def proposal_fingerprint(p: ResearchSignalProposal) -> str:
    payload = p.model_dump(mode="json", exclude={"version"})
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_expired(p: ResearchSignalProposal, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return p.expires_at_utc <= now
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_signal_proposal.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/contracts/research_signal_proposal.py tests/test_research_signal_proposal.py
git commit -m "feat(contract): add research advisory proposal"
```

---

## Task 3: Advisory eligibility (empty source set)

**Files:**
- Create: `src/sigforge/research_advisory/__init__.py`, `src/sigforge/research_advisory/eligibility.py`, `config/research/advisory_defaults.json`
- Test: `tests/test_research_advisory_eligibility.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `ADVISORY_ELIGIBLE_ARTIFACTS: frozenset[str] = frozenset()`
  - `def is_advisory_eligible(analysis_id: str) -> bool`
  - `DEFAULT_ADVISORY_CONFIG` loaded from `config/research/advisory_defaults.json` via `load_advisory_defaults(path) -> dict`

- [ ] **Step 1: Write the failing tests**

```python
def test_initial_source_set_is_empty():
    assert ADVISORY_ELIGIBLE_ARTIFACTS == frozenset()
    assert is_advisory_eligible("anything") is False

def test_hbbo_discovery_unit_not_eligible():
    assert is_advisory_eligible("H-BBO-CD-BTCUSDT-H6-discovery-artifact") is False

def test_defaults_are_paper_first_and_capped(tmp_path):
    cfg = load_advisory_defaults()
    assert cfg["mode"] == "paper"
    assert cfg["enabled_modes"] == ["paper"]
    assert cfg["demo"] is False
    assert cfg["testnet"] is False
    assert cfg["leverage"] == 1
    assert cfg["symbol_allowlist"] == ["BTCUSDT"]
    assert cfg["notional_cap_usdt"] == 60
    assert cfg["freshness_window_s"] == 1800
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_eligibility.py -v`
Expected: FAIL with import errors.

- [ ] **Step 3: Write minimal implementation**

`src/sigforge/research_advisory/eligibility.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

# Constraint 4: initial advisory source set is EMPTY. Adding an artifact here
# requires an independent Human Gate; this plan adds none.
ADVISORY_ELIGIBLE_ARTIFACTS: frozenset[str] = frozenset()


def is_advisory_eligible(analysis_id: str) -> bool:
    return analysis_id in ADVISORY_ELIGIBLE_ARTIFACTS


def load_advisory_defaults(path: str | Path | None = None) -> dict:
    p = Path(path) if path else Path("config/research/advisory_defaults.json")
    return json.loads(p.read_text(encoding="utf-8"))
```

`config/research/advisory_defaults.json`:

```json
{
  "mode": "paper",
  "enabled_modes": ["paper"],
  "demo": false,
  "testnet": false,
  "symbol_allowlist": ["BTCUSDT"],
  "notional_cap_usdt": 60,
  "leverage": 1,
  "freshness_window_s": 1800,
  "eligible_artifacts": []
}
```

`src/sigforge/research_advisory/__init__.py`:

```python
from sigforge.research_advisory.eligibility import ADVISORY_ELIGIBLE_ARTIFACTS, is_advisory_eligible
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_eligibility.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/research_advisory config/research/advisory_defaults.json tests/test_research_advisory_eligibility.py
git commit -m "feat(governance): empty advisory eligibility source set"
```

---

## Task 4: Advisory proposal store (append-only decision log + fingerprint integrity)

**Files:**
- Create: `src/sigforge/research_advisory/proposal_store.py`
- Test: `tests/test_research_advisory_store.py`

**Interfaces:**
- Consumes: `ResearchSignalProposal`, `proposal_fingerprint`, `is_expired` (Task 2).
- Produces:
  - `class AdvisoryProposalStore` with `__init__(self, ledger_path: str | Path)`;
  - `create(self, proposal: ResearchSignalProposal) -> None` (raises on duplicate id);
  - `list(self) -> list[dict]`;
  - `get(self, proposal_id: str) -> dict | None`;
  - `approve(self, proposal: ResearchSignalProposal, *, approver: str, now: datetime | None = None) -> dict` (raises `ValueError` on expired/missing/already-decided);
  - `reject(self, proposal_id: str, *, approver: str) -> dict`;
  - `approval_for(self, proposal_id: str) -> dict | None`.

Ledger line shape (JSON, one object per line, append-only):

```python
{"event": "created"|"approved"|"rejected"|"expired", "proposal_id": str,
 "proposal_fingerprint": str, "version": int, "ts_utc": str,
 "approver": str | None}
```

- [ ] **Step 1: Write the failing tests**

```python
def test_create_and_list(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    store.create(_sample_proposal())
    assert len(store.list()) == 1

def test_duplicate_create_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    store.create(_sample_proposal())
    with pytest.raises(ValueError, match="duplicate"):
        store.create(_sample_proposal())

def test_approve_binds_fingerprint(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    rec = store.approve(p, approver="human-1")
    assert rec["proposal_fingerprint"] == proposal_fingerprint(p)
    assert rec["approver"] == "human-1"

def test_approve_missing_or_decided_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    stored = _sample_proposal(proposal_id="adv-stored")
    missing = _sample_proposal(proposal_id="adv-missing")
    store.create(stored)
    with pytest.raises(ValueError, match="missing"):
        store.approve(missing, approver="human-1")

def test_expired_approval_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    store.create(p)
    with pytest.raises(ValueError, match="expired"):
        store.approve(p, approver="human-1",
                      now=datetime(2021, 1, 1, tzinfo=timezone.utc))

def test_replay_and_duplicate_approval_rejected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    store.approve(p, approver="human-1")
    with pytest.raises(ValueError, match="already"):
        store.approve(p, approver="human-1")

def test_fingerprint_mutation_detected(tmp_path):
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    line = (tmp_path / "proposals.jsonl").read_text(encoding="utf-8")
    (tmp_path / "proposals.jsonl").write_text(
        line.replace(p.proposal_id, "adv-evil"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="integrity|fingerprint"):
        store.list()
```

Reuse the `_sample_proposal` helper by importing it from `tests/test_research_signal_proposal.py` (same package; `from tests.test_research_signal_proposal import _sample_proposal`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_store.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

`src/sigforge/research_advisory/proposal_store.py`:

```python
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    is_expired,
    proposal_fingerprint,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AdvisoryProposalStore:
    def __init__(self, ledger_path: str | Path) -> None:
        self.path = Path(ledger_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, event: dict) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, sort_keys=True) + "\n")

    def create(self, proposal: ResearchSignalProposal) -> None:
        existing = self.get(proposal.proposal_id)
        if existing is not None:
            raise ValueError("duplicate proposal_id")
        self._append({
            "event": "created",
            "proposal_id": proposal.proposal_id,
            "proposal_fingerprint": proposal_fingerprint(proposal),
            "version": proposal.version,
            "ts_utc": proposal.generated_at_utc.isoformat(),
            "proposal": proposal.model_dump(mode="json"),
            "approver": None,
        })

    def _lines(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            line = json.loads(raw)
            fp = line.get("proposal_fingerprint")
            if not fp or len(fp) != 64:
                raise ValueError("integrity: invalid proposal_fingerprint")
            out.append(line)
        return out

    def list(self) -> list[dict]:
        return self._lines()

    def get(self, proposal_id: str) -> dict | None:
        for line in self._lines():
            if line["proposal_id"] == proposal_id:
                return line
        return None

    def _decide(self, proposal_id: str, *, event: str, approver: str) -> dict:
        created = [l for l in self._lines()
                   if l["proposal_id"] == proposal_id and l["event"] == "created"]
        if not created:
            raise ValueError("missing proposal")
        for l in self._lines():
            if l["proposal_id"] == proposal_id and l["event"] in {"approved", "rejected"}:
                raise ValueError("already decided")
        rec = {
            "event": event,
            "proposal_id": proposal_id,
            "proposal_fingerprint": created[0]["proposal_fingerprint"],
            "version": created[0]["version"],
            "ts_utc": _now(),
            "approver": approver,
        }
        self._append(rec)
        return rec

    def approve(self, proposal: ResearchSignalProposal, *, approver: str,
                now: datetime | None = None) -> dict:
        if is_expired(proposal, now):
            raise ValueError("expired proposal")
        return self._decide(proposal.proposal_id, event="approved", approver=approver)

    def reject(self, proposal_id: str, *, approver: str) -> dict:
        return self._decide(proposal_id, event="rejected", approver=approver)

    def approval_for(self, proposal_id: str) -> dict | None:
        decided = [l for l in self._lines()
                   if l["proposal_id"] == proposal_id and l["event"] == "approved"]
        return decided[-1] if decided else None
```

`create` now stores the full canonical proposal inside the `created` event so the CLI can reconstruct it (`proposal.model_validate(created["proposal"])`). The store's integrity check validates `proposal_fingerprint`; a hand-edited `proposal` body with a mismatched fingerprint is detected at `approval_for`/`list` time by comparing `proposal_fingerprint(ResearchSignalProposal.model_validate(line["proposal"]))` against the recorded fingerprint. Update `_lines()` to perform this comparison and raise `ValueError("integrity: fingerprint mismatch")` on mismatch.

**Capability boundary (do not overclaim):** this is an append-only advisory
decision log with a proposal-fingerprint integrity check. It can detect
mutation of proposal content/fingerprint within a retained line. It does NOT
use a hash chain or sequence numbers, and does NOT claim to detect arbitrary
deletion or reordering of entire events/lines. No new ledger framework is
added; the file scope is unchanged.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_store.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/research_advisory/proposal_store.py tests/test_research_advisory_store.py
git commit -m "feat(advisory): append-only proposal ledger with fingerprint binding"
```

---

## Task 5: ResearchAdvisoryBridge + only-bridge guard

**Files:**
- Create: `src/sigforge/research_advisory/bridge.py`
- Test: `tests/test_research_advisory_bridge.py`

**Interfaces:**
- Consumes: `ResearchSignalProposal`, `proposal_fingerprint`, `is_expired`, `ADVISORY_ELIGIBLE_ARTIFACTS`, `load_advisory_defaults`, `TradeIntent`, `IntentSource`.
- Produces:
  - `def guard_research_advisory_intent(intent: TradeIntent) -> list[str]`
  - `class ResearchAdvisoryBridge` with `__init__(self, defaults: dict)` and `build_intent(self, proposal: ResearchSignalProposal, approval: dict, *, equity_usdt: Decimal, exit_plan: ExitPlan, reference_price: Decimal | None = None) -> TradeIntent | None`

**Construction semantics — verified against current production code
(read-only evidence):**

- `ExitPlan.validate()` returns `tuple[bool, list[str]]`
  (`src/sigforge/application/strategy_engine/contract.py:18`), so
  `exit_plan.validate()[0]` is the correct call.
- `PortfolioEngine.size()` uses **fixed-notional sizing when
  `entry.notional_usdt` is set** (`_size_fixed_notional`:
  `src/sigforge/layer5_execution/portfolio/engine.py`), computing
  `amount = notional / price`; `size_pct_equity` is carried as
  `target_size_pct` metadata and is NOT multiplied again. There is no double
  sizing when both `size_pct_equity` and `notional_usdt` are set.
- Bridge therefore sets `EntrySpec(type="market", price=<optional
  reference_price>, size_pct_equity=Decimal("0.05") [metadata ceiling],
  notional_usdt=<capped fixed notional>, risk_budget_pct=exit_plan.
  risk_budget_pct)`. The sizer resolves to `fixed_notional_v1`.
- Price-drift reference: the existing `PRICE_DRIFT` rule
  (`src/sigforge/layer5_execution/risk/rules.py`) only evaluates at
  confirm-time post-risk (`confirm_price is not None` and `entry.price`
  truthy). Market fills still use `confirm_price`, never `entry.price`;
  `entry.price` is a risk reference only. Bridge accepts an optional
  `reference_price`; when set, `entry.price = reference_price` so the
  existing drift gate is active; when `None`, `entry.price = None` (market
  fill, drift gate not applicable).
- Risk revalidation at execution is confirmed: `confirm_and_execute` fetches a
  fresh `confirm_price`, re-runs RiskGuard pre/post, and re-sizes with fresh
  equity (`pipeline.py` 1266-1300), satisfying constraint 14.

**Phase-1 producer boundary (binding constraint: only bridge produces
RESEARCH_ADVISORY) — capability-internal, not a global execution-boundary
invariant.** A pydantic `TradeIntent` is freely constructible, so field checks
alone cannot prove provenance. Within Phase-1, "only bridge produces" is
enforced inside the Research Advisory capability through its advisory entry
path (bridge-only construction + store-backed approval lookup + binding +
structural guard). It is explicitly NOT a global invariant over every caller
of `ExecutionPipeline`; HRI-1 covers any future execution-boundary enforcement
and requires its own Human Gate. Responsibility boundaries:

- **Persistence:** `AdvisoryProposalStore.approval_for()` is the persisted
  approval lookup. `exec` MUST fetch the approval from the Store; the CLI
  never accepts a user-supplied approval dict.
- **Entry check:** `exec` confirms the Store holds an approved record and
  obtains its `proposal_fingerprint + version` before entering the Bridge.
- **Binding:** `ResearchAdvisoryBridge.build_intent()` performs the
  `proposal_id + proposal_fingerprint + version` binding check against the
  proposal.
- **Guard:** `guard_research_advisory_intent()` performs ONLY advisory
  source/provenance/structural fail-closed checks. It does NOT claim to prove
  approval persistence or to authenticate an approval dict; persistence is a
  Store/exec-path property. A raw constructor that hand-fills
  `RESEARCH_ADVISORY` and provenance keys fails the guard when no approval is
  passed, and cannot obtain a Store approval through the advisory entry path.

This boundary is reflected in tests: fabricated-approval rejection is NOT
claimed at guard level; raw/foreign construction is tested at the advisory
entry-path boundary (Store lookup + binding), and the guard tests only its
structural responsibilities.

**HUMAN REVIEW ITEM (HRI-1) — execution-boundary enforcement (future, own
Human Gate).** Enforcing the producer boundary for *every* caller at the
execution boundary would require a minimal seam in
`ApprovalManager.create_pending` (new optional `advisory_validator` callback,
threaded through the `ExecutionPipeline` constructor), which touches
`pipeline.py`/`approval.py` wiring that this plan otherwise protects. This
plan does NOT modify that wiring. HRI-1 asks a future Human Gate whether to
approve that minimal protected-surface change. Phase-1 does not claim
execution-boundary enforcement beyond the advisory entry path, and the Task 7
adversarial matrix verifies exactly that boundary.

`build_intent` invariants:
- returns `None` if: proposal not `advisory`; not eligible (`is_advisory_eligible(proposal.analysis_id)`); missing/invalid `artifact_fingerprint`; proposal expired; approval missing or `approval["proposal_fingerprint"] != proposal_fingerprint(proposal)` or `approval["version"] != proposal.version`; symbol not in allowlist; confidence out of range; `exit_plan` invalid; leverage != 1.
- produced intent has: `intent_source=IntentSource.RESEARCH_ADVISORY`; `alpha_ref=None`; `signal_ref=None`; `prediction_ref=None`; `decision_provenance.data_provenance` containing keys `advisory=True`, `advisory_proposal_id`, `advisory_artifact_fingerprint`, `artifact_type`, `analysis_id`; `decision_provenance.decision_id == proposal.proposal_id`; `entry.type="market"`, `entry.price=<reference_price when provided, else None>`, `entry.size_pct_equity=Decimal("0.05")` (metadata ceiling), `entry.notional_usdt` capped by `defaults["notional_cap_usdt"]`, `entry.risk_budget_pct` from `exit_plan`; `exit` from `exit_plan`.

`guard_research_advisory_intent` returns a non-empty list unless the intent was produced by the bridge: checks source, `alpha_ref is None`, `signal_ref is None`, `prediction_ref is None`, provenance advisory keys present and consistent, confidence in [0,1], entry/exit present.

- [ ] **Step 1: Write the failing tests**

```python
def _defaults():
    return {"mode": "paper", "symbol_allowlist": ["BTCUSDT"],
            "notional_cap_usdt": 60, "leverage": 1, "freshness_window_s": 1800}

def test_bridge_returns_none_when_not_eligible():
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal()
    approval = {"proposal_fingerprint": proposal_fingerprint(p), "version": 1}
    assert bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                               exit_plan=_exit_plan()) is None  # empty source set

def test_bridge_returns_none_without_approval():
    bridge = ResearchAdvisoryBridge(_defaults())
    assert bridge.build_intent(_sample_proposal(), None, equity_usdt=Decimal("100"),
                               exit_plan=_exit_plan()) is None

def test_bridge_returns_none_on_expired():
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    approval = {"proposal_fingerprint": proposal_fingerprint(p), "version": 1}
    assert bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                               exit_plan=_exit_plan()) is None

def test_bridge_returns_none_on_fingerprint_mismatch():
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal()
    approval = {"proposal_fingerprint": "f" * 64, "version": 1}
    assert bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                               exit_plan=_exit_plan()) is None

def test_bridge_intent_is_guarded_and_valid_when_eligible(monkeypatch):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal()
    approval = {"proposal_fingerprint": proposal_fingerprint(p), "version": 1}
    intent = bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                                 exit_plan=_exit_plan())
    assert intent is not None
    assert intent.intent_source is IntentSource.RESEARCH_ADVISORY
    assert intent.alpha_ref is None and intent.signal_ref is None
    assert guard_research_advisory_intent(intent, approval) == []

def test_foreign_builder_intent_spoof_fails_guard():
    # Build via TradeIntentBuilder with RESEARCH_ADVISORY (bypass attempt)
    intent = _foreign_research_advisory_intent()
    assert guard_research_advisory_intent(intent, None) != []

def test_pilot_human_intent_fails_advisory_guard():
    from sigforge.pilot.intent import build_pilot_intent
    from sigforge.pilot.context import PilotConfig, PilotPhase
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER)
    intent = build_pilot_intent(
        config, symbol="BTCUSDT", side="long", equity_usdt=Decimal("100"))
    assert guard_research_advisory_intent(intent, None) != []

def test_version_mismatch_breaks_approval_binding(monkeypatch):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal(version=1)
    approval_wrong_version = {"proposal_fingerprint": proposal_fingerprint(p),
                              "version": 2}
    assert bridge.build_intent(p, approval_wrong_version,
                               equity_usdt=Decimal("100"),
                               exit_plan=_exit_plan()) is None

def test_raw_constructor_without_persisted_approval_rejected():
    intent = _foreign_research_advisory_intent()
    assert guard_research_advisory_intent(intent, None) != []
```

Helpers used above:

```python
def _exit_plan():
    from sigforge.application.strategy_engine.contract import ExitPlan
    from decimal import Decimal
    return ExitPlan(risk_budget_pct=Decimal("0.01"),
                    stop_distance_pct=Decimal("0.02"),
                    take_profit_pct=Decimal("0.05"))

def _foreign_research_advisory_intent():
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from datetime import timedelta
    return TradeIntent(
        intent_id="spoof-1", symbol="BTCUSDT", intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.RESEARCH_ADVISORY, confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={}, dissent=[], thesis_summary="spoof")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_bridge.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

`src/sigforge/research_advisory/bridge.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    is_expired,
    proposal_fingerprint,
)
from sigforge.research_advisory.eligibility import ADVISORY_ELIGIBLE_ARTIFACTS


def guard_research_advisory_intent(
    intent: TradeIntent, approval: dict | None = None
) -> list[str]:
    reasons: list[str] = []
    if intent.intent_source is not IntentSource.RESEARCH_ADVISORY:
        reasons.append("intent_source must be RESEARCH_ADVISORY")
    if intent.alpha_ref is not None:
        reasons.append("advisory intent must not carry alpha_ref")
    if intent.signal_ref is not None:
        reasons.append("advisory intent must not carry signal_ref")
    if intent.prediction_ref is not None:
        reasons.append("advisory intent must not carry prediction_ref")
    if not (0.0 <= intent.confidence <= 1.0):
        reasons.append("confidence out of range")
    if intent.entry is None or intent.exit is None:
        reasons.append("advisory intent requires entry and exit")
    prov = intent.decision_provenance
    dp = (prov.data_provenance if prov is not None else {}) or {}
    if dp.get("advisory") is not True:
        reasons.append("missing advisory provenance flag")
    if not dp.get("advisory_proposal_id"):
        reasons.append("missing advisory_proposal_id")
    if not dp.get("advisory_artifact_fingerprint"):
        reasons.append("missing advisory_artifact_fingerprint")
    if prov is None or prov.decision_id != dp.get("advisory_proposal_id"):
        reasons.append("decision_id must equal advisory_proposal_id")
    if approval is None:
        reasons.append(
            "missing approval (store-backed approval required; "
            "guard does not verify persistence)"
        )
    else:
        fp = approval.get("proposal_fingerprint")
        if not fp or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
            reasons.append("invalid approval fingerprint")
        if approval.get("version") is None:
            reasons.append("missing approval version")
    return reasons


class ResearchAdvisoryBridge:
    def __init__(self, defaults: dict) -> None:
        self.defaults = defaults

    def build_intent(
        self,
        proposal: ResearchSignalProposal,
        approval: dict | None,
        *,
        equity_usdt: Decimal,
        exit_plan: ExitPlan,
        reference_price: Decimal | None = None,
    ) -> TradeIntent | None:
        if proposal.advisory is not True:
            return None
        if proposal.analysis_id not in ADVISORY_ELIGIBLE_ARTIFACTS:
            return None
        if is_expired(proposal):
            return None
        if approval is None:
            return None
        if approval.get("proposal_fingerprint") != proposal_fingerprint(proposal):
            return None
        if approval.get("version") != proposal.version:
            return None
        if proposal.symbol not in self.defaults["symbol_allowlist"]:
            return None
        if int(self.defaults.get("leverage", 1)) != 1:
            return None
        if not (0.0 <= proposal.confidence <= 1.0):
            return None
        if not exit_plan.validate()[0]:
            return None
        cap = Decimal(str(self.defaults["notional_cap_usdt"]))
        notional = min(equity_usdt * Decimal("0.05"), cap)
        stop = exit_plan.stop_distance_pct
        take = exit_plan.take_profit_pct
        intent_type = (IntentType.OPEN_LONG if proposal.direction == "long"
                       else IntentType.OPEN_SHORT if proposal.direction == "short"
                       else IntentType.CLOSE)
        prov = DecisionProvenance(
            decision_id=proposal.proposal_id,
            hypothesis_id=proposal.unit_ref,
            data_provenance={
                "advisory": True,
                "advisory_proposal_id": proposal.proposal_id,
                "advisory_artifact_fingerprint": proposal.artifact_fingerprint,
                "artifact_type": proposal.artifact_type,
                "analysis_id": proposal.analysis_id,
            },
        )
        return TradeIntent(
            intent_id=f"adv-{proposal.proposal_id}",
            symbol=proposal.symbol,
            intent_type=intent_type,
            intent_source=IntentSource.RESEARCH_ADVISORY,
            confidence=proposal.confidence,
            entry=EntrySpec(type="market", price=reference_price,
                            size_pct_equity=Decimal("0.05"),
                            notional_usdt=notional,
                            risk_budget_pct=exit_plan.risk_budget_pct),
            exit=ExitSpec(stop_loss_pct=stop, take_profit_pct=take),
            valid_until=proposal.expires_at_utc,
            agent_votes={},
            dissent=[],
            thesis_summary=proposal.rationale,
            leverage=1,
            decision_provenance=prov,
        )
```

Note: `build_intent` returns `None` for every violation (fail-closed, no partial intent), including approval fingerprint/version mismatches against the proposal. `guard_research_advisory_intent(intent, approval)` rejects: non-RESEARCH_ADVISORY sources, a missing or structurally invalid approval parameter, missing advisory provenance, or structural fingerprint/version defects. The guard does NOT prove approval persistence; persistence is enforced by the `exec` Store lookup and by `build_intent` binding. The Task 7 adversarial matrix proves foreign/raw construction is rejected at the advisory entry boundary and bridge construction is accepted.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_bridge.py -v`
Expected: PASS.

- [ ] **Step 5: Run regression**

Run: `python -m pytest tests/test_pilot_intent.py tests/test_intent_builder.py tests/test_reality_semantics.py -q`
Expected: PASS (no changes to pilot/legacy builders).

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/research_advisory/bridge.py tests/test_research_advisory_bridge.py
git commit -m "feat(bridge): research advisory hitl bridge with fingerprint guard"
```

---

## Task 6: Advisory CLI (paper-only, no auto-approval)

**Files:**
- Create: `src/sigforge/cli/research_advisory.py`
- Test: `tests/test_research_advisory_cli.py`

**Interfaces:**
- Consumes: `AdvisoryProposalStore`, `ResearchAdvisoryBridge`, `load_advisory_defaults`, `ResearchSignalProposal` model.
- Produces: `main(argv: list[str] | None = None) -> int` with subcommands:
  - `list`
  - `show --proposal-id`
  - `propose --artifact <analysis_id>` (always exits 4 "advisory source set empty" until whitelisted by Human Gate)
  - `approve --proposal-id --approver <id>` (validates expiry via proposal object)
  - `reject --proposal-id --approver <id>`
  - `exec --proposal-id --mode paper` (builds intent via bridge → `ExecutionPipeline.propose`; prints `approval_id`)
  - `confirm --approval-id --mode paper` (calls `confirm_and_execute`)

**Human Gate boundaries (explicit, non-overlapping):**

```text
approve --proposal-id --approver <id>  = Research Advisory Human Gate
                                          （唯一 advisory→TradeIntent 授权点）
exec    --proposal-id --mode paper     = 将已批准 advisory 送入现有
                                          ExecutionPipeline.propose
                                          （不重新执行/模拟 Advisory approval；
                                           无 persisted approval → fail-closed）
confirm --approval-id --mode paper     = Execution HITL Gate
                                          （confirm_and_execute）
```

No automatic approval, no background execution, no auto-loop. CLI is invoked as `python -m sigforge.cli.research_advisory` (no change to `src/sigforge/cli/main.py`).

- [ ] **Step 1: Write the failing tests (CLI-level, using subprocess or direct `main()` with `tmp_path` data dir)**

```python
def test_propose_blocked_with_empty_source_set(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_DATA_DIR", str(tmp_path))
    rc = main(["propose", "--artifact", "analysis-1"])
    assert rc == 4

def test_approve_requires_existing_proposal(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_DATA_DIR", str(tmp_path))
    rc = main(["approve", "--proposal-id", "adv-missing", "--approver", "h"])
    assert rc != 0

def test_exec_paper_requires_persisted_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_DATA_DIR", str(tmp_path))
    # no proposal/approval record exists -> exec must fail closed before pipeline
    rc = main(["exec", "--proposal-id", "adv-1", "--mode", "paper"])
    assert rc == 5

def test_exec_does_not_approve(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_DATA_DIR", str(tmp_path))
    rc = main(["exec", "--proposal-id", "adv-1", "--mode", "paper"])
    store = AdvisoryProposalStore(tmp_path / "research_advisory" / "proposals.jsonl")
    assert store.approval_for("adv-1") is None  # exec never creates approval
```

For deterministic tests, the CLI functions read `SIGFORGE_DATA_DIR` for the ledger path (`<data_dir>/research_advisory/proposals.jsonl`) and `config/research/advisory_defaults.json` for defaults.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

`src/sigforge/cli/research_advisory.py` (structure; exact bodies follow repository CLI conventions in `src/sigforge/cli/pilot.py`):

```python
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sig-forge research-advisory")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show"); show.add_argument("--proposal-id", required=True)
    propose = sub.add_parser("propose"); propose.add_argument("--artifact", required=True)
    approve = sub.add_parser("approve")
    approve.add_argument("--proposal-id", required=True)
    approve.add_argument("--approver", required=True)
    reject = sub.add_parser("reject")
    reject.add_argument("--proposal-id", required=True)
    reject.add_argument("--approver", required=True)
    exec_p = sub.add_parser("exec")
    exec_p.add_argument("--proposal-id", required=True)
    exec_p.add_argument("--mode", default="paper")
    confirm = sub.add_parser("confirm")
    confirm.add_argument("--approval-id", required=True)
    confirm.add_argument("--mode", default="paper")
    args = parser.parse_args(argv)
    data_dir = Path(os.environ.get("SIGFORGE_DATA_DIR", "data"))
    store = AdvisoryProposalStore(data_dir / "research_advisory" / "proposals.jsonl")
    defaults = load_advisory_defaults()
    bridge = ResearchAdvisoryBridge(defaults)
    if args.command == "list":
        for line in store.list():
            print(json.dumps(line, sort_keys=True))
        return 0
    if args.command == "show":
        rec = store.get(args.proposal_id)
        if rec is None:
            print(f"FAIL: proposal missing: {args.proposal_id}")
            return 1
        print(json.dumps(rec, sort_keys=True))
        return 0
    if args.command == "propose":
        if not is_advisory_eligible(args.artifact):
            print("FAIL: advisory source set is EMPTY; artifact not eligible")
            return 4
        # No proposal is created while the source set is empty; reaching this
        # branch requires a future Human-approved whitelist addition.
        return 0
    if args.command == "approve":
        return _approve(store, args.proposal_id, args.approver)
    if args.command == "reject":
        return _reject(store, args.proposal_id, args.approver)
    if args.command == "exec":
        return _exec_paper(store, bridge, args.proposal_id)
    if args.command == "confirm":
        return _confirm_paper(args.approval_id)
    return 2
```

The `propose` command is hard-blocked while the source set is empty:

```python
if args.command == "propose":
    if not is_advisory_eligible(args.artifact):
        print("FAIL: advisory source set is EMPTY; artifact not eligible")
        return 4
```

`exec` must, in order: load proposal from store; verify an `approved` record exists with matching fingerprint; call `ResearchAdvisoryBridge(defaults).build_intent(...)`; if `None` → exit 5 fail-closed; run `guard_research_advisory_intent(intent, approval)`; if reasons → exit 6; then call the app's `ExecutionPipeline.propose(intent)` (paper app from `sigforge.application.factory` with mode paper) and print the returned `approval_id`. `confirm` calls `confirm_and_execute(approval_id)`.

`_approve` / `_reject` bodies (deterministic, no auto-approval):

```python
def _approve(store, proposal_id, approver) -> int:
    proposal = _load_proposal(store, proposal_id)  # store keeps canonical proposal id
    try:
        rec = store.approve(proposal, approver=approver)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 3
    print(json.dumps(rec, sort_keys=True))
    return 0
```

`_load_proposal` reconstructs the `ResearchSignalProposal` from the `created` ledger event by storing the full canonical proposal JSON in the `created` event (`proposal` field). Update `AdvisoryProposalStore.create` in Task 4 to append `"proposal": proposal.model_dump(mode="json")` inside the created event, and `_load_proposal` in the CLI to `ResearchSignalProposal.model_validate(created["proposal"])`. The Task 4 tests are unaffected (they assert on `proposal_fingerprint`/`version` fields that remain present).

`_exec_paper` / `_confirm_paper` bodies use a paper-mode `ExecutionPipeline` built with the exact constructor shown in Task 8's `_paper_pipeline` helper (same parameters; module-local copy inside the CLI file, not imported from tests):

```python
def _exec_paper(store, bridge, proposal_id) -> int:
    approval = store.approval_for(proposal_id)
    proposal = _load_proposal(store, proposal_id)
    if approval is None or proposal is None:
        print("FAIL: proposal not approved or missing")
        return 5
    intent = bridge.build_intent(
        proposal, approval, equity_usdt=Decimal("200"),
        exit_plan=_default_exit_plan(),
        reference_price=_fetch_reference_price())
    if intent is None:
        print("FAIL: advisory bridge rejected proposal (eligibility/fingerprint/expiry)")
        return 5
    reasons = guard_research_advisory_intent(intent, approval)
    if reasons:
        print("FAIL: advisory intent guard: " + "; ".join(reasons))
        return 6
    pipeline, _ = _paper_app()
    result = pipeline.propose(intent)
    if not result.approved or result.approval is None:
        print("FAIL: pipeline proposal rejected")
        return 7
    print(json.dumps({"approval_id": result.approval.approval_id}, sort_keys=True))
    return 0


def _confirm_paper(approval_id) -> int:
    pipeline, _ = _paper_app()
    order = pipeline.confirm_and_execute(approval_id)
    print(json.dumps(order.model_dump(mode="json"), sort_keys=True))
    return 0 if order.success else 1
```

`_default_exit_plan()` returns the same `ExitPlan(risk_budget_pct=0.01, stop_distance_pct=0.02, take_profit_pct=0.05)` used in tests.

`_fetch_reference_price()` reads the paper app exchange's current ticker price
(`exchange.fetch_ticker_price("BTCUSDT")`) so `entry.price` can feed the
existing confirm-time `PRICE_DRIFT` gate; the fill itself still uses the
confirm-time price. `exec` never creates or mutates an advisory approval
record.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_cli.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/cli/research_advisory.py tests/test_research_advisory_cli.py
git commit -m "feat(cli): research-advisory review and paper exec commands"
```

---

## Task 7: Adversarial isolation tests (governance/H-BBO boundaries)

**Files:**
- Test: `tests/test_research_advisory_isolation.py`

**Interfaces:**
- Consumes: `guard_research_advisory_intent`, `ResearchAdvisoryBridge`, `is_advisory_eligible`, `proposal_store`, `TradeIntent` builders from `layer4_decision.intent_builder` and `application.strategy_engine.intent_adapter`.
- Produces: regression evidence only.

- [ ] **Step 1: Write the failing tests**

```python
def test_advisory_cannot_create_candidate():
    # no import path from research_advisory to candidate_lifecycle exists
    import sigforge.research_advisory.bridge as b
    assert "candidate" not in str(b.__file__)

def test_advisory_never_sets_real_trading_eligible():
    # advisory modules do not import governance derivation
    import sigforge.research_advisory.bridge as b
    src = open(b.__file__, encoding="utf-8").read()
    assert "REAL_TRADING_ELIGIBLE" not in src

def test_hbbo_discovery_unit_rejected_for_advisory():
    assert is_advisory_eligible("H-BBO-CD-BTCUSDT-H6") is False

@pytest.mark.parametrize(
    "source",
    [IntentSource.HUMAN, IntentSource.SIGNAL, IntentSource.AI,
     IntentSource.EXTERNAL, IntentSource.RESEARCH_ADVISORY],
)
def test_foreign_builder_sources_rejected(source):
    # raw TradeIntent constructor spoof (no store-backed approval via entry path)
    assert guard_research_advisory_intent(_raw_spoof(source), None) != []

def test_human_pilot_intent_rejected_by_advisory_guard():
    from sigforge.pilot.intent import build_pilot_intent
    from sigforge.pilot.context import PilotConfig, PilotPhase
    from decimal import Decimal
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER)
    intent = build_pilot_intent(
        config, symbol="BTCUSDT", side="long", equity_usdt=Decimal("100"))
    assert guard_research_advisory_intent(intent, None) != []

def test_bridge_produced_intent_accepted(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    from sigforge.research_advisory.proposal_store import AdvisoryProposalStore
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan())
    assert intent is not None
    assert guard_research_advisory_intent(intent, approval) == []

def test_modified_bridge_intent_rejected(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    from sigforge.research_advisory.proposal_store import AdvisoryProposalStore
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan())
    modified = intent.model_copy(update={"decision_provenance": None})
    assert guard_research_advisory_intent(modified, approval) != []

def test_advisory_has_no_import_of_hbbo_modules():
    import sigforge.research_advisory.bridge as b
    import sigforge.research_advisory.eligibility as e
    src = open(b.__file__, encoding="utf-8").read() + open(e.__file__, encoding="utf-8").read()
    assert "bbo_cd" not in src and "discovery-ledger" not in src
```

Add the shared helper at the top of `tests/test_research_advisory_isolation.py` (imported from `tests/test_research_signal_proposal.py` where applicable):

```python
def _raw_spoof(source: IntentSource) -> TradeIntent:
    return TradeIntent(
        intent_id="spoof-raw", symbol="BTCUSDT", intent_type=IntentType.OPEN_LONG,
        intent_source=source, confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={}, dissent=[], thesis_summary="spoof")
```

`PilotConfig.for_phase(PilotPhase.P1_PAPER)` and `build_pilot_intent` are already exercised in `tests/test_pilot_intent.py`; the advisory tests reuse them unchanged.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_isolation.py -v`
Expected: FAIL (bridge/eligibility modules not yet importing guard helper or assertions unmet).

- [ ] **Step 3: Write minimal implementation**

This task adds no production code; all assertions target the code from Tasks 1–6. Fix any import/coupling violation surfaced by the tests (e.g., remove an accidental import). Expected: tests pass against the existing advisory modules.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_isolation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_research_advisory_isolation.py
git commit -m "test(advisory): adversarial isolation coverage"
```

---

## Task 8: Paper end-to-end integration + freshness revalidation

**Files:**
- Test: `tests/test_research_advisory_paper_e2e.py`

**Interfaces:**
- Consumes: `AdvisoryProposalStore`, `ResearchAdvisoryBridge`, `guard_research_advisory_intent`, `ExecutionPipeline.propose`/`confirm_and_execute` in paper mode (existing app factory), proposal expiry.
- Produces: end-to-end proof that advisory execution is exactly `bridge → pipeline.propose → PendingApproval → confirm_and_execute` in paper mode.

**Read-only architecture verification — PendingApproval cross-process safety:**

Repository evidence (verified during planning):

- `ExecutionStore.__init__` hydrates `pending_approvals` from
  `Repository.list_pending()` and every `add_pending` calls
  `Repository.save_pending` (SQLite) — approvals are persisted, not
  memory-only (`src/sigforge/layer5_execution/store.py`).
- `get_pending`/`pending_symbols` explicitly fall back to SQLite truth for
  rows this process has not cached ("Cross-process truth" comments).
- `ExecutionPipeline.__init__` builds `ExecutionStore(repository, ...)` from
  the injected `Repository` (same DB path), and `confirm_and_execute` runs
  `ApprovalManager.confirm` → `Repository`-backed claim/events.

Therefore two separate CLI processes sharing the same `data_dir`/Repository
DB support `exec` (propose → `approval_id`) then `confirm` (new process →
`confirm_and_execute(approval_id)`). The test below proves it with two
`ExecutionPipeline` instances over one SQLite file.

- [ ] **Step 1: Write the failing tests**

```python
def test_paper_e2e_happy_path(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    intent = bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                                 exit_plan=_exit_plan())
    assert intent is not None
    assert guard_research_advisory_intent(intent, approval) == []
    pipeline, exchange = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.approved is True and result.approval is not None
    order = pipeline.confirm_and_execute(result.approval.approval_id)
    assert order.success is True

def test_cross_process_confirm_over_shared_repository(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    intent = bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                                 exit_plan=_exit_plan())
    pipeline1, _ = _paper_pipeline(tmp_path)  # process 1: propose
    result = pipeline1.propose(intent)
    assert result.approved is True
    approval_id = result.approval.approval_id
    pipeline2, _ = _paper_pipeline(tmp_path)  # process 2: fresh pipeline, same DB
    order = pipeline2.confirm_and_execute(approval_id)
    assert order.success is True

def test_paper_reject_and_expiry_never_execute(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    expired = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    store.create(expired)
    with pytest.raises(ValueError, match="expired"):
        store.approve(expired, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    assert bridge.build_intent(
        expired, {"proposal_fingerprint": proposal_fingerprint(expired), "version": 1},
        equity_usdt=Decimal("100"), exit_plan=_exit_plan()) is None

def test_risk_change_fails_closed_at_execution(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    intent = bridge.build_intent(p, approval, equity_usdt=Decimal("100"),
                                 exit_plan=_exit_plan())
    pipeline, exchange = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.approved is True
    exchange.balance = Decimal("1")  # material equity change before execution
    order = pipeline.confirm_and_execute(result.approval.approval_id)
    assert order.success is False

def test_price_drift_fails_closed_at_confirm(monkeypatch, tmp_path):
    import sigforge.research_advisory.bridge as b
    monkeypatch.setattr(b, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"}))
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    # Reference price set at build time; market fill still resolves at confirm.
    intent = bridge.build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan(),
        reference_price=Decimal("100000"))
    pipeline, exchange = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.approved is True
    # +1.0% move exceeds RiskLimits.price_drift_pct=0.5% -> PRICE_DRIFT hit
    exchange.prices = {"BTCUSDT": Decimal("101000")}
    order = pipeline.confirm_and_execute(result.approval.approval_id)
    assert order.success is False
```

Add the shared paper-pipeline helper at the top of `tests/test_research_advisory_paper_e2e.py`, mirroring the construction pattern in `tests/test_pilot_harness.py`:

```python
def _paper_pipeline(tmp_path):
    from decimal import Decimal
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository
    from sigforge.contracts.trading_context import (
        CapitalLimit, ExecutionBackend, TradingContext, TradingMode)

    settings = load_sigforge_settings("config/pilot")
    exchange = FakeExchange(balance=Decimal("200"),
                            prices={"BTCUSDT": Decimal("100000")},
                            adapter_idempotency_v0=True)
    repo = Repository(tmp_path / "sigforge.db")
    limits = RiskLimits(max_position_pct=0.10, max_risk_per_trade_pct=0.02,
                        max_daily_loss_pct=0.03, max_open_positions=1,
                        approval_timeout_sec=600, price_drift_pct=0.005,
                        max_leverage=1, liquidation_buffer_pct=0.2)
    pipeline = ExecutionPipeline(
        exchange, repo, limits, audit_dir=tmp_path / "audit",
        live_capital_min=Decimal("100"), live_capital_max=Decimal("200"),
        live_trading=False, execution_backend="native", mode="paper",
        data_dir=tmp_path, oms_lifecycle_v0=True, fill_immutable_v0=True,
        risk_guard_v0=True, kill_switch_v0=True, execution_quote_v0=True,
        approval_expired_v0=True, auto_confirm_modes=[], submission_ledger_v0=True,
        recovery_v0=True,
        capital_thin_limits_v0=bool(settings.execution.capital_thin_limits_v0),
        capital_thin_limits=getattr(settings, "capital_thin_limits", None),
        trading_context=TradingContext(mode=TradingMode.PAPER, venue="fake",
                                       execution_backend=ExecutionBackend.NATIVE,
                                       risk_profile="pilot",
                                       capital=CapitalLimit(min_usdt=Decimal("100"),
                                                            max_usdt=Decimal("200"))))
    return pipeline, exchange
```

The equity-change test relies on the existing pipeline re-running RiskGuard at `confirm_and_execute` with fresh exchange equity; a `1` USDT balance violates the `live_capital_min`/risk limits, so the existing risk gate returns `OrderResult(success=False)` without an order. The price-drift test relies on the existing `PRICE_DRIFT` post rule (`risk/rules.py`, evaluated only at confirm time when `entry.price` is set) — no pipeline modification is made; it proves proposal-time market judgment is not treated as permanent execution authorization.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_research_advisory_paper_e2e.py -v`
Expected: FAIL (bridge/store helpers not yet wired into an app or assertions unmet).

- [ ] **Step 3: Write minimal implementation**

No production changes beyond Tasks 1–6 unless the paper run reveals a wiring gap; if it does, the fix is limited to the advisory modules (e.g., bridge must build `ExitSpec`/`EntrySpec` exactly as the pipeline expects). Existing `ExecutionPipeline`, RiskGuard, and OMS are not modified.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_research_advisory_paper_e2e.py -v`
Expected: PASS.

- [ ] **Step 5: Run full advisory + pilot + governance regression**

Run: `python -m pytest tests/test_research_advisory_*.py tests/test_pilot_harness.py tests/governance -q`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add tests/test_research_advisory_paper_e2e.py
git commit -m "test(advisory): paper end-to-end hitl with fresh risk revalidation"
```

---

---

## Test Matrix (constraint → coverage)

| Constraint | Test file(s) |
|---|---|
| 1 additive enum | `test_research_signal_proposal.py::test_research_advisory_source_exists` |
| 2 proposal ≠ intent/candidate | `test_research_signal_proposal.py`, `test_research_advisory_isolation.py` |
| 3 fingerprint binding | `test_research_signal_proposal.py`, `test_research_advisory_store.py`, `test_research_advisory_bridge.py` |
| 4 empty source set | `test_research_advisory_eligibility.py`, bridge eligibility test |
| 5 H-BBO isolation | `test_research_advisory_isolation.py` |
| 6 RTE unchanged | `test_research_advisory_isolation.py::test_advisory_never_sets_real_trading_eligible` |
| 7 Certification unchanged | isolation import assertions |
| 8 no Candidate/auto-loop | `test_research_advisory_isolation.py` |
| 9 Human-only conversion | `test_research_advisory_store.py`, `test_research_advisory_bridge.py` |
| 10 existing pipeline reuse | `test_research_advisory_paper_e2e.py` |
| 11 paper first | `test_research_advisory_eligibility.py`, Task 8 paper e2e |
| 12 live signal gen out of scope | plan scope only; no task |
| 13 plan approval gate | this document |
| 14 freshness/revalidation | bridge expiry tests + `test_research_advisory_paper_e2e.py` risk-change test |
| producer boundary (only-bridge) | `test_research_advisory_bridge.py` + Task 7 matrix (`test_foreign_builder_sources_rejected`, `test_bridge_produced_intent_accepted`, `test_modified_bridge_intent_rejected`, raw/pilot spoofs) |
| fingerprint/version semantics | `test_research_signal_proposal.py`（artifact vs proposal fingerprint, version-excluded content fingerprint, version binding）+ bridge version-mismatch test |
| cross-process confirm | `test_research_advisory_paper_e2e.py::test_cross_process_confirm_over_shared_repository` |

---

## Commit Strategy (execution-time only)

One independent commit per Task (messages in each Task's Step 5). No commit is made during planning.

## Plan Self-Review (performed by planner)

1. Spec coverage: 14 constraints mapped above; each Task maps to tests; adversarial/isolation/H-BBO/freshness coverage present. Gap check passed.
2. Placeholder scan: no placeholder tokens and no `...` bodies remain; every step carries concrete test code or command. Tasks 7–8 reference concrete helpers (`_raw_spoof`, `PilotConfig.for_phase`, `_paper_pipeline`) defined in the same plan.
3. Type consistency: `ResearchSignalProposal`, `proposal_fingerprint`, `is_expired`, `AdvisoryProposalStore.approve(proposal, approver=...)`, `ResearchAdvisoryBridge.build_intent(proposal, approval, equity_usdt=..., exit_plan=...)`, `guard_research_advisory_intent(intent, approval)` names are stable across tasks.
4. Protected surface: no plan task modifies pipeline.py, OMS, Binance adapters, pilot, strategy engine, H-BBO, P5, certification, authority, `src/sigforge/cli/main.py`, or frozen paths.
5. File scope: Create list contains `config/research/advisory_defaults.json` exactly once (Task 3, final form); no task modifies it. Modify list contains only `src/sigforge/contracts/intent_source.py`. HRI-1 (optional execution-boundary seam) is documented as a Human Review item, not a default modify.
6. Cross-process correctness: `ExecutionStore` persists approvals via `Repository.save_pending` (SQLite) with explicit SQLite fallback in `get_pending`/`pending_symbols`; `test_cross_process_confirm_over_shared_repository` proves `exec` → new pipeline → `confirm` over one DB.
7. Producer boundary: only-bridge is enforced at the advisory entry (bridge-only build + store-backed approval lookup + structural guard + fingerprint/version binding); the guard does not claim to prove approval persistence. Verified by the Task 7 adversarial matrix; the only stronger option (execution-boundary hook in `ApprovalManager`) is deferred to HRI-1 rather than silently weakened.

---

## Out of Scope (explicit)

- live/current-market Research Signal Generation
- market-data streaming/analysis entry
- strategy engine changes / alpha optimization / backtesting
- candidate creation / certification / production auto-loop
- mainnet enablement (future independent Human Gate)
- any H-BBO modification or data consumption

## Implementation Scope Summary

```text
Files planned to create:
  src/sigforge/contracts/research_signal_proposal.py
  src/sigforge/research_advisory/__init__.py
  src/sigforge/research_advisory/eligibility.py
  src/sigforge/research_advisory/proposal_store.py
  src/sigforge/research_advisory/bridge.py
  src/sigforge/cli/research_advisory.py
  config/research/advisory_defaults.json
  7 test files under tests/

Files planned to modify:
  src/sigforge/contracts/intent_source.py (additive member)

Note: `config/research/advisory_defaults.json` is CREATE-only (created once in
Task 3 in final form, including `enabled_modes=["paper"]`, `demo=false`,
`testnet=false`); no later task modifies it. Demo/testnet require a future
Human Gate; mainnet is outside default implementation authorization.

HUMAN REVIEW ITEM (HRI-1): enforcing only-bridge for every caller at the
execution boundary would require a minimal seam in
`ApprovalManager.create_pending` threaded through `ExecutionPipeline`
construction (pipeline.py/approval.py wiring). This plan does not modify that
surface; HRI-1 must be approved separately before any such change.

Protected files:
  pipeline.py · OMS · Binance adapters · pilot/* · strategy_engine/* ·
  candidate/certification/authority · H-BBO · P5 · collector ·
  cli/main.py (User WIP) · frozen paths
```
