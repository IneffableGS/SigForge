"""Wave N P1 - Production Alpha Provider.

Reads the latest factor panel from the profile ``FactorPanelStore`` and
produces ``ProductionAlphaSignal`` objects (fail-closed: no data -> ``[]``).
Reuses the A1/A2 producer semantics; read-only (the ``alpha-produce`` CLI
remains the governance recording path). Never derives ``expected_edge_bps``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable


def _profile_config_fingerprint(factor_sets: list[str]) -> str:
    raw = json.dumps(
        {"factor_sets": sorted(factor_sets)},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def produce_from_panel_store(
    factor_store: Any,
    *,
    symbol: str,
    horizon: int,
    config_fingerprint: str,
    hypothesis_id: str = "ob_alpha_v1",
    model_id: str = "",
    exchange: str = "binance_futures",
) -> list[Any]:
    """Produce governed signals from the latest real factor panel (read-only)."""
    from sigforge.layer7_evolution.alpha.signal_production import (
        produce_alpha_signal,
    )

    ts, panel = factor_store.load_latest_panel(exchange=exchange)
    if ts is None:
        return []
    factors = panel.get(symbol)
    if not factors:
        return []
    signal, _reasons = produce_alpha_signal(
        factors,
        symbol=symbol,
        horizon=horizon,
        config_fingerprint=config_fingerprint,
        hypothesis_id=hypothesis_id,
        model_id=model_id,
        data_provenance={
            "exchange": exchange,
            "as_of_ts": ts,
            "factor_ids": sorted(factors),
            "store": str(getattr(factor_store, "path", "")),
            "source": "production_provider",
        },
    )
    if signal is None:
        return []
    return [signal]


class ProductionAlphaProvider:
    """Callable production provider over a profile factor store (read-only)."""

    def __init__(
        self,
        *,
        factor_store: Any,
        config_fingerprint: str,
        hypothesis_id: str = "ob_alpha_v1",
        model_id: str = "",
        exchange: str = "binance_futures",
    ) -> None:
        self._factor_store = factor_store
        self._config_fingerprint = config_fingerprint
        self._hypothesis_id = hypothesis_id
        self._model_id = model_id
        self._exchange = exchange

    def __call__(
        self,
        symbol: str,
        horizon: int,
        _regime: str,
    ) -> list[Any]:
        return produce_from_panel_store(
            self._factor_store,
            symbol=symbol,
            horizon=horizon,
            config_fingerprint=self._config_fingerprint,
            hypothesis_id=self._hypothesis_id,
            model_id=self._model_id,
            exchange=self._exchange,
        )


def build_production_alpha_provider(
    app: Any,
    *,
    profile: str | None = None,
) -> Callable[[str, int, str], list[Any]] | None:
    """Build a provider from the app's profile factor store, or None."""
    data_dir = Path(getattr(app, "data_dir", "data"))
    store_path = data_dir / "factor_panel.db"
    if not store_path.exists():
        return None
    from sigforge.layer2_factor.store import FactorPanelStore

    factor_sets: list[str] = []
    settings = getattr(app, "settings", None)
    if settings is not None:
        try:
            from sigforge.layer2_factor.profiles import resolve_profile

            factor_sets = list(resolve_profile(settings, profile).factor_sets)
        except Exception:  # noqa: BLE001 - safe default
            factor_sets = []
    return ProductionAlphaProvider(
        factor_store=FactorPanelStore(store_path),
        config_fingerprint=_profile_config_fingerprint(factor_sets),
    )
