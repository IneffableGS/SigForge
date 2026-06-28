from sigforge.layer4_decision.reports.provenance import build_provenance, format_provenance_suffix
from sigforge.layer4_decision.reports.schema import ProvenanceSection
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def test_build_provenance_marks_l1_degraded():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[OHLCVBar(timestamp=1, open=1, high=1, low=1, close=1, volume=1)],
        metadata={
            "sources": {
                "funding": {
                    "source": "ccxt_okx_swap_funding",
                    "primary_source": "binance_futures_mark",
                    "degraded": True,
                    "fallback_errors": [{"source": "binance_futures_mark", "error": "451"}],
                },
                "ohlcv": {"source": "binance_vision_spot_ohlcv"},
            }
        },
    )
    prov = build_provenance(snapshot=snap)
    assert prov.degraded is True
    assert "OKX" in prov.l1_sources["funding"]
    assert "降级" in prov.l1_sources["funding"]
    assert any("L1 资金费率" in line for line in prov.lines)


def test_format_provenance_suffix():
    prov = ProvenanceSection(lines=["L1 funding: OKX（降级）"])
    assert "OKX" in format_provenance_suffix(prov)
