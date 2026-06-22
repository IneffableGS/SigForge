from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class RLTrainer(Protocol):
    async def train(self, dataset_path: str) -> dict: ...


class OfflineRLPlaceholder:
    """RL interface stub — no online GPU training in v1."""

    async def train(self, dataset_path: str) -> dict:
        return {"status": "placeholder", "dataset": dataset_path, "policy": None}
