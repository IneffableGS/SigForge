"""HG12-C measured lifecycle cost readiness tests (synthetic, offline)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

from sigforge.application.bbo_truth import (
    ArrivalBboObservation,
    ArrivalBboStore,
    bind_fill_arrival,
)
from sigforge.application.benchmark_truth import LEG_ENTRY, LEG_EXIT
from sigforge.application.economic_lifecycle import (
    SampleBinding,
    build_sample_from_fills,
    parse_execution_fill,
)
from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    FixtureIncomeAdapter,
    IncomePage,
    VenueIncomeRecord,
    SignConventionSample,
    attribute_funding_from_adapter,
    verify_sign_convention,
)
from sigforge.application.funding_truth import (
    STATUS_ATTRIBUTED as FUNDING_ATTRIBUTED,
    attribute_lifecycle_funding,
)
from sigforge.application.measured_cost_readiness import (
    AVAILABLE,
    CONTRACT_ONLY,
    DEFERRED_HUMAN_GATE,
    NOT_AVAILABLE,
    PARTIALLY_AVAILABLE,
    REASON_BENCHMARK_UNAVAILABLE,
    REASON_SIGN_CONVENTION_UNVERIFIED,
    STATUS_READY,
    STATUS_UNKNOWN,
    evaluate_measured_cost_readiness,
    measured_component_status,
    real_economic_data_truth,
    sign_convention_is_proven,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)

VENUE = "binance_usdm"
SYMBOL = "BTC/USDT"
LOCK = "a" * 64
ENTRY_TS = "2026-09-19T00:00:00.000000Z"
EXIT_TS = "2026-09-19T06:00:00.000000Z"
DECLARED_SLIPPAGE_USDT = Decimal("0.100050")  # exactly 5 bps at the entry notional


def _binding() -> SampleBinding:
    dataset = DatasetIdentity(
        dataset_ref="fixture",
        lock_sha256=LOCK,
        files=(DatasetFileEntry(path="f.csv", sha256="b" * 64, bytes=1),),
    )
    mapping = HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref="RG-HG12",
            lock_sha256=LOCK,
            research_hypothesis_ref="H",
            production_hypothesis_id="H01",
            effective_version="v1",
        )
    )
    return SampleBinding(
        research_unit_ref="RG-HG12",
        lock_sha256=LOCK,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=mapping.mapping_fingerprint,
    )


def _fill(fill_id: str, *, side: str, ts: str, price: str, fee: str = "0.10"):
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": SYMBOL,
            "side": side,
            "amount": "2",
            "price": price,
            "filled_at": ts,
            "fee_usdt": fee,
        }
    )


def _sample():
    return build_sample_from_fills(
        entry_fills=(_fill("e1", side="buy", ts=ENTRY_TS, price="100.05"),),
        exit_fills=(_fill("x1", side="sell", ts=EXIT_TS, price="105"),),
        binding=_binding(),
        slippage=DECLARED_SLIPPAGE_USDT,
        funding=Decimal("0.05"),
    )


def _funding_from_adapter():
    adapter = FixtureIncomeAdapter(
        pages=(
            IncomePage(
                records=(
                    VenueIncomeRecord(
                        event_id="inc-1",
                        venue=VENUE,
                        account_scope="fixture-account",
                        symbol=SYMBOL,
                        income_type="FUNDING_FEE",
                        amount=Decimal("-0.05"),
                        asset="USDT",
                        occurred_at_utc="2026-09-19T00:00:01.000000Z",
                        source_ref="fixture-income",
                    ),
                ),
                coverage_start_utc="2026-09-01T00:00:00.000000Z",
                coverage_end_utc="2026-10-01T00:00:00.000000Z",
                source_ref="fixture-income",
            ),
        ),
        account_scope="fixture-account",
    )
    return attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY_TS, exit_ts_utc=EXIT_TS
    )


def _store(tmp_path) -> ArrivalBboStore:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(
        ArrivalBboObservation(
            observation_id="obs-e",
            venue=VENUE,
            symbol=SYMBOL,
            observed_at_utc=ENTRY_TS,
            received_at_utc=ENTRY_TS,
            bid=Decimal("99.99"),
            ask=Decimal("100"),
            source="fixture-bbo",
        )
    )
    store.append(
        ArrivalBboObservation(
            observation_id="obs-x",
            venue=VENUE,
            symbol=SYMBOL,
            observed_at_utc=EXIT_TS,
            received_at_utc=EXIT_TS,
            bid=Decimal("105"),
            ask=Decimal("105.02"),
            source="fixture-bbo",
        )
    )
    return store


def _bindings(tmp_path):
    store = _store(tmp_path)
    entry = bind_fill_arrival(
        store, fill_id="e1", symbol=SYMBOL, venue=VENUE, side="long",
        leg_role=LEG_ENTRY, arrival_ts_utc=ENTRY_TS, fill_price=Decimal("100.05"),
    )
    exit_ = bind_fill_arrival(
        store, fill_id="x1", symbol=SYMBOL, venue=VENUE, side="long",
        leg_role=LEG_EXIT, arrival_ts_utc=EXIT_TS, fill_price=Decimal("105"),
    )
    return entry, exit_


# ---------------------------------------------------------------------------
# READINESS
# ---------------------------------------------------------------------------


def test_full_measured_set_with_unverified_sign_convention_is_not_ready(tmp_path) -> None:
    funding, evidence = _funding_from_adapter()
    entry, exit_ = _bindings(tmp_path)
    verdict = evaluate_measured_cost_readiness(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=funding,
        sign_convention=evidence,
        entry_binding=entry,
        exit_binding=exit_,
    )
    assert verdict.ready is False
    assert REASON_SIGN_CONVENTION_UNVERIFIED in verdict.blockers
    assert funding.status == FUNDING_ATTRIBUTED


def test_verified_account_statement_sign_convention_reaches_ready(tmp_path) -> None:
    funding, _evidence = _funding_from_adapter()
    entry, exit_ = _bindings(tmp_path)
    proven = verify_sign_convention(
        [
            SignConventionSample(
                side="long",
                venue_amount=Decimal("-0.05"),
                evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
                evidence_ref="statement-1",
            )
        ]
    )
    assert sign_convention_is_proven(proven) is True
    verdict = evaluate_measured_cost_readiness(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=funding,
        sign_convention=proven,
        entry_binding=entry,
        exit_binding=exit_,
    )
    assert verdict.status == STATUS_READY
    assert verdict.blockers == ()


def test_missing_benchmark_keeps_readiness_unknown(tmp_path) -> None:
    funding, proven = _funding_from_adapter()
    entry, _exit = _bindings(tmp_path)
    verdict = evaluate_measured_cost_readiness(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=funding,
        sign_convention=proven,
        entry_binding=entry,
        exit_binding=None,
    )
    assert verdict.status == STATUS_UNKNOWN
    assert REASON_BENCHMARK_UNAVAILABLE in verdict.blockers


def test_unavailable_funding_source_keeps_readiness_unknown() -> None:
    unknown_funding = attribute_lifecycle_funding(
        symbol=SYMBOL, venue=VENUE, entry_ts_utc=ENTRY_TS, exit_ts_utc=EXIT_TS, source=None
    )
    verdict = evaluate_measured_cost_readiness(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=unknown_funding,
        sign_convention=None,
        entry_binding=None,
        exit_binding=None,
    )
    assert verdict.status == STATUS_UNKNOWN
    assert verdict.sample_eligibility is not None


def test_readiness_never_mutates_the_sample(tmp_path) -> None:
    sample = _sample()
    before = (sample.state, sample.economic_sample_id, sample.net_bps)
    funding, proven = _funding_from_adapter()
    entry, exit_ = _bindings(tmp_path)
    evaluate_measured_cost_readiness(
        sample=sample,
        fee_usdt=Decimal("0.20"),
        funding=funding,
        sign_convention=proven,
        entry_binding=entry,
        exit_binding=exit_,
    )
    assert (sample.state, sample.economic_sample_id, sample.net_bps) == before


# ---------------------------------------------------------------------------
# DATA TRUTH MATRIX
# ---------------------------------------------------------------------------


def test_measured_component_status_is_honest_about_real_data() -> None:
    status = measured_component_status()
    assert status["execution_fee"]["status"] == AVAILABLE
    assert status["realized_funding"]["status"] == NOT_AVAILABLE
    assert status["realized_funding"]["contract"] == CONTRACT_ONLY
    assert status["arrival_bbo_observation"]["status"] == NOT_AVAILABLE
    assert status["entry_slippage"]["status"] == NOT_AVAILABLE
    assert status["lifecycle_net_cost"]["status"] == NOT_AVAILABLE
    assert status["economic_sample_producer"]["status"] == NOT_AVAILABLE


def test_data_truth_matrix_never_dresses_contracts_as_data() -> None:
    truth = real_economic_data_truth()
    assert truth["execution_fee_truth"]["status"] == PARTIALLY_AVAILABLE
    for key in (
        "realized_funding_truth",
        "arrival_bbo_truth",
        "entry_slippage_truth",
        "exit_slippage_truth",
        "lifecycle_net_cost_truth",
        "economic_sample_producer_readiness",
    ):
        assert truth[key]["status"] == NOT_AVAILABLE, key
    assert truth["execution_path_arrival_capture"]["status"] == DEFERRED_HUMAN_GATE
    assert truth["false_statuses_forbidden"]["contract_implemented"] == CONTRACT_ONLY
    assert truth["false_statuses_forbidden"]["production_data_available"] == AVAILABLE


def test_module_imports_no_authority_or_execution_module() -> None:
    module = importlib.import_module("sigforge.application.measured_cost_readiness")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "layer5_execution",
        "secrets",
        "ccxt",
        "httpx",
        "requests",
        "evidence_package",
        "research_certification",
        "qualification",
        "certified_candidate",
        "production_strategy_registry",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
