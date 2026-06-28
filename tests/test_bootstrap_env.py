from pathlib import Path

from sigforge.core.config.bootstrap import bootstrap_env


def test_bootstrap_env_loads_hf_token_from_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HUGGINGFACE_HUB_TOKEN", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("HF_TOKEN=hf_test_token_value\n", encoding="utf-8")
    bootstrap_env(env_file=env_file)
    import os

    assert os.getenv("HF_TOKEN") == "hf_test_token_value"
    assert os.getenv("HUGGINGFACE_HUB_TOKEN") == "hf_test_token_value"
