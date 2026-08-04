"""B1-I4a/I4b: Research Agent generator core + LLM adapter tests."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, validate_draft_contract
from sigforge.layer7_evolution.alpha.lineage import LineageBasis
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.research_agent import (
    GENERATOR_VERSION,
    LLM_GENERATOR_VERSION,
    PANEL_SOURCE_POOL,
    RULE_GENERATOR_VERSION,
    GeneratorProvenance,
    MemoryInjection,
    generate_drafts,
    inject_memory,
    rule_generate,
)
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

_ALLOWED_DRAFT_KEYS = {
    "draft_id", "source", "source_type", "expected_direction", "effective_regime",
    "falsifiable_ic_range", "invalidation_condition", "description", "name",
    "rationale", "author_of_record", "symbol", "provenance", "extends_prior",
    "human_override", "lineage", "context", "review_state", "review_reason",
    "gate_verdicts", "machine_generated_provenance", "human_approved_provenance",
}


def _directive(**overrides) -> ResearchDirective:
    values = {"symbols": ["BTC/USDT"], "budget": 8}
    values.update(overrides)
    return ResearchDirective(**values)


def _killed_memories(tmp_path: Path) -> list:
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    registry.update_status(
        "H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed"
    )
    return build_memory_view(registry)


class TestGeneratorRule:
    def test_replay_same_directive_and_seed(self):
        directive = _directive()
        first = rule_generate(directive, memories=[], seed=42)
        second = rule_generate(directive, memories=[], seed=42)
        assert first
        assert [d.to_dict() for d in first] == [d.to_dict() for d in second]

    def test_seed_changes_output(self):
        directive = _directive()
        first = rule_generate(directive, memories=[], seed=42)
        second = rule_generate(directive, memories=[], seed=43)
        assert [d.to_dict() for d in first] != [d.to_dict() for d in second]

    def test_outputs_contract_valid_with_lineage(self):
        directive = _directive()
        for draft in rule_generate(directive, memories=[], seed=42):
            assert validate_draft_contract(draft).ok
            assert draft.lineage is not None
            assert draft.lineage.basis in set(directive.allowed_lineage)
            assert draft.provenance

    def test_budget_respected(self):
        directive = _directive(budget=3)
        drafts = rule_generate(directive, memories=[], seed=42)
        assert len(drafts) <= 3

    def test_death_ledger_injection(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        directive = _directive(sources=["ob_imbalance"], budget=20)
        drafts = rule_generate(directive, memories, seed=11)
        refs = [d for d in drafts if d.lineage and d.lineage.ref_hypothesis_id == "H02"]
        assert refs
        assert {d.lineage.basis for d in refs} <= {
            LineageBasis.EXTENDS_PRIOR, LineageBasis.COUNTER_HYPOTHESIS,
        }
        injection = inject_memory(memories)
        assert any(c.hypothesis_id == "H02" for c in injection.death_causes)


    def test_school_passthrough_to_drafts(self):
        directive = _directive(school="school_macro")
        drafts = rule_generate(directive, memories=[], seed=42)
        assert drafts
        assert all(d.school == "school_macro" for d in drafts)


class TestGeneratorProvenance:
    def test_three_elements_on_rule_path(self):
        directive = _directive()
        draft = rule_generate(directive, memories=[], seed=7)[0]
        provenance = GeneratorProvenance.from_line(draft.provenance[0])
        assert provenance.generator_version == RULE_GENERATOR_VERSION
        assert provenance.directive_hash == directive.directive_hash()
        assert provenance.seed == 7
        assert provenance.path == "rule"
        assert provenance.input_digest

    def test_generator_version_contract(self):
        assert GENERATOR_VERSION.startswith("research_agent.")
        assert RULE_GENERATOR_VERSION.startswith("research_agent.")
        assert LLM_GENERATOR_VERSION.startswith("research_agent.")
        assert RULE_GENERATOR_VERSION != LLM_GENERATOR_VERSION

    def test_from_line_roundtrip(self):
        directive = _directive()
        draft = rule_generate(directive, memories=[], seed=9)[0]
        line = draft.provenance[0]
        provenance = GeneratorProvenance.from_line(line)
        assert provenance.to_line() == line


class TestGeneratorDataInjectionBound:
    def test_empty_sources_use_bounded_panel_pool(self):
        drafts = rule_generate(_directive(), memories=[], seed=42)
        assert drafts
        for draft in drafts:
            assert draft.source in PANEL_SOURCE_POOL
            assert draft.source in set(PANEL_SOURCE_POOL)  # no expansion

    def test_directive_whitelist_is_binding(self):
        whitelist = ("funding_zscore", "liq_bias")
        drafts = rule_generate(_directive(sources=list(whitelist)), memories=[], seed=42)
        assert drafts
        assert {d.source for d in drafts} <= set(whitelist)

    def test_memory_injection_enumerable(self, tmp_path: Path):
        memories = _killed_memories(tmp_path)
        injection = inject_memory(memories)
        assert isinstance(injection, MemoryInjection)
        assert set(injection.to_dict().keys()) == {
            "known_sources", "known_contexts", "death_causes",
        }
        assert len(injection.known_sources) <= len(memories)

    def test_no_new_v1_fields(self):
        for draft in rule_generate(_directive(), memories=[], seed=42):
            keys = set(draft.to_dict().keys())
            assert keys <= _ALLOWED_DRAFT_KEYS
            # five V1 elements always present
            for element in (
                "source", "expected_direction", "effective_regime",
                "falsifiable_ic_range", "invalidation_condition",
            ):
                assert element in keys

    def test_rule_path_no_llm_or_network(self, monkeypatch):
        import sigforge.intelligence.llm_client as llm_client

        def boom(*args, **kwargs):
            raise AssertionError("rule path must not touch LLM/network")

        monkeypatch.setattr(llm_client, "llm_configured", boom)
        monkeypatch.setattr(llm_client, "create_chat_client", boom)
        drafts = rule_generate(_directive(), memories=[], seed=42)
        assert drafts


class _MockChatClient:
    def __init__(self, payload: str):
        self.payload = payload
        self.calls = 0

    async def chat(self, *, system, user, max_tokens=800, temperature=None) -> str:
        self.calls += 1
        return self.payload


class TestGeneratorLlmMock:
    def _valid_item(self, **overrides) -> dict:
        item = {
            "source": "funding_zscore",
            "expected_direction": "short",
            "effective_regime": "all",
            "context": "",
            "falsifiable_ic_range": [-0.02, 0.02],
            "invalidation_condition": "IC positive for 200+ samples in all",
            "name": "funding short",
            "description": "",
            "rationale": "",
            "lineage": {"basis": "NEW_SOURCE"},
        }
        item.update(overrides)
        return item

    def test_mock_contract_output(self):
        payload = json.dumps([
            self._valid_item(),
            self._valid_item(
                source="funding_zscore",
                expected_direction="long",
                context="high_volatility",
                lineage={"basis": "CONDITIONING", "evidence": "vol filter"},
            ),
        ])
        client = _MockChatClient(payload)
        drafts = asyncio.run(generate_drafts(
            _directive(), memories=[], seed=7, use_llm=True, llm_client=client,
        ))
        assert client.calls == 1
        assert len(drafts) == 2
        for draft in drafts:
            assert validate_draft_contract(draft).ok
            assert draft.lineage is not None
            provenance = GeneratorProvenance.from_line(draft.provenance[0])
            assert provenance.path == "llm"
            assert provenance.generator_version == LLM_GENERATOR_VERSION
            assert provenance.directive_hash == _directive().directive_hash()
            assert provenance.seed == 7

    def test_invalid_llm_drafts_dropped(self):
        payload = json.dumps([
            self._valid_item(expected_direction="sideways"),          # bad direction
            self._valid_item(lineage=None),                            # no lineage
            self._valid_item(falsifiable_ic_range=None),               # bad range
            self._valid_item(),                                        # valid
        ])
        client = _MockChatClient(payload)
        drafts = asyncio.run(generate_drafts(
            _directive(), memories=[], seed=7, use_llm=True, llm_client=client,
        ))
        assert len(drafts) == 1
        assert drafts[0].expected_direction == "short"

    def test_llm_output_does_not_bypass_g3(self):
        # NEW_SOURCE proposing a source already known -> dropped by lineage check.
        payload = json.dumps([
            self._valid_item(source="funding_zscore", lineage={"basis": "NEW_SOURCE"}),
        ])
        from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
        from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

        lifecycle = LifecycleLedger(":memory:")
        registry = HypothesisRegistry(ledger=lifecycle)
        memories = build_memory_view(registry)  # funding_zscore is a builtin (known)
        client = _MockChatClient(payload)
        drafts = asyncio.run(generate_drafts(
            _directive(), memories=memories, seed=7, use_llm=True, llm_client=client,
        ))
        assert drafts == []

    def test_garbage_llm_output_returns_empty(self):
        client = _MockChatClient("not json at all")
        drafts = asyncio.run(generate_drafts(
            _directive(), memories=[], seed=7, use_llm=True, llm_client=client,
        ))
        assert drafts == []


class TestGeneratorLlmFallback:
    def test_unconfigured_falls_back_to_rule(self, monkeypatch):
        import sigforge.intelligence.llm_client as llm_client

        monkeypatch.setattr(llm_client, "llm_configured", lambda settings=None: False)
        drafts = asyncio.run(generate_drafts(_directive(), memories=[], seed=7, use_llm=True))
        assert drafts
        assert all(
            GeneratorProvenance.from_line(d.provenance[0]).path == "rule"
            for d in drafts
        )

    def test_client_none_falls_back_to_rule(self, monkeypatch):
        import sigforge.intelligence.llm_client as llm_client

        monkeypatch.setattr(llm_client, "llm_configured", lambda settings=None: True)
        monkeypatch.setattr(llm_client, "create_chat_client", lambda settings=None, **kw: None)
        drafts = asyncio.run(generate_drafts(_directive(), memories=[], seed=7, use_llm=True))
        assert drafts
        assert all(
            GeneratorProvenance.from_line(d.provenance[0]).path == "rule"
            for d in drafts
        )

    def test_use_llm_false_always_rule(self):
        drafts = asyncio.run(generate_drafts(_directive(), memories=[], seed=7, use_llm=False))
        assert drafts
        assert all(
            GeneratorProvenance.from_line(d.provenance[0]).path == "rule"
            for d in drafts
        )
