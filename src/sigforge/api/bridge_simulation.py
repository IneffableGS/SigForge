"""Controlled-simulation bridge for the React frontend (master contract).

Serves ``POST /api/simulation/run`` (+ ``/simulation/execute`` alias),
``GET /api/simulation/ledger-state`` and ``GET /api/simulation/wal-records``
in the shapes master's ``SimulationService`` / ``PersistentLedgerService``
return, backed by the real production E2E simulation chain
(``application.production_simulation.chain.run_simulation``) and its
append-only ``SimulationRunStore``.

Safety properties:

* Engineering evidence only, never trading authority. Every response carries
  ``authority: ENGINEERING_EVIDENCE_ONLY`` and ``trading_authority: false``.
* The chain executes against ``FakeExchange`` only (built by
  ``build_advisory_paper_pipeline``); the bridge re-checks the venue recorded
  in the EXECUTION stage evidence and fails closed on anything else.
* Readiness is derived server-side (the real kill switch); client
  ``runtimeReady``/``provenanceValid`` are never defaulted to true, an
  explicit ``false`` fails closed, and ``hitlConfirmed`` must be ``true``.
* Run state lives under ``<data_dir>/simulation_runs/<run_id>/``; the chain
  snapshots the production tables before/after and reports
  ``production_state_unchanged``.
* No fabricated economics: the chain has no exit leg, slippage model or fee
  model, so ``economic_sample``/``research_intent``/PnL/slippage are ``null``.
  The chain does not evaluate the production authorization or the intent /
  execution admission gates, so those gate flags are ``null``. They are
  emitted twice: semantic names (``intent_gate_passed`` /
  ``execution_authority_passed``) and the master contract names
  (``c07_passed`` / ``c08_passed``, kept until origin/master switches)
  and no authorization is consumed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-simulation"])

AUTHORITY = "ENGINEERING_EVIDENCE_ONLY"
DISCLAIMER = (
    "Controlled simulation is engineering evidence on FakeExchange, never trading authority."
)
SIMULATION_VENUE = "FakeExchange"
# The chain's FakeExchange fixture (application.advisory_paper) only quotes BTCUSDT.
SUPPORTED_SYMBOLS = ("BTCUSDT",)
RUNS_DIRNAME = "simulation_runs"
_FAILURE_STATUSES = ("DENY", "FAIL")


class SimulationInputError(ValueError):
    """Invalid simulation request (HTTP 422, master-shaped body)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _positive(raw: Any, name: str) -> float:
    value = _float_or_none(raw)
    if value is None or value <= 0:
        raise SimulationInputError(f"{name}_REQUIRED: a positive number is required (got {raw!r})")
    return value


def _clean_symbol(raw: Any) -> str:
    text = str(raw or "").strip().upper().split(":", 1)[0].replace("/", "")
    if not text.isalnum():
        raise SimulationInputError(f"INVALID_SYMBOL: {raw!r}")
    return text


def _side(raw: Any) -> str | None:
    text = str(raw or "").strip().upper()
    if text in {"LONG", "BUY"}:
        return "long"
    if text in {"SHORT", "SELL"}:
        return "short"
    return None


# Gate flags the engineering chain never evaluates: semantic names first, then the
# master contract aliases (c07 = canonical trade-intent gate, c08 = production
# execution authority; see docs/architecture/naming-conventions.md §3.3).
_UNEVALUATED_GATE_FLAGS: dict[str, None] = {
    "intent_gate_passed": None,
    "execution_authority_passed": None,
    "c07_passed": None,
    "c08_passed": None,
}


def _flag(body: dict[str, Any], camel: str, snake: str) -> bool | None:
    for key in (camel, snake):
        if key in body and body[key] is not None:
            return body[key] is True
    return None


def _base(**extra: Any) -> dict[str, Any]:
    return {
        "authority": AUTHORITY,
        "trading_authority": False,
        "disclaimer": DISCLAIMER,
        "source": "production-simulation-chain",
        **extra,
    }


def _rejection(
    status: int, stage: str, reasons: list[str], *, intent: dict[str, Any] | None = None
) -> JSONResponse:
    body = _base(
        success=False,
        stage_reached=stage,
        intent=intent,
        **_UNEVALUATED_GATE_FLAGS,
        execution_truth=None,
        economic_sample=None,
        research_intent=None,
        rejection_reasons=reasons,
        detail="; ".join(reasons),
        simulation_run_id=None,
        verdict=None,
    )
    return JSONResponse(body, status_code=status)


def runtime_readiness(app: Any) -> dict[str, Any]:
    """Server-side readiness (client flags are never trusted as ``true``).

    Runtime readiness = the real SafetyStateMachine kill switch is readable and
    not active. Provenance validity is not applicable to the simulation-scoped
    fixture intent, so it is reported as ``None`` (unknown), never ``True``.
    """

    from sigforge.application.execution_admin import KillSwitch
    from sigforge.persistence.repository import Repository

    data_dir = getattr(app, "data_dir", None)
    try:
        if data_dir is None:
            raise RuntimeError("server runtime has no data_dir")
        status = KillSwitch(Repository(Path(data_dir) / "sigforge.db")).status()
        active = bool(status["kill_switch"])
    except Exception as exc:  # noqa: BLE001 - unreadable state is NOT ready
        return {
            "runtime_ready": False,
            "reason": f"RUNTIME_READINESS_UNKNOWN: {exc}",
            "kill_switch_active": None,
            "provenance_valid": None,
            "source": "safety-state-machine",
        }
    return {
        "runtime_ready": not active,
        "reason": "KILL_SWITCH_ACTIVE" if active else "kill switch inactive",
        "kill_switch_active": active,
        "provenance_valid": None,
        "source": "safety-state-machine",
    }


def runs_root(app: Any) -> Path:
    data_dir = getattr(app, "data_dir", None)
    if data_dir is None:
        raise RuntimeError("SIMULATION_DATA_DIR_MISSING: server runtime has no data_dir")
    return Path(data_dir) / RUNS_DIRNAME


def _parse_request(body: dict[str, Any]) -> dict[str, Any]:
    decision = body.get("decision") if isinstance(body.get("decision"), dict) else {}
    symbol = _clean_symbol(body.get("symbol") or decision.get("symbol") or "BTCUSDT")
    side = _side(body.get("side")) or _side(decision.get("direction")) or _side(
        decision.get("side")
    )
    if side is None:
        side = "long"
    price = _positive(body.get("requestedPrice", body.get("requested_price")), "REQUESTED_PRICE")
    qty = _positive(body.get("requestedQty", body.get("requested_qty")), "REQUESTED_QTY")
    scenario = str(body.get("scenario") or "valid")
    leverage_raw = body.get("leverage")
    requested_leverage = None
    if leverage_raw is not None and leverage_raw != "":
        lev = _float_or_none(leverage_raw)
        if lev is None or lev < 1 or lev != int(lev):
            raise SimulationInputError(f"INVALID_LEVERAGE: {leverage_raw!r}")
        requested_leverage = int(lev)
    digest = body.get("intentDigest") or body.get("intent_digest")
    if digest is not None and (not isinstance(digest, str) or len(digest) > 256):
        raise SimulationInputError("INVALID_INTENT_DIGEST: a string of at most 256 chars")
    return {
        "requested_leverage": requested_leverage,
        "intent_digest": digest,
        "symbol": symbol,
        "side": side,
        "requested_price": price,
        "requested_qty": qty,
        "notional": price * qty,
        "authorization_id": body.get("authorizationId") or body.get("authorization_id") or None,
        "decision_id": decision.get("decision_id"),
        "hitl": _flag(body, "hitlConfirmed", "hitl_confirmed"),
        "runtime_ready": _flag(body, "runtimeReady", "runtime_ready"),
        "provenance_valid": _flag(body, "provenanceValid", "provenance_valid"),
        "scenario": scenario,
    }


def _intent_view(req: dict[str, Any], *, intent_id: str | None, status: str) -> dict[str, Any]:
    return {
        "intent_id": intent_id,
        "strategy_decision_id": req.get("decision_id"),
        "authorization_id": req.get("authorization_id"),
        "symbol": req["symbol"],
        "side": "BUY" if req["side"] == "long" else "SELL",
        "order_type": "MARKET",
        "requested_qty": req["requested_qty"],
        "requested_price": req["requested_price"],
        "requested_notional_usdt": round(req["notional"], 8),
        "requested_leverage": req.get("requested_leverage"),
        "intent_digest": req.get("intent_digest"),
        "created_at_utc": _utc_now(),
        "status": status,
    }


def _stage_rows(run: Any) -> list[dict[str, Any]]:
    return [
        {"stage": row["stage"], "status": row["status"], "reason": row.get("reason", "")}
        for row in run.stages()
    ]


def _payload(run: Any, stage: str) -> tuple[dict[str, Any], dict[str, Any]]:
    snap = run.stage_snapshot(stage) or {}
    return dict(snap.get("payload") or {}), dict(snap.get("volatile") or {})


def _execution_truth(run: Any, *, symbol: str, side: str, intent_id: str | None) -> dict | None:
    rows = {row["stage"]: row["status"] for row in run.stages()}
    if rows.get("EXECUTION") != "PASS":
        return None
    payload, _ = _payload(run, "EXECUTION")
    venue = payload.get("venue")
    if venue != SIMULATION_VENUE:
        # Fail closed: the controlled simulation must never touch a real venue.
        raise RuntimeError(f"SIMULATION_VENUE_NOT_FAKE: execution venue was {venue!r}")
    _, oms_volatile = _payload(run, "OMS")
    fill_price = _float_or_none(payload.get("fill_price"))
    amount = _float_or_none(payload.get("amount"))
    fee = _float_or_none(payload.get("fee_usdt"))
    return {
        "execution_truth_id": f"{run.run_id}:EXECUTION",
        "order_id": oms_volatile.get("order_id"),
        "internal_order_id": oms_volatile.get("internal_order_id"),
        "intent_id": intent_id,
        "symbol": symbol,
        "side": "BUY" if side == "long" else "SELL",
        "order_type": "MARKET",
        "filled_qty": amount,
        "avg_fill_price": fill_price,
        "fill_price_source": "FakeExchange fixture quote (not a market price)",
        "total_fee_usdt": fee,
        "total_slippage_usdt": None,
        "realized_slippage_bps": None,
        "slippage_model": None,
        "status": "FILLED",
        "venue": venue,
        "execution_environment": "FAKE_EXCHANGE_SIMULATION",
    }


def _stage_reached(verdict: str | None, stages: list[dict[str, Any]]) -> str:
    if verdict == "SIMULATION_PASS":
        return "EXECUTED"
    for row in stages:
        if row["status"] in _FAILURE_STATUSES:
            return f"{row['stage']}_{row['status']}"
    return "INCOMPLETE"


def _run_chain(root: Path, production_data_dir: Path, req: dict[str, Any]) -> tuple[Any, dict]:
    from sigforge.application.production_simulation import chain as sim_chain

    spec = {
        "symbol": req["symbol"],
        "side": req["side"],
        "notional_usdt": str(Decimal(repr(req["notional"]))),
        "requested_price": str(req["requested_price"]),
        "requested_qty": str(req["requested_qty"]),
        "authorization_ref": req.get("authorization_id"),
        "decision_ref": req.get("decision_id"),
        # Recorded only: the chain builds its own simulation-scoped intent
        # (leverage 1); the actual intent leverage is read back from evidence.
        "requested_leverage": req.get("requested_leverage"),
        "intent_digest": req.get("intent_digest"),
        "origin": "api-bridge",
        "scenario": req["scenario"],
    }
    return sim_chain.run_simulation(
        scenario=req["scenario"],
        spec=spec,
        store_root=root,
        production_data_dir=production_data_dir,
        config_dir=sim_chain.ROOT / "config" / "pilot",
    )


async def _handle_simulation(request: Request) -> Any:
    from sigforge.application.production_simulation.chain import SCENARIOS

    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = None
    if not isinstance(body, dict):
        return _rejection(422, "INPUT_REJECTED", ["INVALID_BODY: a JSON object is required"])
    try:
        req = _parse_request(body)
    except SimulationInputError as exc:
        return _rejection(422, "INPUT_REJECTED", [str(exc)])

    if req["scenario"] not in SCENARIOS:
        return _rejection(
            422, "INPUT_REJECTED", [f"UNKNOWN_SCENARIO: {req['scenario']!r} (allowed: {list(SCENARIOS)})"]
        )
    if req["symbol"] not in SUPPORTED_SYMBOLS:
        return _rejection(
            422,
            "INPUT_REJECTED",
            [
                f"SIMULATION_SYMBOL_UNSUPPORTED: {req['symbol']} has no FakeExchange fixture quote "
                f"(supported: {list(SUPPORTED_SYMBOLS)})"
            ],
            intent=_intent_view(req, intent_id=None, status="REJECTED"),
        )
    # Fail closed on explicit negative operator assertions (master eligibility semantics).
    for flag, code in (
        ("hitl", "HITL_NOT_CONFIRMED"),
        ("runtime_ready", "RUNTIME_NOT_READY"),
        ("provenance_valid", "PROVENANCE_INVALID"),
    ):
        if req[flag] is False or (flag == "hitl" and req[flag] is not True):
            return _rejection(
                200,
                code,
                [f"{code}: simulation not run (fail-closed)"],
                intent=_intent_view(req, intent_id=None, status="REJECTED"),
            )

    app = request.app.state.sf
    readiness = await asyncio.to_thread(runtime_readiness, app)
    if not readiness["runtime_ready"]:
        code = (
            "KILL_SWITCH_ACTIVE"
            if readiness["kill_switch_active"]
            else "RUNTIME_READINESS_UNKNOWN"
        )
        return _rejection(
            200,
            "RUNTIME_NOT_READY",
            [f"{code}: simulation not run (fail-closed) - {readiness['reason']}"],
            intent=_intent_view(req, intent_id=None, status="REJECTED"),
        )

    try:
        root = runs_root(app)
        production_data_dir = Path(app.data_dir)
        run, summary = await asyncio.to_thread(_run_chain, root, production_data_dir, req)
        stages = _stage_rows(run)
        trade_payload, _ = _payload(run, "TRADE_INTENT")
        intent_id = trade_payload.get("intent_id")
        execution_truth = _execution_truth(
            run, symbol=req["symbol"], side=req["side"], intent_id=intent_id
        )
    except Exception as exc:  # noqa: BLE001 - explicit error, never fabricated
        logger.warning("controlled simulation failed: %s", exc)
        return JSONResponse(
            _base(
                success=False,
                error=f"SIMULATION_FAILED: {exc}",
                detail=f"SIMULATION_FAILED: {exc}",
                stage_reached="SIMULATION_ERROR",
                **_UNEVALUATED_GATE_FLAGS,
                intent=None,
                execution_truth=None,
                economic_sample=None,
                rejection_reasons=[str(exc)],
            ),
            status_code=500,
        )

    verdict = summary.get("verdict")
    oms_ok = any(r["stage"] == "OMS" and r["status"] == "PASS" for r in stages)
    rejection_reasons = [
        f"{r['stage']} {r['status']}: {r['reason']}" for r in stages if r["status"] in _FAILURE_STATUSES
    ]
    intent = _intent_view(req, intent_id=intent_id, status="APPROVED" if oms_ok else "REJECTED")
    intent["leverage"] = trade_payload.get("leverage")
    return _base(
        success=verdict == "SIMULATION_PASS",
        stage_reached=_stage_reached(verdict, stages),
        intent=intent,
        readiness=readiness,
        **_UNEVALUATED_GATE_FLAGS,
        gates_evaluated={"production_authorization": False, "intent_gate": False, "execution_authority": False},
        authorization_consumed=False,
        execution_truth=execution_truth,
        economic_sample=None,
        research_intent=None,
        rejection_reasons=rejection_reasons,
        detail="; ".join(rejection_reasons) or None,
        simulation_run_id=run.run_id,
        verdict=verdict,
        scenario=req["scenario"],
        stages=stages,
        exchange=SIMULATION_VENUE,
        production_state_unchanged=summary.get("production_state_unchanged"),
        notes=[
            "The chain sizes the order from requestedPrice x requestedQty and fills at the "
            "FakeExchange fixture quote; filled_qty/avg_fill_price come from the simulation evidence.",
            "Production authorization and the intent / execution admission gates are not evaluated by the "
            "engineering simulation chain; no authorization is consumed.",
            "No exit leg, fee or slippage model: economic_sample/research_intent are null.",
        ],
    )


@router.post("/simulation/run")
async def bridge_simulation_run(request: Request) -> Any:
    return await _handle_simulation(request)


@router.post("/simulation/execute")
async def bridge_simulation_execute(request: Request) -> Any:
    """Alias of ``POST /api/simulation/run`` (master parity)."""

    return await _handle_simulation(request)


# --------------------------------------------------------------------- read side


def _load_runs(root: Path) -> list[Any]:
    from sigforge.application.production_simulation.evidence import SimulationRunStore

    if not root.is_dir():
        return []
    store = SimulationRunStore(root)
    runs = []
    for child in root.iterdir():
        if not (child / "run.json").is_file():
            continue
        try:
            run = store.load(child.name)
            created = run.run_json.get("created_at") or ""
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        runs.append((created, child.name, run))
    runs.sort(key=lambda item: (item[0], item[1]))
    return [run for _, _, run in runs]


def _record(run: Any, sequence: int) -> dict[str, Any]:
    doc = run.run_json
    stages = {row["stage"]: row["status"] for row in run.stages()}
    input_payload, _ = _payload(run, "INPUT")
    spec = dict(input_payload.get("spec") or {})
    trade_payload, _ = _payload(run, "TRADE_INTENT")
    exec_payload, _ = _payload(run, "EXECUTION")
    executed = stages.get("EXECUTION") == "PASS"
    executed_qty = _float_or_none(exec_payload.get("amount")) if executed else None
    executed_price = _float_or_none(exec_payload.get("fill_price")) if executed else None
    fee_usdt = _float_or_none(exec_payload.get("fee_usdt")) if executed else None
    notional = (
        executed_qty * executed_price
        if executed_qty is not None and executed_price is not None
        else None
    )
    fee_bps = (
        round(fee_usdt / notional * 10000, 4)
        if fee_usdt is not None and notional
        else None
    )
    verdict = run.verdict()
    return {
        "record_id": run.run_id,
        "status": verdict or "INCOMPLETE",
        "wal_sequence_num": sequence,
        "wal_checksum": doc.get("evidence_fingerprint") or None,
        "chain_fingerprint": doc.get("chain_fingerprint") or None,
        "input_fingerprint": doc.get("input_fingerprint") or None,
        "git_head_sha": doc.get("git_head_sha"),
        "authorization_id": spec.get("authorization_ref"),
        "intent_id": trade_payload.get("intent_id"),
        "symbol": spec.get("symbol"),
        "side": "SELL" if spec.get("side") == "short" else "BUY",
        "order_type": "MARKET",
        "requested_qty": _float_or_none(spec.get("requested_qty")),
        "requested_price": _float_or_none(spec.get("requested_price")),
        "requested_notional_usdt": _float_or_none(spec.get("notional_usdt")),
        "executed_qty": executed_qty,
        "executed_price": executed_price,
        "fee_bps": fee_bps,
        "fee_usdt": fee_usdt,
        "slippage_bps": None,
        "slippage_usdt": None,
        "funding_drift_bps": None,
        "gross_pnl_bps": None,
        "gross_pnl_usdt": None,
        "net_pnl_bps": None,
        "net_pnl_usdt": None,
        "recorded_at_utc": doc.get("created_at"),
        "scenario": spec.get("scenario"),
        "stages": stages,
        "venue": exec_payload.get("venue") if executed else None,
    }


def _read_records(app: Any, limit: int) -> list[dict[str, Any]]:
    runs = _load_runs(runs_root(app))
    records = [_record(run, index) for index, run in enumerate(runs, start=1)]
    return records[-limit:] if limit > 0 else records


@router.get("/simulation/wal-records")
@router.get("/simulation/p2/wal-records", include_in_schema=False)  # legacy alias
async def bridge_simulation_wal_records(request: Request, limit: int = 100) -> Any:
    limit = max(1, min(int(limit), 1000))
    try:
        records = await asyncio.to_thread(_read_records, request.app.state.sf, limit)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            _base(records=[], error=f"SIMULATION_STORE_UNREADABLE: {exc}"), status_code=500
        )
    return _base(records=records, count=len(records), limit=limit)


def _ledger_state(app: Any) -> dict[str, Any]:
    root = runs_root(app)
    runs = _load_runs(root)
    records = [_record(run, index) for index, run in enumerate(runs, start=1)]
    verdict_counts: dict[str, int] = {}
    for rec in records:
        verdict_counts[rec["status"]] = verdict_counts.get(rec["status"], 0) + 1
    unresolved = sum(1 for rec in records if rec["stages"].get("RECONCILIATION") == "FAIL")
    last = records[-1] if records else None
    return {
        "wal_file_path": str(root),
        "store_kind": "append-only simulation run directories",
        "total_records_count": len(records),
        "last_sequence_num": len(records),
        "last_wal_checksum": last["wal_checksum"] if last else None,
        "last_record_id": last["record_id"] if last else None,
        "last_recorded_at_utc": last["recorded_at_utc"] if last else None,
        "reconciliation_balanced": unresolved == 0,
        "unresolved_discrepancies_count": unresolved,
        "incomplete_runs_count": verdict_counts.get("INCOMPLETE", 0),
        "verdict_counts": verdict_counts,
        "last_crash_recovery_utc": None,
        "recovered_intents_count": None,
    }


@router.get("/simulation/ledger-state")
@router.get("/simulation/p2/ledger-state", include_in_schema=False)  # legacy alias
async def bridge_simulation_ledger_state(request: Request) -> Any:
    try:
        state = await asyncio.to_thread(_ledger_state, request.app.state.sf)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            _base(state=None, error=f"SIMULATION_STORE_UNREADABLE: {exc}"), status_code=500
        )
    return _base(state=state)
