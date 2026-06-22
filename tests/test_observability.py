import json
import logging

from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id
from sigforge.core.observability.logging import get_logger


def test_new_trace_id_is_unique_hex():
    a = new_trace_id()
    b = new_trace_id()
    assert a != b
    assert len(a) == 32
    int(a, 16)  # valid hex


def test_logger_emits_json_with_trace_id(caplog):
    logger = get_logger("test", trace_id="trace-123")
    with caplog.at_level(logging.INFO):
        logger.info("hello", extra={"symbol": "BTC/USDT"})
    record = caplog.records[-1]
    payload = json.loads(record.getMessage())
    assert payload["msg"] == "hello"
    assert payload["trace_id"] == "trace-123"
    assert payload["symbol"] == "BTC/USDT"


def test_metrics_counter_and_histogram():
    metrics = Metrics(namespace="qf_test")
    metrics.inc("orders_total", {"result": "ok"})
    metrics.observe("latency_seconds", 0.25, {"layer": "l5"})
    rendered = metrics.render().decode()
    assert "qf_test_orders_total" in rendered
    assert "qf_test_latency_seconds" in rendered
