"""Sizing volatility input: HAR only when fully qualified, otherwise the old estimate (fail-closed)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.application import volatility_promotion as vp
from sigforge.application import volatility_sizing as vs
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.v2_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer4_decision.sizing import risk_based_size
from sigforge.layer7_evolution.promotion import FileEvidenceProvider, PromotionRegistry, promote

NOW = datetime(2026, 12, 1, 12, 30, tzinfo=timezone.utc)


def _bars(n: int, end: datetime) -> list[dict]:
    rng = np.random.default_rng(0)
    closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    start = end - timedelta(hours=n - 1)
    return [{"ts": (start + timedelta(hours=i)).isoformat(), "exchange": "binance", "symbol": "BTC/USDT",
             "timeframe": "1h", "open": c, "high": c, "low": c, "close": float(c), "volume": 1.0,
             "source": "t", "market_type": "spot", "universe_version": "binance_spot_v2"}
            for i, c in enumerate(closes)]


@pytest.fixture
def setup(tmp_path: Path):
    bars = _bars(24 * 200, NOW.replace(minute=0) - timedelta(hours=1))
    (tmp_path / PANEL_DIR).mkdir(parents=True)
    OhlcvHistoryStore(tmp_path / PANEL_DIR / OHLCV_DB).upsert_bars(bars)
    artifact = q.fit_artifact({"BTC/USDT": [b["close"] for b in bars]}, cutoff_ts=bars[-1]["ts"])
    manifest, _ = q.write_model(tmp_path / vs.MODEL_DIR, artifact, data={})
    root = tmp_path / vp.EVIDENCE_ROOT
    registry = PromotionRegistry(tmp_path / vs.REGISTRY)

    def to(stage: str, evidence: dict) -> None:
        d = q.write_stage_evidence(root, manifest, stage, evidence)
        verdict, _ = promote(manifest.model_id, stage, registry=registry, evidence_provider=FileEvidenceProvider(d),
                             manifest_fingerprint=manifest.manifest_fingerprint)
        assert verdict.allowed, verdict.reasons

    to("research", {})
    to("backtest", {"backtest_disclosure": {"k": 1}})

    def qualify(verdict: str = "PASS") -> None:
        to("paper", {"backtest_disclosure": {"k": 1}, "oos_ic": {"verdict": verdict}})
        (tmp_path / vs.MODEL_DIR / vs.VERDICT_FILE).write_text(json.dumps(
            {"verdict": verdict, "manifest_fingerprint": manifest.manifest_fingerprint}), encoding="utf-8")

    return tmp_path, qualify


def test_falls_back_until_paper_and_pass(setup) -> None:
    data_dir, qualify = setup
    vol, prov = vs.sizing_volatility(data_dir, "BTC/USDT", 0.02, now=NOW)
    assert vol == 0.02 and prov["har_unavailable_reason"] == "model_stage_backtest_below_paper"
    qualify("FAIL")
    vol, prov = vs.sizing_volatility(data_dir, "BTC/USDT", 0.02, now=NOW)
    assert vol == 0.02 and prov["har_unavailable_reason"] == "prospective_verdict_not_pass"


def test_uses_har_when_qualified_and_fresh(setup) -> None:
    data_dir, qualify = setup
    qualify("PASS")
    vol, prov = vs.sizing_volatility(data_dir, "BTC/USDT:USDT", 0.02, now=NOW)
    assert prov == {"volatility_source": vs.SOURCE_HAR, "volatility_fallback_pct": 0.02}
    assert vs.VOL_FLOOR <= vol <= vs.VOL_CAP and vol != 0.02
    # stale bars or an unknown symbol fall back
    assert vs.sizing_volatility(data_dir, "BTC/USDT", 0.02, now=NOW + timedelta(hours=6))[1][
        "har_unavailable_reason"] == "stale_bars"
    assert vs.sizing_volatility(data_dir, "ETH/USDT", 0.02, now=NOW)[1][
        "har_unavailable_reason"] == "no_coefficients_for_symbol"


def test_no_model_and_no_data_dir() -> None:
    assert vs.sizing_volatility(None, "BTC/USDT", 0.03)[1]["har_unavailable_reason"] == "no_data_dir"
    assert vs.sizing_volatility(Path("nowhere-xyz"), "BTC/USDT", 0.03)[1]["har_unavailable_reason"] == "model_not_built"


def test_rationale_extra_is_provenance_only() -> None:
    class Limits:
        max_position_pct = 0.08
        max_risk_per_trade_pct = 0.015

    kw = dict(risk_limits=Limits(), volatility_pct=0.03, stop_loss_pct=0.02, confidence=0.7)
    plain = risk_based_size(**kw)
    tagged = risk_based_size(**kw, rationale_extra={"volatility_source": "har_rv_24h"})
    assert tagged.size_pct_equity == plain.size_pct_equity
    assert tagged.sizing_rationale["volatility_source"] == "har_rv_24h"
    assert tagged.sizing_rationale["method"] == "risk_budget_v0"


def test_snapshot_bars_keep_the_forecast_fresh(setup) -> None:
    from sigforge.layer1_data.models import OHLCVBar

    data_dir, qualify = setup
    qualify("PASS")
    later = NOW + timedelta(hours=10)  # the local store is now 10h old
    assert vs.sizing_volatility(data_dir, "BTC/USDT", 0.02, now=later)[1]["har_unavailable_reason"] == "stale_bars"
    start = later.replace(minute=0) - timedelta(hours=800)
    rng = np.random.default_rng(3)
    closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 801)))
    bars = [OHLCVBar(timestamp=int((start + timedelta(hours=i)).timestamp() * 1000), open=c, high=c, low=c,
                     close=float(c), volume=1.0, is_closed=i < 800) for i, c in enumerate(closes)]
    recent = vs.closed_1h_bars(bars, "1h")
    assert len(recent) == 800  # the unclosed bar is dropped
    assert vs.closed_1h_bars(bars, "4h") is None
    vol, prov = vs.sizing_volatility(data_dir, "BTC/USDT", 0.02, now=later, recent_bars=recent)
    assert prov["volatility_source"] == vs.SOURCE_HAR
