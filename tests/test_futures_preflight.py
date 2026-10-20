"""Phase 2 read-only preflight: account facts, readiness lines, safety."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Mapping

import pytest

from sigforge.application.bbo_live_collector import (
    SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM,
    VENUE,
    bind_fill_arrival_by_receive_time,
)
from sigforge.application.bbo_truth import ArrivalBboObservation, ArrivalBboStore
from sigforge.application.binance_funding_income import (
    BinanceCredentials,
    BinanceIncomeError,
    BinanceReadOnlyIncomeClient,
    ERROR_FORBIDDEN_ENDPOINT,
)
from sigforge.application.futures_bbo_deployment import BBO_CAPTURE_AUTHORIZED
from sigforge.application.futures_preflight import (
    FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS,
    FuturesReadOnlyAccountClient,
    PositionRiskReader,
    STATUS_BLOCKED,
    STATUS_MISMATCH,
    STATUS_OBSERVED,
    STATUS_READY,
    STATUS_UNKNOWN,
    collect_account_facts,
    run_preflight,
)


def _credentials() -> BinanceCredentials:
    return BinanceCredentials(api_key="key", api_secret="secret")


def _fake_transport(responses: dict[str, object]):
    def transport(url: str, headers: Mapping, timeout: float):
        path = url.split("?")[0].replace("https://fapi.binance.com", "")
        body = responses.get(path)
        if body is None:
            return 404, "{}"
        return 200, json.dumps(body)

    return transport


def test_base_client_still_refuses_account_endpoints() -> None:
    client = BinanceReadOnlyIncomeClient(
        credentials=_credentials(), transport=_fake_transport({})
    )
    with pytest.raises(BinanceIncomeError, match="FORBIDDEN_ENDPOINT"):
        client._signed_get("/fapi/v2/account", {})


def test_futures_client_extends_the_allowlist_read_only() -> None:
    for endpoint in FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS:
        assert endpoint in FuturesReadOnlyAccountClient._read_only_endpoints
    with pytest.raises(BinanceIncomeError, match=ERROR_FORBIDDEN_ENDPOINT):
        client = FuturesReadOnlyAccountClient(
            credentials=_credentials(), transport=_fake_transport({})
        )
        client._signed_get("/fapi/v1/order", {})


def _account_payload() -> dict:
    return {
        "canTrade": True,
        "assets": [
            {"asset": "BTC", "walletBalance": "0"},
            {
                "asset": "USDT",
                "walletBalance": "120.04482161",
                "availableMargin": "120.04482161",
            },
        ],
    }


def _risk_payload() -> list[dict]:
    return [
        {
            "symbol": "BTCUSDT",
            "positionAmt": "0",
            "positionSide": "LONG",
            "leverage": 20,
            "marginType": "cross",
        },
        {
            "symbol": "ETHUSDT",
            "positionAmt": "0",
            "positionSide": "SHORT",
            "leverage": 20,
            "marginType": "cross",
        },
    ]


def _live_client() -> FuturesReadOnlyAccountClient:
    return FuturesReadOnlyAccountClient(
        credentials=_credentials(),
        transport=_fake_transport(
            {
                "/fapi/v2/account": _account_payload(),
                "/fapi/v1/positionSide/dual": {"dualSidePosition": True},
                "/fapi/v2/positionRisk": _risk_payload(),
            }
        ),
    )


def test_collect_account_facts_maps_venue_truth_with_provenance() -> None:
    facts, rows = collect_account_facts(_live_client())
    assert facts["can_trade"] is True
    assert facts["wallet_usdt"] == "120.04482161"
    assert facts["position_mode"] == "HEDGE"
    assert facts["margin_mode"] == "CROSS"
    assert facts["leverage"] == 20
    by_requirement = {row["requirement"]: row for row in rows}
    assert len(rows) == 8
    assert by_requirement["wallet_scope"]["status"] == STATUS_OBSERVED
    assert by_requirement["wallet_scope"]["source"] == "/fapi/v2/account:assets[USDT]"
    assert by_requirement["position_mode"]["value"] == "HEDGE"
    assert by_requirement["canonical_binding"]["status"] == STATUS_UNKNOWN


def test_collect_account_facts_stays_unknown_on_query_failure() -> None:
    def failing(url: str, headers: Mapping, timeout: float):
        raise OSError("network down")

    client = FuturesReadOnlyAccountClient(
        credentials=_credentials(), transport=failing
    )
    facts, rows = collect_account_facts(client)
    assert facts["wallet_usdt"] is None
    assert facts["position_mode"] is None
    by_requirement = {row["requirement"]: row for row in rows}
    assert by_requirement["futures_permission"]["status"] == STATUS_UNKNOWN
    assert "ACCOUNT_QUERY_FAILED" in by_requirement["futures_permission"]["source"]


def test_offline_preflight_is_fail_closed_everywhere(tmp_path: Path) -> None:
    # Hermetic: an empty BBO store, never the local live-captured data/ store.
    payload = run_preflight(store_path=tmp_path / "bbo.db")
    assert payload["identity"]["status"] == STATUS_OBSERVED
    assert payload["identity"]["research_unit_ref"] == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert payload["authorization"]["status"] == STATUS_OBSERVED
    assert payload["authorization"]["authorization_id"] == "BM-AUTH-2"
    assert payload["account_scope"]["status"] == "UNPROVEN"
    assert payload["account_scope"]["canonical_account_scope_approved"] is True
    assert all(
        item["status"] == STATUS_UNKNOWN
        for item in payload["account_scope"]["items"]
    )
    assert payload["protocol_metadata"]["status"] == STATUS_UNKNOWN
    assert payload["fee"]["entry"]["status"] == STATUS_UNKNOWN
    assert payload["funding"]["status"] == STATUS_UNKNOWN
    assert payload["flat"]["status"] == STATUS_UNKNOWN
    assert payload["bbo"]["capture_status"] == STATUS_READY
    assert BBO_CAPTURE_AUTHORIZED is True
    assert all(
        symbol["status"] == "INSUFFICIENT"
        for symbol in payload["bbo"]["coverage"].values()
    )
    assert payload["economic_sample"]["status"] == STATUS_BLOCKED
    assert payload["canonical_sequence"]["status"] == STATUS_BLOCKED
    assert payload["safety"]["real_measurement_authorized"] is False
    assert payload["safety"]["real_trading_eligible"] is False
    assert payload["safety"]["synthetic_production_sample"] == "NONE"


def test_preflight_with_observed_facts_shows_protocol_and_scope_state() -> None:
    facts = {
        "environment": "MAINNET",
        "credential_fingerprint": "feb7613d5785bd62",
        "futures_permission": True,
        "can_trade": True,
        "wallet_usdt": "120.04482161",
        "available_margin_usdt": "120.04482161",
        "position_mode": "HEDGE",
        "margin_mode": "CROSS",
        "leverage": 20,
    }
    payload = run_preflight(facts=facts)
    assert payload["protocol_metadata"]["status"] == STATUS_OBSERVED
    assert payload["lifecycle"]["status"] == STATUS_READY
    assert payload["account_scope"]["status"] == "UNPROVEN"
    observed = {
        item["requirement"]: item["status"]
        for item in payload["account_scope"]["items"]
    }
    assert observed["canonical_binding"] == STATUS_UNKNOWN
    assert observed["leverage"] == STATUS_OBSERVED
    assert "ACCOUNT_SCOPE_NOT_CANONICAL" in payload["economic_sample"]["reasons"]
    assert payload["account_scope"]["canonical_account_scope_approved"] is True


def test_preflight_fails_closed_on_protocol_mismatch() -> None:
    payload = run_preflight(
        facts={
            "environment": "MAINNET",
            "credential_fingerprint": "fp",
            "futures_permission": True,
            "can_trade": True,
            "wallet_usdt": "1",
            "available_margin_usdt": "1",
            "position_mode": "ONE_WAY",
            "margin_mode": "ISOLATED",
            "leverage": 10,
        }
    )
    assert payload["protocol_metadata"]["status"] == STATUS_MISMATCH
    assert payload["lifecycle"]["status"] == STATUS_BLOCKED
    assert any(
        reason.startswith("PROTOCOL_METADATA_MISMATCH")
        for reason in payload["lifecycle"]["blockers"]
    )


def test_preflight_detects_a_tampered_identity_binding(tmp_path: Path) -> None:
    source = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
    target = tmp_path / "unit"
    target.mkdir()
    for name in ("identity_binding.json", "authorization.json"):
        text = (source / name).read_text(encoding="utf-8")
        if name == "identity_binding.json":
            binding = json.loads(text)
            binding["lock_sha256"] = "0" * 64
            text = json.dumps(binding)
        (target / name).write_text(text, encoding="utf-8")
    payload = run_preflight(unit_dir=target)
    assert payload["identity"]["status"] in (STATUS_UNKNOWN, STATUS_MISMATCH)
    assert payload["economic_sample"]["status"] == STATUS_BLOCKED


def test_bbo_store_schema_matches_the_b3_binding_path(tmp_path: Path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    observation = ArrivalBboObservation(
        observation_id="obs-1",
        venue=VENUE,
        symbol="BTCUSDT",
        observed_at_utc="2026-09-23T00:00:00.000000Z",
        received_at_utc="2026-09-23T00:00:00.000000Z",
        bid=Decimal("50000"),
        ask=Decimal("50000.1"),
        source=f"{SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM}@capture-1",
    )
    assert store.append(observation) is True
    result = bind_fill_arrival_by_receive_time(
        store,
        fill_id="fill-1",
        symbol="BTCUSDT",
        venue=VENUE,
        side="buy",
        leg_role="entry",
        fill_time_utc="2026-09-23T00:00:00.500000Z",
        fill_price=Decimal("50000.05"),
    )
    assert result.status == "ATTRIBUTED"
    assert result.observation_id == "obs-1"
    coverage = store.coverage(symbol="BTCUSDT", venue="binance_usdm")
    assert coverage["count"] == 1


def test_stale_bbo_binding_stays_unknown(tmp_path: Path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(
        ArrivalBboObservation(
            observation_id="obs-stale",
            venue=VENUE,
            symbol="BTCUSDT",
            observed_at_utc="2026-09-23T00:00:00.000000Z",
            received_at_utc="2026-09-23T00:00:00.000000Z",
            bid=Decimal("50000"),
            ask=Decimal("50000.1"),
            source=f"{SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM}@capture-1",
        )
    )
    result = bind_fill_arrival_by_receive_time(
        store,
        fill_id="fill-2",
        symbol="BTCUSDT",
        venue=VENUE,
        side="buy",
        leg_role="entry",
        fill_time_utc="2026-09-23T00:00:05.000000Z",
        fill_price=Decimal("50000.05"),
    )
    assert result.status == STATUS_UNKNOWN
    assert "BENCHMARK_IS_STALE" in result.reasons


def test_position_risk_reader_maps_hedge_rows() -> None:
    client = FuturesReadOnlyAccountClient(
        credentials=_credentials(),
        transport=_fake_transport({"/fapi/v2/positionRisk": _risk_payload()}),
    )
    reader = PositionRiskReader(client)
    assert reader.fetch_position("BTCUSDT", "LONG")["positionSide"] == "LONG"
    assert reader.fetch_position("BTCUSDT", "SHORT") == {}


def test_preflight_flat_is_observed_from_readonly_position_evidence() -> None:
    def risk_with_flat_positions(url: str, headers: Mapping, timeout: float):
        body = [
            {"symbol": "BTCUSDT", "positionAmt": "0", "positionSide": "LONG"},
            {"symbol": "BTCUSDT", "positionAmt": "0", "positionSide": "SHORT"},
            {"symbol": "ETHUSDT", "positionAmt": "0", "positionSide": "LONG"},
            {"symbol": "ETHUSDT", "positionAmt": "0", "positionSide": "SHORT"},
        ]
        return 200, json.dumps(body)

    client = FuturesReadOnlyAccountClient(
        credentials=_credentials(), transport=risk_with_flat_positions
    )
    payload = run_preflight(
        position_reader=PositionRiskReader(client),
        observed_at_utc="2026-09-23T00:00:00Z",
    )
    assert payload["flat"]["status"] == STATUS_OBSERVED
    assert len(payload["flat"]["positions"]) == 4
    assert all(row["status"] == "FLAT" for row in payload["flat"]["positions"])


def test_preflight_flat_stays_unknown_when_a_leg_is_open() -> None:
    def risk_with_open_leg(url: str, headers: Mapping, timeout: float):
        body = [
            {"symbol": "BTCUSDT", "positionAmt": "0.001", "positionSide": "LONG"},
            {"symbol": "BTCUSDT", "positionAmt": "0", "positionSide": "SHORT"},
            {"symbol": "ETHUSDT", "positionAmt": "0", "positionSide": "LONG"},
            {"symbol": "ETHUSDT", "positionAmt": "0", "positionSide": "SHORT"},
        ]
        return 200, json.dumps(body)

    client = FuturesReadOnlyAccountClient(
        credentials=_credentials(), transport=risk_with_open_leg
    )
    payload = run_preflight(position_reader=PositionRiskReader(client))
    assert payload["flat"]["status"] == STATUS_UNKNOWN
    open_rows = [
        row for row in payload["flat"]["positions"] if row["status"] == "NOT_FLAT"
    ]
    assert len(open_rows) == 1
    assert open_rows[0]["quantity"] == "0.001"
