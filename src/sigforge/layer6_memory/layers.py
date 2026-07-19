"""Target Memory layers (Working / Episodic / Semantic)."""

from __future__ import annotations

from enum import StrEnum


class MemoryLayer(StrEnum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
