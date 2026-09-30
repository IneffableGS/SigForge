"""VS-02C tests: H03 statistical contract (content-addressed design lock, T1-T16)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.statistical_contract import (
    CONTRACT_FIELDS,
    StatisticalContractError,
    build_statistical_contract,
    build_multiplicity_declaration,
    contract_fingerprint,
    load_statistical_contract,
    persist_multiplicity_declaration,
    persist_statistical_contract,
    validate_multiplicity_declaration,
    validate_statistical_contract,
)

FIXED_TS = "2026-09-30T12:00:00Z"


def _contract() -> dict:
    return build_statistical_contract(created_at_utc=FIXED_TS)


def _content() -> dict:
    contract = _contract()
    contract.pop("content_fingerprint")
    return contract


def _mutated(**changes) -> dict:
    """Frozen contract with exactly one field changed, fingerprint recomputed."""
    payload = _content()
    payload.update(changes)
    payload["content_fingerprint"] = contract_fingerprint(payload)
    return payload


# --- T1 / T4 : determinism ----------------------------------------------------


def test_t1_contract_serializes_deterministically() -> None:
    first = _contract()
    second = _contract()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    reversed_payload = dict(reversed(list(first.items())))
    assert contract_fingerprint(reversed_payload) == first["content_fingerprint"]


def test_t4_same_content_produces_same_fingerprint() -> None:
    assert _contract()["content_fingerprint"] == _contract()["content_fingerprint"]
    assert validate_statistical_contract(_contract()) == _contract()


# --- T2 / T3 : fingerprint is bound to content --------------------------------


def test_t2_fingerprint_matches_content() -> None:
    contract = _contract()
    assert contract["content_fingerprint"] == contract_fingerprint(_content())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("block_length", 5),
        ("block_length_rule", "DATA_DRIVEN"),
        ("bootstrap_R", 2000),
        ("inference_family", "HAC_NEWEY_WEST"),
        ("horizon_bars", 6),
        ("small_sample_correction", "T_QUANTILE"),
        ("seed_discipline", "CONSTANT_SEED"),
        ("multiplicity_m", 3),
    ],
)
def test_t3_changing_one_parameter_changes_fingerprint(
    field: str, value: object
) -> None:
    assert (
        _mutated(**{field: value})["content_fingerprint"]
        != _contract()["content_fingerprint"]
    )


# --- T5 : overwrite protection ------------------------------------------------


def test_t5_overwrite_with_different_content_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "statistical_contract.json"
    assert persist_statistical_contract(_contract(), path=path) == "CREATED"
    assert persist_statistical_contract(_contract(), path=path) == "IDEMPOTENT"
    # invalid content fails closed before the file is touched
    with pytest.raises(StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH"):
        persist_statistical_contract(_mutated(block_length=5), path=path)
    # valid but different content (a new declaration instant) is not overwritten
    later = build_statistical_contract(created_at_utc="2026-10-01T00:00:00Z")
    assert later["content_fingerprint"] != _contract()["content_fingerprint"]
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_WRITE_CONFLICT"
    ):
        persist_statistical_contract(later, path=path)
    assert json.loads(path.read_text(encoding="utf-8"))["block_length"] == 3


def test_persisted_content_round_trips_and_tamper_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "statistical_contract.json"
    persist_statistical_contract(_contract(), path=path)
    assert load_statistical_contract(path) == _contract()

    tampered = json.loads(path.read_text(encoding="utf-8"))
    tampered["block_length"] = 5
    path.write_text(json.dumps(tampered, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(StatisticalContractError):
        load_statistical_contract(path)


# --- T6 / T7 / T8 : identity binding -----------------------------------------


def test_t6_wrong_run_id_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH:research_run_id"
    ):
        validate_statistical_contract(_mutated(research_run_id="0" * 64))


def test_t7_wrong_evidence_ref_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH:evidence_ref"
    ):
        validate_statistical_contract(_mutated(evidence_ref="f" * 64))


def test_t8_wrong_hypothesis_ref_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH:hypothesis_ref"
    ):
        validate_statistical_contract(_mutated(hypothesis_ref="H04"))


# --- T9 : HD-1 semantics ------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("observation_semantics", "STATE"),
        ("observation_unit", "STATE_BAR"),
        ("horizon_bars", 6),
        ("overlap_policy", "REMOVE"),
        ("economic_opportunity_semantics", "DEFINED"),
        ("direction_sample_n", {"long": 497, "short": 447}),
    ],
)
def test_t9_hd1_semantics_mismatch_is_rejected(field: str, value: object) -> None:
    with pytest.raises(StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH"):
        validate_statistical_contract(_mutated(**{field: value}))


# --- T10 : HD-3 / HD-4 / HD-5 / HD-7 parameters -------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("block_length", 9),
        ("block_length_rule", "DATA_DRIVEN"),
        ("bootstrap_R", 200),
        ("seed_discipline", "CONSTANT_SEED"),
        ("seed_material_definition", ["hypothesis_ref"]),
        ("small_sample_correction", "BCA"),
        ("ci_construction", "NORMAL_APPROXIMATION"),
        ("tail_alpha", "0.10"),
        ("lower_tail", "0.05"),
    ],
)
def test_t10_parameter_mismatch_is_rejected(field: str, value: object) -> None:
    with pytest.raises(StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH"):
        validate_statistical_contract(_mutated(**{field: value}))


# --- T11 / T12 : multiplicity -------------------------------------------------


def test_t11_multiplicity_m1_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_MULTIPLICITY_M_NOT_2"
    ):
        validate_statistical_contract(_mutated(multiplicity_m=1))


@pytest.mark.parametrize("method", ["BONFERRONI", "NONE", "holm-bonferroni"])
def test_t11_multiplicity_method_variants_are_rejected(method: str) -> None:
    with pytest.raises(StatisticalContractError):
        validate_statistical_contract(_mutated(multiplicity_method=method))


def test_t12_multiplicity_m2_holm_is_accepted() -> None:
    accepted = _mutated(
        multiplicity_m=2,
        multiplicity_method="HOLM_BONFERRONI",
        multiplicity_governing_plane="CLAIM_PLANE",
    )
    assert validate_statistical_contract(accepted)["multiplicity_m"] == 2
    assert _contract()["multiplicity_m"] == 2
    assert _contract()["multiplicity_method"] == "HOLM_BONFERRONI"


# --- T13 / T14 / T15 : frozen thresholds --------------------------------------


def test_t13_22bps_mutation_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError,
        match="STATISTICAL_CONTRACT_MISMATCH:certification_hurdle_bps",
    ):
        validate_statistical_contract(_mutated(certification_hurdle_bps="22.5"))


def test_t14_17bps_mutation_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_MISMATCH:cost_bps"
    ):
        validate_statistical_contract(_mutated(cost_bps="18"))


def test_t15_n50_mutation_is_rejected() -> None:
    with pytest.raises(
        StatisticalContractError,
        match="STATISTICAL_CONTRACT_MISMATCH:certification_min_samples",
    ):
        validate_statistical_contract(_mutated(certification_min_samples=30))


# --- T16 : no new identity namespace ------------------------------------------


@pytest.mark.parametrize(
    "extra_key",
    [
        "statistical_contract_id",
        "identity_namespace",
        "binding_identity",
        "research_requirement_id",
        "human_gate_ref",
    ],
)
def test_t16_extra_identity_field_is_rejected(extra_key: str) -> None:
    payload = _content()
    payload[extra_key] = "x"
    payload["content_fingerprint"] = contract_fingerprint(payload)
    with pytest.raises(
        StatisticalContractError, match="STATISTICAL_CONTRACT_UNKNOWN_KEY"
    ):
        validate_statistical_contract(payload)


def test_contract_carries_no_identity_namespace_and_no_new_threshold() -> None:
    contract = _contract()
    assert "statistical_contract_id" not in CONTRACT_FIELDS
    assert set(contract) == set(CONTRACT_FIELDS) | {"content_fingerprint"}
    assert contract["certification_hurdle_bps"] == "22"
    assert contract["cost_bps"] == "17"
    assert contract["net_edge_floor_bps"] == "0"
    assert contract["certification_min_samples"] == 50
    assert contract["inference_family"] == "MOVING_BLOCK_BOOTSTRAP"
    assert contract["block_length_rule"] == "FIXED_PREDECLARED"
    assert contract["historical_directional_contract_drift"]["status"] == "REGISTERED"
    assert contract["multiplicity_prior_declaration"]["declared_m"] == 1


# --- multiplicity re-declaration artifact (m = 2) -----------------------------


def _declaration() -> dict:
    return build_multiplicity_declaration(
        statistical_contract_fingerprint=_contract()["content_fingerprint"],
        created_at_utc=FIXED_TS,
    )


def test_declaration_records_m2_and_supersedes_m1_without_editing_it() -> None:
    declaration = _declaration()
    assert declaration["m"] == 2
    assert declaration["method"] == "HOLM_BONFERRONI"
    assert declaration["supersedes"]["declared_m"] == 1
    assert declaration["supersedes"]["status"] == "HISTORICAL"
    assert (
        declaration["statistical_contract_ref"]["content_fingerprint"]
        == _contract()["content_fingerprint"]
    )
    assert validate_multiplicity_declaration(declaration) == declaration


def test_declaration_fingerprint_is_content_bound_and_persist_protects() -> None:
    declaration = _declaration()
    tampered = dict(declaration)
    tampered["m"] = 1
    with pytest.raises(StatisticalContractError):
        validate_multiplicity_declaration(tampered)


def test_declaration_persist_round_trip_and_conflict(tmp_path: Path) -> None:
    path = tmp_path / "multiplicity_declaration.json"
    assert persist_multiplicity_declaration(_declaration(), path=path) == "CREATED"
    assert persist_multiplicity_declaration(_declaration(), path=path) == "IDEMPOTENT"
    other = build_multiplicity_declaration(
        statistical_contract_fingerprint=_contract()["content_fingerprint"],
        created_at_utc="2026-10-01T00:00:00Z",
    )
    with pytest.raises(
        StatisticalContractError, match="MULTIPLICITY_DECLARATION_WRITE_CONFLICT"
    ):
        persist_multiplicity_declaration(other, path=path)
