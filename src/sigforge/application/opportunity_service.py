"""P0-C Step C: offline research candidate selection assembly (read-only).

Loads the universe contract / markets cache / ticker cache / factor panel
from a data dir and produces a ``CandidateSelection`` via the pure selector.
Venue-agnostic: ``exchange``/``market_type`` come from provenance inputs
(research = binance spot, ``CURRENT_UNIVERSE_VERSION`` by default; production
futures = a later stage). Panel symbols outside the contract are excluded, so
the recorded universe provenance matches the candidates.
"""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_factor.opportunity import (
    REASON_EXCLUDED_UNIVERSE,
    CandidateSelection,
    UniverseProvenance,
    select_candidates,
    universe_fresh,
)
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.universe import CURRENT_UNIVERSE_VERSION


def candidate_selection_enabled(settings, profile_name: str | None = None) -> bool:
    """True when the resolved analysis profile enables universe->candidate."""
    from sigforge.layer2_factor.profiles import resolve_profile

    return bool(resolve_profile(settings, profile_name).universe_to_candidate_v0)


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_universe_contract(path: str | Path) -> dict:
    return _read_json(Path(path))


def load_markets_cache(path: str | Path) -> dict:
    return _read_json(Path(path))


def load_ticker_volumes(path: str | Path) -> dict[str, float]:
    data = _read_json(Path(path))
    raw = data.get("volumes") or {}
    out: dict[str, float] = {}
    for symbol, volume in raw.items():
        try:
            out[str(symbol)] = float(volume)
        except (TypeError, ValueError):
            continue
    return out


def run_candidate_selection(
    settings,
    data_dir: str | Path,
    *,
    profile_name: str = "universe_momentum",
    top_k: int | None = None,
    panel_db: str | Path | None = None,
    universe_contract: str | Path | None = None,
    exchange: str = "binance",
    timeframe: str = "4h",
    min_volume_usdt: float | None = None,
    refresh_hours: float | None = None,
    market_type: str | None = None,
) -> CandidateSelection:
    """Offline research selection: contract + caches + panel -> CandidateSelection.

    Ranking weights = profile weights intersected with panel factors; when the
    intersection is empty (e.g. phase13 panel vs universe_momentum profile),
    equal weights over the panel's own factors are used so the ranking is
    meaningful (documented in ``filters_applied``).
    """
    from sigforge.layer2_factor.profiles import resolve_profile

    data_dir = Path(data_dir)
    profile = resolve_profile(settings, profile_name)
    top = top_k or int(getattr(profile, "top_k", 15) or 15)

    panel_db = Path(panel_db) if panel_db else data_dir / "factor_panel_phase13.db"
    store = FactorPanelStore(panel_db)
    ts, panel = store.load_latest_panel(exchange=exchange)
    if ts is None or not panel:
        return CandidateSelection(
            profile=profile_name,
            ts="",
            timeframe=timeframe,
            universe_provenance=UniverseProvenance(
                exchange=exchange, market_type="spot"
            ),
            candidates=[],
            message="no factor panel data (fail-closed)",
        )

    contract = load_universe_contract(
        universe_contract
        or data_dir / "universe" / f"{CURRENT_UNIVERSE_VERSION}.json"
    )
    # A panel built for an older contract (the phase13 panel is v1 and holds
    # MATIC/USDT) must not yield candidates outside the recorded universe.
    contract_symbols = {str(s) for s in contract.get("symbols") or []}
    universe_rejected = []
    if contract_symbols:
        universe_rejected = [
            {
                "symbol": symbol,
                "reason": REASON_EXCLUDED_UNIVERSE,
                "detail": "symbol not in universe contract",
            }
            for symbol in sorted(set(panel) - contract_symbols)
        ]
        panel = {s: f for s, f in panel.items() if s in contract_symbols}

    panel_factor_ids = sorted({fid for fac in panel.values() for fid in fac})
    profile_weights = dict(getattr(profile, "factor_weights", {}) or {})
    weights = {k: v for k, v in profile_weights.items() if k in panel_factor_ids}
    rank_source = "profile_weights_intersection"
    if not weights:
        weights = {fid: 1.0 for fid in panel_factor_ids}
        rank_source = "panel_factor_equal_weight_fallback"
    expected_factor_ids = list(weights.keys())

    markets = (
        load_markets_cache(data_dir / "universe" / "markets_cache.json")
    )
    volumes = load_ticker_volumes(data_dir / "universe" / "ticker_cache.json")

    universe_version = str(
        contract.get("universe_version")
        or contract.get("version")
        or (Path(universe_contract).stem if universe_contract else CURRENT_UNIVERSE_VERSION)
    )
    resolved_market_type = market_type or (
        "spot"
        if universe_version.startswith("binance_spot")
        else str(getattr(settings.universe, "market_type", "spot"))
    )
    cached_at = markets.get("cached_at")
    fresh = universe_fresh(
        cached_at, refresh_hours or float(getattr(settings.universe, "refresh_hours", 6))
    )
    provenance = UniverseProvenance(
        universe_version=universe_version,
        fingerprint=str(contract.get("fingerprint", "")),
        exchange=exchange,
        market_type=resolved_market_type,
        quote=str(getattr(settings.universe, "quote", "USDT")),
        cached_at=cached_at,
        symbols_scanned=len(panel),
        filters_applied=[
            *(["universe_contract_symbols"] if contract_symbols else []),
            "min_volume_24h_usdt",
            "min_listing_days",
            "exclude_symbols",
            "exclude_leverage_tokens",
            "max_symbols",
            f"top_k={top}",
            f"rank_source={rank_source}",
        ],
        fresh=fresh,
    )

    ranked = rank_panel(
        panel,
        weights=weights,
        profile=profile_name,
        ts=ts,
        timeframe=timeframe,
    )
    selection = select_candidates(
        panel,
        ranked,
        universe_provenance=provenance,
        expected_factor_ids=expected_factor_ids,
        top_k=top,
        liquidity_volumes=volumes,
        min_volume_usdt=min_volume_usdt,
    )
    if universe_rejected:
        selection = selection.model_copy(
            update={"rejected": universe_rejected + selection.rejected}
        )
    return selection
