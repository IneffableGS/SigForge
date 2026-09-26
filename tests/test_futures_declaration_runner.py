"""Declaration-driven futures measurement seam tests (HG-1, dry-run only).

No network, no order endpoint: the market client is a mock and the live branch is refused.
The historical chain (186f2cde… / BM-AUTH-2 / ETHUSDT) is used only as negative material.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.futures_declaration_measurement import (
    ORDER_CONFIRMATION,
    DeclarationMeasurementError,
    assert_order_confirmation,
    build_preview,
    entry_plan,
    validate_declaration,
)
from sigforge.contracts.bootstrap_measurement_dataset import (
    canonical_scope,
    dataset_declaration_fingerprint,
    dataset_declaration_payload,
    economic_measurement_contract_identity,
    exclusion_contract_identity,
    inclusion_contract_identity,
)

REPO = Path(__file__).resolve().parents[1]
UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
REGISTRY = REPO / "docs/registries"
NEW_MAPPING = "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
OLD_MAPPING = "186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb"


class _Venue:
    def __init__(self, status: str = "TRADING") -> None:
        self.status = status
        self.qty_step = "0.01"
        self.min_qty = "0.01"
        self.min_notional = "5"


class _Market:
    def __init__(self, price: str = "119.57", status: str = "TRADING") -> None:
        self.price = Decimal(price)
        self.venue = _Venue(status)

    def fetch_reference_price(self, symbol: str) -> Decimal:
        assert symbol == "SOLUSDT"
        return self.price

    def fetch_venue_filter(self, symbol: str) -> _Venue:
        assert symbol == "SOLUSDT"
        return self.venue


def _rebuild(payload: dict, mapping: str = NEW_MAPPING) -> dict:
    return {
        "mapping_fingerprint": mapping,
        "t4_fingerprint": dataset_declaration_fingerprint(payload),
        **payload,
    }


def _payload(*, direction: str | None = None, **overrides) -> dict:
    t4 = json.loads((UNIT_DIR / "t4_final_declaration.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    start = (now - timedelta(hours=1)).replace(microsecond=0)
    end = start + timedelta(hours=24)
    scope = canonical_scope(
        window_start=start.isoformat().replace("+00:00", "Z"),
        window_end=end.isoformat().replace("+00:00", "Z"),
        symbol_allowlist=["SOLUSDT"],
        maximum_notional="50",
        maximum_capital="50",
    )
    payload = dataset_declaration_payload(
        research_unit_ref=t4["research_unit_ref"],
        research_unit_lock_sha256=t4["research_unit_lock_sha256"],
        research_unit_identity_sha256=t4["research_unit_identity_sha256"],
        hypothesis_mapping_fingerprint=NEW_MAPPING,
        procedure_identity=t4["procedure_identity"],
        inclusion_contract_identity=inclusion_contract_identity(),
        exclusion_contract_identity=exclusion_contract_identity(),
        economic_measurement_contract_identity=economic_measurement_contract_identity(),
        scope=scope,
        universe_binding_semantics=t4["universe_binding_semantics"],
        measurement_direction=(
            {
                "direction": direction,
                "created_by": "human-operator",
                "created_at_utc": "2026-09-25T15:00:00Z",
            }
            if direction
            else None
        ),
        dataset_provenance={
            "authorization_id": "HG-1-SOLUSDT-1",
            "attempt_cap": 1,
            "valid_sample_target": 1,
            "maximum_concurrent_open_measurement": 1,
            "declaration_source": "TEST_FIXTURE",
        },
    )
    payload.update(overrides)
    return payload


def _validate(document: dict, **kwargs):
    return validate_declaration(
        document,
        declaration_path="fixture.json",
        registry_root=REGISTRY,
        unit_dir=UNIT_DIR,
        **kwargs,
    )


def test_happy_path_validates_and_previews_within_caps():
    scope = _validate(_rebuild(_payload()))
    assert scope.symbol == "SOLUSDT"
    assert scope.mapping_fingerprint == NEW_MAPPING
    assert scope.maximum_notional == Decimal("50")
    preview = build_preview(scope, market=_Market())
    assert preview["direction"] == "DETERMINED AT EXECUTION"
    assert Decimal(preview["estimated_notional"]) <= scope.maximum_notional
    assert Decimal(preview["quantity"]) >= Decimal("0.01")


def test_declaration_fingerprint_mismatch_fail_closed():
    document = _rebuild(_payload())
    document["t4_fingerprint"] = "f" * 64
    with pytest.raises(DeclarationMeasurementError, match="DECLARATION_FINGERPRINT_MISMATCH"):
        _validate(document)


def test_old_chain_cannot_satisfy_the_new_declaration():
    document = _rebuild(_payload(hypothesis_mapping_fingerprint=OLD_MAPPING), mapping=OLD_MAPPING)
    # any fail-closed code is acceptable here; the point is that the historical chain
    # can never validate against the new declaration's binding.
    with pytest.raises(DeclarationMeasurementError):
        _validate(document)


def test_wrong_procedure_fail_closed():
    document = _rebuild(_payload(procedure_identity="0" * 64))
    with pytest.raises(DeclarationMeasurementError):
        _validate(document)


def _scope(symbols, notional, capital, *, reversed_window: bool = False):
    now = datetime.now(timezone.utc)
    start = (now + timedelta(hours=1)).replace(microsecond=0)
    if reversed_window:
        start = (now - timedelta(hours=30)).replace(microsecond=0)
    return canonical_scope(
        window_start=start.isoformat().replace("+00:00", "Z"),
        window_end=(start + timedelta(hours=24)).isoformat().replace("+00:00", "Z"),
        symbol_allowlist=symbols,
        maximum_notional=notional,
        maximum_capital=capital,
    )


def test_symbol_and_cap_violations_fail_closed():
    document = _rebuild(_payload(canonical_scope=_scope(["ETHUSDT"], "50", "50")))
    with pytest.raises(DeclarationMeasurementError, match="SYMBOL_MISMATCH"):
        _validate(document)
    document = _rebuild(_payload(canonical_scope=_scope(["SOLUSDT"], "500", "500")))
    with pytest.raises(DeclarationMeasurementError, match="NOTIONAL_CAP_INVALID"):
        _validate(document)
    # HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION: attempt_cap >= 1 and
    # valid_sample_target >= 1 are legal per declaration, bounded by the unit budget.
    for bad_cap, bad_target in ((0, 1), (61, 50), (1, 0), (1, 51)):
        payload = _payload(
            dataset_provenance={
                "authorization_id": "HG-1-SOLUSDT-1",
                "attempt_cap": bad_cap,
                "valid_sample_target": bad_target,
                "maximum_concurrent_open_measurement": 1,
            }
        )
        with pytest.raises(
            DeclarationMeasurementError,
            match="ATTEMPT_CAP_INVALID|SAMPLE_TARGET_INVALID",
        ):
            _validate(_rebuild(payload))
    capped = _payload(
        dataset_provenance={
            "authorization_id": "HG-1-SOLUSDT-1",
            "attempt_cap": 55,
            "valid_sample_target": 49,
            "maximum_concurrent_open_measurement": 1,
        }
    )
    validated = _validate(_rebuild(capped))
    assert (validated.attempt_cap, validated.valid_sample_target) == (55, 49)
    payload = _payload(
        dataset_provenance={
            "authorization_id": "",
            "attempt_cap": 1,
            "valid_sample_target": 1,
            "maximum_concurrent_open_measurement": 1,
        }
    )
    with pytest.raises(DeclarationMeasurementError, match="AUTHORIZATION_ID_MISSING"):
        _validate(_rebuild(payload))


def test_expired_window_fail_closed():
    document = _rebuild(_payload(canonical_scope=_scope(["SOLUSDT"], "50", "50", reversed_window=True)))
    with pytest.raises(DeclarationMeasurementError, match="WINDOW_INVALID"):
        _validate(document)


def test_venue_and_quantity_bounds_fail_closed():
    scope = _validate(_rebuild(_payload()))
    with pytest.raises(DeclarationMeasurementError, match="VENUE_NOT_TRADING"):
        build_preview(scope, market=_Market(status="BREAK"))
    with pytest.raises(DeclarationMeasurementError, match="QUANTITY_UNAVAILABLE"):
        build_preview(scope, market=_Market(price="100000"))


def test_order_confirmation_gate():
    with pytest.raises(DeclarationMeasurementError, match="ORDER_CONFIRMATION_MISSING"):
        assert_order_confirmation("")
    with pytest.raises(DeclarationMeasurementError, match="ORDER_CONFIRMATION_MISSING"):
        assert_order_confirmation("approve real solusdt futures measurement order")
    assert_order_confirmation(ORDER_CONFIRMATION)


def test_direction_missing_fails_closed():
    scope = _validate(_rebuild(_payload()))
    assert scope.measurement_direction is None
    with pytest.raises(DeclarationMeasurementError, match="DIRECTION_REQUIRED:MEASUREMENT_DIRECTION"):
        entry_plan(scope, market=_Market(), client_order_id="c1")


def test_direction_invalid_value_and_provenance_fail_closed():
    bad_value = _rebuild(_payload())
    bad_value["measurement_direction"] = {
        "direction": "SIDEWAYS",
        "created_by": "human-operator",
        "created_at_utc": "2026-09-25T15:00:00Z",
    }
    with pytest.raises(DeclarationMeasurementError):
        _validate(bad_value)
    payload = _payload()
    payload["measurement_direction"] = {"direction": "LONG", "created_by": "", "created_at_utc": ""}
    with pytest.raises(DeclarationMeasurementError):
        _validate(_rebuild(payload))


def test_long_and_short_bind_deterministically_to_hedge_sides():
    long_scope = _validate(_rebuild(_payload(direction="LONG")))
    short_scope = _validate(_rebuild(_payload(direction="SHORT")))
    long_plan = entry_plan(long_scope, market=_Market(), client_order_id="c1")
    short_plan = entry_plan(short_scope, market=_Market(), client_order_id="c2")
    assert (long_plan["side"], long_plan["position_side"]) == ("BUY", "LONG")
    assert (short_plan["side"], short_plan["position_side"]) == ("SELL", "SHORT")
    assert long_plan["symbol"] == "SOLUSDT"
    assert Decimal(long_plan["estimated_notional"]) <= long_scope.maximum_notional
    with pytest.raises(DeclarationMeasurementError, match="QUANTITY_UNAVAILABLE"):
        entry_plan(long_scope, market=_Market(price="100000"), client_order_id="c3")


def test_direction_changes_the_declaration_fingerprint():
    long_doc = _rebuild(_payload(direction="LONG"))
    short_doc = _rebuild(_payload(direction="SHORT"))
    assert long_doc["t4_fingerprint"] != short_doc["t4_fingerprint"]


def test_preview_reports_the_declared_direction_when_the_declaration_has_one():
    """The preview must show the declaration-level direction (r4 = LONG), not a guess."""
    long_scope = _validate(_rebuild(_payload(direction="LONG")))
    short_scope = _validate(_rebuild(_payload(direction="SHORT")))
    assert build_preview(long_scope, market=_Market())["direction"] == "LONG"
    assert build_preview(short_scope, market=_Market())["direction"] == "SHORT"
    # a declaration without a direction keeps the historical fail-closed label
    no_direction = _validate(_rebuild(_payload()))
    assert build_preview(no_direction, market=_Market())["direction"] == (
        "DETERMINED AT EXECUTION"
    )
