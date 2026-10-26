"""SigForge app assembly ? memory store / feature store assembly (D020 behavior-neutral split)."""

from __future__ import annotations

import logging
from pathlib import Path

from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer6_memory.chroma_store import ChromaMemoryStore, InMemoryMemoryStore
from sigforge.layer6_memory.store import MemoryStore

logger = logging.getLogger("sigforge.application.factory")  # keep factory logger identity


def _build_memory_store(
    settings: SigForgeSettings,
    data_dir: Path,
    *,
    with_memory: bool = True,
) -> MemoryStore:
    import os

    from sigforge.layer6_memory.embedding import resolve_embedding_client
    from sigforge.layer6_memory.platform import prefer_fake_embedding_on_arm

    if not with_memory:
        # Ops commands (e.g. fill-ingest) must not construct Chroma state they
        # never use (S1-A): in-memory store, zero disk writes.
        logger.info("L6 memory: skipped (with_memory=False) — in-memory store only")
        return InMemoryMemoryStore()

    mem_cfg = settings.memory
    if prefer_fake_embedding_on_arm() and mem_cfg.embedding_backend == "auto":
        logger.warning(
            "ARM/模拟环境检测到 sentence-transformers 可能不稳定；"
            "语义检索将关闭（可设置 embedding_backend=openai 或 local 强制启用）"
        )
        mem_cfg = mem_cfg.model_copy(update={"embedding_backend": "disabled"})
    # Embeddings require OPENAI_API_KEY; LLM_API_KEY (proxy/chat) often lacks embedding models.
    api_key = os.getenv("OPENAI_API_KEY", "")
    resolved = resolve_embedding_client(mem_cfg, openai_api_key=api_key)
    if resolved.warning:
        logger.warning("L6 memory: %s", resolved.warning)

    if mem_cfg.backend == "chroma":
        try:
            chroma_path = Path(mem_cfg.chroma_path)
            if not chroma_path.is_absolute():
                chroma_path = data_dir / chroma_path
            chroma_path.mkdir(parents=True, exist_ok=True)
            store = ChromaMemoryStore(persist_dir=str(chroma_path), embedding=resolved.client)
            store._embedding_mode = resolved.mode  # noqa: SLF001 — doctor introspection
            store._embedding_model = resolved.model  # noqa: SLF001
            return store
        except ImportError:
            logger.warning("chromadb 未安装，回退 InMemoryMemoryStore (pip install sigforge[memory])")
            return InMemoryMemoryStore()
    return InMemoryMemoryStore()


def _feature_store_for(settings: SigForgeSettings, data_dir: Path):
    from sigforge.layer2_forecast.training.derivative_history import resolve_feature_store

    pred = settings.forecast.prediction
    store_dir = Path(pred.feature_store_dir)
    if not store_dir.is_absolute():
        store_dir = data_dir / store_dir
    return resolve_feature_store(enabled=pred.feature_store_enabled, store_dir=store_dir)
