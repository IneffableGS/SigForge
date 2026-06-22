def test_report_renderer_includes_defi_section():
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
    from sigforge.layer1_data.quality import assess_data_quality
    from sigforge.layer4_decision.reports.builder import ReportBuilder
    from sigforge.layer4_decision.reports.renderer import ReportRenderer
    from sigforge.layer4_decision.schema import DebateConclusion

    bars = [
        OHLCVBar(timestamp=i, open=100 + i, high=101 + i, low=99 + i, close=100 + i, volume=10.0)
        for i in range(40)
    ]
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        defi={
            "status": "available",
            "stablecoin_mcap_usd": 150e9,
            "chains": {
                "ethereum": {"tvl_usd": 50e9},
                "solana": {"tvl_usd": 8e9},
            },
        },
        derivatives={
            "status": "available",
            "long_short_ratio": 1.1,
            "liquidation_24h_usd": 10e6,
        },
        onchain={
            "status": "available",
            "exchange_netflow_proxy": 1e6,
            "whale_activity": "accumulating",
        },
    )
    state = {
        "snapshot": snapshot,
        "forecast": None,
        "research": None,
        "debate": DebateConclusion(bias="long", confidence=0.6, summary="偏多"),
        "decision": None,
        "analyst_reports": [],
        "regime": "trending",
    }
    report = ReportBuilder.build(trace_id="t-1", state=state)
    md = ReportRenderer.render_markdown(report)
    assert "多链 DeFi" in md
    assert "衍生品结构" in md
    assert "链上资金流" in md
    assert assess_data_quality(snapshot).blocks["defi"].status.value == "available"
