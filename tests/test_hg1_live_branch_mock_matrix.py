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

#: The real lifecycle factory, captured before the ``_patch`` fixture replaces the module
#: attribute with a fake: the protocol-metadata rule must be exercised for real.
_REAL_LIFECYCLE_FACTORY = fml.futures_measurement_lifecycle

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


def _venue_row(
    *,
    trade_id: str,
    order_id: int | str,
    side: str = "BUY",
    position_side: str = "LONG",
    qty: str = "0.41",
    price: str = "100",
    time_ms: int = 1790349105890,
) -> dict:
    """One row in the REAL ``/fapi/v1/userTrades`` schema (incident-recorded fields).

    The earlier fake used the internal execution-fills schema, which is exactly why
    the live projection defect stayed invisible offline (Incident #1).
    """
    return {
        "id": trade_id,
        "orderId": order_id,
        "symbol": "SOLUSDT",
        "side": side,
        "positionSide": position_side,
        "qty": qty,
        "price": price,
        "time": time_ms,
        "commission": "0.02",
        "commissionAsset": "USDT",
        "realizedPnl": "0",
    }


class _Client:
    """Fake order client: records payloads, never touches the network."""

    def __init__(
        self,
        rows_per_order: tuple[int, ...] = (1, 1),
        *,
        history_rows: int = 1,
        history_row: dict | None = None,
        history_error: Exception | None = None,
    ) -> None:
        self.payloads: list[dict] = []
        self.rows_per_order = rows_per_order
        self.history_rows = history_rows
        self.history_row = history_row
        self.history_error = history_error

    def fetch_venue_filter(self, symbol: str) -> _Venue:
        assert symbol == "SOLUSDT"
        return _Venue()

    def fetch_reference_price(self, symbol: str) -> Decimal:
        return Decimal("100")

    def submit_entry(self, payload):
        self.payloads.append(dict(payload))
        return {"orderId": len(self.payloads)}

    def fetch_recent_user_trades(self, symbol: str, *, order_id=None, limit: int = 1):
        """``order_id=None`` = the pre-order projection probe (no order placed)."""
        assert symbol == "SOLUSDT"
        if order_id is None:
            if self.history_error is not None:
                raise self.history_error
            if not self.history_rows:
                return []
            return [
                dict(self.history_row or _venue_row(trade_id="hist-1", order_id="h1"))
            ]
        payload = self.payloads[order_id - 1]
        count = (
            self.rows_per_order[order_id - 1]
            if order_id <= len(self.rows_per_order)
            else 1
        )
        return [
            _venue_row(
                trade_id=f"v{order_id}-{i}",
                order_id=order_id,
                side=payload["side"],
                position_side=payload["position_side"],
                qty=payload["quantity"],
            )
            for i in range(count)
        ]

    def fetch_user_trades(self, *, symbol: str, order_id: int):
        return self.fetch_recent_user_trades(symbol, order_id=order_id)


class _PositionReader:
    """Scripted venue position reader: one amount per read, last one sticks."""

    def __init__(self, *amounts: str) -> None:
        self._amounts = list(amounts) or ["0"]
        self.reads: list[tuple[str, str]] = []

    def fetch_position(self, symbol: str, position_side: str) -> dict:
        self.reads.append((symbol, position_side))
        if len(self._amounts) > 1:
            amount = self._amounts.pop(0)
        else:
            amount = self._amounts[0]
        return {
            "symbol": symbol,
            "positionSide": position_side,
            "positionAmt": amount,
        }


class _UnreadablePosition:
    def fetch_position(self, symbol: str, position_side: str) -> dict:
        raise TimeoutError("venue timeout")


class _AccountProbe:
    """Scripted read-only account observation (the real seam needs no network here)."""

    _credentials = None

    def __init__(
        self, *, leverage: int = 20, margin_type: str = "cross", hedge: bool = True
    ) -> None:
        self.leverage = leverage
        self.margin_type = margin_type
        self.hedge = hedge

    def fetch_account(self) -> dict:
        return {
            "canTrade": True,
            "assets": [
                {"asset": "USDT", "walletBalance": "100", "availableMargin": "100"}
            ],
        }

    def fetch_position_mode(self) -> bool:
        return self.hedge

    def fetch_position_risk(self) -> list[dict]:
        return [
            {
                "symbol": "SOLUSDT",
                "positionSide": side,
                "positionAmt": "0",
                "leverage": self.leverage,
                "marginType": self.margin_type,
            }
            for side in ("LONG", "SHORT")
        ]


class _UnobservableAccountProbe:
    """Every read-only account query fails: nothing may be defaulted."""

    _credentials = None

    def fetch_account(self) -> dict:
        raise TimeoutError("venue timeout")

    def fetch_position_mode(self) -> bool:
        raise TimeoutError("venue timeout")

    def fetch_position_risk(self) -> list[dict]:
        raise TimeoutError("venue timeout")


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
        if _SEQUENCE_FAILS["fail"]:
            raise RuntimeError("canonical sequence blocked")
        return {"samples": tuple(samples), "research_run_id": research_run_id}


_ORDER: list[str] = []
_MISSING_BBO_LEG = {"ENTRY": False, "EXIT": False}
_FLAT = {"flat": True}
_FUNDING = {"provenance": object()}
_SEQUENCE_FAILS = {"fail": False}
_FUNDING_CALLS: list[dict] = []


async def _fake_capture(*, symbols, store_path, max_seconds, stop_event=None):
    """Fake continuous bounded capture: runs until the caller signals the round-trip end."""
    import asyncio

    _ORDER.append("capture")
    assert symbols == ("SOLUSDT",)
    assert stop_event is not None, "continuous capture requires the stop signal"
    stopped = False
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=10.0)
        stopped = True
        _ORDER.append("capture_stopped_by_signal")
    except asyncio.TimeoutError:
        _ORDER.append("capture_timeout")
    return {"observations": 1, "stopped_by_signal": stopped}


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
    _FUNDING_CALLS.append(
        {"symbol": symbol, "entry_ts_utc": entry_ts_utc, "exit_ts_utc": exit_ts_utc}
    )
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
    _SEQUENCE_FAILS.update({"fail": False})
    _FUNDING_CALLS.clear()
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
        "position_reader": _PositionReader(),
        "account_client": _AccountProbe(),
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
    # Option A: ONE continuous capture that outlives the exit bind and is stopped after it
    assert order.index("capture") < order.index("entry:BUY/LONG")
    assert order.index("bind:EXIT") < order.index("capture_stopped_by_signal")
    assert "capture_timeout" not in order
    assert result.capture["stopped_by_signal"] is True
    assert result.projection_probe == {"rows_checked": 1, "projection": "VERIFIED"}


def test_capture_session_is_closed_on_a_post_entry_failure():
    """D3: exposure safety first, but the capture lifecycle still closes."""
    _MISSING_BBO_LEG.update({"ENTRY": True})
    with pytest.raises(fd.DeclarationMeasurementError, match="POST_ENTRY_FAILURE_FLATTENED"):
        _run(_scope(), _Client(), position_reader=_PositionReader("0.41", "0"))
    assert "capture_stopped_by_signal" in _ORDER
    assert "capture_timeout" not in _ORDER


def test_capture_session_is_closed_when_the_attempt_is_denied_before_any_order(tmp_path):
    """A pre-entry failure (denied replay) must not leak a capture session."""
    store = _ledger(tmp_path)
    store.backfill_attempt_1()
    client = _Client()
    with pytest.raises(fd.DeclarationMeasurementError, match="ATTEMPT_ALREADY_CONSUMED"):
        _run(_scope(), client, attempt_store=store)
    assert client.payloads == []
    assert "capture_stopped_by_signal" in _ORDER


def test_capture_failure_on_the_success_path_is_not_swallowed(monkeypatch):
    """A capture task that fails after the exit bind is a hard failure, never a success."""
    import asyncio

    async def _failing_capture(*, symbols, store_path, max_seconds, stop_event=None):
        _ORDER.append("capture")
        await asyncio.wait_for(stop_event.wait(), timeout=10.0)
        _ORDER.append("capture_stopped_by_signal")
        raise RuntimeError("venue stream closed")

    monkeypatch.setattr(bbo_deploy, "run_bounded_capture", _failing_capture)
    client = _Client()
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=_PositionReader("0"), capture_runner=_failing_capture)
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text
    assert "venue stream closed" in text
    assert len(client.payloads) == 2  # entry + exit; venue already flat, no close order


def test_short_direction_would_bind_opposite_sides(monkeypatch):
    scope = _scope()
    short = scope.__class__(**{**scope.__dict__, "measurement_direction": "SHORT"})
    plan = fd.entry_plan(short, market=_Client(), client_order_id="x")
    assert (plan["side"], plan["position_side"]) == ("SELL", "SHORT")


# ------------------------------------------------------------- fail-closed


@pytest.mark.parametrize(
    "mutate,code,amounts,close_sent",
    [
        # entry leg live at failure time -> a protective close MUST be sent
        (lambda: _MISSING_BBO_LEG.update({"ENTRY": True}), "ARRIVAL_BBO_MISSING:ENTRY", ("0.41", "0"), True),
        (lambda: _FLAT.update({"flat": False}), "POSITION_NOT_FLAT", ("0.41", "0"), True),
        # exit leg already filled (venue flat) -> re-read proves flat, no close order
        (lambda: _MISSING_BBO_LEG.update({"EXIT": True}), "ARRIVAL_BBO_MISSING:EXIT", ("0",), False),
        (lambda: _FUNDING.update({"provenance": None}), "FUNDING_PROVENANCE_UNKNOWN", ("0",), False),
    ],
)
def test_post_entry_failure_flattens_and_blocks_the_sample(mutate, code, amounts, close_sent):
    """F3: any post-entry failure flattens, and never yields an EconomicSample."""
    mutate()
    client = _Client()
    reader = _PositionReader(*amounts)
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=reader)
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text and code in text
    sent_close = [p for p in client.payloads if p["client_order_id"].startswith("HG1-PF-")]
    assert bool(sent_close) is close_sent
    if close_sent:
        close = sent_close[0]
        assert (close["side"], close["position_side"]) == ("SELL", "LONG")
        assert close["quantity"] == "0.41"
    assert reader.reads[0] == ("SOLUSDT", "LONG")


def test_protective_flatten_failure_is_unresolved_and_sent_once():
    """The close re-reads venue truth: a never-flat venue is UNRESOLVED, not 'flat'."""
    client = _Client()
    reader = _PositionReader("0.41")  # never returns to zero
    _MISSING_BBO_LEG.update({"ENTRY": True})
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=reader)
    text = str(exc.value)
    assert "UNRESOLVED_EXPOSURE" in text
    assert "FLATTEN_NOT_CONFIRMED" in text
    assert "'close_order_id': '2'" in text  # the single close attempt is recorded
    assert len([p for p in client.payloads if p["client_order_id"].startswith("HG1-PF-")]) == 1


def test_unreadable_position_is_unresolved_exposure_never_a_close_guess():
    client = _Client()
    _MISSING_BBO_LEG.update({"ENTRY": True})
    with pytest.raises(fd.DeclarationMeasurementError, match="UNRESOLVED_EXPOSURE") as exc:
        _run(_scope(), client, position_reader=_UnreadablePosition())
    assert "'flatten_failure': 'TimeoutError:venue timeout'" in str(exc.value)
    assert len(client.payloads) == 1  # entry only: no close order was guessed


def test_missing_position_reader_after_entry_fill_is_unresolved_exposure():
    with pytest.raises(fd.DeclarationMeasurementError, match="UNRESOLVED_EXPOSURE") as exc:
        _run(_scope(), position_reader=None)
    assert "POSITION_READER_UNAVAILABLE" in str(exc.value)


def test_entry_leg_failure_still_flattens_a_possibly_live_order():
    """No venue row observed is not 'no exposure': venue truth decides."""
    client = _Client(rows_per_order=(0, 1))
    reader = _PositionReader("0.41", "0")
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=reader)
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text and "ENTRY_FILL_AMBIGUOUS" in text
    assert client.payloads[1]["client_order_id"].startswith("HG1-PF-")


def test_exit_leg_ambiguous_fill_still_reconciles_against_venue_truth():
    client = _Client(rows_per_order=(1, 2))
    reader = _PositionReader("0")  # the exit already filled
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=reader)
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text and "EXIT_FILL_AMBIGUOUS" in text
    assert not [p for p in client.payloads if p["client_order_id"].startswith("HG1-PF-")]


def test_sequence_construction_failure_still_runs_the_post_entry_handler():
    _SEQUENCE_FAILS["fail"] = True
    client = _Client()
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=_PositionReader("0"))
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text and "POST_EXIT_FAILURE" in text
    assert "canonical sequence blocked" in text
    # venue was already flat: the handler re-read truth instead of sending a close
    assert "position already flat; no close order sent" in text
    assert len(client.payloads) == 2  # entry + exit, no protective close


def test_happy_path_builds_and_persists_the_canonical_evidence_record():
    records: list = []
    result = _run(
        _scope(),
        _Client(),
        evidence_recorder=lambda record: records.append(record) or "/tmp/evidence.jsonl",
    )
    assert result.evidence_path == "/tmp/evidence.jsonl"
    assert len(records) == 1
    record = records[0]
    assert record["kind"] == "futures_measurement_attempt_evidence"
    assert record["status"] == "COMPLETE_SAMPLE"
    assert record["declaration"]["fingerprint"] == (
        "40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705"
    )
    assert record["identity"]["dataset_identity_fingerprint"] == (
        "6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d"
    )
    assert record["authorization"]["authorization_id"] == "HG-1-SOLUSDT-1"
    assert record["scope"]["symbol"] == "SOLUSDT"
    assert record["scope"]["direction"] == "LONG"
    assert record["scope"]["account_scope"] == "FUT-SCOPE-HG1"
    assert record["entry"]["venue_row"]["orderId"] == 1
    assert record["exit"]["venue_row"]["orderId"] == 2
    assert [leg["leg_role"] for leg in record["bbo"]["legs"]] == ["ENTRY", "EXIT"]
    assert record["bbo"]["legs"][0]["authority_clock"] == "local_receive_time"
    assert record["projection_probe"] == {"rows_checked": 1, "projection": "VERIFIED"}
    assert record["safety"]["real_trading_eligible"] is False
    assert result.evidence == record


def test_evidence_persistence_failure_is_a_hard_failure_not_a_success():
    """B4: a real execution may never be reported as success without its record."""
    client = _Client()

    def _boom(record):
        raise OSError("disk full")

    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(_scope(), client, position_reader=_PositionReader("0"), evidence_recorder=_boom)
    text = str(exc.value)
    assert "EVIDENCE_PERSISTENCE_FAILURE" in text
    assert "POST_ENTRY_FAILURE_FLATTENED" in text
    assert "POST_EXIT_FAILURE" in text
    # venue was already flat: the handler re-read truth instead of sending a close
    assert "position already flat; no close order sent" in text
    assert len(client.payloads) == 2


def _ledger(tmp_path):
    from sigforge.application.futures_measurement_attempt_store import (
        FuturesMeasurementAttemptStore,
    )

    return FuturesMeasurementAttemptStore("BM-EDGE-FUTURES-ROUNDTRIP-1", root=tmp_path)


def test_attempt_ledger_marks_the_submission_boundary_and_blocks_replay(tmp_path):
    """C: attempt_cap is a machine-enforced invariant, not only a declaration field."""
    from sigforge.application.futures_measurement_attempt_store import (
        STATE_COMPLETE,
        STATE_RESERVED,
        STATE_SUBMITTED,
        STATE_SUBMITTING,
    )

    store = _ledger(tmp_path)
    client = _Client()
    result = _run(_scope(), client, attempt_store=store)
    assert [row["state"] for row in store.rows()] == [
        STATE_RESERVED,
        STATE_SUBMITTING,
        STATE_SUBMITTED,
        STATE_COMPLETE,
    ]
    assert result.attempt_id == "HG-1-SOLUSDT-1#1"
    assert result.evidence["attempt_ledger"]["state"] == STATE_COMPLETE
    assert store.consumed_count(
        store.rows()[0]["declaration_fingerprint"], "HG-1-SOLUSDT-1"
    ) == 1

    # replay: same declaration + same authorization -> denied BEFORE any order
    second_client = _Client()
    with pytest.raises(fd.DeclarationMeasurementError, match="ATTEMPT_ALREADY_CONSUMED"):
        _run(_scope(), second_client, attempt_store=store)
    assert second_client.payloads == []


def test_attempt_ledger_marks_aborted_when_a_post_entry_failure_flattens(tmp_path):
    from sigforge.application.futures_measurement_attempt_store import (
        STATE_ABORTED,
        STATE_SUBMITTING,
    )

    store = _ledger(tmp_path)
    _MISSING_BBO_LEG.update({"ENTRY": True})
    with pytest.raises(fd.DeclarationMeasurementError, match="POST_ENTRY_FAILURE_FLATTENED"):
        _run(_scope(), _Client(), position_reader=_PositionReader("0.41", "0"), attempt_store=store)
    states = [row["state"] for row in store.rows()]
    assert states[-1] == STATE_ABORTED
    assert STATE_SUBMITTING in states
    aborted = store.rows()[-1]
    assert "ARRIVAL_BBO_MISSING" in aborted["failure"]
    assert store.consumed_count(
        aborted["declaration_fingerprint"], aborted["authorization_id"]
    ) == 1
    with pytest.raises(fd.DeclarationMeasurementError, match="ATTEMPT_ALREADY_CONSUMED"):
        _run(_scope(), _Client(), attempt_store=store)


def test_ledger_failure_blocks_the_attempt_before_any_order(tmp_path):
    class _BrokenLedger:
        path = "n/a"

        def guard(self, **kwargs):
            raise RuntimeError("disk full")

        def attempt_crossed_submission(self, attempt):  # pragma: no cover
            return False

        def mark(self, *a, **k):  # pragma: no cover
            raise AssertionError("no state may be written when the guard failed")

    client = _Client()
    with pytest.raises(fd.DeclarationMeasurementError, match="ATTEMPT_LEDGER_FAILURE"):
        _run(_scope(), client, attempt_store=_BrokenLedger())
    assert client.payloads == []


def test_reserved_only_attempt_does_not_consume(tmp_path):
    """Crash before the submission boundary leaves the cap available."""
    store = _ledger(tmp_path)
    row = store.guard(
        declaration_fingerprint=_scope().declaration_fingerprint,
        authorization_id="HG-1-SOLUSDT-1",
        attempt_cap=1,
    )
    assert row["state"] == "RESERVED"
    # a fresh measurement is still allowed (no order was ever sent)
    result = _run(_scope(), _Client(), attempt_store=store)
    assert result.research_run_id
    assert [r["state"] for r in store.rows()][-1] == "COMPLETE"


# ------------------------------------------- Fix A: real funding window (HG-1 r4 incident)


def _clock(step_ms: int = 1000):
    """A now_fn that advances on every call (host clocks can be too coarse)."""
    state = {"n": 0}
    import datetime

    base = datetime.datetime(2026, 9, 26, 2, 0, 0, tzinfo=datetime.timezone.utc)

    def _now() -> str:
        state["n"] += 1
        return (base + datetime.timedelta(milliseconds=step_ms * state["n"])).isoformat()

    return _now


def test_funding_provenance_receives_the_two_legs_real_timestamps():
    """Fix A: the funding window comes from the reconciled legs, never from a check time."""
    result = _run(_scope(), _Client(), now_fn=_clock())
    assert len(_FUNDING_CALLS) == 1
    call = _FUNDING_CALLS[0]
    assert call["entry_ts_utc"] == result.entry_fill.local_timestamp
    assert call["exit_ts_utc"] == result.exit_fill.local_timestamp
    assert call["entry_ts_utc"] < call["exit_ts_utc"]
    assert call["symbol"] == "SOLUSDT"


def test_same_tick_legs_never_produce_an_undecodable_funding_window():
    """Fix A: a coarse clock must not collapse the window into an undecodable cursor."""
    from sigforge.application.binance_funding_income import (
        _decode_cursor,
        income_window_cursor,
    )

    _run(_scope(), _Client(), now_fn=lambda: "2026-09-26T02:00:00Z")
    call = _FUNDING_CALLS[0]
    # both legs share one local tick; the venue timestamps of the rows disambiguate the window
    assert call["entry_ts_utc"] == "2026-09-25T15:11:45.890000Z"
    assert call["exit_ts_utc"] == "2026-09-26T02:00:00.000000Z"
    assert call["entry_ts_utc"] < call["exit_ts_utc"]
    cursor = income_window_cursor(
        start_utc=call["entry_ts_utc"], end_utc=call["exit_ts_utc"]
    )
    assert _decode_cursor(cursor) is not None  # decodable by the venue adapter contract


def test_fully_degenerate_leg_times_still_yield_a_decodable_window():
    """Both clocks identical on both legs: the window widens by the minimum quantum."""
    from sigforge.application.binance_funding_income import (
        _decode_cursor,
        income_window_cursor,
    )
    from sigforge.application.futures_declaration_measurement import funding_window

    class _Fill:
        venue_timestamp = "2026-09-26T02:00:00.000000Z"
        local_timestamp = "2026-09-26T02:00:00.000000Z"

    start, end = funding_window(_Fill(), _Fill())
    assert start == "2026-09-26T02:00:00.000000Z"
    assert end == "2026-09-26T02:00:00.001000Z"
    assert _decode_cursor(income_window_cursor(start_utc=start, end_utc=end)) is not None


def test_funding_window_covers_the_real_round_trip_with_distinct_venue_times():
    """A same local tick with distinct venue times uses the venue span for the window."""
    from sigforge.application.futures_declaration_measurement import funding_window

    class _Fill:
        def __init__(self, venue, local):
            self.venue_timestamp = venue
            self.local_timestamp = local

    start, end = funding_window(
        _Fill("2026-09-26T02:00:00.100000Z", "2026-09-26T02:00:00.500000Z"),
        _Fill("2026-09-26T02:00:01.400000Z", "2026-09-26T02:00:00.500000Z"),
    )
    assert start == "2026-09-26T02:00:00.100000Z"
    assert end == "2026-09-26T02:00:01.400000Z"
    # the normal case keeps the local receive timestamps unchanged
    assert funding_window(
        _Fill("2026-09-26T02:00:00.100000Z", "2026-09-26T02:00:00.500000Z"),
        _Fill("2026-09-26T02:00:01.400000Z", "2026-09-26T02:00:01.900000Z"),
    ) == ("2026-09-26T02:00:00.500000Z", "2026-09-26T02:00:01.900000Z")


def test_runner_funding_window_is_accepted_by_the_attribution_layer():
    """The window the runner now sends is a complete (empty) window -> ZERO_ASSERTED / 0."""
    from decimal import Decimal

    from sigforge.application.funding_income_adapter import (
        FixtureIncomeAdapter,
        IncomePage,
        attribute_funding_from_adapter,
    )
    from sigforge.application.funding_truth import STATUS_ZERO_ASSERTED
    from sigforge.application.futures_declaration_measurement import funding_window

    class _Fill:
        def __init__(self, venue, local):
            self.venue_timestamp = venue
            self.local_timestamp = local

    start, end = funding_window(
        _Fill("2026-09-26T02:37:29.399000Z", "2026-09-26T02:37:29.500000Z"),
        _Fill("2026-09-26T02:37:30.970000Z", "2026-09-26T02:37:31.100000Z"),
    )
    adapter = FixtureIncomeAdapter(
        pages=(
            IncomePage(
                records=(),
                coverage_start_utc=start,
                coverage_end_utc=end,
                source_ref="fixture-income",
            ),
        ),
        account_scope="FUT-ACCT-SCOPE-1",
        available=True,
    )
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol="SOLUSDT", entry_ts_utc=start, exit_ts_utc=end
    )
    assert attribution.status == STATUS_ZERO_ASSERTED
    assert attribution.amount_usdt == Decimal("0")


# ------------------------------------------- Fix B: FAILED attempt evidence


def test_failed_measurement_persists_failed_evidence_and_no_economic_sample():
    """Fix B: a post-entry failure writes status=FAILED evidence, with no sample."""
    records: list = []
    _FUNDING.update({"provenance": None})  # funding UNKNOWN -> exit-phase failure
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(
            _scope(),
            _Client(),
            position_reader=_PositionReader("0"),
            evidence_recorder=lambda record: records.append(record),
        )
    assert "POST_ENTRY_FAILURE_FLATTENED" in str(exc.value)
    assert len(records) == 1
    record = records[0]
    assert record["status"] == "FAILED"
    assert "FUNDING_PROVENANCE_UNKNOWN" in record["failure"]
    assert record["economic_sample"] is None  # never disguised as an EconomicSample
    assert record["canonical_sequence"] is None
    assert record["research_run_id"] == ""
    assert record["entry"]["venue_row"]["orderId"] == 1
    assert record["exit"]["venue_row"]["orderId"] == 2
    assert [leg["leg_role"] for leg in record["bbo"]["legs"]] == ["ENTRY", "EXIT"]
    assert record["flatten_report"]["flat_confirmed"] is True
    assert record["safety"]["real_trading_eligible"] is False


def test_failed_evidence_persistence_failure_never_masks_the_original_failure():
    def _boom(record):
        raise OSError("disk full")

    _FUNDING.update({"provenance": None})
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        _run(
            _scope(),
            _Client(),
            position_reader=_PositionReader("0"),
            evidence_recorder=_boom,
        )
    text = str(exc.value)
    assert "FUNDING_PROVENANCE_UNKNOWN" in text
    assert "EVIDENCE_PERSISTENCE_FAILURE" in text


def test_failed_evidence_carries_the_ledger_aborted_state(tmp_path):
    store = _ledger(tmp_path)
    records: list = []
    _MISSING_BBO_LEG.update({"ENTRY": True})
    with pytest.raises(fd.DeclarationMeasurementError, match="POST_ENTRY_FAILURE_FLATTENED") as exc:
        _run(
            _scope(),
            _Client(),
            position_reader=_PositionReader("0.41", "0"),
            attempt_store=store,
            evidence_recorder=lambda record: records.append(record),
        )
    assert "EVIDENCE_PERSISTENCE_FAILURE" not in str(exc.value)
    assert records[0]["status"] == "FAILED"
    assert records[0]["attempt_ledger"]["attempt_id"].endswith("#1")
    assert records[0]["attempt_ledger"]["state"] == "ABORTED"
    assert records[0]["attempt_ledger"]["attempt_id"] == store.rows()[-1]["attempt_id"]
    assert store.rows()[-1]["state"] == "ABORTED"
    assert store.consumed_count(
        store.rows()[-1]["declaration_fingerprint"], store.rows()[-1]["authorization_id"]
    ) == 1


def test_missing_confirmation_fails_closed(tmp_path):
    scope = _scope()
    with pytest.raises(fd.DeclarationMeasurementError, match="ORDER_CONFIRMATION_MISSING"):
        _run(scope, confirmation="")


def test_local_resource_failure_blocks_the_attempt_before_any_order(tmp_path):
    """The pre-order resource guard must stop the run before an entry order exists."""
    blocker = tmp_path / "store-dir-is-a-file"
    blocker.write_text("x", encoding="utf-8")
    client = _Client()
    store = _ledger(tmp_path)
    with pytest.raises(
        fd.DeclarationMeasurementError, match="LOCAL_RESOURCE_UNAVAILABLE"
    ):
        _run(
            _scope(),
            client,
            bbo_db_path=str(blocker / "bbo.db"),
            attempt_store=store,
        )
    assert client.payloads == []  # order client never called
    assert store.rows() == ()  # nothing reserved, nothing consumed

def test_pre_order_probe_stops_a_venue_schema_mismatch_before_any_order():
    """F2: a projection mismatch surfaces BEFORE an order exists (Incident #1 lesson)."""
    bad = {k: v for k, v in _venue_row(trade_id="1", order_id="1").items() if k != "time"}
    client = _Client(history_row=bad)
    with pytest.raises(fd.DeclarationMeasurementError, match="VENUE_ROW_SCHEMA_MISMATCH") as exc:
        _run(_scope(), client)
    assert "EXECUTION_FILL_VENUE_TIMESTAMP_MISSING" in str(exc.value)
    assert client.payloads == []  # no order was ever submitted


def test_pre_order_probe_without_history_or_venue_read_stays_advisory():
    assert _run(_scope(), _Client(history_rows=0)).projection_probe == {
        "rows_checked": 0,
        "projection": "SCHEMA_UNVERIFIED_NO_HISTORY",
    }
    probe = _run(
        _scope(), _Client(history_error=RuntimeError("venue read failed"))
    ).projection_probe
    assert probe["projection"] == "PROBE_UNAVAILABLE" and probe["reason"] == "RuntimeError"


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


# ------------------------------------------------- protocol metadata wiring (B1)


def test_runner_observes_protocol_metadata_and_hands_it_to_the_lifecycle(monkeypatch):
    """HG-1 Attempt #4 died with PROTOCOL_METADATA_UNOBSERVED because facts were None.

    The runner must observe the canonical protocol metadata through the existing read-only
    preflight and pass the OBSERVED facts into the lifecycle - never facts=None.
    """
    seen: list[dict] = []

    def _recording_lifecycle(**kwargs):
        seen.append(kwargs)
        return _FakeLifecycle()

    monkeypatch.setattr(fml, "futures_measurement_lifecycle", _recording_lifecycle)
    _run(_scope(), _Client())

    assert len(seen) == 1
    facts = seen[0]["facts"]
    assert facts is not None, "facts=None is exactly the r6 defect"
    assert facts["leverage"] == 20
    assert facts["margin_mode"] == "CROSS"
    assert facts["position_mode"] == "HEDGE"


def test_observed_protocol_metadata_satisfies_the_real_lifecycle_rule():
    """Case A: real observation -> the protocol rule produces no UNOBSERVED reason."""
    from sigforge.application.futures_preflight import collect_account_facts

    facts, rows = collect_account_facts(_AccountProbe())
    assert all(
        row["status"] == "OBSERVED"
        for row in rows
        if row["requirement"] in ("position_mode", "margin_mode", "leverage")
    )
    lifecycle = _REAL_LIFECYCLE_FACTORY(runtime=object(), facts=facts)
    assert lifecycle._protocol_reasons() == ()


def test_unobservable_protocol_metadata_still_fails_closed():
    """Case B: no observed value may ever be defaulted into a declared one."""
    from sigforge.application.futures_preflight import collect_account_facts

    facts, rows = collect_account_facts(_UnobservableAccountProbe())
    assert facts["leverage"] is None
    assert facts["margin_mode"] is None
    assert facts["position_mode"] is None
    assert all(
        row["status"] == "UNKNOWN"
        for row in rows
        if row["requirement"] in ("position_mode", "margin_mode", "leverage")
    )

    observed = _REAL_LIFECYCLE_FACTORY(runtime=object(), facts=facts)
    reasons = observed._protocol_reasons()
    assert "PROTOCOL_METADATA_UNOBSERVED:leverage" in reasons
    assert "PROTOCOL_METADATA_UNOBSERVED:margin_mode" in reasons
    assert "PROTOCOL_METADATA_UNOBSERVED:position_mode" in reasons

    # an entirely absent observation is the same contract: UNOBSERVED, never assumed
    missing = _REAL_LIFECYCLE_FACTORY(runtime=object())._protocol_reasons()
    assert missing == reasons


def test_observed_but_mismatched_protocol_metadata_is_not_rewritten():
    """A real observation that disagrees with the declaration stays a MISMATCH."""
    from sigforge.application.futures_preflight import collect_account_facts

    facts, _rows = collect_account_facts(_AccountProbe(leverage=5, margin_type="isolated"))
    lifecycle = _REAL_LIFECYCLE_FACTORY(runtime=object(), facts=facts)
    reasons = lifecycle._protocol_reasons()
    assert any(reason.startswith("PROTOCOL_METADATA_MISMATCH:leverage") for reason in reasons)
    assert any(
        reason.startswith("PROTOCOL_METADATA_MISMATCH:margin_mode") for reason in reasons
    )
