from sigforge.plugins.flag import resolve_plugin_host_enabled


def test_default_false_when_env_unset():
    assert resolve_plugin_host_enabled(False, environ={}) is False
    assert resolve_plugin_host_enabled(True, environ={}) is True


def test_env_zero_overrides_settings_true():
    assert resolve_plugin_host_enabled(True, environ={"SIGFORGE_PLUGIN_HOST": "0"}) is False


def test_env_one_overrides_settings_false():
    assert resolve_plugin_host_enabled(False, environ={"SIGFORGE_PLUGIN_HOST": "1"}) is True
