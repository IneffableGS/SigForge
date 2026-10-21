"""Copilot prompt builder (P3): tool catalogue + rules, transcript as JSON lines.

Pure: no I/O, no clock reads. Only tools in the given registry are listed, so
the model is never told about anything outside the research-only tool set.
"""

from __future__ import annotations

import json

from sigforge.application.copilot.session import Turn
from sigforge.application.copilot.tools import CopilotTool

CHECKPOINT_RULE = (
    "At a skill step marked [CHECKPOINT], stop: return a final answer summarising for the human; "
    "do not call the tool or command named on that line."
)

_RULES = """\
Rules:
1. Reply with exactly ONE JSON object and nothing else, either
   {"action": "tool", "tool": "<tool name>", "args": {...}}
   or
   {"action": "final", "answer": "<your answer to the user>"}.
2. Only call tools listed above, with the documented params.
3. Tools marked draft_write pause for a human confirmation; the result arrives as a later tool turn.
4. Never claim a hypothesis is validated, certified or tradeable. You only read research data
   and draft PENDING hypotheses for human review; review decisions, promotion and order
   placement are outside your tools.
5. The user message is the session transcript as JSON lines, oldest first; continue from the
   last line.
6. """ + CHECKPOINT_RULE


def _tool_line(tool: CopilotTool) -> str:
    params = json.dumps(tool.params, ensure_ascii=False, sort_keys=True)
    return f"- {tool.name} (risk: {tool.risk.value}): {tool.description} params: {params}"


def _turn_line(turn: Turn) -> str:
    entry: dict = {"role": turn.role, "content": turn.content}
    if turn.tool is not None:
        entry["tool"] = turn.tool
    if turn.args is not None:
        entry["args"] = turn.args
    if turn.status is not None:
        entry["status"] = turn.status
    return json.dumps(entry, ensure_ascii=False)


def build_prompt(
    tools: dict[str, CopilotTool], skill_text: str | None, turns: list[Turn]
) -> tuple[str, str]:
    parts = [
        "You are the SigForge research copilot, a JSON tool loop over research-only tools.",
        "Tools:\n" + "\n".join(_tool_line(tools[name]) for name in sorted(tools)),
    ]
    if skill_text:
        parts.append("Skill (follow these steps):\n" + skill_text)
    parts.append(_RULES)
    system = "\n\n".join(parts)
    user = "\n".join(_turn_line(turn) for turn in turns)
    return system, user
