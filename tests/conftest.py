"""Shared pytest hooks."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _guard_timesfm_weight_load(request, monkeypatch):
    """Prevent loading 200M TimesFM weights during routine unit tests (OOM on Windows)."""
    if request.node.get_closest_marker("timesfm_integration"):
        return
    from sigforge.layer2_forecast.training import timesfm_inference as tfm

    monkeypatch.setattr(tfm, "_LOAD_ATTEMPTED", False)
    monkeypatch.setattr(tfm, "_RUNTIME", None)
    monkeypatch.setattr(tfm, "_LOAD_ERROR", None)

    def _skip_load(**_kwargs):
        tfm._LOAD_ERROR = "skipped in unit tests (use @pytest.mark.timesfm_integration)"
        return None

    monkeypatch.setattr(tfm, "_load_timesfm_runtime", _skip_load)


@pytest.fixture(autouse=True)
def _guard_local_embedding_download(request, monkeypatch):
    """Stop app-building tests from fetching the local embedding model from HF Hub.

    ``resolve_embedding_client`` with the default ``embedding_backend="auto"`` calls
    ``LocalEmbeddingClient._ensure_model()`` at startup, which downloads a
    sentence-transformers checkpoint (network, slow, hangs offline). Routine unit
    tests do not need semantic embeddings, so force the probe to fail fast -> the
    resolver degrades to ``disabled`` (or ``openai`` when a key is present).

    Tests that genuinely exercise the local embedding backend must opt out with
    ``@pytest.mark.embedding_integration``.
    """
    if request.node.get_closest_marker("embedding_integration"):
        return
    from sigforge.layer6_memory import embedding as emb

    def _skip_ensure(self) -> bool:  # noqa: ANN001
        self._load_error = (
            "skipped in unit tests (use @pytest.mark.embedding_integration)"
        )
        return False

    monkeypatch.setattr(emb.LocalEmbeddingClient, "_ensure_model", _skip_ensure)
