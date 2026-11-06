"""The workspace data directory of the operations pages.

The scheduled jobs (experimental trader, account event stream, notifications, research) write under the
repository's ``data/``. ``serve`` uses that directory as its own data dir; ``serve-trading`` keeps its runtime
stores in its own data dir (the service runs ``--data-dir data/soak_demo``) and records the workspace as
``app.state.workspace_data_dir`` (``--workspace-data-dir``, default ``data``). Without it, the app data dir is
the workspace.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def workspace_data_dir(request: Any) -> Path | None:
    explicit = getattr(request.app.state, "workspace_data_dir", None)
    if explicit is not None:
        return Path(explicit)
    data_dir = getattr(request.app.state.sf, "data_dir", None)
    return Path(data_dir) if data_dir is not None else None
