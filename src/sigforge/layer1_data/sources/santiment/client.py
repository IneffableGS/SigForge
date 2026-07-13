"""Santiment SanAPI GraphQL helpers (getMetric / timeseriesDataJson)."""

from __future__ import annotations

import json
from typing import Any

GRAPHQL_URL = "https://api.santiment.net/graphql"

GET_METRIC_TIMESERIES_QUERY = """
query($metric: String!, $slug: String!, $from: DateTime!, $to: DateTime!, $interval: interval!) {
  getMetric(metric: $metric) {
    timeseriesDataJson(slug: $slug, from: $from, to: $to, interval: $interval)
  }
}
""".strip()


def auth_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Apikey {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def build_get_metric_payload(
    *,
    metric: str,
    slug: str,
    from_dt: str,
    to_dt: str,
    interval: str = "1d",
) -> dict[str, Any]:
    return {
        "query": GET_METRIC_TIMESERIES_QUERY,
        "variables": {
            "metric": metric,
            "slug": slug,
            "from": from_dt,
            "to": to_dt,
            "interval": interval,
        },
    }


def parse_timeseries_data_json(raw: Any) -> list[dict[str, Any]]:
    """Normalize timeseriesDataJson (list or JSON string) to a list of points."""
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        raw = json.loads(text)
    if not isinstance(raw, list):
        raise ValueError(f"unexpected timeseriesDataJson type: {type(raw).__name__}")
    out: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict):
            out.append(item)
    return out


def extract_timeseries_from_response(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if errors := payload.get("errors"):
        raise ValueError(f"Santiment GraphQL errors: {errors}")
    data = payload.get("data") or {}
    get_metric = data.get("getMetric") or {}
    return parse_timeseries_data_json(get_metric.get("timeseriesDataJson"))


def last_timeseries_point(points: list[dict[str, Any]]) -> tuple[str, float]:
    """Return (as_of datetime string, value) from the last point. Raise if empty."""
    if not points:
        raise ValueError("Santiment timeseries empty")
    point = points[-1]
    as_of = point.get("datetime")
    if as_of is None:
        raise ValueError("Santiment timeseries point missing datetime")
    value = point.get("value")
    if value is None:
        raise ValueError("Santiment timeseries point missing value")
    return str(as_of), float(value)
