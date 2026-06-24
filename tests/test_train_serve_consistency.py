"""Train/serve consistency for ml-direction extended features."""

from __future__ import annotations

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars(n: int = 30) -> list[OHLCVBar]:
    out = []
    price = 100.0
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        )
        price += 0.3
    return out


def test_build_ml_features_uses_aligned_metadata_not_scalar_flat():
    from sigforge.layer2_forecast.training.extended_features import EXTENDED_FEATURE_NAMES
    from sigforge.layer2_forecast.training.snapshot_features import build_ml_features

    bars = _bars(25)
    funding = [0.0001 + i * 0.00002 for i in range(len(bars))]
    oi = [1_000_000.0 + i * 5000 for i in range(len(bars))]
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        funding_rate=funding[-1],
        open_interest=oi[-1],
        metadata={
            "aligned_funding_rates": funding,
            "aligned_open_interest": oi,
        },
    )
    feats = build_ml_features(snap, EXTENDED_FEATURE_NAMES)
    assert feats["funding_rate"] == pytest.approx(funding[-1])
    assert feats["oi_change_5"] != 0.0
    assert snap.metadata.get("derivative_feature_mode") == "aligned_history"


def test_build_ml_features_scalar_fallback_marked():
    from sigforge.layer2_forecast.training.extended_features import EXTENDED_FEATURE_NAMES
    from sigforge.layer2_forecast.training.snapshot_features import build_ml_features

    bars = _bars(10)
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        funding_rate=0.0005,
        open_interest=2_000_000.0,
    )
    feats = build_ml_features(snap, EXTENDED_FEATURE_NAMES)
    assert feats["funding_rate"] == pytest.approx(0.0005)
    assert snap.metadata.get("derivative_feature_mode") == "scalar_fallback"


def test_attach_aligned_derivatives_slices_window():
    from sigforge.layer2_forecast.training.snapshot_features import attach_aligned_derivatives

    bars = _bars(20)
    funding = [0.0001 * (i + 1) for i in range(20)]
    oi = [1e6 + i * 1000 for i in range(20)]
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=bars[:15])
    attach_aligned_derivatives(snap, funding_rates=funding, open_interest=oi)
    assert len(snap.metadata["aligned_funding_rates"]) == 15
    assert snap.metadata["aligned_funding_rates"][-1] == pytest.approx(funding[14])


@pytest.mark.asyncio
async def test_ml_direction_uses_aligned_features(tmp_path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel
    from sigforge.layer2_forecast.training.snapshot_features import attach_aligned_derivatives, build_ml_features
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    bars = _bars(160)
    funding = [0.0001 + (i % 8) * 0.00003 for i in range(len(bars))]
    oi = [1_000_000.0 + i * 5000 for i in range(len(bars))]
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        "BTC/USDT",
        bars,
        TrainConfig(horizon=6, min_bars=30, min_train_samples=40, step=8, feature_set="extended"),
        artifact_dir=tmp_path,
        funding_rates=funding,
        open_interest=oi,
    )
    model = MLDirectionForecastModel(result.artifact_path)
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=bars, funding_rate=funding[-1])
    attach_aligned_derivatives(snap, funding_rates=funding, open_interest=oi)
    raw = await model.predict(snap, horizon=6)
    assert raw.details.get("derivative_feature_mode") == "aligned_history"


def test_train_and_serve_feature_vectors_match():
    from sigforge.layer2_forecast.training.dataset import build_training_rows
    from sigforge.layer2_forecast.training.extended_features import EXTENDED_FEATURE_NAMES
    from sigforge.layer2_forecast.training.snapshot_features import attach_aligned_derivatives, build_ml_features

    bars = _bars(50)
    funding = [0.0001 + i * 0.00001 for i in range(len(bars))]
    oi = [1_000_000.0 + i * 3000 for i in range(len(bars))]
    rows = build_training_rows(
        bars,
        horizon=6,
        min_bars=30,
        feature_set="extended",
        funding_rates=funding,
        open_interest=oi,
    )
    last_row = rows[-1]
    window = bars[: last_row.bar_index + 1]
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=window,
        funding_rate=funding[last_row.bar_index],
        open_interest=oi[last_row.bar_index],
    )
    attach_aligned_derivatives(
        snap,
        funding_rates=funding[: last_row.bar_index + 1],
        open_interest=oi[: last_row.bar_index + 1],
    )
    serve_feats = build_ml_features(snap, EXTENDED_FEATURE_NAMES)
    for name in EXTENDED_FEATURE_NAMES:
        assert serve_feats[name] == pytest.approx(last_row.features[name], rel=1e-9, abs=1e-12)
