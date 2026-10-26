from __future__ import annotations

import pandas as pd


def ohlcv_bars_to_dicts(bars) -> list[dict]:
    return [bar.model_dump() if hasattr(bar, "model_dump") else bar for bar in bars]


def compute_indicators(ohlcv: list[dict]) -> dict:
    if not ohlcv:
        return {"price": 0.0}
    frame = pd.DataFrame(ohlcv)
    frame["close"] = frame["close"].astype(float)
    frame["high"] = frame["high"].astype(float)
    frame["low"] = frame["low"].astype(float)
    close = frame["close"]
    high = frame["high"]
    low = frame["low"]

    ma20 = close.rolling(20).mean()
    ma50 = close.rolling(50).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, pd.NA)
    rsi = 100 - (100 / (1 + rs))
    tr = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()],
        axis=1,
    ).max(axis=1)
    atr = tr.rolling(14).mean()
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2 * bb_std
    bb_lower = bb_mid - 2 * bb_std
    volatility = ((high - low) / close).rolling(14).mean()
    latest = frame.iloc[-1]
    return {
        "price": float(latest["close"]),
        "ma20": float(ma20.iloc[-1]) if pd.notna(ma20.iloc[-1]) else None,
        "ma50": float(ma50.iloc[-1]) if pd.notna(ma50.iloc[-1]) else None,
        "rsi": float(rsi.iloc[-1]) if pd.notna(rsi.iloc[-1]) else None,
        "atr": float(atr.iloc[-1]) if pd.notna(atr.iloc[-1]) else None,
        "bb_upper": float(bb_upper.iloc[-1]) if pd.notna(bb_upper.iloc[-1]) else None,
        "bb_lower": float(bb_lower.iloc[-1]) if pd.notna(bb_lower.iloc[-1]) else None,
        "bb_mid": float(bb_mid.iloc[-1]) if pd.notna(bb_mid.iloc[-1]) else None,
        "volatility": float(volatility.iloc[-1]) if pd.notna(volatility.iloc[-1]) else None,
        "high_20": float(high.tail(20).max()),
        "low_20": float(low.tail(20).min()),
    }
