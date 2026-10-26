from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from sigforge.application.universe_helpers import universe_service_for
from sigforge.core.config.settings import AnalysisProfileSettings, SigForgeSettings
from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar, SnapshotQuery
from sigforge.layer2_factor.daily import load_onchain_daily_cache, run_daily_batch
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.registry import (
    apply_volume_rank_cs,
    compute_derivatives,
    realized_forward_returns,
    compute_technical,
    factor_ids_for_sets,
)
from sigforge.layer2_factor.orderbook import compute_orderbook
from sigforge.layer2_factor.volume_ping import compute_volume_ping, volume_ping_factors
from sigforge.layer2_graph.features import GRAPH_FACTOR_IDS, apply_graph_factors_to_panel
from sigforge.layer2_factor.schema import FactorRankResult, ScanResult
from sigforge.layer2_factor.store import FactorPanelStore

if TYPE_CHECKING:
    from collections.abc import Callable
    from sigforge.application.factory import SigForgeApp

logger = logging.getLogger(__name__)

ComputeTier = Literal["fast", "daily", "all"]


class FactorEngine:
    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        settings = app.settings
        self._settings = settings
        db = settings.factor_lab.db_path
        path = app.data_dir / db if not str(db).startswith("/") else db
        self._store = FactorPanelStore(path)
        self._universe = universe_service_for(app)

    @property
    def store(self) -> FactorPanelStore:
        return self._store

    def _orderbook_store(self):
        """Lazy, profile-isolated orderbook timeseries store (Sprint 3A).

        Also lazy-starts the diffDepth feed when the active settings enable
        autostart (mirrors the liquidation-feed pattern; app builds stay
        network-free until orderbook factors are actually computed).
        """
        try:
            from pathlib import Path

            from sigforge.layer1_data.sources.orderbook.timeseries_store import (
                OrderbookTimeseriesStore,
            )
            from sigforge.layer1_data.sources.orderbook.wiring import (
                ensure_orderbook_feed_started,
            )

            data_dir = getattr(self._app, "data_dir", None) or Path("data")
            store = OrderbookTimeseriesStore(
                Path(data_dir) / "orderbook_timeseries.db"
            )
            settings = getattr(self._app, "settings", None)
            if settings is not None:
                ensure_orderbook_feed_started(store, settings)
            return store
        except Exception:  # noqa: BLE001 - factors must never break on feed issues
            return None

    def _trades_store(self):
        """Lazy, profile-isolated trades timeseries store (Sprint 3C)."""
        try:
            from pathlib import Path

            from sigforge.layer1_data.sources.trades.timeseries_store import (
                TradeTimeseriesStore,
            )
            from sigforge.layer1_data.sources.trades.wiring import (
                ensure_trades_feed_started,
            )

            data_dir = getattr(self._app, "data_dir", None) or Path("data")
            store = TradeTimeseriesStore(
                Path(data_dir) / "trades_timeseries.db"
            )
            settings = getattr(self._app, "settings", None)
            if settings is not None:
                ensure_trades_feed_started(store, settings)
            return store
        except Exception:  # noqa: BLE001 - factors must never break on feed issues
            return None

    def _bucket_ts(self) -> str:
        return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()

    async def compute_daily(
        self,
        symbols: list[str],
        *,
        timeframe: str | None = None,
        ts: str | None = None,
    ) -> tuple[str, dict[str, dict[str, float]]]:
        tf = timeframe or self._settings.factor_lab.default_timeframe
        bucket = ts or self._bucket_ts()
        panel = await run_daily_batch(
            self._app,
            self._store,
            symbols,
            ts=bucket,
            exchange=self._settings.universe.exchange,
            timeframe=tf,
            workers=self._settings.universe.compute_workers,
        )
        return bucket, panel

    async def compute(
        self,
        symbols: list[str],
        *,
        profile: AnalysisProfileSettings | str | None = None,
        timeframe: str | None = None,
        factor_sets: list[str] | None = None,
        tier: ComputeTier = "fast",
        ts: str | None = None,
    ) -> tuple[str, dict[str, dict[str, float]]]:
        if isinstance(profile, str) or profile is None:
            profile = resolve_profile(self._settings, profile)
        tf = timeframe or self._settings.factor_lab.default_timeframe
        sets = factor_sets or profile.factor_sets
        exchange = self._settings.universe.exchange
        bucket = ts or self._bucket_ts()

        panel: dict[str, dict[str, float]] = {}

        if tier in ("daily", "all"):
            _, daily_panel = await self.compute_daily(symbols, timeframe=tf, ts=bucket)
            panel.update(daily_panel)

        if tier in ("fast", "all"):
            fast_sets = [s for s in sets if s in ("technical", "derivatives", "graph")]
            fast_panel = await self._compute_fast(symbols, factor_sets=fast_sets, timeframe=tf, ts=bucket)
            for sym, fac in fast_panel.items():
                panel.setdefault(sym, {}).update(fac)

        if tier == "fast" and ("onchain" in sets or "news" in sets):
            panel = self._merge_daily_factors(panel, symbols, sets, ts=bucket, exchange=exchange)

        return bucket, panel

    async def _compute_fast(
        self,
        symbols: list[str],
        *,
        factor_sets: list[str],
        timeframe: str,
        ts: str,
    ) -> dict[str, dict[str, float]]:
        exchange = self._settings.universe.exchange
        bars_limit = self._settings.factor_lab.ohlcv_bars
        workers = self._settings.universe.compute_workers
        panel: dict[str, dict[str, float]] = {}
        volumes = self._universe.ticker_volumes()
        symbol_closes: dict[str, list[float]] = {}
        defi_by_symbol: dict[str, dict] = {}
        sem = asyncio.Semaphore(workers)
        wanted = set(factor_ids_for_sets(factor_sets))
        graph_cfg = self._settings.factor_lab.graph
        vp_cfg = self._settings.factor_lab.volume_ping
        need_volume_ping = (
            vp_cfg.enabled
            and "technical" in factor_sets
            and wanted.intersection({"volume_ping_1h", "net_vol_1h_pct"})
        )
        btc_price = 0.0
        if need_volume_ping:
            anchor = graph_cfg.anchor_symbol
            try:
                raw, _ = await self._app.hub.fetch_kind(
                    DataQuery(symbol=anchor, kind=DataKind.OHLCV, timeframe="1m", limit=2),
                )
                if raw:
                    btc_price = float(OHLCVBar(**raw[-1]).close)
            except Exception as exc:  # noqa: BLE001
                logger.warning("factor volume_ping btc price unavailable: %s", exc)
                need_volume_ping = False

        async def one(symbol: str) -> None:
            async with sem:
                try:
                    snap = await self._app.hub.get_snapshot(
                        SnapshotQuery(symbol=symbol, timeframe=timeframe, ohlcv_limit=bars_limit),
                        publish=False,
                        require_min_bars=20,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("factor skip symbol=%s error=%s", symbol, exc)
                    return

                symbol_closes[symbol] = [b.close for b in snap.ohlcv]
                if snap.defi:
                    defi_by_symbol[symbol] = snap.defi

                factors: dict[str, float] = {}
                if "technical" in factor_sets:
                    factors.update(compute_technical(snap.ohlcv, timeframe=timeframe))
                    if need_volume_ping and btc_price > 0:
                        vol_24h = volumes.get(symbol, 0.0)
                        if vol_24h > 0:
                            try:
                                raw_1m, _ = await self._app.hub.fetch_kind(
                                    DataQuery(
                                        symbol=symbol,
                                        kind=DataKind.OHLCV,
                                        timeframe="1m",
                                        limit=vp_cfg.bars_1m + 1,
                                    ),
                                )
                                bars_1m = [OHLCVBar(**row) for row in raw_1m] if raw_1m else []
                                if bars_1m:
                                    metrics = compute_volume_ping(
                                        bars_1m,
                                        vol_24h_quote=vol_24h,
                                        btc_price=btc_price,
                                        settings=vp_cfg,
                                    )
                                    factors.update(volume_ping_factors(metrics))
                            except Exception as exc:  # noqa: BLE001
                                logger.debug("factor volume_ping skip %s: %s", symbol, exc)
                if "derivatives" in factor_sets:
                    factors.update(compute_derivatives(snap))
                if "orderbook" in factor_sets and snap.orderbook is not None:
                    factors.update(compute_orderbook(snap.orderbook))
                if "orderbook" in factor_sets:
                    try:
                        from sigforge.layer2_factor.orderbook_timeseries import (
                            compute_orderbook_timeseries,
                        )

                        ob_store = self._orderbook_store()
                        if ob_store is not None:
                            factors.update(
                                compute_orderbook_timeseries(
                                    ob_store,
                                    symbol,
                                    window_sec=(
                                        self._settings.data_providers.orderbook_feed.window_sec
                                    ),
                                )
                            )
                    except Exception:  # noqa: BLE001 - never break the panel
                        logger.debug(
                            "orderbook timeseries factors unavailable", exc_info=True
                        )
                if "orderbook" in factor_sets:
                    try:
                        from sigforge.layer2_factor.trades import compute_cvd_slope

                        trades_store = self._trades_store()
                        if trades_store is not None:
                            factors.update(
                                compute_cvd_slope(
                                    trades_store,
                                    symbol,
                                    window_sec=(
                                        self._settings.data_providers.trades_feed.window_sec
                                    ),
                                )
                            )
                    except Exception:  # noqa: BLE001 - never break the panel
                        logger.debug(
                            "cvd slope factor unavailable", exc_info=True
                        )
                factors = {k: v for k, v in factors.items() if k in wanted}
                if factors:
                    panel[symbol] = factors
                    self._store.upsert_factors(
                        ts=ts,
                        exchange=exchange,
                        symbol=symbol,
                        factors=factors,
                        tier="fast",
                    )
                    # forward_returns(b) must be the (b, b+h] return. At bucket ts only
                    # the returns that started at ts - h are realized, so store those on
                    # their start bucket; ts's own forward return does not exist yet.
                    try:
                        as_of = datetime.fromisoformat(ts)
                    except ValueError:
                        as_of = None
                    if as_of is not None:
                        realized = realized_forward_returns(
                            snap.ohlcv,
                            timeframe=timeframe,
                            as_of=as_of,
                            horizons=self._settings.factor_lab.forward_horizons,
                        )
                        for horizon, (start, value) in realized.items():
                            self._store.upsert_forward_returns(
                                ts=start.isoformat(),
                                exchange=exchange,
                                symbol=symbol,
                                returns={horizon: value},
                            )

        await asyncio.gather(*(one(sym) for sym in symbols))

        if "graph" in factor_sets and graph_cfg.enabled and len(symbol_closes) >= graph_cfg.min_symbols:
            apply_graph_factors_to_panel(
                panel,
                symbol_closes,
                anchor_symbol=graph_cfg.anchor_symbol,
                lookback=graph_cfg.lookback_bars,
                lead_lag_max=graph_cfg.lead_lag_max,
                defi_by_symbol=defi_by_symbol,
            )
            for sym, fac in panel.items():
                graph_feats = {k: v for k, v in fac.items() if k in GRAPH_FACTOR_IDS}
                if graph_feats:
                    self._store.upsert_factors(
                        ts=ts,
                        exchange=exchange,
                        symbol=sym,
                        factors=graph_feats,
                        tier="fast",
                    )

        if "technical" in factor_sets:
            apply_volume_rank_cs(panel, volumes)
            for sym, fac in panel.items():
                if "volume_rank_cs" in fac:
                    self._store.upsert_factors(
                        ts=ts,
                        exchange=exchange,
                        symbol=sym,
                        factors={"volume_rank_cs": fac["volume_rank_cs"]},
                        tier="fast",
                    )
        return panel

    def _merge_daily_factors(
        self,
        panel: dict[str, dict[str, float]],
        symbols: list[str],
        sets: list[str],
        *,
        ts: str,
        exchange: str,
    ) -> dict[str, dict[str, float]]:
        stored = self._store.load_panel(ts=ts, exchange=exchange)
        daily_ids = set(factor_ids_for_sets([s for s in sets if s in ("onchain", "news")]))
        onchain_cache = load_onchain_daily_cache(self._app)

        for symbol in symbols:
            merged = dict(panel.get(symbol, {}))
            for fid, val in stored.get(symbol, {}).items():
                if fid in daily_ids:
                    merged[fid] = val
            if not merged and symbol in onchain_cache:
                merged.update(onchain_cache[symbol])
            if merged:
                panel[symbol] = merged
        return panel

    def rank(
        self,
        panel: dict[str, dict[str, float]],
        *,
        profile_name: str | None = None,
        profile: AnalysisProfileSettings | None = None,
        ts: str,
        timeframe: str,
        top: int | None = None,
    ) -> FactorRankResult:
        prof = profile or resolve_profile(self._settings, profile_name)
        name = profile_name or self._profile_name(prof)
        return rank_panel(
            panel,
            weights=prof.factor_weights,
            profile=name,
            ts=ts,
            timeframe=timeframe,
            top=top,
        )

    def _profile_name(self, profile: AnalysisProfileSettings) -> str:
        for name, p in self._settings.analysis.profiles.items():
            if p == profile:
                return name
        return self._settings.analysis.default_profile

    async def scan(
        self,
        *,
        profile: str | None = None,
        timeframe: str | None = None,
        dry_run: bool = False,
        top: int | None = None,
        with_daily: bool = True,
        sync_whitelist: bool = False,
        apply_ft_config: bool = False,
        whitelist_sync: Callable | None = None,  # C1.0b: 依赖注入替代 L5 直连
    ) -> ScanResult:
        if sync_whitelist and whitelist_sync is None:
            raise RuntimeError(
                "scan(sync_whitelist=True) requires whitelist_sync provider "
                "(inject via application.whitelist_sync.get_whitelist_syncer)"
            )
        prof = resolve_profile(self._settings, profile)
        prof_name = profile or self._settings.analysis.default_profile
        tf = timeframe or self._settings.factor_lab.default_timeframe
        symbols = self._resolve_symbols(prof)
        tier: ComputeTier = "all" if with_daily and any(
            s in prof.factor_sets for s in ("onchain", "news")
        ) else "fast"
        ts, panel = await self.compute(symbols, profile=prof, timeframe=tf, tier=tier)
        ranked = self.rank(
            panel,
            profile_name=prof_name,
            profile=prof,
            ts=ts,
            timeframe=tf,
            top=top or prof.top_k,
        )
        deep: list[str] = []
        if not dry_run and prof.deep_analysis == "top_k":
            from sigforge.application.factory import AnalyzeService

            service = AnalyzeService(self._app)
            for row in ranked.rows[: prof.top_k]:
                try:
                    await service.analyze(row.symbol, timeframe=tf, profile=prof_name)
                    deep.append(row.symbol)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("scan deep analyze skip %s: %s", row.symbol, exc)
        if sync_whitelist:
            snapshot = whitelist_sync["sync_whitelist_from_rows"](
                self._app,
                ranked.rows,
                profile=prof_name,
                timeframe=tf,
                max_positions=top or prof.top_k,
            )
            if apply_ft_config:
                whitelist_sync["sync_freqtrade_config_pairs"](self._app, snapshot)
        return ScanResult(
            profile=prof_name,
            ts=ts,
            timeframe=tf,
            symbols_scanned=len(panel),
            ranked=ranked.rows,
            deep_analyzed=deep,
        )

    def _resolve_symbols(self, profile: AnalysisProfileSettings) -> list[str]:
        if profile.mode == "single" and self._settings.universe.symbol:
            return [self._settings.universe.symbol]
        if profile.mode == "watchlist":
            return self._universe.resolve_symbols()
        return self._universe.load_filtered_symbols()
