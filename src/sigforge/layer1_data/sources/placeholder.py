from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery


class PlaceholderSource:
    """Stub data source — returns empty payload until real integration."""

    def __init__(self, source_id: str, data_kind: DataKind) -> None:
        self.source_id = source_id
        self.data_kind = data_kind

    async def fetch(self, query: DataQuery) -> dict | list:
        del query
        if self.data_kind in (DataKind.TICK, DataKind.ORDERBOOK):
            return []
        return {"status": "placeholder", "kind": self.data_kind.value}


def tick_placeholder() -> PlaceholderSource:
    return PlaceholderSource("tick_placeholder", DataKind.TICK)


def orderbook_placeholder() -> PlaceholderSource:
    return PlaceholderSource("orderbook_placeholder", DataKind.ORDERBOOK)


def onchain_placeholder() -> PlaceholderSource:
    return PlaceholderSource("onchain_placeholder", DataKind.ONCHAIN)


def macro_placeholder() -> PlaceholderSource:
    return PlaceholderSource("macro_placeholder", DataKind.MACRO)
