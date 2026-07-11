import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.producer import SourceProducer
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.layer1_data.topics import make_topic


@pytest.mark.asyncio
async def test_source_producer_refresh_returns_topic_payload():
    src = StaticSocialSource(fear_greed_index=22)
    prod = SourceProducer(src)
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)
    topic = make_topic(q)
    out = await prod.refresh([topic])
    assert out[topic] == {"fear_greed_index": 22, "event_risk": False}
