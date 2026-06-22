from __future__ import annotations

import uuid


def new_trace_id() -> str:
    """Generate a 32-char hex id that threads one decision through all layers."""
    return uuid.uuid4().hex
