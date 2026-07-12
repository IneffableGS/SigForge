from __future__ import annotations

import time

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinalyze.client import CoinalyzeClient, parse_float
from sigforge.layer1_data.sources.coinalyze.symbols import coinalyze_binance_symbol
from sigforge.layer1_data.sources.liquidation.schema import build_liquidation_payload


def _sum_liquidation_history(rows: list[dict]) -> tuple[float | None, float | None]:
    long_total = 0.0
    short_total = 0.0
    saw = False
    for row in rows:
        if not isinstance(row, dict):
            continue
        long_liq = parse_float(row.get("l"))
        short_liq = parse_float(row.get("s"))
        if long_liq is not None:
            long_total += long_liq
            saw = True
        if short_liq is not None:
            short_total += short_liq
            saw = True
    if not saw:
        return None, None
    return long_total, short_total


class CoinalyzeDerivativesSource:
    """Coinalyze free API — per-symbol liquidation history (Binance futures)."""

    source_id = "coinalyze_derivatives"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, api_key: str = "", *, exchange_code: str = "A") -> None:
        self._client = CoinalyzeClient(api_key)
        self._exchange_code = exchange_code

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {
                "status": "fetch_failed",
                "reason": "missing_api_key",
                "source": self.source_id,
            }

        symbol = coinalyze_binance_symbol(query.symbol, exchange_code=self._exchange_code)
        now = int(time.time())
        start = now - 86_400
        errors: list[str] = []

        long_liq: float | None = None
        short_liq: float | None = None
        try:
            payload = await self._client.get(
                "/liquidation-history",
                {
                    "symbols": symbol,
                    "interval": "1hour",
                    "from": start,
                    "to": now,
                    "convert_to_usd": "true",
                },
            )
            if isinstance(payload, list) and payload:
                block = payload[0]
                history = block.get("history") if isinstance(block, dict) else None
                if isinstance(history, list):
                    long_liq, short_liq = _sum_liquidation_history(history)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"liquidation-history:{exc}")

        if long_liq is None and short_liq is None:
            return {
                "status": "fetch_failed",
                "source": self.source_id,
                "errors": errors or ["empty_liquidation_history"],
                "coinalyze_symbol": symbol,
            }

        status = "partial" if errors else "available"
        return build_liquidation_payload(
            source=self.source_id,
            long_usd=long_liq,
            short_usd=short_liq,
            status=status,
            errors=errors or None,
            extra={"coinalyze_symbol": symbol},
        )
