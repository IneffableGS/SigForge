from __future__ import annotations

import os
from pathlib import Path


def bootstrap_env(*, env_file: str | Path = ".env") -> None:
    """Load .env into os.environ so non-pydantic consumers (HF Hub, os.getenv) see all keys."""
    path = Path(env_file)
    if not path.is_file():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(path, override=False)
    hf = os.getenv("HF_TOKEN", "").strip()
    huggingface = os.getenv("HUGGINGFACE_HUB_TOKEN", "").strip()
    if hf and not huggingface:
        os.environ.setdefault("HUGGINGFACE_HUB_TOKEN", hf)
    elif huggingface and not hf:
        os.environ.setdefault("HF_TOKEN", huggingface)
