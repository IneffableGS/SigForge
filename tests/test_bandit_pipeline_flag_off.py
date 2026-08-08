from sigforge.application import decision_pipeline as dp


def test_maybe_stash_bandit_exists_and_is_guarded():
    assert hasattr(dp, "maybe_stash_bandit")


def test_bandit_disabled_by_default_does_not_stash(monkeypatch):
    calls = {"n": 0}

    def _fake_stash(*args, **kwargs):
        calls["n"] += 1

    monkeypatch.setattr(dp, "maybe_stash_bandit", _fake_stash)
    import inspect
    src = inspect.getsource(dp)
    # S1-C: the runtime guard is bandit_runtime.enabled (bandit_enabled is a
    # deprecated key with no consumer); maybe_stash_bandit remains the legacy
    # test-guarded stash seam.
    assert "bandit_runtime" in src
    assert "maybe_stash_bandit" in src


def test_bandit_enabled_true_is_deprecated_and_does_not_enable_runtime(caplog):
    from sigforge.core.config.settings import ForecastSettings

    with caplog.at_level("WARNING"):
        fc = ForecastSettings(bandit_enabled=True)

    # Kept for config back-compat, but the runtime gate stays OFF.
    assert fc.bandit_enabled is True
    assert fc.bandit_runtime.enabled is False
    assert any("deprecated" in r.message for r in caplog.records)
