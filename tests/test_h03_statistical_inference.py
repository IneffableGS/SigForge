"""VS-02C tests (T1-T20): H03 MBB statistical inference producer."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from sigforge.application.h03_statistical_inference import (
    H03InferenceError,
    INFERENCE_FIELDS,
    bootstrap_means_fingerprint,
    build_multiplicity_calculation,
    contract_parameters,
    derive_h03_seed,
    holm_rejections,
    inference_artifact_path,
    load_inference_artifact,
    moving_block_resample_indices,
    persist_inference_artifact,
    run_direction_inference,
    validate_inference_artifact,
)
from sigforge.application.statistical_contract import (
    DEFAULT_CONTRACT_PATH,
    build_statistical_contract,
    contract_fingerprint,
    persist_statistical_contract,
)

FIXED_TS = "2026-09-30T12:00:00Z"

#: fixed synthetic fixture (13 GROSS direction-adjusted observations, bps)
FIXTURE_RETURNS = [
    10.0,
    -5.0,
    20.0,
    3.5,
    -12.25,
    40.0,
    0.0,
    7.0,
    -3.0,
    15.5,
    -20.0,
    2.0,
    8.25,
]
PROVENANCE = {"source": "tests/test_h03_statistical_inference.py", "kind": "fixture"}

#: golden values recorded from the first canonical computation (never hand-guessed)
GOLDEN = {
    "seed": 7742499883139096555,
    "net_mean_observed": "-11.923077",
    "ci_low": "-17.442308",
    "ci_high": "-6.249519",
    "bootstrap_means_fingerprint": (
        "80b067d969d74e157f5ac840fe99c08398f2f05ec706926973a904692832a5ee"
    ),
}


def _locked_contract_path(tmp_path: Path) -> Path:
    """Self-contained locked contract (deterministic content, tmp location)."""
    path = tmp_path / "statistical_contract.json"
    if not path.exists():
        assert (
            persist_statistical_contract(
                build_statistical_contract(created_at_utc=FIXED_TS), path=path
            )
            == "CREATED"
        )
    return path


def _tampered_contract_path(
    tmp_path: Path, *, refingerprint: bool = True, **changes: object
) -> Path:
    body = {
        key: value
        for key, value in build_statistical_contract(created_at_utc=FIXED_TS).items()
        if key != "content_fingerprint"
    }
    body.update(changes)
    if refingerprint:
        body["content_fingerprint"] = contract_fingerprint(body)
    name = "tampered_" + "_".join(sorted(changes)) + ".json"
    path = tmp_path / name
    path.write_text(json.dumps(body, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _run(tmp_path: Path, **overrides: object) -> dict:
    kwargs: dict = {
        "direction": "long",
        "gross_returns_bps": FIXTURE_RETURNS,
        "returns_provenance": PROVENANCE,
        "contract_path": _locked_contract_path(tmp_path),
        "created_at_utc": FIXED_TS,
    }
    kwargs.update(overrides)
    return run_direction_inference(**kwargs)


def _contract_path(tmp_path: Path) -> Path:
    return _locked_contract_path(tmp_path)


# --- T1 / T2 : contract binding ----------------------------------------------


def test_t1_valid_locked_contract_is_accepted(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    stored = json.loads((tmp_path / "statistical_contract.json").read_text(encoding="utf-8"))
    assert artifact["contract_fingerprint"] == stored["content_fingerprint"]
    assert set(artifact) == set(INFERENCE_FIELDS) | {"content_fingerprint"}
    assert validate_inference_artifact(artifact, contract_path=_contract_path(tmp_path)) == artifact


def test_t2_stale_fingerprint_contract_is_rejected(tmp_path: Path) -> None:
    path = _tampered_contract_path(tmp_path, refingerprint=False, block_length=4)
    with pytest.raises(Exception):
        _run(tmp_path, contract_path=path)


def test_t2_changed_contract_content_is_rejected(tmp_path: Path) -> None:
    path = _tampered_contract_path(tmp_path, block_length=4)
    with pytest.raises(Exception):
        _run(tmp_path, contract_path=path)


# --- T3 / T4 : block construction and sample length --------------------------


def test_t3_blocks_are_contiguous_and_never_wrap() -> None:
    n, block_length = 13, 3
    rng = np.random.default_rng(7)
    for _ in range(50):
        idx = moving_block_resample_indices(n, block_length=block_length, rng=rng)
        assert len(idx) == n
        assert min(idx) >= 0
        assert max(idx) <= n - 1
        for start in range(0, len(idx), block_length):
            chunk = idx[start : start + block_length]
            assert chunk == list(range(chunk[0], chunk[0] + len(chunk)))
            assert chunk[0] <= n - block_length


def test_t4_replicate_sample_length_equals_n() -> None:
    idx = moving_block_resample_indices(13, block_length=3, rng=np.random.default_rng(0))
    assert len(idx) == 13
    with pytest.raises(H03InferenceError, match="BLOCK_LENGTH_INVALID"):
        moving_block_resample_indices(2, block_length=3, rng=np.random.default_rng(0))


# --- T5 / T6 : determinism and seed binding ----------------------------------


def test_t5_same_inputs_same_seed_distribution_and_ci(tmp_path: Path) -> None:
    first, second = _run(tmp_path), _run(tmp_path)
    for key in ("seed", "ci_low", "ci_high", "bootstrap_means_fingerprint"):
        assert first[key] == second[key]


def test_t6_changed_identity_material_changes_seed(tmp_path: Path) -> None:
    locked = json.loads(_locked_contract_path(tmp_path).read_text(encoding="utf-8"))
    params = contract_parameters(locked)
    base_seed, base_material = derive_h03_seed(params)
    assert base_material == [
        f"{name}={params[name]}" for name in params["seed_material_definition"]
    ]
    changed = dict(params)
    changed["evidence_ref"] = "f" * 64
    changed_seed, changed_material = derive_h03_seed(changed)
    assert changed_seed != base_seed
    assert changed_material != base_material
    other = dict(params)
    other["bootstrap_R"] = 2000
    assert derive_h03_seed(other)[0] != base_seed


# --- T7 / T8 / T9 / T10 : parameter deviation ---------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("block_length", 4),
        ("bootstrap_R", 4999),
        ("bootstrap_R", 5001),
        ("lower_tail", "0.05"),
        ("upper_tail", "0.95"),
        ("small_sample_correction", "T_QUANTILE"),
        ("small_sample_correction", "BCA"),
        ("small_sample_correction", "STUDENTIZED"),
    ],
)
def test_t7_to_t10_parameter_deviation_is_rejected(
    tmp_path: Path, field: str, value: object
) -> None:
    path = _tampered_contract_path(tmp_path, **{field: value})
    with pytest.raises(Exception):
        _run(tmp_path, contract_path=path)


# --- T11 : direction separation ------------------------------------------------


def test_t11_directions_are_computed_separately_never_pooled(tmp_path: Path) -> None:
    path = _locked_contract_path(tmp_path)
    long_a = _run(tmp_path, contract_path=path, direction="long")
    short_a = _run(
        tmp_path,
        contract_path=path,
        direction="short",
        gross_returns_bps=[-value for value in FIXTURE_RETURNS],
    )
    assert long_a["direction"] == "long"
    assert short_a["direction"] == "short"
    assert long_a["ci_low"] != short_a["ci_low"]
    assert long_a["content_fingerprint"] != short_a["content_fingerprint"]
    assert inference_artifact_path("long").name == "long.json"
    assert inference_artifact_path("short").name == "short.json"
    with pytest.raises(H03InferenceError, match="DIRECTION_INVALID"):
        _run(tmp_path, contract_path=path, direction="BOTH")


# --- T12 : invalid returns -----------------------------------------------------


@pytest.mark.parametrize(
    "returns",
    [
        [],
        [float("nan")],
        [float("inf")],
        [float("-inf")],
        ["abc"],
        [True],
    ],
)
def test_t12_invalid_returns_are_rejected(tmp_path: Path, returns: object) -> None:
    with pytest.raises(H03InferenceError):
        _run(tmp_path, gross_returns_bps=returns)


def test_t12_too_few_observations_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(H03InferenceError, match="INSUFFICIENT_OBSERVATIONS"):
        _run(tmp_path, gross_returns_bps=[1.0, 2.0])


# --- T13 : cost applied exactly once -------------------------------------------


def test_t13_cost_is_applied_exactly_once(tmp_path: Path) -> None:
    artifact = _run(tmp_path, gross_returns_bps=[17.0] * 13)
    assert artifact["cost_bps"] == "17"
    assert artifact["cost_applied_count"] == 1
    assert artifact["mean_observed"] == "17"
    assert artifact["net_mean_observed"] == "0"
    assert artifact["ci_low"] == "0"
    assert artifact["ci_high"] == "0"
    doubled = _run(tmp_path, gross_returns_bps=[34.0] * 13)
    assert doubled["net_mean_observed"] == "17"


# --- T14 / T15 / T16 : artifact integrity -------------------------------------


def test_t14_changing_one_field_changes_the_fingerprint(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    changed = json.loads(json.dumps(artifact))
    changed["ci_high"] = "-1.000000"
    body = {key: value for key, value in changed.items() if key != "content_fingerprint"}
    assert contract_fingerprint(body) != artifact["content_fingerprint"]


def test_t15_overwrite_protection(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    path = tmp_path / "long.json"
    contract_path = _contract_path(tmp_path)
    assert (
        persist_inference_artifact(artifact, path=path, contract_path=contract_path)
        == "CREATED"
    )
    assert (
        persist_inference_artifact(artifact, path=path, contract_path=contract_path)
        == "IDEMPOTENT"
    )
    other = _run(tmp_path, created_at_utc="2026-10-01T00:00:00Z")
    with pytest.raises(H03InferenceError, match="WRITE_CONFLICT"):
        persist_inference_artifact(other, path=path, contract_path=contract_path)
    assert load_inference_artifact(path, contract_path=contract_path) == artifact


def test_t16_disk_tamper_is_rejected_on_reload(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    path = tmp_path / "long.json"
    contract_path = _contract_path(tmp_path)
    persist_inference_artifact(artifact, path=path, contract_path=contract_path)
    tampered = json.loads(path.read_text(encoding="utf-8"))
    tampered["ci_low"] = "999"
    path.write_text(json.dumps(tampered, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(H03InferenceError):
        load_inference_artifact(path, contract_path=contract_path)


# --- T17 / T18 : Holm-Bonferroni ----------------------------------------------


def test_t17_holm_m2_step_down() -> None:
    assert holm_rejections([0.01, 0.04]) == [True, True]
    assert holm_rejections([0.03, 0.04]) == [False, False]
    assert holm_rejections([0.04, 0.01]) == [True, True]
    record = build_multiplicity_calculation(p_values={"long": 0.01, "short": 0.04})
    assert record["m"] == 2
    assert record["method"] == "HOLM_BONFERRONI"
    assert record["alpha"] == "0.05"
    assert record["holm_thresholds"] == ["0.025", "0.05"]
    assert record["rejections"] == [True, True]
    assert record["is_certification_verdict"] is False
    assert record["content_fingerprint"]


def test_t18_m1_is_rejected() -> None:
    with pytest.raises(H03InferenceError, match="MULTIPLICITY_M_INVALID"):
        holm_rejections([0.01])
    with pytest.raises(H03InferenceError, match="MULTIPLICITY_DIRECTIONS_INVALID"):
        build_multiplicity_calculation(p_values={"long": 0.01})
    with pytest.raises(H03InferenceError, match="P_VALUE_INVALID"):
        holm_rejections([0.01, 1.5])


# --- T19 / T20 : no consumer wiring, no legacy dependency ---------------------


def test_t19_no_consumer_wiring_and_no_legacy_dependency() -> None:
    import sigforge.application.h03_statistical_inference as module

    source = Path(module.__file__).read_text(encoding="utf-8")
    for name in (
        "build_qualification_result",
        "qualification_result_producer",
        "canonical_certification_path",
        "research_certification",
        "evidence_package_producer",
        "claim_plane_adapter",
        "candidate_formation",
    ):
        assert name not in source, name
    for name in (
        "legacy_adapter",
        "freqtrade",
        "shadow",
        "trade_service",
        "workflow",
        "paper_trade",
    ):
        assert name not in source, name


def test_t19_producer_writes_only_the_inference_artifact(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    directory = tmp_path / "inference"
    persist_inference_artifact(
        artifact,
        path=inference_artifact_path("long", directory=directory),
        contract_path=_contract_path(tmp_path),
    )
    assert sorted(item.name for item in directory.iterdir()) == ["long.json"]


# --- deterministic golden test -------------------------------------------------


def test_golden_values_are_stable(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    for key, expected in GOLDEN.items():
        assert artifact[key] == expected, key
    assert artifact["bootstrap_R"] == 5000
    assert artifact["block_length"] == 3
    assert artifact["n"] == 13


def test_golden_bootstrap_distribution_fingerprint_is_reproducible(tmp_path: Path) -> None:
    locked = json.loads(_locked_contract_path(tmp_path).read_text(encoding="utf-8"))
    params = contract_parameters(locked)
    seed, _ = derive_h03_seed(params)
    net = [value - 17.0 for value in FIXTURE_RETURNS]
    from sigforge.application.h03_statistical_inference import (
        moving_block_bootstrap_means,
    )

    means = moving_block_bootstrap_means(
        net, block_length=3, replicates=5000, seed=seed
    )
    assert bootstrap_means_fingerprint(means) == GOLDEN["bootstrap_means_fingerprint"]


# --- statistical sanity --------------------------------------------------------


def test_sanity_constant_series_collapses_to_a_point_interval(tmp_path: Path) -> None:
    # CI is expressed in NET space: constant GROSS = 17 bps -> NET = 0 -> [0, 0]
    net_zero = _run(tmp_path, gross_returns_bps=[17.0] * 13)
    assert net_zero["ci_low"] == "0"
    assert net_zero["ci_high"] == "0"
    assert net_zero["bootstrap_means_fingerprint"]
    # constant GROSS = 0 -> NET = -17: degenerate, finite, and still width 0
    gross_zero = _run(tmp_path, gross_returns_bps=[0.0] * 13)
    assert gross_zero["ci_low"] == "-17"
    assert gross_zero["ci_high"] == "-17"


def test_sanity_constant_positive_returns_are_finite(tmp_path: Path) -> None:
    artifact = _run(tmp_path, gross_returns_bps=[25.0] * 13)
    assert artifact["net_mean_observed"] == "8"
    assert artifact["ci_low"] == "8"
    assert artifact["ci_high"] == "8"
    for key in ("ci_low", "ci_high", "mean_observed", "net_mean_observed"):
        lowered = artifact[key].lower()
        assert "nan" not in lowered
        assert "inf" not in lowered


def test_sanity_n13_is_legal_but_flagged_as_small_sample(tmp_path: Path) -> None:
    artifact = _run(tmp_path)
    assert artifact["n"] == 13
    assert artifact["small_sample_correction"] == "NONE"
    assert artifact["small_sample_limitation"] is True
    assert "does NOT establish asymptotic validity" in artifact["small_sample_note"]


# --- optional: the real locked run artifact (skipped when absent) --------------


def test_real_locked_contract_artifact_if_present() -> None:
    if not Path(DEFAULT_CONTRACT_PATH).is_file():
        pytest.skip("run artifact not present in this checkout")
    from sigforge.application.statistical_contract import load_statistical_contract

    contract = load_statistical_contract()
    assert contract["content_fingerprint"] == (
        "366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64"
    )
    assert contract["inference_family"] == "MOVING_BLOCK_BOOTSTRAP"
    assert contract["block_length"] == 3
    assert contract["bootstrap_R"] == 5000
