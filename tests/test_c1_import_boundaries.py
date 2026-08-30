from __future__ import annotations

import re
from pathlib import Path


CLI_ROOT = Path("src/sigforge/cli")
FACTOR_ROOT = Path("src/sigforge/layer2_factor")
L5_PATTERN = re.compile(r"(from|import)\s+sigforge\.layer5_execution")


def _hits(root: Path) -> list[tuple[str, int, str]]:
    out: list[tuple[str, int, str]] = []
    for path in root.rglob("*.py"):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if L5_PATTERN.search(line):
                out.append((path.as_posix(), i, line.strip()))
    return out


def test_cli_has_no_layer5_imports() -> None:
    assert _hits(CLI_ROOT) == []


def test_layer2_factor_has_no_layer5_imports() -> None:
    assert _hits(FACTOR_ROOT) == []
