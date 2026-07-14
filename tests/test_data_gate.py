from __future__ import annotations

from sigforge.application.data_gate import DataGatePath, evaluate_data_gate
from sigforge.layer1_data.quality import DataQualityBlock, DataQualityReport, FieldStatus


def _q(**kwargs):
    base = dict(
        score=70,
        core_score=72,
        context_score=58,
        ohlcv_source_tier_score=45,
        blocks={
            "ohlcv": DataQualityBlock(
                status=FieldStatus.FALLBACK, source="binance_vision_spot_ohlcv"
            ),
            "funding": DataQualityBlock(status=FieldStatus.FETCH_FAILED, detail="451"),
            "open_interest": DataQualityBlock(status=FieldStatus.AVAILABLE, source="ok"),
        },
        warnings=[],
    )
    base.update(kwargs)
    return DataQualityReport(**base)


def test_spot_plus_451_testnet_trade_degrade():
    v = evaluate_data_gate(
        quality=_q(),
        mode="testnet",
        path=DataGatePath.TRADE_OPEN,
        source_errors=[("funding", "Client error '451 '")],
        settings=None,
    )
    assert v.verdict == "degrade"
    assert v.size_mult <= 0.5
    assert set(v.reasons) & {"OHLCV_SPOT_FALLBACK", "HTTP_451_OR_GEO", "FUNDING_FAILED"}


def test_same_facts_live_trade_block():
    v = evaluate_data_gate(
        quality=_q(),
        mode="live",
        path=DataGatePath.TRADE_OPEN,
        source_errors=[("funding", "451")],
        settings=None,
    )
    assert v.verdict == "block"


def test_analyze_path_does_not_abort_on_451():
    v = evaluate_data_gate(
        quality=_q(),
        mode="testnet",
        path=DataGatePath.ANALYZE,
        source_errors=[("funding", "451")],
        settings=None,
    )
    assert v.abort_analyze is False


def test_ohlcv_bars_below_min_bars_is_empty():
    q = _q(
        core_score=90,
        ohlcv_source_tier_score=100,
        blocks={
            "ohlcv": DataQualityBlock(
                status=FieldStatus.AVAILABLE, source="binance_futures_ohlcv"
            ),
            "funding": DataQualityBlock(status=FieldStatus.AVAILABLE, source="ok"),
            "open_interest": DataQualityBlock(status=FieldStatus.AVAILABLE, source="ok"),
        },
    )
    v = evaluate_data_gate(
        quality=q,
        mode="testnet",
        path=DataGatePath.TRADE_OPEN,
        source_errors=[],
        settings=None,
        ohlcv_bars=5,
        min_bars=10,
    )
    assert v.verdict == "block"
    assert "OHLCV_EMPTY" in v.reasons
    assert v.abort_analyze is True


def test_paper_funding_and_oi_failed_degrades_with_coeffs():
    q = _q(
        core_score=90,
        ohlcv_source_tier_score=100,
        blocks={
            "ohlcv": DataQualityBlock(
                status=FieldStatus.AVAILABLE, source="binance_futures_ohlcv"
            ),
            "funding": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
            "open_interest": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
        },
    )
    v = evaluate_data_gate(
        quality=q,
        mode="paper",
        path=DataGatePath.TRADE_OPEN,
        source_errors=[],
        settings=None,
    )
    assert v.verdict == "degrade"
    assert "FUNDING_AND_OI_FAILED" in v.reasons
    assert v.size_mult <= 0.5
    assert v.confidence_cap is not None and v.confidence_cap <= 0.50


def test_funding_and_oi_failed_blocks_testnet_open():
    q = _q(
        core_score=40,
        ohlcv_source_tier_score=100,
        blocks={
            "ohlcv": DataQualityBlock(
                status=FieldStatus.AVAILABLE, source="binance_futures_ohlcv"
            ),
            "funding": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
            "open_interest": DataQualityBlock(status=FieldStatus.FETCH_FAILED),
        },
    )
    v = evaluate_data_gate(
        quality=q,
        mode="testnet",
        path=DataGatePath.TRADE_OPEN,
        source_errors=[],
        settings=None,
    )
    assert v.verdict == "block"
    assert "FUNDING_AND_OI_FAILED" in v.reasons
