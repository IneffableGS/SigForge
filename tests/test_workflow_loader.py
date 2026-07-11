from pathlib import Path

import pytest

from sigforge.workflow.loader import load_workflow, topological_layers, validate_workflow_graph


def test_load_minimal_workflow(tmp_path: Path):
    p = tmp_path / "w.yaml"
    p.write_text(
        """
name: t
version: 1
nodes:
  a: { type: fetch_snapshot }
  b: { type: forecast, needs: [a] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    assert wf.name == "t"
    assert "b" in wf.nodes
    assert wf.nodes["b"].needs == ["a"]


def test_cycle_detected(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text(
        """
name: c
nodes:
  a: { type: x, needs: [b] }
  b: { type: y, needs: [a] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    with pytest.raises(ValueError, match="cycle"):
        validate_workflow_graph(wf)


def test_unknown_needs(tmp_path: Path):
    p = tmp_path / "u.yaml"
    p.write_text(
        """
name: u
nodes:
  a: { type: fetch_snapshot, needs: [missing] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    with pytest.raises(ValueError, match="unknown"):
        validate_workflow_graph(wf)


def test_topological_layers(tmp_path: Path):
    p = tmp_path / "layers.yaml"
    p.write_text(
        """
name: layers
nodes:
  a: { type: fetch_snapshot }
  b: { type: forecast, needs: [a] }
  c: { type: research, needs: [a] }
  d: { type: council, needs: [b, c] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    validate_workflow_graph(wf)
    layers = topological_layers(wf)
    assert layers[0] == ["a"]
    assert set(layers[1]) == {"b", "c"}
    assert layers[2] == ["d"]
