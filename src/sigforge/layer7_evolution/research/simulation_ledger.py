"""Project one Phase 2 research run into a paper ledger.

The ledger copies the published cash and PnL in ``result.json``. It does not
reprice fills. ``trades.jsonl`` is a second source file: its hash is part of
the identity, and a changed file is projected again instead of reusing a PASS.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

LEDGER_NAME = "simulation_ledger.json"
RESULT_NAME = "result.json"
TRADES_NAME = "trades.jsonl"
PHASE2_RESEARCH_CLOCK = "phase2_single_contract"
_CENT = Decimal("0.0001")
_HALF_CENT = Decimal("0.00005")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(body, dict):
        raise ValueError(f"{path.name} is not an object")
    return body


def _load_trades(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError("trade row is not an object")
        rows.append(row)
    return rows


def _clock(result: Mapping[str, Any]) -> str | None:
    spec = result.get("spec") if isinstance(result.get("spec"), Mapping) else {}
    snapshot = result.get("config_snapshot") if isinstance(result.get("config_snapshot"), Mapping) else {}
    clock = spec.get("research_clock") or snapshot.get("research_clock")
    return str(clock) if clock else None


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def _sum_field(rows: list[Mapping[str, Any]], name: str) -> Decimal | None:
    total = Decimal("0")
    for row in rows:
        if name not in row:
            return None
        total += _decimal(row[name])
    return total


def _within_rounding(actual: Decimal, published: Decimal, lines: int) -> bool:
    room = _HALF_CENT * Decimal(lines + 1)
    return abs(actual - published) <= room


@contextmanager
def _exclusive(directory: Path) -> Iterator[None]:
    """Block other projectors for this run directory until the ledger is replaced."""
    path = directory / "simulation_ledger.lock"
    flags = os.O_CREAT | os.O_RDWR
    fd = os.open(path, flags)
    try:
        if os.path.getsize(path) == 0:
            try:
                os.write(fd, b"\0")
            except PermissionError:
                pass
        os.lseek(fd, 0, os.SEEK_SET)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _source_current(directory: Path, ledger: Mapping[str, Any]) -> bool:
    """True only when both recorded source hashes equal the files on disk."""
    files = ledger.get("source_files") if isinstance(ledger.get("source_files"), Mapping) else None
    if files is None:
        return False
    recorded_result = files.get("result_sha256")
    recorded_trades = files.get("trades_sha256")
    if not isinstance(recorded_result, str) or not isinstance(recorded_trades, str):
        return False
    try:
        result_sha = _sha256(directory / RESULT_NAME)
        trades_sha = _sha256(directory / TRADES_NAME)
    except OSError:
        return False
    return result_sha == recorded_result and trades_sha == recorded_trades


def read_simulation_ledger(directory: Path | str) -> dict[str, Any] | None:
    """Stored ledger plus a read-only source check.

    ``reconciliation_status`` stays as written. ``source_current`` is computed
    here and is not stored. A changed, missing, or unreadable source file makes
    ``source_current`` false, so an old PASS is not a current PASS. This read
    does not project, replace, or delete anything.
    """
    directory = Path(directory)
    path = directory / LEDGER_NAME
    if not path.is_file():
        return None
    try:
        body = _load_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return {
            "fact_class": "SIMULATION_LEDGER",
            "provenance": "PAPER_SIMULATION",
            "reconciliation_status": "UNREADABLE",
            "source_current": False,
            "authorizes_orders": False,
        }
    return {**body, "source_current": _source_current(directory, body)}


def project_simulation_ledger(directory: Path | str) -> dict[str, Any] | None:
    """Write the ledger for a Phase 2 run. Other clocks are left untouched.

    A matching pair of source hashes returns the existing file bytes' content
    without rewriting it. A changed ``trades.jsonl`` or ``result.json`` is
    projected again. A crash before the atomic replace leaves the previous
    ledger in place.
    """
    directory = Path(directory)
    result_path = directory / RESULT_NAME
    if not result_path.is_file():
        raise FileNotFoundError(result_path)
    with _exclusive(directory):
        result = _load_json(result_path)
        if _clock(result) != PHASE2_RESEARCH_CLOCK:
            return None
        trades_path = directory / TRADES_NAME
        result_sha = _sha256(result_path)
        trades_sha = _sha256(trades_path) if trades_path.is_file() else None
        current = _stored(directory)
        if current is not None and _same_sources(current, result_sha, trades_sha):
            return current
        ledger = _build(directory, result, result_sha, trades_sha)
        _publish(directory, ledger)
        return ledger


def _stored(directory: Path) -> dict[str, Any] | None:
    path = directory / LEDGER_NAME
    if not path.is_file():
        return None
    try:
        return _load_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _same_sources(ledger: Mapping[str, Any], result_sha: str, trades_sha: str | None) -> bool:
    files = ledger.get("source_files") if isinstance(ledger.get("source_files"), Mapping) else {}
    return files.get("result_sha256") == result_sha and files.get("trades_sha256") == trades_sha


def _publish(directory: Path, ledger: Mapping[str, Any]) -> None:
    final = directory / LEDGER_NAME
    tmp = directory / f"{LEDGER_NAME}.tmp"
    payload = json.dumps(ledger, indent=2, ensure_ascii=False)
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, final)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _build(
    directory: Path,
    result: Mapping[str, Any],
    result_sha: str,
    trades_sha: str | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    summary = result.get("summary") if isinstance(result.get("summary"), Mapping) else None
    if summary is None:
        reasons.append("SUMMARY_MISSING")
        summary = {}
    diagnostics = result.get("diagnostics") if isinstance(result.get("diagnostics"), Mapping) else {}
    position = diagnostics.get("sample_end_position") if isinstance(diagnostics.get("sample_end_position"), Mapping) else None
    if position is None:
        reasons.append("SAMPLE_POSITION_MISSING")
        position = {}
    trades_path = directory / TRADES_NAME
    rows: list[dict[str, Any]] = []
    if trades_sha is None:
        reasons.append("TRADES_MISSING")
    else:
        try:
            rows = _load_trades(trades_path)
        except (OSError, ValueError, json.JSONDecodeError):
            reasons.append("TRADES_UNREADABLE")
    required = ("initial_equity", "ending_equity", "total_net_pnl", "trades", "total_commission", "total_slippage", "total_funding")
    if any(name not in summary for name in required):
        reasons.append("SUMMARY_FIELDS_MISSING")
    if "trades" in summary and len(rows) != int(summary["trades"]):
        reasons.append("TRADE_COUNT_MISMATCH")
    if result.get("trades_count") is not None and int(result["trades_count"]) != len(rows):
        reasons.append("TRADES_COUNT_MISMATCH")
    line_net = _sum_field(rows, "net_pnl")
    line_commission = _sum_field(rows, "commission_paid")
    line_slippage = _sum_field(rows, "slippage_paid")
    line_funding = _sum_field(rows, "funding_paid")
    if line_net is None or line_commission is None or line_slippage is None or line_funding is None:
        reasons.append("TRADE_FIELDS_MISSING")
    elif "total_net_pnl" in summary:
        if not _within_rounding(line_net, _decimal(summary["total_net_pnl"]), len(rows)):
            reasons.append("LINE_NET_DIFFERS")
        if "total_commission" in summary and not _within_rounding(line_commission, _decimal(summary["total_commission"]), len(rows)):
            reasons.append("LINE_COMMISSION_DIFFERS")
        if "total_slippage" in summary and not _within_rounding(line_slippage, _decimal(summary["total_slippage"]), len(rows)):
            reasons.append("LINE_SLIPPAGE_DIFFERS")
        if "total_funding" in summary and not _within_rounding(line_funding, _decimal(summary["total_funding"]), len(rows)):
            reasons.append("LINE_FUNDING_DIFFERS")
    status = str(position.get("status") or "")
    if summary.get("position_status") not in (None, status):
        reasons.append("POSITION_STATUS_MISMATCH")
    open_partial = position.get("partial_realized_net")
    unrealized = position.get("unrealized_pnl")
    if status == "FLAT":
        qty = 0
    elif status == "OPEN_AT_SAMPLE_END":
        qty = position.get("qty")
        if qty is None:
            reasons.append("OPEN_QTY_MISSING")
    else:
        reasons.append("POSITION_STATUS_UNKNOWN")
        qty = None
    spec = result.get("spec") if isinstance(result.get("spec"), Mapping) else {}
    return {
        "fact_class": "SIMULATION_LEDGER",
        "provenance": "PAPER_SIMULATION",
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "record_id": result.get("record_id"),
        "spec_sha256": result.get("spec_sha256") or spec.get("spec_sha256"),
        "research_clock": PHASE2_RESEARCH_CLOCK,
        "reconciliation_status": "FAIL" if reasons else "PASS",
        "reasons": reasons,
        "source_files": {
            "result_sha256": result_sha,
            "trades_sha256": trades_sha,
        },
        "accounting": {
            "initial_cash_source": "result.summary.initial_equity",
            "buy_sell": "NOT_RECOMPUTED_FROM_PRICES",
            "fees": "INCLUDED_IN_RECORDED_NET_PNL",
            "partial_close": "INCLUDED_IN_CLOSING_TRADE_OR_OPEN_SNAPSHOT",
            "open_at_sample_end": "EXCLUDED_FROM_REALIZED_CASH",
            "line_sum_rule": "SUM_OF_STORED_FIELDS",
            "line_sum_tolerance": "HALF_ULP_PER_LINE_AT_4_DECIMALS",
        },
        "cash": {
            "initial": summary.get("initial_equity"),
            "ending": summary.get("ending_equity"),
            "realized_net": summary.get("total_net_pnl"),
            "line_net_pnl": None if line_net is None else format(line_net, "f"),
            "open_partial_realized_net": open_partial,
            "open_partial_included_in_realized_cash": False,
            "unrealized_pnl": unrealized,
            "unrealized_included_in_realized_cash": False,
        },
        "fees": {
            "commission": summary.get("total_commission"),
            "slippage": summary.get("total_slippage"),
            "funding": summary.get("total_funding"),
            "charged_again": False,
        },
        "position": {
            "status": status or None,
            "side": position.get("side"),
            "qty": qty,
            "partial_fills": list(position.get("partial_fills") or []),
        },
        "orders": {
            "closed_trades": len(rows),
            "unfilled": list(diagnostics.get("unfilled_orders") or []),
        },
    }
