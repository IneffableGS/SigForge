"""B3: layered MAINNET venue readiness (fail-closed, bounded retry).

Three consecutive full rounds must pass before live trading may start, and
each round covers three distinct layers:

  1. public exchangeInfo (LOT_SIZE / MIN_NOTIONAL filters loadable);
  2. authenticated account (read-only balance);
  3. position-mode + read-only position risk (per configured symbol).

Only transient venue errors (ExchangeNotAvailable / network) are retried
with a bounded round budget; any hard failure raises immediately. A
successful run also records the venue position mode onto the adapter
(``hedge_mode``) so Hedge-mode order construction is correct.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("sigforge.application.venue_readiness")


class VenueReadinessError(RuntimeError):
    """Venue readiness could not be established (fail-closed)."""


@dataclass(frozen=True)
class VenueReadinessProbe:
    layer: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"layer": self.layer, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class VenueReadinessReport:
    ready: bool
    rounds: int
    probes: tuple[VenueReadinessProbe, ...]
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ready": self.ready,
            "rounds": self.rounds,
            "probes": [p.to_dict() for p in self.probes],
            "detail": self.detail,
        }


def _is_transient(exc: BaseException) -> bool:
    from ccxt.base.errors import ExchangeNotAvailable, NetworkError
    from requests.exceptions import ConnectionError as RequestsConnectionError
    from requests.exceptions import Timeout as RequestsTimeout

    return isinstance(
        exc,
        (
            ExchangeNotAvailable,
            NetworkError,
            RequestsConnectionError,
            RequestsTimeout,
            TimeoutError,
        ),
    )


def run_venue_readiness(
    exchange: Any,
    symbols: list[str],
    *,
    required_rounds: int = 3,
    budget: int = 4,
) -> VenueReadinessReport:
    """Probe all layers for ``required_rounds`` consecutive successful rounds.

    Transient venue errors are retried within a bounded ``budget``; any
    non-transient failure raises immediately. Readiness requires an unbroken
    streak of ``required_rounds`` full successes.
    """

    # ccxt's market()/create_order() require markets to be loaded explicitly.
    # The execution exchange is constructed before this gate, so load markets
    # here so market_filters() and later order construction work on the same
    # client instance. Never submits or mutates trading state.
    raw = getattr(exchange, "raw", None)
    if raw is not None:
        raw.load_markets()

    last_probes: tuple[VenueReadinessProbe, ...] = ()
    consecutive = 0
    for rnd in range(1, budget + 1):
        probes: list[VenueReadinessProbe] = []
        current_layer = "public_exchange_info"
        try:
            for symbol in symbols:
                current_layer = "public_exchange_info"
                filters = exchange.market_filters(symbol)
                probes.append(
                    VenueReadinessProbe(
                        "public_exchange_info",
                        True,
                        f"{symbol} filters={filters}",
                    )
                )
            current_layer = "authenticated_account"
            balance = exchange.fetch_balance_usdt()
            probes.append(
                VenueReadinessProbe(
                    "authenticated_account", True, f"balance_usdt={balance}"
                )
            )
            current_layer = "position_mode"
            hedge = bool(exchange.fetch_position_mode())
            probes.append(
                VenueReadinessProbe(
                    "position_mode", True, f"dualSidePosition={hedge}"
                )
            )
            for symbol in symbols:
                current_layer = "position_risk"
                size = exchange.fetch_position_size(symbol)
                probes.append(
                    VenueReadinessProbe(
                        "position_risk", True, f"{symbol} signed_size={size}"
                    )
                )
        except Exception as exc:  # noqa: BLE001 - fail-closed on any layer error
            probes.append(
                VenueReadinessProbe(
                    current_layer, False, f"{type(exc).__name__}: {exc}"
                )
            )
            if not _is_transient(exc):
                raise VenueReadinessError(
                    f"venue readiness hard failure: {exc}"
                ) from exc
            logger.warning(
                "venue readiness transient failure round=%s/%s: %s",
                rnd,
                budget,
                exc,
            )
            consecutive = 0
            last_probes = tuple(probes)
            continue

        consecutive += 1
        if consecutive >= required_rounds:
            exchange.hedge_mode = hedge
            return VenueReadinessReport(
                ready=True,
                rounds=rnd,
                probes=tuple(probes),
                detail="venue readiness PASS (public + account + position-mode)",
            )
        last_probes = tuple(probes)

    return VenueReadinessReport(
        ready=False,
        rounds=budget,
        probes=last_probes,
        detail=(
            f"venue readiness FAILED: no {required_rounds}-consecutive "
            f"successes within {budget} rounds"
        ),
    )
