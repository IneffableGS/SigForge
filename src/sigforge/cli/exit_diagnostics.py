"""Exit-wait diagnostics for CLI coroutines (OI-14).

``sf analyze`` sometimes took 7-8 s to exit after printing its report. The
inference is that ``asyncio.run`` waited for default-executor threads still
inside a network call. The thread pool is shared with order-path code, so
exiting without waiting is not safe; instead, when closing the loop takes
longer than ``WAIT_REPORT_S``, the names and current stacks of the threads that
are still alive are printed to stderr. Behaviour is otherwise identical to
``asyncio.run``.
"""
from __future__ import annotations

import asyncio
import sys
import threading
import traceback
from collections.abc import Coroutine
from typing import Any

WAIT_REPORT_S = 2.0


def _dump_threads(stream) -> None:
    frames = sys._current_frames()  # noqa: SLF001 - diagnostics only
    main = threading.main_thread()
    for thread in threading.enumerate():
        if thread is main or thread is threading.current_thread() or thread.daemon:
            continue
        frame = frames.get(thread.ident)
        stack = "".join(traceback.format_stack(frame, limit=6)) if frame else "  <no frame>\n"
        print(f"[exit-wait] thread {thread.name!r} still running:\n{stack}", file=stream)


def run_with_exit_diagnostics(coro: Coroutine[Any, Any, Any], *, report_after_s: float = WAIT_REPORT_S,
                              stream=None) -> Any:
    out = stream if stream is not None else sys.stderr
    with asyncio.Runner() as runner:
        result = runner.run(coro)
        done = threading.Event()

        def watch() -> None:
            if not done.wait(report_after_s):
                print(f"[exit-wait] closing the event loop is taking > {report_after_s:.0f}s; "
                      "threads still running:", file=out)
                _dump_threads(out)

        watcher = threading.Thread(target=watch, name="exit-wait-watch", daemon=True)
        watcher.start()
        try:
            runner.close()  # cancels tasks, shuts down async generators and the default executor
        finally:
            done.set()
    return result
