import pytest

from sigforge.application.connectivity import probe_testnet_connectivity
from sigforge.core.config.settings import EnvSettings


@pytest.mark.asyncio
async def test_probe_fails_without_api_keys():
    report = await probe_testnet_connectivity(env=EnvSettings(api_key="", api_secret=""))
    assert report["ok"] is False
    assert "未配置" in report["error"]
