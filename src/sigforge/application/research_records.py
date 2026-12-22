"""JSON record stores of the research workbench (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071).

One file per kind under ``<data>/research``: hypothesis records, strategy specs, model experiments, mining runs.
A record is never deleted and its id is never reused; a store that cannot be read is never replaced by a fresh
one. Factor proposals keep their own store (``application/factor_proposals``), written the same way.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_TEXT_CHARS = 600
MAX_NAME_CHARS = 80


def spec_sha256(spec: Mapping[str, Any]) -> str:
    """Hash sorted, compact JSON in the run-once record format."""
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def claim(directory: Path, payload: dict) -> None:
    """Make a unique reservation. A torn claim cannot permit a retry."""
    directory.mkdir(exist_ok=False)
    with (directory / "claim.json").open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, allow_nan=False, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


class RecordError(Exception):
    """``status`` is the HTTP status the bridge returns; ``code`` is stable; ``report`` carries check results."""

    def __init__(self, status: int, code: str, message: str, *, report: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.report = status, code, dict(report) if report is not None else None


def text(value: Any, limit: int = MAX_TEXT_CHARS) -> str:
    """A trimmed string cut to ``limit``; anything that is not a string is empty."""
    return str(value).strip()[:limit] if isinstance(value, str) else ""


def confirmed(record_id: str, confirm: Any, name: Any) -> str:
    """The name of who decides, after the record id was typed again exactly (the owner's confirmation)."""
    if text(confirm, 120) != record_id:
        raise RecordError(422, "CONFIRM", "type the id exactly to confirm")
    who = text(name, MAX_NAME_CHARS)
    if not who:
        raise RecordError(422, "DECIDED_BY", "the name of who decides is required")
    return who


@dataclass(frozen=True)
class RecordStore:
    """``<data>/<relpath>``: ``{<key>: [records], "updated_at": ...}``; ids are ``<PREFIX>-YYYYMMDD-NN``."""

    relpath: Path
    key: str
    id_field: str
    id_prefix: str
    lock: threading.Lock = field(default_factory=threading.Lock, compare=False, repr=False)

    def read(self, data_dir: Path | str) -> dict[str, Any]:
        path = Path(data_dir) / self.relpath
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {self.key: []}
        except (OSError, ValueError) as exc:  # never start a fresh store over one that cannot be read
            raise RecordError(500, "STORE_UNREADABLE", f"{self.relpath.as_posix()} is unreadable: {exc}") from exc
        if not isinstance(body, dict) or not isinstance(body.get(self.key), list):
            raise RecordError(500, "STORE_UNREADABLE", f"{self.relpath.as_posix()} is not a {self.key} store")
        return body

    def write(self, data_dir: Path | str, store: Mapping[str, Any], now: datetime) -> None:
        path = Path(data_dir) / self.relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({**store, "updated_at": now.isoformat()}, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(path)

    def next_id(self, store: Mapping[str, Any], now: datetime) -> str:
        prefix = f"{self.id_prefix}-{now.astimezone(timezone.utc):%Y%m%d}-"
        taken = [int(r[self.id_field][len(prefix):]) for r in store[self.key]
                 if str(r.get(self.id_field, "")).startswith(prefix) and r[self.id_field][len(prefix):].isdigit()]
        return f"{prefix}{max(taken, default=0) + 1:02d}"

    def find(self, store: Mapping[str, Any], record_id: str) -> dict[str, Any]:
        record = next((r for r in store[self.key] if r.get(self.id_field) == record_id), None)
        if record is None:
            raise RecordError(404, "UNKNOWN_RECORD", f"no record {record_id!r} in {self.relpath.as_posix()}")
        return record

    def records(self, data_dir: Path | str) -> list[dict[str, Any]] | None:
        """The records, oldest first; ``None`` when the store cannot be read."""
        try:
            return list(self.read(data_dir)[self.key])
        except RecordError:
            return None


# The run-once objects of the workbench (``application/research_authoring``). Each record may carry the
# ``hypothesis_id`` it quantifies; ``research_hypotheses.links`` reads these stores to show it.
STRATEGY_SPECS = RecordStore(Path("research") / "strategy_specs.json", "specs", "record_id", "SP")
INTRADAY_SPECS = RecordStore(Path("research") / "intraday_specs.json", "specs", "record_id", "IS")
MODEL_EXPERIMENTS = RecordStore(Path("research") / "model_experiments.json", "experiments", "record_id", "MX")
DEEP_SEQUENCE_MODELS = RecordStore(Path("research") / "deep_sequence_models.json", "experiments", "record_id", "DS")
MINING_RUNS = RecordStore(Path("research") / "mining_runs.json", "runs", "record_id", "MR")
HOLDOUT_TESTS = RecordStore(Path("research") / "holdout_tests.json", "holdout_tests", "record_id", "HO")
STAT_ARB_PORTFOLIOS = RecordStore(Path("research") / "stat_arb_portfolios.json", "portfolios", "record_id", "SA")
CS_MAPT_PAIRS = RecordStore(Path("research") / "cs_mapt_pairs.json", "pairs", "record_id", "CP")
CS_MAPT_L1 = RecordStore(Path("research") / "cs_mapt_l1.json", "studies", "record_id", "L1")
CS_MAPT_CS = RecordStore(Path("research") / "cs_mapt_cs.json", "studies", "record_id", "MC")
CS_MAPT_INTRA = RecordStore(Path("research") / "cs_mapt_intra.json", "studies", "record_id", "MI")
CS_MAPT_EVT = RecordStore(Path("research") / "cs_mapt_evt.json", "studies", "record_id", "ME")
LINKED_STORES = (("strategy_spec", STRATEGY_SPECS), ("intraday_spec", INTRADAY_SPECS),
                 ("model_experiment", MODEL_EXPERIMENTS), ("deep_sequence", DEEP_SEQUENCE_MODELS),
                 ("mining_run", MINING_RUNS), ("holdout_test", HOLDOUT_TESTS),
                 ("stat_arb_portfolio", STAT_ARB_PORTFOLIOS), ("cs_mapt_pair", CS_MAPT_PAIRS),
                 ("cs_mapt_l1", CS_MAPT_L1), ("cs_mapt_cs", CS_MAPT_CS),
                 ("cs_mapt_intra", CS_MAPT_INTRA), ("cs_mapt_evt", CS_MAPT_EVT))
