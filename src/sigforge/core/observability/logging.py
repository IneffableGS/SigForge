from __future__ import annotations

import json
import logging
from typing import Any


class _JsonAdapter(logging.LoggerAdapter):
    def process(self, msg: str, kwargs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        extra = kwargs.pop("extra", {}) or {}
        record = {"msg": msg, "trace_id": self.extra.get("trace_id")}
        record.update(extra)
        return json.dumps(record), kwargs


def get_logger(name: str, trace_id: str | None = None) -> logging.LoggerAdapter:
    """Return a logger that emits a single JSON line carrying trace_id."""
    base = logging.getLogger(f"sigforge.{name}")
    return _JsonAdapter(base, {"trace_id": trace_id})
