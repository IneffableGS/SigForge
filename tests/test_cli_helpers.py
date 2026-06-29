from __future__ import annotations

from sigforge.cli.helpers import console_safe, display_symbol


def test_display_symbol_strips_settle_suffix():
    assert display_symbol("SOL/USDT:USDT") == "SOL/USDT"
    assert display_symbol("BTC/USDT") == "BTC/USDT"


def test_console_safe_preserves_chinese():
    text = "辩论收敛：long · L2预测偏多 · K线"
    assert console_safe(text) == text
