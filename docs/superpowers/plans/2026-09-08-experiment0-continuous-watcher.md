# Experiment 0 Continuous Closed-Candle Watcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an observation-only, 30-second polling watcher that evaluates every new closed `SOLUSDT 5m` candle through the frozen Experiment 0 MA5/MA20 strategy, persists candle-level evidence to an append-only ledger, notifies a human (best-effort Feishu or log), and stops permanently on the first LONG/SHORT without ever auto-proposing, auto-confirming, or auto-executing.

**Architecture:** A new observation subsystem (`experiments/watcher.py` + `experiments/candle_evidence.py`) reads only OHLCV via `MarketDataHub.fetch_kind`, reuses the existing closed-candle adapter and frozen strategy, and writes per-candle evidence JSONL. A new `experiment0 watch` CLI subcommand hosts the 30s loop and reuses `SingleInstanceLock` + heartbeat patterns. LONG/SHORT records evidence, notifies `STOPPED — HUMAN ACTION REQUIRED`, and halts the loop. No Layer 5 import and no proposal/approval code exists in the watcher.

**Tech Stack:** Python 3.11, asyncio, ccxt-backed Binance futures klines via `MarketDataHub`, stdlib `json` append-only JSONL, pytest, Semgrep (local CLI).

**Spec:** Human-Approved Revised Design (2026-09-08 conversation, "Human Approval — Revised Design") reproduced in `## Approved Design Constraints` below; implemented on top of read-only recon at HEAD `799e350`.

## Approved Design Constraints

- Watcher variant: B — independent minimal Experiment 0 continuous watcher; never auto-propose.
- Poll interval: 30 seconds.
- Data: only `SOLUSDT / 5m / OHLCV` via `MarketDataHub.fetch_kind(DataQuery(kind=DataKind.OHLCV))`; never full `SnapshotQuery`.
- Candle identity: `symbol + "|" + timeframe + "|" + close_time_ms` (e.g. `SOLUSDT|5m|1788799500000`).
- Evidence ledger: `data/experiment0/experiments/candle_evidence.jsonl`, append-only JSONL, sole source of truth; **no** persisted `last_processed_candle` cursor.
- Closed-candle semantics: reuse `build_snapshot_from_hub` / `build_snapshot_from_raw` exactly (`close_time <= observed_at`, contiguous, >= 21 bars, stale > 10 min → not READY).
- HOLD / NO_DECISION: detect → evaluate → persist evidence → notify → continue.
- LONG / SHORT: detect → evaluate → persist evidence → notify `WATCHER STOPPED — HUMAN ACTION REQUIRED` → STOP. No propose, no confirm, no order, no next-candle processing.
- Notification: reuse `FeishuNotifier`; when unavailable or failed, log/console and never fail or change the experiment result.
- Recovery: ledger is the source of truth; network/data failures retry without marking processed; duplicate candle skipped; strategy exception → FAILED evidence + fail-closed STOP; ledger read/write failure → fail-closed STOP with Human intervention, **never** mark processed, never continue; restart recovers from ledger; offline gaps are not backfilled.
- Governance: watcher and evidence modules must not import `layer5_execution`, OMS, order placement, confirm, R7, Certification, or Candidate authority; no new execution path.
- `experiment0 watch` never accepts or requires `--consent-real`; it is observation-only.
- LONG/SHORT only produce `STOPPED — HUMAN ACTION REQUIRED`; the watcher never creates a PendingApproval. Human uses the existing sanctioned `experiment0 propose` CLI separately if desired.
- `--once` is diagnostic/verification only and is never a production deployment mode. Production observation is a single-instance 30s daemon.

### Implementation clarifications (Human-approved, binding)

1. `build_snapshot_from_raw()` / `build_snapshot_from_hub()` never raise for data quality: invalid/contiguous/duplicate/out-of-order/stale conditions are returned as `ExperimentalMarketDataSnapshot.quality_status` (`DATA_INVALID`, `STALE_DATA`, `DATA_UNAVAILABLE`, `INSUFFICIENT_HISTORY`, `READY`). The watcher maps statuses strictly per the matrix below.
2. The fetch layer returns `RETRY` only for explicitly transient network/API failures (`TimeoutError`, ccxt `ExchangeNotAvailable`/`NetworkError`, requests `ConnectionError`/`Timeout`). Any other fetch exception propagates to the loop's unexpected-error handler → FAIL-CLOSED STOP; unknown errors are never retried indefinitely.
3. Ledger recovery: missing ledger file = normal first-run initialization (empty ledger). Ledger exists but is unreadable/truncated/corrupt = FAIL-CLOSED with `HUMAN INTERVENTION REQUIRED`; never silently delete, repair, or rewrite evidence.
4. `--once` runs one detection pass for verification/diagnostics only; production mode is the long-running single-instance 30s daemon (see Task 6 runbook).

### Closed-candle / data-quality failure matrix (authoritative)

| Condition | Watcher behavior | Evidence / processed state |
| --- | --- | --- |
| Network / API / market fetch failure | RETRY next tick (30s later) **only for explicit transient errors** (timeouts, ccxt network errors, requests connection/timeout) | No evidence written; candle NOT marked processed |
| Unknown / unexpected fetch exception | FAIL-CLOSED + STOP (never retried indefinitely) | No evidence written; candle NOT marked processed; Human intervention required |
| Insufficient history / empty data (`INSUFFICIENT_HISTORY`, `DATA_UNAVAILABLE`) | RETRY next tick | No evidence written; candle NOT marked processed |
| Latest bar still in progress | Drop in-progress tail via existing adapter; evaluate the latest genuinely closed candle | Normal processing for that closed candle only |
| Stale data (>10 min since last closed bar) | FAIL-CLOSED + STOP (`STALE_DATA`) | No evidence written; Human intervention required |
| Non-contiguous / invalid OHLC / duplicate / out-of-order (`DATA_INVALID`) | FAIL-CLOSED + STOP — existing adapter defines `DATA_INVALID` as a hard, non-recoverable failure | No evidence written; Human intervention required |
| Strategy exception (after adapter-validated READY data) | FAILED evidence appended, then FAIL-CLOSED + STOP | Evidence status `FAILED`, result `FAIL` |
| Ledger read / parse failure (truncated or corrupt line) | FAIL-CLOSED + STOP; never silently repair or delete evidence | Candle NOT marked processed; Human intervention required |
| Ledger file missing | Normal first-run initialization (empty ledger); watcher continues | No processed candles yet |
| Ledger append / write failure | FAIL-CLOSED + STOP; never continue to the next candle | Candle NOT marked processed; Human intervention required |
| LONG / SHORT | Evidence persisted first → notification → STOP | Evidence status `COMPLETED`, `approval_status=STOPPED` |
| Notification failure | Log/console; never changes experiment result; never blocks HOLD/NO_DECISION continuation | Evidence unchanged |

### Idempotency / cursor discipline

- The watcher's **only** dedupe check is: latest closed candle → `candle_id` → `ledger.is_processed(candle_id)`.
- `latest_processed_close_ms()` is a **diagnostic / audit helper only**. It must not be used for candle selection, must not be used as a recovery cursor, and must not become a second source of truth.
- No persisted `last_processed_candle` cursor exists; after restart the ledger scan is the recovery mechanism.

## Global Constraints

- Do not modify `layer5_execution/**`, `contracts/execution.py`, R7, Certification, Candidate lifecycle, Production Strategy Authority, `WatchService`, `MarketDataHub`, Experiment 0 strategy, lifecycle, or store semantics.
- Do not auto-propose, auto-confirm, or auto-execute anywhere in the watcher.
- Use existing repo patterns: append-only JSONL, dataclasses with `frozen=True` for typed results, `SingleInstanceLock`, heartbeat, FeishuNotifier.
- All new modules live under `src/sigforge/experiments/`; all new tests live under `tests/`.
- Windows line endings: repo normalizes LF→CRLF on checkout; do not fight it.
- Commit only the files named in each task; never stage unrelated user WIP.
- Before claiming completion, run the verification commands in each task and paste real output.

## File Structure

- `src/sigforge/experiments/candle_evidence.py` — candle identity + append-only evidence ledger (observation plane only).
- `src/sigforge/experiments/watcher.py` — OHLCV fetch, closed-candle evaluation, evidence persistence, notification, 30s loop.
- `src/sigforge/cli/experiment0.py` — add `watch` subcommand wiring `watcher.run_watch_loop` + `SingleInstanceLock`.
- `tests/test_experiment_candle_evidence.py` — ledger/idempotency tests.
- `tests/test_experiment0_watcher.py` — watcher behavior tests (fake hub, synthetic bars).
- `tests/test_experiment0_watch_cli.py` — CLI watch command wiring tests.
- `tests/test_experiment0_watcher_governance.py` — AST isolation test.
- `tests/static/semgrep-experiment0-watcher.yml` — Semgrep execution-boundary rule.
- `docs/ops/experiment0-watcher-runbook.md` — Windows 11 runbook (Task Scheduler / NSSM / heartbeat / recovery).

## Task 1: Candle identity + append-only evidence ledger

**Files:**
- Create: `src/sigforge/experiments/candle_evidence.py`
- Test: `tests/test_experiment_candle_evidence.py`

**Interfaces:**
- Consumes: nothing (stdlib only).
- Produces:
  - Constants: `KIND`, `RESULT_HOLD`, `RESULT_NO_DECISION`, `RESULT_LONG`, `RESULT_SHORT`, `RESULT_FAIL`, `STATUS_COMPLETED`, `STATUS_FAILED`, `APPROVAL_NOT_APPLICABLE`, `APPROVAL_STOPPED`.
  - `def candle_id(symbol: str, timeframe: str, close_time_ms: int) -> str`
  - `class DuplicateCandleError(RuntimeError)` — same candle already has evidence.
  - `class LedgerCorruptionError(RuntimeError)` — ledger unreadable/truncated/corrupt; never auto-repaired.
  - `class LedgerWriteError(RuntimeError)` — evidence append failed.
  - `class CandleEvidenceLedger` with `path`, `is_processed(candle: str) -> bool`, `evidence_for(candle: str) -> dict | None`, `latest_processed_close_ms() -> int | None` (**diagnostic/audit only**; never used for candle selection or recovery), `append(record: dict) -> None`.
  - `append` raises `DuplicateCandleError` when `candle_id` exists, `LedgerWriteError` on write failure.
  - All read methods raise `LedgerCorruptionError` on truncated/corrupt/unreadable file content instead of silently skipping or rewriting it.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_experiment_candle_evidence.py
from __future__ import annotations

import json

import pytest

from sigforge.experiments.candle_evidence import (
    APPROVAL_NOT_APPLICABLE,
    CandleEvidenceLedger,
    DuplicateCandleError,
    KIND,
    LedgerCorruptionError,
    LedgerWriteError,
    RESULT_HOLD,
    STATUS_COMPLETED,
    candle_id,
)


def _record(candle: str) -> dict:
    return {
        "kind": KIND,
        "candle_id": candle,
        "symbol": "SOLUSDT",
        "timeframe": "5m",
        "open_time_ms": 1788799200000,
        "close_time_ms": 1788799500000,
        "observed_at_ms": 1788799732000,
        "result": RESULT_HOLD,
        "reason": "no new cross",
        "processing_status": STATUS_COMPLETED,
        "approval_status": APPROVAL_NOT_APPLICABLE,
        "created_at_utc": "2026-09-07T16:48:52+00:00",
    }


def test_candle_id_uses_symbol_timeframe_close_time() -> None:
    assert candle_id("SOLUSDT", "5m", 1788799500000) == "SOLUSDT|5m|1788799500000"
    assert candle_id("SOLUSDT", "5m", 1788799500000) != candle_id("SOLUSDT", "5m", 1788799800000)


def test_ledger_append_then_is_processed(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    record = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    ledger.append(record)
    assert ledger.is_processed(record["candle_id"]) is True
    assert ledger.evidence_for(record["candle_id"]) == record


def test_ledger_rejects_duplicate_candle(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    record = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    ledger.append(record)
    with pytest.raises(DuplicateCandleError):
        ledger.append(record)


def test_latest_processed_close_ms(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    assert ledger.latest_processed_close_ms() is None
    first = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    second = _record(candle_id("SOLUSDT", "5m", 1788799800000))
    second["close_time_ms"] = 1788799800000
    second["open_time_ms"] = 1788799500000
    ledger.append(first)
    ledger.append(second)
    assert ledger.latest_processed_close_ms() == 1788799800000


def test_restart_reloads_ledger_and_prevents_duplicate(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    CandleEvidenceLedger(path).append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    ledger = CandleEvidenceLedger(path)
    assert ledger.is_processed("SOLUSDT|5m|1788799500000") is True
    with pytest.raises(DuplicateCandleError):
        ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))


def test_missing_ledger_is_normal_initialization(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    assert ledger.is_processed("SOLUSDT|5m|1788799500000") is False
    assert ledger.evidence_for("SOLUSDT|5m|1788799500000") is None
    assert ledger.latest_processed_close_ms() is None


def test_file_is_append_only_jsonl(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["candle_id"] == "SOLUSDT|5m|1788799500000"


def test_truncated_final_line_fails_closed_and_is_not_deleted(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"candle_id": "SOLUSDT|5m|1788799800000", "close_time_ms": 17887')
    original = path.read_text(encoding="utf-8")
    with pytest.raises(LedgerCorruptionError):
        ledger.is_processed("SOLUSDT|5m|1788799800000")
    assert path.read_text(encoding="utf-8") == original


def test_corrupt_json_line_fails_closed_and_is_not_deleted(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    with path.open("a", encoding="utf-8") as handle:
        handle.write("this is not json\n")
    original = path.read_text(encoding="utf-8")
    with pytest.raises(LedgerCorruptionError):
        ledger.evidence_for("SOLUSDT|5m|1788799500000")
    assert path.read_text(encoding="utf-8") == original


def test_append_write_failure_raises_ledger_write_error(tmp_path, monkeypatch) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")

    def _failing_fsync(fd):
        raise OSError("disk full")

    monkeypatch.setattr("os.fsync", _failing_fsync)
    with pytest.raises(LedgerWriteError):
        ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
```

- [ ] **Step 2: Run tests and verify they fail**

Run: `pytest tests/test_experiment_candle_evidence.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'sigforge.experiments.candle_evidence'`

- [ ] **Step 3: Implement the ledger**

```python
# src/sigforge/experiments/candle_evidence.py
"""Experiment 0 candle-level evidence ledger (append-only JSONL).

Observation-plane only. Never imports execution/OMS/R7/Certification.
The ledger is the single source of truth for "has this candle been
processed"; no separate cursor file is used. A truncated or corrupt
final line is a fail-closed condition: evidence is never silently
deleted, repaired, or rewritten, and the operator must intervene.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

KIND = "experiment0_candle_evidence"
RESULT_HOLD = "HOLD"
RESULT_NO_DECISION = "NO_DECISION"
RESULT_LONG = "LONG"
RESULT_SHORT = "SHORT"
RESULT_FAIL = "FAIL"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"
APPROVAL_NOT_APPLICABLE = "NOT_APPLICABLE"
APPROVAL_STOPPED = "STOPPED"


def candle_id(symbol: str, timeframe: str, close_time_ms: int) -> str:
    return f"{symbol}|{timeframe}|{close_time_ms}"


class DuplicateCandleError(RuntimeError):
    """The candle already has an evidence record."""


class LedgerCorruptionError(RuntimeError):
    """Ledger cannot be trusted (missing/unreadable/truncated/corrupt)."""


class LedgerWriteError(RuntimeError):
    """Evidence could not be appended to the ledger."""


class CandleEvidenceLedger:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def _entries(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        try:
            out: list[dict[str, Any]] = []
            with self._path.open("r", encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        out.append(json.loads(line))
                    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
                        raise LedgerCorruptionError(
                            f"ledger corrupt at {self._path}:{line_number}: "
                            f"{exc}; Human intervention required — evidence was "
                            "not deleted or repaired"
                        ) from exc
            return out
        except OSError as exc:
            raise LedgerCorruptionError(
                f"ledger unreadable: {self._path}: {exc}; "
                "Human intervention required"
            ) from exc

    def is_processed(self, candle: str) -> bool:
        return any(entry.get("candle_id") == candle for entry in self._entries())

    def evidence_for(self, candle: str) -> dict[str, Any] | None:
        for entry in self._entries():
            if entry.get("candle_id") == candle:
                return entry
        return None

    def latest_processed_close_ms(self) -> int | None:
        """Diagnostic/audit helper only — never a cursor or selection input."""
        closes = [
            int(entry["close_time_ms"])
            for entry in self._entries()
            if entry.get("close_time_ms") is not None
        ]
        return max(closes) if closes else None

    def append(self, record: dict[str, Any]) -> None:
        candle = record["candle_id"]
        if self.is_processed(candle):
            raise DuplicateCandleError(f"candle already processed: {candle}")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise LedgerWriteError(
                f"ledger append failed: {self._path}: {exc}"
            ) from exc
```

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest tests/test_experiment_candle_evidence.py -v`
Expected: PASS (10 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/experiments/candle_evidence.py tests/test_experiment_candle_evidence.py
git commit -m "test(experiment): candle evidence ledger with idempotent dedupe"
```

## Task 2: Watcher observation core (detect → evaluate → persist)

**Files:**
- Create: `src/sigforge/experiments/watcher.py`
- Test: `tests/test_experiment0_watcher.py`

**Interfaces:**
- Consumes: `CandleEvidenceLedger`, `candle_id`, result constants (Task 1); `ExperimentalStrategyDefinition`; `build_snapshot_from_raw`; `evaluate_experiment_strategy`; `MarketDataHub.fetch_kind`.
- Produces:
  - `@dataclass(frozen=True) class WatcherTick` with fields `state: str`, `candle_id: str | None = None`, `close_time_ms: int | None = None`, `result: str | None = None`, `reason: str = ""`, `fingerprint: str = ""`, `stop_watcher: bool = False`.
  - `async def run_once(app, ledger, definition, *, observed_at_ms=None, notifier=None) -> WatcherTick`
  - `async def run_watch_loop(app, ledger, definition, *, interval_sec=30, notifier=None, heartbeat=True, once=False) -> None`
  - `def format_candle_message(record) -> str`
  - `def notify_candle(record, notifier=None) -> bool`

- [ ] **Step 1: Write the failing watcher tests**

```python
# tests/test_experiment0_watcher.py
from __future__ import annotations

import time
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.experiments.candle_evidence import (
    APPROVAL_NOT_APPLICABLE,
    APPROVAL_STOPPED,
    CandleEvidenceLedger,
    LedgerCorruptionError,
    LedgerWriteError,
    RESULT_FAIL,
    RESULT_HOLD,
    RESULT_LONG,
    RESULT_SHORT,
    STATUS_COMPLETED,
    STATUS_FAILED,
    candle_id,
)
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.watcher import (
    WatcherTick,
    format_candle_message,
    notify_candle,
    run_once,
    run_watch_loop,
)
from sigforge.layer1_data.models import DataKind

GOLDEN_CLOSES = [100.0] * 16 + [90.0, 88.0, 86.0, 84.0, 200.0]
DEATH_CLOSES = [100.0] * 16 + [110.0, 112.0, 114.0, 116.0, 20.0]
FLAT_CLOSES = [100.0] * 100


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _bars(closes: list[float]) -> list[dict]:
    first = 1_700_000_000_000
    out = []
    for i, close in enumerate(closes):
        out.append(
            {
                "timestamp": first + i * 300_000,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return out


def _fresh_bars(closes: list[float]) -> list[dict]:
    """Bars whose final close is the current aligned 5m boundary (<= now)."""
    now_ms = int(time.time() * 1000)
    last_close_ms = (now_ms // 300_000) * 300_000
    first = last_close_ms - len(closes) * 300_000
    out = []
    for i, close in enumerate(closes):
        out.append(
            {
                "timestamp": first + i * 300_000,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return out


class _FakeHub:
    def __init__(self, bars: list[dict]) -> None:
        self._bars = bars
        self.calls = 0
        self.last_query = None

    async def fetch_kind(self, query):
        self.calls += 1
        self.last_query = query
        return list(self._bars), {
            "source": "binance_futures_ohlcv",
            "topic": "crypto:ohlcv:SOLUSDT:5m:100",
        }


def _app(hub) -> SimpleNamespace:
    return SimpleNamespace(hub=hub, data_dir=None)


def _ledger(tmp_path) -> CandleEvidenceLedger:
    return CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")


def _observed_for(bars: list[dict]) -> int:
    return int(bars[-1]["timestamp"]) + 300_000 + 1000


@pytest.mark.asyncio
async def test_run_once_fetches_only_ohlcv_and_holds(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    hub = _FakeHub(bars)
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(hub),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "COMPLETED"
    assert tick.result == RESULT_HOLD
    assert tick.stop_watcher is False
    assert hub.last_query.kind == DataKind.OHLCV
    assert hub.last_query.symbol == "SOLUSDT"
    assert hub.last_query.timeframe == "5m"
    close_ms = int(bars[-1]["timestamp"]) + 300_000
    assert ledger.is_processed(candle_id("SOLUSDT", "5m", close_ms)) is True
    record = ledger.evidence_for(candle_id("SOLUSDT", "5m", close_ms))
    assert record is not None
    assert record["processing_status"] == STATUS_COMPLETED
    assert record["approval_status"] == APPROVAL_NOT_APPLICABLE
    assert record["market_data_fingerprint"]


@pytest.mark.asyncio
async def test_run_once_skips_duplicate_candle(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    close_ms = int(bars[-1]["timestamp"]) + 300_000
    ledger = _ledger(tmp_path)
    await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    hub = _FakeHub(bars)
    tick = await run_once(
        _app(hub),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "NO_NEW_CANDLE"
    assert tick.candle_id == candle_id("SOLUSDT", "5m", close_ms)


@pytest.mark.asyncio
async def test_in_progress_candle_does_not_advance(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    in_progress = list(bars) + [
        {
            "timestamp": int(bars[-1]["timestamp"]) + 300_000,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "volume": 1.0,
        }
    ]
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(in_progress)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "COMPLETED"
    assert tick.candle_id == candle_id(
        "SOLUSDT", "5m", int(bars[-1]["timestamp"]) + 300_000
    )


@pytest.mark.asyncio
async def test_long_persists_evidence_and_stops_watcher(tmp_path) -> None:
    bars = _bars(GOLDEN_CLOSES)
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.result == RESULT_LONG
    assert tick.stop_watcher is True
    close_ms = int(bars[-1]["timestamp"]) + 300_000
    record = ledger.evidence_for(candle_id("SOLUSDT", "5m", close_ms))
    assert record is not None
    assert record["result"] == RESULT_LONG
    assert record["approval_status"] == APPROVAL_STOPPED


@pytest.mark.asyncio
async def test_short_persists_evidence_and_stops_watcher(tmp_path) -> None:
    bars = _bars(DEATH_CLOSES)
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.result == RESULT_SHORT
    assert tick.stop_watcher is True


@pytest.mark.asyncio
async def test_fetch_failure_retries_without_evidence(tmp_path) -> None:
    class _BrokenHub:
        async def fetch_kind(self, query):
            raise TimeoutError("simulated network failure")

    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_BrokenHub()),
        ledger,
        _definition(),
        observed_at_ms=1,
    )
    assert tick.state == "RETRY"
    assert tick.stop_watcher is False
    assert ledger.latest_processed_close_ms() is None


@pytest.mark.asyncio
async def test_unknown_fetch_error_fails_closed_and_stops(tmp_path) -> None:
    class _UnknownErrorHub:
        async def fetch_kind(self, query):
            raise ValueError("unknown non-transient bug")

    path = tmp_path / "candle_evidence.jsonl"
    await run_watch_loop(
        _app(_UnknownErrorHub()),
        CandleEvidenceLedger(path),
        _definition(),
        interval_sec=30,
        notifier=lambda text: None,
        heartbeat=False,
    )
    assert not path.exists()


@pytest.mark.asyncio
async def test_strategy_exception_is_failed_and_stops(tmp_path, monkeypatch) -> None:
    from sigforge.experiments import watcher as watcher_module

    def _boom(*args, **kwargs):
        raise RuntimeError("strategy invariant broken")

    monkeypatch.setattr(watcher_module, "evaluate_experiment_strategy", _boom)
    bars = _bars(FLAT_CLOSES)
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "FAILED"
    assert tick.stop_watcher is True
    close_ms = int(bars[-1]["timestamp"]) + 300_000
    record = ledger.evidence_for(candle_id("SOLUSDT", "5m", close_ms))
    assert record is not None
    assert record["result"] == RESULT_FAIL
    assert record["processing_status"] == STATUS_FAILED


@pytest.mark.asyncio
async def test_run_watch_loop_stops_on_long(tmp_path) -> None:
    bars = _fresh_bars(GOLDEN_CLOSES)
    ledger = _ledger(tmp_path)
    app = _app(_FakeHub(bars))
    await run_watch_loop(
        app,
        ledger,
        _definition(),
        interval_sec=30,
        notifier=lambda text: None,
        heartbeat=False,
    )
    close_ms = int(bars[-1]["timestamp"]) + 300_000
    assert ledger.evidence_for(candle_id("SOLUSDT", "5m", close_ms)) is not None


@pytest.mark.asyncio
async def test_notification_failure_does_not_change_result(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    ledger = _ledger(tmp_path)

    def _fail_notify(text: str) -> bool:
        raise RuntimeError("notification down")

    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
        notifier=_fail_notify,
    )
    assert tick.state == "COMPLETED"
    assert tick.result == RESULT_HOLD


@pytest.mark.asyncio
async def test_stale_candle_fails_closed_and_stops(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    # Latest close is 11 intervals in the past -> beyond the 10-minute stale
    # window defined by the frozen data adapter.
    observed_at_ms = int(bars[-1]["timestamp"]) + 300_000 + 11 * 300_000
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=observed_at_ms,
    )
    assert tick.state == "FAILED"
    assert tick.stop_watcher is True
    assert "STALE_DATA" in tick.reason
    assert ledger.latest_processed_close_ms() is None


@pytest.mark.asyncio
async def test_insufficient_history_retries_without_evidence(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES[:20])
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "RETRY"
    assert tick.stop_watcher is False
    assert ledger.latest_processed_close_ms() is None


@pytest.mark.asyncio
async def test_non_contiguous_data_fails_closed_and_stops(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    bars[50]["timestamp"] += 300_000  # creates a 10-minute gap
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "FAILED"
    assert tick.stop_watcher is True
    assert "DATA_INVALID" in tick.reason
    assert ledger.latest_processed_close_ms() is None


@pytest.mark.asyncio
async def test_invalid_ohlc_fails_closed_and_stops(tmp_path) -> None:
    bars = _bars(FLAT_CLOSES)
    bars[-1]["high"] = 1.0  # high below low -> invalid OHLC ordering
    ledger = _ledger(tmp_path)
    tick = await run_once(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert tick.state == "FAILED"
    assert tick.stop_watcher is True
    assert "DATA_INVALID" in tick.reason
    assert ledger.latest_processed_close_ms() is None


@pytest.mark.asyncio
async def test_restart_does_not_reprocess_candle(tmp_path, monkeypatch) -> None:
    from sigforge.experiments import watcher as watcher_module

    real_evaluate = watcher_module.evaluate_experiment_strategy
    calls: list[str] = []

    def _counting_evaluate(*args, **kwargs):
        calls.append("evaluate")
        return real_evaluate(*args, **kwargs)

    monkeypatch.setattr(
        watcher_module, "evaluate_experiment_strategy", _counting_evaluate
    )
    bars = _bars(FLAT_CLOSES)
    path = tmp_path / "candle_evidence.jsonl"
    first = await run_once(
        _app(_FakeHub(bars)),
        CandleEvidenceLedger(path),
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert first.state == "COMPLETED"
    assert len(calls) == 1

    # Simulate process restart: brand-new ledger object over the same file.
    second = await run_once(
        _app(_FakeHub(bars)),
        CandleEvidenceLedger(path),
        _definition(),
        observed_at_ms=_observed_for(bars),
    )
    assert second.state == "NO_NEW_CANDLE"
    assert len(calls) == 1  # strategy never re-ran
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.asyncio
async def test_ledger_corruption_fails_closed_and_stops(tmp_path) -> None:
    bars = _fresh_bars(FLAT_CLOSES)
    path = tmp_path / "candle_evidence.jsonl"
    path.write_text("this is not json\n", encoding="utf-8")
    ledger = CandleEvidenceLedger(path)
    await run_watch_loop(
        _app(_FakeHub(bars)),
        ledger,
        _definition(),
        interval_sec=30,
        notifier=lambda text: None,
        heartbeat=False,
    )
    assert path.read_text(encoding="utf-8") == "this is not json\n"


@pytest.mark.asyncio
async def test_ledger_write_failure_fails_closed_and_stops(tmp_path) -> None:
    bars = _fresh_bars(FLAT_CLOSES)

    class _WriteBrokenLedger:
        def __init__(self) -> None:
            self.append_calls = 0

        def is_processed(self, candle: str) -> bool:
            return False

        def append(self, record: dict) -> None:
            self.append_calls += 1
            raise LedgerWriteError("simulated disk full")

    broken = _WriteBrokenLedger()
    await run_watch_loop(
        _app(_FakeHub(bars)),
        broken,
        _definition(),
        interval_sec=30,
        notifier=lambda text: None,
        heartbeat=False,
    )
    assert broken.append_calls == 1


class _ExecutionSpyApp:
    def __init__(self, hub) -> None:
        self.hub = hub
        self.calls: list[str] = []

    def _spy(self, name: str):
        def _called(*_args, **_kwargs):
            self.calls.append(name)
            raise AssertionError(f"watcher must never call {name}")

        return _called

    def __getattr__(self, name: str):
        if name in {
            "propose",
            "confirm",
            "confirm_and_execute",
            "submit_order",
            "create_entry_order",
            "cancel_order",
            "set_leverage",
            "exit_replay",
        }:
            return self._spy(name)
        raise AttributeError(name)


@pytest.mark.asyncio
async def test_long_never_invokes_execution_actions(tmp_path) -> None:
    bars = _bars(GOLDEN_CLOSES)
    ledger = _ledger(tmp_path)
    app = _ExecutionSpyApp(_FakeHub(bars))
    tick = await run_once(
        app,
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
        notifier=lambda text: None,
    )
    assert tick.result == RESULT_LONG
    assert tick.stop_watcher is True
    assert app.calls == []
    assert len(ledger.path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.asyncio
async def test_short_never_invokes_execution_actions(tmp_path) -> None:
    bars = _bars(DEATH_CLOSES)
    ledger = _ledger(tmp_path)
    app = _ExecutionSpyApp(_FakeHub(bars))
    tick = await run_once(
        app,
        ledger,
        _definition(),
        observed_at_ms=_observed_for(bars),
        notifier=lambda text: None,
    )
    assert tick.result == RESULT_SHORT
    assert tick.stop_watcher is True
    assert app.calls == []
    assert len(ledger.path.read_text(encoding="utf-8").splitlines()) == 1
```

- [ ] **Step 2: Run tests and verify they fail**

Run: `pytest tests/test_experiment0_watcher.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'sigforge.experiments.watcher'`

- [ ] **Step 3: Implement the watcher core**

```python
# src/sigforge/experiments/watcher.py
"""Experiment 0 continuous closed-candle observer.

Observation plane only. This module never imports layer5_execution, OMS,
approval, confirm, R7, Certification or Candidate authority, and never
creates a proposal. LONG/SHORT stops the watcher for a Human decision.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from sigforge.experiments.candle_evidence import (
    APPROVAL_NOT_APPLICABLE,
    APPROVAL_STOPPED,
    CandleEvidenceLedger,
    KIND,
    LedgerCorruptionError,
    LedgerWriteError,
    RESULT_FAIL,
    RESULT_HOLD,
    RESULT_LONG,
    RESULT_NO_DECISION,
    RESULT_SHORT,
    STATUS_COMPLETED,
    STATUS_FAILED,
    candle_id,
)
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.data_adapter import build_snapshot_from_raw
from sigforge.experiments.strategy import evaluate_experiment_strategy
from sigforge.layer1_data.models import DataKind, DataQuery

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WatcherTick:
    state: str  # NO_NEW_CANDLE | COMPLETED | FAILED | RETRY | STOPPED
    candle_id: str | None = None
    close_time_ms: int | None = None
    result: str | None = None
    reason: str = ""
    fingerprint: str = ""
    stop_watcher: bool = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _fetch_ohlcv(
    hub: Any, *, symbol: str, timeframe: str, limit: int = 100
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    query = DataQuery(
        symbol=symbol,
        kind=DataKind.OHLCV,
        timeframe=timeframe,
        limit=limit,
    )
    payload, meta = await hub.fetch_kind(query)
    return payload, meta


def _is_transient_fetch_error(exc: Exception) -> bool:
    """True only for explicit transient network/API errors; unknown -> False."""
    try:
        from ccxt.base.errors import ExchangeNotAvailable, NetworkError
        from requests.exceptions import (
            ConnectionError as RequestsConnectionError,
        )
        from requests.exceptions import Timeout as RequestsTimeout

        transient = (
            ExchangeNotAvailable,
            NetworkError,
            RequestsConnectionError,
            RequestsTimeout,
            TimeoutError,
            ConnectionError,
        )
        return isinstance(exc, transient)
    except ImportError:
        return isinstance(exc, (TimeoutError, ConnectionError))


def _record(
    *,
    definition: ExperimentalStrategyDefinition,
    snapshot: Any,
    result: str,
    reason: str,
    processing_status: str,
    approval_status: str,
    observed_at_ms: int,
    close_time_ms: int,
) -> dict[str, Any]:
    return {
        "kind": KIND,
        "experiment_id": definition.experiment_id,
        "candle_id": candle_id(definition.symbol, definition.timeframe, close_time_ms),
        "symbol": definition.symbol,
        "timeframe": definition.timeframe,
        "open_time_ms": int(snapshot.latest_closed_open_time or 0),
        "close_time_ms": close_time_ms,
        "observed_at_ms": observed_at_ms,
        "data_source": snapshot.source,
        "data_provenance": snapshot.source_provenance,
        "market_data_fingerprint": snapshot.fingerprint,
        "strategy_id": definition.strategy_id,
        "strategy_version": definition.strategy_version,
        "definition_fingerprint": definition.fingerprint(),
        "result": result,
        "reason": reason,
        "processing_status": processing_status,
        "approval_status": approval_status,
        "created_at_utc": _now_iso(),
    }


async def run_once(
    app: Any,
    ledger: CandleEvidenceLedger,
    definition: ExperimentalStrategyDefinition,
    *,
    observed_at_ms: int | None = None,
    notifier: Callable[[str], Any] | None = None,
) -> WatcherTick:
    try:
        raw, meta = await _fetch_ohlcv(
            app.hub, symbol=definition.symbol, timeframe=definition.timeframe
        )
    except Exception as exc:  # noqa: BLE001 - network failure is a retry
        if _is_transient_fetch_error(exc):
            logger.warning("experiment0 watch fetch failed (transient): %s", exc)
            return WatcherTick(state="RETRY", reason=f"fetch failed: {exc}")
        raise

    observed_at_ms = observed_at_ms or int(time.time() * 1000)
    source = str(meta.get("source") or "market-data-hub")
    provenance = str(
        meta.get("topic") or f"{definition.symbol}|{definition.timeframe}"
    )
    snapshot = build_snapshot_from_raw(
        symbol=definition.symbol,
        timeframe=definition.timeframe,
        bars=raw,
        observed_at_ms=observed_at_ms,
        source=source,
        source_provenance=provenance,
    )
    if not snapshot.ready:
        logger.info(
            "experiment0 watch snapshot not ready: %s: %s",
            snapshot.quality_status,
            snapshot.reason,
        )
        if snapshot.quality_status in {"STALE_DATA", "DATA_INVALID"}:
            return WatcherTick(
                state="FAILED",
                reason=(
                    f"snapshot {snapshot.quality_status}: {snapshot.reason}; "
                    "fail-closed; Human intervention required"
                ),
                fingerprint=snapshot.fingerprint,
                stop_watcher=True,
            )
        return WatcherTick(
            state="RETRY",
            reason=f"snapshot {snapshot.quality_status}: {snapshot.reason}",
        )

    close_time_ms = int(snapshot.latest_closed_close_time or 0)
    candle = candle_id(definition.symbol, definition.timeframe, close_time_ms)
    # Dedupe is ledger.is_processed only; latest_processed_close_ms() is a
    # diagnostic/audit helper and must never drive candle selection.
    if ledger.is_processed(candle):
        return WatcherTick(
            state="NO_NEW_CANDLE",
            candle_id=candle,
            close_time_ms=close_time_ms,
            reason="already processed",
        )

    try:
        evaluation = evaluate_experiment_strategy(definition, snapshot)
    except Exception as exc:  # noqa: BLE001 - fail closed
        record = _record(
            definition=definition,
            snapshot=snapshot,
            result=RESULT_FAIL,
            reason=f"strategy exception: {exc}",
            processing_status=STATUS_FAILED,
            approval_status=APPROVAL_NOT_APPLICABLE,
            observed_at_ms=observed_at_ms,
            close_time_ms=close_time_ms,
        )
        ledger.append(record)
        notify_candle(record, notifier)
        return WatcherTick(
            state="FAILED",
            candle_id=candle,
            close_time_ms=close_time_ms,
            result=RESULT_FAIL,
            reason=record["reason"],
            fingerprint=snapshot.fingerprint,
            stop_watcher=True,
        )

    result = evaluation.action
    if result in {RESULT_LONG, RESULT_SHORT}:
        approval_status = APPROVAL_STOPPED
    else:
        approval_status = APPROVAL_NOT_APPLICABLE
    record = _record(
        definition=definition,
        snapshot=snapshot,
        result=result,
        reason=evaluation.reason,
        processing_status=STATUS_COMPLETED,
        approval_status=approval_status,
        observed_at_ms=observed_at_ms,
        close_time_ms=close_time_ms,
    )
    ledger.append(record)
    notify_candle(record, notifier)

    stop = result in {RESULT_LONG, RESULT_SHORT}
    return WatcherTick(
        state="STOPPED" if stop else "COMPLETED",
        candle_id=candle,
        close_time_ms=close_time_ms,
        result=result,
        reason=evaluation.reason,
        fingerprint=snapshot.fingerprint,
        stop_watcher=stop,
    )


def format_candle_message(record: dict[str, Any]) -> str:
    close_ms = int(record["close_time_ms"])
    close_iso = datetime.fromtimestamp(
        close_ms / 1000.0, tz=timezone.utc
    ).isoformat()
    watcher = (
        "STOPPED — HUMAN ACTION REQUIRED"
        if record["result"] in {RESULT_LONG, RESULT_SHORT}
        else "CONTINUING"
    )
    return (
        "[Experiment 0] SOLUSDT 5m\n\n"
        f"Candle: {close_iso}\n\n"
        "Status: CLOSED\n\n"
        f"Experiment: {record['processing_status']}\n\n"
        f"Result: {record['result']}\n\n"
        f"Reason: {record['reason']}\n\n"
        f"Fingerprint: {record['market_data_fingerprint']}\n\n"
        "Evidence: PERSISTED\n\n"
        f"Watcher: {watcher}"
    )


def notify_candle(
    record: dict[str, Any],
    notifier: Callable[[str], Any] | None = None,
) -> bool:
    text = format_candle_message(record)
    if notifier is not None:
        try:
            notifier(text)
            return True
        except Exception as exc:  # noqa: BLE001 - notification never fails the experiment
            logger.warning("experiment0 notification failed: %s", exc)
            return False
    try:
        from sigforge.notifications.feishu import FeishuNotifier

        client = FeishuNotifier()
        if not client.configured:
            logger.info("experiment0 notification skipped (Feishu not configured):\n%s", text)
            return False
        resp = client.send_text(text)
        return bool(resp and resp.get("ok"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("experiment0 notification failed: %s", exc)
        return False


def _write_heartbeat(app: Any) -> None:
    try:
        from sigforge.application.runtime_health import (
            build_heartbeat_payload,
            write_heartbeat,
        )

        data_dir = Path(getattr(app, "data_dir", "data"))
        payload = build_heartbeat_payload(app, process_status="running")
        write_heartbeat(payload, data_dir / "health" / "sigforge_heartbeat.json")
    except Exception as exc:  # noqa: BLE001 - observability must not break watch
        logger.warning("experiment0 heartbeat write failed: %s", exc)


async def run_watch_loop(
    app: Any,
    ledger: CandleEvidenceLedger,
    definition: ExperimentalStrategyDefinition,
    *,
    interval_sec: int = 30,
    notifier: Callable[[str], Any] | None = None,
    heartbeat: bool = True,
    once: bool = False,
) -> None:
    interval = max(30, int(interval_sec))
    while True:
        try:
            tick = await run_once(app, ledger, definition, notifier=notifier)
        except (LedgerCorruptionError, LedgerWriteError) as exc:
            print(
                "WATCHER FAIL-CLOSED — HUMAN INTERVENTION REQUIRED: "
                f"ledger error: {exc}",
                flush=True,
            )
            return
        except Exception as exc:  # noqa: BLE001 - unexpected failure must stop loudly
            logger.exception("experiment0 watch unexpected failure")
            print(
                "WATCHER FAIL-CLOSED — HUMAN INTERVENTION REQUIRED: "
                f"unexpected error: {type(exc).__name__}: {exc}",
                flush=True,
            )
            return
        logger.info(
            "experiment0 watch tick state=%s candle=%s result=%s",
            tick.state,
            tick.candle_id,
            tick.result,
        )
        if heartbeat:
            _write_heartbeat(app)
        if tick.stop_watcher:
            if tick.state == "FAILED":
                print(
                    "WATCHER FAIL-CLOSED — HUMAN INTERVENTION REQUIRED "
                    f"(state={tick.state} reason={tick.reason})",
                    flush=True,
                )
                return
            print(
                f"WATCHER STOPPED — HUMAN ACTION REQUIRED "
                f"(candle={tick.candle_id} result={tick.result})",
                flush=True,
            )
            return
        if once:
            return
        await asyncio.sleep(interval)
```

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest tests/test_experiment0_watcher.py -v`
Expected: PASS (19 passed)

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/experiments/watcher.py tests/test_experiment0_watcher.py
git commit -m "feat(experiment): observation watcher with candle evidence and human-stop"
```

## Task 3: Notification message + failure decoupling tests

**Files:**
- Modify: `tests/test_experiment0_watcher.py` (add notification tests)
- The implementation already lives in `watcher.py` (`format_candle_message`, `notify_candle`); this task proves the decoupling contract.

**Interfaces:**
- Consumes: `format_candle_message`, `notify_candle`, `_record`-shaped record dict.
- Produces: verified contract: notification never changes evidence result; Feishu-unavailable path returns `False` without raising.

- [ ] **Step 1: Add failing notification tests**

```python
# append to tests/test_experiment0_watcher.py

def test_format_candle_message_contains_stop_text() -> None:
    record = {
        "candle_id": "SOLUSDT|5m|1788799500000",
        "close_time_ms": 1788799500000,
        "result": "LONG",
        "reason": "golden cross",
        "processing_status": "COMPLETED",
        "market_data_fingerprint": "0" * 64,
    }
    text = format_candle_message(record)
    assert "Watcher:" in text
    assert "STOPPED — HUMAN ACTION REQUIRED" in text
    assert "golden cross" in text


def test_notify_candle_returns_false_when_notifier_raises(caplog) -> None:
    def _raise(_text: str) -> bool:
        raise RuntimeError("feishu down")

    record = {
        "candle_id": "SOLUSDT|5m|1788799500000",
        "close_time_ms": 1788799500000,
        "result": "HOLD",
        "reason": "no new cross",
        "processing_status": "COMPLETED",
        "market_data_fingerprint": "0" * 64,
    }
    assert notify_candle(record, notifier=_raise) is False


def test_notify_candle_returns_true_on_success() -> None:
    calls: list[str] = []

    def _ok(text: str) -> bool:
        calls.append(text)
        return True

    record = {
        "candle_id": "SOLUSDT|5m|1788799500000",
        "close_time_ms": 1788799500000,
        "result": "HOLD",
        "reason": "no new cross",
        "processing_status": "COMPLETED",
        "market_data_fingerprint": "0" * 64,
    }
    assert notify_candle(record, notifier=_ok) is True
    assert len(calls) == 1
```

- [ ] **Step 2: Run tests and verify they fail**

Run: `pytest tests/test_experiment0_watcher.py -k "format_candle_message or notify_candle" -v`
Expected: FAIL with `function not defined` (not yet implemented in this task sequence).

> Note: if Task 2 was already merged, these tests pass immediately; the task still documents the required contract. Run them and record PASS.

- [ ] **Step 3: Ensure implementation matches contract**

Verify `watcher.py` contains `format_candle_message` and `notify_candle` exactly as written in Task 2 Step 3. No code change is expected beyond Task 2.

- [ ] **Step 4: Run full notification tests**

Run: `pytest tests/test_experiment0_watcher.py -v`
Expected: PASS (22 passed — 19 from Task 2 + 3 notification tests)

- [ ] **Step 5: Commit**

```bash
git add tests/test_experiment0_watcher.py src/sigforge/experiments/watcher.py
git commit -m "test(experiment): notification decoupled from candle evidence"
```

## Task 4: `experiment0 watch` CLI + single-instance/heartbeat daemon

**Files:**
- Modify: `src/sigforge/cli/experiment0.py`
- Test: `tests/test_experiment0_watch_cli.py`

**Interfaces:**
- Consumes: `_definition()` from `experiment0.py`; `run_watch_loop` from `watcher.py`; `SingleInstanceLock`; `CandleEvidenceLedger`.
- Produces: `def cmd_watch(args: argparse.Namespace) -> int` and a `watch` subparser with `--config-dir`, `--data-dir`, `--interval` (default 30), `--once`.

- [ ] **Step 1: Write the failing CLI wiring tests**

```python
# tests/test_experiment0_watch_cli.py
from __future__ import annotations

import argparse
from types import SimpleNamespace

from sigforge.cli import experiment0 as cli


def _args(tmp_path, **overrides) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", default="config/research/experiment0")
    parser.add_argument("--data-dir", default=str(tmp_path))
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--once", action="store_true", default=False)
    args = parser.parse_args([])
    args.config_dir = "config/research/experiment0"
    args.data_dir = str(tmp_path)
    args.interval = 30
    args.once = False
    for key, value in overrides.items():
        setattr(args, key, value)
    return args


def test_watch_subcommand_exists() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["watch", "--data-dir", "data/experiment0"])
    assert args.command == "watch"
    assert args.interval == 30
    assert not hasattr(args, "consent_real")


def test_cmd_watch_runs_once_with_fake_app(tmp_path, monkeypatch, capsys) -> None:
    import sigforge.experiments.watcher as watcher_module

    calls: list[str] = []

    class _FakeLedger:
        pass

    async def _fake_loop(app, ledger, definition, **kwargs):
        calls.append((app, ledger, definition, kwargs))
        return None

    monkeypatch.setattr(cli, "_build_observation_app", lambda args: SimpleNamespace())
    monkeypatch.setattr(
        cli, "_watch_ledger", lambda data_dir: _FakeLedger()
    )
    monkeypatch.setattr(watcher_module, "run_watch_loop", _fake_loop)

    code = cli.cmd_watch(_args(tmp_path, once=True))
    assert code == 0
    assert len(calls) == 1
    assert calls[0][3]["once"] is True
    assert calls[0][3]["interval_sec"] == 30


def test_cmd_watch_blocks_second_instance(tmp_path, monkeypatch, capsys) -> None:
    import sigforge.runtime.single_instance as single_instance_module

    class _Locked:
        def acquire(self) -> bool:
            return False

        def release(self) -> None:
            return None

        def holder(self) -> dict | None:
            return None

    monkeypatch.setattr(
        single_instance_module, "SingleInstanceLock", lambda *a, **k: _Locked()
    )
    code = cli.cmd_watch(_args(tmp_path))
    assert code == 1
    out = capsys.readouterr().out
    assert "already running" in out
```

- [ ] **Step 2: Run tests and verify they fail**

Run: `pytest tests/test_experiment0_watch_cli.py -v`
Expected: FAIL (`cmd_watch` missing / `watch` parser missing)

- [ ] **Step 3: Implement CLI wiring**

```python
# additions inside src/sigforge/cli/experiment0.py

def _build_observation_app(args: argparse.Namespace):
    """Observation-only app: mainnet MarketDataHub, no execution pipeline."""
    from sigforge.application.factory import build_paper_app

    return build_paper_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        with_execution=False,
    )


def _watch_ledger(data_dir: str | Path) -> Any:
    from sigforge.experiments.candle_evidence import CandleEvidenceLedger

    return CandleEvidenceLedger(
        Path(data_dir) / "experiments" / "candle_evidence.jsonl"
    )


def cmd_watch(args: argparse.Namespace) -> int:
    """Run the continuous closed-candle observer (30s polling)."""
    import asyncio

    from sigforge.experiments import watcher as watcher_module
    from sigforge.runtime import single_instance as single_instance_module

    lock = single_instance_module.SingleInstanceLock(
        args.data_dir, runtime="experiment0-watch"
    )
    if not lock.acquire():
        print(
            f"FAIL: another experiment0-watch instance is already running "
            f"on data dir {args.data_dir!r} "
            f"(holder: {single_instance_module.lock_summary(lock.holder())}); "
            "refusing to start"
        )
        return 1
    try:
        app = _build_observation_app(args)
        ledger = _watch_ledger(args.data_dir)
        asyncio.run(
            watcher_module.run_watch_loop(
                app,
                ledger,
                _definition(),
                interval_sec=args.interval,
                once=args.once,
            )
        )
        return 0
    except KeyboardInterrupt:
        print("experiment0 watch: interrupted (clean exit)")
        return 0
    finally:
        lock.release()
```

```python
# parser registration additions inside build_parser()

watch = sub.add_parser(
    "watch",
    help="continuous closed-candle observation (30s daemon, zero trading); --once is diagnostic only",
)
watch.add_argument("--config-dir", default="config/research/experiment0")
watch.add_argument("--data-dir", default="data/experiment0")
watch.add_argument("--interval", type=int, default=30)
watch.add_argument(
    "--once",
    action="store_true",
    help="diagnostic/verification only; NOT a production deployment mode",
)
```

```python
# handlers dict addition
handlers = {
    "preflight": cmd_preflight,
    "propose": cmd_propose,
    "confirm": cmd_confirm,
    "exit": cmd_exit,
    "watch": cmd_watch,
}
```

- [ ] **Step 4: Run tests and verify they pass**

Run: `pytest tests/test_experiment0_watch_cli.py tests/test_experiment0_cli.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/cli/experiment0.py tests/test_experiment0_watch_cli.py
git commit -m "feat(experiment): experiment0 watch CLI with single-instance guard"
```

## Task 5: Governance isolation (AST + Semgrep) and regression

**Files:**
- Create: `tests/test_experiment0_watcher_governance.py`
- Create: `tests/static/semgrep-experiment0-watcher.yml`

**Interfaces:**
- Consumes: module sources `src/sigforge/experiments/watcher.py`, `src/sigforge/experiments/candle_evidence.py`.
- Produces: static proof that the watcher never imports execution spine and never mentions confirm/order placement. Behavior-level proof (LONG/SHORT → evidence first → notification → STOP → no execution call) lives in `tests/test_experiment0_watcher.py` (`test_long_never_invokes_execution_actions`, `test_short_never_invokes_execution_actions`) — AST/Semgrep are complements, not substitutes.

- [ ] **Step 1: Write failing governance tests**

```python
# tests/test_experiment0_watcher_governance.py
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OBSERVATION_MODULES = (
    REPO_ROOT / "src/sigforge/experiments/watcher.py",
    REPO_ROOT / "src/sigforge/experiments/candle_evidence.py",
)
FORBIDDEN_IMPORT_TOKENS = (
    "layer5_execution",
    "certification_decision",
    "research_certification",
    "candidate_lifecycle",
    "strategy_engine.engine",
    "evidence_envelope",
)
FORBIDDEN_WORDS = (
    "confirm_and_execute",
    "create_entry_order",
    "submit_order",
    "set_leverage",
    "cancel_order",
)


def test_observation_modules_have_no_execution_imports() -> None:
    for path in OBSERVATION_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for token in FORBIDDEN_IMPORT_TOKENS:
                    assert token not in node.module, (
                        f"{path.name} imports {node.module}"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for token in FORBIDDEN_IMPORT_TOKENS:
                        assert token not in alias.name, (
                            f"{path.name} imports {alias.name}"
                        )


def test_observation_modules_never_mention_execution_verbs() -> None:
    for path in OBSERVATION_MODULES:
        source = path.read_text(encoding="utf-8")
        for word in FORBIDDEN_WORDS:
            assert word not in source, f"{path.name} contains {word}"
```

- [ ] **Step 2: Run tests and verify they fail if watcher leaks**

Run: `pytest tests/test_experiment0_watcher_governance.py -v`
Expected: PASS with Task 2 implementation (no execution imports); if the watcher accidentally imports execution spine, FAIL.

- [ ] **Step 3: Add Semgrep rule file**

```yaml
# tests/static/semgrep-experiment0-watcher.yml
rules:
  - id: experiment0-watcher-execution-boundary
    languages: [python]
    severity: ERROR
    message: >-
      Experiment 0 watcher/evidence modules must never import the Layer 5
      execution spine, OMS, approval, R7, Certification or Candidate authority.
    paths:
      include:
        - '**/src/sigforge/experiments/watcher.py'
        - '**/src/sigforge/experiments/candle_evidence.py'
    patterns:
      - pattern-either:
          - pattern: import sigforge.layer5_execution
          - pattern: import sigforge.layer5_execution.$X
          - pattern: from sigforge.layer5_execution import $X
          - pattern: from sigforge.layer5_execution.$X import $Y
          - pattern: from sigforge.application.readiness import $X
          - pattern: from sigforge.contracts.certification_decision import $X
          - pattern: from sigforge.application.research_certification import $X
```

- [ ] **Step 4: Run static checks**

Run:

```bash
pytest tests/test_experiment0_watcher_governance.py -v
semgrep scan --config tests/static/semgrep-experiment0-watcher.yml --metrics=off
```

Expected: pytest PASS; semgrep exit 0 with `0 findings`.

- [ ] **Step 5: Run full Experiment 0 regression**

Run:

```bash
pytest tests/test_experiment_candle_evidence.py tests/test_experiment0_watcher.py tests/test_experiment0_watch_cli.py tests/test_experiment0_cli.py tests/test_experiment_live_preflight_driver.py tests/test_experiment_live_readiness_leverage.py tests/test_experiment0_e2e_and_isolation.py tests/test_experiment_symbol_freeze.py tests/test_experiment_strategy.py tests/test_experiment_data_adapter.py -q
```

Expected: PASS (all collected)

- [ ] **Step 6: Commit**

```bash
git add tests/test_experiment0_watcher_governance.py tests/static/semgrep-experiment0-watcher.yml
git commit -m "test(experiment): watcher governance isolation and semgrep rule"
```

## Task 6: Windows 11 ops runbook

**Files:**
- Create: `docs/ops/experiment0-watcher-runbook.md`

**Interfaces:**
- Consumes: `experiment0 watch` command shape, evidence ledger path, heartbeat path.
- Produces: Human-operable runbook for Task Scheduler / NSSM startup, recovery, gap policy, notification behavior, and zero-order guarantees.

- [ ] **Step 1: Write the runbook**

```markdown
# Experiment 0 Continuous Closed-Candle Watcher — Windows 11 Runbook

## Command

    python -m sigforge.cli.experiment0 watch `
      --config-dir config/research/experiment0 `
      --data-dir data/experiment0 `
      --interval 30

`--once` runs one detection pass and exits (useful for verification).

> **Deployment modes are not interchangeable.** Production observation = a
> long-running 30s daemon supervised by Task Scheduler or NSSM. `--once` is a
> verification / diagnostic mode only and is NOT a production deployment mode.

## Evidence

- Ledger: `data/experiment0/experiments/candle_evidence.jsonl` (append-only, source of truth)
- Heartbeat: `data/experiment0/health/sigforge_heartbeat.json`
- Market payloads: `sigforge_market_cache.db` + `sigforge_events.db`

## Task Scheduler (preferred)

Register a task at logon (or boot) that starts the long-running 30s daemon:

    ```powershell
    python -m sigforge.cli.experiment0 watch `
      --config-dir config/research/experiment0 `
      --data-dir data/experiment0 `
      --interval 30
    ```

Task settings: `StartWhenAvailable`, restart-on-failure, `MultipleInstances IgnoreNew`. The single-instance lock prevents two writers on the same data dir.

`--once` is reserved for smoke/verification runs only; do not register production tasks that repeatedly invoke `--once`.

## NSSM

Follow the existing BookTicker NSSM pattern: NSSM wraps `python -m sigforge.cli.experiment0 watch ...`, auto-start at boot, restart delay 10s.

## Machine reboot recovery

1. Service/task starts watcher automatically.
2. Watcher reads `candle_evidence.jsonl`.
3. Already-processed candles are skipped by `candle_id`.
4. Only fresh closed candles are evaluated; offline gaps are not backfilled.

## Zero-order guarantee

The watcher never imports Layer 5 and never calls propose/confirm/order. LONG/SHORT writes evidence, sends `WATCHER STOPPED — HUMAN ACTION REQUIRED`, and exits. A Human then decides whether to run the sanctioned `experiment0 propose` flow.

## Notification

Feishu is used when `FEISHU_APP_ID/SECRET/CHAT_ID` or `LARK_WEBHOOK_URL` is configured. Otherwise output/log-only. Notification failure never changes evidence.
```

- [ ] **Step 2: Verify document exists and contains required sections**

Run: `Get-Content docs\ops\experiment0-watcher-runbook.md | Select-String "Task Scheduler|NSSM|Zero-order|Heartbeat|Ledger"`
Expected: all five matches present

- [ ] **Step 3: Commit**

```bash
git add docs/ops/experiment0-watcher-runbook.md
git commit -m "docs(experiment): windows watcher runbook"
```

## Self-Review

- Spec coverage: candle identity (Task 1), ledger dedupe/recovery + truncated/corrupt fail-closed (Task 1), watcher fetch/detect/evaluate/persist with authoritative data-quality matrix (Task 2), HOLD/NO_DECISION continuation (Task 2), LONG/SHORT evidence-first STOP with runtime no-execution proof (Task 2), restart recovery / ledger failure stop (Task 2), notification decoupling (Task 3), CLI + lock/heartbeat + no `--consent-real` (Task 4), AST + Semgrep + behavioral governance (Task 2 + Task 5), production-vs-`--once` runbook (Task 6).
- Test counts: Task 1 = 10; Task 2 = 19; Task 2 + Task 3 = 22; Task 4 CLI tests = 3 (+ existing experiment0 CLI regression).
- Placeholder scan: no TBD/TODO; every code step contains concrete test and implementation content.
- Type consistency: `CandleEvidenceLedger` methods and `WatcherTick` fields are defined once in Task 1/2 and used verbatim in later tasks; `cmd_watch` returns `int` and uses `run_watch_loop(..., once=args.once)`.
- Failure-matrix consistency: watcher code branches match the authoritative matrix: RETRY for network/insufficient, FAIL-CLOSED STOP for stale/invalid/ledger failures, FAILED evidence + STOP for strategy exceptions, evidence-first STOP for LONG/SHORT, non-blocking notification.
- Idempotency consistency: dedupe is only `ledger.is_processed(candle_id)`; `latest_processed_close_ms()` is diagnostic-only and never used by watcher code.

## Execution Handoff

Plan complete. After Human Authorization, execute this plan task-by-task using:

1. **Subagent-Driven (recommended)** — `superpowers:subagent-driven-development`
2. **Inline Execution** — `superpowers:executing-plans`
