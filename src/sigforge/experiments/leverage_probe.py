"""Read-only Binance leverage-tier evidence for Experiment 0 (SOLUSDT, 5x).

Uses only the existing adapter + its exposed ccxt client (``adapter.raw``).
Never calls set_leverage and never mutates anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from sigforge.experiments.contracts import canonical_fingerprint

Verdict = Literal["PASS", "FAIL", "UNKNOWN", "BLOCKED"]


@dataclass(frozen=True)
class LeverageEvidence:
    symbol: str
    market_symbol: str
    exchange: str
    market_type: str
    account_context: str
    target_leverage: int
    notional_cap_usdt: float
    probe_source: str
    verdict: Verdict
    detail: str
    tiers: tuple[dict[str, str], ...]
    probe_timestamp: str = ""
    fingerprint: str = ""


def _canonical_tier(tier: dict[str, Any]) -> dict[str, str]:
    return {
        "maxLeverage": str(tier.get("maxLeverage")),
        "notionalCap": str(tier.get("notionalCap")),
    }


def _parse_tiers(raw: Any) -> list[dict[str, Any]] | None:
    if not isinstance(raw, list):
        return None
    tiers: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        try:
            float(item.get("maxLeverage"))
            cap = item.get("notionalCap")
            if cap is not None:
                float(cap)
        except (TypeError, ValueError):
            return None
        tiers.append(item)
    return tiers


def probe_leverage_feasibility(
    exchange: Any,
    *,
    symbol: str = "SOLUSDT",
    target_leverage: int = 5,
    notional_cap_usdt: float = 50.0,
) -> LeverageEvidence:
    """Probe leverage tiers via the existing adapter/ccxt client (read-only)."""
    now = datetime.now(timezone.utc)
    detail = ""
    verdict: Verdict = "UNKNOWN"
    tiers: tuple[dict[str, str], ...] = ()

    try:
        filters = exchange.market_filters(symbol)
        market_symbol = str(filters.get("market_symbol") or "")
    except Exception as exc:  # noqa: BLE001
        market_symbol = ""
        detail = f"market filters failed: {type(exc).__name__}"
    if not market_symbol:
        verdict = "UNKNOWN"
        detail = detail or "market_symbol resolution failed"
        return _evidence(now, symbol, "", verdict, detail, tiers, target_leverage, notional_cap_usdt)

    raw = getattr(exchange, "raw", None)
    if raw is None:
        return _evidence(
            now,
            symbol,
            market_symbol,
            "BLOCKED",
            "adapter has no raw ccxt client",
            tiers,
            target_leverage,
            notional_cap_usdt,
        )
    fetch = getattr(raw, "fetch_leverage_tiers", None)
    if fetch is None:
        return _evidence(
            now,
            symbol,
            market_symbol,
            "UNKNOWN",
            "fetch_leverage_tiers unavailable",
            tiers,
            target_leverage,
            notional_cap_usdt,
        )
    # Resolve candidate ccxt identifiers from existing market metadata only.
    candidates = [market_symbol, symbol]
    if isinstance(getattr(raw, "markets", None), dict):
        for unified, market in raw.markets.items():
            if not isinstance(market, dict):
                continue
            if market.get("symbol") == market_symbol or market.get("id") == symbol:
                candidates.append(unified)
    result = None
    attempts: list[str] = []
    for candidate in dict.fromkeys(candidates):
        try:
            # ccxt fetch_leverage_tiers(symbols=None, params) expects a LIST of
            # unified symbols (verified against ccxt 4.5.59 binance source).
            result = fetch([candidate])
            attempts.append(f"{candidate}=ok")
            break
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"{candidate}={type(exc).__name__}")
    if result is None:
        return _evidence(
            now,
            symbol,
            market_symbol,
            "UNKNOWN",
            "all identifier candidates failed: " + "; ".join(attempts),
            tiers,
            target_leverage,
            notional_cap_usdt,
        )
    if isinstance(result, dict) and not isinstance(result, list):
        # ccxt 4.5.59 returns {unified_symbol: [tier, ...]}.
        result = result.get(market_symbol)
        if not isinstance(result, list):
            for value in result.values():
                if isinstance(value, list):
                    result = value
                    break
    parsed = _parse_tiers(result)
    if parsed is None:
        return _evidence(
            now,
            symbol,
            market_symbol,
            "UNKNOWN",
            "malformed tier response",
            tiers,
            target_leverage,
            notional_cap_usdt,
        )
    tiers = tuple(_canonical_tier(t) for t in parsed)
    eligible = [
        t
        for t in parsed
        if float(t["maxLeverage"]) >= target_leverage
        and (
            t.get("notionalCap") is None
            or float(t["notionalCap"]) >= notional_cap_usdt
        )
    ]
    if not parsed:
        verdict = "UNKNOWN"
        detail = "empty tier response"
    elif eligible:
        verdict = "PASS"
        detail = (
            f"tier supports >= {target_leverage}x with notional cap "
            f">= {notional_cap_usdt}"
        )
    else:
        verdict = "FAIL"
        detail = "no tier satisfies target leverage at notional cap"
    return _evidence(
        now,
        symbol,
        market_symbol,
        verdict,
        detail,
        tiers,
        target_leverage,
        notional_cap_usdt,
    )


def _evidence(
    now: datetime,
    symbol: str,
    market_symbol: str,
    verdict: Verdict,
    detail: str,
    tiers: tuple[dict[str, str], ...],
    target_leverage: int,
    notional_cap_usdt: float,
) -> LeverageEvidence:
    fingerprint = canonical_fingerprint(
        {
            "symbol": symbol,
            "market_symbol": market_symbol,
            "exchange": "binance",
            "market_type": "usds-m-futures",
            "target_leverage": target_leverage,
            "notional_cap_usdt": notional_cap_usdt,
            "probe_source": "adapter.raw.fetch_leverage_tiers",
            "verdict": verdict,
            "detail": detail,
            "tiers": tiers,
        }
    )
    return LeverageEvidence(
        symbol=symbol,
        market_symbol=market_symbol,
        exchange="binance",
        market_type="usds-m-futures",
        account_context="read-only",
        target_leverage=target_leverage,
        notional_cap_usdt=notional_cap_usdt,
        probe_source="adapter.raw.fetch_leverage_tiers",
        verdict=verdict,
        detail=detail,
        tiers=tiers,
        probe_timestamp=now.isoformat(),
        fingerprint=fingerprint,
    )
