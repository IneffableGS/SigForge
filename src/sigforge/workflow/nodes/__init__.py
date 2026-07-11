from __future__ import annotations

from sigforge.workflow.nodes.alpha_gate import run as run_alpha_gate
from sigforge.workflow.nodes.bridge_paper import run as run_bridge_paper
from sigforge.workflow.nodes.council import run as run_council
from sigforge.workflow.nodes.fetch import run as run_fetch_snapshot
from sigforge.workflow.nodes.forecast import run as run_forecast
from sigforge.workflow.nodes.research import run as run_research
from sigforge.workflow.nodes.scenario import run as run_scenario
from sigforge.workflow.registry import NodeRegistry


def build_default_registry() -> NodeRegistry:
    reg = NodeRegistry()
    reg.register("fetch_snapshot", run_fetch_snapshot)
    reg.register("forecast", run_forecast)
    reg.register("research", run_research)
    reg.register("scenario", run_scenario)
    reg.register("council", run_council)
    reg.register("alpha_gate", run_alpha_gate)
    reg.register("bridge_paper", run_bridge_paper)
    return reg


__all__ = ["build_default_registry"]
