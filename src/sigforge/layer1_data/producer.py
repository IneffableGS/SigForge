from __future__ import annotations

from typing import Any

from sigforge.layer1_data.sources.base import DataSource
from sigforge.layer1_data.topics import parse_topic, topic_to_query


class SourceProducer:
    """Adapt an existing DataSource into a topic Producer."""

    def __init__(self, source: DataSource) -> None:
        self._source = source
        self.data_kind = source.data_kind
        self.source_id = source.source_id

    async def refresh(self, topics: list[str]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for topic in topics:
            parts = parse_topic(topic)
            if parts["kind"] != self.data_kind:
                raise ValueError(
                    f"topic kind {parts['kind']} != producer kind {self.data_kind}"
                )
            query = topic_to_query(topic)
            out[topic] = await self._source.fetch(query)
        return out
