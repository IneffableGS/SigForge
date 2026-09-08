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
