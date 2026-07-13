from __future__ import annotations


def kronos_deps_available() -> bool:
    try:
        import torch  # noqa: F401

        return True
    except ImportError:
        return False


def timesfm_deps_available() -> bool:
    try:
        import timesfm  # noqa: F401

        return True
    except ImportError:
        return False


def chronos_deps_available() -> bool:
    try:
        import chronos  # noqa: F401

        return True
    except ImportError:
        return False
