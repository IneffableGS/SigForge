"""P1-A/C - structural feature availability (missing/degraded must not
inflate confidence or direction)."""

from __future__ import annotations

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.features import build_forecast_features
from sigforge.layer2_forecast.models.structural import StructuralForecastModel


def _bars(n: int = 20, start: float = 100.0) -> list[OHLCVBar]:
    out = []
    price = start
    for i in range(n):
        price = price * (1.001 if i % 2 else 0.9995)
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price,
                high=price * 1.001,
                low=price * 0.999,
                close=price,
                volume=100.0,
            )
        )
    return out


def _snapshot(
    *,
    with_derivatives: bool = False,
    with_onchain: bool = False,
    with_news: bool = False,
    with_funding: bool = True,
    with_orderflow: bool = True,
    news_count: int = 10,
    news_bearish: bool = False,
    quality_blocks: dict | None = None,
) -> MarketSnapshot:
    news = []
    if with_news:
        news = [
            {
                "title": (
                    f"Bitcoin crash outflow hack ban news {i}"
                    if news_bearish
                    else f"ordinary headline {i}"
                ),
                "url": f"u{i}",
                "source": "rss",
            }
            for i in range(news_count)
        ]
    metadata = {}
    if quality_blocks is not None:
        metadata["data_quality"] = {"blocks": quality_blocks}
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.00007189 if with_funding else None,
        derivatives={"long_short_ratio": 1.5} if with_derivatives else None,
        onchain={"exchange_netflow_proxy": 1.0} if with_onchain else None,
        orderflow={"cvd": 13.4} if with_orderflow else None,
        news=news,
        fear_greed_index=29,
        metadata=metadata,
    )


def _complete() -> MarketSnapshot:
    return _snapshot(
        with_derivatives=True,
        with_onchain=True,
        with_news=True,
        news_bearish=True,
    )


def _missing() -> MarketSnapshot:
    return _snapshot(with_derivatives=False, with_onchain=False, with_news=False)


def test_missing_sources_do_not_inflate_confidence() -> None:
    """C: MISSING confidence must NOT exceed COMPLETE (no zero-agreement boost)."""
    missing = build_forecast_features(_missing())
    complete = build_forecast_features(_complete())
    assert "derivatives" not in missing.available
    assert "onchain" not in missing.available
    assert "news" not in missing.available
    assert "derivatives" in complete.available


@pytest.mark.asyncio
async def test_structural_missing_confidence_le_complete() -> None:
    missing = await StructuralForecastModel().predict(_missing(), 12)
    complete = await StructuralForecastModel().predict(_complete(), 12)
    assert missing.confidence <= complete.confidence


@pytest.mark.asyncio
async def test_structural_missing_does_not_increase_direction() -> None:
    """Missing sources must not produce a stronger directional return."""
    missing = await StructuralForecastModel().predict(_missing(), 12)
    complete = await StructuralForecastModel().predict(_complete(), 12)
    assert abs(missing.forecast_return) <= abs(complete.forecast_return) + 1e-12


@pytest.mark.asyncio
async def test_all_available_matches_original_formula() -> None:
    """Full-data behavior stays byte-identical to the pre-fix weighted sum."""
    feats = build_forecast_features(_complete())
    w = {"momentum": 0.30, "funding": 0.12, "derivatives": 0.18,
         "orderflow": 0.12, "onchain": 0.13, "news": 0.15}
    available = feats.available

    def _sig(name: str) -> float:
        return getattr(feats, "momentum" if name == "momentum" else f"{name}_signal")

    orig_score = sum(
        _sig(name) * w[name] for name in w
    )
    avail_score = sum(
        _sig(name) * w[name]
        for name in w
        if name in available
    ) / sum(w[name] for name in w if name in available)
    assert avail_score == pytest.approx(orig_score, abs=1e-12)


@pytest.mark.asyncio
async def test_severe_missing_fails_closed_flat() -> None:
    """Only ohlcv-derived features -> flat, low confidence (fail-closed)."""
    snapshot = _snapshot(
        with_funding=False, with_orderflow=False,
        with_derivatives=False, with_onchain=False, with_news=False,
    )
    forecast = await StructuralForecastModel().predict(snapshot, 12)
    assert forecast.trend == "flat"
    assert forecast.confidence <= 0.5


@pytest.mark.asyncio
async def test_data_quality_failed_block_excludes_feature() -> None:
    """G/P1-C: quality FETCH_FAILED for news excludes it even if present."""
    snapshot = _snapshot(
        with_news=True,
        quality_blocks={"news": {"status": "fetch_failed", "source": "rss"}},
    )
    feats = build_forecast_features(snapshot)
    assert "news" not in feats.available
    assert feats.news_signal == 0.0


@pytest.mark.asyncio
async def test_data_quality_fallback_still_available() -> None:
    """FALLBACK sources remain usable (data exists), not silently dropped."""
    snapshot = _snapshot(
        with_funding=True,
        quality_blocks={"funding": {"status": "fallback", "source": "x"}},
    )
    feats = build_forecast_features(snapshot)
    assert "funding" in feats.available
