"""Production Hardening Phase 3: live-path preflight gate."""

from __future__ import annotations

from argparse import Namespace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _fake_provider():
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    return BinanceCredentialProvider(
        environ={
            "BINANCE_MAINNET_API_KEY": "preflight-key",
            "BINANCE_MAINNET_API_SECRET": "preflight-secret",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )


def _run(config_dir, data_dir, **kwargs):
    from sigforge.application.live_preflight import run_live_preflight

    return run_live_preflight(
        config_dir=config_dir,
        data_dir=data_dir,
        credential_provider=_fake_provider(),
        **kwargs,
    )


class _FakeExchange:
    def __init__(self, balance=None, error=None):
        self._balance = balance
        self._error = error

    def fetch_balance_usdt(self):
        if self._error is not None:
            raise self._error
        return self._balance or Decimal("0")


def test_small_live_preflight_passes() -> None:
    result = _run(
        "config/small_live",
        "data/small_live",
        probe_exchange=_FakeExchange(balance=Decimal("150.0")),
    )
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
    names = {c.name for c in result.checks}
    assert "flag:kill_switch_v0" in names
    assert "flag:recovery_v0" in names
    assert "credentials" in names
    assert "venue_probe" in names
    assert "flag:risk_rules_v0" in names
    assert "flag:risk_halting_v0" in names
    assert "flag:protector_stops_v0" in names
    assert "risk_rule_limits" in names
    assert {c.name for c in result.checks if not c.ok} <= set()


def test_venue_probe_uses_fetch_balance_usdt_contract(tmp_path) -> None:
    """The real BinanceExchange adapter exposes fetch_balance_usdt(); the
    venue probe must call exactly that method (no fetch_balance needed)."""

    class _RealAdapterContract:
        def fetch_balance_usdt(self):
            return Decimal("150.0")

    result = _run(
        "config/small_live",
        "data/small_live",
        probe_exchange=_RealAdapterContract(),
    )
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
    assert _by_name(result)["venue_probe"].ok is True


def _tmp_small_live(tmp_path, **sigforge_overrides):
    import shutil

    import yaml

    cfg = tmp_path / f"cfg_{len(list(tmp_path.iterdir()))}"
    shutil.copytree(ROOT / "config" / "small_live", cfg)
    p = cfg / "sigforge.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    for path, value in sigforge_overrides.items():
        node = data
        parts = path.split(".")
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = value
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return cfg


def _tmp_risk_limits(tmp_path, **risk_overrides):
    import shutil

    import yaml

    cfg = tmp_path / f"cfg_{len(list(tmp_path.iterdir()))}"
    shutil.copytree(ROOT / "config" / "small_live", cfg)
    p = cfg / "sigforge_risk.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    for key, value in risk_overrides.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return cfg


def _by_name(result):
    return {c.name: c for c in result.checks}


def test_preflight_requires_risk_rules_flag(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"execution.risk_rules_v0": False})
    result = _run(cfg, tmp_path / "data")
    assert result.passed is False
    assert _by_name(result)["flag:risk_rules_v0"].ok is False


def test_preflight_requires_risk_halting_flag(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"execution.risk_halting_v0": False})
    result = _run(cfg, tmp_path / "data")
    assert result.passed is False
    assert _by_name(result)["flag:risk_halting_v0"].ok is False


def test_preflight_requires_protector_stops_flag(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"execution.protector_stops_v0": False})
    result = _run(cfg, tmp_path / "data")
    assert result.passed is False
    assert _by_name(result)["flag:protector_stops_v0"].ok is False


def test_preflight_requires_finite_positive_daily_loss(tmp_path) -> None:
    for value in (0, -0.03, float("inf"), float("nan"), None):
        cfg = _tmp_risk_limits(tmp_path, max_daily_loss_pct=value)
        result = _run(cfg, tmp_path / "data")
        assert result.passed is False
        assert _by_name(result)["risk_rule_limits"].ok is False


def test_preflight_requires_finite_positive_drawdown(tmp_path) -> None:
    for value in (0, -0.1, float("inf"), None):
        cfg = _tmp_risk_limits(tmp_path, max_drawdown_pct=value)
        result = _run(cfg, tmp_path / "data")
        assert result.passed is False
        assert _by_name(result)["risk_rule_limits"].ok is False


def test_soak_demo_risk_safety_gate_components_ok(tmp_path) -> None:
    """soak_demo keeps the same safety-gate contract (flags + risk limits)."""
    import shutil

    import yaml

    cfg = tmp_path / "cfg"
    shutil.copytree(ROOT / "config" / "soak_demo", cfg)
    # Align only the gates unrelated to this task so component checks are clear:
    data = yaml.safe_load((cfg / "sigforge.yaml").read_text(encoding="utf-8"))
    data["symbols"] = ["BTC/USDT"]
    data["alpha"]["ops_gate"]["force_open"] = False
    data["live_capital_max_usdt"] = 200.0
    (cfg / "sigforge.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False), encoding="utf-8"
    )
    result = _run(cfg, tmp_path / "data")
    by_name = _by_name(result)
    assert by_name["flag:risk_rules_v0"].ok is True
    assert by_name["flag:risk_halting_v0"].ok is True
    assert by_name["flag:protector_stops_v0"].ok is True
    assert by_name["risk_rule_limits"].ok is True


def test_cmd_live_preflight_does_not_touch_canonical_data(
    tmp_path, monkeypatch, binance_fake_mainnet_credentials
) -> None:
    """Explicit --config-dir/--data-dir must isolate the WHOLE preflight
    (including the layer-health app build) — no canonical data/ writes."""
    pytest.importorskip("chromadb", reason="chromadb has no Windows ARM64 wheels; runs in the x64 .venv and in CI")
    from sigforge.application import live_credible
    from sigforge.cli.admin import cmd_live_preflight

    canonical_chroma = ROOT / "data" / "sigforge_chroma" / "chroma.sqlite3"
    canonical_chroma.parent.mkdir(parents=True, exist_ok=True)
    before_ns = (
        canonical_chroma.stat().st_mtime_ns if canonical_chroma.exists() else None
    )

    def _fake_layer_preflight(app, symbol, profile):
        return SimpleNamespace(symbol=symbol, ok=True, lines=lambda: [])

    monkeypatch.setattr(
        live_credible, "run_live_preflight", _fake_layer_preflight
    )

    args = Namespace(
        symbol="BTC/USDT",
        config_dir="config/small_live",
        data_dir=str(tmp_path / "data"),
        probe=False,
        profile="live_credible",
        json=False,
    )
    rc = cmd_live_preflight(args)
    assert rc == 0

    after_ns = (
        canonical_chroma.stat().st_mtime_ns if canonical_chroma.exists() else None
    )
    assert after_ns == before_ns, "canonical data/sigforge_chroma was modified"
    # small_live context must land in the provided data dir, not canonical data/.
    assert (tmp_path / "data" / "sigforge_chroma" / "chroma.sqlite3").exists()


def test_soak_config_fails_live_preflight() -> None:
    result = _run("config/soak_demo", "data/soak_testnet")
    assert result.passed is False
    by_name = {c.name: c for c in result.checks}
    assert by_name["symbols"].ok is False
    assert by_name["force_open"].ok is False
    assert by_name["data_dir_isolated"].ok is False


def test_preflight_allows_sol_single_symbol(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"symbols": ["SOL/USDT"]})
    result = _run(
        cfg,
        tmp_path / "data",
        probe_exchange=_FakeExchange(balance=Decimal("150.0")),
    )
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
    assert _by_name(result)["symbols"].ok is True


def test_preflight_rejects_eth_single_symbol(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"symbols": ["ETH/USDT"]})
    result = _run(cfg, tmp_path / "data")
    assert result.passed is False
    assert _by_name(result)["symbols"].ok is False


def test_preflight_rejects_multi_symbol(tmp_path) -> None:
    cfg = _tmp_small_live(tmp_path, **{"symbols": ["BTC/USDT", "SOL/USDT"]})
    result = _run(cfg, tmp_path / "data")
    assert result.passed is False
    assert _by_name(result)["symbols"].ok is False


def test_isolation_config_gate_rejects_cwd_relative_providers(tmp_path) -> None:
    """An isolated data_dir must not pair with CWD-relative providers that
    would write outside data_dir (approved design §4/§5)."""
    import shutil

    import yaml

    src = ROOT / "config" / "small_live"
    cfg = tmp_path / "cfg"
    shutil.copytree(src, cfg)
    p = cfg / "sigforge.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    data["data_providers"]["santiment"]["enabled"] = True
    data["data_providers"]["derivatives_extra_enabled"] = True
    data["observability"]["analysis_trace"]["enabled"] = True
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    result = _run(
        cfg,
        tmp_path / "data",
        probe_exchange=_FakeExchange(balance=Decimal("150.0")),
    )
    assert result.passed is False
    by_name = {c.name: c for c in result.checks}
    assert by_name["isolation_config"].ok is False
    assert "santiment" in by_name["isolation_config"].detail


def test_isolation_config_gate_passes_with_disabled_providers() -> None:
    result = _run(
        "config/small_live",
        "data/small_live",
        probe_exchange=_FakeExchange(balance=Decimal("150.0")),
    )
    by_name = {c.name: c for c in result.checks}
    assert by_name["isolation_config"].ok is True


def test_probe_failure_fails_gate() -> None:
    result = _run(
        "config/small_live",
        "data/small_live",
        probe_exchange=_FakeExchange(error=RuntimeError("venue down")),
    )
    assert result.passed is False
    probe = {c.name: c for c in result.checks}["venue_probe"]
    assert probe.ok is False
    assert "venue down" in probe.detail


def test_missing_live_confirmation_fails_gate() -> None:
    result = _run(
        "config/small_live",
        "data/small_live",
        confirm_live=False,
    )
    assert result.passed is False
    confirm = {c.name: c for c in result.checks}["live_confirmation"]
    assert confirm.ok is False


def test_serve_trading_mainnet_gate_blocks_soak_profile(tmp_path, capsys) -> None:
    from sigforge.cli.analysis import cmd_serve_trading

    args = Namespace(
        data_dir=str(tmp_path / "data"),
        host="127.0.0.1",
        port=8000,
        config_dir="config/soak_demo",
        env="mainnet",
        mode=None,
        confirm_live=True,
        watch=False,
    )
    rc = cmd_serve_trading(args)
    assert rc == 2  # F-6 SAFETY_BLOCK: preflight gate refusal must not restart-loop
    out = capsys.readouterr().out
    assert "live preflight gate blocked startup" in out


def test_admin_live_preflight_cli_passes(
    monkeypatch, binance_fake_mainnet_credentials, tmp_path
) -> None:
    from sigforge.cli.admin import cmd_live_preflight
    from sigforge.application import live_credible

    monkeypatch.setattr(
        live_credible,
        "run_live_preflight",
        lambda app, symbol, profile: SimpleNamespace(
            ok=True,
            symbol=symbol,
            profile=profile,
            lines=lambda: ["L2 gate: OK"],
            checks=[],
        ),
    )

    args = Namespace(
        config_dir="config/small_live",
        data_dir=str(tmp_path / "small_live"),
        probe=False,
        json=True,
        symbol="BTC/USDT",
        profile="live_credible",
    )
    rc = cmd_live_preflight(args)
    assert rc == 0


def test_admin_live_preflight_without_config_prints_notice(
    monkeypatch,
    capsys,
    tmp_path,
) -> None:
    from sigforge.cli.admin import cmd_live_preflight
    from sigforge.application import factory, live_credible

    # Without --config-dir/--data-dir the command builds the default paper app,
    # whose data dir is the repo's data/ (it wrote data/sigforge_chroma during
    # the suite and raced the canonical-data isolation tests). The notice is
    # what this test checks, so the app is built on a tmp data dir instead.
    real_build_app = factory.build_app
    monkeypatch.setattr(factory, "build_app", lambda *a, **kw: real_build_app(
        *a, **{**kw, "data_dir": kw.get("data_dir") or str(tmp_path / "data")}))

    monkeypatch.setattr(
        live_credible,
        "run_live_preflight",
        lambda app, symbol, profile: SimpleNamespace(
            ok=True,
            symbol=symbol,
            profile=profile,
            lines=lambda: ["L2 gate: OK"],
            checks=[],
        ),
    )
    args = Namespace(
        config_dir=None,
        data_dir=None,
        probe=False,
        json=False,
        symbol="BTC/USDT",
        profile="live_credible",
    )
    rc = cmd_live_preflight(args)
    assert rc == 0
    assert "production gate skipped" in capsys.readouterr().out


def test_admin_live_preflight_probe_failure_is_clean(
    monkeypatch,
    capsys,
) -> None:
    from sigforge.cli.admin import cmd_live_preflight
    from sigforge.application import factory, live_credible

    monkeypatch.setattr(
        live_credible,
        "run_live_preflight",
        lambda app, symbol, profile: SimpleNamespace(
            ok=True,
            symbol=symbol,
            profile=profile,
            lines=lambda: ["L2 gate: OK"],
            checks=[],
        ),
    )

    def fake_build(mode, **kwargs):
        if mode == "live":
            raise RuntimeError("mainnet credentials missing")
        return None

    monkeypatch.setattr(factory, "build_app", fake_build)
    args = Namespace(
        config_dir="config/small_live",
        data_dir="data/small_live",
        probe=True,
        json=False,
        symbol="BTC/USDT",
        profile="live_credible",
    )
    rc = cmd_live_preflight(args)
    assert rc == 1  # admin live-preflight probe: unchanged generic failure
    assert "could not build live app" in capsys.readouterr().out


def test_capital_band_rejects_wider_than_design(tmp_path) -> None:
    import shutil

    import yaml

    from sigforge.application.live_preflight import run_live_preflight

    cfg = tmp_path / "cfg"
    shutil.copytree("config/small_live", cfg)
    path = cfg / "sigforge.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["live_capital_max_usdt"] = 1500.0
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    result = run_live_preflight(
        config_dir=str(cfg),
        data_dir=str(tmp_path / "data"),
        credential_provider=_fake_provider(),
    )
    capital = {c.name: c for c in result.checks}["capital_band"]
    assert capital.ok is False
