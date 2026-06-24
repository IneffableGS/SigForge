from __future__ import annotations

from sigforge.layer1_data.sources.onchain.merge import FreeOnChainStack, build_free_onchain_stack, merge_onchain

__all__ = ["MergedOnChainSource", "FreeOnChainStack", "build_free_onchain_stack", "merge_onchain"]


class MergedOnChainSource(FreeOnChainStack):
    """Backward-compatible alias for FreeOnChainStack."""

    source_id = "free_onchain_stack"

    def __init__(self, *, stack: FreeOnChainStack | None = None) -> None:
        if stack is not None:
            self._sources = stack._sources  # noqa: SLF001
        else:
            super().__init__()
