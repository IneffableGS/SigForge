from __future__ import annotations

import json
from datetime import date

import pytest

from sigforge.layer1_data.sources.santiment.sync import sync_santiment_metric


@pytest.mark.asyncio
async def test_sync_metric_writes_cache(tmp_path, monkeypatch):
    async def fake_get_metric(metric, slug, **kwargs):
        return [{"datetime": "2026-06-13T00:00:00Z", "value": 42.0}]

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.santiment.sync.fetch_metric_timeseries",
        fake_get_metric,
    )
    path = await sync_santiment_metric(
        slug="bitcoin",
        metric="exchange_inflow",
        cache_dir=tmp_path,
        api_key="test",
        today=date(2026, 7, 13),
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["value"] == 42.0
    assert data["lag_days"] == 30
    assert data["as_of"].startswith("2026-06-13")


@pytest.mark.asyncio
async def test_sync_failure_keeps_last_good(tmp_path, monkeypatch):
    good = {
        "metric": "exchange_inflow",
        "slug": "bitcoin",
        "value": 1.0,
        "as_of": "2026-01-01T00:00:00Z",
        "lag_days": 0,
        "source": "santiment",
    }
    dest = tmp_path / "bitcoin" / "exchange_inflow.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(good), encoding="utf-8")

    async def boom(metric, slug, **kwargs):
        raise RuntimeError("network")

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.santiment.sync.fetch_metric_timeseries",
        boom,
    )
    with pytest.raises(RuntimeError):
        await sync_santiment_metric(
            slug="bitcoin",
            metric="exchange_inflow",
            cache_dir=tmp_path,
            api_key="test",
            today=date(2026, 7, 13),
        )
    assert json.loads(dest.read_text(encoding="utf-8"))["value"] == 1.0
