"""Importing sigforge.api.app must not load .env or build an app.

The module used to run bootstrap_env() and create_app() at import time, so any
test importing create_app copied the repository .env (LLM and exchange keys)
into os.environ for the rest of that pytest worker.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

_SRC = str(Path(__file__).resolve().parents[1] / "src")


def _run(code: str, cwd: Path) -> str:
    env = {k: v for k, v in os.environ.items() if k != "SIGFORGE_DOTENV_PROBE"}
    env["PYTHONPATH"] = _SRC
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=cwd, env=env, capture_output=True, text=True, timeout=300
    )
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout.strip().splitlines()[-1]


@pytest.fixture
def dotenv_dir(tmp_path: Path) -> Path:
    (tmp_path / ".env").write_text("SIGFORGE_DOTENV_PROBE=loaded\n", encoding="utf-8")
    return tmp_path


def test_import_does_not_load_dotenv(dotenv_dir: Path) -> None:
    code = "import os, sigforge.api.app; print(os.environ.get('SIGFORGE_DOTENV_PROBE'))"
    assert _run(code, dotenv_dir) == "None"


def test_module_app_attribute_still_bootstraps_for_uvicorn(dotenv_dir: Path) -> None:
    code = (
        "import os, sigforge.api.app as m\n"
        "m.create_app = lambda *a, **k: 'APP'\n"
        "print(m.app, os.environ.get('SIGFORGE_DOTENV_PROBE'))"
    )
    assert _run(code, dotenv_dir) == "APP loaded"


def test_secrets_loaded_inside_the_scrub_are_removed_on_exit(tmp_path) -> None:
    from sigforge.core.config.bootstrap import bootstrap_env
    from tests.conftest import scrubbed_dotenv_secrets

    assert "LLM_API_KEY" not in os.environ  # the autouse fixture already scrubbed it
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_API_KEY=leaked\n", encoding="utf-8")
    with scrubbed_dotenv_secrets():
        bootstrap_env(env_file=env_file)
        assert os.environ["LLM_API_KEY"] == "leaked"
    assert "LLM_API_KEY" not in os.environ
