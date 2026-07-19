"""Unique MemoryKind ↔ MemoryLayer mapping (Design §4.3)."""

from __future__ import annotations

from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.schema import MemoryKind

_KIND_TO_LAYER: dict[MemoryKind, MemoryLayer] = {
    MemoryKind.SHORT: MemoryLayer.WORKING,
    MemoryKind.TRADE: MemoryLayer.EPISODIC,
    MemoryKind.EXPERIENCE: MemoryLayer.EPISODIC,
    MemoryKind.REFLECTION: MemoryLayer.EPISODIC,
    MemoryKind.RESEARCH: MemoryLayer.SEMANTIC,
    MemoryKind.STRATEGY: MemoryLayer.SEMANTIC,
    MemoryKind.LONG: MemoryLayer.SEMANTIC,
}

_LAYER_TO_KINDS: dict[MemoryLayer, tuple[MemoryKind, ...]] = {
    MemoryLayer.WORKING: (MemoryKind.SHORT,),
    MemoryLayer.EPISODIC: (
        MemoryKind.TRADE,
        MemoryKind.EXPERIENCE,
        MemoryKind.REFLECTION,
    ),
    MemoryLayer.SEMANTIC: (
        MemoryKind.RESEARCH,
        MemoryKind.STRATEGY,
        MemoryKind.LONG,
    ),
}

# Preferred kind when writing to a layer without an explicit kind
_LAYER_DEFAULT_KIND: dict[MemoryLayer, MemoryKind] = {
    MemoryLayer.WORKING: MemoryKind.SHORT,
    MemoryLayer.EPISODIC: MemoryKind.REFLECTION,
    MemoryLayer.SEMANTIC: MemoryKind.LONG,
}


def kind_to_layer(kind: MemoryKind) -> MemoryLayer:
    return _KIND_TO_LAYER[kind]


def layer_to_kinds(layer: MemoryLayer) -> tuple[MemoryKind, ...]:
    return _LAYER_TO_KINDS[layer]


def default_kind_for_layer(layer: MemoryLayer) -> MemoryKind:
    return _LAYER_DEFAULT_KIND[layer]
