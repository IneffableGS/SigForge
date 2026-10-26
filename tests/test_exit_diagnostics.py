"""Exit-wait diagnostics: same result as asyncio.run; a slow executor shutdown is reported."""

from __future__ import annotations

import asyncio
import io
import threading
import time

from sigforge.cli.exit_diagnostics import run_with_exit_diagnostics


def test_returns_the_coroutine_result_without_noise() -> None:
    async def main() -> int:
        return 7

    out = io.StringIO()
    assert run_with_exit_diagnostics(main(), stream=out) == 7
    assert out.getvalue() == ""


def test_reports_threads_that_delay_the_exit() -> None:
    release = threading.Event()

    async def main() -> str:
        loop = asyncio.get_running_loop()
        loop.run_in_executor(None, release.wait, 5)  # still running when main returns
        return "done"

    out = io.StringIO()
    threading.Timer(0.6, release.set).start()
    started = time.perf_counter()
    assert run_with_exit_diagnostics(main(), report_after_s=0.2, stream=out) == "done"
    assert time.perf_counter() - started >= 0.5  # it still waited (behaviour unchanged)
    text = out.getvalue()
    assert "closing the event loop is taking" in text
    assert "still running:" in text and "threading.py" in text  # the blocked thread's stack
