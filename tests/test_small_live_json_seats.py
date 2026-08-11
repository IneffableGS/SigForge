"""Stage 0 finding: small_live JSON council seats must load (trend_follower /
funding_carry / onchain_flow) - verbatim definitions under config/small_live/agents."""

from __future__ import annotations

from sigforge.layer4_decision.json_agents.loader import (
    list_agent_ids,
    load_agent_definition,
)


def test_small_live_json_seats_present() -> None:
    ids = list_agent_ids("config/small_live/agents")
    assert {"trend_follower", "funding_carry", "onchain_flow"} <= set(ids)


def test_small_live_json_seats_load_and_match_ids() -> None:
    for seat in ("trend_follower", "funding_carry", "onchain_flow"):
        defn = load_agent_definition(seat, "config/small_live/agents")
        assert defn.id == seat
        assert defn.enabled is True
        assert defn.engine == "rule"
