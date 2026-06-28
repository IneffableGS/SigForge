from sigforge.application.alerts.watch_service import (
    WatchRunResult,
    WatchScanRow,
    format_watch_scan_report,
)


def test_format_watch_scan_report_includes_all_rows():
    result = WatchRunResult(
        scanned=3,
        pushed=1,
        alerts=[{"symbol": "BTC/USDT"}],
        skipped=1,
        rows=[
            WatchScanRow(symbol="BTC/USDT", status="ok", action="open_long", bias="bullish", confidence=0.72, one_liner="突破阻力", pushed=True),
            WatchScanRow(symbol="ETH/USDT", status="ok", action="hold", bias="neutral", confidence=0.55, one_liner="震荡"),
            WatchScanRow(symbol="SOL/USDT", status="prescreen_skip"),
        ],
    )
    text = format_watch_scan_report(result, timeframe="1h")
    assert "watch scan (1h)" in text
    assert "BTC/USDT: open_long | bullish (72%)" in text
    assert "已推送" in text
    assert "ETH/USDT: hold | neutral (55%)" in text
    assert "SOL/USDT: prescreen_skip" in text
    assert "summary: scanned=3 analyzed=3 skipped=1 pushed=1" in text
