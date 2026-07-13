from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from sigforge.core.config.settings import MemorySettings

logger = logging.getLogger(__name__)

_DEFAULT_LOCAL_EMBEDDING_MODEL = "BAAI/bge-m3"


@runtime_checkable
class EmbeddingClient(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbeddingClient:
    """Deterministic local embeddings for unit tests only (not semantic)."""

    def __init__(self, dim: int = 8) -> None:
        self._dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            seed = sum(ord(c) for c in text) or 1
            vectors.append([((seed * (i + 1)) % 997) / 997.0 for i in range(self._dim)])
        return vectors


class LocalEmbeddingClient:
    """Sentence-transformers embeddings — semantic RAG without OpenAI."""

    def __init__(self, model_name: str = _DEFAULT_LOCAL_EMBEDDING_MODEL) -> None:
        self._model_name = model_name
        self._model = None
        self._load_error: str | None = None

    def _ensure_model(self) -> bool:
        if self._model is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
            return True
        except Exception as exc:  # noqa: BLE001
            self._load_error = str(exc)
            return False

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._ensure_model():
            raise RuntimeError(self._load_error or "local embedding model unavailable")
        model = self._model
        assert model is not None

        def _encode() -> list[list[float]]:
            import numpy as np

            vectors = model.encode(texts, normalize_embeddings=True)
            arr = np.asarray(vectors)
            if arr.ndim == 1:
                return [list(map(float, arr))]
            return [list(map(float, row)) for row in arr]

        return await asyncio.to_thread(_encode)


class OpenAIEmbeddingClient:
    def __init__(self, api_key: str, model: str = "text-embedding-3-small") -> None:
        self._api_key = api_key
        self._model = model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._api_key:
            raise ValueError("OpenAI API key required for embeddings")
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self._api_key)
        response = await client.embeddings.create(model=self._model, input=texts)
        return [item.embedding for item in response.data]


@dataclass(frozen=True)
class EmbeddingResolution:
    client: EmbeddingClient | None
    mode: str
    model: str | None = None
    warning: str | None = None


def _local_embedding_available() -> bool:
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        return False
    return True


def peek_embedding_backend(
    settings: MemorySettings,
    *,
    openai_api_key: str = "",
) -> dict[str, Any]:
    """Config-level embedding status without loading model weights."""
    backend = settings.embedding_backend
    key = openai_api_key.strip()

    if backend == "disabled":
        return {
            "backend": settings.backend,
            "mode": "disabled",
            "model": None,
            "warning": "embedding_backend=disabled：语义检索已关闭",
        }

    if backend == "openai":
        if key:
            return {
                "backend": settings.backend,
                "mode": "openai",
                "model": settings.embedding_model,
                "warning": None,
            }
        return {
            "backend": settings.backend,
            "mode": "disabled",
            "model": None,
            "warning": "embedding_backend=openai 但未配置 OPENAI_API_KEY，语义检索已关闭",
        }

    if backend in {"auto", "local"} and _local_embedding_available():
        return {
            "backend": settings.backend,
            "mode": "local",
            "model": settings.local_embedding_model,
            "warning": None,
        }

    if backend == "local":
        return {
            "backend": settings.backend,
            "mode": "disabled",
            "model": settings.local_embedding_model,
            "warning": (
                "embedding_backend=local 但 sentence-transformers 未安装 "
                "(pip install sigforge[memory])"
            ),
        }

    if backend == "auto" and key:
        return {
            "backend": settings.backend,
            "mode": "openai",
            "model": settings.embedding_model,
            "warning": None,
        }

    if backend == "fake":
        return {
            "backend": settings.backend,
            "mode": "fake",
            "model": None,
            "warning": "embedding_backend=fake：仅用于单元测试",
        }

    return {
        "backend": settings.backend,
        "mode": "disabled",
        "model": None,
        "warning": (
            "未配置 OPENAI_API_KEY 且本地 embedding 不可用；"
            "语义检索已关闭。请设置 API key 或 pip install sigforge[memory]"
        ),
    }


async def probe_embedding_smoke(
    settings: MemorySettings,
    *,
    openai_api_key: str = "",
    text: str = "BTC breakout above resistance",
) -> dict[str, Any]:
    """Load embedding client and run a single encode smoke test."""
    resolved = resolve_embedding_client(settings, openai_api_key=openai_api_key)
    row: dict[str, Any] = {
        "mode": resolved.mode,
        "model": resolved.model,
        "warning": resolved.warning,
        "status": "skipped",
    }
    if resolved.mode in {"disabled", "fake"}:
        row["status"] = resolved.mode
        return row
    if resolved.client is None:
        row["status"] = "disabled"
        return row
    try:
        vectors = await resolved.client.embed([text])
        dim = len(vectors[0]) if vectors else 0
        row.update(status="ok", dim=dim, sample=round(vectors[0][0], 4) if dim else None)
    except Exception as exc:  # noqa: BLE001
        row.update(status="error", error=str(exc))
    return row


def resolve_embedding_client(
    settings: MemorySettings,
    *,
    openai_api_key: str = "",
) -> EmbeddingResolution:
    """Pick embedding backend: local > openai (OPENAI_API_KEY only) > disabled (or fake for tests)."""
    backend = settings.embedding_backend
    key = openai_api_key.strip()

    if backend == "disabled":
        return EmbeddingResolution(
            client=None,
            mode="disabled",
            warning="embedding_backend=disabled：语义检索已关闭",
        )

    if backend == "openai":
        if key:
            return EmbeddingResolution(
                client=OpenAIEmbeddingClient(key, model=settings.embedding_model),
                mode="openai",
                model=settings.embedding_model,
            )
        return EmbeddingResolution(
            client=None,
            mode="disabled",
            warning="embedding_backend=openai 但未配置 OPENAI_API_KEY，语义检索已关闭",
        )

    if backend in {"auto", "local"}:
        local = LocalEmbeddingClient(settings.local_embedding_model)
        if local._ensure_model():  # noqa: SLF001 — probe once at startup
            return EmbeddingResolution(
                client=local,
                mode="local",
                model=settings.local_embedding_model,
            )
        if backend == "local":
            return EmbeddingResolution(
                client=None,
                mode="disabled",
                warning=(
                    "embedding_backend=local 但 sentence-transformers 未安装 "
                    "(pip install sigforge[memory])"
                ),
            )

    if backend == "auto" and key:
        return EmbeddingResolution(
            client=OpenAIEmbeddingClient(key, model=settings.embedding_model),
            mode="openai",
            model=settings.embedding_model,
        )

    if backend == "fake":
        return EmbeddingResolution(
            client=FakeEmbeddingClient(),
            mode="fake",
            warning="embedding_backend=fake：仅用于单元测试",
        )

    return EmbeddingResolution(
        client=None,
        mode="disabled",
        warning=(
            "未配置 OPENAI_API_KEY 且本地 embedding 不可用；"
            "语义检索已关闭。请设置 API key 或 pip install sigforge[memory]"
        ),
    )
