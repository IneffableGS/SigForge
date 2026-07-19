"""Append-only Evolution Registry — version lineage; Research/Production lanes (C-M5-11/13)."""

from __future__ import annotations

from sigforge.layer7_evolution.evolution_update import EvolutionClass, EvolutionUpdate


class EvolutionRegistry:
    def __init__(self) -> None:
        self._versions: dict[str, EvolutionUpdate] = {}
        self._order: list[str] = []
        self._active_research: str | None = None
        self._active_production: str | None = None

    @property
    def active_research_version(self) -> str | None:
        return self._active_research

    @property
    def active_production_version(self) -> str | None:
        return self._active_production

    def append(self, update: EvolutionUpdate) -> EvolutionUpdate:
        if update.version in self._versions:
            raise ValueError(
                f"version {update.version!r} already exists (immutable; no overwrite)"
            )
        # store a copy so callers cannot mutate registry history
        frozen = update.model_copy(deep=True)
        self._versions[frozen.version] = frozen
        self._order.append(frozen.version)
        return frozen

    def get(self, version: str) -> EvolutionUpdate | None:
        return self._versions.get(version)

    def list_versions(self) -> list[EvolutionUpdate]:
        return [self._versions[v] for v in self._order]

    def set_active_research(self, version: str) -> None:
        update = self._require(version)
        if update.class_ is not EvolutionClass.RESEARCH:
            raise ValueError(
                f"version {version!r} class={update.class_.value} not RESEARCH lane"
            )
        self._active_research = version

    def set_active_production(self, version: str) -> None:
        update = self._require(version)
        if update.class_ is not EvolutionClass.PRODUCTION:
            raise ValueError(
                f"version {version!r} class={update.class_.value} not PRODUCTION lane"
            )
        self._active_production = version

    def _require(self, version: str) -> EvolutionUpdate:
        update = self._versions.get(version)
        if update is None:
            raise KeyError(f"unknown version: {version}")
        return update
