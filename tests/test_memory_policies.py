"""WP-M5.2: Memory Read/Write Policy (C-M5-10 / C-M5-20b)."""

from __future__ import annotations

import pytest

from sigforge.contracts.research import ResearchEvidence
from sigforge.layer6_memory.kind_map import kind_to_layer, layer_to_kinds
from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.policy import MemoryPolicyError, assert_read_allowed, assert_write_allowed
from sigforge.layer6_memory.schema import MemoryKind


def test_kind_layer_mapping_unique():
    assert kind_to_layer(MemoryKind.SHORT) is MemoryLayer.WORKING
    assert kind_to_layer(MemoryKind.EXPERIENCE) is MemoryLayer.EPISODIC
    assert kind_to_layer(MemoryKind.REFLECTION) is MemoryLayer.EPISODIC
    assert kind_to_layer(MemoryKind.RESEARCH) is MemoryLayer.SEMANTIC
    assert kind_to_layer(MemoryKind.STRATEGY) is MemoryLayer.SEMANTIC
    assert kind_to_layer(MemoryKind.LONG) is MemoryLayer.SEMANTIC
    assert MemoryKind.SHORT in layer_to_kinds(MemoryLayer.WORKING)
    assert MemoryKind.REFLECTION in layer_to_kinds(MemoryLayer.EPISODIC)


def test_write_policy_runtime_working_ok():
    assert_write_allowed(MemoryLayer.WORKING, caller_role="runtime")


def test_write_policy_agent_semantic_rejected():
    with pytest.raises(MemoryPolicyError, match="Semantic"):
        assert_write_allowed(MemoryLayer.SEMANTIC, caller_role="agent")


def test_write_policy_runtime_episodic_rejected():
    with pytest.raises(MemoryPolicyError, match="Episodic"):
        assert_write_allowed(MemoryLayer.EPISODIC, caller_role="runtime")


def test_write_policy_evaluation_episodic_ok():
    assert_write_allowed(MemoryLayer.EPISODIC, caller_role="evaluation")
    assert_write_allowed(MemoryLayer.EPISODIC, caller_role="reflector")
    assert_write_allowed(MemoryLayer.EPISODIC, caller_role="outcome")


def test_write_policy_evolution_semantic_ok():
    assert_write_allowed(MemoryLayer.SEMANTIC, caller_role="evolution")
    assert_write_allowed(MemoryLayer.SEMANTIC, caller_role="evaluation")


def test_read_policy_working_requires_session():
    with pytest.raises(MemoryPolicyError, match="session"):
        assert_read_allowed(MemoryLayer.WORKING, caller_role="runtime", session_id=None)


def test_read_policy_semantic_is_context_not_fact():
    # allowed as context read
    assert_read_allowed(MemoryLayer.SEMANTIC, caller_role="runtime", session_id="s1")
    # MemoryKind.RESEARCH storage tag ≠ ResearchEvidence contract type
    assert MemoryKind.RESEARCH is not ResearchEvidence
    assert MemoryKind.RESEARCH.value == "research"
    assert ResearchEvidence.__name__ == "ResearchEvidence"


def test_read_policy_episodic_requires_permission_scope():
    with pytest.raises(MemoryPolicyError, match="permission"):
        assert_read_allowed(
            MemoryLayer.EPISODIC,
            caller_role="runtime",
            session_id="s1",
            allowed_symbols=frozenset({"ETH/USDT"}),
            symbol="BTC/USDT",
        )
    assert_read_allowed(
        MemoryLayer.EPISODIC,
        caller_role="runtime",
        session_id="s1",
        allowed_symbols=frozenset({"BTC/USDT"}),
        symbol="BTC/USDT",
    )
