"""Wave J1/J2: AlphaEvidenceProvider - read-only evidence assembly, fail-closed."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.evidence_provider import (
    AlphaEvidenceBundle,
    AlphaEvidenceProvider,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)


def _registry(tmp_path: Path) -> AlphaLifecycleRegistry:
    registry = AlphaLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        model_id="model_a",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    return registry


def _provider(
    tmp_path: Path,
    *,
    validation=None,
    runtime=None,
    decay=None,
) -> AlphaEvidenceProvider:
    registry = _registry(tmp_path)
    return AlphaEvidenceProvider(
        registry=registry,
        validation_provider=lambda ref: validation,
        runtime_provider=lambda ref: runtime,
        decay_provider=lambda ref: decay,
    )


def test_resolve_assembles_available_sources(tmp_path) -> None:
    provider = _provider(
        tmp_path,
        validation={"ic_mean": 0.05, "ic_ir": 0.9, "stability": 0.8},
        runtime={"win_rate": 0.6, "avg_pnl": 0.01, "coverage_ratio": 0.8},
        decay=0.1,
    )
    bundle = provider.resolve("ob_1")
    assert bundle.validation["ic_mean"] == 0.05
    assert bundle.runtime["win_rate"] == 0.6
    assert bundle.decay == 0.1
    assert bundle.no_data is False
    assert set(bundle.sources) == {"validation", "runtime", "decay"}


def test_resolve_unregistered_alpha_fail_closed(tmp_path) -> None:
    provider = _provider(
        tmp_path,
        validation={"ic_mean": 0.05},
        runtime={"win_rate": 0.6},
        decay=0.1,
    )
    bundle = provider.resolve("not_registered")
    assert bundle.no_data is True
    assert any("not registered" in r for r in bundle.reasons)
    assert bundle.validation is None


def test_resolve_no_sources_fail_closed(tmp_path) -> None:
    provider = _provider(tmp_path)
    bundle = provider.resolve("ob_1")
    assert bundle.no_data is True
    assert any("no evidence sources" in r for r in bundle.reasons)
    assert bundle.validation is None
    assert bundle.runtime is None
    assert bundle.decay is None


def test_resolve_never_invents_partial_fields(tmp_path) -> None:
    provider = _provider(
        tmp_path,
        validation={"ic_mean": 0.05},
        runtime=None,
        decay=None,
    )
    bundle = provider.resolve("ob_1")
    assert bundle.validation is not None
    assert bundle.runtime is None
    assert bundle.decay is None
    assert bundle.no_data is False  # validation-only evidence is usable
    assert "runtime" not in bundle.sources


def test_bundle_to_dict_roundtrip() -> None:
    bundle = AlphaEvidenceBundle(
        alpha_ref="ob_1",
        validation={"ic_mean": 0.05},
        runtime=None,
        decay=None,
        coverage_ratio=None,
        as_of=None,
        sources=("validation",),
        no_data=False,
        stale=False,
        reasons=(),
    )
    payload = bundle.to_dict()
    assert payload["alpha_ref"] == "ob_1"
    assert payload["no_data"] is False


def _provider_with_as_of(tmp_path: Path, as_of: str):
    registry = _registry(tmp_path)
    return AlphaEvidenceProvider(
        registry=registry,
        validation_provider=lambda ref: {"ic_mean": 0.05},
        runtime_provider=lambda ref: {
            "win_rate": 0.6,
            "avg_pnl": 0.01,
            "coverage_ratio": 0.8,
        },
        decay_provider=lambda ref: 0.1,
        as_of_provider=lambda ref: as_of,
    )


def test_stale_when_window_exceeded(tmp_path) -> None:
    provider = _provider_with_as_of(tmp_path, "2026-01-01T00:00:00+00:00")
    bundle = provider.resolve(
        "ob_1", window_days=30, now="2026-08-10T00:00:00+00:00"
    )
    assert bundle.stale is True
    assert any("stale" in r for r in bundle.reasons)


def test_not_stale_within_window(tmp_path) -> None:
    provider = _provider_with_as_of(tmp_path, "2026-08-01T00:00:00+00:00")
    bundle = provider.resolve(
        "ob_1", window_days=30, now="2026-08-10T00:00:00+00:00"
    )
    assert bundle.stale is False


def test_coverage_below_threshold_excludes_runtime(tmp_path) -> None:
    provider = _provider_with_as_of(tmp_path, "2026-08-01T00:00:00+00:00")
    bundle = provider.resolve("ob_1", min_coverage=0.9)
    assert bundle.runtime is None
    assert "runtime" not in bundle.sources
    assert any("coverage" in r for r in bundle.reasons)
    assert bundle.validation is not None  # validation-only remains usable


def test_invalid_as_of_not_stale(tmp_path) -> None:
    provider = _provider_with_as_of(tmp_path, "not-a-date")
    bundle = provider.resolve(
        "ob_1", window_days=30, now="2026-08-10T00:00:00+00:00"
    )
    assert bundle.stale is False


def _populate_ledgers(tmp_path: Path, *, state: str = "live") -> Path:
    import json as _json

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    if state == "live":
        registry.append_event(
            alpha_ref="ob_1",
            from_state="research",
            to_state="shadow",
            reason="r",
            operator="ops",
            human_approved=True,
        )
        registry.append_event(
            alpha_ref="ob_1",
            from_state="shadow",
            to_state="live",
            reason="healthy",
            operator="ops",
            human_approved=True,
        )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "hypothesis_id": "H01",
            "measurement_source": "measured",
            "ic_mean": 0.05,
            "ic_ir": 0.9,
            "stability": 0.8,
            "decay": 0.1,
            "timestamp": "2026-08-01T00:00:00+00:00",
        },
    )
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    dec_ledger.append(
        correlation_id="t1",
        stage="TRADE_INTENT",
        ref_id="intent_x",
        payload={"intent_id": "intent_x", "alpha_ref": "ob_1"},
    )
    eval_ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": 0.02, "correlation_id": "t1"},
    )
    eval_ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": 0.01, "alpha_ref": "ob_1"},
    )
    return data_dir


def test_cli_alpha_evidence(tmp_path, capsys) -> None:
    import json

    from sigforge.cli.main import main as cli_main

    data_dir = _populate_ledgers(tmp_path)
    rc = cli_main(
        [
            "admin",
            "alpha-evidence",
            "--alpha-ref",
            "ob_1",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["validation"]["ic_mean"] == 0.05
    assert payload["runtime"]["win_rate"] == 1.0
    assert payload["decay"] == 0.1
    assert payload["no_data"] is False
    assert "validation" in payload["sources"]
    assert "runtime" in payload["sources"]


def test_cli_alpha_health_auto(tmp_path, capsys) -> None:
    import json

    from sigforge.cli.main import main as cli_main

    data_dir = _populate_ledgers(tmp_path)
    rc = cli_main(
        [
            "admin",
            "alpha-health",
            "--alpha-ref",
            "ob_1",
            "--auto",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] in ("healthy", "marginal", "unhealthy")


def test_cli_alpha_runtime_resolve_auto(tmp_path, capsys) -> None:
    import json

    from sigforge.cli.main import main as cli_main

    data_dir = _populate_ledgers(tmp_path, state="live")
    rc = cli_main(
        [
            "admin",
            "alpha-runtime-resolve",
            "--candidate-refs",
            "ob_1",
            "--mode",
            "live",
            "--symbol",
            "BTC/USDT",
            "--regime",
            "",
            "--auto",
            "--signals-json",
            json.dumps({}),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    # without signal provider data the candidate is rejected (no production signal)
    assert len(payload["eligible"]) == 0
    assert any(
        "no signal from production chain" in " ".join(r["reasons"])
        for r in payload["rejected"]
    )
