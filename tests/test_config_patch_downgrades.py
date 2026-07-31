from sigforge.layer7_evolution.schema import ConfigPatch


def test_downgrades_defaults_empty_when_not_provided():
    patch = ConfigPatch()
    assert patch.downgrades == []
    assert isinstance(patch.downgrades, list)


def test_downgrades_provided_appears_in_model_dump():
    ids = ["hyp-001", "hyp-002"]
    patch = ConfigPatch(downgrades=ids)
    dumped = patch.model_dump()
    assert "downgrades" in dumped
    assert dumped["downgrades"] == ids
    assert patch.downgrades == ids


def test_legacy_fields_unchanged():
    patch = ConfigPatch(
        target_file="sigforge_alpha_status.yaml",
        adjustments={"agent_a": 0.1},
        dry_run=False,
    )
    assert patch.target_file == "sigforge_alpha_status.yaml"
    assert patch.adjustments == {"agent_a": 0.1}
    assert patch.dry_run is False
    # new field still defaults empty even when legacy fields are set
    assert patch.downgrades == []


def test_legacy_defaults_preserved():
    patch = ConfigPatch()
    assert patch.target_file == "sigforge_regime_weights.yaml"
    assert patch.regime == "ranging"
    assert patch.adjustments == {}
    assert patch.dry_run is True
    assert patch.message == ""