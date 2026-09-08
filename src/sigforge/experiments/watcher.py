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
