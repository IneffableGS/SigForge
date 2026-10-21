"""Copilot prompt builder (P3): tool catalogue + rules, transcript as JSON lines.

Pure: no I/O, no clock reads. Only tools in the given registry are listed, so
the model is never told about anything outside the research-only tool set.
"""

from __future__ import annotations

import json

from sigforge.application.copilot.session import Turn
from sigforge.application.copilot.tools import CopilotTool

# Local prompt-size cap (not a research/governance threshold): every tool result
# is resent on each loop step, so long results are cut with an explicit marker.
MAX_TOOL_RESULT_CHARS = 4000

CHECKPOINT_RULE = (
    "At a skill step marked [CHECKPOINT] whose marker names a draft_write tool, call that tool: "
    "the engine pauses it for human confirmation, and that pause is the checkpoint. "
    "At any other [CHECKPOINT] step, stop: return a final answer summarising for the human; "
    "do not call the tool or command named on that line."
)

CLI_RULE = (
    "Skill steps marked `cli: ...` are commands for the human to run. You cannot run them and "
    "you never see their output, so you must not state or guess their output or results "
    "(no numbers, no PASS/FAIL); list those commands for the human to run instead."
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
   last line. A tool result longer than the prompt cap is cut and ends with
   "[TRUNCATED: <n> more chars]"; do not guess the missing part.
6. """ + CHECKPOINT_RULE + "\n7. " + CLI_RULE


def _tool_line(tool: CopilotTool) -> str:
    params = json.dumps(tool.params, ensure_ascii=False, sort_keys=True)
    return f"- {tool.name} (risk: {tool.risk.value}): {tool.description} params: {params}"


def _turn_line(turn: Turn) -> str:
    content = turn.content
    if turn.role == "tool" and len(content) > MAX_TOOL_RESULT_CHARS:
        cut = len(content) - MAX_TOOL_RESULT_CHARS
        content = f"{content[:MAX_TOOL_RESULT_CHARS]} [TRUNCATED: {cut} more chars]"
    entry: dict = {"role": turn.role, "content": content}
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
        parts.append(
            "Skill (follow these steps; `tool:` markers are your tools, `cli:` markers are "
            "commands for the human):\n" + skill_text
        )
    parts.append(_RULES)
    system = "\n\n".join(parts)
    user = "\n".join(_turn_line(turn) for turn in turns)
    return system, user
