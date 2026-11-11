"""The quote source over the per-second stream store (``stream_store_quotes``), used to measure fill markouts.

The quote-based paper account that used to live here (orders filled later against recorded quotes) was removed on
2026-11-11 with its routes and the OMS approval flow (CHG-2026-11-066): it had no quotes since the per-second collector
was retired (CHG-2026-11-061). The history is in git.
"""
from __future__ import annotations

from typing import Callable

from sigforge.application.quote_fill_model import Quote

QuoteSource = Callable[[str, int, int], list[Quote]]


def stream_store_quotes(store) -> QuoteSource:
    """Quote source over ``layer1_data.stream_accumulation.MarketStreamStore``."""

    def load(symbol: str, start_s: int, end_s: int) -> list[Quote]:
        return [Quote(ts_s=r["ts_s"], bid=r["bid"], bid_qty=r["bid_qty"], ask=r["ask"], ask_qty=r["ask_qty"],
                      high=r["high"], low=r["low"])
                for r in store.load(symbol, start_s=start_s, end_s=end_s)]

    return load
