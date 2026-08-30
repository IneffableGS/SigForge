from __future__ import annotations

from pathlib import Path

from sigforge.governance.scan import collect_import_edges, find_sccs
from tests.governance.conftest import write_file


def test_collects_top_level_edges(tmp_path: Path) -> None:
    root = tmp_path / "src"
    write_file(
        root,
        "sigforge/layer4_decision/x.py",
        "from sigforge.layer5_execution import X\n",
    )
    write_file(
        root,
        "sigforge/contracts/y.py",
        "from sigforge.layer1_data import Z\n",
    )
    edges = collect_import_edges(root / "sigforge")
    assert edges["layer4_decision"] == {"layer5_execution"}
    assert edges["contracts"] == {"layer1_data"}


def test_find_sccs(tmp_path: Path) -> None:
    root = tmp_path / "src"
    write_file(root, "sigforge/a.py", "import sigforge.b\n")
    write_file(root, "sigforge/b.py", "import sigforge.a\n")
    edges = collect_import_edges(root / "sigforge")
    sccs = find_sccs(edges)
    assert any("a" in comp and "b" in comp for comp in sccs)
