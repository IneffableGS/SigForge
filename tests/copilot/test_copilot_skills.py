"""Copilot skills: loader, step markers and the read_skill tool (P3 Task 5)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from sigforge.application.copilot.skills import load_skills, skill_text
from sigforge.application.copilot.tools import (
    ALLOWED_TOOL_NAMES,
    CopilotContext,
    build_tool_registry,
)

GOLDEN = Path(__file__).resolve().parents[1] / "characterization" / "golden" / "cli_commands.json"
MARKER = re.compile(r"`(tool|cli): ([^`]+)`")


def test_three_skills_load():
    assert set(load_skills()) == {"factor-research", "evidence-review", "system-health"}


def test_every_step_has_one_valid_marker():
    sf_commands = set(json.loads(GOLDEN.read_text(encoding="utf-8"))["sf"])
    for skill in load_skills().values():
        assert skill.steps
        for step in skill.steps:
            assert step.endswith("`"), step
            markers = MARKER.findall(step)
            assert len(markers) == 1, step
            kind, value = markers[0]
            if kind == "tool":
                assert value in ALLOWED_TOOL_NAMES, step
            else:
                tokens = value.split()
                assert tokens[0] in {"sf", "python"}, step
                if tokens[0] == "sf":
                    assert tokens[1] in sf_commands, step


def test_factor_research_drafting_is_checkpointed():
    steps = load_skills()["factor-research"].steps
    draft = next(i for i, s in enumerate(steps) if "tool: draft_hypotheses" in s)
    # The draft step IS the checkpoint: the engine pauses it for human confirmation.
    assert "[CHECKPOINT]" in steps[draft]
    assert not any("[CHECKPOINT]" in s for s in steps[:draft])


def test_every_draft_write_step_is_a_checkpoint():
    registry = build_tool_registry()
    for skill in load_skills().values():
        for step in skill.steps:
            kind, value = MARKER.findall(step)[0]
            if kind == "tool" and registry[value].risk.value == "draft_write":
                assert "[CHECKPOINT]" in step, step


def test_system_health_is_cli_only():
    for step in load_skills()["system-health"].steps:
        assert "`cli: " in step


def test_skill_bodies_are_safe_and_footed():
    for skill in load_skills().values():
        assert "approve" not in skill.body.lower()
        assert skill.body.splitlines()[-1].startswith("本 copilot 不能审批")
        assert not re.search(r"(?i)icir\s*[>≥]", skill.body)


def test_read_skill_tool_returns_body():
    ctx = CopilotContext(data_dir=Path("."))
    res = build_tool_registry()["read_skill"].run(ctx, {"name": "factor-research"})
    assert res.status == "ok"
    assert res.data["body"] == skill_text("factor-research")


def test_read_skill_unknown_is_domain_error():
    ctx = CopilotContext(data_dir=Path("."))
    res = build_tool_registry()["read_skill"].run(ctx, {"name": "nope"})
    assert res.status == "domain_error"
    assert skill_text("nope") is None


def test_every_skill_prompt_has_checkpoint_rule_and_no_approve():
    from sigforge.application.copilot.prompt import CHECKPOINT_RULE, build_prompt

    assert "[CHECKPOINT]" in CHECKPOINT_RULE
    for name in load_skills():
        system, _ = build_prompt(build_tool_registry(), skill_text(name), [])
        assert "approve" not in system.lower(), name
        assert CHECKPOINT_RULE in system, name


def test_checkpoint_rule_calls_draft_write_marker_otherwise_stops():
    from sigforge.application.copilot.prompt import CHECKPOINT_RULE

    rule = CHECKPOINT_RULE.lower()
    # A draft_write marker is called: the engine's confirmation pause is the checkpoint.
    assert "draft_write" in rule
    assert "call that tool" in rule
    assert "confirmation" in rule
    # Any other checkpoint ends with a final answer and does not run its marker.
    assert "any other [checkpoint]" in rule
    assert "final answer" in rule
    assert "do not call" in rule


def test_every_skill_prompt_has_cli_rule():
    from sigforge.application.copilot.prompt import CLI_RULE, build_prompt

    rule = CLI_RULE.lower()
    assert "`cli:" in rule
    assert "cannot run" in rule
    assert "must not state or guess" in rule
    assert "for the human to run" in rule
    for name in load_skills():
        system, _ = build_prompt(build_tool_registry(), skill_text(name), [])
        assert CLI_RULE in system, name
        assert "approve" not in system.lower(), name
