"""Discovery clean-UTC-day governance tests (research plane, no runtime).

The governed predicate authority is the unit contract's clean-day definition
(recorded in the governed discovery-ledger rules): a complete UTC day with a
sealed manifest, heartbeat continuity, coverage audit PASS, clock PASS,
watermark not THROTTLE/PAUSED, and WORM integrity PASS.

These tests pin the predicate, the ordered one-count-per-UTC-day arithmetic, the
fail-closed behaviour and the no-extension / no-result-dependence guarantees.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.clean_day import (
    ALLOWED_WATERMARK_STATES,
    CLEAN_DAY_PREDICATE_VERSION,
    OBSERVATION_CLOCK_PASS,
    OBSERVATION_HEARTBEAT_CONTINUOUS,
    STATE_COMPLETE,
    STATE_NOT_COMPLETE,
    DayIntegrityFacts,
    count_discovery_clean_days,
    day_facts_from_observation,
    evaluate_clean_day,
)
from sigforge.layer7_evolution.research.discovery_observation import (
    build_discovery_observation,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
GOVERNANCE = REPO_ROOT / "docs" / "governance"
UNIT = REPO_ROOT / "docs" / "research" / "H-BBO-CD-BTCUSDT-H6"
UNIT_CONTRACT = REPO_ROOT / "docs" / "research" / "2026-09-05-btc-only-current-data-contract-draft.md"

HISTORICAL_DAYS = ("2026-09-05", "2026-09-06", "2026-09-07")
WINDOW_START = "2026-10-01"
TARGET_DAYS = 30  # active spec (preregistration.v2.md) declares 30 clean UTC days


def _clean(utc_day: str) -> DayIntegrityFacts:
    return DayIntegrityFacts(
        utc_day=utc_day,
        manifest_sealed=True,
        heartbeat_continuous=True,
        coverage_status="PASS",
        clock_status="PASS",
        watermark_state="WARNING",
        worm_integrity="PASS",
    )


def _days(count: int, *, start_day: int = 1) -> list[DayIntegrityFacts]:
    return [_clean(f"2026-10-{day:02d}") for day in range(start_day, start_day + count)]


def _count(facts, *, target_days: int = TARGET_DAYS, window_start_day=WINDOW_START, excluded=()):
    return count_discovery_clean_days(
        facts,
        target_days=target_days,
        window_start_day=window_start_day,
        excluded_days=excluded,
    )


def _observation(**overrides):
    """A real DiscoveryObservation built with the repository's own vocabulary."""
    facts = {
        "utc_day": "2026-10-01",
        "unit_id": "H-BBO-CD-BTCUSDT-H6",
        "symbol": "BTCUSDT",
        "source": "binance-official-ws",
        "window_start": "2026-10-01T00:00:00Z",
        "window_end": "2026-10-01T23:59:59.999Z",
        "raw_message_count": 1_300_000,
        "observed_coverage": 1.0,
        "completeness": 1.0,
        "first_ts": "2026-10-01T00:00:00.100Z",
        "last_ts": "2026-10-01T23:59:59.900Z",
        "heartbeat_status": "HEALTHY",
        "reconnect_attempts": 0,
        "clock_status": "SYNCED",
        "data_integrity_status": "PASS",
        "source_config_contract_fingerprint": "8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8",
        "raw_evidence_ref": "manifests/2026-10-01.json",
    }
    facts.update(overrides)
    return build_discovery_observation(**facts)


def test_predicate_version_is_pinned() -> None:
    assert CLEAN_DAY_PREDICATE_VERSION == "clean-day-v1"


def test_clean_day_is_counted() -> None:
    verdict = evaluate_clean_day(_clean("2026-10-01"))
    assert verdict.clean is True
    assert verdict.reasons == ()
    assert _count(_days(1)).clean_day_count == 1


@pytest.mark.parametrize(
    "override, expected_reason",
    [
        ({"manifest_sealed": False}, "MANIFEST_NOT_SEALED"),
        ({"heartbeat_continuous": False}, "HEARTBEAT_NOT_CONTINUOUS"),
        ({"coverage_status": "FAIL"}, "COVERAGE_NOT_PASS"),
        ({"coverage_status": "UNKNOWN"}, "COVERAGE_NOT_PASS"),
        ({"clock_status": "FAIL"}, "CLOCK_NOT_PASS"),
        ({"worm_integrity": "FAIL"}, "WORM_INTEGRITY_NOT_PASS"),
        ({"watermark_state": "THROTTLE"}, "WATERMARK_BLOCKED"),
        ({"watermark_state": "PAUSED"}, "WATERMARK_BLOCKED"),
    ],
)
def test_non_clean_day_is_not_counted(override: dict, expected_reason: str) -> None:
    facts = DayIntegrityFacts(
        **{**_clean("2026-10-01").__dict__, **override}
    )
    verdict = evaluate_clean_day(facts)
    assert verdict.clean is False
    assert expected_reason in verdict.reasons
    state = _count([facts])
    assert state.clean_day_count == 0
    assert state.state == STATE_NOT_COMPLETE
    assert any(
        day == "2026-10-01" and expected_reason in reasons
        for day, reasons in state.non_clean_days
    )


def test_missing_or_unknown_signals_fail_closed() -> None:
    for override in (
        {"coverage_status": ""},
        {"clock_status": "UNKNOWN"},
        {"worm_integrity": ""},
        {"watermark_state": "SAFE?"},
    ):
        facts = DayIntegrityFacts(**{**_clean("2026-10-01").__dict__, **override})
        assert evaluate_clean_day(facts).clean is False


def test_duplicate_utc_day_is_counted_once() -> None:
    state = _count(_days(1) * 3)
    assert state.clean_day_count == 1
    assert state.clean_days == ("2026-10-01",)
    assert state.duplicate_conflict_days == ()


def test_conflicting_duplicate_days_fail_closed() -> None:
    good = _clean("2026-10-01")
    bad = DayIntegrityFacts(**{**good.__dict__, "coverage_status": "FAIL"})
    state = _count([good, bad])
    assert state.clean_day_count == 0
    assert state.duplicate_conflict_days == ("2026-10-01",)


def test_unordered_input_gives_a_deterministic_ordered_result() -> None:
    forward = _count(_days(3))
    backward = _count(list(reversed(_days(3))))
    shuffled = _count([_days(3)[1], _days(3)[0], _days(3)[2]])
    assert forward.clean_days == backward.clean_days == shuffled.clean_days
    assert forward.clean_days == ("2026-10-01", "2026-10-02", "2026-10-03")
    assert forward.clean_day_count == backward.clean_day_count == 3


def test_historical_three_days_are_excluded_from_the_new_window() -> None:
    facts = [_clean(day) for day in HISTORICAL_DAYS] + _days(2)
    state = _count(facts, excluded=HISTORICAL_DAYS)
    assert state.clean_day_count == 2
    assert {day for day, _ in state.excluded_days} == set(HISTORICAL_DAYS)
    assert all(day not in state.clean_days for day in HISTORICAL_DAYS)


def test_days_before_the_discovery_start_boundary_are_excluded() -> None:
    facts = [_clean("2026-09-30"), _clean("2026-10-01")]
    state = _count(facts)
    assert state.clean_days == ("2026-10-01",)
    assert [day for day, _ in state.excluded_days] == ["2026-09-30"]


def test_missing_discovery_start_boundary_counts_nothing() -> None:
    state = _count(_days(5), window_start_day=None)
    assert state.clean_day_count == 0
    assert state.state == STATE_NOT_COMPLETE
    assert all("NO_DISCOVERY_START_BOUNDARY" in reasons for _, reasons in state.excluded_days)


def test_active_spec_declares_target_30() -> None:
    v2 = (UNIT / "preregistration.v2.md").read_text(encoding="utf-8")
    amendment = json.loads(
        (UNIT / "amendments" / "001-discovery-window.json").read_text(encoding="utf-8")
    )
    assert "planned Discovery : 30 clean UTC days" in re.sub(r"\s+", " ", v2) or (
        "planned Discovery : 30 clean UTC days" in v2
    )
    assert amendment["new_value"] == TARGET_DAYS
    assert amendment["field"] == "discovery_window_days"


def test_below_target_is_not_complete_and_at_target_is_complete() -> None:
    assert _count(_days(TARGET_DAYS - 1)).state == STATE_NOT_COMPLETE
    assert _count(_days(TARGET_DAYS)).state == STATE_COMPLETE
    assert _count(_days(TARGET_DAYS - 1)).clean_day_count == TARGET_DAYS - 1


def test_completion_does_not_extend_or_require_more_than_the_target() -> None:
    state = _count(_days(TARGET_DAYS + 7))
    assert state.state == STATE_COMPLETE
    assert state.extension_allowed is False
    assert state.clean_day_count == TARGET_DAYS + 7
    assert "NO_AUTOMATIC_EXTENSION" in state.reasons


def test_a_non_clean_day_never_increases_the_count() -> None:
    facts = _days(TARGET_DAYS - 1)
    facts.append(
        DayIntegrityFacts(**{**_clean("2026-10-30").__dict__, "clock_status": "FAIL"})
    )
    state = _count(facts)
    assert state.clean_day_count == TARGET_DAYS - 1
    assert state.state == STATE_NOT_COMPLETE
    assert any(day == "2026-10-30" for day, _ in state.non_clean_days)


def test_module_has_no_result_dependent_inputs() -> None:
    """No performance/PnL/outcome parameter may influence the count."""
    banned = ("return", "pnl", "outcome", "performance", "edge", "ic", "signal", "result")
    for func in (evaluate_clean_day, count_discovery_clean_days):
        params = set(inspect.signature(func).parameters)
        assert not any(word in name.lower() for name in params for word in banned), params


def test_target_must_be_positive() -> None:
    with pytest.raises(ValueError):
        _count(_days(1), target_days=0)


def test_validation_and_thresholds_are_untouched() -> None:
    unit_contract = re.sub(
        r"\s+", " ", UNIT_CONTRACT.read_text(encoding="utf-8")
    )
    assert "PROPOSED_VALIDATION_CLEAN_DAYS = 60（HUMAN GATE REQUIRED）" in unit_contract
    planes = (GOVERNANCE / "2026-09-research-qualification-and-planes.md").read_text(
        encoding="utf-8"
    )
    assert ">= 200 valid IC observations per qualifying OOS cycle" in planes
    assert ">= 50   (existing certification evidence-chain requirement, unchanged)" in planes
    contract = (GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md").read_text(
        encoding="utf-8"
    )
    assert "min_samples=200   = minimum valid IC-observation count per qualifying OOS cycle" in contract


# --- evidence-vocabulary bridge (existing producers -> predicate inputs) ------ #


def test_bridge_uses_the_repositorys_existing_status_literals() -> None:
    observation = _observation()
    assert OBSERVATION_HEARTBEAT_CONTINUOUS == observation.heartbeat_status
    assert OBSERVATION_CLOCK_PASS == observation.clock_status
    assert observation.data_integrity_status == "PASS"


def test_bridge_maps_a_healthy_observation_day_to_a_clean_day() -> None:
    facts = day_facts_from_observation(
        _observation(),
        manifest_sealed=True,
        coverage_status="PASS",
        watermark_state="WARNING",
    )
    assert evaluate_clean_day(facts).clean is True
    assert _count([facts]).clean_day_count == 1


@pytest.mark.parametrize(
    "override, expected_reason",
    [
        ({"heartbeat_status": "DEGRADED"}, "HEARTBEAT_NOT_CONTINUOUS"),
        ({"heartbeat_status": ""}, "HEARTBEAT_NOT_CONTINUOUS"),
        ({"clock_status": "DRIFT"}, "CLOCK_NOT_PASS"),
        ({"clock_status": ""}, "CLOCK_NOT_PASS"),
        ({"data_integrity_status": "FAIL"}, "WORM_INTEGRITY_NOT_PASS"),
        ({"data_integrity_status": ""}, "WORM_INTEGRITY_NOT_PASS"),
    ],
)
def test_bridge_fails_closed_on_a_bad_observation_signal(
    override: dict, expected_reason: str
) -> None:
    facts = day_facts_from_observation(
        _observation(**override),
        manifest_sealed=True,
        coverage_status="PASS",
        watermark_state="SAFE",
    )
    verdict = evaluate_clean_day(facts)
    assert verdict.clean is False
    assert expected_reason in verdict.reasons
    assert _count([facts]).clean_day_count == 0


def test_bridge_fails_closed_on_bad_daily_evidence() -> None:
    base = {"manifest_sealed": True, "coverage_status": "PASS", "watermark_state": "SAFE"}
    for override, expected_reason in (
        ({"manifest_sealed": False}, "MANIFEST_NOT_SEALED"),
        ({"coverage_status": "FAIL"}, "COVERAGE_NOT_PASS"),
        ({"coverage_status": "UNKNOWN"}, "COVERAGE_NOT_PASS"),
        ({"watermark_state": "THROTTLE"}, "WATERMARK_BLOCKED"),
        ({"watermark_state": "PAUSED"}, "WATERMARK_BLOCKED"),
    ):
        facts = day_facts_from_observation(_observation(), **{**base, **override})
        assert expected_reason in evaluate_clean_day(facts).reasons


def test_watermark_rule_agrees_with_the_collector_fail_closed_rule() -> None:
    """The predicate must not invent a second watermark semantics."""
    from sigforge.layer1_data.sources.bookticker.disk_watermark import write_allowed

    states = ("SAFE", "WARNING", "THROTTLE", "PAUSED")
    assert set(ALLOWED_WATERMARK_STATES) == {state for state in states if write_allowed(state)}


# --- governance documentation ------------------------------------------------ #


def test_clean_day_accounting_is_documented_in_the_contract() -> None:
    contract = (GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md").read_text(
        encoding="utf-8"
    )
    assert "### 4.1 Discovery window accounting (clean UTC days)" in contract
    for marker in (
        "clean-day-v1",
        "clean_day.py",
        "NO_DISCOVERY_START_BOUNDARY",
        "no automatic extension",
        "no result dependence",
        "no ResearchUnit class, no registry, no database, no CLI, no runtime",
    ):
        assert marker in contract


def test_roadmap_records_the_clean_day_counter_without_runtime() -> None:
    roadmap = re.sub(
        r"\s+",
        " ",
        (GOVERNANCE / "2026-09-sigforge-development-roadmap.md").read_text(encoding="utf-8"),
    )
    assert "clean UTC calendar days" in roadmap
    assert "clean_day.py" in roadmap
    assert "no runtime, CLI, registry or database" in roadmap
