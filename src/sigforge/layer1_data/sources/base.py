from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from sigforge.layer1_data.models import DataKind, DataQuery


@runtime_checkable
class DataSource(Protocol):
    source_id: str
    data_kind: DataKind

    async def fetch(self, query: DataQuery) -> Any: ...
