"""B1-I4a/I4b: Research Agent generator core + LLM adapter (Q6 contract-level determinism).

Rule path is the deterministic core: the same (directive hash, seed) replays
the same drafts. Memory injection (death ledger + known sources/contexts) and
the bounded panel pool are pinned per round (enumerable, no bloat). Every
draft carries provenance with the three-element contract:
generator_version + directive_hash + seed (ADR-0501 AD-3 / Q6).

The LLM path (I4b) reuses create_chat_client / llm_configured; without a
configured client it silently falls back to the rule path. LLM output is never
trusted or memorized before V1 + lineage validation: drafts failing contract /
lineage checks are dropped here (G1-G3 pre-filter), and the full G1-G4
elimination pipeline runs in P4.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.canonical import content_hash
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, validate_draft_contract
from sigforge.layer7_evolution.alpha.lineage import (
    ProvenanceRef,
    LineageBasis,
    ResearchLineage,
    lineage_required,
    validate_lineage,
)
from sigforge.layer7_evolution.alpha.memory import (
    DeathCause,
    HypothesisMemory,
    death_ledger,
    known_contexts,
    known_sources,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

GENERATOR_VERSION = "research_agent.v0.1"
RULE_GENERATOR_VERSION = "research_agent.rule.v0.1"
LLM_GENERATOR_VERSION = "research_agent.llm.v0.1"

# Bounded panel column subset the rule path may propose (pinned, enumerable).
# A subset of ALL_FACTOR_IDS (layer2_factor.registry); never grows at runtime.
PANEL_SOURCE_POOL: tuple[str, ...] = (
    "funding_zscore",
    "return_7d",
    "rsi_14",
    "volatility_20d",
    "oi_change_24h",
    "long_short_ratio",
    "liq_bias",
    "macro_news_sentiment",
)

_DIRECTIONS = ("long", "short")
_RANGE_WIDTHS = (0.015, 0.02, 0.025)
_DEFAULT_SYMBOL = "BTC/USDT"
_LLM_SYSTEM_PROMPT = "You are a falsifiable alpha research assistant. JSON only."


@dataclass(frozen=True)
class GeneratorProvenance:
    """Provenance three-element contract (Q6): version + directive hash + seed."""

    generator_version: str
    directive_hash: str
    seed: int
    path: Literal["rule", "llm"] = "rule"
    input_digest: str = ""

    def to_line(self) -> str:
        return json.dumps(
            {
                "generator_version": self.generator_version,
                "directive_hash": self.directive_hash,
                "seed": int(self.seed),
                "path": self.path,
                "input_digest": self.input_digest,
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @classmethod
    def from_line(cls, line: str) -> "GeneratorProvenance":
        payload = json.loads(line)
        return cls(
            generator_version=str(payload["generator_version"]),
            directive_hash=str(payload["directive_hash"]),
            seed=int(payload["seed"]),
            path=str(payload.get("path", "rule")),  # type: ignore[arg-type]
            input_digest=str(payload.get("input_digest", "")),
        )


@dataclass(frozen=True)
class MemoryInjection:
    """Pinned Memory projection injected into one generation round (read-only)."""

    known_sources: frozenset[str]
    known_contexts: frozenset[str]
    death_causes: tuple[DeathCause, ...]

    def to_dict(self) -> dict:
        return {
            "known_sources": sorted(self.known_sources),
            "known_contexts": sorted(self.known_contexts),
            "death_causes": [c.to_dict() for c in self.death_causes],
        }


def inject_memory(memories: list[HypothesisMemory]) -> MemoryInjection:
    """Build the read-only Memory projection (death ledger + known pools)."""
    return MemoryInjection(
        known_sources=frozenset(known_sources(memories)),
        known_contexts=frozenset(known_contexts(memories)),
        death_causes=tuple(death_ledger(memories)),
    )


def _input_digest(injection: MemoryInjection, panel_pool: tuple[str, ...]) -> str:
    payload = {**injection.to_dict(), "panel_pool": list(panel_pool)}
    return content_hash(payload)


def _default_seed(directive: "ResearchDirective") -> int:
    return int(directive.directive_hash(), 16) % (2**32)


def _source_pool(directive: "ResearchDirective") -> tuple[str, ...]:
    """Directive whitelist or the bounded panel pool (pinned, enumerable)."""
    if directive.sources:
        return tuple(dict.fromkeys(directive.sources))
    return PANEL_SOURCE_POOL


def _candidate_params(
    directive: "ResearchDirective",
    memories: list[HypothesisMemory],
    injection: MemoryInjection,
) -> list[dict]:
    """Deterministic bounded candidate space (ordered; seeded shuffle later).

    Rule-feasible lineages: OVERRIDE_PRIOR is excluded (it requires a human
    approval basis the machine cannot fabricate). CONDITIONING targets sources
    that are known but not dead, keeping G4 collisions out of the candidate
    space; EXTENDS / COUNTER reference killed hypotheses by design.
    """
    sources = _source_pool(directive)
    contexts = tuple(directive.contexts) if directive.contexts else ()
    allowed = set(directive.allowed_lineage)
    killed = [m for m in memories if m.current_status == "killed"]
    killed_sources = {m.hypothesis.source for m in killed}

    params: list[dict] = []
    if LineageBasis.NEW_SOURCE in allowed:
        for src in sources:
            if src in injection.known_sources:
                continue
            for direction in _DIRECTIONS:
                params.append(
                    {
                        "basis": LineageBasis.NEW_SOURCE,
                        "source": src,
                        "direction": direction,
                        "regime": "all",
                        "context": "",
                    }
                )
    if LineageBasis.CONDITIONING in allowed and contexts:
        cond = contexts[0]
        for src in sources:
            if src in injection.known_sources and src not in killed_sources:
                params.append(
                    {
                        "basis": LineageBasis.CONDITIONING,
                        "source": src,
                        "direction": "long",
                        "regime": "all",
                        "context": cond,
                    }
                )
    if LineageBasis.NEW_CONTEXT in allowed and contexts:
        fresh = [c for c in contexts if c not in injection.known_contexts]
        if fresh and sources:
            collision_free = [s for s in sources if s not in killed_sources]
            src = collision_free[0] if collision_free else sources[0]
            params.append(
                {
                    "basis": LineageBasis.NEW_CONTEXT,
                    "source": src,
                    "direction": "long",
                    "regime": "all",
                    "context": fresh[0],
                }
            )
    for m in killed:
        if m.hypothesis.source not in sources:
            continue
        base_dir = m.hypothesis.expected_direction
        if LineageBasis.EXTENDS_PRIOR in allowed:
            params.append(
                {
                    "basis": LineageBasis.EXTENDS_PRIOR,
                    "source": m.hypothesis.source,
                    "direction": base_dir,
                    "regime": m.hypothesis.effective_regime,
                    "context": contexts[0] if contexts else "",
                    "ref": m.hypothesis_id,
                }
            )
        if LineageBasis.COUNTER_HYPOTHESIS in allowed:
            params.append(
                {
                    "basis": LineageBasis.COUNTER_HYPOTHESIS,
                    "source": m.hypothesis.source,
                    "direction": "short" if base_dir == "long" else "long",
                    "regime": m.hypothesis.effective_regime,
                    "context": "",
                    "ref": m.hypothesis_id,
                }
            )
    return params


def _build_draft(
    params: dict,
    *,
    index: int,
    directive: "ResearchDirective",
    seed: int,
    rng: random.Random,
    injection: MemoryInjection,
    path: Literal["rule", "llm"],
    machine_provenance: tuple[ProvenanceRef, ...] = (),
) -> DraftHypothesis:
    dh = directive.directive_hash()
    width = rng.choice(_RANGE_WIDTHS)
    lo, hi = -width, width
    regime = params["regime"]
    ctx = params.get("context", "")
    label = ctx or regime or "all"
    invalidation = f"IC outside [{lo},{hi}] for 200+ samples in {label}"
    basis = params["basis"]
    lineage = ResearchLineage(
        basis=basis,
        ref_hypothesis_id=params.get("ref"),
        evidence="",
    )
    symbols = directive.symbols
    symbol = symbols[index % len(symbols)] if symbols else _DEFAULT_SYMBOL
    provenance = GeneratorProvenance(
        generator_version=RULE_GENERATOR_VERSION if path == "rule" else LLM_GENERATOR_VERSION,
        directive_hash=dh,
        seed=seed,
        path=path,
        input_digest=_input_digest(injection, _source_pool(directive)),
    ).to_line()
    return DraftHypothesis(
        draft_id=f"DR-{dh[:8]}-{seed}-{index:03d}",
        source=params["source"],
        expected_direction=params["direction"],
        effective_regime=regime,
        falsifiable_ic_range=(lo, hi),
        invalidation_condition=invalidation,
        description=f"{params['source']} candidate ({basis.value})",
        name=f"{params['source']} {basis.value.lower()} #{index:03d}",
        rationale="deterministic rule generation from directive",
        symbol=symbol,
        provenance=(provenance,),
        machine_generated_provenance=machine_provenance,
        lineage=lineage,
        context=ctx,
        school=directive.school,
    )


def _pick_machine_provenance(
    memories: list["HypothesisMemory"],
    *,
    cycle_id: str,
) -> tuple[ProvenanceRef, ...]:
    """ADR-0512 AD-2 / ?? 2: deterministic research-motivation reference.

    Tie-breaker (hard-coded): recent killed -> latest terminal created_at ->
    hypothesis_id ascending. decision_reference locates the referenced
    hypothesis' terminal lifecycle event (a real, resolvable object).
    Empty when no terminal verdict exists (cycle-1 first round has no
    reference obligation).
    """
    from datetime import datetime

    terminals = [
        m for m in memories
        if m.current_status in ("passed", "killed") and m.lifecycle
    ]
    if not terminals:
        return ()

    def _epoch(ts: str) -> float:
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0

    best = sorted(
        terminals,
        key=lambda m: (
            0 if m.current_status == "killed" else 1,
            -_epoch(m.lifecycle[-1].timestamp),
            m.hypothesis_id,
        ),
    )[0]
    terminal = best.lifecycle[-1]
    return (
        ProvenanceRef(
            cycle_id=cycle_id,
            hypothesis_id=best.hypothesis_id,
            verdict=best.current_status,
            decision_reference=f"terminal:{best.hypothesis_id}:{terminal.timestamp}",
        ),
    )


def rule_generate(
    directive: "ResearchDirective",
    memories: list[HypothesisMemory],
    *,
    seed: int | None = None,
    budget: int | None = None,
) -> list[DraftHypothesis]:
    """Deterministic rule-path generation (no network, no LLM)."""
    seed = seed if seed is not None else _default_seed(directive)
    budget = budget if budget is not None else int(directive.budget)
    rng = random.Random(seed)
    injection = inject_memory(memories)
    params = _candidate_params(directive, memories, injection)
    rng.shuffle(params)
    selected = params[:budget]
    machine_provenance = _pick_machine_provenance(
        memories, cycle_id=directive.reference_cycle
    )
    return [
        _build_draft(
            p,
            index=i,
            directive=directive,
            seed=seed,
            rng=rng,
            injection=injection,
            path="rule",
            machine_provenance=(
                machine_provenance if p["basis"] == LineageBasis.NEW_SOURCE else ()
            ),
        )
        for i, p in enumerate(selected)
    ]


def _passes_contract_and_lineage(
    draft: DraftHypothesis,
    injection: MemoryInjection,
) -> bool:
    """G1 + lineage-required + G3 pre-filter (full G1-G4 runs in P4)."""
    if not validate_draft_contract(draft).ok:
        return False
    if not lineage_required(draft.lineage).ok:
        return False
    verdict = validate_lineage(
        draft.lineage,
        source=draft.source,
        context=draft.context,
        known_sources=injection.known_sources,
        known_contexts=injection.known_contexts,
    )
    return verdict.ok


def _extract_json_array(raw: str) -> list | None:
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except (ValueError, TypeError):
        return None
    return payload if isinstance(payload, list) else None


def _lineage_from_item(item: dict) -> ResearchLineage | None:
    raw = item.get("lineage")
    if not isinstance(raw, dict):
        return None
    try:
        basis = LineageBasis(str(raw.get("basis", "")))
    except ValueError:
        return None
    return ResearchLineage(
        basis=basis,
        ref_hypothesis_id=raw.get("ref_hypothesis_id"),
        evidence=str(raw.get("evidence", "")),
    )


def _draft_from_llm_item(
    item: dict,
    *,
    index: int,
    directive: "ResearchDirective",
    seed: int,
    machine_provenance: tuple[ProvenanceRef, ...] = (),
    injection: MemoryInjection,
) -> DraftHypothesis | None:
    rng_raw = item.get("falsifiable_ic_range")
    if not isinstance(rng_raw, list) or len(rng_raw) != 2:
        return None
    try:
        lo, hi = float(rng_raw[0]), float(rng_raw[1])
    except (TypeError, ValueError):
        return None
    source = str(item.get("source", ""))
    if not source:
        return None
    lineage = _lineage_from_item(item)
    if lineage is None:
        return None
    dh = directive.directive_hash()
    symbols = directive.symbols
    symbol = symbols[index % len(symbols)] if symbols else _DEFAULT_SYMBOL
    provenance = GeneratorProvenance(
        generator_version=LLM_GENERATOR_VERSION,
        directive_hash=dh,
        seed=seed,
        path="llm",
        input_digest=_input_digest(injection, _source_pool(directive)),
    ).to_line()
    return DraftHypothesis(
        draft_id=f"DR-{dh[:8]}-{seed}-{index:03d}",
        source=source,
        expected_direction=str(item.get("expected_direction", "")),
        effective_regime=str(item.get("effective_regime", "all")),
        falsifiable_ic_range=(lo, hi),
        invalidation_condition=str(item.get("invalidation_condition", "")),
        description=str(item.get("description", "")),
        name=str(item.get("name", "")),
        rationale=str(item.get("rationale", "")),
        symbol=symbol,
        provenance=(provenance,),
        machine_generated_provenance=machine_provenance,
        lineage=lineage,
        context=str(item.get("context", "")),
        school=directive.school,
    )


def _build_llm_prompt(
    directive: "ResearchDirective",
    injection: MemoryInjection,
    pool: tuple[str, ...],
) -> str:
    lines = [
        "Propose up to " + str(int(directive.budget)) + " falsifiable alpha hypotheses.",
        "symbols: " + (", ".join(directive.symbols) or "default"),
        "allowed sources: " + ", ".join(pool),
        "contexts: " + (", ".join(directive.contexts) or "regime only"),
        "known sources (avoid for NEW_SOURCE lineage): "
        + (", ".join(sorted(injection.known_sources)) or "(none)"),
        "known contexts: " + (", ".join(sorted(injection.known_contexts)) or "(none)"),
        "allowed lineage codes: "
        + ", ".join(b.value for b in directive.allowed_lineage),
    ]
    deaths = injection.death_causes
    if deaths:
        lines.append("death ledger:")
        for cause in deaths[:20]:
            lines.append(
                "  - " + cause.hypothesis_id + " " + cause.source + "/"
                + cause.effective_regime + " reason=" + cause.reason_primary
            )
    lines.append(
        "Return a JSON array. Each item: "
        '{"source": str, "expected_direction": "long|short|neutral", '
        '"effective_regime": str, "context": str, "falsifiable_ic_range": [lo, hi], '
        '"invalidation_condition": str, "name": str, "description": str, '
        '"rationale": str, '
        '"lineage": {"basis": "NEW_SOURCE|NEW_CONTEXT|EXTENDS_PRIOR|COUNTER_HYPOTHESIS|'
        'CONDITIONING|OVERRIDE_PRIOR", "ref_hypothesis_id": str|null, "evidence": str}}'
    )
    return "\n".join(lines)


async def _llm_generate(
    client: object,
    directive: "ResearchDirective",
    memories: list[HypothesisMemory],
    *,
    seed: int,
    budget: int,
) -> list[DraftHypothesis]:
    injection = inject_memory(memories)
    pool = _source_pool(directive)
    prompt = _build_llm_prompt(directive, injection, pool)
    try:
        raw = await client.chat(  # type: ignore[union-attr]
            system=_LLM_SYSTEM_PROMPT,
            user=prompt,
            max_tokens=1200,
            temperature=0.2,
        )
    except Exception:
        return []
    payload = _extract_json_array(raw)
    if payload is None:
        return []
    drafts: list[DraftHypothesis] = []
    for index, item in enumerate(payload[:budget]):
        if not isinstance(item, dict):
            continue
        machine_provenance = ()
        lineage = _lineage_from_item(item)
        if lineage is not None and lineage.basis == LineageBasis.NEW_SOURCE:
            machine_provenance = _pick_machine_provenance(
                memories, cycle_id=directive.reference_cycle
            )
        draft = _draft_from_llm_item(
            item, index=index, directive=directive, seed=seed, injection=injection,
            machine_provenance=machine_provenance,
        )
        if draft is None:
            continue
        drafts.append(draft)
    return [
        d for d in drafts if _passes_contract_and_lineage(d, injection)
    ]


async def generate_drafts(
    directive: "ResearchDirective",
    *,
    memories: list[HypothesisMemory],
    seed: int | None = None,
    use_llm: bool = True,
    llm_client: object | None = None,
    budget: int | None = None,
) -> list[DraftHypothesis]:
    """Entry point: directive -> injected drafts (rule core; LLM with fallback).

    - use_llm=False, or no configured/available client -> deterministic rule path.
    - LLM path: output passes the G1 + lineage pre-filter before it is returned;
      invalid drafts are dropped (never trusted raw, never memorized).
    """
    seed = seed if seed is not None else _default_seed(directive)
    budget = budget if budget is not None else int(directive.budget)
    if not use_llm:
        return rule_generate(directive, memories, seed=seed, budget=budget)
    client = llm_client
    if client is None:
        try:
            from sigforge.intelligence.llm_client import create_chat_client, llm_configured

            if llm_configured():
                client = create_chat_client()
        except Exception:
            client = None
    if client is None:
        return rule_generate(directive, memories, seed=seed, budget=budget)
    return await _llm_generate(client, directive, memories, seed=seed, budget=budget)
