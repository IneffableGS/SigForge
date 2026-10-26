"""What the factor layer needs from the composition root (``application.SigForgeApp``).

A structural type, so the factor layer does not import ``application``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class FactorApp(Protocol):
    settings: Any
    data_dir: Path
    hub: Any
