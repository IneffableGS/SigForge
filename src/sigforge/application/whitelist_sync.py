from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING
from typing import Any

from sigforge.application.factor_engine import FactorEngine
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.layer5_execution.bridge.whitelist import (
    WhitelistSnapshot,
    sync_freqtrade_config_pairs,
    sync_whitelist_from_rows,
)

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


async def sync_whitelist_from_profile(
    app: SigForgeApp,
    *,
    profile: str | None = None,
    timeframe: str | None = None,
    top: int | None = None,
    with_daily: bool = True,
    apply_config: bool = False,
) -> WhitelistSnapshot:
    engine = FactorEngine(app)
    prof = resolve_profile(app.settings, profile)
    prof_name = profile or app.settings.analysis.default_profile
    tf = timeframe or app.settings.factor_lab.default_timeframe
    symbols = engine._resolve_symbols(prof)  # noqa: SLF001
    tier = "all" if with_daily and any(s in prof.factor_sets for s in ("onchain", "news")) else "fast"
    ts, panel = await engine.compute(symbols, profile=prof, timeframe=tf, tier=tier)
    ranked = engine.rank(
        panel,
        profile_name=prof_name,
        profile=prof,
        ts=ts,
        timeframe=tf,
        top=top or prof.top_k,
    )
    snapshot = sync_whitelist_from_rows(
        app,
        ranked.rows,
        profile=prof_name,
        timeframe=tf,
        max_positions=top,
    )
    if apply_config:
        sync_freqtrade_config_pairs(app, snapshot)
    return snapshot


def get_whitelist_syncer() -> dict[str, Callable[..., Any]]:
    """C1.0b: application-seam provider for engine.scan whitelist injection."""
    return {
        "sync_whitelist_from_rows": sync_whitelist_from_rows,
        "sync_freqtrade_config_pairs": sync_freqtrade_config_pairs,
    }
