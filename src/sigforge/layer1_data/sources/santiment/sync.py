"""Santiment metric sync: GraphQL fetch → atomic disk cache (last-good on failure)."""

from __future__ import annotations

import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources.santiment.client import (
    GRAPHQL_URL,
    auth_headers,
    build_get_metric_payload,
    extract_timeseries_from_response,
    last_timeseries_point,
)
from sigforge.layer1_data.sources.santiment.lag import compute_lag_days

_DEFAULT_TIMEOUT = 30.0
_DEFAULT_LOOKBACK_DAYS = 90


def _parse_as_of_date(as_of: str) -> date:
    text = as_of.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return date.fromisoformat(text[:10])


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with open(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def build_santiment_payload(
    *,
    slug: str,
    metric: str,
    as_of: str,
    value: float,
    lag_days: int,
) -> dict[str, Any]:
    synced_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "metric": metric,
        "slug": slug,
        "value": float(value),
        "as_of": as_of,
        "lag_days": int(lag_days),
        "restricted": lag_days > 0,
        "synced_at": synced_at,
        "source": "santiment",
    }


async def fetch_metric_timeseries(
    metric: str,
    slug: str,
    *,
    api_key: str,
    from_dt: str | None = None,
    to_dt: str | None = None,
    interval: str = "1d",
    timeout: float = _DEFAULT_TIMEOUT,
    lookback_days: int = _DEFAULT_LOOKBACK_DAYS,
) -> list[dict[str, Any]]:
    """POST getMetric timeseriesDataJson; return list of {datetime, value} points."""
    now = datetime.now(timezone.utc)
    to_s = to_dt or now.strftime("%Y-%m-%dT%H:%M:%SZ")
    from_s = from_dt or (now - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = build_get_metric_payload(
        metric=metric,
        slug=slug,
        from_dt=from_s,
        to_dt=to_s,
        interval=interval,
    )
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=timeout) as client:
        resp = await client.post(GRAPHQL_URL, headers=auth_headers(api_key), json=body)
        resp.raise_for_status()
        payload = resp.json()
    points = extract_timeseries_from_response(payload)
    if not points:
        raise ValueError(f"Santiment timeseries empty for {slug}/{metric}")
    return points


async def sync_santiment_metric(
    slug: str,
    metric: str,
    *,
    cache_dir: Path | str,
    api_key: str,
    today: date | None = None,
) -> Path:
    """Fetch one metric and atomically write ``{cache_dir}/{slug}/{metric}.json``."""
    out_path = Path(cache_dir) / slug / f"{metric}.json"
    points = await fetch_metric_timeseries(metric, slug, api_key=api_key)
    as_of, value = last_timeseries_point(points)
    as_of_day = _parse_as_of_date(as_of)
    lag = compute_lag_days(as_of_day, today=today)
    payload = build_santiment_payload(
        slug=slug,
        metric=metric,
        as_of=as_of,
        value=value,
        lag_days=lag,
    )
    _atomic_write_json(out_path, payload)
    return out_path


async def sync_santiment_all(
    *,
    cache_dir: Path | str,
    api_key: str,
    slugs: list[str] | tuple[str, ...] | None = None,
    metrics: list[str] | tuple[str, ...] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Sync many slug×metric pairs; partial success allowed. Returns ok/fail summary."""
    slug_list = list(slugs) if slugs is not None else ["bitcoin", "ethereum", "solana"]
    metric_list = list(metrics) if metrics is not None else [
        "exchange_inflow",
        "exchange_outflow",
        "whale_transaction_volume_100k_usd_to_inf",
        "social_volume_total",
    ]
    results: dict[str, Any] = {"ok": [], "fail": {}}
    for slug in slug_list:
        for metric in metric_list:
            key = f"{slug}/{metric}"
            try:
                path = await sync_santiment_metric(
                    slug=slug,
                    metric=metric,
                    cache_dir=cache_dir,
                    api_key=api_key,
                    today=today,
                )
                results["ok"].append({"slug": slug, "metric": metric, "path": str(path)})
            except Exception as exc:  # noqa: BLE001 — CLI policy: continue on per-metric failure
                results["fail"][key] = f"{type(exc).__name__}: {exc}"  # timeouts have an empty str()
    return results
