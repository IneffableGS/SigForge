def test_package_imports():
    import tomllib
    from pathlib import Path

    import sigforge

    pyproject = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert sigforge.__version__ == pyproject["project"]["version"]
