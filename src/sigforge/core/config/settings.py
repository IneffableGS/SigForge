from __future__ import annotations

from pathlib import Path

from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from sigforge.core.config.center import ConfigCenter


class DataProvidersSettings(BaseModel):
    coinglass_enabled: bool = True
    glassnode_enabled: bool = True
    fred_enabled: bool = True
    defi_enabled: bool = True
    derivatives_extra_enabled: bool = True
    defi_symbol_aware: bool = True


class SigForgeSettings(BaseModel):
    exchange: str = "binance"
    testnet: bool = True
    market_type: str = "future"
    data_market_mode: Literal["mainnet", "testnet"] = "mainnet"
    default_timeframe: str = "1h"
    ohlcv_limit: int = Field(default=100, ge=10, le=1000)
    data_cache_ttl_sec: float = 60.0
    live_capital_min_usdt: float = 100.0
    live_capital_max_usdt: float = 50000.0
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])
    news_feeds: list[str] = Field(default_factory=list)
    data_providers: DataProvidersSettings = Field(default_factory=DataProvidersSettings)
    defi_chains: list[str] = Field(
        default_factory=lambda: ["ethereum", "solana", "arbitrum"],
    )


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="BINANCE_",
        extra="ignore",
    )

    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_secret)


def load_sigforge_settings(
    config_dir: str | Path = "config",
    profile: str = "sigforge",
) -> SigForgeSettings:
    center = ConfigCenter(config_dir)
    raw = center.load(profile)
    return SigForgeSettings(**raw)


class ProviderEnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    coinglass_api_key: str = Field(default="", validation_alias="COINGLASS_API_KEY")
    glassnode_api_key: str = Field(default="", validation_alias="GLASSNODE_API_KEY")
    fred_api_key: str = Field(default="", validation_alias="FRED_API_KEY")


def load_provider_env_settings() -> ProviderEnvSettings:
    return ProviderEnvSettings()


def load_env_settings() -> EnvSettings:
    return EnvSettings()
