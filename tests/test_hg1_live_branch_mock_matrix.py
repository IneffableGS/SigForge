"""HG-1 live branch mock matrix (control flow / identity binding / fail-closed).

MOCK != REAL EVIDENCE.  Nothing here calls Binance, writes a canonical EconomicSample,
ResearchRun, ResearchResult, ResearchEvidence, Candidate, Certification or Authority, and
the real order endpoint is unreachable by construction (fake client + fake runtime).

Heavy collaborators (FuturesMeasurementRuntime / lifecycle / arrival-BBO binding /
funding) are injected as fakes so this matrix verifies ``run_measurement``'s sequencing,
identity binding and fail-closed gates; those collaborators' own contract semantics are
covered by their existing suites (tests/test_*futures*, tests/test_bbo_*).
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application import (
    futures_bbo_deployment as bbo_deploy,
    futures_declaration_measurement as fd,
    futures_measurement_runtime as fmr,
    futures_provenance as prov,
)
from sigforge.application import futures_measurement_lifecycle as fml

REPO = Path(__file__).resolve().parents[1]
DECLARATION = (
    REPO
    / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json"
)
OLD_DECLARATION = (
    REPO
    / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-1.json"
)
UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
REGISTRY = REPO / "docs/registries"
IN_WINDOW = __import__("datetime").datetime(2026, 9, 25, 15, 30, tzinfo=__import__("datetime").timezone.utc)
CONFIRM = fd.ORDER_CONFIRMATION


class _Venue:
    status = "TRADING"
    qty_step = "0.01"
    min_qty = "0.01"
    min_notional = "5"


class _Client:
    """Fake order client: records payloads, never touches the network."""

    def __init__(self, rows_per_order: tuple[int, ...] = (1, 1)) -> None:
        self.payloads: list[dict] = []
        self.rows_per_order = rows_per_order

    def fetch_venue_filter(self, symbol: str) -> _Venue:
        assert symbol == "SOLUSDT"
        return _Venue()

    def fetch_reference_price(self, symbol: str) -> Decimal:
        return Decimal("100")

    def submit_entry(self, payload):
        self.payloads.append(dict(payload))
        return {"orderId": len(self.payloads)}

    def fetch_user_trades(self, *, symbol: str, order_id: int):
        payload = self.payloads[order_id - 1]
        count = self.rows_per_order[order_id - 1] if order_id <= len(self.rows_per_order) else 1
        return [
            {
                "venue_trade_id": f"v{order_id}-{i}",
                "symbol": symbol,
                "side": payload["side"],
                "venue_filled_at": "2026-09-25T15:30:00Z",
                "filled_at": "2026-09-25T15:30:01Z",
                "amount": payload["quantity"],
                "price": "100",
                "fee_usdt": "0.02",
                "fee_source": prov.FEE_SOURCE_EXECUTION_TRUTH,
                "commissionAsset": "USDT",
            }
            for i in range(count)
        ]


class _FakeRuntime:
    """Mirrors the runtime seam and records the call order."""

    def __init__(self, *, filters, exchange_client, real_measurement_authorized) -> None:
        self.client = exchange_client
        self.order: list[str] = []
        _ORDER.append("runtime")

    def submit_entry(self, payload):
        _ORDER.append(f"entry:{payload['side']}/{payload['position_side']}" if not self.order
                      else f"exit:{payload['side']}/{payload['position_side']}")
        self.order.append(payload["side"])
        return self.client.submit_entry(payload)

    def reconcile_fill(self, submission, acknowledgement, fill):
        _ORDER.append(f"reconcile:{fill.side}")

    def reconcile_fee(self, fill):
        _ORDER.append(f"fee:{fill.side}")

    def build_normal_exit(self, entry):
        _ORDER.append("build_exit")
        side = "SELL" if entry.position_side == "LONG" else "BUY"
        return type(
            "Exit",
            (),
            {
                "symbol": entry.symbol,
                "side": side,
                "position_side": entry.position_side,
                "quantity": entry.quantity,
            },
        )()

    def build_sequence(self, *, samples, research_run_id):
        _ORDER.append("sequence")
        return {"samples": tuple(samples), "research_run_id": research_run_id}


_ORDER: list[str] = []
_MISSING_BBO_LEG = {"ENTRY": False, "EXIT": False}
_FLAT = {"flat": True}
_FUNDING = {"provenance": object()}


async def _fake_capture(*, symbols, store_path, max_seconds):
    _ORDER.append("capture")
    assert symbols == ("SOLUSDT",)
    return {"observations": 1}


def _fake_bind(fill, *, store, leg_role, arrival_ts_utc, entry_notional, venue, max_staleness_ms):
    _ORDER.append(f"bind:{leg_role}")
    if _MISSING_BBO_LEG[leg_role]:
        return fill
    return fill.model_copy(
        update={
            "arrival_bbo_observation_id": f"bbo-{leg_role}",
            "arrival_slippage_usdt": Decimal("0.01"),
        }
    )


def _fake_flat(reader, *, symbol, position_side, observed_at_utc):
    _ORDER.append("flat")
    if reader is None:
        raise AssertionError("reader must be injected")
    return type(
        "Flat",
        (),
        {
            "flat": _FLAT["flat"],
            "verification": object() if _FLAT["flat"] else None,
            "reasons": () if _FLAT["flat"] else ("RESIDUAL_POSITION",),
        },
    )()


def _fake_funding(*, symbol, entry_ts_utc, exit_ts_utc, account_scope, adapter=None, **kw):
    _ORDER.append("funding")
    return type(
        "Funding",
        (),
        {"provenance": _FUNDING["provenance"], "reasons": () if _FUNDING["provenance"] else ("UNKNOWN",)},
    )()


class _FakeAuth:
    @classmethod
    def from_approved_record(cls, record):
        return object()


class _FakeLifecycle:
    def evaluate(self, *, entry, exit, funding, flat, identity=None):
        _ORDER.append("lifecycle")
        return type("Outcome", (), {"complete": True, "sample": object(), "reasons": ()})()


@pytest.fixture(autouse=True)
def _patch(monkeypatch):
    _ORDER.clear()
    _MISSING_BBO_LEG.update({"ENTRY": False, "EXIT": False})
    _FLAT.update({"flat": True})
    _FUNDING.update({"provenance": object()})
    monkeypatch.setattr(bbo_deploy, "run_bounded_capture", _fake_capture)
    monkeypatch.setattr(prov, "bind_trade_fill_arrival", _fake_bind)
    monkeypatch.setattr(prov, "futures_hedge_flat_verification", _fake_flat)
    monkeypatch.setattr(prov, "futures_funding_provenance", _fake_funding)
    monkeypatch.setattr(fmr, "FuturesMeasurementRuntime", _FakeRuntime)
    monkeypatch.setattr(fml, "authorization_fingerprint", lambda record: "f" * 64)
    monkeypatch.setattr(fml, "FuturesMeasurementAuthorization", _FakeAuth)
    monkeypatch.setattr(fml, "futures_measurement_lifecycle", lambda **kw: _FakeLifecycle())
    yield


def _declaration_without_dataset_binding(tmp_path: Path) -> Path:
    """Negative fixture: same declaration minus the Gate-1 dataset identity binding."""
    import json

    from sigforge.contracts.bootstrap_measurement_dataset import dataset_declaration_fingerprint

    real = json.loads(DECLARATION.read_text(encoding="utf-8"))
    payload = {k: v for k, v in real.items() if k not in (
        "kind", "version", "human_decision", "approved_by", "approved_at_utc",
        "t4_fingerprint", "mapping_fingerprint", "supersedes",
    )}
    payload["dataset_provenance"] = {
        k: v for k, v in payload["dataset_provenance"].items()
        if k != "gate1_dataset_declaration_fingerprint"
    }
    document = {
        "kind": "negative_fixture_declaration",
        "approved_at_utc": real.get("approved_at_utc", ""),
        "mapping_fingerprint": payload["hypothesis_mapping_fingerprint"],
        "t4_fingerprint": dataset_declaration_fingerprint(payload),
        **payload,
    }
    path = tmp_path / "hg1-declaration-missing-dataset-identity.json"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def _scope(path=None):
    if path is not None:
        return fd.load_and_validate_declaration(
            path, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
        )
    return fd.load_and_validate_declaration(
        DECLARATION, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
    )


def _run(scope, client=None, *, direction_ok=True, **overrides):
    if not direction_ok:
        scope = scope.__class__(**{**scope.__dict__, "measurement_direction": None})
    params = {
        "client": client or _Client(),
        "confirmation": CONFIRM,
        "account_scope": "FUT-SCOPE-HG1",
        "capture_runner": _fake_capture,
        "capture_seconds": 1.0,
        "bbo_store": object(),
        "position_reader": object(),
        "funding_adapter": object(),
        "now_fn": lambda: "2026-09-25T15:30:00Z",
        "poll_deadline_s": 0.2,
    }
    params.update(overrides)
    return asyncio.run(fd.run_measurement(scope, **params))


# ---------------------------------------------------------------- happy path


def test_happy_path_live_sequence_and_identity_binding(tmp_path):
    client = _Client()
    scope = _scope()
    result = _run(scope, client)
    assert result.research_run_id
    assert result.entry_fill.side == "BUY"
    assert result.entry_fill.position_side == "LONG"
    assert result.exit_fill.side == "SELL"
    assert result.exit_fill.position_side == "LONG"
    assert result.entry_fill.arrival_bbo_observation_id == "bbo-ENTRY"
    assert result.exit_fill.arrival_bbo_observation_id == "bbo-EXIT"
    assert result.entry_fill.arrival_slippage_usdt is not None
    assert result.exit_fill.arrival_slippage_usdt is not None
    assert client.payloads[0]["symbol"] == "SOLUSDT"
    assert client.payloads[1]["side"] == "SELL" and client.payloads[1]["position_side"] == "LONG"
    order = " -> ".join(_ORDER)
    assert order.index("capture") < order.index("entry:BUY/LONG")
    assert order.index("bind:ENTRY") < order.index("build_exit")
    assert order.index("build_exit") < order.index("exit:SELL/LONG")
    assert order.index("bind:EXIT") < order.index("funding")
    assert order.index("funding") < order.index("flat")
    assert order.index("flat") < order.index("lifecycle")
    assert order.index("lifecycle") < order.index("sequence")


def test_short_direction_would_bind_opposite_sides(monkeypatch):
    scope = _scope()
    short = scope.__class__(**{**scope.__dict__, "measurement_direction": "SHORT"})
    plan = fd.entry_plan(short, market=_Client(), client_order_id="x")
    assert (plan["side"], plan["position_side"]) == ("SELL", "SHORT")


# ------------------------------------------------------------- fail-closed


@pytest.mark.parametrize(
    "mutate,code",
    [
        (lambda: _MISSING_BBO_LEG.update({"ENTRY": True}), "ARRIVAL_BBO_MISSING:ENTRY"),
        (lambda: _MISSING_BBO_LEG.update({"EXIT": True}), "ARRIVAL_BBO_MISSING:EXIT"),
        (lambda: _FLAT.update({"flat": False}), "POSITION_NOT_FLAT"),
        (lambda: _FUNDING.update({"provenance": None}), "FUNDING_PROVENANCE_UNKNOWN"),
    ],
)
def test_dependency_failures_fail_closed(tmp_path, mutate, code):
    mutate()
    with pytest.raises(fd.DeclarationMeasurementError, match=code):
        _run(_scope())


def test_missing_confirmation_and_position_reader_fail_closed(tmp_path):
    scope = _scope()
    with pytest.raises(fd.DeclarationMeasurementError, match="ORDER_CONFIRMATION_MISSING"):
        _run(scope, confirmation="")
    with pytest.raises(fd.DeclarationMeasurementError, match="POSITION_READER_UNAVAILABLE"):
        _run(scope, position_reader=None)


def test_ambiguous_fills_fail_closed(tmp_path):
    scope = _scope()
    with pytest.raises(fd.DeclarationMeasurementError, match="ENTRY_FILL_AMBIGUOUS"):
        _run(scope, client=_Client(rows_per_order=(0, 1)))
    with pytest.raises(fd.DeclarationMeasurementError, match="EXIT_FILL_AMBIGUOUS"):
        _run(scope, client=_Client(rows_per_order=(1, 2)))


def test_direction_missing_fails_closed_at_entry_plan(tmp_path):
    with pytest.raises(fd.DeclarationMeasurementError, match="DIRECTION_REQUIRED"):
        _run(_scope(), direction_ok=False)


# ----------------------------------------------- legacy / identity isolation


def test_old_declaration_has_no_direction_and_new_one_is_long():
    assert _scope(OLD_DECLARATION).measurement_direction is None
    assert _scope(DECLARATION).measurement_direction == "LONG"
    assert _scope(DECLARATION).mapping_fingerprint == (
        "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
    )


def test_scope_has_no_legacy_identity_source(tmp_path):
    scope = _scope()
    assert scope.symbol == "SOLUSDT"
    assert scope.research_unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert scope.authorization_id == "HG-1-SOLUSDT-1"
    assert "186f2cde" not in scope.mapping_fingerprint
    assert scope.dataset_identity_fingerprint.startswith("6387afe9")


def test_real_declaration_binds_the_gate1_dataset_identity():
    scope = _scope(DECLARATION)
    assert scope.declaration_fingerprint == (
        "40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705"
    )
    assert scope.dataset_identity_fingerprint == (
        "6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d"
    )
    assert scope.measurement_direction == "LONG"


def test_declaration_without_dataset_binding_still_fails_closed(tmp_path):
    """A declaration lacking the dataset binding must stay invalid for the live path."""
    path = _declaration_without_dataset_binding(tmp_path)
    scope = _scope(path)
    assert scope.dataset_identity_fingerprint == ""
    with pytest.raises(fd.DeclarationMeasurementError, match="DATASET_IDENTITY_MISSING"):
        asyncio.run(
            fd.run_measurement(
                scope,
                client=_Client(),
                confirmation=CONFIRM,
                capture_runner=_fake_capture,
                bbo_store=object(),
                position_reader=object(),
                funding_adapter=object(),
            )
        )
