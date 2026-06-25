from __future__ import annotations

import platform


def is_arm_or_emulated() -> bool:
    machine = platform.machine().lower()
    return machine in {"arm64", "aarch64", "arm"} or "arm" in platform.platform().lower()


def prefer_fake_embedding_on_arm() -> bool:
    """Windows ARM + x64 Python often crashes loading sentence-transformers."""
    return is_arm_or_emulated()
