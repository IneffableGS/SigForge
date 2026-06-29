from __future__ import annotations

import asyncio
import logging
from typing import Any

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.base import DataSource

logger = logging.getLogger(__name__)

_DEFAULT_SOURCE_TIMEOUT_SEC = 12.0


class FallbackDataSource:
    """Try sources in order; first success wins (DSA data_provider pattern)."""

    def __init__(
        self,
        sources: list[DataSource],
        *,
        source_id: str,
        data_kind: DataKind,
        source_timeout_sec: float = _DEFAULT_SOURCE_TIMEOUT_SEC,
    ) -> None:
        if not sources:
            raise ValueError("FallbackDataSource requires at least one source")
        self._sources = sources
        self.source_id = source_id
        self.data_kind = data_kind
        self._source_timeout_sec = max(1.0, float(source_timeout_sec))
        self.last_source_id: str | None = None
        self.last_errors: list[dict[str, str]] = []

    @staticmethod
    def _is_failed_payload(kind: DataKind, payload: Any) -> bool:
        if payload is None:
            return True
        if kind == DataKind.OHLCV and isinstance(payload, list) and len(payload) == 0:
            return True
        if kind == DataKind.NEWS and isinstance(payload, list) and len(payload) == 0:
            return True
        if isinstance(payload, dict) and payload.get("status") == "fetch_failed":
            return True
        return False

    @property
    def primary_source_id(self) -> str:
        return self._sources[0].source_id

    async def fetch(self, query: DataQuery) -> Any:
        self.last_errors = []
        for source in self._sources:
            try:
                payload = await asyncio.wait_for(
                    source.fetch(query),
                    timeout=self._source_timeout_sec,
                )
                if self._is_failed_payload(self.data_kind, payload):
                    self.last_errors.append(
                        {"source": source.source_id, "error": "empty_or_failed_payload"},
                    )
                    continue
                self.last_source_id = source.source_id
                return payload
            except TimeoutError:
                err = f"timeout after {self._source_timeout_sec:.0f}s"
                self.last_errors.append({"source": source.source_id, "error": err})
                logger.warning(
                    "fallback miss source=%s kind=%s error=%s",
                    source.source_id,
                    self.data_kind.value,
                    err,
                )
            except Exception as exc:  # noqa: BLE001
                self.last_errors.append(
                    {"source": source.source_id, "error": str(exc) or type(exc).__name__},
                )
                logger.warning(
                    "fallback miss source=%s kind=%s error=%s",
                    source.source_id,
                    self.data_kind.value,
                    exc,
                )
        raise RuntimeError(
            f"All sources failed for {self.data_kind.value}: {self.last_errors}",
        )
