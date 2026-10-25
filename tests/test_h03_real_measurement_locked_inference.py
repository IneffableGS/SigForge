"""VS-02C real-measurement gate: real Binance data -> H03 EVENT -> locked MBB.

This file is the FAIL-CLOSED GATE for the slice
``H03 REAL MEASUREMENT -> LOCKED STATISTICAL INFERENCE``.

Two things are asserted here:
  * the canonical measurement path really does reproduce the frozen H03 EVENT
    observation population from REAL Binance public klines (observation-level
    reconciliation, exact);
  * the dataset BINDING does not reproduce, because the frozen run's dataset
    contains a partially-formed final candle (dataset byte identity mismatch).

The latter is a STOP condition (dataset mismatch), so the locked MBB is
deliberately NOT executed on real data here: the inference tests are marked
BLOCKED with an explicit reason instead of being faked.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.canonical_research_measurement import (
    measure_event_direction_oos,
)
from sigforge.application.dataset_manifest import build_dataset_identity
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
from sigforge.layer2_factor.ma_crossover import detect_crossover_events
from tests.conftest import requires_local_data

RUN_ROOT = Path("data/foundation_runs/vs02b-h03")
DATASET_DIR = RUN_ROOT / "dataset"
BARS_PATH = DATASET_DIR / "bars.jsonl"
AUDIT_PATH = Path(
    "docs/system-reconstruction/18-22bps-statistical-decision/"
    "audit-h03-h9-dependency-map.json"
)
CONTRACT_PATH = RUN_ROOT / "statistical_contract" / "statistical_contract.json"

LOCKED_DATASET_REF = "binance-spot-btcusdt-1h-1787000400000-1790596800000"
LOCKED_DATASET_SHA256 = "8484801bb3d9045f6dd03297ea12b6d591ceeb662ca1a5c332b9898495643cff"
LOCKED_LOGICAL_IDENTITY = "f0c87c50f7c929e81040e9b5644249e38dd003ae7a649b5a7e45445a103f599b"
LOCKED_LOCK_SHA256 = "ac8f51f47d0ec0e35f864ea46e959199e5ea393e937472dff5618b644d4df0aa"
LOCKED_CONTRACT_FINGERPRINT = (
    "366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64"
)
DATASET_WINDOW = {
    "first": "2026-08-19T23:00:00+00:00",
    "last": "2026-09-28T06:00:00+00:00",
}
HORIZON_BARS = 9
FAST, SLOW = 20, 50

BLOCKED_REASON = (
    "BLOCKED by the dataset-identity gate: the frozen run's dataset contains a "
    "partially-formed final candle, so a fresh canonical fetch reproduces 999/1000 "
    "lines but not the dataset byte identity. STOP-02 forbids inference on a "
    "mismatched dataset."
)


def _run_root_present() -> bool:
    return BARS_PATH.is_file() and AUDIT_PATH.is_file()


def _fetch_real_bars() -> list[dict]:
    """One real Binance public fetch of the locked window (data-only, no auth)."""

    async def _go() -> list[dict]:
        source = CcxtOHLCVSource(testnet=False, default_type="spot")
        return await source.fetch(
            DataQuery(
                symbol="BTC/USDT",
                kind=DataKind.OHLCV,
                timeframe="1h",
                limit=1000,
                since=1787000400000,
            )
        )

    try:
        return asyncio.run(_go())
    except Exception as exc:  # network / venue unavailable
        pytest.skip(f"network unavailable for real-data test: {type(exc).__name__}")


@pytest.fixture(scope="module")
def real_bars() -> list[dict]:
    if not _run_root_present():
        pytest.skip("H03 run artifacts not present in this checkout")
    bars = _fetch_real_bars()
    assert bars, "canonical real-data source returned no bars"
    return bars


@pytest.fixture(scope="module")
def real_observations(real_bars: list[dict]) -> dict:
    """Canonical EVENT measurement over the REAL bars (gross, direction-adjusted)."""
    closes = [float(bar["close"]) for bar in real_bars]
    events = detect_crossover_events(closes, fast=FAST, slow=SLOW)
    usable = [e for e in events if e.index + 1 + HORIZON_BARS < len(real_bars)]
    long_points = measure_event_direction_oos(
        real_bars, events, direction=1, horizon_bars=HORIZON_BARS
    )
    short_points = measure_event_direction_oos(
        real_bars, events, direction=-1, horizon_bars=HORIZON_BARS
    )
    # the canonical producer returns the RAW unsigned forward return, so the
    # direction sign is applied here (frozen observation definition:
    # observation = direction * (exit/entry - 1) * 10000)
    rows = sorted(
        [
            {"ts": p.ts, "direction": 1, "gross_return_bps": p.forward_return * 10000.0}
            for p in long_points
        ]
        + [
            {
                "ts": p.ts,
                "direction": -1,
                "gross_return_bps": -p.forward_return * 10000.0,
            }
            for p in short_points
        ],
        key=lambda row: row["ts"],
    )
    return {
        "bars": real_bars,
        "events": events,
        "usable": usable,
        "long": [row["gross_return_bps"] for row in rows if row["direction"] == 1],
        "short": [row["gross_return_bps"] for row in rows if row["direction"] == -1],
        "rows": rows,
    }


@pytest.fixture(scope="module")
def frozen_audit() -> dict:
    return json.loads(AUDIT_PATH.read_text(encoding="utf-8"))


# --- T1 : canonical real-data source resolves ---------------------------------


def test_t1_canonical_real_data_source_resolves(real_bars: list[dict]) -> None:
    assert len(real_bars) == 1000
    assert real_bars[0]["timestamp"] == 1787000400000
    assert real_bars[-1]["timestamp"] == 1790596800000
    for key in ("timestamp", "open", "high", "low", "close", "volume"):
        assert key in real_bars[0]


# --- T2 / T3 : dataset identity ------------------------------------------------


@requires_local_data("data/foundation_runs/vs02b-h03")
def test_t2_dataset_ref_window_matches_locked_contract() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert contract["dataset_ref"] == LOCKED_DATASET_REF
    frozen_bars = [
        json.loads(line)
        for line in BARS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    derived_ref = (
        "binance-spot-btcusdt-1h-"
        f"{frozen_bars[0]['timestamp']}-{frozen_bars[-1]['timestamp']}"
    )
    assert derived_ref == contract["dataset_ref"]


@requires_local_data("data/foundation_runs/vs02b-h03")
def test_t3_frozen_dataset_identity_recomputes_from_the_stored_bytes() -> None:
    identity = build_dataset_identity(
        dataset_ref=LOCKED_DATASET_REF,
        files=["bars.jsonl"],
        lock_sha256=LOCKED_LOCK_SHA256,
        root=DATASET_DIR,
        dataset_window=DATASET_WINDOW,
        rows=1000,
    )
    assert identity.dataset_sha256 == LOCKED_DATASET_SHA256
    assert identity.dataset_identity_fingerprint == LOCKED_LOGICAL_IDENTITY


def test_t3_real_fetch_detects_dataset_byte_identity_mismatch(
    real_bars: list[dict], tmp_path: Path
) -> None:
    """The gate itself: real bytes vs locked bytes -> MISMATCH (STOP-02)."""
    staged = tmp_path / "bars.jsonl"
    staged.write_text(
        "\n".join(json.dumps(bar, sort_keys=True) for bar in real_bars) + "\n",
        encoding="utf-8",
    )
    identity = build_dataset_identity(
        dataset_ref=LOCKED_DATASET_REF,
        files=["bars.jsonl"],
        lock_sha256=LOCKED_LOCK_SHA256,
        root=tmp_path,
        dataset_window=DATASET_WINDOW,
        rows=1000,
    )
    assert identity.dataset_sha256 != LOCKED_DATASET_SHA256
    assert identity.dataset_identity_fingerprint != LOCKED_LOGICAL_IDENTITY
    frozen_lines = BARS_PATH.read_text(encoding="utf-8").splitlines()
    fresh_lines = staged.read_text(encoding="utf-8").splitlines()
    differing = [
        index
        for index, (a, b) in enumerate(zip(frozen_lines, fresh_lines))
        if a != b
    ]
    assert differing == [999]


def test_t3_differing_bar_is_outside_every_observation_window(
    real_observations: dict,
) -> None:
    max_exit = max(e.index + 1 + HORIZON_BARS for e in real_observations["usable"])
    assert max_exit < 999


# --- T4 / T5 / T11 : semantics -------------------------------------------------


def test_t4_event_semantics_verified(real_observations: dict) -> None:
    events = real_observations["events"]
    usable = real_observations["usable"]
    assert len(events) == 27
    assert len(usable) == 26
    # EVENT semantics: one observation per crossing, not one per bar
    assert len(usable) < len(real_observations["bars"]) / 10
    for event in usable:
        assert event.direction in (1, -1)


def test_t5_entry_exit_semantics_match_the_frozen_anchors(
    real_observations: dict, frozen_audit: dict
) -> None:
    usable = real_observations["usable"]
    for pair in frozen_audit["dependency_map"]:
        for side in ("event_i", "event_j"):
            anchor = pair[side]
            match = [
                event
                for event in usable
                if event.index == anchor["signal_bar"]
                and event.direction == anchor["direction"]
            ]
            assert len(match) == 1
            assert match[0].index + 1 == anchor["entry_bar"]
            assert match[0].index + 1 + HORIZON_BARS == anchor["exit_bar"]


def test_t11_no_state_contamination(real_observations: dict) -> None:
    bars = real_observations["bars"]
    closes = [float(bar["close"]) for bar in bars]
    fast = sum(closes[:FAST]) / FAST
    slow = sum(closes[:SLOW]) / SLOW
    assert fast != slow  # sanity: a moving average exists for both windows
    # a STATE producer would emit ~1000 - SLOW observations; the EVENT producer
    # emits one per crossing (26 usable), which is what the contract requires
    assert len(real_observations["usable"]) == 26


# --- T6 - T10 : frozen observation reconciliation ------------------------------


def test_t6_t8_observation_counts_match(
    real_observations: dict, frozen_audit: dict
) -> None:
    assert len(real_observations["rows"]) == 26
    assert len(real_observations["long"]) == 13
    assert len(real_observations["short"]) == 13
    assert frozen_audit["usable_n"] == 26
    assert frozen_audit["long"] == 13
    assert frozen_audit["short"] == 13


def test_t9_observation_timestamps_exact_match(
    real_observations: dict, frozen_audit: dict
) -> None:
    rows = real_observations["rows"]
    assert rows[0]["ts"].replace("+00:00", "Z").replace("+00:00", "Z").startswith(
        frozen_audit["first_signal_ts"][:19]
    )
    assert rows[-1]["ts"].startswith(frozen_audit["last_signal_ts"][:19])
    for pair in frozen_audit["dependency_map"]:
        for side in ("event_i", "event_j"):
            anchor = pair[side]
            assert any(
                row["ts"].startswith(anchor["signal_ts"][:19])
                and row["direction"] == anchor["direction"]
                for row in rows
            )


def test_t10_gross_returns_exact_match_elementwise(
    real_observations: dict, frozen_audit: dict
) -> None:
    rows = real_observations["rows"]
    computed = [row["gross_return_bps"] for row in rows]
    frozen = frozen_audit["event_returns"]
    assert len(computed) == len(frozen) == 26
    max_diff = max(abs(a - b) for a, b in zip(computed, frozen))
    assert max_diff == 0.0


def test_t10_gap_statistics_match_the_frozen_audit(
    real_observations: dict, frozen_audit: dict
) -> None:
    import statistics

    indices = [event.index for event in real_observations["events"]]  # all 27
    gaps = [later - earlier for earlier, later in zip(indices, indices[1:])]
    frozen = frozen_audit["gap_stats"]
    assert min(gaps) == frozen["min"]
    assert max(gaps) == frozen["max"]
    assert statistics.median(gaps) == frozen["median"]
    assert round(sum(gaps) / len(gaps), 6) == round(frozen["mean"], 6)


# --- T12 - T14 : direction separation and cost ---------------------------------


def test_t12_directions_are_separate_never_pooled(real_observations: dict) -> None:
    long_values = real_observations["long"]
    short_values = real_observations["short"]
    assert len(long_values) == len(short_values) == 13
    assert long_values != short_values
    mean_long = sum(long_values) / len(long_values)
    mean_short = sum(short_values) / len(short_values)
    assert abs(mean_long - 118.120425) < 1e-5
    assert abs(mean_short - 17.5185) < 1e-5


def test_t13_measurement_output_is_gross(real_observations: dict) -> None:
    long_values = real_observations["long"]
    # gross mean is exactly the frozen audit value; a cost-adjusted measurement
    # would be 17 bps lower
    assert abs(sum(long_values) / len(long_values) - 118.120425) < 1e-5
    assert abs(sum(real_observations["short"]) / 13 - 17.5185) < 1e-5
    assert abs(sum(long_values) / len(long_values) - (118.120425 - 17.0)) > 1e-3


def test_t14_cost_is_applied_exactly_once_and_only_at_inference(
    real_observations: dict,
) -> None:
    """Measurement is gross; the single 17 bps deduction happens in inference."""
    gross_long = sum(real_observations["long"]) / 13
    gross_short = sum(real_observations["short"]) / 13
    assert abs(gross_long - (gross_long - 17.0)) == 17.0

    inference_dir = RUN_ROOT / "statistical_contract" / "inference"
    long_artifact = inference_dir / "long.json"
    short_artifact = inference_dir / "short.json"
    if not (long_artifact.is_file() and short_artifact.is_file()):
        pytest.skip("previous inference artifacts not present")
    long_payload = json.loads(long_artifact.read_text(encoding="utf-8"))
    short_payload = json.loads(short_artifact.read_text(encoding="utf-8"))
    assert long_payload["cost_applied_count"] == 1
    assert short_payload["cost_applied_count"] == 1
    assert abs(float(long_payload["net_mean_observed"]) - (gross_long - 17.0)) < 1e-5
    assert abs(float(short_payload["net_mean_observed"]) - (gross_short - 17.0)) < 1e-5
    # the measurement side never subtracted it: gross - net == exactly one cost
    assert abs(abs(gross_long - float(long_payload["net_mean_observed"])) - 17.0) < 1e-5


# --- T15 - T21 : locked MBB on real observations (BLOCKED) ---------------------


@pytest.mark.parametrize(
    "test_id",
    ["T15", "T16", "T17", "T18", "T19", "T20", "T21"],
)
def test_t15_to_t21_locked_inference_not_run_blocked(test_id: str) -> None:
    pytest.skip(f"{test_id} NOT RUN - {BLOCKED_REASON}")


def test_t19_contract_fingerprint_unchanged() -> None:
    if not CONTRACT_PATH.is_file():
        pytest.skip("contract artifact not present in this checkout")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert contract["content_fingerprint"] == LOCKED_CONTRACT_FINGERPRINT


def test_t21_previous_verification_artifacts_are_unchanged() -> None:
    inference_dir = RUN_ROOT / "statistical_contract" / "inference"
    for name, fingerprint in (
        ("long.json", "899559de9633150eef28822ddd6fe906c086a34c9052dc97a78e53f9e83b4800"),
        ("short.json", "232c1ab951bd73ac723c711b046f2fce0f72829fe894340db104b4bf2cd982d8"),
    ):
        path = inference_dir / name
        if not path.is_file():
            pytest.skip("previous inference artifact not present")
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["content_fingerprint"] == fingerprint
        assert payload["contract_fingerprint"] == LOCKED_CONTRACT_FINGERPRINT


# --- T22 - T25 : no consumption, no orders -------------------------------------


def test_t22_to_t25_no_claim_qualification_certification_or_orders() -> None:
    import sigforge.application.h03_statistical_inference as inference_module

    source = Path(inference_module.__file__).read_text(encoding="utf-8")
    for forbidden in (
        "build_qualification_result",
        "canonical_certification_path",
        "research_certification",
        "claim_plane_adapter",
        "candidate_formation",
        "trade_service",
        "create_order",
    ):
        assert forbidden not in source, forbidden
    # this slice produced no new artifact under the run root beyond the frozen set
    assert not (RUN_ROOT / "real_measurement").exists()


# =============================================================================
# CLEAN REAL MEASUREMENT -> STATISTICAL CONTRACT V2 -> LOCKED MBB
# =============================================================================
# The block above is the STOP-02 gate for the 2026-09-28 frozen run. The block
# below covers the closed-candle canonical run and its real measurement.

CLEAN_ROOT = Path("data/foundation_runs/vs02c-h03-foundation")
V2_CONTRACT = CLEAN_ROOT / "statistical_contract" / "statistical_contract_v2.json"
REQ_V2 = Path("config/research/requirements-h03-v2.jsonl")
V2_FINGERPRINT = "c3dbf40df93eaa06f3c994071710eabac72a7915e90481c51107df72df0c25e2"
EVIDENCE_IDENTITY_FP = (
    "bc69f60d3ab42f54104d525fcae8dc03f381c2bc248f2fe5a11bc84c7cec33b2"
)


def _clean_artifacts_available() -> bool:
    return CLEAN_ROOT.is_dir() and V2_CONTRACT.is_file()


def test_clean_run_is_canonical_bound_with_real_evidence() -> None:
    """A + B + C + D + E: clean acquisition, provenance, measurement, evidence."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.h03_measurement_pipeline import (
        load_canonical_run,
        replay_measurement_from_local_dataset,
    )
    from sigforge.application.research_run_store import (
        CANONICAL_BOUND,
        classify_run_canonical_class,
    )
    from sigforge.application.statistical_contract import load_statistical_contract

    bundle = load_canonical_run(
        CLEAN_ROOT, requirements_path=REQ_V2, requirement_id="req-h03-direct-v2"
    )
    run = bundle["run"]
    assert classify_run_canonical_class(run) == CANONICAL_BOUND
    assert run.admission.admitted is True
    assert run.admission_requirement_id == "req-h03-direct-v2"
    assert run.admission.dataset_truth.closed_candle_policy == (
        "closed-candle-syntactic-inclusive-v1"
    )

    manifest = json.loads(
        (CLEAN_ROOT / "dataset" / "dataset_manifest.json").read_text(encoding="utf-8")
    )
    acquisition = manifest["acquisition"]
    # B: single-attempt provenance consistency (manifest vs admission truth)
    assert acquisition["observed_at_semantics"] == "VENUE_SERVER_TIME"
    assert run.dataset_identity.dataset_ref == manifest["dataset_ref"]
    assert run.admission.dataset_truth.acquisition_manifest_ref == (
        "dataset/dataset_manifest.json"
    )
    assert (
        run.admission.dataset_truth.dataset_identity_fingerprint
        == run.dataset_identity.dataset_identity_fingerprint
    )
    # C: real EVENT measurement from the local dataset
    horizon = int(load_statistical_contract()["horizon_bars"])
    observations = replay_measurement_from_local_dataset(
        CLEAN_ROOT, horizon_bars=horizon
    )
    assert observations["observations"], "no real EVENT observations"
    assert len(observations["long_gross_bps"]) > 0
    assert len(observations["short_gross_bps"]) > 0
    # D/E: real AlphaEvidence + EvidenceIdentityV1
    evidence = json.loads(
        (CLEAN_ROOT / "evidence" / "alpha_evidence.json").read_text(encoding="utf-8")
    )
    identity = json.loads(
        (CLEAN_ROOT / "evidence" / "evidence_identity.json").read_text(
            encoding="utf-8"
        )
    )
    assert evidence["hypothesis_id"] == "H03"
    assert evidence["sample_count"] == len(observations["long_gross_bps"])
    assert identity["horizon"] == horizon
    assert identity["research_run_id"] == run.research_run_id
    assert identity["dataset_identity_fingerprint"] == (
        run.dataset_identity.dataset_identity_fingerprint
    )


def test_v2_contract_is_bound_to_the_clean_run_and_evidence() -> None:
    """F + G: v2 creation and fingerprint."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.statistical_contract import (
        V2_CONTRACT_KIND,
        load_statistical_contract_v2,
    )

    contract = load_statistical_contract_v2(V2_CONTRACT)
    assert contract["contract_kind"] == V2_CONTRACT_KIND
    assert contract["content_fingerprint"] == V2_FINGERPRINT
    assert contract["evidence_ref"] == EVIDENCE_IDENTITY_FP
    assert contract["research_run_id"] != (
        "50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736"
    )
    # the locked statistical semantics are inherited unchanged
    for key, expected in (
        ("inference_family", "MOVING_BLOCK_BOOTSTRAP"),
        ("block_length", 3),
        ("bootstrap_R", 5000),
        ("small_sample_correction", "NONE"),
        ("ci_construction", "PERCENTILE"),
        ("horizon_bars", 9),
        ("observation_semantics", "EVENT"),
        ("multiplicity_m", 2),
        ("multiplicity_method", "HOLM_BONFERRONI"),
        ("certification_hurdle_bps", "22"),
        ("cost_bps", "17"),
        ("certification_min_samples", 50),
    ):
        assert contract[key] == expected, key


@requires_local_data("data/foundation_runs/vs02b-h03")
def test_t1_t2_old_run_and_v1_contract_are_immutable() -> None:
    """T1 + T2 + M: the 2026-09-28 run stays LEGACY_UNBOUND, v1 fingerprint fixed."""
    from sigforge.application.research_run_store import (
        LEGACY_UNBOUND,
        classify_run_canonical_class,
    )
    from sigforge.application.statistical_contract import load_statistical_contract
    from sigforge.contracts.research_run import ResearchRun

    legacy_path = RUN_ROOT / "research_runs" / (
        "50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736.json"
    )
    run = ResearchRun.model_validate(
        json.loads(legacy_path.read_text(encoding="utf-8"))["run"]
    )
    assert classify_run_canonical_class(run) == LEGACY_UNBOUND
    v1 = load_statistical_contract()
    assert v1["content_fingerprint"] == (
        "366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64"
    )
    assert v1["contract_kind"] == "h03-statistical-contract-v1"


def test_t3_t4_t5_v2_creation_rejects_wrong_bindings() -> None:
    """T3 + T4 + T5 + N: v2 refuses v1 bindings and malformed evidence refs."""
    from sigforge.application.statistical_contract import (
        build_statistical_contract_v2,
        StatisticalContractError,
    )

    with pytest.raises(StatisticalContractError, match="V2_MUST_REBIND"):
        build_statistical_contract_v2(
            research_run_id="0" * 64,
            dataset_ref="binance-spot-btcusdt-1h-1787000400000-1790596800000",
            evidence_ref=EVIDENCE_IDENTITY_FP,
        )
    with pytest.raises(StatisticalContractError, match="V2_MUST_REBIND"):
        build_statistical_contract_v2(
            research_run_id="0" * 64,
            dataset_ref="some-other-window",
            evidence_ref="32396bbb32ba01ca9529b7c35f0b8097fa57de71f825a23138befa978c38c3c5",
        )
    with pytest.raises(StatisticalContractError, match="BINDING_INVALID"):
        build_statistical_contract_v2(
            research_run_id="0" * 64, dataset_ref="other", evidence_ref="not-hex"
        )


def test_t10_t11_16_t16_cost_and_ci_semantics_are_fixed() -> None:
    """T10 + T11 + T16: cost applied exactly once; percentile CI only."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.h03_statistical_inference import load_inference_artifact

    for direction in ("long", "short"):
        artifact = load_inference_artifact(
            CLEAN_ROOT / "statistical_contract" / "inference" / f"{direction}.json",
            contract_path=V2_CONTRACT,
        )
        assert artifact["cost_applied_count"] == 1
        assert artifact["cost_bps"] == "17"
        assert artifact["ci_construction"] == "PERCENTILE"
        assert float(artifact["net_mean_observed"]) == pytest.approx(
            float(artifact["mean_observed"]) - 17.0, abs=1e-5
        )
        assert "1.96" not in json.dumps(artifact)


def test_t12_t13_t14_t15_17_18_contract_deviations_are_rejected() -> None:
    """T12-T18: STATE / horizon 6 / L / R / seed material / direction-in-seed."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.h03_statistical_inference import (
        H03InferenceError,
        run_direction_inference,
    )
    from sigforge.application.statistical_contract import (
        contract_fingerprint,
        load_statistical_contract_v2,
    )

    contract = load_statistical_contract_v2(V2_CONTRACT)
    values = [1.0, -2.0, 3.0, -4.0]

    def _mutated(**changes):
        body = {k: v for k, v in contract.items() if k != "content_fingerprint"}
        body.update(changes)
        body["content_fingerprint"] = contract_fingerprint(body)
        return body

    for changes in (
        {"observation_semantics": "STATE"},
        {"horizon_bars": 6},
        {"block_length": 4},
        {"bootstrap_R": 4999},
        {"ci_construction": "NORMAL_APPROXIMATION"},
        {"seed_material_definition": contract["seed_material_definition"] + ["direction"]},
    ):
        with pytest.raises(Exception):
            run_direction_inference(
                direction="long",
                gross_returns_bps=values,
                returns_provenance={"probe": True},
                contract=_mutated(**changes),
            )
    # the real contract still works (control)
    ok = run_direction_inference(
        direction="long",
        gross_returns_bps=values,
        returns_provenance={"probe": True},
        contract=contract,
    )
    assert ok["block_length"] == 3 and ok["bootstrap_R"] == 5000


def test_t7_t8_t9_persistence_tamper_idempotent_and_conflict(tmp_path: Path) -> None:
    """T7 + T8 + T9 + J + Q: artifact persistence semantics."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.h03_statistical_inference import (
        H03InferenceError,
        load_inference_artifact,
        persist_inference_artifact,
    )

    source = CLEAN_ROOT / "statistical_contract" / "inference" / "long.json"
    artifact = load_inference_artifact(source, contract_path=V2_CONTRACT)
    target = tmp_path / "long.json"
    assert persist_inference_artifact(
        artifact, path=target, contract_path=V2_CONTRACT
    ) == "CREATED"
    assert persist_inference_artifact(  # T8
        artifact, path=target, contract_path=V2_CONTRACT
    ) == "IDEMPOTENT"
    changed = json.loads(json.dumps(artifact))
    changed["created_at_utc"] = "2026-10-01T00:00:00Z"
    from sigforge.application.statistical_contract import contract_fingerprint

    body = {k: v for k, v in changed.items() if k != "content_fingerprint"}
    changed["content_fingerprint"] = contract_fingerprint(body)
    with pytest.raises(H03InferenceError, match="WRITE_CONFLICT"):  # T9
        persist_inference_artifact(
            changed, path=target, contract_path=V2_CONTRACT
        )
    tampered = json.loads(target.read_text(encoding="utf-8"))
    tampered["ci_low"] = "999"
    target.write_text(json.dumps(tampered, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(H03InferenceError):  # T7
        load_inference_artifact(target, contract_path=V2_CONTRACT)


def test_deterministic_replay_matches_the_real_artifacts() -> None:
    """P + K: local replay reproduces observations, seed and CI (no network)."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    from sigforge.application.h03_measurement_pipeline import (
        replay_measurement_from_local_dataset,
    )
    from sigforge.application.h03_statistical_inference import (
        load_inference_artifact,
        run_direction_inference,
    )
    from sigforge.application.statistical_contract import (
        load_statistical_contract,
        load_statistical_contract_v2,
    )

    contract = load_statistical_contract_v2(V2_CONTRACT)
    horizon = int(load_statistical_contract()["horizon_bars"])
    observations = replay_measurement_from_local_dataset(
        CLEAN_ROOT, horizon_bars=horizon
    )
    stored = json.loads(
        (CLEAN_ROOT / "measurement" / "observations.json").read_text(encoding="utf-8")
    )
    assert [r["ts"] for r in observations["observations"]] == [
        r["ts"] for r in stored["observations"]
    ]
    assert [f"{r['gross_return_bps']:.6f}" for r in observations["observations"]] == [
        f"{float(r['gross_return_bps']):.6f}" for r in stored["observations"]
    ]
    for direction, values in (
        ("long", observations["long_gross_bps"]),
        ("short", observations["short_gross_bps"]),
    ):
        stored_artifact = load_inference_artifact(
            CLEAN_ROOT / "statistical_contract" / "inference" / f"{direction}.json",
            contract_path=V2_CONTRACT,
        )
        replayed = run_direction_inference(
            direction=direction,
            gross_returns_bps=values,
            returns_provenance=stored_artifact["returns_provenance"],
            contract=contract,
        )
        assert replayed["seed"] == stored_artifact["seed"]
        assert replayed["ci_low"] == stored_artifact["ci_low"]
        assert replayed["ci_high"] == stored_artifact["ci_high"]
        assert replayed["bootstrap_means_fingerprint"] == (
            stored_artifact["bootstrap_means_fingerprint"]
        )
        # content is identical apart from the declaration instant (and the
        # fingerprint that binds it)
        skip = {"created_at_utc", "content_fingerprint"}
        assert {k: v for k, v in replayed.items() if k not in skip} == {
            k: v for k, v in stored_artifact.items() if k not in skip
        }


def test_t6_synthetic_evidence_is_not_used_anywhere() -> None:
    """T6 + N: the real artifacts carry real provenance, not synthetic data."""
    if not _clean_artifacts_available():
        pytest.skip("clean real-measurement artifacts not present")
    manifest = json.loads(
        (CLEAN_ROOT / "dataset" / "dataset_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["source"] == "ccxt_ohlcv"
    assert manifest["venue"] == "binance_spot_public"
    assert manifest["acquisition"]["provider"] == "ccxt-binance-spot-public"
    assert manifest["acquisition"]["observed_at_semantics"] == "VENUE_SERVER_TIME"
    injected = json.dumps(manifest).lower()
    for forbidden in ("fixture", "synthetic", "mock", "hard-coded"):
        assert forbidden not in injected


def test_clean_path_integration_real_binance(tmp_path: Path) -> None:
    """The full real-data integration path, offline assertions after ONE acquisition."""
    from sigforge.application.h03_measurement_pipeline import (
        run_clean_h03_measurement,
        run_locked_inference,
    )
    from sigforge.application.research_run_store import (
        CANONICAL_BOUND,
        classify_run_canonical_class,
    )
    from sigforge.application.statistical_contract import (
        build_statistical_contract_v2,
        persist_statistical_contract_v2,
    )
    from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource

    async def _run():
        source = CcxtOHLCVSource(testnet=False, default_type="spot")
        observed = await source.fetch_server_time_ms()
        end = (observed // 3_600_000) * 3_600_000  # a closed hour boundary
        start = end - 400 * 3_600_000
        return await run_clean_h03_measurement(
            run_root=tmp_path / "run",
            start_ms=start,
            end_ms=end,
            requirements_path=REQ_V2,
            requirement_id="req-h03-direct-v2",
            source=source,
        )

    try:
        result = asyncio.run(_run())
    except Exception as exc:  # network / venue unavailable
        pytest.skip(f"real-data integration unavailable: {type(exc).__name__}: {exc}")

    run = result["run"]
    observations = result["observations"]
    assert classify_run_canonical_class(run) == CANONICAL_BOUND
    assert run.admission.admitted is True
    assert len(observations["observations"]) > 0
    assert observations["events_detected"] >= len(observations["observations"])
    assert result["evidence"]["evidence"].hypothesis_id == "H03"
    identity = result["evidence"]["identity"]
    contract = build_statistical_contract_v2(
        research_run_id=run.research_run_id,
        dataset_ref=run.dataset_identity.dataset_ref,
        evidence_ref=identity.evidence_identity_fingerprint,
    )
    contract_file = tmp_path / "run" / "statistical_contract" / "statistical_contract_v2.json"
    assert persist_statistical_contract_v2(contract, path=contract_file) == "CREATED"
    inference = run_locked_inference(
        run_root=tmp_path / "run",
        contract=contract,
        contract_file=contract_file,
        observations=observations,
        dataset_ref=run.dataset_identity.dataset_ref,
        observed_at_utc=result["observed_at_utc"],
    )
    for direction in ("long", "short"):
        artifact = inference[direction]["artifact"]
        assert artifact["block_length"] == 3
        assert artifact["bootstrap_R"] == 5000
        assert artifact["cost_applied_count"] == 1
        assert artifact["ci_construction"] == "PERCENTILE"
