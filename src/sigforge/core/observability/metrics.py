from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest


class Metrics:
    """Thin Prometheus wrapper with lazily-created counters/histograms."""

    def __init__(self, namespace: str = "qf") -> None:
        self._ns = namespace
        self._registry = CollectorRegistry()
        self._counters: dict[str, Counter] = {}
        self._histograms: dict[str, Histogram] = {}
        self._gauges: dict[str, Gauge] = {}

    def inc(self, name: str, labels: dict[str, str] | None = None) -> None:
        labels = labels or {}
        counter = self._counters.get(name)
        if counter is None:
            counter = Counter(
                f"{self._ns}_{name}", name, list(labels.keys()), registry=self._registry
            )
            self._counters[name] = counter
        (counter.labels(**labels) if labels else counter).inc()

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        labels = labels or {}
        hist = self._histograms.get(name)
        if hist is None:
            hist = Histogram(
                f"{self._ns}_{name}", name, list(labels.keys()), registry=self._registry
            )
            self._histograms[name] = hist
        (hist.labels(**labels) if labels else hist).observe(value)

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        labels = labels or {}
        gauge = self._gauges.get(name)
        if gauge is None:
            gauge = Gauge(
                f"{self._ns}_{name}", name, list(labels.keys()), registry=self._registry
            )
            self._gauges[name] = gauge
        (gauge.labels(**labels) if labels else gauge).set(value)

    def render(self) -> bytes:
        return generate_latest(self._registry)
