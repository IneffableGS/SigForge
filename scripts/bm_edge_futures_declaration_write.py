"""Deterministic writer for a new superseding HG-1 measurement declaration (r4).

    python scripts/bm_edge_futures_declaration_write.py \
        --declaration-path docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-4.json \
        --supersedes-declaration .../hg1-solusdt-roundtrip-3.json \
        --window-start 2026-09-26T02:00:00Z --window-end 2026-09-27T02:00:00Z \
        --authorization-id HG-1-SOLUSDT-2 --direction LONG \
        --maximum-notional 50 --maximum-capital 50 \
        --human-decision "..." --approved-by human-operator [--approved-at-utc ...] \
        --supersedes-reason "..." [--write]

Default is a DRY RUN: nothing is written.  ``--write`` creates ONE new declaration file
and refuses to overwrite anything.

A declaration is never hand-edited.  The writer:

* inherits every identity field (unit / lock / identity / mapping / procedure / inclusion /
  exclusion / economic-contract identities / dataset binding / universe semantics / venue
  floors) from the superseded declaration and re-verifies them against the canonical
  contracts - the human supplies only the declaration-level values;
* builds the canonical payload with ``dataset_declaration_payload`` + ``canonical_scope``
  and fingerprints it with ``dataset_declaration_fingerprint``;
* round-trips the payload through ``dataset_declaration_bytes`` (the canonical
  identity-bearing serialization) before writing;
* verifies the final document with ``verify_dataset_declaration`` and the runner's
  ``validate_declaration`` (symbol / caps / attempt cap / 24 h span / open window /
  unit / lock / identity / mapping / procedure / dataset binding);
* keeps the historical chain untouched: the earlier declaration is only READ (its
  path + fingerprint are recorded in ``supersedes``).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from sigforge.application.futures_declaration_measurement import (  # noqa: E402
    DeclarationMeasurementError,
    validate_declaration,
)
from sigforge.contracts.bootstrap_measurement_dataset import (  # noqa: E402
    canonical_scope,
    dataset_declaration_bytes,
    dataset_declaration_fingerprint,
    dataset_declaration_payload,
    verify_dataset_declaration,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp  # noqa: E402

REGISTRY_ROOT = REPO / "docs/registries"
UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
MEASUREMENT_DIR = REPO / "data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1"
WRAPPER_VERSION = "futures-t4-final-declaration-v1"
WRAPPER_KIND = "futures_measurement_t4_final_declaration"

_CONSUMING_STATES = ("SUBMITTING", "SUBMITTED", "ABORTED", "COMPLETE")


def _remaining_unit_budget() -> tuple[int, int]:
    """``(remaining attempts, remaining valid samples)`` for the unit campaign.

    HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION: a Human-authorized
    declaration may carry ``attempt_cap > 1`` / ``valid_sample_target > 1``, but it
    can never widen the unit's admitted campaign budget. Attempts already consumed
    are read from the canonical attempt ledger (the single attempt truth) and valid
    samples from the append-only evidence record.
    """
    try:
        admission = json.loads((UNIT_DIR / "admission.json").read_text(encoding="utf-8"))
        budget = admission["budget"]
        unit_attempt_cap = int(budget["measurement_attempt_cap"])
        unit_sample_target = int(budget["valid_sample_target"])
    except Exception as exc:  # noqa: BLE001 - unreadable budget is BLOCK
        raise DeclarationWriterError("UNIT_BUDGET_MISSING") from exc
    consumed_attempts = 0
    rows: list[dict] = []
    ledger = MEASUREMENT_DIR / "attempts.jsonl"
    if ledger.is_file():
        try:
            rows = [
                json.loads(line)
                for line in ledger.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        except Exception as exc:  # noqa: BLE001 - unreadable ledger is BLOCK
            raise DeclarationWriterError("ATTEMPT_LEDGER_UNREADABLE") from exc
    consumed_attempts = len(
        {
            str(row.get("attempt_id") or "")
            for row in rows
            if str(row.get("state") or "") in _CONSUMING_STATES
        }
    )
    valid_samples = 0
    evidence = MEASUREMENT_DIR / "evidence.jsonl"
    if evidence.is_file():
        for line in evidence.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except Exception as exc:  # noqa: BLE001 - unreadable evidence is BLOCK
                raise DeclarationWriterError("MEASUREMENT_EVIDENCE_UNREADABLE") from exc
            if record.get("status") == "COMPLETE_SAMPLE" and record.get("economic_sample"):
                valid_samples += 1
    return unit_attempt_cap - consumed_attempts, unit_sample_target - valid_samples
WINDOW = timedelta(hours=24)


class DeclarationWriterError(RuntimeError):
    """Fail-closed writer error (message starts with a code)."""


def _read_document(path: str | Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise DeclarationWriterError(f"SUPERSEDED_DECLARATION_UNREADABLE:{exc}") from exc


def _scope(payload: dict) -> dict:
    return dict(payload["canonical_scope"])


def build_r4_document(
    *,
    superseded_document: dict,
    superseded_path: str,
    window_start: str,
    window_end: str,
    authorization_id: str,
    direction: str,
    maximum_notional: str,
    maximum_capital: str,
    human_decision: str,
    dataset_human_decision: str,
    approved_by: str,
    approved_at_utc: str,
    supersedes_reason: str,
    attempt_cap: int = 1,
    valid_sample_target: int = 1,
    maximum_concurrent_open_measurement: int = 1,
) -> tuple[dict, str]:
    """Build the canonical r4 document + its payload fingerprint (no writes)."""
    payload_key = "t4_fingerprint"
    wrapper_keys = {
        "kind",
        "version",
        "human_decision",
        "approved_by",
        "approved_at_utc",
        payload_key,
        "mapping_fingerprint",
        "supersedes",
    }
    base = {k: v for k, v in superseded_document.items() if k not in wrapper_keys}
    superseded_fingerprint = str(superseded_document.get(payload_key) or "")
    if not superseded_fingerprint:
        raise DeclarationWriterError("SUPERSEDED_DECLARATION_HAS_NO_FINGERPRINT")
    if dataset_declaration_fingerprint(base) != superseded_fingerprint:
        raise DeclarationWriterError("SUPERSEDED_DECLARATION_FINGERPRINT_MISMATCH")

    wanted_direction = str(direction or "").strip().upper()
    if wanted_direction not in ("LONG", "SHORT"):
        raise DeclarationWriterError(f"DIRECTION_INVALID:{direction}")
    if int(attempt_cap) < 1 or int(valid_sample_target) < 1:
        raise DeclarationWriterError("ATTEMPT_CAP_OR_SAMPLE_TARGET_BELOW_ONE")
    if int(maximum_concurrent_open_measurement) != 1:
        raise DeclarationWriterError("CONCURRENCY_MUST_BE_ONE")
    remaining_attempts, remaining_valid = _remaining_unit_budget()
    if int(attempt_cap) > remaining_attempts:
        raise DeclarationWriterError(
            f"ATTEMPT_CAP_EXCEEDS_REMAINING_UNIT_BUDGET:{attempt_cap}>{remaining_attempts}"
        )
    if int(valid_sample_target) > remaining_valid:
        raise DeclarationWriterError(
            f"SAMPLE_TARGET_EXCEEDS_REMAINING_VALID_BUDGET:"
            f"{valid_sample_target}>{remaining_valid}"
        )
    if not str(authorization_id or "").strip():
        raise DeclarationWriterError("AUTHORIZATION_ID_MISSING")
    for name, value in (("maximum_notional", maximum_notional), ("maximum_capital", maximum_capital)):
        try:
            parsed = Decimal(str(value))
        except Exception as exc:  # noqa: BLE001
            raise DeclarationWriterError(f"{name.upper()}_INVALID:{value}") from exc
        if parsed <= 0 or parsed > Decimal("50"):
            raise DeclarationWriterError(f"{name.upper()}_OUT_OF_GOVERNED_RANGE:{value}")
    if not str(human_decision or "").strip() or not str(approved_by or "").strip():
        raise DeclarationWriterError("HUMAN_DECISION_OR_APPROVER_MISSING")
    if not str(supersedes_reason or "").strip():
        raise DeclarationWriterError("SUPERSEDES_REASON_MISSING")

    start = canonical_timestamp(window_start)
    end = canonical_timestamp(window_end)
    start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    if (end_dt - start_dt) != WINDOW:
        raise DeclarationWriterError(
            f"WINDOW_MUST_BE_EXACTLY_24H:{end_dt - start_dt}"
        )

    old_scope = _scope(base)
    scope = canonical_scope(
        window_start=start,
        window_end=end,
        symbol_allowlist=old_scope["symbol_allowlist"],
        maximum_notional=str(maximum_notional),
        maximum_capital=str(maximum_capital),
    )
    provenance = dict(base["dataset_provenance"])
    provenance.update(
        {
            "authorization_id": str(authorization_id),
            "human_decision": str(dataset_human_decision or human_decision),
            "attempt_cap": int(attempt_cap),
            "valid_sample_target": int(valid_sample_target),
            "maximum_concurrent_open_measurement": int(
                maximum_concurrent_open_measurement
            ),
        }
    )
    payload = dataset_declaration_payload(
        research_unit_ref=base["research_unit_ref"],
        research_unit_lock_sha256=base["research_unit_lock_sha256"],
        research_unit_identity_sha256=base["research_unit_identity_sha256"],
        hypothesis_mapping_fingerprint=base["hypothesis_mapping_fingerprint"],
        procedure_identity=base["procedure_identity"],
        inclusion_contract_identity=base["inclusion_contract_identity"],
        exclusion_contract_identity=base["exclusion_contract_identity"],
        economic_measurement_contract_identity=base[
            "economic_measurement_contract_identity"
        ],
        scope=scope,
        universe_binding_semantics=base["universe_binding_semantics"],
        dataset_provenance=provenance,
        measurement_direction={
            "direction": wanted_direction,
            "created_by": str(approved_by),
            "created_at_utc": canonical_timestamp(approved_at_utc),
        },
    )
    ok, reasons = verify_dataset_declaration(payload)
    if not ok:
        raise DeclarationWriterError("PAYLOAD_INVALID:" + ",".join(reasons))
    # canonical identity-bearing serialization must round-trip unchanged
    if json.loads(dataset_declaration_bytes(payload)) != payload:
        raise DeclarationWriterError("PAYLOAD_NOT_CANONICAL")
    fingerprint = dataset_declaration_fingerprint(payload)
    if fingerprint == superseded_fingerprint:
        raise DeclarationWriterError("NEW_DECLARATION_FINGERPRINT_UNCHANGED")

    document = {
        "kind": WRAPPER_KIND,
        "version": WRAPPER_VERSION,
        "human_decision": str(human_decision),
        "approved_by": str(approved_by),
        "approved_at_utc": canonical_timestamp(approved_at_utc),
        "mapping_fingerprint": str(payload["hypothesis_mapping_fingerprint"]),
        payload_key: fingerprint,
        "supersedes": {
            "path": str(superseded_path),
            "fingerprint": superseded_fingerprint,
            "reason": str(supersedes_reason),
        },
        **payload,
    }
    return document, fingerprint


def write_declaration(
    document: dict,
    *,
    path: str | Path,
    registry_root: str | Path = REGISTRY_ROOT,
    unit_dir: str | Path = UNIT_DIR,
    now: datetime | None = None,
    write: bool = False,
) -> dict:
    """Validate the document, then (only with ``write=True``) create the file.

    A declaration whose 24 h window has not started yet may be GENERATED but not
    executed (the window rule): the document is then validated as of its own window
    start and ``window_open`` is reported ``False``.  An already-expired window is
    refused - there is nothing to generate.
    """
    target = Path(path)
    if target.exists():
        raise DeclarationWriterError(f"DECLARATION_ALREADY_EXISTS:{target}")
    moment = now or datetime.now(timezone.utc)
    window_open = True
    try:
        scope = validate_declaration(
            document,
            declaration_path=str(target),
            registry_root=registry_root,
            unit_dir=unit_dir,
            now=moment,
        )
    except DeclarationMeasurementError as exc:
        if "WINDOW_INVALID:not_open" not in str(exc):
            raise
        start = datetime.fromisoformat(
            canonical_timestamp(document["canonical_scope"]["window_start"]).replace("Z", "+00:00")
        )
        if moment >= start:
            raise DeclarationWriterError("WINDOW_ALREADY_EXPIRED") from exc
        scope = validate_declaration(
            document,
            declaration_path=str(target),
            registry_root=registry_root,
            unit_dir=unit_dir,
            now=start,
        )
        window_open = False
    if write:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return {
        "path": str(target),
        "written": bool(write),
        "window_open": window_open,
        "fingerprint": str(document["t4_fingerprint"]),
        "symbol": scope.symbol,
        "authorization_id": scope.authorization_id,
        "direction": scope.measurement_direction,
        "maximum_notional": str(scope.maximum_notional),
        "maximum_capital": str(scope.maximum_capital),
        "attempt_cap": scope.attempt_cap,
        "window_start": scope.window_start.isoformat(),
        "window_end": scope.window_end.isoformat(),
        "supersedes": document["supersedes"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bm_edge_futures_declaration_write")
    parser.add_argument("--declaration-path", required=True)
    parser.add_argument("--supersedes-declaration", required=True)
    parser.add_argument("--window-start", required=True)
    parser.add_argument("--window-end", required=True)
    parser.add_argument("--authorization-id", required=True)
    parser.add_argument("--direction", required=True)
    parser.add_argument("--maximum-notional", required=True)
    parser.add_argument("--maximum-capital", required=True)
    parser.add_argument("--attempt-cap", type=int, default=1)
    parser.add_argument("--valid-sample-target", type=int, default=1)
    parser.add_argument("--human-decision", required=True)
    parser.add_argument("--dataset-human-decision", default="")
    parser.add_argument("--approved-by", required=True)
    parser.add_argument("--approved-at-utc", default="")
    parser.add_argument("--supersedes-reason", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    approved_at = args.approved_at_utc or datetime.now(timezone.utc).isoformat()
    document, _fingerprint = build_r4_document(
        superseded_document=_read_document(args.supersedes_declaration),
        superseded_path=args.supersedes_declaration,
        window_start=args.window_start,
        window_end=args.window_end,
        authorization_id=args.authorization_id,
        direction=args.direction,
        maximum_notional=args.maximum_notional,
        maximum_capital=args.maximum_capital,
        attempt_cap=args.attempt_cap,
        valid_sample_target=args.valid_sample_target,
        human_decision=args.human_decision,
        dataset_human_decision=args.dataset_human_decision,
        approved_by=args.approved_by,
        approved_at_utc=approved_at,
        supersedes_reason=args.supersedes_reason,
    )
    summary = write_declaration(
        document, path=args.declaration_path, write=bool(args.write)
    )
    print("NEW SUPERSEDING MEASUREMENT DECLARATION" + ("" if args.write else " (DRY RUN)"))
    for key, value in summary.items():
        print(f"  {key} = {value}")
    print(f"  approved_by = {args.approved_by} · approved_at_utc = {approved_at}")
    if not summary["window_open"]:
        print("  WINDOW NOT OPEN YET — declaration is valid but NOT executable until it starts")
    if not args.write:
        print("  NOTHING WRITTEN — pass --write to create this declaration file")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (DeclarationWriterError, DeclarationMeasurementError) as exc:
        print(f"DECLARATION WRITE FAILED: {exc}")
        raise SystemExit(2) from exc
