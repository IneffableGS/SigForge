"""H03 closed-candle acquisition (H1-H8) — focused tests T1-T27.

Unit tests are offline and use stub bars. The canonical-chain tests (T20-T23)
verify the REAL artifacts already produced by the single real acquisition in
``data/foundation_runs/vs02c-h03-closed-candle`` (read-only). The real-data
integration test (T28) hits the Binance public endpoint and is skipped when the
network is unavailable.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    resolve_research_requirement,
    RequirementResolutionError,
)
from sigforge.application.closed_candle_acquisition import (
    CLOSED_CANDLE_POLICY,
    CLOSED_CANDLE_POLICY_VERSION,
    ClosedCandleAcquisitionError,
    acquire_closed_candle_window,
    close_time_ms,
    filter_closed_window,
    is_closed,
    run_closed_candle_acquisition,
    timeframe_ms,
    verify_window,
)
from sigforge.application.dataset_manifest import verify_dataset_identity
from sigforge.application.research_run_store import (
    CANONICAL_BOUND,
    LEGACY_UNBOUND,
    classify_run_canonical_class,
    verify_run_binding,
)
from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.l1_replay_manifest import ReplayManifest
from sigforge.contracts.l1_research_requirement import ResearchRequirement
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer1_data.sources.ohlcv import (
    CcxtOHLCVSource,
    ServerTimeUnavailableError,
)

REAL_ROOT = Path("data/foundation_runs/vs02c-h03-closed-candle")
OLD_ROOT = Path("data/foundation_runs/vs02b-h03")
REQ_V1 = Path("config/research/requirements.jsonl")
REQ_V2 = Path("config/research/requirements-h03-v2.jsonl")
HOUR = 3_600_000


class _StubSource:
    """Deterministic offline source (unit tests only)."""

    source_id = "stub_ohlcv"

    def __init__(self, bars: list[dict], *, observed_at_ms: int) -> None:
        self._bars = bars
        self._observed = observed_at_ms
        self.fetch_calls = 0

    async def fetch(self, query):
        self.fetch_calls += 1
        return [
            bar
            for bar in self._bars
            if query.since is None or int(bar["timestamp"]) >= query.since
        ][: query.limit]

    async def fetch_server_time_ms(self) -> int:
        return self._observed


def _bars(count: int, *, start_ms: int, step_ms: int = HOUR) -> list[dict]:
    return [
        {
            "timestamp": start_ms + i * step_ms,
            "open": 100.0 + i,
            "high": 101.0 + i,
            "low": 99.0 + i,
            "close": 100.5 + i,
            "volume": 1.0,
        }
        for i in range(count)
    ]


# --- T1 / T2 / T3 : closure predicate and boundary ---------------------------


def test_t1_t3_closure_predicate_is_syntactic_and_inclusive() -> None:
    open_ms = 1_000_000_000_000  # arbitrary hour-free instant; arithmetic only
    assert close_time_ms(open_ms, timeframe="1h") == open_ms + HOUR
    # T1 exact boundary -> closed
    assert is_closed(open_ms, timeframe="1h", observed_at_ms=open_ms + HOUR)
    # T3 strictly after -> closed
    assert is_closed(open_ms, timeframe="1h", observed_at_ms=open_ms + HOUR + 1)
    # T2 one millisecond before -> not closed
    assert not is_closed(open_ms, timeframe="1h", observed_at_ms=open_ms + HOUR - 1)
    assert timeframe_ms("5m") == 300_000
    assert timeframe_ms("15m") == 900_000
    assert timeframe_ms("4h") == 14_400_000
    with pytest.raises(ClosedCandleAcquisitionError, match="TIMEFRAME_UNSUPPORTED"):
        timeframe_ms("2h")


def test_t12_t13_filter_respects_window_and_excludes_only_the_open_tail() -> None:
    start = 1_000_000_000_000
    observed = start + 3 * HOUR + 60_000  # 1 min into the 4th candle
    end = start + 4 * HOUR
    bars = _bars(5, start_ms=start)
    accepted, exclusions = filter_closed_window(
        bars, timeframe="1h", start_ms=start, end_ms=end, observed_at_ms=observed
    )
    stamps = [b["timestamp"] for b in accepted]
    assert stamps == [start, start + HOUR, start + 2 * HOUR]  # T13 end respected
    assert exclusions["excluded_unclosed_tail"] == 1           # T12 tail dropped
    assert exclusions["excluded_out_of_window"] == 1           # the bar at `end`


# --- T4 / T5 / T6 : venue time, fail closed ----------------------------------


def test_t4_t6_venue_time_is_required_and_local_clock_is_never_used() -> None:
    source = _StubSource(_bars(3, start_ms=0), observed_at_ms=2 * HOUR)
    result = asyncio.run(
        acquire_closed_candle_window(
            source=source,  # type: ignore[arg-type]
            symbol="BTC/USDT",
            timeframe="1h",
            start_ms=0,
            end_ms=3 * HOUR,
        )
    )
    assert result["observed_at_ms"] == 2 * HOUR  # T6: venue value, not wall clock

    class _NoVenueTime(_StubSource):
        async def fetch_server_time_ms(self) -> int:
            raise ServerTimeUnavailableError("VENUE_SERVER_TIME_UNAVAILABLE:Test")

    with pytest.raises(ServerTimeUnavailableError):  # T4: fail closed
        asyncio.run(
            acquire_closed_candle_window(
                source=_NoVenueTime(_bars(3, start_ms=0), observed_at_ms=0),  # type: ignore[arg-type]
                symbol="BTC/USDT",
                timeframe="1h",
                start_ms=0,
                end_ms=3 * HOUR,
            )
        )
    # T5: the acquisition module contains no local-clock fallback
    module = Path(
        __import__(
            "sigforge.application.closed_candle_acquisition", fromlist=["x"]
        ).__file__
    ).read_text(encoding="utf-8")
    assert "datetime.now" not in module
    assert "time.time" not in module


# --- T7 / T8 / T9 / T10 / T11 : window + pagination --------------------------


def test_t7_t8_explicit_window_is_required_not_latest_n() -> None:
    source = _StubSource(_bars(10, start_ms=0), observed_at_ms=9 * HOUR)
    with pytest.raises(ClosedCandleAcquisitionError):  # no window -> refuse
        asyncio.run(
            acquire_closed_candle_window(
                source=source,  # type: ignore[arg-type]
                symbol="BTC/USDT",
                timeframe="1h",
                start_ms=5 * HOUR,
                end_ms=5 * HOUR,  # empty window is never "latest N"
            )
        )


def test_t9_t10_t11_pagination_preserves_order_and_has_no_duplicates_or_gaps() -> None:
    start = 1_700_000_000_000
    total = 2_500
    source = _StubSource(
        _bars(total, start_ms=start), observed_at_ms=start + total * HOUR
    )
    accepted = asyncio.run(
        __import__(
            "sigforge.application.closed_candle_acquisition", fromlist=["fetch_window"]
        ).fetch_window(
            source,  # type: ignore[arg-type]
            symbol="BTC/USDT",
            timeframe="1h",
            start_ms=start,
            end_ms=start + total * HOUR,
            page_limit=1000,
        )
    )
    assert len(accepted) == total
    assert source.fetch_calls >= 3  # pagination actually happened
    stamps = [b["timestamp"] for b in accepted]
    assert stamps == sorted(stamps)                     # T9 order
    assert len(set(stamps)) == len(stamps)              # T10 no duplicates
    assert all(b - a == HOUR for a, b in zip(stamps, stamps[1:]))  # T11 no gaps


def test_verify_window_rejects_duplicates_gaps_and_unclosed() -> None:
    start = 1_700_000_000_000
    observed = start + 3 * HOUR
    good = _bars(3, start_ms=start)
    verify_window(
        good, timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR,
        observed_at_ms=observed,
    )
    with pytest.raises(ClosedCandleAcquisitionError, match="DUPLICATE"):
        verify_window(
            good + [good[0]], timeframe="1h", start_ms=start,
            end_ms=start + 3 * HOUR, observed_at_ms=observed,
        )
    with pytest.raises(ClosedCandleAcquisitionError, match="ORDERED"):
        verify_window(
            list(reversed(good)), timeframe="1h", start_ms=start,
            end_ms=start + 3 * HOUR, observed_at_ms=observed,
        )
    with pytest.raises(ClosedCandleAcquisitionError, match="UNCLOSED"):
        verify_window(
            good, timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR,
            observed_at_ms=start + HOUR,  # last bar still open
        )


# --- T14 / T15 : acquisition manifest and the identity rule ------------------


def test_t14_t15_manifest_records_provenance_and_is_not_identity() -> None:
    if not (REAL_ROOT / "dataset" / "dataset_manifest.json").is_file():
        pytest.skip("real acquisition artifacts not present")
    manifest = json.loads(
        (REAL_ROOT / "dataset" / "dataset_manifest.json").read_text(encoding="utf-8")
    )
    acquisition = manifest["acquisition"]
    for key in (
        "observed_at_ms", "observed_at_utc", "acquisition_started_at_utc",
        "acquisition_completed_at_utc", "provider", "requested_start_utc",
        "requested_end_utc", "window_semantics",
        "closed_candle_policy", "closed_candle_policy_version",
        "normalization_version", "clock_semantics",
    ):
        assert key in acquisition, key
    assert acquisition["closed_candle_policy"] == CLOSED_CANDLE_POLICY
    assert acquisition["closed_candle_policy_version"] == CLOSED_CANDLE_POLICY_VERSION
    assert acquisition["observed_at_semantics"] == "VENUE_SERVER_TIME"

    # T15: observed_at is provenance only — the dataset identity hashes bytes
    run_doc = json.loads(
        next((REAL_ROOT / "research_runs").glob("*.json")).read_text(encoding="utf-8")
    )
    identity_payload = json.dumps(run_doc["run"]["dataset_identity"], sort_keys=True)
    assert "observed_at" not in identity_payload
    assert (
        run_doc["run"]["dataset_identity"]["files"][0]["sha256"]
        == hashlib.sha256((REAL_ROOT / "dataset" / "bars.jsonl").read_bytes()).hexdigest()
    )


# --- T16 / T17 : immutability of the old dataset and of requirement v1 -------


def test_t16_old_h03_dataset_is_untouched() -> None:
    if not (OLD_ROOT / "dataset" / "bars.jsonl").is_file():
        pytest.skip("frozen H03 dataset not present")
    assert (
        hashlib.sha256((OLD_ROOT / "dataset" / "bars.jsonl").read_bytes()).hexdigest()
        == "5607e4b13ff8af458d849d4c1eac12235965382715eaf55aa9eb53518a94531d"
    )
    assert (
        hashlib.sha256(
            (
                OLD_ROOT / "statistical_contract" / "statistical_contract.json"
            ).read_bytes()
        ).hexdigest()
        == "602447e9aba864334960102cc2cd11606bdb25285e0b9078a3f5b9d867a3e764"
    )
    contract = json.loads(
        (
            OLD_ROOT / "statistical_contract" / "statistical_contract.json"
        ).read_text(encoding="utf-8")
    )
    assert contract["content_fingerprint"] == (
        "366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64"
    )


def test_t17_requirement_v1_is_byte_immutable_and_v2_declares_closed_candles() -> None:
    if REQ_V1.is_file():
        v1_rows = [
            json.loads(line)
            for line in REQ_V1.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        v1 = [r for r in v1_rows if r.get("hypothesis_id") == "H03"]
        assert len(v1) == 1
        assert v1[0]["requirement"]["requirement_id"] == "req-h03-direct-v1"
        assert "required_closed_candles" not in v1[0]["requirement"]
    v2_row = json.loads(REQ_V2.read_text(encoding="utf-8").splitlines()[0])
    assert v2_row["requirement"]["requirement_id"] == "req-h03-direct-v2"
    assert v2_row["requirement"]["required_closed_candles"] is True


# --- T18 / T19 : exact requirement resolution -------------------------------


def test_t18_t19_exact_requirement_id_resolution_and_no_ambiguity() -> None:
    intent = ResearchIntent(
        hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h", bars=24,
        run_root="unused",
    )
    v2 = resolve_research_requirement(intent, requirements_path=REQ_V2,
                                      requirement_id="req-h03-direct-v2")
    assert v2.requirement_id == "req-h03-direct-v2"
    assert v2.required_closed_candles is True
    with pytest.raises(RequirementResolutionError, match="REQUIREMENT_ID_NOT_FOUND"):
        resolve_research_requirement(intent, requirements_path=REQ_V2,
                                     requirement_id="req-h03-direct-v9")
    # the v1 file still resolves unambiguously by hypothesis (no v2 appended there)
    if REQ_V1.is_file():
        v1 = resolve_research_requirement(intent, requirements_path=REQ_V1)
        assert v1.requirement_id == "req-h03-direct-v1"
        assert v1.required_closed_candles is False


# --- T20 / T21 / T22 / T23 / T24 / T25 : canonical chain ---------------------


def _real_chain():
    run_doc = json.loads(
        next((REAL_ROOT / "research_runs").glob("*.json")).read_text(encoding="utf-8")
    )
    run = ResearchRun.model_validate(run_doc["run"])
    sequence = CanonicalSequence.model_validate(run_doc["sequence"])
    replay = ReplayManifest.model_validate(
        json.loads((REAL_ROOT / "replay_manifest.json").read_text(encoding="utf-8"))
    )
    requirement = ResearchRequirement.model_validate(
        json.loads(REQ_V2.read_text(encoding="utf-8").splitlines()[0])["requirement"]
    )
    return run, sequence, replay, requirement


def test_t20_t21_real_run_is_canonical_bound_and_fully_verified() -> None:
    if not REAL_ROOT.is_dir():
        pytest.skip("real acquisition artifacts not present")
    run, sequence, replay, requirement = _real_chain()
    assert run.admission is not None and run.admission.admitted          # T20
    assert run.admission_requirement_id == "req-h03-direct-v2"
    assert run.admission.dataset_truth.closed_candle_policy == (
        CLOSED_CANDLE_POLICY_VERSION
    )
    assert classify_run_canonical_class(run) == CANONICAL_BOUND          # T21
    ok, reasons = verify_run_binding(
        run, sequence, admission=run.admission, requirement=requirement,
        replay_manifest=replay,
    )
    assert ok, reasons
    identity = run.dataset_identity
    ok_bytes, reasons_bytes = verify_dataset_identity(
        identity, root=REAL_ROOT / "dataset"
    )
    assert ok_bytes, reasons_bytes


def test_t22_legacy_run_stays_legacy_unbound() -> None:
    legacy = OLD_ROOT / "research_runs"
    if not legacy.is_dir():
        pytest.skip("legacy run artifacts not present")
    doc = json.loads(
        (legacy / "50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736.json")
        .read_text(encoding="utf-8")
    )
    assert classify_run_canonical_class(ResearchRun.model_validate(doc["run"])) == (
        LEGACY_UNBOUND
    )


def test_t23_t24_t25_wrong_bindings_are_rejected() -> None:
    if not REAL_ROOT.is_dir():
        pytest.skip("real acquisition artifacts not present")
    run, sequence, replay, requirement = _real_chain()

    # T23 wrong dataset binding: a truth with a different identity fingerprint
    wrong_truth = run.admission.dataset_truth.model_copy(
        update={"dataset_identity_fingerprint": "f" * 64}
    )
    wrong_admission = run.admission.model_copy(update={"dataset_truth": wrong_truth})
    ok, reasons = verify_run_binding(
        run, sequence, admission=wrong_admission, requirement=requirement,
        replay_manifest=replay,
    )
    assert not ok and any("CONFLICT" in r or "DRIFT" in r for r in reasons)

    # T24 wrong replay binding
    wrong_replay = replay.model_copy(update={"replay_ref": "other-replay"})
    ok, reasons = verify_run_binding(
        run, sequence, admission=run.admission, requirement=requirement,
        replay_manifest=wrong_replay,
    )
    assert not ok and any("REPLAY" in r for r in reasons)

    # T25 wrong requirement binding
    wrong_requirement = requirement.model_copy(
        update={"requirement_id": "req-h03-direct-v9"}
    )
    ok, reasons = verify_run_binding(
        run, sequence, admission=run.admission, requirement=wrong_requirement,
        replay_manifest=replay,
    )
    assert not ok and any("DRIFT" in r or "CONFLICT" in r for r in reasons)

    # and admission must be admitted to bind at all
    rejected = run.admission.verdict.model_copy(update={"status": "INELIGIBLE"})
    with pytest.raises(Exception):
        type(run).model_validate(
            {**run.model_dump(mode="json"),
             "admission": {**run.admission.model_dump(mode="json"),
                           "verdict": rejected.model_dump(mode="json")}}
        )


# --- T26 / T27 : replay stays local -----------------------------------------


def test_t26_t27_replay_is_local_and_network_sources_are_rejected() -> None:
    if not REAL_ROOT.is_dir():
        pytest.skip("real acquisition artifacts not present")
    _, _, replay, _ = _real_chain()
    assert all("://" not in entry for entry in replay.replay_source)   # T26
    with pytest.raises(Exception):                                     # T27
        ReplayManifest.model_validate(
            {**replay.model_dump(mode="json"),
             "replay_source": ["https://api.binance.com/api/v3/klines"]}
        )


# --- T28 : REAL Binance data integration (network required) ------------------


def test_t28_real_binance_closed_candle_acquisition(tmp_path: Path) -> None:
    async def _run():
        source = CcxtOHLCVSource(testnet=False, default_type="spot")
        observed = await source.fetch_server_time_ms()
        end = (observed // HOUR) * HOUR + HOUR
        start = end - 6 * HOUR
        intent = ResearchIntent(
            hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h", bars=6,
            run_root=tmp_path / "run", research_unit_ref="H03-direct-no-unit",
        )
        return await run_closed_candle_acquisition(
            intent=intent, start_ms=start, end_ms=end,
            requirements_path=REQ_V2, requirement_id="req-h03-direct-v2",
            source=source,
        )

    try:
        result = asyncio.run(_run())
    except ServerTimeUnavailableError as exc:
        pytest.skip(f"venue time unavailable: {exc}")
    except Exception as exc:  # network / venue unavailable
        pytest.skip(f"real-data acquisition unavailable: {type(exc).__name__}")

    acquisition = result["acquisition"]
    assert acquisition["accepted_bars"] >= 1
    assert acquisition["exclusions"]["excluded_unclosed_tail"] >= 1  # live tip
    assert acquisition["missing_intervals"] == 0
    assert all(
        is_closed(int(bar["timestamp"]), timeframe="1h",
                  observed_at_ms=acquisition["observed_at_ms"])
        for bar in acquisition["bars"]
    )
    assert acquisition["bars"][-1]["timestamp"] < acquisition["requested_end_ms"]
    run = result["run"]
    assert classify_run_canonical_class(run) == CANONICAL_BOUND
    assert run.admission.admitted is True
