from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id


def test_new_trace_id_is_unique_hex():
    a = new_trace_id()
    b = new_trace_id()
    assert a != b
    assert len(a) == 32
    int(a, 16)  # valid hex


def test_metrics_counter_and_histogram():
    metrics = Metrics(namespace="qf_test")
    metrics.inc("orders_total", {"result": "ok"})
    metrics.observe("latency_seconds", 0.25, {"layer": "l5"})
    rendered = metrics.render().decode()
    assert "qf_test_orders_total" in rendered
    assert "qf_test_latency_seconds" in rendered
