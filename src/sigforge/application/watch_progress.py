from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sigforge.application.alerts.watch_service import WatchScanRow

ProgressFn = Callable[[str], None]


def setup_watch_logging(*, verbose: bool, trace: bool) -> None:
    if not verbose and not trace:
        return
    level = logging.INFO if trace else logging.WARNING
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s %(message)s",
            datefmt="%H:%M:%S",
        )
    else:
        root.setLevel(level)
    for name in ("httpx", "httpcore", "transformers", "sentence_transformers", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def make_progress(*, enabled: bool, prefix: str = "") -> ProgressFn | None:
    if not enabled:
        return None

    def emit(msg: str) -> None:
        line = f"{prefix}{msg}" if prefix else msg
        print(line, flush=True)

    return emit


def format_symbol_result(row: WatchScanRow) -> str:
    from sigforge.application.symbols.display import display_symbol

    sym = display_symbol(row.symbol)
    if row.status == "prescreen_skip":
        return f"{sym}: prescreen_skip (lite 预筛未通过)"
    if row.status == "error":
        return f"{sym}: ERROR — {row.error}"
    conf = f"{row.confidence:.0%}" if row.confidence is not None else "—"
    action = row.action or "hold"
    bias = row.bias or "—"
    detail = row.one_liner or ""
    tag = " · 已推送" if row.pushed else ""
    return f"{sym}: {action} | {bias} ({conf}) — {detail}{tag}"
