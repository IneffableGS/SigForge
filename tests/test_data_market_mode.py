import pytest

from sigforge.application.factory import build_paper_app
from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.sources.registry import register_mainnet_analysis_sources


def test_settings_default_data_market_mode_mainnet():
    s = SigForgeSettings()
    assert s.data_market_mode == "mainnet"


def test_mainnet_hub_registers_public_sources(tmp_path):
    hub = MarketDataHub()
    register_mainnet_analysis_sources(
        hub, SigForgeSettings(market_type="future"), data_dir=str(tmp_path)
    )
    kinds = set(hub._sources.keys())  # noqa: SLF001
    from sigforge.layer1_data.models import DataKind

    assert DataKind.OHLCV in kinds
    assert DataKind.FUNDING in kinds
    assert DataKind.OPEN_INTEREST in kinds
    assert DataKind.ORDERBOOK in kinds
    assert DataKind.TICK in kinds


def test_mainnet_registers_diverse_data_kinds(tmp_path):
    hub = MarketDataHub()
    register_mainnet_analysis_sources(
        hub, SigForgeSettings(market_type="future"), data_dir=str(tmp_path)
    )
    from sigforge.layer1_data.models import DataKind

    kinds = set(hub._sources.keys())  # noqa: SLF001
    assert DataKind.DERIVATIVES in kinds
    assert DataKind.DEFI in kinds
    assert DataKind.ONCHAIN in kinds


def test_mainnet_spot_profile_omits_microstructure(tmp_path):
    hub = MarketDataHub()
    register_mainnet_analysis_sources(
        hub, SigForgeSettings(market_type="spot"), data_dir=str(tmp_path)
    )
    from sigforge.layer1_data.models import DataKind

    kinds = set(hub._sources.keys())  # noqa: SLF001
    assert DataKind.ORDERBOOK not in kinds
    assert DataKind.TICK not in kinds


def test_paper_app_default_uses_mainnet_mode(tmp_path):
    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False)
    assert app.data_market_mode == "mainnet"


def test_paper_app_static_data_flag(tmp_path):
    app = build_paper_app(
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    from sigforge.layer1_data.models import DataKind

    assert DataKind.OHLCV in app.hub._sources  # noqa: SLF001
