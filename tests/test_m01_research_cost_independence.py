"""M01 Research Truth Separation - P0 cost-independence (RED first).

Canonical invariant (Contract v1 H-B / I1; M01-U2):

    Research Truth MUST be cost-independent.

The directional measurement MUST expose canonical gross-only Research facts
(mean / CI over direction-signed forward returns) that do not move with
``cost_bps``. ``17 bps`` / ``22 bps`` stay readable as historical / economic
provenance but MUST NOT define canonical Research existence.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.directional_claim import (
    DIRECTION_LONG,
    DirectionalClaimError,
    build_directional_claim_measurement,
)
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_stats import (
    _bootstrap_ci,
    derive_window_seed,
)
from sigforge.layer7_evolution.alpha.evidence_pipeline import OosPoint
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _run() -> SimpleNamespace:
    return SimpleNamespace(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_ref=SimpleNamespace(
            sequence_id="c" * 64, sequence_fingerprint="c" * 64
        ),
        research_unit_ref="H03-direct-no-unit",
        lock_sha256="d" * 64,
        dataset_identity=SimpleNamespace(dataset_identity_fingerprint="e" * 64),
        hypothesis_identity=SimpleNamespace(mapping_fingerprint="f" * 64),
        economic_unit_version="econ-v1",
    )


def _points(returns: list[float], *, long_count: int) -> list[OosPoint]:
    points = []
    for index, value in enumerate(returns):
        is_long = index < long_count
        points.append(
            OosPoint(
                ts=f"2026-01-01T{index:02d}:00:00+00:00",
                raw_prob=1.0 if is_long else 0.0,
                label=1 if value > 0 else 0,
                forward_return=value,
                regime="",
            )
        )
    return points


def _measure(base: Path, returns: list[float], *, cost_bps: float) -> dict:
    ledger = EvaluationLedger(base / f"evaluation-{cost_bps}.db")
    measured = build_directional_claim_measurement(
        run=_run(),
        points=_points(returns, long_count=10),
        direction=DIRECTION_LONG,
        dataset_ref="dataset-ref",
        hypothesis_id="H03",
        horizon_bars=6,
        evaluation_contract_ref="contract-ref",
        ledger=ledger,
        symbol="BTC/USDT",
        cost_bps=cost_bps,
        seed=0,
    )
    return measured["measurement"]


def test_directional_research_measurement_is_gross_only(tmp_path: Path) -> None:
    """Canonical Research gross facts MUST NOT move with cost_bps (M01-U2)."""
    returns = [0.002] * 10 + [-0.001] * 10
    payload_17 = _measure(tmp_path, returns, cost_bps=17.0)
    payload_22 = _measure(tmp_path, returns, cost_bps=22.0)

    for payload in (payload_17, payload_22):
        assert "research_gross_edge_bps" in payload
        assert "research_ci_low_bps" in payload
        assert "research_ci_high_bps" in payload

    assert payload_17["research_gross_edge_bps"] == pytest.approx(20.0)
    assert payload_17["research_gross_edge_bps"] == pytest.approx(
        payload_22["research_gross_edge_bps"]
    )
    assert payload_17["research_ci_low_bps"] == pytest.approx(
        payload_22["research_ci_low_bps"]
    )
    assert payload_17["research_ci_high_bps"] == pytest.approx(
        payload_22["research_ci_high_bps"]
    )

    signed = [20.0] * 10
    policy = ClaimPolicy()
    low, high = _bootstrap_ci(
        signed,
        ci_level=policy.ci_level,
        r=policy.bootstrap_r,
        window_seed=derive_window_seed(0, 0),
    )
    assert payload_17["research_ci_low_bps"] == pytest.approx(low)
    assert payload_17["research_ci_high_bps"] == pytest.approx(high)

    assert payload_17["cost_bps"] == pytest.approx(17.0)
    assert payload_22["cost_bps"] == pytest.approx(22.0)


def test_directional_points_missing_raw_prob_is_insufficient() -> None:
    """Missing raw_prob MUST fail closed, never silently classify (M01-U3)."""
    from sigforge.application.directional_claim import directional_points

    points = [
        OosPoint(
            ts="2026-01-01T00:00:00+00:00",
            raw_prob=1.0,
            label=1,
            forward_return=0.002,
            regime="",
        ),
        SimpleNamespace(
            ts="2026-01-01T01:00:00+00:00",
            label=1,
            forward_return=0.002,
            regime="",
        ),
    ]
    with pytest.raises(DirectionalClaimError, match="RAW_PROB_MISSING"):
        directional_points(points, direction=DIRECTION_LONG)


def test_build_directional_evidence_missing_raw_prob_is_insufficient() -> None:
    """Missing raw_prob MUST fail closed in canonical evidence path (M01-U3)."""
    from sigforge.application.canonical_research_measurement import (
        CanonicalMeasurementError,
        build_directional_evidence,
    )

    points = [
        OosPoint(
            ts="2026-01-01T00:00:00+00:00",
            raw_prob=0.0,
            label=0,
            forward_return=-0.001,
            regime="",
        ),
        SimpleNamespace(
            ts="2026-01-01T01:00:00+00:00",
            label=0,
            forward_return=-0.001,
            regime="",
        ),
    ]
    with pytest.raises(CanonicalMeasurementError, match="RAW_PROB_MISSING"):
        build_directional_evidence(
            points=points,
            direction=-1,
            run=_run(),
            dataset_ref="dataset-ref",
            hypothesis_id="H03",
            horizon_bars=6,
            cost_bps=17.0,
        )


def test_directional_measurement_empty_symbol_is_insufficient(
    tmp_path: Path,
) -> None:
    """Empty symbol MUST fail closed, never silently tag Research facts (M01-U3)."""
    ledger = EvaluationLedger(tmp_path / "evaluation.db")
    with pytest.raises(DirectionalClaimError, match="SYMBOL_MISSING"):
        build_directional_claim_measurement(
            run=_run(),
            points=_points([0.002] * 10 + [-0.001] * 10, long_count=10),
            direction=DIRECTION_LONG,
            dataset_ref="dataset-ref",
            hypothesis_id="H03",
            horizon_bars=6,
            evaluation_contract_ref="contract-ref",
            ledger=ledger,
            symbol="",
            cost_bps=17.0,
            seed=0,
        )


def test_run_directional_claim_manifest_missing_symbol_is_insufficient(
    tmp_path: Path,
) -> None:
    """Manifest without symbol MUST fail closed before run lookup (M01-U3)."""
    import json

    from sigforge.application.directional_claim import run_directional_claim

    run_root = tmp_path / "run"
    run_root.mkdir(parents=True)
    (run_root / "run_manifest.json").write_text(
        json.dumps({"research_run_id": "x", "dataset_ref": "d"}),
        encoding="utf-8",
    )
    with pytest.raises(DirectionalClaimError, match="SYMBOL_MISSING"):
        run_directional_claim(
            run_root=run_root,
            direction=DIRECTION_LONG,
            hypothesis_id="H03",
            horizon_bars=6,
        )


def test_build_evidence_missing_raw_prob_is_insufficient() -> None:
    """Generic evidence path MUST fail closed on missing raw_prob (M01-U3)."""
    from types import SimpleNamespace

    from sigforge.application.canonical_research_measurement import (
        CanonicalMeasurementError,
        build_evidence,
    )

    points = [
        SimpleNamespace(
            ts="2026-01-01T00:00:00+00:00",
            label=1,
            forward_return=0.002,
            regime="",
        ),
    ]
    with pytest.raises(CanonicalMeasurementError, match="RAW_PROB_MISSING"):
        build_evidence(
            points,
            run=_run(),
            dataset_ref="dataset-ref",
            hypothesis_id="H03",
            horizon_bars=6,
            cost_bps=17.0,
        )
