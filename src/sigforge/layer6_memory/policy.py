"""Memory Read / Write Policy (C-M5-10, C-M5-20b)."""

from __future__ import annotations

from sigforge.layer6_memory.layers import MemoryLayer

# Write producers (C-M5-10)
_WRITE_ROLES: dict[MemoryLayer, frozenset[str]] = {
    MemoryLayer.WORKING: frozenset({"runtime"}),
    MemoryLayer.EPISODIC: frozenset({"outcome", "reflector", "evaluation"}),
    MemoryLayer.SEMANTIC: frozenset({"evolution", "evaluation"}),
}


class MemoryPolicyError(PermissionError):
    """Raised when Memory Read/Write Policy is violated."""


def assert_write_allowed(layer: MemoryLayer, *, caller_role: str) -> None:
    role = (caller_role or "").strip().lower()
    allowed = _WRITE_ROLES.get(layer, frozenset())
    if role not in allowed:
        if layer is MemoryLayer.SEMANTIC:
            raise MemoryPolicyError(
                f"Semantic write denied for caller_role={caller_role!r} "
                "(Agent cannot modify Semantic; only evolution/evaluation)"
            )
        if layer is MemoryLayer.EPISODIC:
            raise MemoryPolicyError(
                f"Episodic write denied for caller_role={caller_role!r} "
                "(only outcome/reflector/evaluation)"
            )
        raise MemoryPolicyError(
            f"Working write denied for caller_role={caller_role!r} (only runtime)"
        )


def assert_read_allowed(
    layer: MemoryLayer,
    *,
    caller_role: str,
    session_id: str | None = None,
    symbol: str | None = None,
    allowed_symbols: frozenset[str] | None = None,
) -> None:
    del caller_role  # all known roles may read; scope rules apply below
    if layer is MemoryLayer.WORKING and not session_id:
        raise MemoryPolicyError("Working read requires current session_id")
    if layer is MemoryLayer.EPISODIC and allowed_symbols is not None:
        sym = symbol or ""
        if sym and sym not in allowed_symbols:
            raise MemoryPolicyError(
                f"Episodic read denied: symbol={sym!r} outside permission scope"
            )
    # Semantic: readable as context only — no extra gate here; callers must not
    # treat results as ResearchEvidence / Risk authority (see facade helper).
