"""Authority/execution boundary guards for the research copilot (P3 Task 2).

The copilot package must not be able to reach authority, execution or
promotion code: its import closure is checked in a fresh interpreter.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from sigforge.application.copilot.tools import build_tool_registry

_SRC = Path(__file__).resolve().parents[2] / "src"

_COPILOT_MODULES = (
    "sigforge.application.copilot.tools",
    "sigforge.application.copilot.engine",
    "sigforge.application.copilot.prompt",
)

FORBIDDEN_PREFIXES = (
    "sigforge.layer5_execution",
    "sigforge.core.secrets",
    "sigforge.application.live_preflight",
    "sigforge.application.production_",
    "sigforge.application.trade_",
    "sigforge.application.authorized_trade_intent",
    "sigforge.application.first_order_authorization",
    "sigforge.application.candidate_authorization_adapter",
    "sigforge.layer7_evolution.promotion",
    "sigforge.layer7_evolution.alpha.authority",
    "sigforge.layer7_evolution.alpha.readiness_authority",
    "sigforge.layer7_evolution.alpha.decision_gateway",
    "sigforge.layer7_evolution.alpha.production_",
    "sigforge.cli",
    "sigforge.api",
)

FORBIDDEN_NAME_FRAGMENTS = ("d7", "grant", "authoriz", "promot", "trade", "order", "kill", "approve")


# Exercising every tool also pulls in the lazy imports of the code they call
# (run_draft_batch, hypothesis_registry_view), so the runtime closure is checked.
_EXERCISE = (
    "from pathlib import Path\n"
    "from sigforge.application.copilot.tools import CopilotContext, build_tool_registry\n"
    "ctx = CopilotContext(data_dir=Path(sys.argv[1]), llm_client=None)\n"
    "reg = build_tool_registry()\n"
    "calls = [('list_hypotheses', {}), ('list_drafts', {}), ('read_skill', {'name': 'x'}),\n"
    "         ('draft_hypotheses', {'symbols': ['BTC/USDT'], 'budget': 1, 'seed': 1})]\n"
    "for name, args in calls:\n"
    "    print('RESULT=' + name + ':' + reg[name].run(ctx, args).status)\n"
)

# One full engine turn (a READONLY tool call, then a final answer) so the
# engine's runtime imports are part of the checked closure too.
_ENGINE_TURN = (
    "import asyncio, json\n"
    "from datetime import datetime, timezone\n"
    "from sigforge.application.copilot.engine import CopilotEngine\n"
    "from sigforge.application.copilot.session import SessionStore\n"
    "class _Chat:\n"
    "    def __init__(self):\n"
    "        self.replies = [json.dumps({'action': 'tool', 'tool': 'list_drafts', 'args': {}}),\n"
    "                        json.dumps({'action': 'final', 'answer': 'done'})]\n"
    "    async def chat(self, *, system, user, max_tokens, temperature):\n"
    "        return self.replies.pop(0)\n"
    "engine = CopilotEngine(tools=reg, store=SessionStore(Path(sys.argv[1]) / 'sessions'), ctx=ctx,\n"
    "                       chat=_Chat(), clock=lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))\n"
    "session = asyncio.run(engine.start('hi'))\n"
    "print('RESULT=engine:' + session.status + ':' + ','.join(t.role for t in session.turns))\n"
)


def test_copilot_import_closure_excludes_authority_and_execution(tmp_path):
    code = (
        "import sys, sigforge\n"
        + "".join(f"import {mod}\n" for mod in _COPILOT_MODULES)
        + _EXERCISE
        + _ENGINE_TURN
        + "print('FILE=' + sigforge.__file__)\n"
        + "print('\\n'.join(sys.modules))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        env={**os.environ, "PYTHONPATH": str(_SRC)},
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    file_line = next(line for line in lines if line.startswith("FILE="))
    assert Path(file_line[len("FILE="):]).resolve().is_relative_to(_SRC.resolve())
    results = [line[len("RESULT="):] for line in lines if line.startswith("RESULT=")]
    assert results == [
        "list_hypotheses:ok", "list_drafts:ok", "read_skill:domain_error", "draft_hypotheses:ok",
        "engine:completed:user,assistant,tool,assistant",
    ]
    modules = [line for line in lines if not line.startswith(("FILE=", "RESULT="))]
    assert set(_COPILOT_MODULES) <= set(modules)
    leaked = sorted(m for m in modules if m.startswith(FORBIDDEN_PREFIXES))
    assert leaked == []


def _has_forbidden_fragment(name: str) -> bool:
    # Fragments match at a word start (not preceded by a letter), so the allowed
    # ``read_skill`` is not mistaken for ``kill`` while ``kill_switch``,
    # ``place_order`` or ``approve_draft`` are caught. The exact allowed set is
    # pinned separately in test_copilot_tools.test_registry_names_and_tiers.
    lowered = name.lower()
    return any(
        re.search(rf"(?<![a-z]){re.escape(fragment)}", lowered)
        for fragment in FORBIDDEN_NAME_FRAGMENTS
    )


def test_forbidden_fragment_matcher_catches_authority_names():
    for bad in ("kill_switch", "place_order", "approve_draft", "grant_d7", "promote", "authorize_trade"):
        assert _has_forbidden_fragment(bad), bad
    assert not _has_forbidden_fragment("read_skill")


def test_no_forbidden_tool_names():
    for name in build_tool_registry():
        assert not _has_forbidden_fragment(name), name
