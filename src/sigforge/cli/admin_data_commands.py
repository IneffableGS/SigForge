"""SigForge admin ? external data sync admin commands (news / ETF / Santiment) (D021 behavior-neutral split)."""

from __future__ import annotations

import asyncio
import json

from sigforge.cli.helpers import console_safe


def analysis_app(*args, **kwargs):
    """Delegate to ``sigforge.cli.admin.analysis_app`` at call time (D021)."""
    from sigforge.cli import admin as _admin

    return _admin.analysis_app(*args, **kwargs)


async def cmd_news_digest(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin, format_news_digest_text

    app = analysis_app()
    symbol = args.symbol or "BTC/USDT"
    settings = app.settings
    tf = settings.default_timeframe if settings else "1h"
    limit = settings.ohlcv_limit if settings else 100
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, timeframe=tf, ohlcv_limit=limit)
    )
    # Optional L1.5 enrich for metadata (no trade)
    try:
        from sigforge.intelligence.news_intelligence import NewsIntelligence

        llm_on = bool(settings and settings.forecast.news.llm_enabled) if settings else False
        await NewsIntelligence(llm_enabled=llm_on).enrich(snapshot)
    except Exception:
        pass
    plugin = NewsDigestPlugin()
    partial = await plugin.analyze(symbol, snapshot, list(snapshot.news or []))
    if args.json:
        print(
            json.dumps(
                {
                    "symbol": symbol,
                    "plugin_id": partial.plugin_id,
                    "sentiment_score": partial.sentiment_score,
                    "confidence": partial.confidence,
                    "market_summary": partial.market_summary,
                    "events": [
                        {"title": e.title, "impact": e.impact, "source": e.source}
                        for e in partial.key_events
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(console_safe(format_news_digest_text(symbol, partial)))
    return 0


def cmd_etf_sync_farside(args) -> int:
    """Scrape Farside ETF HTML tables into ``data/{etf_flow.dir}/*.json``."""
    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.sources.farside_etf import ASSET_URLS, sync_farside_all

    settings = load_sigforge_settings()
    data_dir = Path("data")
    etf_subdir = (settings.data_providers.etf_flow.dir or "etf_flow").strip() or "etf_flow"
    out_dir = data_dir / etf_subdir

    asset = getattr(args, "asset", "all") or "all"
    assets = list(ASSET_URLS.keys()) if asset == "all" else [asset.lower()]
    results = sync_farside_all(assets, out_dir=out_dir)

    payload = {
        "out_dir": str(out_dir),
        "requested": assets,
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"etf-sync-farside out_dir={out_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('asset')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1


def cmd_santiment_sync(args) -> int:
    """Pull Santiment metrics into ``data/{santiment.cache_dir}/{slug}/{metric}.json``."""
    import sys
    from pathlib import Path

    from sigforge.core.config.settings import load_provider_env_settings, load_sigforge_settings
    from sigforge.layer1_data.sources.santiment.sync import sync_santiment_all

    api_key = (load_provider_env_settings().santiment_api_key or "").strip()
    if not api_key:
        payload = {
            "error": "SANTIMENT_API_KEY missing",
            "ok": [],
            "fail": {},
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("santiment-sync: SANTIMENT_API_KEY missing", file=sys.stderr)
        return 1

    settings = load_sigforge_settings()
    san = settings.data_providers.santiment
    cache_name = (san.cache_dir or "santiment").strip() or "santiment"
    cache_dir = Path("data") / cache_name

    slug = getattr(args, "slug", None)
    slugs = [str(slug).strip()] if slug else list(san.slugs)
    per_slug = getattr(san, "slug_metrics", None) or {}
    requested = {s: list(per_slug.get(s, san.metrics)) for s in slugs}

    # one call per distinct metric list (a single call without per-slug overrides)
    groups: dict[tuple[str, ...], list[str]] = {}
    for s, metrics in requested.items():
        groups.setdefault(tuple(metrics), []).append(s)

    async def _sync_each() -> dict:
        merged: dict = {"ok": [], "fail": {}}
        for metrics, group in groups.items():
            part = await sync_santiment_all(cache_dir=cache_dir, api_key=api_key, slugs=group, metrics=list(metrics))
            merged["ok"] += part.get("ok") or []
            merged["fail"].update(part.get("fail") or {})
        return merged

    results = asyncio.run(_sync_each())

    payload = {
        "cache_dir": str(cache_dir),
        "requested": {"slugs": slugs, "metrics": list(san.metrics), "metrics_by_slug": requested},
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"santiment-sync cache_dir={cache_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('slug')}/{row.get('metric')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1
