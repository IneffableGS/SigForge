"""Sprint 13: Alpha <-> Model promotion closure via hypothesis linkage.

An append-only, profile-isolated registry binds a promoted model_id to the
AlphaHypothesis it was validated under. This gives the full trace:
Hypothesis -> Alpha validation -> Model -> Model validation -> Promotion ->
Admission -> Runtime. The registry records provenance only; it never changes
promotion/admission/safety semantics.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


@dataclass(frozen=True)
class ModelHypothesisLink:
    model_id: str
    hypothesis_id: str
    source: str
    expected_direction: str
    effective_regime: str
    symbol: str
    linked_at: str
    link_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "hypothesis_id": self.hypothesis_id,
            "source": self.source,
            "expected_direction": self.expected_direction,
            "effective_regime": self.effective_regime,
            "symbol": self.symbol,
            "linked_at": self.linked_at,
            "link_fingerprint": self.link_fingerprint,
        }


def _link_fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


class ModelHypothesisLinkRegistry:
    """Append-only sqlite linkage ledger (INSERT + SELECT only)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS model_hypothesis_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    hypothesis_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    expected_direction TEXT NOT NULL,
                    effective_regime TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    linked_at TEXT NOT NULL,
                    link_fingerprint TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_mhl_model ON "
                "model_hypothesis_links(model_id)"
            )
            conn.commit()

    def record_link(
        self,
        *,
        model_id: str,
        hypothesis_id: str,
        source: str,
        expected_direction: str,
        effective_regime: str,
        symbol: str,
        linked_at: str | None = None,
    ) -> ModelHypothesisLink:
        core = {
            "model_id": model_id,
            "hypothesis_id": hypothesis_id,
            "source": source,
            "expected_direction": expected_direction,
            "effective_regime": effective_regime,
            "symbol": symbol,
        }
        fingerprint = _link_fingerprint(core)
        link = ModelHypothesisLink(
            model_id=model_id,
            hypothesis_id=hypothesis_id,
            source=source,
            expected_direction=expected_direction,
            effective_regime=effective_regime,
            symbol=symbol,
            linked_at=linked_at or datetime.now(timezone.utc).isoformat(),
            link_fingerprint=fingerprint,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_hypothesis_links
                    (model_id, hypothesis_id, source, expected_direction,
                     effective_regime, symbol, linked_at, link_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    link.model_id,
                    link.hypothesis_id,
                    link.source,
                    link.expected_direction,
                    link.effective_regime,
                    link.symbol,
                    link.linked_at,
                    link.link_fingerprint,
                ),
            )
            conn.commit()
        return link

    def history(self, model_id: str) -> list[ModelHypothesisLink]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM model_hypothesis_links WHERE model_id = ? "
                "ORDER BY id ASC",
                (model_id,),
            ).fetchall()
        return [
            ModelHypothesisLink(
                model_id=r["model_id"],
                hypothesis_id=r["hypothesis_id"],
                source=r["source"],
                expected_direction=r["expected_direction"],
                effective_regime=r["effective_regime"],
                symbol=r["symbol"],
                linked_at=r["linked_at"],
                link_fingerprint=r["link_fingerprint"],
            )
            for r in rows
        ]

    def latest(self, model_id: str) -> ModelHypothesisLink | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM model_hypothesis_links WHERE model_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (model_id,),
            ).fetchone()
        if row is None:
            return None
        return ModelHypothesisLink(
            model_id=row["model_id"],
            hypothesis_id=row["hypothesis_id"],
            source=row["source"],
            expected_direction=row["expected_direction"],
            effective_regime=row["effective_regime"],
            symbol=row["symbol"],
            linked_at=row["linked_at"],
            link_fingerprint=row["link_fingerprint"],
        )


def link_model_to_hypothesis(
    *,
    model_id: str,
    hypothesis: Any,
    registry: ModelHypothesisLinkRegistry,
    linked_at: str | None = None,
) -> ModelHypothesisLink:
    """Record a model_id <-> AlphaHypothesis link (additive provenance)."""
    return registry.record_link(
        model_id=model_id,
        hypothesis_id=str(hypothesis.hypothesis_id),
        source=str(getattr(hypothesis, "source", "")),
        expected_direction=str(getattr(hypothesis, "expected_direction", "")),
        effective_regime=str(getattr(hypothesis, "effective_regime", "")),
        symbol=str(getattr(hypothesis, "symbol", "")),
        linked_at=linked_at,
    )


def resolve_model_hypothesis(
    registry: ModelHypothesisLinkRegistry,
    model_id: str,
) -> ModelHypothesisLink | None:
    """Latest hypothesis link for a model (read-only)."""
    return registry.latest(model_id)
