# tests/test_experiment0_watcher_governance.py
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OBSERVATION_MODULES = (
    REPO_ROOT / "src/sigforge/experiments/watcher.py",
    REPO_ROOT / "src/sigforge/experiments/candle_evidence.py",
)
FORBIDDEN_IMPORT_TOKENS = (
    "layer5_execution",
    "certification_decision",
    "research_certification",
    "candidate_lifecycle",
    "strategy_engine.engine",
    "evidence_envelope",
)
FORBIDDEN_WORDS = (
    "confirm_and_execute",
    "create_entry_order",
    "submit_order",
    "set_leverage",
    "cancel_order",
)


def test_observation_modules_have_no_execution_imports() -> None:
    for path in OBSERVATION_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for token in FORBIDDEN_IMPORT_TOKENS:
                    assert token not in node.module, (
                        f"{path.name} imports {node.module}"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for token in FORBIDDEN_IMPORT_TOKENS:
                        assert token not in alias.name, (
                            f"{path.name} imports {alias.name}"
                        )


def test_observation_modules_never_mention_execution_verbs() -> None:
    for path in OBSERVATION_MODULES:
        source = path.read_text(encoding="utf-8")
        for word in FORBIDDEN_WORDS:
            assert word not in source, f"{path.name} contains {word}"
