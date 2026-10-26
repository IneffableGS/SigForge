"""The 19-symbol Wave 2A research panel, also the bookTicker collector's default set.

Lives in the data layer so the collector does not import research code;
``layer7_evolution.research.regime_mean_reversion`` re-exports it unchanged.
"""

PANEL_SYMBOLS = (
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
)
