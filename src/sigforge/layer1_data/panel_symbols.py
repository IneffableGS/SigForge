"""The 19-symbol Wave 2A research panel, also the bookTicker collector's default set.

Historical constant (symbol standard, CHG-2026-11-013): kept unchanged so earlier research
reproduces (``mean_reversion_cost_sensitivity`` is in the 2026-11-04 amendment lock). New code
reads the crypto 20 index (``layer0_universe.crypto_index``) instead.

Lives in the data layer so the collector does not import research code;
``layer7_evolution.research.regime_mean_reversion`` re-exports it unchanged.
"""

PANEL_SYMBOLS = (
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
)
