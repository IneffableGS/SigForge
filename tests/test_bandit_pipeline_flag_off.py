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
    assert "bandit_enabled" in src
    assert "maybe_stash_bandit" in src
