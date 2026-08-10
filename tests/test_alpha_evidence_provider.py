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
