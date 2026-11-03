"""WORM (append-only) per-symbol per-UTC-day raw + normalized writers.

Layout (matches the Tardis-compatible tree expected by ``book_ticker_acquisition``):

- ``{root}/raw/{YYYY-MM-DD}/{SYMBOL}.jsonl.gz`` — authoritative raw events
- ``{root}/binance-futures/book_ticker/{SYMBOL}/{SYMBOL}-{YYYY-MM-DD}.csv.gz``
  — normalized 7-column CSV consumed by ``expected_daily_files`` /
  ``coverage_audit`` / ``ingest_book_ticker_file``.

Files are append-only: reopening never truncates and the CSV header is written
exactly once (when the file is new or empty). Sealing a day is the manifest's
job (``manifest.build_day_manifest``); the collector refuses to start a day
that is already sealed.
"""

from __future__ import annotations

import csv
import gzip
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.rows import CSV_HEADER


def utc_day_of(ts_ms: int) -> datetime:
    """UTC day (midnight) containing ``ts_ms``."""
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )


def raw_jsonl_path(root: str | Path, day: datetime, exchange_symbol: str) -> Path:
    return Path(root) / "raw" / day.strftime("%Y-%m-%d") / f"{exchange_symbol}.jsonl.gz"


def normalized_csv_path(root: str | Path, day: datetime, exchange_symbol: str) -> Path:
    return (
        Path(root)
        / "binance-futures"
        / "book_ticker"
        / exchange_symbol
        / f"{exchange_symbol}-{day.strftime('%Y-%m-%d')}.csv.gz"
    )


class DayWriter:
    """One append-only writer per (symbol, UTC day).

    WORM semantics are strict: if either the raw JSONL or the normalized CSV
    already exists for the (symbol, day), opening a writer raises
    ``FileExistsError``. A crashed day is never silently resumed or merged --
    the collector refuses to start that day and the runbook marks it FAIL.
    """

    def __init__(self, root: str | Path, day: datetime, symbol: str) -> None:
        self.day = day
        self.symbol = symbol
        raw = raw_jsonl_path(root, day, symbol)
        csv_path = normalized_csv_path(root, day, symbol)
        if raw.exists() or csv_path.exists():
            raise FileExistsError(
                f"day files already exist for {symbol} on {day.date()} "
                "(WORM: refusing overwrite/resume)"
            )
        raw.parent.mkdir(parents=True, exist_ok=True)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._raw = gzip.open(raw, "at", encoding="utf-8", newline="")
        self._csv = gzip.open(csv_path, "wt", encoding="utf-8", newline="")
        self._csv_writer = csv.writer(self._csv)
        self._csv_writer.writerow(CSV_HEADER)
        self.raw_path = raw
        self.csv_path = csv_path

    def write_raw_line(self, line: str) -> None:
        if not line.endswith("\n"):
            line += "\n"
        self._raw.write(line)

    def write_csv_row(self, row: list[str]) -> None:
        self._csv_writer.writerow(row)

    def flush(self) -> None:
        """Push buffered bytes to the OS so files grow on disk mid-run.

        Buffered gzip text writers in this environment only reach the OS on
        flush/close; without periodic flush a full day's compressed data would
        accumulate in process memory and disk monitoring would show 0 bytes.
        """
        self._raw.flush()
        self._csv.flush()

    def close(self) -> None:
        self._raw.close()
        self._csv.close()
