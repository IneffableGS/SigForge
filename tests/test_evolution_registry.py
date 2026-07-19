"""WP-M5.6: Evolution Registry — append-only versions; Research≠Production (C-M5-11/13)."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import (
    EvolutionClass,
    EvolutionProposal,
    EvolutionUpdate,
    ProposalKind,
)


def _update(
    version: str,
    *,
    klass: EvolutionClass = EvolutionClass.RESEARCH,
    parent: str | None = None,
) -> EvolutionUpdate:
    return EvolutionUpdate(
        version=version,
        parent_version=parent,
        class_=klass,
        proposals=[
            EvolutionProposal(
                kind=ProposalKind.WEIGHT_TUNE,
                target="sigforge_regime_weights",
                payload={"delta": 0.01},
            )
        ],
        dry_run=True,
        evidence_refs=["evr-1"],
    )


def test_append_creates_new_version_without_overwrite():
    reg = EvolutionRegistry()
    a = reg.append(_update("v1"))
    b = reg.append(_update("v2", parent="v1"))
    assert a.version == "v1"
    assert b.version == "v2"
    assert reg.get("v1") is not None
    assert reg.get("v1").version == "v1"
    # historical immutable: appending v2 does not mutate v1
    assert reg.get("v1").proposals[0].payload["delta"] == 0.01
    with pytest.raises(ValueError, match="already exists|immutable|duplicate"):
        reg.append(_update("v1"))


def test_research_and_production_pointers_isolated():
    reg = EvolutionRegistry()
    reg.append(_update("r1", klass=EvolutionClass.RESEARCH))
    reg.append(_update("p1", klass=EvolutionClass.PRODUCTION))
    reg.set_active_research("r1")
    reg.set_active_production("p1")
    assert reg.active_research_version == "r1"
    assert reg.active_production_version == "p1"
    # Research activate must not move Production pointer
    reg.append(_update("r2", klass=EvolutionClass.RESEARCH, parent="r1"))
    reg.set_active_research("r2")
    assert reg.active_research_version == "r2"
    assert reg.active_production_version == "p1"


def test_cannot_set_production_pointer_to_research_version():
    reg = EvolutionRegistry()
    reg.append(_update("r1", klass=EvolutionClass.RESEARCH))
    with pytest.raises(ValueError, match="PRODUCTION|class|lane"):
        reg.set_active_production("r1")


def test_list_versions_append_order():
    reg = EvolutionRegistry()
    reg.append(_update("v1"))
    reg.append(_update("v2", parent="v1"))
    assert [u.version for u in reg.list_versions()] == ["v1", "v2"]
