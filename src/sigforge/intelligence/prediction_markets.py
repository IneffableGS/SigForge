from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import MarketSnapshot

GAMMA_API = "https://gamma-api.polymarket.com/markets"

_SYMBOL_KEYWORDS: dict[str, list[str]] = {
    "btc": ["bitcoin", "btc"],
    "eth": ["ethereum", "eth"],
    "sol": ["solana", "sol"],
    "default": ["crypto", "bitcoin"],
}


def parse_gamma_markets(markets: list[dict[str, Any]]) -> dict[str, float]:
    """Extract yes-probability per asset key from Polymarket Gamma market list."""
    probs: dict[str, list[float]] = {key: [] for key in _SYMBOL_KEYWORDS}

    for market in markets:
        if market.get("active") is False:
            continue
        question = str(market.get("question") or market.get("title") or "").lower()
        if not question:
            continue
        price = _yes_price(market)
        if price is None:
            continue
        for key, keywords in _SYMBOL_KEYWORDS.items():
            if any(kw in question for kw in keywords):
                probs[key].append(price)

    result: dict[str, float] = {}
    for key, values in probs.items():
        if values:
            result[key] = sum(values) / len(values)
    return result


def _yes_price(market: dict[str, Any]) -> float | None:
    prices = market.get("outcomePrices")
    if isinstance(prices, list) and prices:
        try:
            return max(min(float(prices[0]), 1.0), 0.0)
        except (TypeError, ValueError):
            pass
    tokens = market.get("tokens")
    if isinstance(tokens, list) and tokens:
        for token in tokens:
            if str(token.get("outcome", "")).lower() in {"yes", "up", "true"}:
                try:
                    return max(min(float(token.get("price", 0.5)), 1.0), 0.0)
                except (TypeError, ValueError):
                    break
    return None


def symbol_to_market_key(symbol: str) -> str:
    base = symbol.split("/")[0].lower()
    if base in _SYMBOL_KEYWORDS:
        return base
    return re.sub(r"[^a-z0-9]", "", base) or "default"


async def fetch_polymarket_probs(
    symbol: str,
    *,
    limit: int = 40,
    client: httpx.AsyncClient | None = None,
) -> dict[str, float]:
    params = {"active": "true", "closed": "false", "limit": limit}
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0)
    try:
        resp = await client.get(GAMMA_API, params=params)
        resp.raise_for_status()
        data = resp.json()
        markets = data if isinstance(data, list) else data.get("data", data)
        if not isinstance(markets, list):
            return {}
        probs = parse_gamma_markets(markets)
        key = symbol_to_market_key(symbol)
        if key in probs:
            probs["default"] = probs[key]
        return probs
    finally:
        if owns_client:
            await client.aclose()


Fetcher = Callable[[str], dict[str, float] | Awaitable[dict[str, float]]]


@dataclass
class PredictionMarketIntelligence:
    """Data-enrichment layer enricher — writes prediction_markets into snapshot metadata."""

    fetcher: Fetcher | None = None

    async def enrich(self, snapshot: MarketSnapshot) -> dict[str, float]:
        fetcher = self.fetcher or fetch_polymarket_probs
        try:
            result = fetcher(snapshot.symbol)
            if hasattr(result, "__await__"):
                probs = await result
            else:
                probs = result
        except Exception as exc:  # noqa: BLE001
            snapshot.metadata["prediction_market_error"] = str(exc)
            probs = {}

        if probs:
            snapshot.metadata["prediction_markets"] = probs
            snapshot.metadata["prediction_market_source"] = "polymarket_gamma"
        return probs
