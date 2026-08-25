"""P0-B: production Alpha evidence provider wiring.

Binds a venue symbol to an alpha hypothesis through an explicit, auditable
``symbol -> hypothesis_id`` mapping and reuses the single existing evidence
authority: ``load_latest_measured_validation`` + ``validate_alpha_evidence``.

This module is read-only and fail-closed:

- no binding for a symbol      -> None
- no evidence store            -> None
- no measured validation       -> None
- stale / insufficient / below
  the canonical 22bps CI gate  -> None (enforced inside ``validate_alpha_evidence``)

It never fabricates, synthesises, or re-derives edge values, and it never
re-implements certification logic.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


def build_production_evidence_provider(
    app: Any,
    *,
    horizon: int,
    symbol_to_hypothesis: Mapping[str, str] | None = None,
) -> Callable[[str], AlphaEvidence | None]:
    """Return a fail-closed ``symbol -> AlphaEvidence`` provider.

    The explicit binding is resolved from ``symbol_to_hypothesis`` or, when
    omitted, from ``app.settings.alpha.production_evidence_symbols``. A missing
    binding, missing evidence store, missing measured validation, or any
    certification failure returns ``None`` (never a synthetic envelope).
    """
    data_dir = Path(getattr(app, "data_dir", "data"))
    if symbol_to_hypothesis is None:
        settings = getattr(app, "settings", None)
        alpha = getattr(settings, "alpha", None)
        symbol_to_hypothesis = (
            getattr(alpha, "production_evidence_symbols", None) or {}
        )
    binding: dict[str, str] = {
        str(symbol): str(hypothesis_id)
        for symbol, hypothesis_id in dict(symbol_to_hypothesis or {}).items()
        if symbol and hypothesis_id
    }
    expected_horizon = str(int(horizon))
    eval_db_path = data_dir / "sigforge_evaluation.db"

    def provider(symbol: str) -> AlphaEvidence | None:
        hypothesis_id = binding.get(str(symbol))
        if not hypothesis_id:
            return None
        if not eval_db_path.exists():
            return None

        from sigforge.layer7_evolution.alpha.evidence_validation import (
            validate_alpha_evidence,
        )
        from sigforge.layer7_evolution.alpha.measured_edge import (
            load_latest_measured_validation,
        )
        from sigforge.layer7_evolution.ledger import EvaluationLedger

        record = load_latest_measured_validation(
            EvaluationLedger(eval_db_path),
            hypothesis_id,
        )
        if record is None:
            return None
        return validate_alpha_evidence(
            record,
            hypothesis_id=hypothesis_id,
            expected_horizon=expected_horizon,
        )

    return provider
