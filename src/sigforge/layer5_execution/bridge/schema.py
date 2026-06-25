from __future__ import annotations

BRIDGE_VERSION = "sigforge-freqtrade-v2"


class IntentStatus:
    PENDING = "pending"
    CONSUMED = "consumed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    SHADOW = "shadow"


class EngineTarget:
    FREQTRADE = "freqtrade"
    NATIVE = "native"
    SHADOW = "shadow"


class FillEngine:
    FREQTRADE = "freqtrade"
    NATIVE = "native"
