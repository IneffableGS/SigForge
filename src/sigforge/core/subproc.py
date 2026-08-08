"""Windows subprocess helpers for background/ops runs.

A console child spawned by a process without a console (e.g. pythonw) gets a
brand-new visible console window for a moment. CREATE_NO_WINDOW suppresses that
so scheduled/background runs do not flash a black window on the desktop.
"""

from __future__ import annotations

import subprocess
import sys

_CREATE_NO_WINDOW = 0x08000000


def no_window_creation_flags() -> int:
    """Return subprocess creation flags that suppress new console windows on Windows."""
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", _CREATE_NO_WINDOW)
    return 0
