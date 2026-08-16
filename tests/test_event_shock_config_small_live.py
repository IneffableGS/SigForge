"""Phase D: small_live Frozen EventShock config override + regime_models cleanup."""

from __future__ import annotations

from pathlib import Path

import yaml

from sigforge.application.decision_pipeline import stash_phase0_contracts
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.event_shock import (
    EventShockConfig,
    evaluate_event_shock,
    load_event_shock_config,
)

ROOT = Path(__file__).resolve().parents[1]
SMALL_LIVE = ROOT / "config" / "small_live"


def test_small_live_event_shock_config_file_present_and_parses() -> None:
    path = SMALL_LIVE / "sigforge_event_shock.yaml"
    assert path.is_file(), "missing small_live EventShock config"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    expected = {
        "severity_medium": 0.4,
        "severity_major": 0.7,
        "confidence_medium": 0.5,
        "confidence_major": 0.8,
        "impact_medium": 0.5,
        "impact_major": 1.0,
        "keyword_conf_cap": 0.5,
        "size_mult_medium": 0.5,
        "size_mult_major_same_side": 0.75,
        "conf_cap_medium": 0.6,
        "conf_cap_major": 0.5,
        "decay_half_life_per_asset_h": 4.0,
        "decay_half_life_global_macro_h": 12.0,
        "novelty_scheduled_factor": 0.5,
        "live_fail_closed_on_missing_news": True,
        "btc_macro_symbols": ["BTC/USDT"],
    }
    assert raw == expected


def test_loader_override_from_file(tmp_path) -> None:
    (tmp_path / "sigforge_event_shock.yaml").write_text(
        yaml.safe_dump({"severity_medium": 0.55}), encoding="utf-8"
    )
    cfg = load_event_shock_config(str(tmp_path))
    assert cfg.severity_medium == 0.55
    assert cfg.severity_major == 0.7  # untouched default


def test_small_live_config_loaded_equals_declared_defaults() -> None:
    cfg = load_event_shock_config(str(SMALL_LIVE))
    assert cfg.impact_major == 1.0
    assert EventShockConfig().impact_major == 1.5  # code default unchanged
    assert cfg != EventShockConfig()  # only the approved override differs


def test_small_live_impact_major_boundary_tier() -> None:
    """severity 0.9 with vol proxy ~1.2 (impact 1.08): major at 1.0, medium at 1.5."""

    bars = [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=100.0,
            high=100.0 * 1.021,
            low=100.0 * 0.979,
            close=100.0,
            volume=10.0,
        )
        for i in range(30)
    ]
    ts = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    snap = MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=bars,
        news=[NewsItem(title="e", url="u", published_at=ts, source="t")],
        metadata={
            "news_intelligence": {
                "urgency": 0.9,
                "engine": "llm",
                "news_signal": -0.5,
                "headline_count": 1,
                "news_available": True,
            }
        },
    )
    small_live = evaluate_event_shock(
        snap, live=True, config=load_event_shock_config(str(SMALL_LIVE))
    )
    default = evaluate_event_shock(snap, live=True, config=EventShockConfig())
    assert small_live.tier == "major"
    assert default.tier == "medium"


def test_stash_uses_profile_config_dir() -> None:
    snap = MarketSnapshot(symbol="SOL/USDT", ohlcv=[], metadata={})
    stash_phase0_contracts(snap, config_dir=str(SMALL_LIVE))
    es = snap.metadata.get("event_shock")
    assert es is not None
    assert es["version"] == "event_shock_v1"


def test_small_live_regime_models_has_no_event_risk() -> None:
    raw = yaml.safe_load(
        (SMALL_LIVE / "sigforge_regime_models.yaml").read_text(encoding="utf-8")
    ) or {}
    assert "event_risk" not in raw
